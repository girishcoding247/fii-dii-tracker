/* High-volume movers: the stocks with the most money traded today, in one vertical stack.
   Rising stocks on top (largest first, boxes shrinking), falling stocks below (smallest first,
   boxes growing). Box height = rupees traded. Data from LiveSource (local script or published). */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 10000;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const state = { data: null, n: 30, focus: null, pinned: null, els: new Map(), sig: "" };

  // ---------- format ----------
  const inr = (v, d = 2) => v == null ? "–" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const cr = (v) => v == null ? "–" : "₹" + (v >= 100 ? Math.round(v).toLocaleString("en-IN") : v.toLocaleString("en-IN", { maximumFractionDigits: 1 })) + " cr";
  const pct = (v) => v == null ? "–" : `${v > 0 ? "▲ +" : v < 0 ? "▼ −" : ""}${Math.abs(v).toFixed(2)}%`;
  const shares = (v) => {
    if (!v) return "–";
    if (v >= 1e7) return (v / 1e7).toFixed(2) + " cr shares";
    if (v >= 1e5) return (v / 1e5).toFixed(1) + " lakh shares";
    return Math.round(v).toLocaleString("en-IN") + " shares";
  };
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
  const dealsFor = (sym) => ((state.data && state.data.deals) || []).filter((d) => d.sym === sym);

  function trailSvg(vals, W, H, up, prev) {
    const s = sv("svg", { width: W, height: H, class: "trail", "aria-hidden": "true" });
    if (!vals || vals.length < 2) return s;
    const lo = Math.min(...vals, prev ?? Infinity), hi = Math.max(...vals, prev ?? -Infinity), span = hi - lo || 1;
    const x = (i) => 2 + (i / (vals.length - 1)) * (W - 4), y = (v) => H - 3 - ((v - lo) / span) * (H - 6);
    if (prev != null) sv("line", { x1: 0, x2: W, y1: y(prev), y2: y(prev), class: "base" }, s);
    sv("path", { d: "M" + vals.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("L"), class: up ? "up" : "down" }, s);
    return s;
  }

  // ---------- layout ----------
  function pick(stocks) {
    const up = stocks.filter((s) => s.pct > 0 && s.value_cr > 0).sort((a, b) => b.value_cr - a.value_cr).slice(0, state.n);
    const down = stocks.filter((s) => s.pct < 0 && s.value_cr > 0).sort((a, b) => b.value_cr - a.value_cr).slice(0, state.n).reverse();
    return { up, down };
  }

  function heights(list, minH) {
    // Scale so the biggest box is tall but the stack stays scannable.
    const all = list.up.concat(list.down);
    if (!all.length) return () => minH;
    const total = all.reduce((s, x) => s + x.value_cr, 0);
    const target = Math.max(innerHeight * 1.6, all.length * (minH + 8) * 1.6);
    let lo = 0, hi = target / Math.max(1e-9, Math.min(...all.map((x) => x.value_cr)));
    for (let i = 0; i < 40; i++) {
      const k = (lo + hi) / 2;
      all.reduce((s, x) => s + Math.max(minH, x.value_cr * k), 0) > target ? (hi = k) : (lo = k);
    }
    const maxH = Math.min(240, Math.max(140, innerHeight * 0.3));
    return (s) => Math.round(Math.min(maxH, Math.max(minH, s.value_cr * lo)));
  }

  function boxFor(s) {
    let b = state.els.get(s.sym);
    if (!b) {
      b = el("div", "vbox");
      b.tabIndex = 0;
      b.setAttribute("role", "button");
      b.dataset.sym = s.sym;
      b.addEventListener("pointerenter", () => { if (!state.pinned) setFocus(s.sym); });
      b.addEventListener("pointerleave", () => { if (!state.pinned) setFocus(null); });
      b.addEventListener("focus", () => { if (!state.pinned) setFocus(s.sym); });
      b.addEventListener("blur", () => { if (!state.pinned) setFocus(null); });
      b.addEventListener("click", (e) => { e.stopPropagation(); pin(s.sym); });
      b.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pin(s.sym); } });
      state.els.set(s.sym, b);
    }
    return b;
  }

  function fill(b, s, h, small) {
    b.replaceChildren();
    const up = s.pct > 0;
    b.style.height = h + "px";
    b.style.setProperty("--tint", up ? "var(--buy)" : "var(--sell)");
    b.style.setProperty("--alpha", `${10 + Math.min(1, Math.abs(s.pct) / 6) * 30}%`);
    const big = h >= 74, mid = h >= 50;
    el("span", "strip", null, b);
    const main = el("div", "main", null, b);
    const l1 = el("div", "line1", null, main);
    const sym = el("span", "sym", s.sym, l1);
    sym.style.fontSize = Math.round(Math.min(small ? 22 : 34, Math.max(13, h * 0.24))) + "px";
    if (mid && !small) el("span", "nm", s.name || "", l1);
    const deals = dealsFor(s.sym);
    if (mid) el("div", "meta", `₹${inr(s.ltp)} · ${shares(s.volume)}`, main);
    if (deals.length && h < 64) sym.textContent = s.sym + "  ◆";   // small box: mark that institutions dealt in it
    if (deals.length && h >= 64) {
      const chips = el("div", "chips", null, main);
      const tally = {};
      for (const d of deals) {
        const g = d.group || "Client";
        const key = `${g === "Other" ? "Inst." : g} ${d.side === "BUY" ? "bought" : "sold"}`;
        tally[key] = (tally[key] || 0) + (d.value_cr || 0);
      }
      for (const [k, v] of Object.entries(tally).slice(0, 4)) {
        const c = el("span", "chip", null, chips);
        el("i", "tri " + (k.endsWith("bought") ? "buy" : "sell"), null, c);
        c.appendChild(document.createTextNode(`${k} ${cr(v)}`));
      }
    }
    const right = el("div", "right", null, b);
    if (big && !small) right.appendChild(trailSvg(s.intraday && s.intraday.length > 1 ? s.intraday.map((p) => p[1]) : s.trail, 150, Math.min(60, h - 20), up, s.prev));
    const chg = el("span", "chg", pct(s.pct), right);
    chg.style.fontSize = Math.round(Math.min(small ? 18 : 26, Math.max(12, h * 0.17))) + "px";
    const val = el("div", "val", cr(s.value_cr), right);
    val.style.fontSize = Math.round(Math.min(small ? 15 : 20, Math.max(12, h * 0.14))) + "px";
    if (mid) el("small", null, "traded today", val);
    b.setAttribute("aria-label", `${s.sym}, ${pct(s.pct)}, ${cr(s.value_cr)} traded${deals.length ? `, ${deals.length} institutional deals` : ""}`);
  }

  // ---------- render ----------
  function render() {
    const stocks = (state.data && state.data.stocks) || [];
    const host = $("stack"), empty = $("empty");
    renderTotals(stocks);
    const list = pick(stocks);
    if (!list.up.length && !list.down.length) {
      host.hidden = true; empty.hidden = false; empty.replaceChildren();
      el("b", null, state.data ? "No prices yet" : "Connecting…", empty);
      el("div", null, state.data && state.data.error ? `NSE: ${state.data.error}` : "The stack fills in as soon as NSE prices arrive.", empty);
      renderDetail();
      return;
    }
    host.hidden = false; empty.hidden = true;
    const small = host.clientWidth < 560;
    const hOf = heights(list, small ? 40 : 36);

    // FLIP: remember positions, rebuild in the new order, slide from old to new.
    const first = new Map();
    if (!reduce) state.els.forEach((b, k) => { if (b.isConnected) first.set(k, b.getBoundingClientRect().top); });
    const frag = document.createDocumentFragment();
    const section = (label, n) => { const h = el("div", "vsec", null, frag); el("span", null, label, h); el("span", null, `${n}`, h); };
    const keep = new Set();
    if (list.up.length) section("▲ Rising on heavy trading · most money first", list.up.length);
    for (const s of list.up) { const b = boxFor(s); fill(b, s, hOf(s), small); frag.appendChild(b); keep.add(s.sym); }
    if (list.down.length) section("▼ Falling on heavy trading · least money first", list.down.length);
    for (const s of list.down) { const b = boxFor(s); fill(b, s, hOf(s), small); frag.appendChild(b); keep.add(s.sym); }
    host.replaceChildren(frag);
    for (const k of [...state.els.keys()]) if (!keep.has(k)) state.els.delete(k);
    if (!reduce) state.els.forEach((b, k) => {
      const a = first.get(k);
      if (a == null) { b.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 500 }); return; }
      const dy = a - b.getBoundingClientRect().top;
      if (Math.abs(dy) > 1) b.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 650, easing: "cubic-bezier(.2,.7,.2,1)" });
    });
    if (state.focus && !state.els.has(state.focus)) state.focus = state.pinned = null;
    applyFocus();
  }

  function renderTotals(stocks) {
    const box = $("totals");
    box.replaceChildren();
    if (!stocks.length) return;
    const up = stocks.filter((s) => s.pct > 0), down = stocks.filter((s) => s.pct < 0);
    const sum = (l) => l.reduce((a, s) => a + (s.value_cr || 0), 0);
    const stat = (lab, v, sub, side) => {
      const s = el("div", "stat", null, box);
      el("div", "lab", lab, s);
      const val = el("div", "v", null, s);
      if (side) el("i", "tri " + side, null, val);
      val.appendChild(document.createTextNode(v));
      el("div", "sub", sub, s);
    };
    stat((state.data.universe || "Stocks") + " tracked", stocks.length.toLocaleString("en-IN"), `${up.length} rising · ${down.length} falling`);
    stat("Traded in rising stocks", cr(sum(up)), `${Math.round((sum(up) / Math.max(1, sum(stocks))) * 100)}% of all trading`, "buy");
    stat("Traded in falling stocks", cr(sum(down)), `${Math.round((sum(down) / Math.max(1, sum(stocks))) * 100)}% of all trading`, "sell");
  }

  // ---------- focus + side panel ----------
  function setFocus(sym) { state.focus = sym; applyFocus(); }
  function pin(sym) { state.pinned = state.pinned === sym ? null : sym; state.focus = state.pinned; applyFocus(); }
  function applyFocus() {
    const host = $("stack");
    host.classList.toggle("focusing", !!state.focus);
    state.els.forEach((b, k) => { b.classList.toggle("hi", k === state.focus); b.classList.toggle("pinned", k === state.pinned); });
    renderDetail();
  }

  function renderDetail() {
    const box = $("detail");
    box.replaceChildren();
    const stocks = (state.data && state.data.stocks) || [];
    const s = stocks.find((x) => x.sym === state.focus);
    if (!s) return overview(box, stocks);
    const up = s.pct > 0;
    el("div", "kicker", up ? "Rising on heavy trading" : "Falling on heavy trading", box);
    const h = el("h3", null, s.sym, box);
    el("span", "badge", pct(s.pct), h);
    el("div", "muted", s.name || "", box);
    const series = s.intraday && s.intraday.length > 1 ? s.intraday.map((p) => p[1]) : s.trail;
    const chart = el("div", "chart-big", null, box);
    chart.appendChild(trailSvg(series, Math.max(200, box.clientWidth - 34), 80, up, s.prev));
    if (s.low != null && s.high != null) {
      const r = el("div", "rangebar", null, box);
      el("span", null, inr(s.low), r);
      const t = el("span", "track", null, r);
      const b = el("b", null, null, t);
      b.style.left = `${((s.ltp - s.low) / ((s.high - s.low) || 1)) * 100}%`;
      el("span", null, inr(s.high), r);
    }
    const total = stocks.reduce((a, x) => a + (x.value_cr || 0), 0);
    const sum = el("div", "sum", null, box);
    for (const [lab, v] of [["Last price", "₹" + inr(s.ltp)], ["Traded today", cr(s.value_cr)],
      ["Share of market", `${((s.value_cr / Math.max(1, total)) * 100).toFixed(2)}%`], ["Volume", shares(s.volume)]]) {
      const d = el("div", null, null, sum); el("div", "lab", lab, d); el("div", "v", v, d);
    }
    const deals = dealsFor(s.sym);
    const head = el("h4", null, null, box);
    el("span", null, "Named block / bulk deals", head);
    el("span", "muted", String(deals.length), head);
    if (!deals.length) el("p", "hint", "None reported today. Most trading is anonymous; only very large deals name the buyer or seller.", box);
    const ul = el("ul", "rows", null, box);
    for (const d of deals.slice(0, 12)) {
      const li = el("li", null, null, ul);
      el("span", "nm", `${d.side === "BUY" ? "▲" : "▼"} ${d.client}`, li);
      el("span", "val", `${d.group || "Client"} · ${cr(d.value_cr)}`, li);
    }
    el("p", "hint", state.pinned ? "Pinned. Click it again, or press Esc, to unpin." : "Click to pin this stock.", box);
  }

  function overview(box, stocks) {
    el("div", "kicker", "Today at a glance", box);
    el("h3", null, "Where the money is trading", box);
    const list = pick(stocks);
    for (const [side, label, items] of [["buy", "Most traded, rising", list.up.slice(0, 6)], ["sell", "Most traded, falling", list.down.slice().reverse().slice(0, 6)]]) {
      if (!items.length) continue;
      const head = el("h4", null, null, box);
      const left = el("span", null, null, head); el("i", "tri " + side, null, left); left.appendChild(document.createTextNode(label));
      const ul = el("ul", "rows", null, box);
      const max = items[0].value_cr;
      for (const s of items) {
        const li = el("li", null, null, ul);
        li.tabIndex = 0;
        el("span", "nm", `${s.sym}  ${pct(s.pct)}`, li);
        el("span", "val", cr(s.value_cr), li);
        const bar = el("span", "bar " + side, null, li);
        bar.style.width = Math.max(3, (s.value_cr / max) * 100) + "%";
        li.addEventListener("click", (e) => { e.stopPropagation(); pin(s.sym); });
        li.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.stopPropagation(); pin(s.sym); } });
      }
    }
    el("p", "hint", "Hover a box to see its chart and any institutional deals; click to pin it.", box);
  }

  // ---------- status + data ----------
  function setStatus(d, err) {
    const pulse = $("pulse"), st = $("status");
    pulse.className = "pulse";
    const pub = LiveSource.describe(d, err);
    if (pub) {
      if (pub.cls) pulse.classList.add(pub.cls); else { void pulse.offsetWidth; pulse.classList.add("beat"); }
      st.textContent = pub.text;
      return;
    }
    const at = d.updated ? new Date(d.updated * 1000).toLocaleTimeString("en-IN") : null;
    if (d.error && !d.updated) { pulse.classList.add("err"); st.textContent = `NSE not answering yet: ${d.error}`; return; }
    if (!at) { st.textContent = "Loading first prices…"; return; }
    if (!d.market_open) pulse.classList.add("closed"); else { void pulse.offsetWidth; pulse.classList.add("beat"); }
    st.textContent = `${d.market_open ? "Live" : "Market closed"} · NSE prices at ${at}`;
  }

  async function poll() {
    try {
      const d = await LiveSource.load();
      state.data = d;
      setStatus(d);
      const sig = JSON.stringify([state.n, d.updated, d.deals_updated, d.published]);
      if (sig !== state.sig) { state.sig = sig; render(); }
    } catch (e) {
      console.error(e);
      setStatus(null, e);
      if (!state.data) render();
    }
  }

  for (const b of document.querySelectorAll("[data-n]")) b.addEventListener("click", () => {
    document.querySelectorAll("[data-n]").forEach((x) => x.classList.toggle("on", x === b));
    state.n = Number(b.dataset.n); state.sig = ""; render();
  });
  const light = $("light");
  light.checked = localStorage.getItem("flowTheme") === "light";
  const setTheme = () => { document.documentElement.dataset.theme = light.checked ? "light" : "dark"; localStorage.setItem("flowTheme", light.checked ? "light" : "dark"); };
  light.addEventListener("change", setTheme); setTheme();
  document.addEventListener("click", () => { if (state.pinned) pin(null); });
  addEventListener("keydown", (e) => { if (e.key === "Escape" && state.pinned) pin(null); });
  let rt;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(render, 150); });

  render();
  poll();
  setInterval(poll, LiveSource.pollMs(POLL_MS));
})();
