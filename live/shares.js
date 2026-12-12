/* Most shares traded: stocks on the right sized by shares traded today, rising on top (largest
   first) and falling below (smallest first). Institutions that made named block / bulk deals in
   those stocks sit on the left, wired green (bought) or red (sold). Data from LiveSource. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 10000;
  const GROUPS = [
    { key: "FII", title: "FII · likely foreign" },
    { key: "DII", title: "DII · likely domestic" },
    { key: "Other", title: "Other institutions" },
    { key: "Client", title: "Other named clients" },
  ];
  const state = { data: null, n: 30, focus: null, pinned: null, sig: "", model: null, svg: null };

  // ---------- helpers ----------
  const cr = (v) => v == null ? "–" : "₹" + (Math.abs(v) >= 100 ? Math.round(v).toLocaleString("en-IN") : v.toLocaleString("en-IN", { maximumFractionDigits: 1 })) + " cr";
  const pct = (v) => v == null ? "–" : `${v > 0 ? "▲ +" : v < 0 ? "▼ −" : ""}${Math.abs(v).toFixed(2)}%`;
  const inr = (v, d = 2) => v == null ? "–" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const shares = (v) => {
    if (!v) return "0 shares";
    if (v >= 1e7) return (v / 1e7).toFixed(2) + " cr shares";
    if (v >= 1e5) return (v / 1e5).toFixed(1) + " lakh shares";
    return Math.round(v).toLocaleString("en-IN") + " shares";
  };
  const el = (tag, attrs, parent, text) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
    if (text != null) n.textContent = text;
    if (parent) parent.appendChild(n);
    return n;
  };
  const sv = (tag, attrs, parent, text) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
    if (text != null) n.textContent = text;
    if (parent) parent.appendChild(n);
    return n;
  };
  const ctx = document.createElement("canvas").getContext("2d");
  const width = (s, px, w = 600) => { ctx.font = `${w} ${px}px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`; return ctx.measureText(s).width; };
  const fit = (s, px, max, w = 600) => {
    if (width(s, px, w) <= max) return s;
    let lo = 0, hi = s.length;
    while (lo < hi) { const m = (lo + hi + 1) >> 1; width(s.slice(0, m) + "…", px, w) <= max ? (lo = m) : (hi = m - 1); }
    return lo ? s.slice(0, lo).trimEnd() + "…" : "";
  };
  const fitCaps = (s, max) => {
    const u = s.toUpperCase(), wOf = (x) => width(x, 11, 700) + x.length * 0.88;
    if (wOf(u) <= max) return u;
    let n = u.length; while (n > 1 && wOf(u.slice(0, n) + "…") > max) n--;
    return u.slice(0, n).trimEnd() + "…";
  };
  const SMALL = new Set("OF THE AND ON FOR IN TO AT BY A AN AC A/C".split(" "));
  const WORDS = new Set("LTD LTD. FUND BANK ASIA LIFE INDIA TRUST CORP PTE PTE. GLOBAL CAP SMALL LARGE MID STOCK GROUP CO. CO SACHS".split(" "));
  const title = (s) => s.split(/(\s+)/).map((t, i) => {
    const bare = t.replace(/[(),.-]/g, "");
    if (!/[A-Z]/.test(t)) return t;
    if (i > 0 && SMALL.has(bare)) return t.toLowerCase();
    const vowels = (bare.match(/[AEIOU]/g) || []).length;
    if (bare.length <= 5 && vowels <= 1 && /^[A-Z&/]+$/.test(bare) && !WORDS.has(bare) && !SMALL.has(bare)) return t;
    return t.replace(/[A-Za-z][A-Za-z']*/g, (w) => w[0].toUpperCase() + w.slice(1).toLowerCase());
  }).join("");

  const tip = $("tip");
  function showTip(e, head, rows) {
    tip.replaceChildren();
    el("b", {}, tip, head);
    for (const [k, v] of rows) { const r = el("div", { class: "row" }, tip); el("span", {}, r, k); el("span", {}, r, v); }
    tip.hidden = false;
    const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
    let x = e.clientX + pad, y = e.clientY + pad;
    if (x + w > innerWidth - 6) x = e.clientX - w - pad;
    if (y + h > innerHeight - 6) y = e.clientY - h - pad;
    tip.style.left = Math.max(6, x) + "px"; tip.style.top = Math.max(6, y) + "px";
  }
  const hideTip = () => { tip.hidden = true; };

  // ---------- model ----------
  function build(d) {
    const stocks = (d.stocks || []).filter((s) => s.volume > 0);
    const up = stocks.filter((s) => s.pct > 0).sort((a, b) => b.volume - a.volume).slice(0, state.n);
    const down = stocks.filter((s) => s.pct < 0).sort((a, b) => b.volume - a.volume).slice(0, state.n).reverse();
    const comps = new Map();
    for (const s of up.concat(down)) comps.set(s.sym, { ...s, id: "c:" + s.sym, links: [] });
    const insts = new Map(), links = new Map();
    for (const x of d.deals || []) {
      const c = comps.get(x.sym);
      if (!c || !x.client || (x.side !== "BUY" && x.side !== "SELL")) continue;
      const g = x.group || "Client";
      const i = insts.get(x.client) || { id: "i:" + x.client, name: x.client, group: g, buy: 0, sell: 0, qty: 0, links: [] };
      const side = x.side === "BUY" ? "buy" : "sell";
      i[side] += x.value_cr || 0; i.qty += x.qty || 0;
      insts.set(x.client, i);
      const key = `${x.client}|${x.sym}|${side}`;
      let l = links.get(key);
      if (!l) { l = { key, inst: i, comp: c, side, value: 0, qty: 0 }; links.set(key, l); i.links.push(l); c.links.push(l); }
      l.value += x.value_cr || 0; l.qty += x.qty || 0;
    }
    const groups = GROUPS.map((g) => ({ ...g, items: [...insts.values()].filter((i) => i.group === g.key).sort((a, b) => b.links.length - a.links.length || (b.buy + b.sell) - (a.buy + a.sell)) }))
      .filter((g) => g.items.length);
    const sections = [
      { title: "▲ Price up · most shares first", items: up.map((s) => comps.get(s.sym)) },
      { title: "▼ Price down · fewest shares first", items: down.map((s) => comps.get(s.sym)) },
    ].filter((s) => s.items.length);
    return { comps, insts, links: [...links.values()], groups, sections, stocks };
  }

  // ---------- render ----------
  function render() {
    const host = $("flow"), empty = $("empty");
    host.replaceChildren();
    hideTip();
    const m = state.model;
    renderTotals();
    if (!m || !m.comps.size) {
      host.hidden = true; empty.hidden = false; empty.replaceChildren(); state.svg = null;
      el("b", {}, empty, state.data ? "No prices yet" : "Connecting…");
      el("div", {}, empty, state.data && state.data.error ? `NSE: ${state.data.error}` : "The stocks appear as soon as NSE prices arrive.");
      renderDetail();
      return;
    }
    host.hidden = false; empty.hidden = true;

    const W = Math.max(320, host.clientWidth);
    const small = W < 640;
    const labelW = small ? 100 : Math.min(240, Math.max(150, W * 0.2));
    const nodeX = labelW + 8, nodeW = small ? 7 : 9;
    const compW = small ? Math.max(150, W * 0.46) : Math.min(460, Math.max(260, W * 0.4));
    const compX = W - compW;
    const minH = small ? 30 : 32, gap = 4, head = 24, WIRE = small ? 1.6 : 2;

    // Right column: box height from shares traded, capped so one penny stock can't swallow the page.
    const items = m.sections.flatMap((s) => s.items);
    const target = Math.max(innerHeight * 1.5, items.length * (minH + gap) * 1.5 + 80);
    const maxH = Math.min(220, Math.max(120, innerHeight * 0.28));
    let lo = 0, hi = target / Math.max(1, Math.min(...items.map((c) => c.volume)));
    const colH = (k) => m.sections.reduce((t, s) => t + head + 10 + s.items.reduce((a, c) => a + Math.min(maxH, Math.max(minH, c.volume * k)) + gap, 0), 0);
    for (let it = 0; it < 50; it++) { const k = (lo + hi) / 2; colH(k) > target ? (hi = k) : (lo = k); }
    const k = lo;
    const rightH = colH(k);

    // Left column: one row per institution, taller when it has more wires.
    const nodeH = (i) => Math.max(26, Math.min(80, i.links.length * 7 + 12));
    const leftH = m.groups.reduce((t, g) => t + head + 10 + g.items.reduce((a, i) => a + nodeH(i) + gap, 0), 0);
    const H = Math.ceil(Math.max(rightH, leftH, 200));

    const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "group",
      "aria-label": `${items.length} stocks by shares traded; ${m.insts.size} institutions with named deals in them` }, host);
    const wiresG = sv("g", {}, svg), sparksG = sv("g", { "aria-hidden": "true" }, svg), nodesG = sv("g", {}, svg);

    let y = (H - rightH) / 2;
    for (const s of m.sections) {
      s.y = y; y += head;
      for (const c of s.items) { c.h = Math.min(maxH, Math.max(minH, c.volume * k)); c.y = y; y += c.h + gap; }
      y += 10;
    }
    y = (H - leftH) / 2;
    for (const g of m.groups) {
      g.y = y; y += head;
      for (const i of g.items) { i.h = nodeH(i); i.y = y; y += i.h + gap; }
      y += 10;
    }

    // Ports: spread each node's wires evenly, buys above sells, ordered by the far end.
    const ports = (node, end, other) => {
      const ls = node.links.slice().sort((p, q) => (p.side === q.side ? other(p) - other(q) : p.side === "buy" ? -1 : 1));
      const step = Math.min(6, Math.max(WIRE + 1, (node.h - 4) / Math.max(1, ls.length)));
      let yy = node.y + Math.max(0, (node.h - step * ls.length) / 2);
      for (const l of ls) { l[end] = yy + step / 2; yy += step; }
    };
    for (const i of m.insts.values()) ports(i, "a", (l) => l.comp.y);
    for (const c of m.comps.values()) ports(c, "b", (l) => l.inst.y);

    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const x0 = nodeX + nodeW, x1 = compX;
    for (const l of m.links) {
      const xm = (x0 + x1) / 2;
      const d = `M${x0},${l.a} C${xm},${l.a} ${xm},${l.b} ${x1},${l.b}`;
      l.el = sv("path", { d, class: `wire ${l.side}`, "stroke-width": WIRE }, wiresG);
      if (!reduce) l.spark = sv("path", { d, class: `spark ${l.side}`, "stroke-width": WIRE }, sparksG);
      l.el.addEventListener("pointermove", (e) => {
        l.el.classList.add("hot");
        showTip(e, `${title(l.inst.name)} ${l.side === "buy" ? "bought" : "sold"} ${l.comp.sym}`, [
          ["Shares", shares(l.qty)], ["Value", cr(l.value)], ["Share of day's volume", `${((l.qty / Math.max(1, l.comp.volume)) * 100).toFixed(1)}%`]]);
      });
      l.el.addEventListener("pointerleave", () => { l.el.classList.remove("hot"); hideTip(); });
    }

    // Left: institutions
    if (!m.groups.length) {
      const t = sv("text", { x: 4, y: H / 2 - 8, class: "lbl-2" }, nodesG, fit("No named block / bulk deals in", 11, nodeX + 60, 400));
      sv("text", { x: 4, y: H / 2 + 8, class: "lbl-2" }, nodesG, fit("these stocks yet today.", 11, nodeX + 60, 400));
      void t;
    }
    for (const g of m.groups) {
      sv("text", { x: x0, y: g.y + 15, "text-anchor": "end", class: "grp" }, nodesG, fitCaps(`${g.title} (${g.items.length})`, x0));
      for (const i of g.items) {
        const n = node(nodesG, i, `${title(i.name)}: ${i.links.length} deals in these stocks`);
        sv("rect", { x: 0, y: i.y, width: x0, height: i.h, class: "hitbox" }, n);
        const tot = i.buy + i.sell || 1, gp = i.buy && i.sell ? 2 : 0, hb = (i.h - gp) * (i.buy / tot);
        if (i.buy) sv("rect", { x: nodeX, y: i.y, width: nodeW, height: hb, rx: 3, class: "seg-buy" }, n);
        if (i.sell) sv("rect", { x: nodeX, y: i.y + hb + gp, width: nodeW, height: i.h - hb - gp, rx: 3, class: "seg-sell" }, n);
        const two = i.h >= 34, cy = i.y + i.h / 2;
        sv("text", { x: nodeX - 8, y: two ? cy - 3 : cy + 4.5, "text-anchor": "end", class: "lbl" }, n, fit(title(i.name), small ? 11.5 : 12.5, labelW - 6));
        if (two) sv("text", { x: nodeX - 8, y: cy + 12, "text-anchor": "end", class: "lbl-2" }, n,
          fit(`${i.links.length} deal${i.links.length > 1 ? "s" : ""} · ${shares(i.qty)}`, 11, labelW - 6, 400));
      }
    }

    // Right: stocks
    for (const s of m.sections) {
      sv("text", { x: compX, y: s.y + 15, class: "grp" }, nodesG, fitCaps(`${s.title} (${s.items.length})`, compW));
      for (const c of s.items) drawComp(c);
    }
    function drawComp(c) {
      const up = c.pct > 0;
      const n = node(nodesG, c, `${c.sym}: ${shares(c.volume)}, ${pct(c.pct)}`);
      sv("rect", { x: compX, y: c.y, width: compW, height: c.h, rx: 7, class: "box" }, n);
      sv("rect", { x: compX + nodeW, y: c.y, width: compW - nodeW, height: c.h, rx: 7, class: up ? "tint-buy" : "tint-sell" }, n);
      sv("rect", { x: compX, y: c.y, width: nodeW, height: c.h, rx: 3, class: up ? "seg-buy" : "seg-sell" }, n);
      const tx = compX + nodeW + 10, right = compX + compW - 10;
      const symPx = Math.round(Math.min(small ? 18 : 28, Math.max(12.5, c.h * 0.22)));
      const big = c.h >= 58, cy = c.y + c.h / 2;
      const chg = pct(c.pct), chgPx = Math.round(Math.min(small ? 15 : 20, Math.max(11.5, c.h * 0.15)));
      const chgW = width(chg, chgPx, 700);
      const symT = sv("text", { x: tx, y: big ? cy - 4 : cy + symPx * 0.36, class: "lbl" }, n, fit(c.sym + (c.links.length ? "  ◆" : ""), symPx, right - tx - chgW - 14, 700));
      symT.style.fontSize = symPx + "px";
      const ct = sv("text", { x: right, y: big ? cy - 4 : cy + chgPx * 0.36, "text-anchor": "end", class: "lbl" }, n, chg);
      ct.style.fontSize = chgPx + "px";
      if (big) {
        sv("text", { x: tx, y: cy + 14, class: "lbl-2" }, n, fit(`${shares(c.volume)} · ₹${inr(c.ltp)}`, 11, right - tx - 90, 400));
        sv("text", { x: right, y: cy + 14, "text-anchor": "end", class: "lbl-2" }, n, `${cr(c.value_cr)} traded`);
      }
      c.el = n;
    }

    function node(parent, n, label) {
      const g = sv("g", { class: "node", tabindex: 0, role: "button", "aria-label": label }, parent);
      n.el = g;
      g.addEventListener("pointerenter", () => { if (!state.pinned) setFocus(n.id); });
      g.addEventListener("pointerleave", () => { if (!state.pinned) setFocus(null); });
      g.addEventListener("focus", () => { if (!state.pinned) setFocus(n.id); });
      g.addEventListener("blur", () => { if (!state.pinned) setFocus(null); });
      g.addEventListener("click", (e) => { e.stopPropagation(); pin(n.id); });
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pin(n.id); } });
      return g;
    }
    svg.addEventListener("click", () => { if (state.pinned) pin(null); });
    state.svg = svg;
    applyFocus();
  }

  const lookup = (id) => !id || !state.model ? null : id.startsWith("i:") ? state.model.insts.get(id.slice(2)) : state.model.comps.get(id.slice(2));
  function setFocus(id) { state.focus = id; applyFocus(); }
  function pin(id) { state.pinned = state.pinned === id ? null : id; state.focus = state.pinned; applyFocus(); }
  function applyFocus() {
    const m = state.model, n = lookup(state.focus);
    if (state.focus && !n) state.focus = state.pinned = null;
    if (state.svg && m) {
      state.svg.classList.toggle("focusing", !!n);
      for (const x of [...m.insts.values(), ...m.comps.values()]) x.el && x.el.classList.remove("hi", "pinned");
      for (const l of m.links) { l.el && l.el.classList.remove("hi"); l.spark && l.spark.classList.remove("hi"); }
      if (n) {
        n.el.classList.add("hi");
        if (state.pinned) n.el.classList.add("pinned");
        for (const l of n.links) { l.el.classList.add("hi"); l.spark && l.spark.classList.add("hi"); l.inst.el.classList.add("hi"); l.comp.el.classList.add("hi"); }
      }
    }
    renderDetail();
  }

  // ---------- side panel ----------
  function renderDetail() {
    const box = $("detail");
    box.replaceChildren();
    const n = lookup(state.focus);
    if (!n) return overview(box);
    const isInst = n.id.startsWith("i:");
    if (isInst) {
      el("div", { class: "kicker" }, box, GROUPS.find((g) => g.key === n.group).title);
      el("h3", {}, box, title(n.name));
      const sum = el("div", { class: "sum" }, box);
      for (const [lab, v] of [["Bought", cr(n.buy)], ["Sold", cr(n.sell)], ["Shares", shares(n.qty)], ["Deals", String(n.links.length)]]) {
        const d = el("div", {}, sum); el("div", { class: "lab" }, d, lab); el("div", { class: "v" }, d, v);
      }
    } else {
      el("div", { class: "kicker" }, box, n.pct > 0 ? "Price up" : "Price down");
      const h = el("h3", {}, box, n.sym);
      el("span", { class: "badge" }, h, pct(n.pct));
      el("div", { class: "muted" }, box, n.name || "");
      const sum = el("div", { class: "sum" }, box);
      const total = state.model.stocks.reduce((a, s) => a + (s.volume || 0), 0);
      for (const [lab, v] of [["Shares traded", shares(n.volume)], ["Last price", "₹" + inr(n.ltp)],
        ["Money traded", cr(n.value_cr)], ["Share of all shares", `${((n.volume / Math.max(1, total)) * 100).toFixed(2)}%`]]) {
        const d = el("div", {}, sum); el("div", { class: "lab" }, d, lab); el("div", { class: "v" }, d, v);
      }
    }
    for (const side of ["buy", "sell"]) {
      const ls = n.links.filter((l) => l.side === side).sort((a, b) => b.qty - a.qty);
      if (!ls.length) continue;
      const head = el("h4", {}, box);
      const left = el("span", {}, head); el("i", { class: "tri " + side }, left);
      left.appendChild(document.createTextNode(isInst ? (side === "buy" ? "Bought" : "Sold") : (side === "buy" ? "Bought by" : "Sold by")));
      el("span", { class: "muted" }, head, String(ls.length));
      const ul = el("ul", { class: "rows" }, box);
      const max = ls[0].qty || 1;
      for (const l of ls) {
        const other = isInst ? l.comp : l.inst;
        const li = el("li", { tabindex: 0 }, ul);
        el("span", { class: "nm" }, li, isInst ? other.sym : title(other.name));
        el("span", { class: "val" }, li, shares(l.qty));
        const bar = el("span", { class: "bar " + side }, li);
        bar.style.width = Math.max(3, (l.qty / max) * 100) + "%";
        li.addEventListener("click", (e) => { e.stopPropagation(); pin(other.id); });
      }
    }
    if (!n.links.length) el("p", { class: "hint" }, box, "No named block or bulk deals in this stock today. Most trading is anonymous.");
    el("p", { class: "hint" }, box, state.pinned ? "Pinned. Click it again, or press Esc, to unpin." : "Click to pin.");
  }

  function overview(box) {
    el("div", { class: "kicker" }, box, "Today at a glance");
    el("h3", {}, box, "Where the most shares are trading");
    const m = state.model;
    if (!m || !m.comps.size) { el("p", { class: "hint" }, box, "Waiting for prices."); return; }
    for (const [side, label, list] of [["buy", "Most shares, price up", m.sections[0]], ["sell", "Most shares, price down", m.sections[1]]]) {
      if (!list) continue;
      const items = side === "buy" ? list.items.slice(0, 6) : list.items.slice().reverse().slice(0, 6);
      const head = el("h4", {}, box);
      const left = el("span", {}, head); el("i", { class: "tri " + side }, left); left.appendChild(document.createTextNode(label));
      const ul = el("ul", { class: "rows" }, box);
      const max = items[0].volume || 1;
      for (const c of items) {
        const li = el("li", { tabindex: 0 }, ul);
        el("span", { class: "nm" }, li, `${c.sym}  ${pct(c.pct)}`);
        el("span", { class: "val" }, li, shares(c.volume));
        const bar = el("span", { class: "bar " + side }, li);
        bar.style.width = Math.max(3, (c.volume / max) * 100) + "%";
        li.addEventListener("click", (e) => { e.stopPropagation(); pin(c.id); });
      }
    }
    el("p", { class: "hint" }, box, `${m.insts.size} institutions made named deals in these stocks. Hover a name or a stock to light up its wires; ◆ marks stocks with deals.`);
  }

  function renderTotals() {
    const box = $("totals");
    box.replaceChildren();
    const st = (state.data && state.data.stocks) || [];
    if (!st.length) return;
    const up = st.filter((s) => s.pct > 0), down = st.filter((s) => s.pct < 0);
    const sum = (l) => l.reduce((a, s) => a + (s.volume || 0), 0), all = Math.max(1, sum(st));
    const stat = (lab, v, sub, side) => {
      const s = el("div", { class: "stat" }, box);
      el("div", { class: "lab" }, s, lab);
      const val = el("div", { class: "v" }, s);
      if (side) el("i", { class: "tri " + side }, val);
      val.appendChild(document.createTextNode(v));
      el("div", { class: "sub" }, s, sub);
    };
    stat("Stocks tracked", st.length.toLocaleString("en-IN"), `${up.length} up · ${down.length} down`);
    stat("Shares traded in rising stocks", shares(sum(up)).replace(" shares", ""), `${Math.round((sum(up) / all) * 100)}% of all shares traded`, "buy");
    stat("Shares traded in falling stocks", shares(sum(down)).replace(" shares", ""), `${Math.round((sum(down) / all) * 100)}% of all shares traded`, "sell");
  }

  function setStatus(d, err) {
    const pulse = $("pulse"), st = $("status");
    pulse.className = "pulse";
    const pub = LiveSource.describe(d, err);
    if (pub) {
      if (pub.cls) pulse.classList.add(pub.cls); else { void pulse.offsetWidth; pulse.classList.add("beat"); }
      st.textContent = pub.text;
      return;
    }
    if (d.error && !d.updated) { pulse.classList.add("err"); st.textContent = `NSE not answering yet: ${d.error}`; return; }
    if (!d.updated) { st.textContent = "Loading first prices…"; return; }
    if (!d.market_open) pulse.classList.add("closed"); else { void pulse.offsetWidth; pulse.classList.add("beat"); }
    st.textContent = `${d.market_open ? "Live" : "Market closed"} · NSE prices at ${new Date(d.updated * 1000).toLocaleTimeString("en-IN")}`;
  }

  async function poll() {
    try {
      const d = await LiveSource.load();
      state.data = d;
      setStatus(d);
      const sig = JSON.stringify([state.n, d.updated, d.deals_updated, d.published]);
      if (sig !== state.sig) { state.sig = sig; state.model = build(d); render(); }
    } catch (e) {
      console.error(e);
      setStatus(null, e);
      if (!state.data) render();
    }
  }

  for (const b of document.querySelectorAll("[data-n]")) b.addEventListener("click", () => {
    document.querySelectorAll("[data-n]").forEach((x) => x.classList.toggle("on", x === b));
    state.n = Number(b.dataset.n);
    if (state.data) { state.model = build(state.data); render(); }
  });
  const light = $("light");
  light.checked = localStorage.getItem("flowTheme") === "light";
  const setTheme = () => { document.documentElement.dataset.theme = light.checked ? "light" : "dark"; localStorage.setItem("flowTheme", light.checked ? "light" : "dark"); };
  light.addEventListener("change", setTheme); setTheme();
  addEventListener("keydown", (e) => { if (e.key === "Escape" && state.pinned) pin(null); });
  let rt;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => state.model && render(), 150); });

  render();
  poll();
  setInterval(poll, LiveSource.pollMs(POLL_MS));
})();
