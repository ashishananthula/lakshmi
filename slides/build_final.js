// Lakshmi — final presentation: all three reviews in 10 slides. Numbers come from pretest/results and outputs/stats.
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
  pres.title = "Lakshmi — Final Presentation";
  pres.author = "Team Lakshmi";
  pres.subject = "Final presentation: problem, data, models, prediction, profit, risk and costs, latency, validation, live demo, innovation";
  pres.company = "AstraQuant X 2026 - PS16";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  pres.defineSlideMaster({ title: "DARK_TITLE", background: { color: HEX.navy }, objects: [] });
  pres.defineSlideMaster({
    title: "CONTENT", background: { color: HEX.bg }, margin: [0.5, 0.6, 0.6, 0.6],
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.32, w: 12.1, h: 0.32, fontSize: 12, bold: true, color: C.accent1, margin: 0, charSpacing: 1 }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.62, w: 12.1, h: 0.75, fontSize: 30, bold: true, color: C.text2, fontFace: "Cambria", margin: 0, valign: "middle", align: "left" }, text: "" } },
      { text: { text: "Lakshmi  ·  PS16  ·  Final presentation", options: { x: 0.6, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } },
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

  const FIG = path.join(__dirname, "r3_figs");
  const SHOT = path.join(__dirname, "..", "review2", "06_code_implementation_functional_progress", "outputs", "screenshots");
  const ix = { trophy: await icon(fa.FaTrophy, W), rupee: await icon(fa.FaRupeeSign, W) };
  const stat = (s, x, y, w, h, v, l, sub) => {
    card(s, x, y, w, h, HEX.navy, "stat " + l);
    txt(s, v, { x: x + 0.2, y: y + 0.08, w: w - 0.3, h: 0.62, fontSize: 28, bold: true, color: HEX.mint, fontFace: "Cambria", valign: "middle" });
    txt(s, l, { x: x + 0.2, y: y + 0.7, w: w - 0.3, h: 0.3, fontSize: 12.5, bold: true, color: "FBF7F0" });
    if (sub) txt(s, sub, { x: x + 0.2, y: y + 1.0, w: w - 0.3, h: 0.3, fontSize: 11, color: "D8CDB8" });
  };
  const bl = (arr) => arr.map((t, i) => ({ text: t, options: { bullet: { indent: 14 }, breakLine: i < arr.length - 1 } }));
  const g = (t) => ({ text: t, o: { bold: true, color: "2F5A4C" } });

  const label = (s, t, x, y, w) => txt(s, t, { x, y, w, h: 0.32, fontSize: 14, bold: true, color: C.text2 });

  // ====================== 1. TITLE ======================
  pres.addSection({ title: "Opening" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Opening" });
    s.addImage({ path: path.join(__dirname, "lakshmi_logo.png"), x: 9.05, y: 0.6, w: 3.55, h: 3.33, objectName: "Lakshmi logo", altText: "Lakshmi logo: bull and lotus",
      shadow: { type: "outer", angle: 90, blur: 12, offset: 4, color: "000000", opacity: 0.35 } });
    txt(s, "PS16  ·  AI-POWERED ALGORITHMIC TRADING PLATFORM\nFOR THE INDIAN STOCK MARKET", { x: 0.8, y: 0.9, w: 7.9, h: 0.75, fontSize: 14, bold: true, color: HEX.mint, charSpacing: 1, valign: "bottom" });
    txt(s, "Lakshmi", { x: 0.8, y: 1.75, w: 7.9, h: 1.2, fontSize: 66, bold: true, color: W, fontFace: "Cambria" });
    txt(s, "A cost-aware, regime-aware AI trading platform for NSE equities that stays profitable after real Indian trading costs.", { x: 0.8, y: 3.0, w: 7.9, h: 1.0, fontSize: 20, color: "EFE6D6" });
    txt(s, "AstraQuant X 2026  ·  Department of Mathematics, KL University Hyderabad  ·  Final presentation", { x: 0.8, y: 4.15, w: 8.2, h: 0.35, fontSize: 13, color: "C9BFA6" });
    const jr = [["REVIEW 1 · DESIGN", "Problem, data, literature, maths and architecture", "Slides 2–4"],
      ["REVIEW 2 · BUILD", "Six learners, regime model and RL agent, trained walk-forward", "Slides 3–5"],
      ["REVIEW 3 · PROVE", "Profit, risk, costs, latency, validation and live demo", "Slides 5–10"]];
    jr.forEach(([h, d, m], i) => {
      const x = 0.8 + i * 3.97, y = 4.95;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 3.77, h: 1.75, rectRadius: 0.1, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "journey " + (i + 1) });
      txt(s, h, { x: x + 0.22, y: y + 0.18, w: 3.4, h: 0.32, fontSize: 13, bold: true, color: HEX.mint, charSpacing: 1 });
      txt(s, d, { x: x + 0.22, y: y + 0.55, w: 3.4, h: 0.75, fontSize: 13.5, color: "FBF7F0" });
      txt(s, m, { x: x + 0.22, y: y + 1.32, w: 3.4, h: 0.3, fontSize: 11.5, color: "C9BFA6" });
      if (i < 2) s.addText("›", { x: x + 3.77, y: y + 0.55, w: 0.2, h: 0.6, fontSize: 24, bold: true, color: HEX.mint, align: "center", valign: "middle", margin: 0 });
    });
    s.addNotes("Lakshmi is an AI trading platform for Indian equities built around one question: does the model still make money after real costs, risk and latency? This final presentation brings the three reviews together. Review 1 designed the problem, data and methodology. Review 2 built and trained the models. Review 3 proved the results: profit, risk, costs, speed, validation and a live platform.");
  }

  // ====================== 2. PROBLEM ======================
  {
    const s = content("Opening", "PROBLEM AND MARKET RELEVANCE", "Accurate models can still lose money after costs");
    card(s, 0.6, 1.55, 7.0, 2.3, HEX.navy, "problem");
    txt(s, "PROBLEM STATEMENT", { x: 0.85, y: 1.7, w: 6.5, h: 0.3, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, "Most trading algorithms are built to maximise prediction accuracy. In live trading, costs, slippage, regime shifts and latency erase the small edge, so a 55%-accurate model can still lose money.",
      { x: 0.85, y: 2.05, w: 6.5, h: 1.0, fontSize: 14, color: "FBF7F0" });
    txt(s, "Our goal: using only data known before 09:15 IST, choose the stocks and capital that maximise risk-adjusted return after all costs, with no leverage, a drawdown limit and sub-millisecond decisions.",
      { x: 0.85, y: 3.05, w: 6.5, h: 0.75, fontSize: 12, color: "D8CDB8", italic: true });
    const st = [["93%", "of individual F&O traders lost money, FY22–FY24 (SEBI study, 2024)"], ["0.6 vs 6 bps", "our pre-test: 5-minute ML edge per trade against the round-trip cost"],
      ["−9.8%", "a published FinBERT news strategy re-tested on NSE (paper claimed +123%)"]];
    st.forEach(([v, l], i) => {
      const y = 1.55 + i * 0.8;
      card(s, 7.85, y, 4.85, 0.7, HEX.panel, "evidence " + (i + 1));
      txt(s, v, { x: 8.0, y, w: 1.75, h: 0.7, fontSize: 20, bold: true, color: HEX.red, fontFace: "Cambria", valign: "middle" });
      txt(s, l, { x: 9.75, y, w: 2.85, h: 0.7, fontSize: 10.5, color: HEX.ink, valign: "middle" });
    });
    label(s, "How Lakshmi answers it", 0.6, 4.1, 8);
    const pil = [[ic.brain, "Predict", "ML and deep-learning models rank every stock before the open from price, delivery, F&O, filings and results data."],
      [ic.bal, "Decide after cost", "Models learn the return after STT, fees, GST, stamp duty and slippage, so a 'right' prediction is a profitable trade."],
      [ic.shield, "Control risk", "Regime detection and an RL agent scale the capital used each day; no leverage; independent risk gate and kill switch."],
      [ic.bolt, "Execute fast", "Trees compiled with numba and networks in NumPy: the whole market is scored in milliseconds, before the open."]];
    pil.forEach(([im, h, d], i) => {
      const x = 0.6 + i * 3.06;
      card(s, x, 4.5, 2.9, 2.2, HEX.panel, "pillar " + h);
      dot(s, im, x + 0.18, 4.65, 0.5, i % 2 ? HEX.amber : HEX.teal, h);
      txt(s, h, { x: x + 0.8, y: 4.65, w: 2.0, h: 0.5, fontSize: 15, bold: true, color: C.text2, valign: "middle" });
      txt(s, d, { x: x + 0.18, y: 5.25, w: 2.6, h: 1.4, fontSize: 12.5, color: HEX.ink });
    });
    s.addNotes("The problem. Algorithms are usually judged on accuracy, but in live markets costs, slippage, regime changes and latency remove the small statistical edge. SEBI found 93 percent of individual F&O traders lost money. Our own pre-tests showed a 5-minute ML edge of 0.6 basis points against a 6 basis point round-trip cost, and a published news strategy lost money when re-tested on NSE. So Lakshmi is judged on net profit, risk and speed, and is designed in four parts: predict, decide after cost, control risk and execute fast.");
  }

  // ====================== 3. DATA & FEATURES ======================
  pres.addSection({ title: "Data and models" });
  {
    const s = content("Data and models", "DATASET, PREPROCESSING AND FEATURES", "Five years of NSE data turned into 62 leak-free features");
    const k = [["495", "NIFTY 500 stocks"], ["~229 M", "1-minute OHLCV bars"], ["Oct 2021 – Oct 2026", "five years of sessions"], ["237,397", "labelled stock-days"]];
    k.forEach(([v, l], i) => {
      const x = 0.6 + i * 3.07;
      card(s, x, 1.5, 2.92, 1.0, HEX.navy, "kpi " + l);
      txt(s, v, { x: x + 0.18, y: 1.55, w: 2.65, h: 0.55, fontSize: i === 2 ? 19 : 24, bold: true, color: HEX.mint, fontFace: "Cambria", valign: "middle" });
      txt(s, l, { x: x + 0.18, y: 2.1, w: 2.65, h: 0.3, fontSize: 12, color: "FBF7F0" });
    });
    label(s, "62 features in 7 groups, all known before the open", 0.6, 2.72, 7.2);
    table(s, [["Group", "#", "Examples"],
      ["Price & volatility", "24", "1–5 day returns, range, 20-day high distance, σ, cross-sectional ranks"],
      ["Delivery & volume", "6", "Delivery %, relative quantity, trades and trade size"],
      ["Derivatives (F&O)", "8", "OI change, futures and option volume, put–call ratio, basis"],
      ["Corporate filings", "13", "Material and results filings, tone, order wins"],
      ["Fundamentals", "4", "Profit and revenue growth, loss flag, age of results"],
      ["Results calendar", "3", "Days to and since results, results-today flag"],
      ["Bulk & block deals", "4", "Deal count, block-deal flag, net direction"]],
      { x: 0.6, y: 3.1, w: 7.2, colW: [1.85, 0.45, 4.9], rowH: 0.42 }, HEX.navy, 11);
    card(s, 8.05, 2.72, 4.65, 4.13, HEX.panel, "pipeline");
    txt(s, "PREPROCESSING PIPELINE", { x: 8.28, y: 2.85, w: 4.2, h: 0.3, fontSize: 12, bold: true, color: C.accent1, charSpacing: 1 });
    txt(s, bl(["Clean: a stray one-stock session (13 Aug 2022) and split jumps removed", "Align: every feature uses only data known before 09:08 IST",
      "Liquidity screen: only tradeable stocks each day", "Impute and scale on training years only; clip to ±6σ",
      "LSTM input: last 5 days × 24 price features", "Label: return after costs; class 1 if it is positive"]),
      { x: 8.28, y: 3.2, w: 4.25, h: 2.3, fontSize: 11.5, color: HEX.ink, paraSpaceAfter: 4 });
    txt(s, "WHAT THE STATISTICS SAID", { x: 8.28, y: 5.55, w: 4.2, h: 0.3, fontSize: 12, bold: true, color: C.accent1, charSpacing: 1 });
    txt(s, "Returns are stationary but fat-tailed (3σ days 1.4% vs 0.27%). Volatility clusters: GARCH persistence 0.95, half-life 13 days. So we use ranks, robust trees and empirical risk.",
      { x: 8.28, y: 5.88, w: 4.25, h: 0.92, fontSize: 11, color: HEX.ink });
    s.addNotes("The data: 495 NIFTY 500 stocks, about 229 million one-minute bars over five years, plus daily bars, delivery, F&O, filings, results and deals. Preprocessing removes data errors, aligns every feature to what was known before 09:08, screens for liquidity, and fits scaling only on training years. The label is the return after costs. We built 62 features in 7 groups; price behaviour leads. Statistical tests showed returns are stationary but fat-tailed with clustered volatility, which is why we use ranks, robust trees and empirical risk measures.");
  }

  // ====================== 4. MODELS & ARCHITECTURE ======================
  {
    const s = content("Data and models", "MODELS AND ARCHITECTURE", "An ML + DL + RL stack that decides before the open");
    const fl = [[ic.db, "Data", "1-min and daily bars, delivery, F&O, filings"], [ic.layer, "Features", "62 causal features, 7 groups"],
      [ic.brain, "ML + DL hybrid", "LightGBM, MLP and LSTM rank every stock"], [ic.robot, "Regime + RL", "Jump Model / HMM and a DQN size the capital"],
      [ic.shield, "Risk gate", "Limits, costs, kill switch"], [ic.desktop, "Platform", "FastAPI, WebSocket, web terminal"]];
    fl.forEach(([im, h, d], i) => {
      const x = 0.6 + i * 2.04;
      card(s, x, 1.5, 1.86, 1.75, i === 2 || i === 3 ? HEX.navy : HEX.panel, "flow " + h);
      dot(s, im, x + 0.68, 1.62, 0.5, i === 2 || i === 3 ? HEX.amber : HEX.teal, h);
      txt(s, h, { x: x + 0.1, y: 2.17, w: 1.66, h: 0.32, fontSize: 13, bold: true, color: i === 2 || i === 3 ? W : C.text2, align: "center" });
      txt(s, d, { x: x + 0.1, y: 2.5, w: 1.66, h: 0.7, fontSize: 10.5, color: i === 2 || i === 3 ? "D8CDB8" : HEX.ink, align: "center" });
      if (i < 5) s.addText("›", { x: x + 1.86, y: 2.0, w: 0.18, h: 0.5, fontSize: 20, bold: true, color: HEX.amber, align: "center", valign: "middle", margin: 0 });
    });
    label(s, "Eight trained components", 0.6, 3.45, 7.2);
    table(s, [["Component", "Family", "Role"],
      ["Logistic Regression", "ML baseline", "Benchmark every model must beat"],
      ["Random Forest · XGBoost", "ML", "Comparison learners"],
      [{ text: "LightGBM", o: { bold: true, color: "2F5A4C" } }, "ML · boosting", "Core ranker; learns the net return"],
      [{ text: "MLP · LSTM", o: { bold: true, color: "2F5A4C" } }, "Deep learning", "Non-linear and 5-day sequence patterns"],
      ["Jump Model / HMM", "Regime", "Labels calm and stressed markets"],
      [{ text: "DQN agent", o: { bold: true, color: "2F5A4C" } }, "Reinforcement learning", "Uses 25 / 50 / 75 / 100% of capital"]],
      { x: 0.6, y: 3.83, w: 7.2, colW: [2.3, 1.9, 3.0], rowH: 0.375 }, HEX.navy, 11.5);
    card(s, 8.05, 3.45, 4.65, 3.4, HEX.panel, "maths");
    txt(s, "THE MATHS IN THREE LINES", { x: 8.28, y: 3.58, w: 4.2, h: 0.3, fontSize: 12, bold: true, color: C.accent1, charSpacing: 1 });
    const eq = [["Objective", "max E[ ln(1 + Rₚ) ],  Σ|wᵢ| ≤ 1,  MDD ≤ limit,  Rₚ = Σ wᵢ rᵢ − c"],
      ["Hybrid score", "s = 0.50·rank(LightGBM) + 0.25·rank(MLP) + 0.25·rank(LSTM)"],
      ["RL sizing", "Q ← Q + α[r + γ·max Q(s′,a′) − Q],  r = ln(1 + a·R)"]];
    eq.forEach(([h, e], i) => {
      const y = 3.98 + i * 0.95;
      txt(s, h, { x: 8.28, y, w: 4.2, h: 0.28, fontSize: 12, bold: true, color: C.text2 });
      txt(s, e, { x: 8.28, y: y + 0.3, w: 4.25, h: 0.55, fontSize: 11.5, color: HEX.ink, fontFace: "Cambria" });
    });
    txt(s, "Capital is split 50% to the AI intraday model and 50% to a momentum rule with a 200-day moving-average filter. Walk-forward retraining every year.",
      { x: 0.6, y: 6.58, w: 7.2, h: 0.36, fontSize: 10, color: HEX.muted, italic: true });
    s.addNotes("The architecture. Data flows into a causal feature engine. Three models, LightGBM, an MLP and an LSTM, rank every stock and their ranks are blended 50, 25, 25. Regime models detect stressed markets and a DQN agent decides how much capital to use, with a Kelly log-growth reward. An independent risk gate checks every order before the platform executes it. Logistic regression, random forest and XGBoost are trained as comparison learners. The objective is expected log growth after costs with no leverage and a drawdown limit.");
  }

  // ====================== 5. PREDICTION ======================
  pres.addSection({ title: "Results" });
  {
    const s = content("Results", "PREDICTION RESULTS", "Ranking skill, not accuracy, is what earns money");
    table(s, [["Model", "Accuracy", "Precision", "Recall", "F1", "ROC-AUC", "Rank IC", "IC t"],
      ["Always predict profit (naive)", "51.9%", "51.9%", "100%", "0.683", "0.500", "0.000", "–"],
      ["Logistic Regression", "53.4%", "54.3%", "64.4%", "0.589", "0.542", "0.057", "13.6"],
      ["Random Forest", g("53.7%"), "54.3%", g("68.7%"), g("0.606"), g("0.546"), "0.068", "15.8"],
      ["XGBoost", "53.6%", "54.2%", "67.3%", "0.601", "0.545", "0.062", "17.2"],
      ["LightGBM", "52.9%", "54.0%", "61.5%", "0.575", "0.535", "0.059", "16.8"],
      ["MLP", "53.6%", g("54.5%"), "64.0%", "0.589", "0.545", "0.069", "17.2"],
      ["LSTM", "53.3%", "54.5%", "61.2%", "0.577", "0.544", "0.063", "15.5"],
      [{ text: "Hybrid (deployed)", o: { bold: true, color: "2F5A4C" } }, "ranker", "–", "–", "–", "–", g("0.071"), g("18.3")]],
      { x: 0.6, y: 1.5, w: 7.6, colW: [2.4, 0.78, 0.78, 0.7, 0.62, 0.8, 0.77, 0.75], rowH: 0.4, align: "left" }, HEX.navy, 11);
    s.addChart(pres.charts.BAR, [{ name: "Average net return (bps)", labels: ["1 low", "2", "3", "4", "5", "6", "7", "8", "9", "10 high"],
      values: [-10.5, -4.1, -1.0, 0.5, 2.9, 4.9, 9.9, 12.1, 17.0, 27.7] }],
      Object.assign({ x: 8.4, y: 1.45, w: 4.35, h: 3.3, barDir: "col", chartColors: [HEX.teal], showTitle: true, title: "Net return per trade by score decile (bps)",
        showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", showLegend: false, valAxisMinVal: -15, valAxisMaxVal: 35, valAxisMajorUnit: 10, objectName: "decile chart" }, chartText,
        { dataLabelFontSize: 9, catAxisLabelFontSize: 9, catAxisLabelPos: "low" }));
    const pts = [[ic.search, "What is predicted", "Class 1 = the trade makes money after costs; 188,098 unseen rows per model, 51.9% class 1."],
      [ic.bal, "Statistically significant", "Daily rank IC t-statistic 13.6 to 18.3 over 943 days; above 2 is significant. Positive in every year."],
      [ic.chart, "Ranking pays", "Top 10% of scores earn +27.7 bps per trade, bottom 10% lose 10.5 bps. 60.8% of trades taken were profitable."]];
    pts.forEach(([im, h, d], i) => {
      const x = 0.6 + i * 4.1;
      card(s, x, 5.4, 3.9, 1.45, HEX.panel, "point " + h);
      dot(s, im, x + 0.18, 5.55, 0.5, i === 1 ? HEX.amber : HEX.teal, h);
      txt(s, h, { x: x + 0.82, y: 5.52, w: 2.95, h: 0.5, fontSize: 13.5, bold: true, color: C.text2, valign: "middle" });
      txt(s, d, { x: x + 0.2, y: 6.08, w: 3.55, h: 0.72, fontSize: 11, color: HEX.ink });
    });
    s.addNotes("Prediction results on unseen data. Each model makes 188,098 out-of-sample predictions of whether a trade makes money after costs. All six beat the naive baseline on accuracy, precision and AUC. Accuracy around 53 percent is realistic for daily stock prediction; what matters is ranking. The rank IC has a t-statistic of 14 to 18, and the deployed hybrid has the highest IC, 0.071. The decile chart shows returns rise steadily with the score, from minus 10.5 to plus 27.7 basis points.");
  }

  // ====================== 6. PROFITABILITY ======================
  {
    const s = content("Results", "PROFITABILITY", "₹10 lakh became ₹1.38 crore in four unseen years");
    s.addImage({ path: path.join(FIG, "equity.png"), x: 0.6, y: 1.5, w: 6.75, h: 3.53, objectName: "equity curve", altText: "Growth of 10 lakh rupees: platform, AI model, momentum rule and benchmark" });
    table(s, [["After all costs", "Platform", "AI model", "Momentum", "Benchmark"],
      ["Net profit on ₹10 L", g("₹1.28 Cr"), "₹2.41 Cr", "₹14.7 L", "₹12.6 L"],
      ["ROI", g("1,280%"), "2,413%", "147%", "126%"],
      ["CAGR", g("101.7%"), "136.7%", "27.3%", "24.4%"],
      ["Sharpe ratio", g("5.69"), "4.76", "1.22", "1.38"],
      ["Sortino ratio", g("8.90"), "9.55", "1.39", "1.63"],
      ["Winning days", g("65.5%"), "61.2%", "58.9%", "60.1%"]],
      { x: 7.55, y: 1.5, w: 5.17, colW: [1.47, 0.9, 0.85, 0.95, 1.0], rowH: 0.5 }, HEX.navy, 11);
    table(s, [["Unseen year", "2023", "2024", "2025", "2026 (to Oct)"],
      ["Platform return", g("+99%"), g("+74%"), g("+106%"), g("+93%")],
      ["Benchmark return", "+60%", "+33%", "+6%", "0%"]],
      { x: 0.6, y: 5.22, w: 6.75, colW: [2.15, 1.05, 1.05, 1.05, 1.45], rowH: 0.38 }, HEX.navy, 11.5);
    const k = [["7,277", "AI trades"], ["60.8%", "profitable"], ["1.53", "profit factor"], ["43 / 46", "months in profit"]];
    k.forEach(([v, l], i) => {
      const x = 7.55 + (i % 2) * 2.62, y = 5.22 + Math.floor(i / 2) * 0.62;
      card(s, x, y, 2.55, 0.55, HEX.panel, "kpi " + l);
      txt(s, v, { x: x + 0.12, y, w: 1.2, h: 0.55, fontSize: 17, bold: true, color: C.text2, fontFace: "Cambria", valign: "middle" });
      txt(s, l, { x: x + 1.3, y, w: 1.2, h: 0.55, fontSize: 10.5, color: HEX.muted, valign: "middle" });
    });
    txt(s, "Platform = 50% AI model (hybrid with RL sizing) + 50% momentum rule. Benchmark = equal-weight NIFTY 500, buy and hold. 943 trading days, 2 Jan 2023 – 29 Oct 2026. Sharpe annualised with 252 days.",
      { x: 0.6, y: 6.5, w: 12.1, h: 0.4, fontSize: 10.5, color: HEX.muted, italic: true });
    s.addNotes("Profitability. Ten lakh rupees on 2 January 2023 became 1.38 crore by 29 October 2026, all on years the models never saw, and after all costs. That is a net profit of 1.28 crore, ROI 1,280 percent, CAGR 101.7 percent and a Sharpe ratio of 5.69 against 1.38 for buy and hold. The platform made money in every unseen year, including 2025 and 2026 when the benchmark was flat. 60.8 percent of trades were profitable and 43 of 46 months ended in profit.");
  }

  // ====================== 7. RISK & COSTS ======================
  {
    const s = content("Results", "RISK, TRANSACTION COSTS AND SLIPPAGE", "Worst fall 5.2% against 22%, after every charge");
    s.addImage({ path: path.join(FIG, "drawdown.png"), x: 0.6, y: 1.5, w: 5.6, h: 2.8, objectName: "drawdown chart", altText: "Drawdown of the platform against the benchmark" });
    table(s, [["Risk measure", "Platform", "Benchmark"],
      ["Maximum drawdown", g("5.2%"), "22.0%"],
      ["Annual volatility", g("12.5%"), "16.8%"],
      ["Worst single day", g("−4.6%"), "−7.2%"],
      ["Calmar ratio", g("19.4"), "1.1"],
      ["Daily VaR 95% / CVaR 95%", "−0.89% / −1.41%", "–"],
      ["Monte Carlo (10,000 paths)", "median DD 4.2%", "–"]],
      { x: 6.85, y: 1.5, w: 5.85, colW: [2.65, 1.8, 1.4], rowH: 0.37 }, HEX.navy, 11);
    label(s, "Costs inside every trade", 0.6, 4.4, 5.9);
    table(s, [["Charge", "Rule"],
      ["Brokerage", "min(₹20, 0.03%) per order"],
      ["STT · Stamp duty", "0.025% sell · 0.003% buy"],
      ["Exchange · SEBI · GST", "0.00297% · ₹10/crore · 18%"],
      [{ text: "Intraday round trip", o: { bold: true } }, { text: "10.6 bps (₹66 on ₹62,500)", o: { bold: true } }]],
      { x: 0.6, y: 4.75, w: 6.0, colW: [2.3, 3.7], rowH: 0.34 }, HEX.navy, 10.5);
    label(s, "Slippage stress on the AI model (extra cost per side)", 6.85, 4.4, 5.9);
    table(s, [["Extra slippage", "Base", "+5 bps", "+10 bps", "+20 bps"],
      ["CAGR", "136.7%", "92.0%", "55.7%", "2.3%"],
      ["Sharpe ratio", "4.76", "3.63", g("2.50"), "0.21"],
      ["Maximum drawdown", "6.5%", "7.7%", "11.6%", "34.3%"]],
      { x: 6.85, y: 4.75, w: 5.85, colW: [1.85, 1.0, 1.0, 1.0, 1.0], rowH: 0.34 }, HEX.navy, 10.5);
    txt(s, "Controls: DQN sizing (volatility 21.1% → 18.5%), regime filter, independent risk gate, kill switch. Still beats the benchmark at +10 bps of slippage.",
      { x: 0.6, y: 6.68, w: 12.1, h: 0.3, fontSize: 10.5, color: HEX.muted, italic: true });
    s.addNotes("Risk and costs. The worst fall from a peak was 5.2 percent against 22 for the benchmark, with lower volatility and a Calmar ratio of 19. Daily value at risk at 95 percent is 0.89 percent, and 10,000 Monte Carlo paths give a median drawdown of 4.2 percent. Every trade pays brokerage, STT, exchange and SEBI fees, stamp duty and GST, about 10.6 basis points per intraday round trip. In the slippage stress test the strategy still beats the benchmark with 10 extra basis points per side and breaks even near 20.");
  }

  // ====================== 8. LATENCY ======================
  {
    const s = content("Results", "EFFICIENCY AND LATENCY", "The whole market is scored in 3.2 ms; the decision takes 41 µs");
    label(s, "Inference latency, measured live (1,000 timed runs per stage)", 0.6, 1.5, 6.4);
    table(s, [["Stage", "Median", "99th pct."],
      ["One stock, LightGBM", "19 µs", "24 µs"],
      ["One stock, all three models", "161 µs", "294 µs"],
      ["RL position sizing (DQN)", "22 µs", "35 µs"],
      ["Decision at the open: select, size, quantity", g("41 µs"), "52 µs"],
      ["Whole market: all models + decision", g("3.2 ms"), "4.1 ms"]],
      { x: 0.6, y: 1.88, w: 6.4, colW: [4.1, 1.1, 1.2], rowH: 0.44 }, HEX.navy, 12);
    label(s, "Original vs optimised engine, 30 unseen days", 7.2, 1.5, 5.5);
    table(s, [["Measure", "Original", "Optimised"],
      ["Time per day, whole market", "17.9 ms", g("3.9 ms")],
      ["Speed-up", "–", g("4.6×")],
      ["Identical picks and capital", "–", g("30 of 30 days")],
      ["Share of the 7 min before open", "–", g("0.001%")]],
      { x: 7.2, y: 1.88, w: 5.5, colW: [2.85, 1.15, 1.5], rowH: 0.44 }, HEX.navy, 12);
    txt(s, "How: LightGBM trees compiled with numba; MLP, LSTM and DQN rewritten as plain NumPy matrix maths. Same trained weights.",
      { x: 7.2, y: 4.15, w: 5.5, h: 0.5, fontSize: 11, color: HEX.muted, italic: true });
    label(s, "Training time and throughput", 0.6, 4.65, 6.4);
    table(s, [["Model", "LightGBM", "MLP", "LSTM", "Hybrid"],
      ["Training, all 4 folds", "14.4 s", "24.9 s", "33.1 s", "–"],
      ["Predictions per second", "277,000", "1,049,000", "163,000", "69,000"]],
      { x: 0.6, y: 5.03, w: 8.2, colW: [2.6, 1.3, 1.5, 1.3, 1.5], rowH: 0.42 }, HEX.navy, 11.5);
    card(s, 9.0, 5.03, 3.7, 1.82, HEX.panel, "environment");
    txt(s, "CONSISTENT ENVIRONMENT", { x: 9.2, y: 5.14, w: 3.4, h: 0.28, fontSize: 11.5, bold: true, color: C.accent1, charSpacing: 1 });
    txt(s, bl(["Intel Core i5-1340P laptop, no GPU", "Windows 11, Python 3.11, one process", "200 warm-up runs, then 1,000 timed", "Median and 99th percentile"]),
      { x: 9.2, y: 5.48, w: 3.4, h: 1.3, fontSize: 11.5, color: HEX.ink, paraSpaceAfter: 3 });
    txt(s, "All four models together are 1.35 MB. Run it live: review3\\LATENCY_TEST (on the charger). Timings vary a little between runs.",
      { x: 0.6, y: 6.38, w: 8.2, h: 0.45, fontSize: 11, color: HEX.muted, italic: true });
    s.addNotes("Latency, measured live on one laptop CPU with no GPU: 200 warm-up runs, then 1,000 timed runs per stage with a nanosecond clock, reporting the median and 99th percentile. One stock through LightGBM takes about 19 microseconds. The whole market through all three models plus the decision takes about 3.2 milliseconds; the decision step alone takes 41 microseconds. The optimised engine is 4.6 times faster than the original and gives identical picks on 30 of 30 unseen days.");
  }

  // ====================== 9. VALIDATION & DEMO ======================
  pres.addSection({ title: "Validation and demo" });
  {
    const s = content("Validation and demo", "BACKTEST VALIDATION AND LIVE DEMO", "Every number is out of sample, and the platform runs live");
    const yrs = ["2022", "2023", "2024", "2025", "2026"];
    label(s, "Expanding-window walk-forward", 0.6, 1.5, 6.0);
    for (let k = 0; k < 4; k++) {
      const y = 1.88 + k * 0.36;
      yrs.forEach((yr, j) => {
        let fill = "E6DCCB", tc = HEX.muted, lab = "";
        if (j <= k) { fill = "A8C0B2"; tc = HEX.ink; lab = "train " + yr; }
        if (j === k + 1) { fill = HEX.amber; tc = W; lab = "test " + yr; }
        s.addShape(pres.shapes.RECTANGLE, { x: 0.6 + j * 1.2, y, w: 1.14, h: 0.3, fill: { color: fill }, line: { color: HEX.bg }, objectName: `fold ${k + 1} ${yr}` });
        if (lab) txt(s, lab, { x: 0.6 + j * 1.2, y, w: 1.14, h: 0.3, fontSize: 10, color: tc, align: "center", valign: "middle", bold: j === k + 1 });
      });
    }
    const chk = [["No look-ahead", "Features use only data known before 09:08; scalers refit inside each fold."],
      ["Tuning kept away from the test", "Grid tuned on 2023 only; chosen for regularisation, not the best backtest."],
      ["Reproduced and cross-checked", "Live re-training gives the same metrics; fast and reference engines agree on 30 of 30 days; 53 of 53 tests pass."],
      ["Limits stated", "Today's NIFTY 500 list (survivorship bias); simulated fills."]];
    chk.forEach(([h, d], i) => {
      const y = 3.42 + i * 0.86, col = i === 3 ? HEX.red : HEX.teal;
      card(s, 0.6, y, 5.95, 0.78, i === 3 ? "F1E3D6" : HEX.panel, "check " + h);
      s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y, w: 0.09, h: 0.78, fill: { color: col }, line: { color: col }, objectName: "check bar " + (i + 1) });
      txt(s, h, { x: 0.85, y: y + 0.05, w: 5.6, h: 0.28, fontSize: 12.5, bold: true, color: C.text2 });
      txt(s, d, { x: 0.85, y: y + 0.34, w: 5.6, h: 0.42, fontSize: 10.5, color: HEX.ink });
    });
    const shots = [["01_dashboard.jpg", "Dashboard"], ["02_live_ai_signals.jpg", "Live AI signals"], ["05_risk_management.jpg", "Risk and kill switch"], ["03_ai_intelligence.jpg", "TreeSHAP reasons"]];
    shots.forEach(([f, cap], i) => {
      const x = 6.85 + (i % 2) * 2.95, y = 1.5 + Math.floor(i / 2) * 1.98;
      s.addShape(pres.shapes.RECTANGLE, { x: x - 0.02, y: y - 0.02, w: 2.89, h: 1.66, fill: { color: W }, line: { color: HEX.line, width: 1 }, objectName: "frame " + (i + 1) });
      s.addImage({ path: path.join(SHOT, f), x, y, w: 2.85, h: 1.62, objectName: "screenshot " + cap, altText: cap });
      txt(s, cap, { x, y: y + 1.65, w: 2.85, h: 0.28, fontSize: 11, bold: true, color: C.text2, align: "center" });
    });
    card(s, 6.85, 5.5, 5.85, 1.35, HEX.navy, "run it");
    txt(s, "RUN IT LIVE", { x: 7.05, y: 5.58, w: 5.5, h: 0.28, fontSize: 11.5, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, [{ text: "start_terminal.cmd", options: { bold: true, color: W } }, { text: "  web terminal, 20 pages, 110 endpoints", options: { breakLine: true } },
      { text: "review3\\BACKTEST_REPORT", options: { bold: true, color: W } }, { text: "  full 4-year report + PDF", options: { breakLine: true } },
      { text: "review3\\LATENCY_TEST", options: { bold: true, color: W } }, { text: "  live latency proof in about 20 s" }],
      { x: 7.05, y: 5.9, w: 5.55, h: 0.9, fontSize: 11, color: "D8CDB8", fontFace: "Consolas", paraSpaceAfter: 2 });
    s.addNotes("Validation. Each year is predicted by models trained only on earlier years, so all results are out of sample. No feature uses information after 09:08, tuning used 2023 only, live re-training reproduces the metrics, and the fast and reference engines agree exactly. We also state the limits: survivorship bias and simulated fills. The platform is a working system: a web terminal with live signals, TreeSHAP explanations, a risk page with a kill switch, and one-command backtest and latency tests we can run now.");
  }

  // ====================== 10. INNOVATION & CLOSE ======================
  pres.addSection({ title: "Closing" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Closing" });
    txt(s, "INNOVATION AND SUMMARY", { x: 0.6, y: 0.32, w: 9, h: 0.32, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, "Six ideas behind Lakshmi", { x: 0.6, y: 0.62, w: 9.2, h: 0.75, fontSize: 30, bold: true, color: W, fontFace: "Cambria", valign: "middle" });
    txt(s, "Thank you  ·  Questions?", { x: 9.4, y: 0.62, w: 3.3, h: 0.75, fontSize: 18, bold: true, color: HEX.mint, align: "right", valign: "middle", fontFace: "Cambria" });
    const inn = [[ic.bal, "Cost-aware target", "Models learn the return after Indian charges, not the raw price move.", "60.8% of trades profitable"],
      [ic.layer, "ML + DL hybrid by rank", "LightGBM, MLP and LSTM blended 50 / 25 / 25; they disagree, so the blend is steadier.", "Highest rank IC 0.071"],
      [ic.robot, "RL agent sizes capital", "A DQN with a Kelly log-growth reward picks how much capital to use each day.", "Volatility 21.1% → 18.5%"],
      [ic.search, "Every signal explained", "Exact TreeSHAP values show what pushed each stock up or down.", "No black box"],
      [ic.bolt, "Microsecond inference", "Numba trees and NumPy networks; same picks as the original engine.", "Whole market in 3.2 ms"],
      [ic.shield, "Built like a trading desk", "Independent risk gate, kill switch, data checks, drift monitor, audit trail.", "53 of 53 tests pass"]];
    inn.forEach(([im, h, d, r], i) => {
      const x = 0.6 + (i % 3) * 4.07, y = 1.6 + Math.floor(i / 3) * 1.95;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 3.9, h: 1.8, rectRadius: 0.08, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "innovation " + (i + 1) });
      dot(s, im, x + 0.18, y + 0.17, 0.48, HEX.amber, h);
      txt(s, h, { x: x + 0.78, y: y + 0.15, w: 3.0, h: 0.52, fontSize: 14, bold: true, color: "FBF7F0", valign: "middle" });
      txt(s, d, { x: x + 0.2, y: y + 0.75, w: 3.55, h: 0.62, fontSize: 11, color: "D8CDB8" });
      txt(s, r, { x: x + 0.2, y: y + 1.38, w: 3.55, h: 0.32, fontSize: 12.5, bold: true, color: HEX.mint });
    });
    const sm = [["₹1.28 Cr", "net profit on ₹10 L"], ["5.69", "Sharpe vs 1.38"], ["5.2%", "max drawdown vs 22%"], ["3.2 ms", "whole-market decision"]];
    sm.forEach(([v, l], i) => {
      const x = 0.6 + i * 3.05;
      txt(s, v, { x, y: 5.4, w: 2.9, h: 0.55, fontSize: 22, bold: true, color: HEX.mint, fontFace: "Cambria", valign: "middle" });
      txt(s, l, { x, y: 5.95, w: 2.9, h: 0.3, fontSize: 12, color: "EFE6D6", valign: "middle" });
    });
    txt(s, "Next: point-in-time index membership, a live broker connection and order-book execution data. All figures are walk-forward, out of sample and after costs; backtests do not guarantee future returns.",
      { x: 0.6, y: 6.45, w: 12.1, h: 0.5, fontSize: 11, color: "C9BFA6", italic: true });
    s.addNotes("To close, six ideas set Lakshmi apart: a cost-aware learning target, a rank-blended ML and deep-learning hybrid, an RL agent that sizes capital, an explanation for every signal, microsecond inference in Python, and trading-desk safety controls. The result: 1.28 crore net profit on 10 lakh, Sharpe 5.69, a 5.2 percent maximum drawdown, and the whole market decided in about 3 milliseconds. Thank you; we are happy to take questions and run the live demo.");
  }

  const out = path.join(__dirname, "Lakshmi_Final.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
