/* Deals tracker page: reads data/deals_history.csv, filters, charts, sorts and downloads it. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const URL_CSV = "../data/deals_history.csv";
  const PAGE = 300;
  const state = { rows: [], header: [], view: [], sort: { key: "date", dir: -1 }, shown: PAGE };

  // Columns shown in the table (the CSV keeps every column).
  const COLS = [
    ["date", "Date"], ["investor", "Investor"], ["investor_type", "Type"], ["action", "Action"], ["symbol", "Stock"],
    ["shares", "Shares", "n0"], ["deal_price", "Deal price", "n2"], ["amount_cr", "Amount (₹ cr)", "n2"],
    ["last_price", "Last price", "n2"], ["last_price_change_pct", "Change %", "pct"],
    ["pct_of_total_shares", "% of total shares", "n3"], ["pct_of_day_volume", "% of day volume", "n1"],
    ["delivery_pct", "Delivery %", "n1"], ["deal_type", "Deal"],
  ];
  const NUMERIC = new Set(["shares", "deal_price", "amount_rs", "amount_cr", "last_price", "prev_day_last_price",
    "last_price_change_pct", "close_price", "prev_close", "close_change_pct", "total_shares", "pct_of_total_shares",
    "day_volume", "pct_of_day_volume", "delivery_pct"]);

  const el = (tag, cls, text, parent) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    if (parent) parent.appendChild(n);
    return n;
  };
  const sv = (tag, attrs, parent) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
    if (parent) parent.appendChild(n);
    return n;
  };
  const fmt = (v, f) => {
    if (v == null || v === "" || Number.isNaN(v)) return "–";
    if (f === "n0") return Math.round(v).toLocaleString("en-IN");
    if (f === "n1") return v.toLocaleString("en-IN", { maximumFractionDigits: 1 });
    if (f === "n2") return v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    if (f === "n3") return v.toLocaleString("en-IN", { maximumFractionDigits: 3 });
    if (f === "pct") return `${v > 0 ? "▲ +" : v < 0 ? "▼ −" : ""}${Math.abs(v).toFixed(2)}%`;
    return String(v);
  };
  const cr = (v) => "₹" + (Math.abs(v) >= 100 ? Math.round(Math.abs(v)).toLocaleString("en-IN") : Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 1 })) + " cr";

  // RFC 4180 CSV (quoted fields may hold commas, quotes and newlines).
  function parseCsv(text) {
    const out = []; let row = [], field = "", q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else q = false; }
        else field += c;
      } else if (c === '"') q = true;
      else if (c === ",") { row.push(field); field = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(field); field = "";
        if (row.length > 1 || row[0] !== "") out.push(row);
        row = [];
      } else field += c;
    }
    if (field !== "" || row.length) { row.push(field); out.push(row); }
    return out;
  }
  const csvCell = (v) => /[",\n\r]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;

  // ---------- filters ----------
  const F = { from: $("f-from"), to: $("f-to"), inv: $("f-inv"), sym: $("f-sym"), type: $("f-type"), act: $("f-act"), deal: $("f-deal"), min: $("f-min") };
  function filtered() {
    const from = F.from.value, to = F.to.value, inv = F.inv.value.trim().toUpperCase(), sym = F.sym.value.trim().toUpperCase();
    const min = parseFloat(F.min.value);
    return state.rows.filter((r) =>
      (!from || r.date >= from) && (!to || r.date <= to) &&
      (!inv || r.investor.toUpperCase().includes(inv)) && (!sym || r.symbol.toUpperCase().includes(sym)) &&
      (!F.type.value || r.investor_type === F.type.value) && (!F.act.value || r.action === F.act.value) &&
      (!F.deal.value || r.deal_type === F.deal.value) && (Number.isNaN(min) || (r.amount_cr || 0) >= min));
  }

  function apply() {
    const v = filtered();
    const { key, dir } = state.sort;
    v.sort((a, b) => {
      const x = a[key], y = b[key];
      if (x == null || x === "") return 1;
      if (y == null || y === "") return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * dir || (b.amount_cr || 0) - (a.amount_cr || 0);
    });
    state.view = v;
    state.shown = PAGE;
    renderTotals(); renderChart(); renderTable();
    $("count").textContent = `${v.length.toLocaleString("en-IN")} of ${state.rows.length.toLocaleString("en-IN")} deals`;
  }

  // ---------- summary ----------
  function renderTotals() {
    const box = $("totals");
    box.replaceChildren();
    const v = state.view;
    const buy = v.filter((r) => r.action === "BUY").reduce((a, r) => a + (r.amount_cr || 0), 0);
    const sell = v.filter((r) => r.action === "SELL").reduce((a, r) => a + (r.amount_cr || 0), 0);
    const days = new Set(v.map((r) => r.date)).size;
    const stat = (lab, val, sub, side) => {
      const s = el("div", "stat", null, box);
      el("div", "lab", lab, s);
      const x = el("div", "v", null, s);
      if (side) el("i", "tri " + side, null, x);
      x.appendChild(document.createTextNode(val));
      el("div", "sub", sub, s);
    };
    stat("Bought", cr(buy), `${v.filter((r) => r.action === "BUY").length} deals`, "buy");
    stat("Sold", cr(sell), `${v.filter((r) => r.action === "SELL").length} deals`, "sell");
    stat("Net", (buy - sell >= 0 ? "+" : "−") + cr(buy - sell), `${days} trading day${days === 1 ? "" : "s"}`);
  }

  // ---------- daily chart: bought above zero, sold below ----------
  function renderChart() {
    const host = $("chart");
    host.replaceChildren();
    const byDay = new Map();
    for (const r of state.view) {
      const d = byDay.get(r.date) || { buy: 0, sell: 0 };
      d[r.action === "BUY" ? "buy" : "sell"] += r.amount_cr || 0;
      byDay.set(r.date, d);
    }
    const days = [...byDay.keys()].sort();
    if (!days.length) { el("p", "muted", "No deals match these filters.", host); return; }
    const W = Math.max(320, host.clientWidth), H = 220, padL = 64, padB = 22, padT = 10;
    const max = Math.max(1, ...days.map((d) => Math.max(byDay.get(d).buy, byDay.get(d).sell)));
    const svg = sv("svg", { width: W, height: H, role: "img", "aria-label": `Daily bought and sold over ${days.length} days` }, host);
    const mid = padT + (H - padT - padB) / 2, half = (H - padT - padB) / 2;
    const step = (W - padL - 6) / days.length, bw = Math.max(1, Math.min(26, step - 2));
    sv("line", { x1: padL, x2: W - 4, y1: mid, y2: mid, class: "base", stroke: "var(--edge-hi)" }, svg);
    for (const [v, y] of [[max, padT + 4], [-max, H - padB]]) {
      const t = sv("text", { x: padL - 8, y, "text-anchor": "end", class: "lbl-2" }, svg);
      t.textContent = (v > 0 ? "▲ " : "▼ ") + cr(Math.abs(v));
    }
    days.forEach((d, i) => {
      const x = padL + i * step + (step - bw) / 2, v = byDay.get(d);
      const hb = (v.buy / max) * half, hs = (v.sell / max) * half;
      const g = sv("g", { tabindex: 0 }, svg);
      if (v.buy) sv("rect", { x, y: mid - hb, width: bw, height: Math.max(1, hb - 1), rx: Math.min(4, bw / 2), class: "seg-buy" }, g);
      if (v.sell) sv("rect", { x, y: mid + 1, width: bw, height: Math.max(1, hs - 1), rx: Math.min(4, bw / 2), class: "seg-sell" }, g);
      sv("rect", { x: padL + i * step, y: padT, width: step, height: H - padT - padB, fill: "transparent" }, g);
      const show = (e) => tipShow(e, d, [["Bought", cr(v.buy)], ["Sold", cr(v.sell)], ["Net", (v.buy - v.sell >= 0 ? "+" : "−") + cr(v.buy - v.sell)]]);
      g.addEventListener("pointermove", show);
      g.addEventListener("focus", (e) => { const r = e.target.getBoundingClientRect(); show({ clientX: r.left, clientY: r.top }); });
      g.addEventListener("pointerleave", tipHide); g.addEventListener("blur", tipHide);
    });
    const every = Math.max(1, Math.ceil(days.length / Math.floor((W - padL) / 70)));
    days.forEach((d, i) => {
      if (i % every && i !== days.length - 1) return;
      const t = sv("text", { x: padL + i * step + step / 2, y: H - 6, "text-anchor": "middle", class: "lbl-2" }, svg);
      t.textContent = new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
    });
  }

  const tip = $("tip");
  function tipShow(e, head, rows) {
    tip.replaceChildren();
    el("b", null, head, tip);
    for (const [k, v] of rows) { const r = el("div", "row", null, tip); el("span", null, k, r); el("span", null, v, r); }
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.min(innerWidth - w - 6, e.clientX + 14) + "px";
    tip.style.top = (e.clientY + 14 + h > innerHeight ? e.clientY - h - 10 : e.clientY + 14) + "px";
  }
  const tipHide = () => { tip.hidden = true; };

  // ---------- table ----------
  function renderTable() {
    const thead = $("tbl").querySelector("thead"), tbody = $("tbl").querySelector("tbody");
    thead.replaceChildren(); tbody.replaceChildren();
    const tr = el("tr", null, null, thead);
    for (const [k, label, f] of COLS) {
      const th = el("th", f ? "num" : null, label + (state.sort.key === k ? (state.sort.dir > 0 ? " ↑" : " ↓") : ""), tr);
      th.tabIndex = 0; th.style.cursor = "pointer";
      th.setAttribute("aria-sort", state.sort.key === k ? (state.sort.dir > 0 ? "ascending" : "descending") : "none");
      const go = () => { state.sort = { key: k, dir: state.sort.key === k ? -state.sort.dir : (f ? -1 : 1) }; apply(); };
      th.addEventListener("click", go);
      th.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    }
    for (const r of state.view.slice(0, state.shown)) {
      const row = el("tr", null, null, tbody);
      for (const [k, , f] of COLS) {
        const td = el("td", f ? "num" : k === "investor" ? "client" : null, null, row);
        if (k === "action") {
          el("span", "dot " + (r.action === "BUY" ? "buy" : "sell"), null, td);
          td.appendChild(document.createTextNode(r.action === "BUY" ? "Buy" : "Sell"));
        } else td.textContent = f ? fmt(r[k], f) : (r[k] || "–");
      }
    }
    $("more").hidden = state.view.length <= state.shown;
    $("more").textContent = `Show more (${(state.view.length - state.shown).toLocaleString("en-IN")} left)`;
  }
  $("more").addEventListener("click", () => { state.shown += PAGE; renderTable(); });

  // ---------- downloads ----------
  $("dl-filtered").addEventListener("click", () => {
    const lines = [state.header.join(",")];
    for (const r of state.view) lines.push(state.header.map((h) => csvCell(r._raw[h] ?? "")).join(","));
    const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const a = el("a", null, null, document.body);
    a.href = URL.createObjectURL(blob);
    a.download = `deals_${F.from.value || "start"}_to_${F.to.value || "latest"}.csv`;
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  });

  // ---------- load ----------
  async function load() {
    try {
      const r = await fetch(`${URL_CSV}?t=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      const rows = parseCsv((await r.text()).replace(/^﻿/, ""));
      state.header = rows.shift() || [];
      state.rows = rows.map((cells) => {
        const o = { _raw: {} };
        state.header.forEach((h, i) => {
          const v = cells[i] ?? "";
          o._raw[h] = v;
          o[h] = NUMERIC.has(h) ? (v === "" ? null : Number(v)) : v;
        });
        return o;
      });
      const days = [...new Set(state.rows.map((r) => r.date))].sort();
      $("status").textContent = days.length
        ? `${state.rows.length.toLocaleString("en-IN")} deals over ${days.length} trading days · ${days[0]} to ${days[days.length - 1]}`
        : "No deals saved yet";
      if (days.length && !F.from.value) { F.from.min = days[0]; F.to.max = days[days.length - 1]; }
      apply();
    } catch (e) {
      console.error(e);
      $("status").textContent = "No history yet. On the publishing computer run:  python scripts/deals_tracker.py";
      $("dl-all").hidden = true;
      renderChart(); renderTable();
    }
  }

  let t;
  for (const inp of Object.values(F)) inp.addEventListener("input", () => { clearTimeout(t); t = setTimeout(apply, 200); });
  $("f-reset").addEventListener("click", () => { for (const inp of Object.values(F)) inp.value = ""; apply(); });
  const light = $("light");
  light.checked = localStorage.getItem("flowTheme") === "light";
  const setTheme = () => { document.documentElement.dataset.theme = light.checked ? "light" : "dark"; localStorage.setItem("flowTheme", light.checked ? "light" : "dark"); };
  light.addEventListener("change", setTheme); setTheme();
  let rt;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(renderChart, 150); });
  load();
})();
