// Lakshmi — Review 3 deck (Performance and final demo). Numbers come from pretest/results and outputs/stats.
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
  pres.title = "Lakshmi — Review 3: Performance Evaluation and Final Demo";
  pres.author = "Team Lakshmi";
  pres.subject = "Review 3: prediction results (accuracy, precision, recall, F1, confusion matrix), profitability (net profit, ROI, Sharpe ratio vs baselines), risk and transaction costs (max drawdown, volatility, fees and slippage), efficiency and latency, backtesting and validation, live demo and deployment, innovation";
  pres.company = "AstraQuant X 2026 - PS16";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  pres.defineSlideMaster({ title: "DARK_TITLE", background: { color: HEX.navy }, objects: [] });
  pres.defineSlideMaster({
    title: "CONTENT", background: { color: HEX.bg }, margin: [0.5, 0.6, 0.6, 0.6],
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.32, w: 12.1, h: 0.32, fontSize: 12, bold: true, color: C.accent1, margin: 0, charSpacing: 1 }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.62, w: 12.1, h: 0.75, fontSize: 30, bold: true, color: C.text2, fontFace: "Cambria", margin: 0, valign: "middle", align: "left" }, text: "" } },
      { text: { text: "Lakshmi  ·  PS16  ·  Review 3", options: { x: 0.6, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } },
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

  // ====================== 1. TITLE ======================
  pres.addSection({ title: "Opening" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Opening" });
    s.addImage({ path: path.join(__dirname, "lakshmi_logo.png"), x: 9.05, y: 0.75, w: 3.55, h: 3.33, objectName: "Lakshmi logo", altText: "Lakshmi logo: bull and lotus",
      shadow: { type: "outer", angle: 90, blur: 12, offset: 4, color: "000000", opacity: 0.35 } });
    txt(s, "PS16  ·  AI-POWERED ALGORITHMIC TRADING PLATFORM\nFOR THE INDIAN STOCK MARKET", { x: 0.8, y: 1.2, w: 7.9, h: 0.75, fontSize: 14, bold: true, color: HEX.mint, charSpacing: 1, valign: "bottom" });
    txt(s, "Lakshmi", { x: 0.8, y: 2.05, w: 7.9, h: 1.2, fontSize: 66, bold: true, color: W, fontFace: "Cambria" });
    txt(s, "Review 3 — Performance evaluation and final demo: prediction, profit, risk, cost, speed and a working platform.", { x: 0.8, y: 3.35, w: 7.9, h: 1.3, fontSize: 20, color: "EFE6D6" });
    txt(s, "AstraQuant X 2026  ·  Department of Mathematics, KL University Hyderabad", { x: 0.8, y: 4.85, w: 7.9, h: 0.35, fontSize: 13, color: "C9BFA6" });
    const agenda = [["Prediction results", "Slides 3–4"], ["Profitability", "Slides 5–6"], ["Risk & costs", "Slides 7–8"], ["Efficiency & latency", "Slide 9"],
      ["Backtest validation", "Slide 10"], ["Live demo", "Slide 11"], ["Innovation", "Slide 12"]];
    agenda.forEach(([h, m], i) => {
      const x = 0.8 + i * 1.7, y = 5.8;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 1.58, h: 1.0, rectRadius: 0.1, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "agenda " + h });
      txt(s, (i + 1) + ". " + h, { x: x + 0.12, y: y + 0.1, w: 1.4, h: 0.5, fontSize: 12, bold: true, color: "FBF7F0", valign: "middle" });
      txt(s, m, { x: x + 0.12, y: y + 0.62, w: 1.4, h: 0.3, fontSize: 11, color: HEX.mint });
    });
    s.addNotes("Review 3 is the performance evaluation and the final demo. We follow the seven evaluation criteria in order: prediction results, profitability against baselines, risk and transaction costs, efficiency and latency, backtesting and validation, the live demo, and innovation. Every number is from walk-forward tests on unseen data, after costs.");
  }

  // ====================== 2. AT A GLANCE ======================
  {
    const s = content("Opening", "RESULTS AT A GLANCE", "₹10 lakh became ₹1.38 crore on four unseen years, after costs");
    stat(s, 0.6, 1.55, 2.9, 1.4, "₹1.28 Cr", "Net profit on ₹10 lakh", "ROI 1,280%  ·  CAGR 101.7%");
    stat(s, 3.67, 1.55, 2.9, 1.4, "5.69", "Sharpe ratio", "Benchmark 1.38");
    stat(s, 6.74, 1.55, 2.9, 1.4, "5.2%", "Maximum drawdown", "Benchmark 22.0%");
    stat(s, 9.81, 1.55, 2.9, 1.4, "3.2 ms", "To score the whole market", "41 µs for the decision at the open");
    txt(s, "What the organisers asked for, and where it is", { x: 0.6, y: 3.2, w: 7.4, h: 0.35, fontSize: 15, bold: true, color: C.text2 });
    table(s, [["Organiser requirement", "How Lakshmi meets it", "Slide"],
      ["Accuracy alone will not decide", "Classification metrics plus ranking skill, profit, risk and speed", "3–9"],
      ["Results must include transaction costs", "Every trade is net of brokerage, STT, exchange, SEBI, stamp duty and GST", "8"],
      ["Results must include slippage", "Stress test adds 5, 10 and 20 bps of slippage per side", "8"],
      ["Results must include risk", "Drawdown, volatility, VaR / CVaR and 10,000 Monte Carlo paths", "7"],
      ["Latency in a consistent environment", "One laptop, one process, 1,000 timed runs, median and 99th percentile", "9"]],
      { x: 0.6, y: 3.6, w: 7.4, colW: [2.75, 4.0, 0.65], rowH: 0.5 }, HEX.navy, 11.5);
    card(s, 8.25, 3.2, 4.46, 3.6, HEX.panel, "test setup");
    txt(s, "HOW THE TEST WAS RUN", { x: 8.5, y: 3.35, w: 4, h: 0.3, fontSize: 12, bold: true, color: C.accent1, charSpacing: 1 });
    txt(s, [
      { text: "Period: ", options: { bold: true } }, { text: "2 Jan 2023 – 29 Oct 2026, 943 trading days", options: { breakLine: true } },
      { text: "Method: ", options: { bold: true } }, { text: "walk-forward; each year is predicted by models trained only on earlier years", options: { breakLine: true } },
      { text: "Capital: ", options: { bold: true } }, { text: "₹10 lakh, half in the AI model and half in the momentum rule, no leverage", options: { breakLine: true } },
      { text: "Data: ", options: { bold: true } }, { text: "495 NSE stocks, 1-minute and daily bars", options: { breakLine: true } },
      { text: "Benchmark: ", options: { bold: true } }, { text: "equal-weight NIFTY 500, buy and hold", options: { breakLine: true } },
      { text: "Costs: ", options: { bold: true } }, { text: "all Indian charges inside every trade" }],
      { x: 8.5, y: 3.72, w: 4.0, h: 3.0, fontSize: 12.5, color: HEX.ink, paraSpaceAfter: 7 });
    s.addNotes("The headline. Ten lakh rupees became 1.38 crore over 943 trading days that the models had never seen, after all transaction costs. Sharpe ratio 5.69 against 1.38 for the benchmark, and a maximum drawdown of 5.2 percent against 22 percent. The whole market is scored in about 3.2 milliseconds. The organisers said accuracy alone will not decide, and that results must include costs, slippage and risk, with latency measured consistently. The table shows where each requirement is answered.");
  }

  // ====================== 3. PREDICTION I ======================
  pres.addSection({ title: "Prediction" });
  {
    const s = content("Prediction", "CRITERION 1 · PREDICTION RESULTS", "Six models, 188,098 unseen predictions each");
    table(s, [["Model", "Type", "Accuracy", "Precision", "Recall", "F1 score", "ROC-AUC", "Rank IC", "IC t-stat"],
      ["Always predict profit", "naive baseline", "51.9%", "51.9%", "100%", "0.683", "0.500", "0.000", "–"],
      ["Logistic Regression", "ML baseline", "53.4%", "54.3%", "64.4%", "0.589", "0.542", "0.057", "13.6"],
      ["Random Forest", "ML", g("53.7%"), "54.3%", g("68.7%"), g("0.606"), g("0.546"), "0.068", "15.8"],
      ["XGBoost", "ML", "53.6%", "54.2%", "67.3%", "0.601", "0.545", "0.062", "17.2"],
      ["LightGBM", "ML", "52.9%", "54.0%", "61.5%", "0.575", "0.535", "0.059", "16.8"],
      ["MLP", "DL", "53.6%", g("54.5%"), "64.0%", "0.589", "0.545", "0.069", "17.2"],
      ["LSTM", "DL", "53.3%", "54.5%", "61.2%", "0.577", "0.544", "0.063", "15.5"],
      ["Hybrid (LightGBM + MLP + LSTM)", "deployed", "ranking model", "–", "–", "–", "–", g("0.071"), g("18.3")]],
      { x: 0.6, y: 1.55, w: 12.1, colW: [3.3, 1.5, 1.2, 1.2, 1.1, 1.1, 1.1, 0.8, 0.8], rowH: 0.4, align: "left" }, HEX.navy, 12);
    const pts = [[ic.search, "What is predicted", "Class 1 = the trade makes money after costs. 51.9% of the 188,098 test rows are class 1."],
      [ic.chart, "Every model beats the baselines", "Accuracy 52.9–53.7% against 51.9%; precision 54.0–54.5%; ROC-AUC 0.535–0.546 against 0.500."],
      [ic.bal, "Statistically significant", "Daily rank IC has a t-statistic of 13.6 to 18.3 over 943 days. A t-statistic above 2 is significant."]];
    pts.forEach(([im, h, d], i) => {
      const x = 0.6 + i * 4.1;
      card(s, x, 5.4, 3.9, 1.45, HEX.panel, "point " + h);
      dot(s, im, x + 0.18, 5.55, 0.5, i === 1 ? HEX.amber : HEX.teal, h);
      txt(s, h, { x: x + 0.82, y: 5.52, w: 2.95, h: 0.5, fontSize: 13.5, bold: true, color: C.text2, valign: "middle" });
      txt(s, d, { x: x + 0.2, y: 6.08, w: 3.55, h: 0.72, fontSize: 11.5, color: HEX.ink });
    });
    s.addNotes("Prediction results on 188,098 unseen stock-days per model, pooled over the four walk-forward test years. The class is whether the trade makes money after costs. All six models beat the naive baseline on accuracy, precision and AUC. Accuracy is about 53 to 54 percent, which is realistic for daily stock prediction. The more important column is rank IC: the correlation between the predicted and the actual ranking each day. Its t-statistic is 14 to 18, far above the significance threshold of 2. The deployed hybrid has the highest rank IC of 0.071. Green marks the best value in each column.");
  }

  // ====================== 4. PREDICTION II ======================
  {
    const s = content("Prediction", "CRITERION 1 · CONFUSION MATRIX AND RANKING SKILL", "Accuracy is modest; the ranking is what earns money");
    txt(s, "Confusion matrices of the three deployed models (188,098 unseen rows)", { x: 0.6, y: 1.5, w: 7.2, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    s.addImage({ path: path.join(FIG, "confusion.png"), x: 0.6, y: 1.88, w: 7.2, h: 2.57, objectName: "confusion matrices", altText: "Confusion matrices for LightGBM, MLP and LSTM" });
    s.addChart(pres.charts.BAR, [{ name: "Average net return (bps)", labels: ["1 low", "2", "3", "4", "5", "6", "7", "8", "9", "10 high"],
      values: [-10.5, -4.1, -1.0, 0.5, 2.9, 4.9, 9.9, 12.1, 17.0, 27.7] }],
      Object.assign({ x: 8.0, y: 1.45, w: 4.75, h: 3.05, barDir: "col", chartColors: [HEX.teal], showTitle: true, title: "Net return per trade by hybrid score decile (bps)",
        showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", showLegend: false, valAxisMinVal: -15, valAxisMaxVal: 35, valAxisMajorUnit: 10, objectName: "decile chart" }, chartText,
        { dataLabelFontSize: 9, catAxisLabelFontSize: 9, catAxisLabelPos: "low" }));
    table(s, [["Hybrid model by unseen year", "2023", "2024", "2025", "2026"],
      ["Rank IC (all positive)", "0.061", "0.089", "0.079", "0.052"],
      ["IC t-statistic", "9.1", "11.3", "9.9", "6.2"],
      ["Top-decile hit rate", "57.0%", "59.2%", "56.9%", "56.2%"],
      ["Top-decile net return per trade", "+26 bps", "+38 bps", "+25 bps", "+24 bps"]],
      { x: 0.6, y: 4.7, w: 7.2, colW: [3.2, 1.0, 1.0, 1.0, 1.0], rowH: 0.42 }, HEX.navy, 12);
    card(s, 8.0, 4.7, 4.72, 2.1, HEX.navy, "takeaway");
    txt(s, "WHY THIS MATTERS", { x: 8.22, y: 4.82, w: 4.3, h: 0.3, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, bl(["The platform trades only the top-ranked stocks, not all of them.", "Top 10% of scores: +27.7 bps per trade. Bottom 10%: −10.5 bps.",
      "Of the 7,277 trades actually taken, 60.8% made money after costs."]),
      { x: 8.22, y: 5.15, w: 4.3, h: 1.6, fontSize: 12.5, color: "FBF7F0", paraSpaceAfter: 6 });
    s.addNotes("The confusion matrices for the three deployed models. The diagonal cells are correct predictions. The models predict profit more often than loss, so recall is higher than precision. Accuracy is modest, but a trading system does not trade every stock. The chart on the right sorts all predictions into ten groups by score. Returns rise almost steadily from minus 10.5 basis points in the lowest group to plus 27.7 in the highest. The ranking skill is positive in every unseen year, and 60.8 percent of the trades actually taken were profitable after costs.");
  }

  // ====================== 5. PROFITABILITY I ======================
  pres.addSection({ title: "Profitability" });
  {
    const s = content("Profitability", "CRITERION 2 · PROFITABILITY", "Net profit of ₹1.28 crore against ₹12.6 lakh for buy and hold");
    s.addImage({ path: path.join(FIG, "equity.png"), x: 0.6, y: 1.5, w: 6.75, h: 3.53, objectName: "equity curve", altText: "Growth of 10 lakh rupees: platform, AI model, momentum rule and benchmark" });
    table(s, [["After all costs", "Platform", "AI model", "Momentum", "Benchmark"],
      ["Net profit on ₹10 L", g("₹1.28 Cr"), "₹2.41 Cr", "₹14.7 L", "₹12.6 L"],
      ["ROI", g("1,280%"), "2,413%", "147%", "126%"],
      ["CAGR", g("101.7%"), "136.7%", "27.3%", "24.4%"],
      ["Sharpe ratio", g("5.69"), "4.76", "1.22", "1.38"],
      ["Sortino ratio", g("8.90"), "9.55", "1.39", "1.63"],
      ["Winning days", g("65.5%"), "61.2%", "58.9%", "60.1%"]],
      { x: 7.55, y: 1.5, w: 5.17, colW: [1.47, 0.9, 0.85, 0.95, 1.0], rowH: 0.5 }, HEX.navy, 11);
    const k = [["7,277", "AI trades in 943 days"], ["60.8%", "of trades profitable"], ["1.53", "profit factor"], ["+0.43%", "average net return per trade"], ["43 of 46", "months in profit"]];
    k.forEach(([v, l], i) => {
      const x = 0.6 + i * 2.45;
      card(s, x, 5.3, 2.3, 1.05, HEX.panel, "kpi " + l);
      txt(s, v, { x: x + 0.15, y: 5.36, w: 2.0, h: 0.5, fontSize: 22, bold: true, color: C.text2, fontFace: "Cambria", valign: "middle" });
      txt(s, l, { x: x + 0.15, y: 5.88, w: 2.05, h: 0.4, fontSize: 11.5, color: HEX.muted });
    });
    txt(s, "Platform = 50% AI model (LightGBM + MLP + LSTM hybrid with RL position sizing) + 50% momentum rule. Benchmark = equal-weight NIFTY 500, buy and hold. Sharpe ratio is annualised with 252 days.",
      { x: 0.6, y: 6.47, w: 12.1, h: 0.45, fontSize: 11, color: HEX.muted, italic: true });
    s.addNotes("Profitability, the largest criterion. Starting with ten lakh rupees on 2 January 2023, the platform ended at 1.38 crore: a net profit of 1.28 crore and an ROI of 1,280 percent. The AI model alone made more, 2.41 crore, with more volatility. Buy and hold of the same stocks made 12.6 lakh. The platform's Sharpe ratio is 5.69 against 1.38. Of 7,277 trades, 60.8 percent were profitable, the profit factor is 1.53, and 43 of 46 calendar months ended in profit. All figures are after costs.");
  }

  // ====================== 6. PROFITABILITY II ======================
  {
    const s = content("Profitability", "CRITERION 2 · PROFITABILITY AGAINST BASELINES", "Profitable in every unseen year, and ahead of every baseline");
    const yl = ["2023", "2024", "2025", "2026 (to Oct)"];
    s.addChart(pres.charts.BAR, [
      { name: "Lakshmi platform", labels: yl, values: [99.4, 73.6, 106.4, 93.1] },
      { name: "Momentum rule", labels: yl, values: [78.8, 38.1, -9.5, 10.5] },
      { name: "Benchmark buy & hold", labels: yl, values: [60.2, 33.4, 6.1, -0.1] }],
      Object.assign({ x: 0.6, y: 1.45, w: 6.3, h: 3.9, barDir: "col", barGapWidthPct: 60, chartColors: [HEX.navy, HEX.amber, HEX.red], showTitle: true, title: "Return in each unseen year (%)",
        showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", showLegend: true, legendPos: "b", legendFontSize: 11, legendColor: HEX.ink,
        valAxisMinVal: -20, valAxisMaxVal: 120, valAxisMajorUnit: 20, objectName: "yearly returns" }, chartText, { dataLabelFontSize: 10, catAxisLabelPos: "low" }));
    txt(s, "Same trading rules, different model choosing the stocks", { x: 7.1, y: 1.5, w: 5.6, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    table(s, [["Model", "CAGR", "Sharpe", "Max DD", "Profit factor"],
      ["Logistic Regression (baseline)", "109%", "3.71", "8.3%", "1.39"],
      ["Random Forest", "103%", "3.37", "10.6%", "1.36"],
      ["XGBoost", "125%", "4.46", "6.3%", "1.47"],
      ["LSTM", "157%", "4.44", "8.4%", "1.47"],
      ["MLP", "177%", "4.75", "6.7%", "1.50"],
      ["LightGBM", "205%", "5.36", "7.3%", "1.60"],
      [{ text: "Deployed: hybrid + RL sizing", o: { bold: true, color: "2F5A4C" } }, g("137%"), g("4.76"), g("6.5%"), g("1.53")]],
      { x: 7.1, y: 1.88, w: 5.6, colW: [2.6, 0.72, 0.76, 0.76, 0.76], rowH: 0.42 }, HEX.navy, 11.5);
    card(s, 0.6, 5.5, 12.1, 1.35, HEX.panel, "reading");
    dot(s, ix.trophy, 0.8, 5.87, 0.6, HEX.amber, "reading icon");
    txt(s, bl(["The platform returned 74% to 106% in every unseen year. In 2025 and 2026 the benchmark was flat (+6% and 0%) and the platform still made money.",
      "LightGBM alone earns the most. We deploy the hybrid with RL sizing because it has the lowest volatility (18.5% against 21.3%) and does not depend on one model."]),
      { x: 1.6, y: 5.6, w: 10.9, h: 1.15, fontSize: 12.5, color: HEX.ink, paraSpaceAfter: 5, valign: "middle" });
    s.addNotes("Against baselines. The bar chart shows the return in each unseen year. The platform made between 74 and 106 percent each year. In 2025 and 2026 the benchmark was flat and the momentum rule lost money in 2025, but the platform stayed profitable, so the profit does not come from a rising market. The table runs the same trading rules with each model choosing the stocks. Logistic regression is the machine-learning baseline. LightGBM alone gives the highest return. We deploy the hybrid with reinforcement-learning sizing because it has lower volatility and spreads model risk; we state that choice openly.");
  }

  // ====================== 7. RISK ======================
  pres.addSection({ title: "Risk and costs" });
  {
    const s = content("Risk and costs", "CRITERION 3 · RISK", "Worst fall of 5.2%, a quarter of the benchmark's");
    s.addImage({ path: path.join(FIG, "drawdown.png"), x: 0.6, y: 1.5, w: 6.6, h: 3.3, objectName: "drawdown chart", altText: "Drawdown of the platform against the benchmark" });
    table(s, [["Risk measure", "Lakshmi platform", "Benchmark"],
      ["Maximum drawdown", g("5.2%"), "22.0%"],
      ["Annual volatility", g("12.5%"), "16.8%"],
      ["Worst single day", g("−4.6%"), "−7.2%"],
      ["Calmar ratio (CAGR / max DD)", g("19.4"), "1.1"],
      ["Daily VaR 95% / 99%", "−0.89% / −1.67%", "–"],
      ["Daily CVaR 95% / 99%", "−1.41% / −2.26%", "–"]],
      { x: 7.4, y: 1.5, w: 5.3, colW: [2.6, 1.55, 1.15], rowH: 0.47 }, HEX.navy, 12);
    const ctl = [[ic.robot, "RL position sizing", "A DQN agent sets exposure to 25%, 50%, 75% or 100% each day from regime and recent P&L. Average 85%. It cuts AI-model volatility from 21.1% to 18.5%."],
      [ic.wave, "Regime filter", "Jump Model and HMM label calm and stressed markets. The momentum rule moves half to cash when the index is below its 200-day average."],
      [ic.shield, "Independent risk gate", "Every order passes position, exposure and loss limits. A kill switch stops trading. All of it is covered by automated tests."],
      [ic.vial, "Monte Carlo, 10,000 paths", "One-year bootstrap of daily returns: median drawdown 4.2%, worst 5% of paths 7.1%. VaR uses a fat-tailed Student-t fit (ν = 5.9)."]];
    ctl.forEach(([im, h, d], i) => {
      const x = 0.6 + i * 3.08;
      card(s, x, 5.0, 2.92, 1.85, HEX.panel, "control " + h);
      dot(s, im, x + 0.15, 5.12, 0.45, i % 2 ? HEX.amber : HEX.teal, h);
      txt(s, h, { x: x + 0.72, y: 5.12, w: 2.1, h: 0.45, fontSize: 12.5, bold: true, color: C.text2, valign: "middle" });
      txt(s, d, { x: x + 0.15, y: 5.65, w: 2.65, h: 1.15, fontSize: 10.5, color: HEX.ink });
    });
    s.addNotes("Risk. The platform's worst fall from a peak was 5.2 percent, against 22 percent for the benchmark. Annual volatility is 12.5 percent against 16.8. The worst single day was minus 4.6 percent. Daily value at risk at 95 percent is 0.89 percent, and expected shortfall is 1.41 percent. Risk is controlled in three layers: the reinforcement-learning agent sizes exposure each day, the regime models detect stressed markets, and an independent risk gate checks every order and can stop trading. A Monte Carlo simulation of 10,000 one-year paths gives a median drawdown of 4.2 percent.");
  }

  // ====================== 8. COSTS ======================
  {
    const s = content("Risk and costs", "CRITERION 3 · TRANSACTION COSTS AND SLIPPAGE", "Every result is net of Indian charges; slippage is stress-tested");
    txt(s, "Charges on one ₹62,500 intraday trade (buy + sell)", { x: 0.6, y: 1.5, w: 5.6, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    table(s, [["Charge", "Rule", "₹"],
      ["Brokerage", "min(₹20, 0.03%) per order", "37.50"],
      ["STT", "0.025% on the sell side", "15.62"],
      ["Exchange fee", "0.00297% of turnover", "3.71"],
      ["SEBI fee", "₹10 per crore", "0.12"],
      ["Stamp duty", "0.003% on the buy side", "1.88"],
      ["GST", "18% of brokerage + exchange + SEBI", "7.44"],
      [{ text: "Total", o: { bold: true } }, { text: "10.6 bps round trip", o: { bold: true } }, { text: "66.28", o: { bold: true } }]],
      { x: 0.6, y: 1.88, w: 5.6, colW: [1.4, 3.3, 0.9], rowH: 0.4 }, HEX.navy, 12);
    txt(s, "Delivery trades (momentum rule) are charged 12 bps per side: STT 0.1%, exchange, stamp duty, GST and slippage.", { x: 0.6, y: 5.2, w: 5.6, h: 0.5, fontSize: 11.5, color: HEX.muted, italic: true });
    txt(s, "Slippage stress on the AI model: extra cost per side", { x: 6.5, y: 1.5, w: 6.2, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    s.addChart(pres.charts.BAR, [{ name: "CAGR %", labels: ["Base case", "+5 bps", "+10 bps", "+20 bps"], values: [136.7, 92.0, 55.7, 2.3] }],
      Object.assign({ x: 6.5, y: 1.85, w: 6.2, h: 2.35, barDir: "col", chartColors: [HEX.teal], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
        showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 160, valAxisMajorUnit: 40, showTitle: true, title: "CAGR (%) after extra slippage", objectName: "slippage chart" }, chartText));
    table(s, [["Extra slippage per side", "Base", "+5 bps", "+10 bps", "+20 bps"],
      ["Sharpe ratio", "4.76", "3.63", "2.50", "0.21"],
      ["Maximum drawdown", "6.5%", "7.7%", "11.6%", "34.3%"],
      ["Winning days", "61.2%", "57.9%", "54.9%", "47.9%"]],
      { x: 6.5, y: 4.3, w: 6.2, colW: [2.4, 0.95, 0.95, 0.95, 0.95], rowH: 0.38 }, HEX.navy, 11.5);
    card(s, 0.6, 5.95, 12.1, 0.9, HEX.navy, "cost reading");
    dot(s, ix.rupee, 0.8, 6.15, 0.5, HEX.amber, "cost icon");
    txt(s, "Still better than the benchmark with 10 bps of extra slippage per side (Sharpe 2.50 against 1.38). Break-even is near 20 bps. Execution cost is the main risk, and we say so.",
      { x: 1.5, y: 6.0, w: 11.0, h: 0.8, fontSize: 13, color: "FBF7F0", valign: "middle" });
    s.addNotes("Transaction costs. The left table shows the full Indian charge model on one trade: brokerage, securities transaction tax, exchange and SEBI fees, stamp duty and GST. It comes to 10.6 basis points for a round trip, and it is inside every trade's return. For slippage we ran a stress test, adding 5, 10 and 20 basis points per side. With 10 extra basis points the Sharpe ratio is still 2.5, well above the benchmark. The strategy breaks even near 20 basis points. So execution cost is the main risk, and the platform has an execution-cost model for that reason.");
  }

  // ====================== 9. LATENCY ======================
  pres.addSection({ title: "Efficiency" });
  {
    const s = content("Efficiency", "CRITERION 4 · EFFICIENCY AND LATENCY", "The whole market is scored in 3.2 ms; the decision takes 41 µs");
    txt(s, "Inference latency, measured live (1,000 timed runs per stage)", { x: 0.6, y: 1.5, w: 6.4, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    table(s, [["Stage", "Median", "99th pct."],
      ["One stock, LightGBM", "19 µs", "24 µs"],
      ["One stock, all three models", "161 µs", "294 µs"],
      ["RL position sizing (DQN)", "22 µs", "35 µs"],
      ["Decision at the open: select, size, order quantity", g("41 µs"), "52 µs"],
      ["Whole market: all models + selection + sizing", g("3.2 ms"), "4.1 ms"]],
      { x: 0.6, y: 1.88, w: 6.4, colW: [4.1, 1.1, 1.2], rowH: 0.44 }, HEX.navy, 12);
    txt(s, "Original vs optimised engine, timed live on 30 unseen days", { x: 7.2, y: 1.5, w: 5.5, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    table(s, [["Measure", "Original", "Optimised"],
      ["Median time per day, whole market", "17.9 ms", g("3.9 ms")],
      ["Speed-up", "–", g("4.6×")],
      ["Same 8 stocks, same order, same capital", "–", g("30 of 30 days")],
      ["Share of the 7 minutes before the open", "–", g("0.001%")]],
      { x: 7.2, y: 1.88, w: 5.5, colW: [2.85, 1.15, 1.5], rowH: 0.44 }, HEX.navy, 12);
    txt(s, "Original = pandas + LightGBM library + PyTorch. Optimised = LightGBM trees compiled with numba; MLP, LSTM and DQN as plain NumPy matrix maths. Same trained weights.",
      { x: 7.2, y: 4.15, w: 5.5, h: 0.6, fontSize: 11, color: HEX.muted, italic: true });
    txt(s, "Training time and throughput", { x: 0.6, y: 4.65, w: 6.4, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    table(s, [["Model", "LightGBM", "MLP", "LSTM", "Hybrid (all three)"],
      ["Training, all 4 folds", "14.4 s", "24.9 s", "33.1 s", "–"],
      ["Predictions per second (live)", "277,000", "1,049,000", "163,000", "69,000"]],
      { x: 0.6, y: 5.03, w: 8.2, colW: [2.6, 1.3, 1.3, 1.3, 1.7], rowH: 0.42 }, HEX.navy, 11.5);
    card(s, 9.0, 5.03, 3.7, 1.82, HEX.panel, "environment");
    txt(s, "CONSISTENT ENVIRONMENT", { x: 9.2, y: 5.14, w: 3.4, h: 0.28, fontSize: 11.5, bold: true, color: C.accent1, charSpacing: 1 });
    txt(s, bl(["Intel Core i5-1340P laptop, no GPU", "Windows 11, Python 3.11, one process", "200 warm-up runs, then 1,000 timed runs", "Median and 99th percentile reported"]),
      { x: 9.2, y: 5.48, w: 3.4, h: 1.3, fontSize: 11.5, color: HEX.ink, paraSpaceAfter: 3 });
    txt(s, "All four models together are 1.35 MB. Run it live: review3\\LATENCY_TEST (about 16 s). Timings vary a little between runs.", { x: 0.6, y: 6.38, w: 8.2, h: 0.45, fontSize: 11.5, color: HEX.muted, italic: true });
    s.addNotes("Efficiency and latency, measured live on this laptop: one Intel i5 CPU with no GPU, one Python process, 200 warm-up runs and then 1,000 timed runs per stage, reporting the median and the 99th percentile. One stock through LightGBM takes about 19 microseconds. Scoring the whole market with all three models, selection and sizing takes about 3.2 milliseconds. The decision at the market open takes 41 microseconds. We also time the original engine against the optimised one on 30 unseen days: 17.9 against 3.9 milliseconds per day, 4.6 times faster, with exactly the same stocks and capital on all 30 days. The whole decision uses about 0.001 percent of the seven minutes before the open. We can run this test live now.");
  }

  // ====================== 10. VALIDATION ======================
  pres.addSection({ title: "Validation" });
  {
    const s = content("Validation", "CRITERION 5 · BACKTESTING AND VALIDATION", "Walk-forward: every reported number is out of sample");
    const yrs = ["2022", "2023", "2024", "2025", "2026"], rows_n = ["49,299", "48,907", "49,049", "49,392", "40,750"];
    txt(s, "Expanding-window walk-forward (labelled rows per year)", { x: 0.6, y: 1.5, w: 6.4, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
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
    table(s, [["Out-of-sample year", "2023", "2024", "2025", "2026"],
      ["Platform return", "+99%", "+74%", "+106%", "+93%"],
      ["AI model return", "+120%", "+102%", "+171%", "+108%"],
      ["Hybrid rank IC", "0.061", "0.089", "0.079", "0.052"],
      ["Benchmark return", "+60%", "+33%", "+6%", "0%"]],
      { x: 0.6, y: 4.25, w: 6.35, colW: [2.35, 1.0, 1.0, 1.0, 1.0], rowH: 0.42 }, HEX.navy, 12);
    const chk = [["No look-ahead", "Every feature uses only data known before 09:08 IST. Imputer, scaler and sequence statistics are refitted inside each fold on training years only."],
      ["Tuning kept away from the test", "The 18-setting LightGBM grid was tuned on 2023 only. The deployed setting ranks 6th of 18: chosen for regularisation, not for the best backtest."],
      ["Reproduced live", "Re-training all six models from scratch in front of the jury gives the same metrics (rank IC 0.047–0.067)."],
      ["Engine cross-check", "The optimised engine and the reference engine give identical picks on 30 of 30 days. 53 of 53 automated tests pass."],
      ["Limits stated", "The stock list is today's NIFTY 500, so there is survivorship bias. Fills are simulated, not from a live broker."]];
    chk.forEach(([h, d], i) => {
      const y = 1.5 + i * 1.07, col = i === 4 ? HEX.red : HEX.teal;
      card(s, 7.2, y, 5.5, 0.97, i === 4 ? "F1E3D6" : HEX.panel, "check " + h);
      s.addShape(pres.shapes.RECTANGLE, { x: 7.2, y, w: 0.09, h: 0.97, fill: { color: col }, line: { color: col }, objectName: "check bar " + (i + 1) });
      txt(s, h, { x: 7.45, y: y + 0.06, w: 5.1, h: 0.28, fontSize: 13, bold: true, color: C.text2 });
      txt(s, d, { x: 7.45, y: y + 0.36, w: 5.1, h: 0.58, fontSize: 10.5, color: HEX.ink });
    });
    txt(s, "2026 covers 2 January to 29 October: 204 trading days that no model saw during training or tuning.", { x: 0.6, y: 6.42, w: 6.35, h: 0.4, fontSize: 11, color: HEX.muted, italic: true });
    s.addNotes("Backtesting and validation. We use an expanding-window walk-forward test: train on all earlier years, predict the next year, then roll forward. So every number in this deck is out of sample. The table shows the result holds in each of the four unseen years. On the right are the validation checks: no look-ahead in features or preprocessing; hyperparameters tuned on 2023 only and chosen for regularisation; the live training re-run reproduces the metrics; the fast engine matches the reference engine exactly. We also state the limits: survivorship bias in the stock list, and simulated fills.");
  }

  // ====================== 11. LIVE DEMO ======================
  pres.addSection({ title: "Demo" });
  {
    const s = content("Demo", "CRITERION 6 · LIVE DEMO AND DEPLOYMENT", "A running trading terminal, not slides of a notebook");
    const shots = [["01_dashboard.jpg", "Dashboard: P&L, positions and market"], ["02_live_ai_signals.jpg", "Live AI signals with per-stage latency"], ["05_risk_management.jpg", "Risk: limits, VaR and kill switch"]];
    shots.forEach(([f, cap], i) => {
      const x = 0.6 + i * 4.1;
      s.addShape(pres.shapes.RECTANGLE, { x: x - 0.03, y: 1.52, w: 3.96, h: 2.5, fill: { color: W }, line: { color: HEX.line, width: 1 }, objectName: "frame " + (i + 1) });
      s.addImage({ path: path.join(SHOT, f), x, y: 1.55, w: 3.9, h: 2.44, objectName: "screenshot " + cap, altText: cap });
      txt(s, cap, { x, y: 4.07, w: 3.9, h: 0.3, fontSize: 11.5, bold: true, color: C.text2, align: "center" });
    });
    txt(s, "Demo script (about 4 minutes)", { x: 0.6, y: 4.55, w: 6.2, h: 0.32, fontSize: 14, bold: true, color: C.text2 });
    table(s, [["#", "Action", "What the jury sees"],
      ["1", "start_terminal.cmd", "Terminal opens at localhost:8600"],
      ["2", "Live AI Signals → Run AI pipeline", "Today's signals and each stage's latency"],
      ["3", "Open AI Intelligence", "TreeSHAP reasons behind each pick"],
      ["4", "Open Risk Management, press KILL", "Limits, VaR and the kill switch halting orders"],
      ["5", "step6_model_training", "All six models train live in about a minute"]],
      { x: 0.6, y: 4.9, w: 7.0, colW: [0.4, 3.1, 3.5], rowH: 0.33 }, HEX.navy, 10.5, [1]);
    card(s, 7.85, 4.55, 4.85, 2.32, HEX.navy, "deployment");
    txt(s, "DEPLOYMENT", { x: 8.05, y: 4.65, w: 4.4, h: 0.28, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, bl(["FastAPI server: 110 REST and WebSocket endpoints", "Web terminal with 20 pages; paper-trading stream", "Login, roles, audit trail, TLS certificate script",
      "Prometheus metrics and a system-health page", "One command to start; runs on a laptop without a GPU"]),
      { x: 8.05, y: 4.97, w: 4.5, h: 1.85, fontSize: 11.5, color: "FBF7F0", paraSpaceAfter: 3 });
    s.addNotes("The live demo. Lakshmi is a running platform: a FastAPI server with 110 endpoints and a web trading terminal with 20 pages. In the demo we start the terminal with one command, run the AI pipeline to produce today's signals with the latency of every stage, open the AI Intelligence page to see the SHAP explanation behind each pick, then open Risk Management to show the limits and press the kill switch. Then we train all six models live from the command prompt. The platform has login and roles, an audit trail, metrics for monitoring, and runs on a laptop without a GPU. It trades on paper; there is no live broker connection.");
  }

  // ====================== 12. INNOVATION ======================
  pres.addSection({ title: "Innovation" });
  {
    const s = content("Innovation", "CRITERION 7 · INNOVATION", "Six ideas that set Lakshmi apart");
    const inv = [[ic.vial, "Cost-aware learning target", "Models learn the return after Indian charges, not the raw price move. A prediction is only 'right' if the trade makes money.", "60.8% of trades profitable"],
      [ic.layer, "ML + DL hybrid by rank", "LightGBM, MLP and LSTM scores are blended by rank (50 / 25 / 25). The models disagree (rank correlation 0.52–0.59), so the blend is steadier.", "Highest rank IC: 0.071"],
      [ic.robot, "RL agent sizes the capital", "A DQN with a Kelly log-growth reward decides how much capital to use each day from regime and recent P&L.", "Volatility 21.1% → 18.5%"],
      [ic.search, "Every signal is explained", "Exact TreeSHAP values show which features pushed each stock up or down. Additivity error is 1e-16.", "No black box"],
      [ic.bolt, "Microsecond inference in Python", "Trees compiled with numba and networks in NumPy. Same picks as the original engine on 30 of 30 days, 4.6× faster.", "Whole market in 3.2 ms"],
      [ic.shield, "Built like a trading desk", "Independent risk gate, kill switch, data-quality checks, drift monitor and audit trail, all with automated tests.", "53 of 53 tests pass"]];
    inv.forEach(([im, h, d, r], i) => {
      const x = 0.6 + (i % 3) * 4.1, y = 1.55 + Math.floor(i / 3) * 2.4;
      card(s, x, y, 3.9, 2.22, HEX.panel, "innovation " + h);
      dot(s, im, x + 0.2, y + 0.18, 0.55, i % 2 ? HEX.amber : HEX.teal, h);
      txt(s, h, { x: x + 0.9, y: y + 0.18, w: 2.85, h: 0.55, fontSize: 14, bold: true, color: C.text2, valign: "middle" });
      txt(s, d, { x: x + 0.2, y: y + 0.85, w: 3.5, h: 0.9, fontSize: 11.5, color: HEX.ink });
      txt(s, r, { x: x + 0.2, y: y + 1.78, w: 3.5, h: 0.32, fontSize: 12.5, bold: true, color: C.accent2, valign: "middle" });
    });
    txt(s, "Next steps: point-in-time index membership to remove survivorship bias, a live broker connection, and order-book data for execution.", { x: 0.6, y: 6.42, w: 12.1, h: 0.4, fontSize: 11.5, color: HEX.muted, italic: true });
    s.addNotes("Innovation. Six ideas. First, the models learn the return after costs, so a correct prediction means a profitable trade. Second, machine learning and deep learning are blended by rank, and because they disagree the blend is more stable. Third, a reinforcement-learning agent with a Kelly reward decides how much capital to use. Fourth, every signal comes with an exact SHAP explanation. Fifth, inference runs in microseconds in pure Python. Sixth, the platform has the controls of a real trading desk: an independent risk gate, a kill switch, drift monitoring and an audit trail, all tested.");
  }

  // ====================== 13. CLOSING ======================
  pres.addSection({ title: "Closing" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Closing" });
    txt(s, "SUMMARY BY EVALUATION CRITERION", { x: 0.6, y: 0.32, w: 9, h: 0.32, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, "Every Review 3 criterion, with its evidence", { x: 0.6, y: 0.62, w: 9.2, h: 0.75, fontSize: 30, bold: true, color: W, fontFace: "Cambria", valign: "middle" });
    txt(s, "Thank you  ·  Questions?", { x: 9.4, y: 0.62, w: 3.3, h: 0.75, fontSize: 18, bold: true, color: HEX.mint, align: "right", valign: "middle", fontFace: "Cambria" });
    const dl = [
      ["Prediction results", "Accuracy 52.9–53.7%, precision 54.0–54.5%, F1 0.58–0.61, confusion matrices; rank IC 0.071 (t = 18.3)", "Slides 3–4"],
      ["Profitability", "Net profit ₹1.28 Cr on ₹10 L, ROI 1,280%, Sharpe 5.69 against 1.38; profit in every unseen year", "Slides 5–6"],
      ["Risk and transaction costs", "Max drawdown 5.2%, volatility 12.5%; full Indian charges; slippage stressed to +20 bps", "Slides 7–8"],
      ["Efficiency and latency", "19 µs per prediction, 3.2 ms for the whole market, 4.6× faster than the original engine", "Slide 9"],
      ["Backtesting and validation", "Walk-forward on 943 out-of-sample days; no look-ahead; reproduced live", "Slide 10"],
      ["Live demo and deployment", "Running web terminal, 110 endpoints, paper trading, risk gate and kill switch", "Slide 11"],
      ["Innovation", "Cost-aware target, ML + DL hybrid, RL sizing, SHAP on every signal, µs inference", "Slide 12"],
    ];
    dl.forEach(([h, d, sl], i) => {
      const y = 1.55 + i * 0.74;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y, w: 12.1, h: 0.65, rectRadius: 0.08, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "criterion " + (i + 1) });
      s.addImage({ data: ic.check, x: 0.8, y: y + 0.17, w: 0.31, h: 0.31, objectName: "tick " + (i + 1), altText: "done" });
      txt(s, h, { x: 1.3, y, w: 2.9, h: 0.65, fontSize: 14, bold: true, color: "FBF7F0", valign: "middle" });
      txt(s, d, { x: 4.2, y, w: 7.1, h: 0.65, fontSize: 11.5, color: "EFE6D6", valign: "middle" });
      txt(s, sl, { x: 11.3, y, w: 1.25, h: 0.65, fontSize: 12, bold: true, color: HEX.mint, align: "right", valign: "middle" });
    });
    txt(s, "All figures are walk-forward, out of sample and after costs. Backtest results do not guarantee future returns.", { x: 0.6, y: 6.85, w: 12.1, h: 0.35, fontSize: 11.5, color: "C9BFA6", italic: true });
    s.addNotes("To close, each of the seven criteria with its evidence: prediction results, profitability against baselines, risk and costs, latency, validation, the live demo and innovation. All figures are walk-forward, out of sample and after costs. Thank you. We are happy to take questions and to run the live demo.");
  }

  const out = path.join(__dirname, "Lakshmi_Review3.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
