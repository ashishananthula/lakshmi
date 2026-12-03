// Lakshmi — Review 2 deck (AI/ML/DL Model Development, 35 marks). Numbers come from pretest/results and outputs/stats.
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const path = require("path");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const THEME = {
  name: "Lakshmi Lotus", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "23302D", lt1: "FFFFFF", dk2: "24403B", lt2: "EFE4D3", accent1: "4F7466", accent2: "A8823F", accent3: "B08D4F",
    accent4: "B0553F", accent5: "6B8F71", accent6: "6B6457", hlink: "4F7466", folHlink: "6B6457" },
};
const HEX = { bg: "F7F0E6", panel2: "FBF7F0", navy: "24403B", ink: "23302D", teal: "4F7466", mint: "D9BC7E", amber: "A8823F",
  red: "B0553F", green: "6B8F71", muted: "6B6457", panel: "EFE4D3", line: "DCCDB3", white: "FFFFFF", slate: "31524C", gold2: "B08D4F", deep: "3E5F57" };
const STATS = path.join(__dirname, "..", "outputs", "stats");

async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.title = "Lakshmi — Review 2: AI/ML/DL Model Development";
  pres.author = "Team Lakshmi";
  pres.subject = "Review 2: data preprocessing and feature engineering, mathematical and statistical modelling, AI/ML/DL model development, trading strategy and signal generation, model training testing and optimization, code implementation and functional progress";
  pres.company = "AstraQuant X 2026 - PS16";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  pres.defineSlideMaster({ title: "DARK_TITLE", background: { color: HEX.navy }, objects: [] });
  pres.defineSlideMaster({
    title: "CONTENT", background: { color: HEX.bg }, margin: [0.5, 0.6, 0.6, 0.6],
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.32, w: 12.1, h: 0.32, fontSize: 12, bold: true, color: C.accent1, margin: 0, charSpacing: 1 }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.62, w: 12.1, h: 0.75, fontSize: 30, bold: true, color: C.text2, fontFace: "Cambria", margin: 0, valign: "middle", align: "left" }, text: "" } },
      { text: { text: "Lakshmi  ·  PS16  ·  Review 2", options: { x: 0.6, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } },
    ],
    slideNumber: { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 10, color: HEX.muted, align: "right" },
  });

  const W = HEX.white;
  const ic = {
    db: await icon(fa.FaDatabase, W), broom: await icon(fa.FaBroom, W), clock: await icon(fa.FaClock, W), filter: await icon(fa.FaFilter, W),
    sliders: await icon(fa.FaSlidersH, W), layer: await icon(fa.FaLayerGroup, W), brain: await icon(fa.FaBrain, W), tree: await icon(fa.FaTree, W),
    robot: await icon(fa.FaRobot, W), chart: await icon(fa.FaChartLine, W), shield: await icon(fa.FaShieldAlt, W), bolt: await icon(fa.FaBolt, W),
    code: await icon(fa.FaCode, W), vial: await icon(fa.FaVial, W), server: await icon(fa.FaServer, W), desktop: await icon(fa.FaDesktop, W),
    cogs: await icon(fa.FaCogs, W), signal: await icon(fa.FaBullhorn, W), search: await icon(fa.FaSearch, W), check: await icon(fa.FaCheckCircle, "D9BC7E"),
    bal: await icon(fa.FaBalanceScale, W), wave: await icon(fa.FaWaveSquare, W),
  };
  const dot = (s, img, x, y, d = 0.5, fill = HEX.teal, name = "icon") => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: name + " circle" });
    const p = d * 0.25;
    s.addImage({ data: img, x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p, objectName: name });
  };
  const card = (s, x, y, w, h, fill = HEX.panel, name = "card") =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
  const txt = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: 14, color: C.text1, valign: "top" }, o));
  const content = (sec, kicker, title) => {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
    s.addText(kicker, { placeholder: "kicker" });
    s.addText(title, { placeholder: "title" });
    return s;
  };
  const table = (s, rows, o, hdrFill = HEX.navy, fs = 12, boldCols = [0]) => {
    const hdr = { bold: true, color: W, fill: { color: hdrFill }, fontSize: fs, valign: "middle" };
    const data = rows.map((r, i) => r.map((c, j) => {
      if (i === 0) return { text: c, options: hdr };
      const cell = typeof c === "object" ? c : { text: String(c) };
      return { text: cell.text, options: Object.assign({ fontSize: fs, color: HEX.ink, bold: boldCols.includes(j), fill: { color: i % 2 ? HEX.panel2 : HEX.panel }, valign: "middle" }, cell.o || {}) };
    }));
    s.addTable(data, Object.assign({ border: { type: "solid", pt: 0.5, color: HEX.line }, margin: [2, 6, 2, 6] }, o));
  };
  const chartText = { titleFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.muted, valAxisLabelColor: HEX.muted, catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, dataLabelFontSize: 11,
    dataLabelColor: HEX.ink, titleColor: HEX.ink, titleFontSize: 13, valGridLine: { color: HEX.line, size: 0.5 }, catGridLine: { style: "none" } };

  // ====================== 1. TITLE ======================
  pres.addSection({ title: "Opening" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Opening" });
    s.addImage({ path: path.join(__dirname, "lakshmi_logo.png"), x: 9.05, y: 0.75, w: 3.55, h: 3.33, objectName: "Lakshmi logo", altText: "Lakshmi logo: bull and lotus",
      shadow: { type: "outer", angle: 90, blur: 12, offset: 4, color: "000000", opacity: 0.35 } });
    txt(s, "PS16  ·  AI-POWERED ALGORITHMIC TRADING PLATFORM\nFOR THE INDIAN STOCK MARKET", { x: 0.8, y: 1.2, w: 7.9, h: 0.75, fontSize: 14, bold: true, color: HEX.mint, charSpacing: 1, valign: "bottom" });
    txt(s, "Lakshmi", { x: 0.8, y: 2.05, w: 7.9, h: 1.2, fontSize: 66, bold: true, color: W, fontFace: "Cambria" });
    txt(s, "Review 2 — AI / ML / DL model development: from cleaned NSE data to trained, tested and running trading models.", { x: 0.8, y: 3.35, w: 7.9, h: 1.3, fontSize: 20, color: "EFE6D6" });
    txt(s, "AstraQuant X 2026  ·  Department of Mathematics, KL University Hyderabad", { x: 0.8, y: 4.85, w: 7.9, h: 0.35, fontSize: 13, color: "C9BFA6" });
    const agenda = [["Preprocessing & features", "Slides 2–3"], ["Statistical modelling", "Slides 4–5"], ["AI / ML / DL models", "Slides 6–8"],
      ["Strategy & signals", "Slide 9"], ["Training & testing", "Slide 10"], ["Code & progress", "Slide 11"]];
    agenda.forEach(([h, m], i) => {
      const x = 0.8 + i * 1.98, y = 5.8;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 1.84, h: 1.0, rectRadius: 0.1, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "agenda " + h });
      txt(s, (i + 1) + ". " + h, { x: x + 0.13, y: y + 0.1, w: 1.62, h: 0.5, fontSize: 12.5, bold: true, color: "FBF7F0", valign: "middle" });
      txt(s, m, { x: x + 0.13, y: y + 0.62, w: 1.62, h: 0.3, fontSize: 11, color: HEX.mint });
    });
    s.addNotes("Review 2 shows the model actually built. We go criterion by criterion: preprocessing and features, statistical modelling of the data, the ML, DL and RL models, how they turn into trading signals, how they were trained and tested walk-forward, and the working code.");
  }

  // ====================== 2. PREPROCESSING ======================
  pres.addSection({ title: "Data" });
  {
    const s = content("Data", "CRITERION 1 · DATA PREPROCESSING", "Seven steps turn raw NSE files into model-ready data");
    const steps = [
      [ic.db, "Ingest", "495 NIFTY 500 stocks: 1-min and daily OHLCV, filings, results, delivery, F&O, deals (read-only source)"],
      [ic.broom, "Clean", "Stray 1-stock session removed (2022-08-13); split / bonus jumps > 50% dropped; OHLC consistency checked"],
      [ic.clock, "Align in time", "Every feature uses only data known before 09:08 IST; filings matched by their timestamp"],
      [ic.filter, "Liquidity screen", "Each day keeps the most liquid stocks by traded value, so models never see untradeable names"],
      [ic.sliders, "Impute & scale", "Median imputation and standard scaling fit on training years only; values clipped to ±6σ"],
      [ic.layer, "Sequences", "LSTM input: each stock's last 5 days × 24 price features, normalised with training statistics"],
      [ic.vial, "Label", "Target = net return after costs; class label = 1 if net return > 0 (cost-aware)"],
    ];
    steps.forEach(([im, h, d], i) => {
      const col = i < 4 ? 0 : 1, row = i < 4 ? i : i - 4;
      const x = 0.6 + col * 6.2, y = 1.6 + row * 1.0;
      dot(s, im, x, y + 0.05, 0.55, i % 2 ? HEX.amber : HEX.teal, h);
      txt(s, (i + 1) + ". " + h, { x: x + 0.75, y, w: 5.2, h: 0.32, fontSize: 15, bold: true, color: C.text2 });
      txt(s, d, { x: x + 0.75, y: y + 0.33, w: 5.25, h: 0.6, fontSize: 12, color: C.accent6 });
    });
    // output stats card (bottom right)
    card(s, 6.8, 4.7, 5.9, 2.15, HEX.navy, "dataset output");
    txt(s, "PRE-PROCESSED DATASET", { x: 7.05, y: 4.85, w: 5.5, h: 0.3, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    const kv = [["237,397", "labelled stock-days"], ["62", "features per stock-day"], ["51.7%", "positive labels (balanced)"], ["~49k", "rows per test year"]];
    kv.forEach(([v, l], i) => {
      const x = 7.05 + (i % 2) * 2.8, y = 5.25 + Math.floor(i / 2) * 0.8;
      txt(s, v, { x, y, w: 2.7, h: 0.42, fontSize: 22, bold: true, color: HEX.mint, fontFace: "Cambria" });
      txt(s, l, { x, y: y + 0.42, w: 2.7, h: 0.3, fontSize: 11.5, color: "EFE6D6" });
    });
    s.addNotes("Preprocessing in seven steps. The cleaning step found a real data error: a stray record on 13 August 2022 with only one stock, which made the market look like it fell 25% in a day; we removed it. Everything is aligned so a feature only uses information known before 09:08, imputers and scalers are fitted on training years only to avoid leakage, and the label is cost-aware. The result is 237,397 labelled stock-days with 62 features and balanced classes.");
  }

  // ====================== 3. FEATURE ENGINEERING ======================
  {
    const s = content("Data", "CRITERION 1 · FEATURE ENGINEERING & SELECTION", "62 features in 7 groups; price behaviour leads");
    const rows = [["Group", "#", "Examples (all known before the open)"],
      ["Price & volatility", "24", "1–5 day returns, range, close location, 20-day high distance, σ, z-scores, cross-sectional ranks"],
      ["Delivery & volume", "6", "Delivery %, its deviation, relative quantity, volume, trades and trade size"],
      ["Fundamentals", "4", "Profit and revenue YoY growth, loss flag, age of latest results"],
      ["Derivatives (F&O)", "8", "OI change, relative OI, futures and option volume, put–call ratio, basis"],
      ["Corporate filings", "13", "Material / results filings before, on, after the day; tone; order wins"],
      ["Results calendar", "3", "Days to and since results; results-today flag"],
      ["Bulk & block deals", "4", "Any deal, deal count, block-deal flag, net direction"]];
    table(s, rows, { x: 0.6, y: 1.6, w: 7.3, colW: [1.85, 0.45, 5.0], rowH: 0.5 }, HEX.navy, 12);
    s.addChart(pres.charts.BAR, [{ name: "Share of LightGBM gain (%)", labels: ["Price & volatility", "Delivery & volume", "Fundamentals", "Derivatives (F&O)", "Corporate filings", "Results calendar", "Bulk & block deals"].reverse(),
      values: [63.0, 16.0, 7.7, 6.7, 3.4, 2.9, 0.3].reverse() }], Object.assign({
      x: 8.15, y: 1.5, w: 4.6, h: 4.15, barDir: "bar", chartColors: [HEX.teal], showTitle: true, title: "Feature importance (LightGBM gain, %)",
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", showLegend: false, valAxisMaxVal: 75, valAxisMinVal: 0, objectName: "feature importance chart" }, chartText));
    card(s, 0.6, 5.85, 12.1, 1.0, "DCE6DF", "selection rule");
    txt(s, [{ text: "Selection:  ", options: { bold: true, color: HEX.navy } },
      { text: "features were kept only if they pass the leakage screen (known before 09:08) and are available for most stocks; the frozen list of 62 is versioned in features.json. Bulk/block deals add only 0.3% of gain — the first candidate to drop.", options: {} }],
      { x: 0.9, y: 5.85, w: 11.6, h: 1.0, fontSize: 13.5, valign: "middle" });
    s.addNotes("Sixty-two features in seven groups. Price behaviour is 24 features and about 63% of LightGBM's gain, delivery and volume is next at 16%, and the alternative data groups add the rest. Selection was a leakage screen plus availability; the final list is frozen and versioned so training and live inference use exactly the same inputs. Bulk and block deals contribute almost nothing and are the first candidate for removal.");
  }

  // ====================== 4. STATISTICAL TESTS ======================
  pres.addSection({ title: "Statistics" });
  {
    const s = content("Statistics", "CRITERION 2 · MATHEMATICAL & STATISTICAL MODELLING", "Statistical tests decide how the data must be modelled");
    const ok = { o: { color: HEX.teal, bold: true } };
    const rows = [["Test", "Result on NSE data", "Decision"],
      ["ADF + KPSS: log prices", "Unit root (index ADF p = 0.74); 96% of stocks", { text: "Never model raw prices", ...ok }],
      ["ADF + KPSS: log returns", "Stationary (ADF p ≈ 0, KPSS p = 0.10); 94% of 450 stocks", { text: "Model returns and ranks", ...ok }],
      ["Jarque–Bera normality", "Rejected for 100% of stocks; index excess kurtosis 4.2, skew −1.0", { text: "Rank features, robust loss", ...ok }],
      ["Tail check (3σ days)", "1.4% of days vs 0.27% if normal; Student-t ν ≈ 3", { text: "Empirical VaR / CVaR", ...ok }],
      ["Ljung–Box, Hurst, variance ratio", "Weak memory: LB p = 0.03, H = 0.58, VR(5) = 1.11 (p = 0.07)", { text: "Edge is small → costs matter", ...ok }]];
    table(s, rows, { x: 0.6, y: 1.55, w: 12.1, colW: [2.9, 5.9, 3.3], rowH: 0.42 }, HEX.navy, 12);
    s.addImage({ path: path.join(STATS, "fig_distribution.png"), x: 1.35, y: 4.2, w: 7.25, h: 2.66, objectName: "distribution figure", altText: "Q-Q plot and log-scale histogram showing fat tails vs normal" });
    card(s, 8.85, 4.3, 3.85, 2.5, HEX.navy, "takeaway");
    txt(s, "WHAT THIS MEANS", { x: 9.1, y: 4.45, w: 3.4, h: 0.3, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, "Returns are stationary but fat-tailed, so a normal model under-states a 1-in-100 day (−2.5% vs −3.3% actual). We use ranks, robust trees and empirical risk.", { x: 9.1, y: 4.8, w: 3.4, h: 1.9, fontSize: 13.5, color: "EFE6D6" });
    s.addNotes("We ran formal tests on all 495 stocks. Prices have a unit root, returns are stationary, so models only see returns and ranks. Returns are clearly not normal: fat tails and negative skew, with 3-sigma days five times more frequent than a normal model predicts. Linear predictability is weak, which is why costs dominate and why we predict net-of-cost returns.");
  }

  // ====================== 5. VOLATILITY ======================
  {
    const s = content("Statistics", "CRITERION 2 · VOLATILITY & REGIME MODELLING", "Volatility clusters and shifts with the regime");
    s.addImage({ path: path.join(STATS, "fig_volatility.png"), x: 0.6, y: 1.5, w: 7.4, h: 3.21, objectName: "volatility figure", altText: "Daily returns and GARCH vs realised volatility" });
    s.addImage({ path: path.join(STATS, "fig_intraday.png"), x: 0.6, y: 4.85, w: 6.4, h: 2.03, objectName: "intraday figure", altText: "Intraday U-shaped volatility" });
    const facts = [
      ["ARCH-LM", "p = 2×10⁻¹²; ARCH effects in 77% of stocks", "Volatility clusters"],
      ["GARCH(1,1)-t", "α = 0.28, β = 0.67, persistence 0.95, half-life 13 days", "Shocks persist ~2 weeks"],
      ["Regimes (200-DMA)", "Vol 22.6% below vs 14.8% above; Levene p ≈ 0", "Regime filter + RL sizing"],
      ["Intraday", "First 30 min 2.4× midday volatility; 1-min lag-1 autocorr −0.08", "Decide before the open"]];
    facts.forEach(([h, d, k], i) => {
      const y = 1.5 + i * 1.35;
      card(s, 8.25, y, 4.45, 1.2, i % 2 ? HEX.panel2 : HEX.panel, "fact " + h);
      txt(s, h.toUpperCase(), { x: 8.45, y: y + 0.1, w: 4.1, h: 0.28, fontSize: 11, bold: true, color: C.accent1, charSpacing: 1 });
      txt(s, d, { x: 8.45, y: y + 0.38, w: 4.1, h: 0.45, fontSize: 12.5, color: HEX.ink });
      txt(s, "→ " + k, { x: 8.45, y: y + 0.84, w: 4.1, h: 0.3, fontSize: 12, bold: true, color: HEX.amber });
    });
    s.addNotes("Volatility is the most predictable part of returns. ARCH tests are highly significant and a GARCH(1,1) with Student-t errors gives persistence 0.95, so a shock takes about 13 days to halve. Volatility is 50% higher when the market is below its 200-day average. And intraday volatility is U-shaped, highest at the open. These results justify the regime model, volatility targeting and the RL agent that sizes positions.");
  }

  // ====================== 6. MODEL ARCHITECTURES ======================
  pres.addSection({ title: "Models" });
  {
    const s = content("Models", "CRITERION 3 · AI / ML / DL MODEL DEVELOPMENT", "Six learners, one regime model and one RL agent — all trained");
    const m = [
      [ic.bal, "Logistic Regression", "ML baseline", "L2, C = 0.05; median impute + scaling", HEX.muted],
      [ic.tree, "Random Forest", "ML · bagging", "200 trees, depth 10, min leaf 200, 25% row sampling", HEX.green],
      [ic.tree, "XGBoost", "ML · boosting", "400 trees, depth 5, lr 0.04, 80% row / column sampling", HEX.gold2],
      [ic.tree, "LightGBM (core)", "ML · boosting", "400 rounds, 31 leaves, lr 0.03, min leaf 500, L2 = 5; fits net return", HEX.teal],
      [ic.brain, "MLP", "Deep learning", "62 → 128 → 64 → 1, ReLU, dropout 0.2, Adam 1e-3, 8 epochs", "8C6E4A"],
      [ic.brain, "LSTM", "Deep learning", "5-day × 24 sequence → 32 hidden + static head (64), 6 epochs", HEX.deep],
      [ic.wave, "Jump Model / HMM", "Regime", "k-means with switching penalty λ; causal filter, 2 states", HEX.amber],
      [ic.robot, "DQN sizer", "Reinforcement learning", "7-feature state → 32 → 4 actions (25–100%); γ = 0.9, Kelly reward", HEX.red],
    ];
    m.forEach(([im, h, f, d, col], i) => {
      const cx = i % 4, ry = Math.floor(i / 4);
      const x = 0.6 + cx * 3.07, y = 1.6 + ry * 2.15;
      card(s, x, y, 2.9, 1.95, ry ? HEX.panel2 : HEX.panel, "model " + h);
      dot(s, im, x + 0.2, y + 0.2, 0.55, col, h);
      txt(s, h, { x: x + 0.88, y: y + 0.18, w: 1.95, h: 0.35, fontSize: 14.5, bold: true, color: C.text2 });
      txt(s, f, { x: x + 0.88, y: y + 0.5, w: 1.95, h: 0.28, fontSize: 11, color: HEX.amber, bold: true });
      txt(s, d, { x: x + 0.2, y: y + 0.9, w: 2.55, h: 0.95, fontSize: 13, color: HEX.ink });
    });
    card(s, 0.6, 6.0, 12.1, 0.85, HEX.navy, "hybrid");
    txt(s, [{ text: "Hybrid score  ", options: { bold: true, color: HEX.mint } },
      { text: "s = 0.50·rank(LightGBM) + 0.25·rank(MLP) + 0.25·rank(LSTM)   ·   each prediction explained by TreeSHAP", options: { color: W } }],
      { x: 0.9, y: 6.0, w: 11.6, h: 0.85, fontSize: 14, valign: "middle" });
    s.addNotes("Eight trained components. Four ML learners from a linear baseline to gradient boosting, with LightGBM as the core because it fits the net-of-cost return directly. Two deep-learning models: an MLP on the same features and an LSTM on five-day sequences. A Jump Model and HMM label the market regime, and a DQN agent chooses how much capital to deploy. The hyperparameters are deliberately conservative, for example LightGBM's minimum of 500 rows per leaf, to avoid overfitting noisy returns. Each signal is explained with real TreeSHAP contributions from LightGBM.");
  }

  // ====================== 7. LEADERBOARD ======================
  {
    const s = content("Models", "CRITERION 3 · MODEL COMPARISON (WALK-FORWARD 2023 → OCT 2026, UNSEEN DATA)", "LightGBM gives the best risk-adjusted return per microsecond");
    const best = { o: { bold: true, color: HEX.teal } };
    const rows = [["Model", "Family", "Accuracy", "F1", "ROC-AUC", "Win picks", "CAGR", "Sharpe", "Max DD", "Train (s)", "Latency"],
      ["Logistic Regression", "ML · linear", "53.4%", "0.589", "0.542", "58.4%", "109%", "3.71", "8.3%", "3.9", "1.2 ms"],
      ["Random Forest", "ML · bagging", "53.7%", "0.606", "0.546", "59.7%", "103%", "3.37", "10.6%", "41.0", "41.9 ms"],
      ["XGBoost", "ML · boosting", "53.6%", "0.601", "0.545", "60.3%", "125%", "4.46", "6.3%", "23.3", "6.0 ms"],
      [{ text: "LightGBM", ...best }, "ML · boosting", "52.9%", "0.575", "0.535", { text: "60.4%", ...best }, { text: "205%", ...best }, { text: "5.36", ...best }, "7.3%", "14.4", { text: "17 µs*", ...best }],
      ["MLP", "Deep learning", "53.6%", "0.589", "0.545", "60.5%", "177%", "4.75", "6.7%", "24.9", "196 µs"],
      ["LSTM", "Deep learning", "53.3%", "0.576", "0.544", "60.2%", "157%", "4.44", "8.4%", "33.1", "860 µs"]];
    table(s, rows, { x: 0.6, y: 1.55, w: 12.1, colW: [1.95, 1.45, 0.95, 0.75, 0.95, 1.0, 0.85, 0.85, 0.9, 1.0, 1.45], rowH: 0.48 }, HEX.navy, 12.5);
    const ins = [
      ["Accuracy ≈ 53% everywhere", "Daily direction is close to a coin flip; what matters is ranking the best few stocks each day."],
      ["Profit ≠ accuracy", "LightGBM has the lowest accuracy but the highest Sharpe because it learns the size of net returns, not just the sign."],
      ["Speed", "*17 µs per stock after compiling the trees with numba (200 µs in the stock library); Random Forest is 2,400× slower."]];
    ins.forEach(([h, d], i) => {
      const x = 0.6 + i * 4.1;
      card(s, x, 5.1, 3.85, 1.4, i === 1 ? HEX.navy : HEX.panel, "insight " + i);
      txt(s, h, { x: x + 0.2, y: 5.22, w: 3.45, h: 0.35, fontSize: 14, bold: true, color: i === 1 ? HEX.mint : C.text2 });
      txt(s, d, { x: x + 0.2, y: 5.6, w: 3.45, h: 0.85, fontSize: 13, color: i === 1 ? "EFE6D6" : HEX.ink });
    });
    s.addNotes("All models use the same 62 features, the same portfolio rule and the same walk-forward years, so the comparison is fair. Classification accuracy is about 53% for every model: daily direction is nearly random. Profit comes from ranking. LightGBM, trained on the size of the net return, has the lowest accuracy but the best CAGR and Sharpe, and after compiling its trees with numba it scores a stock in about 17 microseconds. Returns include costs; the stock list has survivorship bias, which we disclose.");
  }

  // ====================== 8. INTEGRATION / ABLATION ======================
  {
    const s = content("Models", "CRITERION 3 · INTEGRATING ML + DL + RL", "Each layer is tested by ablation: what it adds and what it costs");
    s.addChart(pres.charts.BAR, [
      { name: "Sharpe ratio", labels: ["LightGBM", "MLP", "LSTM", "Hybrid", "Hybrid + RL"], values: [5.36, 4.75, 4.44, 4.91, 4.76] }],
      Object.assign({ x: 0.6, y: 1.5, w: 5.9, h: 2.75, barDir: "col", chartColors: [HEX.teal], showTitle: true, title: "Sharpe ratio (after costs)",
        showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 6.5, objectName: "sharpe ablation" }, chartText));
    s.addChart(pres.charts.BAR, [
      { name: "Volatility %", labels: ["LightGBM", "MLP", "LSTM", "Hybrid", "Hybrid + RL"], values: [21.3, 22.0, 21.8, 21.1, 18.5] },
      { name: "Max drawdown %", labels: ["LightGBM", "MLP", "LSTM", "Hybrid", "Hybrid + RL"], values: [7.3, 6.7, 8.4, 8.8, 6.5] }],
      Object.assign({ x: 6.8, y: 1.5, w: 5.9, h: 2.75, barDir: "col", chartColors: [HEX.amber, HEX.red], showTitle: true, title: "Risk: volatility and max drawdown (%)",
        showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", showLegend: true, legendPos: "b", legendFontSize: 11, legendFontFace: "+mn-lt", legendColor: HEX.ink,
        valAxisMinVal: 0, valAxisMaxVal: 26, objectName: "risk ablation" }, chartText));
    const rows = [["Final integrated model", "Accuracy", "Precision", "Recall", "F1", "ROC-AUC", "Win picks", "Profit factor", "CAGR", "Sharpe", "Max DD"],
      [{ text: "LightGBM + MLP + LSTM + DQN", o: { bold: true, color: HEX.teal } }, "52.2%", "54.2%", "50.6%", "0.524", "0.532", "60.8%", "1.53", "137%", "4.76", "6.5%"]];
    table(s, rows, { x: 0.6, y: 4.5, w: 12.1, colW: [2.9, 0.95, 0.95, 0.85, 0.75, 0.95, 0.95, 1.1, 0.85, 0.85, 1.0], rowH: 0.45 }, HEX.navy, 12.5, []);
    txt(s, [{ text: "Why keep the RL layer although LightGBM alone earns more?  ", options: { bold: true, color: HEX.navy } },
      { text: "The DQN cut volatility from 21% to 18.5% and drawdown to 6.5% by deploying ~60% of capital in the choppy 2024 market. The goal is the best risk-adjusted, robust system — not the highest backtest return.", options: {} }],
      { x: 0.6, y: 5.6, w: 12.1, h: 1.2, fontSize: 13.5, valign: "middle" });
    s.addNotes("We built the final model layer by layer and measured each step. Blending deep learning with LightGBM did not raise Sharpe but diversified model risk. The RL sizing layer lowered volatility and drawdown, mainly by cutting exposure in 2024. The final integrated model: accuracy 52%, AUC 0.53, 61% winning picks, profit factor 1.53, 137% CAGR at Sharpe 4.8 with a 6.5% maximum drawdown, all walk-forward and after costs.");
  }

  // ====================== 9. SIGNALS ======================
  pres.addSection({ title: "Signals" });
  {
    const s = content("Signals", "CRITERION 4 · TRADING STRATEGY & SIGNAL GENERATION", "Scores become TRADE / BUY / SELL / HOLD each morning");
    const flow = [["09:00", "Features", "62 inputs per stock from data known before the open"], ["09:05", "Predict", "LightGBM, MLP, LSTM score every stock"],
      ["09:06", "Rank", "Hybrid rank score; top 8 = TRADE, rest = HOLD"], ["09:07", "Size", "Regime + DQN choose 25 / 50 / 75 / 100% of capital"],
      ["09:08", "Risk check", "Cost, liquidity and exposure limits approve or reject"], ["09:15", "Execute", "Orders at the open; exit by 14:48 or at the stop"]];
    flow.forEach(([t, h, d], i) => {
      const x = 0.6 + i * 2.05;
      card(s, x, 1.6, 1.9, 2.05, i % 2 ? HEX.panel2 : HEX.panel, "flow " + h);
      txt(s, t, { x: x + 0.15, y: 1.7, w: 1.6, h: 0.3, fontSize: 12, bold: true, color: HEX.amber });
      txt(s, h, { x: x + 0.15, y: 2.0, w: 1.6, h: 0.35, fontSize: 15, bold: true, color: C.text2 });
      txt(s, d, { x: x + 0.15, y: 2.4, w: 1.65, h: 1.2, fontSize: 11.5, color: HEX.ink });
      if (i < flow.length - 1) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 1.91, y: 2.5, w: 0.13, h: 0.22, fill: { color: "C9BFA6" }, line: { color: "C9BFA6" }, objectName: "arrow " + i });
    });
    const rows = [["Sleeve", "Signal", "Rule", "Count"],
      ["AI intraday", "TRADE", "Top 8 by hybrid score; size set by the DQN; exit 14:48 or stop", "7,277 trades"],
      ["AI intraday", "HOLD", "Every other stock that day: no position", "All other stocks"],
      ["Momentum", "BUY", "Enters top 20 of 6- and 12-month vol-adjusted momentum", "598 orders"],
      ["Momentum", "SELL", "Falls out of the top 20, or market below 200-day MA (50% cash)", "600 orders"],
      ["Momentum", "HOLD", "Stays in the top 20 at the monthly rebalance", "20 stocks held"]];
    table(s, rows, { x: 0.6, y: 3.9, w: 7.9, colW: [1.35, 0.95, 3.95, 1.65], rowH: 0.46 }, HEX.navy, 12);
    card(s, 8.75, 3.9, 3.95, 2.95, HEX.navy, "signal record");
    txt(s, "EVERY SIGNAL RECORDS", { x: 9.0, y: 4.05, w: 3.5, h: 0.3, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, ["Signal and responsible model", "Confidence (model agreement)", "Market regime", "Top TreeSHAP features", "Risk decision and reason", "Timestamp and model version"]
      .map((t, k, a) => ({ text: t, options: { bullet: { indent: 12 }, breakLine: k < a.length - 1 } })), { x: 9.0, y: 4.45, w: 3.5, h: 2.3, fontSize: 13, color: "EFE6D6", paraSpaceAfter: 4 });
    s.addNotes("Signals are generated every morning in a fixed pipeline that finishes before the 09:15 open. The AI sleeve marks the eight highest-ranked stocks as TRADE and everything else as HOLD; the DQN decides how much capital to use. The momentum sleeve rebalances monthly with genuine BUY, SELL and HOLD decisions and moves half to cash when the market is below its 200-day average. Every signal is stored with its model, confidence, regime, SHAP features, the risk decision and the model version.");
  }

  // ====================== 10. TRAINING & TESTING ======================
  pres.addSection({ title: "Training" });
  {
    const s = content("Training", "CRITERION 5 · MODEL TRAINING, TESTING & OPTIMIZATION", "Walk-forward: every test year is truly unseen");
    const yrs = ["2022", "2023", "2024", "2025", "2026"], rows_n = ["49,299", "48,907", "49,049", "49,392", "40,750"];
    txt(s, "Expanding-window walk-forward (rows per year)", { x: 0.6, y: 1.5, w: 6.4, h: 0.35, fontSize: 14, bold: true, color: C.text2 });
    yrs.forEach((y, j) => txt(s, `${y}\n${rows_n[j]}`, { x: 0.6 + j * 1.27, y: 1.88, w: 1.2, h: 0.5, fontSize: 10.5, color: HEX.muted, align: "center" }));
    for (let k = 0; k < 4; k++) {
      const y = 2.45 + k * 0.4;
      yrs.forEach((yr, j) => {
        let fill = "E6DCCB", tc = HEX.muted, label = "";
        if (j <= k) { fill = "A8C0B2"; tc = HEX.ink; label = "train"; }
        if (j === k + 1) { fill = HEX.amber; tc = W; label = "test " + yr; }
        s.addShape(pres.shapes.RECTANGLE, { x: 0.6 + j * 1.27, y, w: 1.2, h: 0.32, fill: { color: fill }, line: { color: HEX.bg }, objectName: `fold ${k + 1} ${yr}` });
        if (label) txt(s, label, { x: 0.6 + j * 1.27, y, w: 1.2, h: 0.32, fontSize: 10.5, color: tc, align: "center", valign: "middle", bold: j === k + 1 });
      });
    }
    s.addChart(pres.charts.BAR, [{ name: "Integrated model return %", labels: ["2023", "2024", "2025", "2026 (to Oct)"], values: [120.1, 102.5, 170.6, 108.4] }],
      Object.assign({ x: 7.2, y: 1.45, w: 5.5, h: 2.75, barDir: "col", chartColors: [HEX.teal], showTitle: true, title: "Integrated model: return in each unseen year (%)",
        showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 200, objectName: "yearly returns" }, chartText));
    const opt = [
      [ic.shield, "No leakage", "Imputer, scaler and sequence statistics refit inside every fold on training years only"],
      [ic.sliders, "Tuning", "Regularisation chosen for stability (min leaf 500, L2 = 5, dropout 0.2), not best backtest"],
      [ic.robot, "RL training", "DQN trained walk-forward in 53 s, 60 epochs, Kelly log-growth reward"],
      [ic.bolt, "Optimisation", "Inference 88 ms → 5.5 ms for the full universe; 17 µs per stock with numba"]];
    opt.forEach(([im, h, d], i) => {
      const x = 0.6 + (i % 2) * 6.15, y = 4.3 + Math.floor(i / 2) * 0.95;
      dot(s, im, x, y + 0.05, 0.5, i % 2 ? HEX.amber : HEX.teal, h);
      txt(s, h, { x: x + 0.65, y, w: 5.3, h: 0.3, fontSize: 14, bold: true, color: C.text2 });
      txt(s, d, { x: x + 0.65, y: y + 0.32, w: 5.35, h: 0.5, fontSize: 12, color: HEX.ink });
    });
    txt(s, "Robustness: with +5 bps extra cost per side the integrated CAGR falls to 92%, +10 bps to 56%, +20 bps to ~2% — execution cost is the main risk, so Review 3 adds a full execution-cost model. Universe = today's NIFTY 500 (survivorship bias disclosed).",
      { x: 0.6, y: 6.25, w: 12.1, h: 0.6, fontSize: 11.5, color: HEX.muted, italic: true });
    s.addNotes("Training is strictly walk-forward with an expanding window: train on all years before a test year, predict that year, then roll forward. Each year has about 49,000 labelled rows. The integrated model was positive in every unseen year. Hyperparameters were set for stability rather than tuned to the best backtest, and preprocessing is refit inside each fold. We also stress-tested costs: profits are sensitive to execution cost, which we state openly.");
  }

  // ====================== 11. CODE ======================
  pres.addSection({ title: "Code" });
  {
    const s = content("Code", "CRITERION 6 · CODE IMPLEMENTATION & FUNCTIONAL PROGRESS", "A working, tested Python platform — not a notebook");
    const big = [["~14,500", "lines of Python / JS"], ["53 / 53", "automated tests passing"], ["110", "REST + WebSocket endpoints"], ["20", "interactive platform pages"]];
    big.forEach(([v, l], i) => {
      const x = 0.6 + i * 3.08;
      card(s, x, 1.55, 2.85, 1.1, HEX.navy, "stat " + l);
      txt(s, v, { x: x + 0.2, y: 1.62, w: 2.5, h: 0.6, fontSize: 26, bold: true, color: HEX.mint, fontFace: "Cambria", valign: "middle" });
      txt(s, l, { x: x + 0.2, y: 2.2, w: 2.55, h: 0.35, fontSize: 12, color: "EFE6D6" });
    });
    const rows = [["Module", "What it does"],
      ["pretest/models_zoo.py · integrate.py", "Walk-forward training of all ML / DL models and the DQN; saves models + results"],
      ["astraquant/ (data, features, regime, strategies)", "Feature engine, Jump Model / HMM regimes, momentum and AI strategies"],
      ["astraquant/live.py · fastpath.py", "Live inference; numba-compiled trees and NumPy networks for µs latency"],
      ["astraquant/inst/ (risk, execution, data quality, audit)", "Independent risk approval, cost-aware execution, data checks, audit trail"],
      ["server/ (FastAPI) · web/ (Plotly SPA)", "API, WebSocket paper-trading stream and the Lakshmi trading terminal"],
      ["tests/ (pytest)", "Risk limits, kill switch, feed loss, duplicate orders, access control, TreeSHAP, drift"]];
    table(s, rows, { x: 0.6, y: 2.9, w: 7.6, colW: [3.25, 4.35], rowH: 0.52 }, HEX.navy, 12);
    card(s, 8.45, 2.9, 4.25, 3.95, HEX.panel, "run box");
    txt(s, "RUN IT", { x: 8.7, y: 3.05, w: 3.8, h: 0.3, fontSize: 12, bold: true, color: C.accent1, charSpacing: 1 });
    txt(s, [
      { text: "python pretest/models_zoo.py", options: { fontFace: "Consolas", breakLine: true } },
      { text: "trains + tests every model", options: { color: HEX.muted, breakLine: true } },
      { text: "python run_platform.py", options: { fontFace: "Consolas", breakLine: true } },
      { text: "full backtest → outputs/", options: { color: HEX.muted, breakLine: true } },
      { text: "start_terminal.cmd", options: { fontFace: "Consolas", breakLine: true } },
      { text: "web terminal on :8600", options: { color: HEX.muted, breakLine: true } },
      { text: "python -m pytest", options: { fontFace: "Consolas", breakLine: true } },
      { text: "53 tests pass in ~3 min", options: { color: HEX.muted } }],
      { x: 8.7, y: 3.45, w: 3.85, h: 3.3, fontSize: 13, color: HEX.ink, paraSpaceAfter: 3 });
    s.addNotes("The code is a working platform. About 14,500 lines across the training scripts, the astraquant engine, the FastAPI server and the web terminal. 53 automated tests pass, including the critical safety scenarios: risk-limit rejection, kill switch, data-feed loss, duplicate orders and access control. Four commands reproduce everything: train, backtest, run the terminal, and test.");
  }

  // ====================== 12. CLOSING ======================
  pres.addSection({ title: "Closing" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Closing" });
    txt(s, "REVIEW 2 EXPECTED DELIVERABLES", { x: 0.6, y: 0.32, w: 9, h: 0.32, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, "Every Review 2 deliverable is built and working", { x: 0.6, y: 0.62, w: 9.5, h: 0.75, fontSize: 30, bold: true, color: W, fontFace: "Cambria", valign: "middle" });
    txt(s, "Thank you  ·  Questions?", { x: 9.4, y: 0.62, w: 3.3, h: 0.75, fontSize: 18, bold: true, color: HEX.mint, align: "right", valign: "middle", fontFace: "Cambria" });
    const dl = [
      ["Pre-processed dataset and selected features", "237,397 labelled stock-days, 62 frozen features in 7 groups", "Slides 2–3"],
      ["Developed ML / DL model", "6 learners + regime model + DQN; LightGBM + MLP + LSTM hybrid", "Slides 6–8"],
      ["Buy / Sell / Hold signals or trading decisions", "Daily TRADE / HOLD + monthly BUY / SELL / HOLD, with explanations", "Slide 9"],
      ["Model training and testing results", "Walk-forward 2023 → Oct 2026: AUC 0.53, 61% winning picks, Sharpe 4.8", "Slides 7, 8, 10"],
      ["Working Python implementation", "~14.5k lines, 53 passing tests, live web terminal", "Slide 11"],
    ];
    dl.forEach(([h, d, sl], i) => {
      const y = 1.65 + i * 0.98;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y, w: 12.1, h: 0.85, rectRadius: 0.08, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "deliverable " + (i + 1) });
      s.addImage({ data: ic.check, x: 0.82, y: y + 0.25, w: 0.35, h: 0.35, objectName: "tick " + (i + 1), altText: "done" });
      txt(s, h, { x: 1.4, y: y + 0.08, w: 7.0, h: 0.38, fontSize: 15, bold: true, color: "FBF7F0", valign: "middle" });
      txt(s, d, { x: 1.4, y: y + 0.46, w: 8.6, h: 0.32, fontSize: 12, color: "EFE6D6" });
      txt(s, sl, { x: 10.3, y, w: 2.2, h: 0.85, fontSize: 13, bold: true, color: HEX.mint, align: "right", valign: "middle" });
    });
    txt(s, "Next — Review 3: prediction metrics, profitability vs benchmarks, risk and cost stress, latency, backtest validation and the live demo.", { x: 0.6, y: 6.65, w: 12.1, h: 0.4, fontSize: 12, color: "C9BFA6", italic: true });
    s.addNotes("To close, each expected deliverable is mapped to where we showed it: the pre-processed dataset and features, the developed models, the trading signals, the training and testing results, and the working Python implementation. Review 3 will cover the full performance evaluation and the live demo. Thank you.");
  }

  const out = path.join(__dirname, "Lakshmi_Review2.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
