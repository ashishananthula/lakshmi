/* Lakshmi "teal glass" theme behaviour (only active when <body class="teal">): top mega menu with tabs,
   dark / light mode switch, chart palette. The default blue-white theme never loads this file. */
(() => {
  if (!document.body.classList.contains("teal")) return;
  const PAL = { dark: { teal: "#2AD1C9", blue: "#5cc8d6", amber: "#e8a33d", red: "#DC2626", green: "#22c55e", violet: "#8aa0b8", grey: "#7f8b8a", muted: "#97a3a2" },
    light: { teal: "#0d9488", blue: "#0284c7", amber: "#d97706", red: "#dc2626", green: "#16a34a", violet: "#64748b", grey: "#94a3b8", muted: "#587471" } };

  /* no purple in this theme: swap the purple initials-badge colours for teal / slate tones */
  const SWAP = { "#7c3aed": "#0e7490", "#4f46e5": "#0369a1", "#9333ea": "#475569", "#db2777": "#b45309" };
  Object.keys(SWAP).forEach(k => { const i = LOGO_BG.indexOf(k); if (i >= 0) LOGO_BG[i] = SWAP[k]; });
  /* ---- mode switch ---- */
  const btn = document.createElement("button"); btn.type = "button"; btn.className = "mode-btn"; btn.id = "mode-btn";
  const right = document.querySelector(".top-right"); right.insertBefore(btn, document.getElementById("umenu"));
  const setMode = (m, redraw) => {
    document.body.dataset.mode = m; try { localStorage.lkMode = m; } catch (e) { }
    Object.assign(C, PAL[m]);
    btn.textContent = m === "dark" ? "☀" : "☾"; btn.title = m === "dark" ? "Switch to light mode" : "Switch to dark mode";
    if (redraw && typeof AUTH !== "undefined" && AUTH.token) route();
  };
  let saved = "dark"; try { saved = localStorage.lkMode === "light" ? "light" : "dark"; } catch (e) { }
  setMode(saved, false);
  btn.onclick = () => setMode(document.body.dataset.mode === "dark" ? "light" : "dark", true);

  /* ---- mega menu: one "Platform" entry, two tabs, two-column lists ---- */
  const nav = document.getElementById("nav"), dds = [...nav.querySelectorAll(":scope > .dd")];
  if (dds.length) {
    const mega = document.createElement("div"); mega.className = "mega";
    const names = ["Analytics Suite", "Control"];
    mega.innerHTML = `<button class="mega-btn" type="button">Platform ▾</button><div class="mega-panel"><div class="mega-tabs">${dds.map((_, i) => `<button type="button" data-mt="${i}" class="${i ? "" : "on"}">${names[i] || "More"}</button>`).join("")}</div>
      ${dds.map((_, i) => `<div class="mega-body ${i ? "" : "on"}" data-mb="${i}"></div>`).join("")}</div>`;
    dds.forEach((d, i) => { const body = mega.querySelector(`[data-mb="${i}"]`); [...d.querySelectorAll(".ddm > a")].forEach(a => body.appendChild(a)); d.remove(); });
    nav.appendChild(mega);
    const tab = i => { mega.querySelectorAll("[data-mt]").forEach(b => b.classList.toggle("on", b.dataset.mt === String(i))); mega.querySelectorAll("[data-mb]").forEach(b => b.classList.toggle("on", b.dataset.mb === String(i))); };
    mega.querySelectorAll("[data-mt]").forEach(b => { b.onmouseenter = () => tab(b.dataset.mt); b.onclick = e => { e.stopPropagation(); tab(b.dataset.mt); }; });
    let t = null;
    const open = () => { clearTimeout(t); const cur = mega.querySelector(".mega-body a.on"); if (cur) tab(cur.parentElement.dataset.mb); mega.classList.add("open"); };
    const close = () => { t = setTimeout(() => mega.classList.remove("open"), 180); };
    mega.onmouseenter = open; mega.onmouseleave = close;
    mega.querySelector(".mega-btn").onclick = e => { e.stopPropagation(); open(); };
    mega.querySelectorAll(".mega-body a").forEach(a => a.addEventListener("click", () => mega.classList.remove("open")));
    document.addEventListener("click", e => { if (!mega.contains(e.target)) mega.classList.remove("open"); });
  }
})();
