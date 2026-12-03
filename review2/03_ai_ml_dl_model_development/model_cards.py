"""Model cards: opens every trained model file and reports its real architecture, size and settings.

Models (trained by pretest/models_zoo.py and pretest/integrate.py, final fold = trained on 2022-2025):
  Logistic Regression, Random Forest, XGBoost, LightGBM (ML) · MLP, LSTM (DL, PyTorch) · DQN position sizer (RL)
Outputs -> outputs/: model_cards.json, architecture_table.csv, logreg_top_coefficients.csv
Run:  python review2/03_ai_ml_dl_model_development/model_cards.py
"""
import hashlib, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import MODELS, ZOO, group_of, out_dir  # noqa: E402
import joblib  # noqa: E402
import lightgbm as lgb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
import xgboost as xgb  # noqa: E402

OUT = out_dir(__file__)
meta = json.load(open(MODELS / "features.json"))
feats, pf = meta["features"], meta["price_features"]
lead = pd.read_csv(ZOO / "leaderboard.csv").set_index("model")
tt = json.load(open(ZOO / "train_time.json"))


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


def nparams(state):
    return int(sum(v.numel() for v in state.values() if hasattr(v, "numel")))


cards = {}
# LightGBM
b = lgb.Booster(model_file=str(MODELS / "lightgbm.txt"))
d = b.dump_model()
leaves = [t["num_leaves"] for t in d["tree_info"]]
cards["LightGBM"] = dict(family="ML · gradient boosting (leaf-wise)", file="lightgbm.txt", sha256_16=sha(MODELS / "lightgbm.txt"),
                         objective=d.get("objective"), trees=b.num_trees(), total_leaves=int(sum(leaves)), max_leaves_per_tree=int(max(leaves)),
                         features=b.num_feature(), params="lr 0.03, num_leaves 31, min_data_in_leaf 500, feature_fraction 0.8, "
                         "bagging 0.8, lambda_l2 5, 400 rounds", target="net return after costs (regression)")
# XGBoost
xb = xgb.Booster(); xb.load_model(str(MODELS / "xgboost.json"))
cards["XGBoost"] = dict(family="ML · gradient boosting (depth-wise)", file="xgboost.json", sha256_16=sha(MODELS / "xgboost.json"),
                        trees=len(xb.get_dump()), features=len(feats), params="400 trees, max_depth 5, lr 0.04, subsample 0.8, "
                        "colsample 0.8, min_child_weight 50, hist", target="profitable after costs (binary)")
# Random forest
rf = joblib.load(MODELS / "random_forest.joblib")
rf = rf["model"] if isinstance(rf, dict) else rf
est = getattr(rf, "estimators_", [])
cards["RandomForest"] = dict(family="ML · bagging", file="random_forest.joblib", sha256_16=sha(MODELS / "random_forest.joblib"),
                             trees=len(est), total_nodes=int(sum(e.tree_.node_count for e in est)) if est else None,
                             params="200 trees, max_depth 10, min_samples_leaf 200, max_samples 0.25, max_features 0.3",
                             target="profitable after costs (binary)")
# Logistic regression
lr = joblib.load(MODELS / "logreg.joblib")
pipe = lr["model"] if isinstance(lr, dict) else lr
clf = pipe.steps[-1][1]
coef = pd.Series(clf.coef_[0], index=feats)
top = coef.reindex(coef.abs().sort_values(ascending=False).index).head(15)
pd.DataFrame({"coefficient": top.round(4), "group": [group_of(f) for f in top.index]}).to_csv(OUT / "logreg_top_coefficients.csv")
cards["LogReg"] = dict(family="ML · linear baseline", file="logreg.joblib", sha256_16=sha(MODELS / "logreg.joblib"),
                       parameters=int(coef.size + 1), params="median imputer -> standard scaler -> L2 logistic, C = 0.05",
                       target="profitable after costs (binary)")
# MLP
m = torch.load(MODELS / "mlp.pt", weights_only=False)
shapes = [tuple(v.shape) for k, v in m["state"].items() if k.endswith("weight")]
cards["MLP"] = dict(family="DL · feed-forward network (PyTorch)", file="mlp.pt", sha256_16=sha(MODELS / "mlp.pt"),
                    layers=" -> ".join([str(shapes[0][1])] + [str(s[0]) for s in shapes]), parameters=nparams(m["state"]),
                    params="ReLU, dropout 0.2, Adam lr 1e-3, weight decay 1e-5, batch 2048, 8 epochs", target="net return after costs (MSE)")
# LSTM
l = torch.load(MODELS / "lstm.pt", weights_only=False)
cards["LSTM"] = dict(family="DL · recurrent network (PyTorch)", file="lstm.pt", sha256_16=sha(MODELS / "lstm.pt"),
                     sequence_input=f"{meta['seq_len']} days x {len(pf)} price features", static_input=len(feats) - len(pf),
                     hidden=32, head="concat(h_T, static) -> 64 -> 1", parameters=nparams(l["state"]),
                     params="dropout 0.2, Adam lr 1e-3, batch 2048, 6 epochs", target="net return after costs (MSE)")
# DQN
q = torch.load(MODELS / "dqn_kelly_sizer.pt", weights_only=False)
cards["DQN"] = dict(family="RL · deep Q-network (PyTorch)", file="dqn_kelly_sizer.pt", sha256_16=sha(MODELS / "dqn_kelly_sizer.pt"),
                    state=list(pd.Series(q["mu"]).index), actions=list(q["actions"]), network=f"{len(q['mu'])} -> 32 -> {len(q['actions'])}",
                    parameters=nparams(q["state"]), params="gamma 0.9, Adam lr 1e-3, 60 epochs, Kelly log-growth reward ln(1 + a*R)",
                    target="exposure 25/50/75/100% of capital")
for k in cards:
    if k in lead.index:
        cards[k]["train_seconds_all_folds"] = round(float(tt.get(k, np.nan)), 1)
json.dump(cards, open(OUT / "model_cards.json", "w"), indent=2, default=str)
rows = [dict(model=k, family=v["family"], size=v.get("trees") or v.get("parameters"), settings=v["params"], target=v["target"]) for k, v in cards.items()]
pd.DataFrame(rows).to_csv(OUT / "architecture_table.csv", index=False)
print(pd.DataFrame(rows)[["model", "family", "size"]].to_string(index=False))
