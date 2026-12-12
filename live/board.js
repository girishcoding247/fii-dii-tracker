(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 10000;
  const $ = (id) => document.getElementById(id);
  const state = { data: null, updated: null, sort: "pct", tiles: new Map(), lastLtp: new Map(), all: { up: false, down: false } };
  const LIMIT = 150; // tiles per zone before "Show all" (the full NSE list is ~2,000 stocks)
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- format ----------
  const inr = (n, d = 2) => (n == null ? "–" : Number(n).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const sign = (n) => (n > 0 ? "+" : n < 0 ? "−" : "");
  const pct = (n) => (n == null ? "–" : `${sign(n)}${Math.abs(n).toFixed(2)}%`);
  const cr = (n) => (n == null ? "–" : `₹${inr(n, n >= 100 ? 0 : 1)} Cr`);
  const dir = (n) => (n > 0 ? "buy" : n < 0 ? "sell" : "mid");
  const qty = (n) => (n == null ? "–" : Number(n).toLocaleString("en-IN"));

  function el(tag, cls, text, parent) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text; // data is never parsed as HTML
    if (parent) parent.appendChild(e);
    return e;
  }
  function svg(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  // ---------- small charts ----------
  function sparkline(parent, vals, W, H) {
    const s = svg("svg", { width: W, height: H, "aria-hidden": "true" }, parent);
    if (!vals || vals.length < 2) return s;
    const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1;
    const pts = vals.map((v, i) => `${(i / (vals.length - 1)) * (W - 2) + 1},${H - 2 - ((v - lo) / span) * (H - 4)}`);
    svg("polyline", { points: pts.join(" "), class: "spark" }, s);
    return s;
  }

  function intradayChart(parent, series, prev, d, W, H) {
    const s = svg("svg", { width: W, height: H, role: "img", "aria-label": "Intraday price" }, parent);
    const vals = series.map((p) => p[1]);
    if (vals.length < 2) return;
    const lo = Math.min(prev ?? vals[0], ...vals), hi = Math.max(prev ?? vals[0], ...vals), span = hi - lo || 1;
    const x = (i) => (i / (vals.length - 1)) * (W - 4) + 2;
    const y = (v) => H - 3 - ((v - lo) / span) * (H - 6);
    const line = vals.map((v, i) => `${x(i)},${y(v)}`).join("L");
    const base = prev != null ? y(prev) : H - 3;
    svg("path", { d: `M${x(0)},${base}L${line}L${x(vals.length - 1)},${base}Z`, class: "wash-" + d }, s);
    if (prev != null) svg("line", { x1: 0, x2: W, y1: base, y2: base, class: "base" }, s);
    svg("path", { d: "M" + line, class: "line-" + d }, s);
    svg("circle", { cx: x(vals.length - 1), cy: y(vals[vals.length - 1]), r: 4, class: "line-" + d, fill: `var(--${d})`, stroke: "var(--surface)" }, s);
  }

  // ---------- tooltip ----------
  const tip = $("tip");
  function showTip(e, s) {
    tip.replaceChildren();
    el("div", "h", `${s.sym} · ${s.name}`, tip);
    const rows = [["Change", pct(s.pct)], ["Last price", "₹" + inr(s.ltp)], ["Open / prev close", `${inr(s.open)} / ${inr(s.prev)}`],
      ["Day low – high", `${inr(s.low)} – ${inr(s.high)}`], ["Volume", qty(s.volume)], ["Traded value", cr(s.value_cr)]];
    const deal = dealsFor(s.sym)[0];
    if (deal) rows.push([`${deal.kind} ${deal.side.toLowerCase()}`, `${deal.client} · ${cr(deal.value_cr)}`]);
    for (const [k, v] of rows) { const r = el("div", "r", null, tip); el("span", null, k, r); el("b", null, v, r); }
    tip.hidden = false;
    const x = e.clientX ?? e.target.getBoundingClientRect().left, y = e.clientY ?? e.target.getBoundingClientRect().bottom;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.min(innerWidth - w - 8, x + 14) + "px";
    tip.style.top = (y + 14 + h > innerHeight ? y - h - 10 : y + 14) + "px";
  }
  const hideTip = () => { tip.hidden = true; };

  // ---------- deals ----------
  function dealsFor(sym) {
    const deals = (state.data && state.data.deals) || [];
    return deals.filter((d) => d.sym === sym && d.institution);
  }

  // ---------- tiles (keyed, so they slide to new places) ----------
  function tileFor(s) {
    let t = state.tiles.get(s.sym);
    if (!t) {
      t = el("div", "tile");
      t.tabIndex = 0;
      t.dataset.sym = s.sym;
      t.addEventListener("pointermove", (e) => showTip(e, t._s));
      t.addEventListener("focus", (e) => showTip(e, t._s));
      t.addEventListener("pointerleave", hideTip);
      t.addEventListener("blur", hideTip);
      state.tiles.set(s.sym, t);
    }
    t._s = s;
    return t;
  }

  function fillTile(t, s, maxValue) {
    t.replaceChildren();
    const d = dir(s.pct);
    t.style.setProperty("--tint", d === "mid" ? "var(--mid)" : `var(--${d})`);
    t.style.setProperty("--alpha", `${8 + Math.min(1, Math.abs(s.pct || 0) / 4) * 42}%`);
    const inst = dealsFor(s.sym);
    t.classList.toggle("has-inst", inst.length > 0);
    if (inst.length) {
      const b = el("span", "inst", null, t);
      el("i", "dot " + (inst[0].side === "BUY" ? "buy" : "sell"), null, b);
      b.title = `Institutional ${inst[0].side.toLowerCase()}: ${inst[0].client}`;
    }
    el("div", "sym", s.sym, t);
    const r2 = el("div", "row", null, t);
    el("span", "pct", pct(s.pct), r2);
    el("span", "ltp", "₹" + inr(s.ltp), r2);
    sparkline(t, s.trail, 100, 18);
    const v = el("span", "vol", null, t);
    v.style.width = `${Math.max(2, (s.value_cr / maxValue) * 100)}%`;
    t.setAttribute("aria-label", `${s.sym} ${pct(s.pct)}, last ₹${inr(s.ltp)}, traded ${cr(s.value_cr)}`);
    // Flash when the price ticks
    const before = state.lastLtp.get(s.sym);
    if (before != null && s.ltp != null && before !== s.ltp && !reduceMotion) {
      t.classList.remove("tick-up", "tick-down"); void t.offsetWidth;
      t.classList.add(s.ltp > before ? "tick-up" : "tick-down");
    }
    state.lastLtp.set(s.sym, s.ltp);
  }

  function renderTiles(stocks) {
    const maxValue = Math.max(1, ...stocks.map((s) => s.value_cr || 0));
    const up = stocks.filter((s) => s.pct > 0), down = stocks.filter((s) => s.pct < 0);
    const flat = stocks.filter((s) => !(s.pct > 0) && !(s.pct < 0));
    const by = state.sort === "value" ? (a, b) => (b.value_cr || 0) - (a.value_cr || 0) : null;
    up.sort(by || ((a, b) => b.pct - a.pct));
    down.sort(by || ((a, b) => a.pct - b.pct));
    down.push(...flat); // unchanged stocks sit at the end of the lower zone

    // FLIP: remember where each tile was, move it, then animate from old place to new
    const first = new Map();
    if (!reduceMotion) state.tiles.forEach((t, k) => { if (t.isConnected) first.set(k, t.getBoundingClientRect()); });
    const place = (list, container) => {
      const frag = document.createDocumentFragment();
      for (const s of list) { const t = tileFor(s); fillTile(t, s, maxValue); frag.appendChild(t); }
      container.replaceChildren(frag);
    };
    const cut = (list, zone) => {
      const btn = document.querySelector(`.more[data-zone="${zone}"]`);
      btn.hidden = list.length <= LIMIT;
      btn.textContent = state.all[zone] ? `Show top ${LIMIT}` : `Show all ${list.length}`;
      return state.all[zone] ? list : list.slice(0, LIMIT);
    };
    place(cut(up, "up"), $("up"));
    place(cut(down, "down"), $("down"));
    for (const [k, t] of state.tiles) if (!t.isConnected) state.tiles.delete(k);
    if (!reduceMotion) {
      state.tiles.forEach((t, k) => {
        const a = first.get(k);
        if (!a || !t.isConnected) return;
        const b = t.getBoundingClientRect();
        const dx = a.left - b.left, dy = a.top - b.top;
        if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
        t.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }], { duration: 650, easing: "cubic-bezier(.2,.7,.2,1)" });
      });
    }
    $("n-up").textContent = `${up.length} stocks`;
    $("n-down").textContent = `${down.length - flat.length} stocks` + (flat.length ? ` · ${flat.length} unchanged at the end` : "");
  }

  // ---------- breadth ----------
  function renderBreadth(stocks) {
    const up = stocks.filter((s) => s.pct > 0).length, down = stocks.filter((s) => s.pct < 0).length;
    const flat = stocks.length - up - down;
    const b = $("breadth");
    b.replaceChildren();
    const L = el("div", null, null, b); el("div", "n", String(up), L); el("div", "lab", "Bullish (rising)", L);
    const meter = el("div", "meter", null, b);
    for (const [n, c] of [[up, "buy"], [flat, "mid"], [down, "sell"]]) {
      if (!n) continue;
      const i = el("i", null, null, meter); i.style.flexGrow = n; i.style.background = `var(--${c})`;
    }
    meter.setAttribute("aria-label", `${up} rising, ${flat} unchanged, ${down} falling`);
    const R = el("div", "right", null, b); el("div", "n", String(down), R); el("div", "lab", "Bearish (falling)", R);
  }

  // ---------- leader cards ----------
  function renderCards(stocks) {
    const ranked = stocks.filter((s) => s.pct != null).sort((a, b) => b.pct - a.pct);
    const fill = (container, list) => {
      container.replaceChildren();
      for (const s of list) {
        const d = dir(s.pct);
        const c = el("div", "card", null, container);
        c.tabIndex = 0;
        c.addEventListener("click", () => focusTile(s.sym));
        const top = el("div", "top", null, c);
        el("span", "sym", s.sym, top);
        el("span", "sub", cr(s.value_cr) + " traded", top);
        el("div", "name", s.name, c);
        const big = el("div", "big", null, c);
        el("span", "tri " + d, null, big);
        el("span", null, pct(s.pct), big);
        el("div", "sub", `₹${inr(s.ltp)}  (${sign(s.chg)}₹${inr(Math.abs(s.chg || 0))})`, c);
        const series = s.intraday && s.intraday.length > 1 ? s.intraday : (s.trail || []).map((v, i) => [i, v]);
        intradayChart(c, series, s.prev, d === "mid" ? "buy" : d, Math.max(200, container.clientWidth - 30), 64);
        const range = el("div", "range", null, c);
        el("span", null, inr(s.low), range);
        const track = el("div", "track", null, range);
        const b = el("b", null, null, track);
        const span = (s.high - s.low) || 1;
        b.style.left = `${((s.ltp - s.low) / span) * 100}%`;
        el("span", null, inr(s.high), range);
        for (const deal of dealsFor(s.sym).slice(0, 2)) {
          const row = el("div", "deal", null, c);
          el("i", "dot " + (deal.side === "BUY" ? "buy" : "sell"), null, row);
          el("span", null, `${deal.client} ${deal.side === "BUY" ? "bought" : "sold"} ${cr(deal.value_cr)}`, row);
        }
      }
      if (!list.length) el("div", "empty", "Waiting for prices…", container);
    };
    fill($("top-up"), ranked.filter((s) => s.pct > 0).slice(0, 3));
    fill($("top-down"), ranked.filter((s) => s.pct < 0).reverse().slice(0, 3));
  }

  function focusTile(sym) {
    const t = state.tiles.get(sym);
    if (!t) return;
    t.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
    t.classList.remove("ping"); void t.offsetWidth; t.classList.add("ping");
    t.focus({ preventScroll: true });
  }

  // ---------- deals table ----------
  function renderDeals() {
    const d = state.data || {};
    const only = $("instOnly").checked;
    const list = (d.deals || []).filter((x) => !only || x.institution);
    const tbody = $("deals").querySelector("tbody");
    tbody.replaceChildren();
    for (const x of list) {
      const tr = el("tr", null, null, tbody);
      tr.tabIndex = 0;
      tr.addEventListener("click", () => focusTile(x.sym));
      el("td", null, x.sym, tr);
      el("td", null, x.client, tr);
      const side = el("span", "side", null, el("td", null, null, tr));
      el("i", "dot " + (x.side === "BUY" ? "buy" : "sell"), null, side);
      side.appendChild(document.createTextNode(x.side === "BUY" ? "Buy" : x.side === "SELL" ? "Sell" : x.side));
      el("td", null, qty(x.qty), tr);
      el("td", null, "₹" + inr(x.price), tr);
      el("td", null, cr(x.value_cr), tr);
      el("td", null, x.kind, tr);
    }
    if (!list.length) {
      const td = el("td", "empty", d.deals_error ? `Deals unavailable: ${d.deals_error}` : "No deals reported yet today.", el("tr", null, null, tbody));
      td.colSpan = 7;
    }
    $("deals-note").textContent = d.deals_updated ? `checked ${new Date(d.deals_updated * 1000).toLocaleTimeString("en-IN")}` : "";
  }

  // ---------- status ----------
  function renderStatus(ok) {
    const d = state.data || {};
    const p = $("pulse");
    p.className = "pulse";
    let text;
    const pub = LiveSource.describe(d, !ok);
    if (pub) {
      $("status").textContent = pub.text;
      if (pub.cls) p.classList.add(pub.cls); else { void p.offsetWidth; p.classList.add("beat"); }
      return;
    }
    if (!ok) { text = "Can't reach the local server. Is live_board.py still running?"; p.classList.add("err"); }
    else if (d.error && !d.updated) { text = `NSE not answering yet: ${d.error}`; p.classList.add("err"); }
    else if (!d.updated) text = "Loading first prices…";
    else {
      const at = new Date(d.updated * 1000).toLocaleTimeString("en-IN");
      const u = d.universe ? `${d.universe} (${(d.stocks || []).length})` : "NSE prices";
      text = d.market_open ? `Live · ${u} at ${at} · every 30 s` : `Market closed · ${u} at ${at}`;
      if (!d.market_open) p.classList.add("closed");
      if (d.error) { text += " · last refresh failed, retrying"; p.classList.add("err"); }
    }
    $("status").textContent = text;
    void p.offsetWidth; p.classList.add("beat");
  }

  // ---------- loop ----------
  function renderAll() {
    const stocks = (state.data && state.data.stocks) || [];
    renderBreadth(stocks);
    renderTiles(stocks);
    renderCards(stocks);
    renderDeals();
  }

  async function poll() {
    try {
      const data = await LiveSource.load();
      const changed = data.updated !== state.updated || (data.deals_updated !== (state.data && state.data.deals_updated));
      state.data = data;
      if (changed) { state.updated = data.updated; renderAll(); }
      renderStatus(true);
    } catch (e) {
      console.error(e);
      renderStatus(false);
    }
  }

  document.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".seg button").forEach((x) => x.classList.toggle("on", x === b));
    state.sort = b.dataset.sort;
    renderTiles((state.data && state.data.stocks) || []);
  }));
  $("instOnly").addEventListener("change", renderDeals);
  document.querySelectorAll(".more").forEach((b) => b.addEventListener("click", () => {
    state.all[b.dataset.zone] = !state.all[b.dataset.zone];
    renderTiles((state.data && state.data.stocks) || []);
  }));
  $("light").addEventListener("change", (e) => { document.documentElement.dataset.theme = e.target.checked ? "light" : "dark"; renderAll(); });
  let rt;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => renderCards((state.data && state.data.stocks) || []), 150); });

  poll();
  setInterval(poll, LiveSource.pollMs(POLL_MS));
})();
