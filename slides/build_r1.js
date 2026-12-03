// Lakshmi — Review 1 deck (Problem Identification & Research Design, 20 marks)
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const path = require("path");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const THEME = {
  name: "Lakshmi Lotus",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "23302D", lt1: "FFFFFF", dk2: "24403B", lt2: "EFE4D3",
    accent1: "4F7466", accent2: "A8823F", accent3: "B08D4F", accent4: "B0553F",
    accent5: "6B8F71", accent6: "6B6457", hlink: "4F7466", folHlink: "6B6457",
  },
};
const HEX = { bg: "F7F0E6", panel2: "FBF7F0", navy: "24403B", ink: "23302D", teal: "4F7466", mint: "D9BC7E", amber: "A8823F",
  red: "B0553F", green: "6B8F71", muted: "6B6457", panel: "EFE4D3", line: "DCCDB3", white: "FFFFFF", slate: "31524C" };

async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
  pres.title = "Lakshmi — Review 1: Problem Identification and Research Design";
  pres.author = "Team Lakshmi";
  pres.subject = "Review 1: problem statement and financial market relevance, literature review, dataset identification, AI/ML/DL methodology, mathematical formulation and solution architecture for an algorithmic trading platform on NSE";
  pres.company = "AstraQuant X 2026 - PS16";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const W = 13.333;

  // ---------- layouts ----------
  pres.defineSlideMaster({
    title: "DARK_TITLE",
    background: { color: HEX.navy },
    objects: [],
  });
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: HEX.bg },
    margin: [0.5, 0.6, 0.6, 0.6],
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.32, w: 12.1, h: 0.32, fontSize: 12, bold: true, color: C.accent1, margin: 0, charSpacing: 1 }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.62, w: 12.1, h: 0.75, fontSize: 30, bold: true, color: C.text2, fontFace: "Cambria", margin: 0, valign: "middle", align: "left" }, text: "" } },
      { text: { text: "Lakshmi  ·  PS16  ·  Review 1", options: { x: 0.6, y: 7.02, w: 6, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } },
    ],
    slideNumber: { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontSize: 10, color: HEX.muted, align: "right" },
  });

  const ic = {
    chart: await icon(fa.FaChartLine, HEX.white), brain: await icon(fa.FaBrain, HEX.white),
    shield: await icon(fa.FaShieldAlt, HEX.white), bolt: await icon(fa.FaBolt, HEX.white),
    db: await icon(fa.FaDatabase, HEX.white), news: await icon(fa.FaNewspaper, HEX.white),
    book: await icon(fa.FaBookOpen, HEX.white), cogs: await icon(fa.FaCogs, HEX.white),
    robot: await icon(fa.FaRobot, HEX.white), layer: await icon(fa.FaLayerGroup, HEX.white),
    check: await icon(fa.FaCheckCircle, HEX.teal), checkLight: await icon(fa.FaCheckCircle, "D9BC7E"), warn: await icon(fa.FaExclamationTriangle, HEX.amber),
    rupee: await icon(fa.FaRupeeSign, HEX.white), clock: await icon(fa.FaClock, HEX.white),
    flask: await icon(fa.FaFlask, HEX.white), desktop: await icon(fa.FaDesktop, HEX.white),
  };
  // motif: white icon inside a filled circle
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

  // ====================== 1. TITLE ======================
  pres.addSection({ title: "Opening" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Opening" });
    s.addImage({ path: path.join(__dirname, "lakshmi_logo.png"), x: 9.05, y: 0.75, w: 3.55, h: 3.33, objectName: "Lakshmi logo", altText: "Lakshmi logo: bull and lotus",
      shadow: { type: "outer", angle: 90, blur: 12, offset: 4, color: "000000", opacity: 0.35 } });
    txt(s, "PS16  ·  AI-POWERED ALGORITHMIC TRADING PLATFORM\nFOR THE INDIAN STOCK MARKET", { x: 0.8, y: 1.2, w: 7.9, h: 0.75, fontSize: 14, bold: true, color: HEX.mint, charSpacing: 1, valign: "bottom" });
    txt(s, "Lakshmi", { x: 0.8, y: 2.05, w: 7.9, h: 1.2, fontSize: 66, bold: true, color: HEX.white, fontFace: "Cambria" });
    txt(s, "A cost-aware, regime-aware AI trading platform that predicts, sizes and executes trades on NSE equities — and stays profitable after real Indian trading costs.", { x: 0.8, y: 3.35, w: 7.9, h: 1.3, fontSize: 20, color: "EFE6D6" });
    txt(s, "AstraQuant X 2026  ·  Department of Mathematics, KL University Hyderabad  ·  13 Nov 2026", { x: 0.8, y: 4.85, w: 7.9, h: 0.35, fontSize: 13, color: "C9BFA6" });
    const agenda = [["Problem & market relevance", "Slide 2"], ["Literature & strategies", "Slide 3"], ["Dataset", "Slides 4–5"], ["AI / ML / DL methodology", "Slides 6–7"], ["Maths & architecture", "Slides 8–9"]];
    agenda.forEach(([h, m], i) => {
      const x = 0.8 + i * 2.37, y = 5.8;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.2, h: 1.0, rectRadius: 0.1, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "agenda " + h });
      txt(s, (i + 1) + ". " + h, { x: x + 0.15, y: y + 0.1, w: 1.95, h: 0.5, fontSize: 13, bold: true, color: "FBF7F0", valign: "middle" });
      txt(s, m, { x: x + 0.15, y: y + 0.6, w: 1.95, h: 0.3, fontSize: 11, color: HEX.mint });
    });
    s.addNotes("Open with the one-line pitch: Lakshmi is an AI trading platform for Indian equities designed around one question — does the model still make money after real costs, risk and latency? Today we cover the five Review 1 criteria in order: problem and relevance, literature, dataset, methodology, and the mathematical formulation with architecture.");
  }

  // ====================== 2. PROBLEM ======================
  pres.addSection({ title: "Problem" });
  {
    const s = content("Problem", "CRITERION 1 · PROBLEM STATEMENT AND FINANCIAL MARKET RELEVANCE", "Accurate-looking models still lose money in live markets");
    // problem statement
    card(s, 0.6, 1.6, 6.3, 2.55, HEX.navy, "problem statement card");
    txt(s, "PROBLEM STATEMENT — ALGORITHMIC TRADING ON NSE", { x: 0.9, y: 1.8, w: 5.8, h: 0.3, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, "Retail and institutional algorithms on NSE are built to maximise prediction accuracy. In live trading, transaction costs, slippage, regime shifts and latency erase the small statistical edge — so a 55%-accurate model can still lose money.", { x: 0.9, y: 2.15, w: 5.75, h: 1.25, fontSize: 15, color: HEX.white });
    txt(s, [{ text: "Formally: ", options: { bold: true, color: HEX.mint } }, { text: "using only data known before 09:15 IST, choose portfolio weights wₜ for NSE stocks that maximise risk-adjusted return net of all costs — no leverage, a drawdown limit, sub-millisecond decisions.", options: { color: "EFE6D6" } }], { x: 0.9, y: 3.42, w: 5.75, h: 0.68, fontSize: 12.5 });
    // three stats
    const stats = [
      ["93%", "of individual F&O traders lost money in FY22–FY24 (SEBI study, Sept 2024)", HEX.red],
      ["0.6 vs 6 bps", "our pre-test: 5-min ML edge per trade vs round-trip cost on NSE", HEX.amber],
      ["−9.8%", "a published FinBERT strategy re-tested on NSE (paper claimed +123%)", HEX.red],
    ];
    stats.forEach(([v, l, col], i) => {
      const y = 1.6 + i * 0.87;
      card(s, 7.2, y, 5.5, 0.75, HEX.panel, "stat card " + i);
      txt(s, v, { x: 7.4, y, w: 2.0, h: 0.75, fontSize: 22, bold: true, color: col, valign: "middle", fontFace: "Cambria" });
      txt(s, l, { x: 9.45, y, w: 3.1, h: 0.75, fontSize: 12, color: C.text1, valign: "middle" });
    });
    // objective
    txt(s, "Our objective: an AI platform judged on net profit, risk and speed — not accuracy alone", { x: 0.6, y: 4.45, w: 12.1, h: 0.4, fontSize: 17, bold: true, color: C.text2, fontFace: "Cambria" });
    const req = [
      [ic.brain, "Predict", "ML + DL models rank stocks before the open using price, filings, results, F&O and news data"],
      [ic.rupee, "Decide after cost", "Trade only when expected edge beats STT, exchange fees, GST, stamp duty and slippage"],
      [ic.shield, "Control risk", "Regime detection and an RL agent scale exposure; no leverage; hard stops"],
      [ic.bolt, "Execute fast", "Microsecond inference so signals are ready at the opening auction"],
    ];
    req.forEach(([im, h, d], i) => {
      const x = 0.6 + i * 3.08;
      dot(s, im, x, 5.0, 0.55, HEX.teal, h);
      txt(s, h, { x: x + 0.7, y: 5.0, w: 2.2, h: 0.55, fontSize: 15, bold: true, valign: "middle", color: C.text2 });
      txt(s, d, { x, y: 5.65, w: 2.85, h: 1.2, fontSize: 12, color: C.accent6 });
    });
    s.addNotes("Market relevance: NSE is the world's largest derivatives exchange by contracts traded, and SEBI's 2025 retail-algo framework now requires algorithms to be registered and explainable. SEBI's own study found 93% of individual F&O traders lost money over three years. Our own pre-tests confirm the core problem: intraday ML models do find a real signal, but it is about 0.6 basis points per trade against a 6 bps round-trip cost. So the problem we solve is converting prediction into net, risk-controlled profit at low latency.");
  }

  // ====================== 3. LITERATURE ======================
  pres.addSection({ title: "Literature" });
  {
    const s = content("Literature", "CRITERION 2 · LITERATURE REVIEW AND EXISTING TRADING STRATEGIES", "What prior research gives us, and the gap we close");
    const hdr = { bold: true, color: HEX.white, fill: { color: HEX.navy }, fontSize: 12, valign: "middle" };
    const rows = [
      ["Area", "Key work", "Main finding", "Limitation", "How Lakshmi uses it"],
      ["Momentum", "Jegadeesh & Titman (1993); Faber (2007)", "Past 3–12 m winners keep winning; 200-day MA avoids bear markets", "Momentum crashes in regime shifts", "Momentum sleeve + 200-DMA filter"],
      ["ML asset pricing", "Gu, Kelly & Xiu (2020, RFS)", "Trees and neural nets beat linear factor models", "US data; costs not modelled", "Same model families, tested on NSE with full costs"],
      ["Gradient boosting", "Ke et al. (2017, NeurIPS) — LightGBM", "Fast, accurate on tabular data", "Static; no sequence memory", "Core ranking model"],
      ["Deep learning", "Fischer & Krauss (2018, EJOR) — LSTM", "LSTM beats RF/LogReg on S&P 500", "Edge shrinks after costs", "LSTM + MLP in the ensemble"],
      ["Financial ML", "López de Prado (2018)", "Triple-barrier labels, meta-labelling, purged CV", "Framework, not a strategy", "Cost-aware labels, walk-forward validation"],
      ["Regimes", "Hamilton (1989) HMM; Nystrup et al. (2020) Jump Models", "Markets switch between calm and stressed states", "HMM states flicker", "Jump Model / HMM risk switch"],
      ["NLP sentiment", "Araci (2019) — FinBERT", "Finance-tuned BERT reads headline tone", "News is priced in by the open", "Optional pre-market news layer"],
      ["RL & sizing", "Mnih et al. (2015) DQN; Kelly (1956)", "Agents learn actions; log-growth bet sizing", "RL unstable on noisy returns", "DQN picks exposure with a Kelly reward"],
    ];
    const data = rows.map((r, i) => r.map((c, j) => ({ text: c, options: i === 0 ? hdr : { fontSize: 11.5, color: j === 4 ? HEX.teal : HEX.ink, bold: j === 0 || j === 4, fill: { color: i % 2 ? HEX.panel2 : HEX.panel }, valign: "middle" } })));
    s.addTable(data, { x: 0.6, y: 1.55, w: 12.1, colW: [1.55, 2.75, 3.0, 2.2, 2.6], rowH: 0.43, border: { type: "solid", pt: 0.5, color: HEX.line }, margin: [2, 6, 2, 6] });
    card(s, 0.6, 5.65, 12.1, 1.2, "DCE6DF", "gap callout");
    dot(s, ic.book, 0.85, 5.95, 0.6, HEX.teal, "gap");
    txt(s, [
      { text: "Existing strategies — ", options: { bold: true, color: C.text2 } },
      { text: "rule-based (MA crossovers, RSI), momentum, news sentiment and single ML classifiers — we re-tested these on NSE data (results on slide 10); each solves only one piece. ", options: {} },
      { text: "The gap: ", options: { bold: true, color: HEX.teal } },
      { text: "we found no system that combines cost-aware labels, regime detection, ML + DL ensembling, RL sizing and microsecond inference, validated walk-forward on Indian market data.", options: {} },
    ], { x: 1.65, y: 5.75, w: 10.9, h: 1.0, fontSize: 14, valign: "middle" });
    s.addNotes("We reviewed four strands: classic strategies (momentum, moving-average trend filters), machine learning for asset pricing, deep learning, and financial-ML methodology, plus regime models, NLP and reinforcement learning. Each row shows the finding, its limitation, and exactly how we use it. We also replicated one 2026 FinBERT paper on Indian data: it claimed +123% but returned −9.8% once look-ahead and costs were removed — which shaped our cost-first design.");
  }

  // ====================== 4. DATASET ======================
  pres.addSection({ title: "Dataset" });
  {
    const s = content("Dataset", "CRITERION 3 · DATASET IDENTIFICATION", "Five years of NSE market, order-book, filings and news data");
    const big = [["495", "NIFTY 500 stocks"], ["~229 M", "1-minute OHLCV bars"], ["Oct 2021 – Oct 2026", "5 years, 1,240+ sessions"], ["2.5 GB", "compressed 1-minute data"]];
    big.forEach(([v, l], i) => {
      const x = 0.6 + i * 3.08;
      card(s, x, 1.55, 2.85, 1.15, HEX.navy, "stat " + l);
      txt(s, v, { x: x + 0.2, y: 1.62, w: 2.5, h: 0.62, fontSize: i === 2 ? 19 : 28, bold: true, color: HEX.mint, valign: "middle", fontFace: "Cambria" });
      txt(s, l, { x: x + 0.2, y: 2.22, w: 2.5, h: 0.38, fontSize: 12, color: "EFE6D6" });
    });
    const hdr = { bold: true, color: HEX.white, fill: { color: HEX.teal }, fontSize: 12, valign: "middle" };
    const rows = [
      ["Dataset", "Source", "Frequency", "Key fields", "Used for"],
      ["Intraday OHLCV", "Fyers API (NSE)", "1-minute, 09:15–15:30", "open, high, low, close, volume", "Price features, intraday simulation"],
      ["Daily / weekly bars", "Fyers API (NSE)", "1D, 1W (553k daily rows)", "OHLCV", "Momentum, 200-day MA, regime"],
      ["Order book (L1)", "NSE tick-by-tick bid/ask", "Tick", "best bid / ask, sizes", "Spread and slippage model"],
      ["Corporate events", "NSE announcements, results, board meetings", "Event", "filing type, time, results figures", "Event and fundamentals features"],
      ["Market positioning", "NSE delivery %, F&O OI, bulk & block deals", "Daily", "delivery %, open interest, deal value", "Flow features"],
      ["News", "Google News (44,656 headlines), GDELT", "Daily", "headline, date, stock", "FinBERT sentiment"],
    ];
    const data = rows.map((r, i) => r.map((c, j) => ({ text: c, options: i === 0 ? hdr : { fontSize: 12, color: HEX.ink, bold: j === 0, fill: { color: i % 2 ? HEX.panel2 : HEX.panel }, valign: "middle" } })));
    s.addTable(data, { x: 0.6, y: 2.95, w: 12.1, colW: [2.0, 3.1, 2.2, 2.6, 2.2], rowH: 0.48, border: { type: "solid", pt: 0.5, color: HEX.line }, margin: [2, 6, 2, 6] });
    txt(s, "Measured quality (20-stock random sample of the 1-min data, 8.07 M bars): 94.2% of sessions complete (375 bars), 0 duplicate timestamps, 0 missing values, 0.001% OHLC-inconsistent bars. Daily panel: 553,009 rows, 0 missing values.", { x: 0.6, y: 6.45, w: 12.1, h: 0.45, fontSize: 11, color: C.accent6, italic: true });
    s.addNotes("Our main dataset is one-minute OHLCV candles for 495 NIFTY 500 stocks from October 2021 to October 2026 — about 229 million bars, roughly 375 per stock per session. We add daily and weekly bars, NSE tick-by-tick best bid and ask for spread and slippage, corporate filings and results, delivery percentage, F&O open interest, bulk and block deals, and 44,656 news headlines for FinBERT. Every source has a clear use in the pipeline.");
  }

  // ====================== 5. DATA UNDERSTANDING ======================
  {
    const s = content("Dataset", "CRITERION 3 · DATASET UNDERSTANDING", "We know the data's regimes, gaps and biases before modelling");
    // left: quality pipeline
    txt(s, "Data-quality pipeline", { x: 0.6, y: 1.55, w: 6, h: 0.4, fontSize: 17, bold: true, color: C.text2, fontFace: "Cambria" });
    const steps = [
      ["Timestamps", "All bars converted to IST; 375 bars per full session; holidays and half-days flagged"],
      ["Gaps & outliers", "Sample check: 94.2% of sessions complete, 0 duplicates; gaps filled only within a session; extreme values clipped"],
      ["Corporate actions", "Prices adjusted for splits and bonuses so returns are continuous"],
      ["Leakage guard", "Each feature uses only data available before the decision time (filings timestamped)"],
      ["Bias disclosure", "Universe is today's NIFTY 500 list → survivorship bias, reported with every result"],
    ];
    steps.forEach(([h, d], i) => {
      const y = 2.05 + i * 0.93;
      s.addShape(pres.shapes.OVAL, { x: 0.6, y, w: 0.45, h: 0.45, fill: { color: HEX.teal }, line: { color: HEX.teal }, objectName: "step " + (i + 1) });
      txt(s, String(i + 1), { x: 0.6, y, w: 0.45, h: 0.45, fontSize: 14, bold: true, color: HEX.white, align: "center", valign: "middle" });
      txt(s, h, { x: 1.25, y: y - 0.02, w: 5.2, h: 0.32, fontSize: 15, bold: true, color: C.text2 });
      txt(s, d, { x: 1.25, y: y + 0.3, w: 5.3, h: 0.55, fontSize: 12, color: C.accent6 });
    });
    // right: regime chart
    s.addChart(pres.charts.BAR, [{ name: "NIFTY 500 equal-weight return", labels: ["2023", "2024", "2025", "2026 YTD"], values: [62, 37, 7, 0] }], {
      x: 7.0, y: 1.5, w: 5.7, h: 3.2, barDir: "col", chartColors: [HEX.teal],
      showTitle: true, title: "Sample spans bull, slowing and flat markets (%)", titleFontSize: 13, titleColor: HEX.ink, titleFontFace: "+mn-lt",
      showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelColor: HEX.ink, dataLabelFormatCode: '0"%"', dataLabelFontFace: "+mn-lt",
      catAxisLabelColor: HEX.muted, valAxisLabelColor: HEX.muted, catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
      valGridLine: { color: HEX.line, size: 0.5 }, catGridLine: { style: "none" }, showLegend: false, valAxisMaxVal: 70, valAxisMinVal: 0, valAxisLabelFormatCode: '0"%"',
      objectName: "market regime chart",
    });
    // walk-forward timeline
    txt(s, "Walk-forward: ~49k stock-days per test year · 52% positive", { x: 7.0, y: 4.9, w: 5.7, h: 0.35, fontSize: 14, bold: true, color: C.text2 });
    const yrs = ["2021-22", "2023", "2024", "2025", "2026"];
    for (let k = 0; k < 4; k++) {
      const y = 5.3 + k * 0.38;
      yrs.forEach((yr, j) => {
        const x = 7.0 + j * 1.14;
        let fill = "DCCDB3", tc = HEX.muted, label = "";
        if (j <= k) { fill = "A8C0B2"; tc = HEX.ink; label = "train"; }
        if (j === k + 1) { fill = HEX.amber; tc = HEX.ink; label = "test " + yr; }
        s.addShape(pres.shapes.RECTANGLE, { x, y, w: 1.08, h: 0.3, fill: { color: fill }, line: { color: HEX.white }, objectName: `fold ${k + 1} ${yr}` });
        if (label) txt(s, label, { x, y, w: 1.08, h: 0.3, fontSize: 10, color: tc, align: "center", valign: "middle", bold: j === k + 1 });
      });
    }
    s.addNotes("Before modelling we checked timestamps, session lengths, gaps, outliers and corporate actions, and built a leakage guard so every feature only uses information available before the trade decision. We also disclose survivorship bias. The chart shows the sample covers a strong bull year, a slower year and flat markets, so the models are tested across regimes. Validation is walk-forward: train on everything up to a year, test on the next unseen year, then roll forward; 2026 is fully out of sample.");
  }

  // ====================== 6. METHODOLOGY ======================
  pres.addSection({ title: "Methodology" });
  {
    const s = content("Methodology", "CRITERION 4 · PROPOSED AI / ML / DL METHODOLOGY", "A layered model stack: baselines → ML → DL → ensemble → RL");
    const layers = [
      [ic.chart, "Baselines", "Buy & hold · Momentum (6–12 m, vol-adjusted) + 200-day MA · Logistic Regression", "Benchmarks every model must beat after cost", HEX.muted],
      [ic.layer, "Machine learning", "LightGBM (core) · XGBoost · Random Forest on 62 pre-open features in 7 groups", "Best accuracy-per-microsecond on tabular data", HEX.teal],
      [ic.brain, "Deep learning", "MLP on the same features · LSTM on 5-day sequences of 24 price features", "Captures non-linear and temporal patterns trees miss", "B08D4F"],
      [ic.cogs, "Hybrid ensemble", "Score = 0.50·rank(LightGBM) + 0.25·rank(MLP) + 0.25·rank(LSTM)", "Rank-averaging lowers variance across model types", "3E5F57"],
      [ic.shield, "Regime detection", "Statistical Jump Model · Gaussian HMM (causal filter) · 200-day MA", "Cuts exposure in stressed markets", HEX.amber],
      [ic.robot, "Reinforcement learning", "DQN agent chooses exposure 25 / 50 / 75 / 100% with a Kelly log-growth reward", "Learns position size from regime and recent P&L", HEX.red],
      [ic.news, "NLP (optional)", "FinBERT sentiment on pre-market headlines", "Adds news context; switched off if it adds no value", HEX.green],
    ];
    txt(s, "Layer", { x: 1.3, y: 1.5, w: 2.5, h: 0.3, fontSize: 11, bold: true, color: C.accent6 });
    txt(s, "Models", { x: 3.95, y: 1.5, w: 5, h: 0.3, fontSize: 11, bold: true, color: C.accent6 });
    txt(s, "Why", { x: 9.35, y: 1.5, w: 3, h: 0.3, fontSize: 11, bold: true, color: C.accent6 });
    layers.forEach(([im, h, m, why, col], i) => {
      const y = 1.85 + i * 0.72;
      card(s, 0.6, y, 12.1, 0.62, i % 2 ? HEX.panel2 : HEX.panel, "layer " + h);
      dot(s, im, 0.72, y + 0.08, 0.46, col, h);
      txt(s, h, { x: 1.3, y, w: 2.55, h: 0.62, fontSize: 14, bold: true, color: C.text2, valign: "middle" });
      txt(s, m, { x: 3.95, y, w: 5.25, h: 0.62, fontSize: 12, valign: "middle" });
      txt(s, why, { x: 9.35, y, w: 3.25, h: 0.62, fontSize: 12, color: C.accent6, valign: "middle", italic: true });
    });
    s.addNotes("The methodology is deliberately layered so every step must beat the one below it after costs. Baselines first: buy and hold, a momentum portfolio with a 200-day moving-average filter, and logistic regression. Then gradient-boosted trees, with LightGBM as the core because it gives the best accuracy per microsecond. Deep learning adds an MLP and an LSTM on five-day sequences. We rank-average the three into a hybrid score. A regime model and a DQN agent decide how much capital to deploy, and FinBERT is an optional news layer we keep only if it adds value. The 62 features fall into 7 groups: price and volatility, technical indicators, filings, results calendar, fundamentals, delivery, and F&O and block deals.");
  }

  // ====================== 7. TRAINING & EVALUATION ======================
  {
    const s = content("Methodology", "CRITERION 4 · METHODOLOGY: TRAINING, VALIDATION AND EVALUATION", "Designed from day one to be judged on profit, risk and latency");
    const cols = [
      [ic.flask, "Labels & training", HEX.teal, [
        "Cost-aware labels: 1 only if net return after costs > 0",
        "Triple-barrier exits: profit-take, stop-loss, time limit",
        "Yearly walk-forward retraining; tuning on training folds only",
        "Scalers and imputers fit on train data only"]],
      [ic.rupee, "Realistic costs", HEX.amber, [
        "STT, exchange fees, SEBI fee, GST, stamp duty",
        "Slippage from the NSE bid–ask spread",
        "Stress tests at +5 / +10 / +20 bps extra cost",
        "No leverage: exposure capped at 1×"]],
      [ic.chart, "Metrics → Review 3", "B08D4F", [
        "Prediction: accuracy, precision, F1, ROC-AUC, win rate",
        "Profit: net P&L, CAGR, Sharpe, Sortino, profit factor",
        "Risk: max drawdown, volatility, VaR / CVaR",
        "Speed: µs per prediction (p50 / p99), training time"]],
    ];
    cols.forEach(([im, h, col, items], i) => {
      const x = 0.6 + i * 4.1;
      card(s, x, 1.6, 3.85, 4.15, HEX.panel, "col " + h);
      dot(s, im, x + 0.25, 1.85, 0.6, col, h);
      txt(s, h, { x: x + 1.0, y: 1.85, w: 2.75, h: 0.6, fontSize: 16, bold: true, color: C.text2, valign: "middle" });
      txt(s, items.map((t, k) => ({ text: t, options: { bullet: { indent: 14 }, breakLine: k < items.length - 1 } })), { x: x + 0.25, y: 2.7, w: 3.4, h: 2.9, fontSize: 15, paraSpaceAfter: 8, color: C.text1 });
    });
    card(s, 0.6, 6.0, 12.1, 0.85, HEX.navy, "baseline rule");
    txt(s, [
      { text: "Acceptance rule:  ", options: { bold: true, color: HEX.mint } },
      { text: "a model enters the platform only if it beats the momentum and buy-and-hold baselines on out-of-sample Sharpe after all costs.", options: { color: HEX.white } },
    ], { x: 0.9, y: 6.0, w: 11.6, h: 0.85, fontSize: 15, valign: "middle" });
    s.addNotes("This slide answers the organisers' note that accuracy alone will not decide the winner. Labels are cost-aware so the model learns to predict profit, not direction. Every Indian cost component is modelled, plus slippage from the real bid-ask spread, and we stress-test with extra cost. The metrics are chosen to map one-to-one to Review 3: prediction, profitability, risk and latency. And a model only enters the platform if it beats the baselines out of sample after costs.");
  }

  // ====================== 8. MATHEMATICAL FORMULATION ======================
  pres.addSection({ title: "Formulation" });
  {
    const s = content("Formulation", "CRITERION 5 · MATHEMATICAL FORMULATION", "The trading problem written as an optimisation");
    // objective banner
    card(s, 0.6, 1.5, 12.1, 1.15, HEX.navy, "objective");
    txt(s, [
      { text: "Objective   ", options: { bold: true, color: HEX.mint, fontFace: "Calibri", fontSize: 14 } },
      { text: "max E[ ln(1 + Rₚ,ₜ) ]    s.t.   Σᵢ |wᵢ,ₜ| ≤ 1 (no leverage),   MDD ≤ MDDₘₐₓ,   Rₚ,ₜ = Σᵢ wᵢ,ₜ rᵢ,ₜ − cₜ", options: { color: HEX.white, fontFace: "Cambria Math", fontSize: 17 } },
    ], { x: 0.9, y: 1.55, w: 11.6, h: 0.6, valign: "middle" });
    txt(s, "where  i = stock,  t = trading day,  w = portfolio weight,  r = return,  c = total cost,  h = holding horizon,  a = RL exposure level,  MDDₘₐₓ = drawdown limit", { x: 0.9, y: 2.15, w: 11.6, h: 0.4, fontSize: 12, color: "EFE6D6", italic: true });
    const eq = [
      ["Return & cost", "rᵢ,ₜ = ln(Pᵢ,ₜ / Pᵢ,ₜ₋₁)      cₜ = STT + fees + GST + stamp + ½·spread"],
      ["Cost-aware label", "yᵢ,ₜ = 1  if  rᵢ,ₜ₊ₕ − c > 0,  else 0"],
      ["LightGBM", "F(x) = Σₘ η fₘ(x);   min Σ ℓ(y, F(x)) + Σₘ (γTₘ + ½λ‖wₘ‖²)"],
      ["LSTM", "cₜ = fₜ⊙cₜ₋₁ + iₜ⊙c̃ₜ,   hₜ = oₜ⊙tanh(cₜ),   p = σ(W·h₅ + b)"],
      ["Hybrid score", "sᵢ = 0.5·rank(LightGBM) + 0.25·rank(MLP) + 0.25·rank(LSTM)"],
      ["Jump-Model regime", "min Σₜ ‖xₜ − μ(zₜ)‖² + λ Σₜ 1[zₜ ≠ zₜ₋₁]"],
      ["DQN sizing", "Q ← Q + α[r + γ·max Q(s′,a′) − Q],  r = ln(1 + a·R),  a ∈ {¼,½,¾,1}"],
      ["Risk metrics", "Sharpe = √252 · μ(R)/σ(R)      MDD = maxₜ (peakₜ − Eₜ)/peakₜ"],
    ];
    eq.forEach(([h, e], i) => {
      const col = i % 2, row = Math.floor(i / 2);
      const x = 0.6 + col * 6.15, y = 2.85 + row * 1.0;
      card(s, x, y, 5.95, 0.88, HEX.panel, "eq " + h);
      txt(s, h.toUpperCase(), { x: x + 0.2, y: y + 0.08, w: 5.6, h: 0.25, fontSize: 11, bold: true, color: C.accent1, charSpacing: 1 });
      txt(s, e, { x: x + 0.2, y: y + 0.33, w: 5.6, h: 0.5, fontSize: 13, fontFace: "Cambria Math", color: C.text1, valign: "middle", fit: "shrink" });
    });
    s.addNotes("We write the problem as maximising expected log growth of the portfolio — the Kelly criterion — subject to no leverage and a drawdown limit, with returns measured net of cost. The eight boxes are the building blocks: log returns and the full cost model; the cost-aware label; LightGBM's regularised boosting objective; the LSTM cell; the rank-averaged hybrid score; the Jump Model, which is k-means with a penalty lambda for switching regime; the DQN Bellman update with a Kelly log-growth reward over four exposure levels; and the risk metrics we report.");
  }

  // ====================== 9. ARCHITECTURE ======================
  {
    const s = content("Formulation", "CRITERION 5 · SOLUTION ARCHITECTURE", "From raw NSE data to a live paper-trading dashboard");
    const boxes = [
      [ic.db, "Data layer", "1-min & daily OHLCV, L1 order book, filings, F&O, news", HEX.muted],
      [ic.layer, "Feature engine", "62 pre-open features, 7 groups; causal only", HEX.teal],
      [ic.brain, "Strategy engine", "Momentum + 200-DMA · LightGBM / MLP / LSTM hybrid · Jump / HMM regime · FinBERT", "B08D4F"],
      [ic.shield, "Risk manager", "DQN exposure · stops · 1× cap · cost check", HEX.amber],
      [ic.flask, "Backtester + Paper trading", "Walk-forward, full costs, slippage stress", "3E5F57"],
      [ic.desktop, "AI-powered trading platform", "FastAPI, WebSocket, live signals and charts", HEX.red],
    ];
    const bw = 1.82, gap = 0.234;
    boxes.forEach(([im, h, d, col], i) => {
      const x = 0.6 + i * (bw + gap), y = 1.65;
      card(s, x, y, bw, 2.6, HEX.panel, "arch " + h);
      dot(s, im, x + (bw - 0.6) / 2, y + 0.2, 0.6, col, h);
      txt(s, h, { x: x + 0.1, y: y + 0.9, w: bw - 0.2, h: 0.55, fontSize: 13.5, bold: true, color: C.text2, align: "center", valign: "middle" });
      txt(s, d, { x: x + 0.12, y: y + 1.45, w: bw - 0.24, h: 1.2, fontSize: 11, color: C.accent6, align: "center" });
      if (i < boxes.length - 1) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + bw + 0.03, y: y + 1.2, w: gap - 0.06, h: 0.3, fill: { color: "C9BFA6" }, line: { color: "C9BFA6" }, objectName: "arrow " + i });
    });
    // latency budget
    txt(s, "Latency budget (measured on CPU, warm)", { x: 0.6, y: 4.7, w: 6.5, h: 0.35, fontSize: 16, bold: true, color: C.text2, fontFace: "Cambria" });
    const lat = [["~17 µs", "LightGBM per stock (numba-compiled trees)"], ["~100 µs", "all three models, one stock"], ["~40 µs", "decision at the opening auction"], ["~5.5 ms", "full-universe scoring (was 88 ms)"]];
    lat.forEach(([v, l], i) => {
      const x = 0.6 + i * 3.08;
      card(s, x, 5.15, 2.85, 1.0, HEX.navy, "lat " + i);
      txt(s, v, { x: x + 0.2, y: 5.2, w: 2.5, h: 0.5, fontSize: 22, bold: true, color: HEX.mint, fontFace: "Cambria", valign: "middle" });
      txt(s, l, { x: x + 0.2, y: 5.68, w: 2.55, h: 0.42, fontSize: 11, color: "EFE6D6" });
    });
    txt(s, "Stack: Python 3.11 · pandas · LightGBM · XGBoost · PyTorch · hmmlearn · numba · FastAPI + WebSocket · Plotly web terminal", { x: 0.6, y: 6.4, w: 12.1, h: 0.4, fontSize: 12, color: C.accent6, italic: true });
    s.addNotes("This is the end-to-end architecture. Data flows into a causal feature engine, then the strategy engine runs the momentum sleeve, the ML/DL hybrid, the regime models and optional FinBERT. The risk manager applies RL sizing, stops and the no-leverage cap, the backtester validates walk-forward with full costs, and the paper-trading layer streams live signals to a web dashboard. Latency is engineered in from the start: LightGBM runs in about 17 microseconds per stock, and the opening-auction decision in about 40 microseconds.");
  }

  // ====================== 10. EVIDENCE + ROADMAP (dark) ======================
  pres.addSection({ title: "Closing" });
  {
    const s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Closing" });
    txt(s, "PRE-TEST EVIDENCE & REVIEW 1 DELIVERABLES", { x: 0.6, y: 0.32, w: 9, h: 0.32, fontSize: 12, bold: true, color: HEX.mint, charSpacing: 1 });
    txt(s, "Pre-tests already shaped the design", { x: 0.6, y: 0.62, w: 7.3, h: 0.75, fontSize: 30, bold: true, color: HEX.white, fontFace: "Cambria", valign: "middle" });
    s.addChart(pres.charts.BAR, [{ name: "Sharpe after costs", labels: ["5-min intraday ML", "Daily ML (NIFTY 50)", "FinBERT news only", "Momentum + 200-DMA", "NIFTY 500 buy & hold", "Lakshmi (integrated)"], values: [-5.5, -0.55, -1.43, 1.14, 1.41, 5.69] }], {
      x: 0.5, y: 1.55, w: 7.2, h: 4.9, barDir: "bar", chartColors: [HEX.mint], invertedColors: [HEX.red],
      showTitle: true, title: "Out-of-sample Sharpe ratio after costs (walk-forward)", titleFontSize: 13, titleColor: "F2EADB", titleFontFace: "+mn-lt",
      showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 11, dataLabelColor: "F2EADB", dataLabelFormatCode: "0.0", dataLabelFontFace: "+mn-lt",
      catAxisLabelColor: "EFE6D6", valAxisLabelColor: "C9BFA6", catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
      valGridLine: { color: "4A6B64", size: 0.5 }, catGridLine: { style: "none" }, showLegend: false, valAxisMinVal: -8, valAxisMaxVal: 7,
      catAxisLabelPos: "low", objectName: "pretest sharpe chart",
    });
    txt(s, "Intraday-only ML and news-only models lost money after costs — so we moved to cost-aware labels, pre-open ranking, regime control and RL sizing. Survivorship bias applies to all rows.", { x: 0.6, y: 6.5, w: 7.0, h: 0.6, fontSize: 11, color: "C9BFA6", italic: true });
    // Review 1 expected deliverables — coverage checklist
    txt(s, "Review 1 expected deliverables", { x: 8.1, y: 1.55, w: 4.6, h: 0.4, fontSize: 16, bold: true, color: HEX.white, fontFace: "Cambria" });
    const dl = [
      ["Clearly defined algorithmic trading problem", "Slide 2: net-of-cost, risk-controlled, low-latency trading on NSE"],
      ["Dataset (historical OHLCV, order book, etc.)", "Slides 4–5: 1-min OHLCV, L1 order book, filings, F&O, news"],
      ["Proposed model architecture and methodology", "Slides 6, 7, 9: ML + DL + RL stack, end-to-end pipeline"],
      ["Initial mathematical formulation", "Slide 8: Kelly objective, labels, model and risk equations"],
    ];
    dl.forEach(([h, d], i) => {
      const y = 2.05 + i * 1.08;
      s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.1, y, w: 4.6, h: 0.95, rectRadius: 0.08, fill: { color: HEX.slate }, line: { color: "4A6B64" }, objectName: "deliverable " + (i + 1) });
      s.addImage({ data: ic.checkLight, x: 8.25, y: y + 0.14, w: 0.3, h: 0.3, objectName: "tick " + (i + 1), altText: "covered" });
      txt(s, h, { x: 8.7, y: y + 0.08, w: 3.9, h: 0.4, fontSize: 13, bold: true, color: "FBF7F0", valign: "middle" });
      txt(s, d, { x: 8.7, y: y + 0.48, w: 3.9, h: 0.4, fontSize: 11, color: "EFE6D6" });
    });
    txt(s, "Next — Review 2: trained ML / DL / RL models and signals · Review 3: profit, risk, latency, live demo", { x: 8.1, y: 6.42, w: 4.6, h: 0.5, fontSize: 11, color: "C9BFA6", italic: true });
    txt(s, "Thank you  ·  Questions?", { x: 8.1, y: 0.62, w: 4.6, h: 0.75, valign: "middle", fontSize: 18, bold: true, color: HEX.mint, align: "right", fontFace: "Cambria" });
    s.addNotes("We close with evidence, not promises. We pre-tested the obvious approaches on our data: intraday ML and news-only FinBERT both lost money after costs, and momentum with a 200-day filter was positive but did not beat buy and hold on Sharpe. Those failures directly shaped the design you saw: cost-aware labels, pre-open ranking, regime control and RL sizing. The integrated platform's walk-forward Sharpe is 5.69 after costs, with survivorship bias disclosed. On the right, every expected Review 1 deliverable is mapped to the slide that covers it. Review 2 delivers the trained models and code, and Review 3 the full performance results and live demo. Thank you — happy to take questions.");
  }

  const out = path.join(__dirname, "Lakshmi_Review1.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
