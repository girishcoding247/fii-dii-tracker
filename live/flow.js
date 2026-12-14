/* Institution flows: institutions on the left, wires to the stocks they bought (green) and
   sold (red), stocks on the right stacked net-bought (largest first) above net-sold
   (smallest first). Data comes from scripts/live_board.py at /api/board. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 15000;
  const GROUPS = [
    { key: "FII", title: "FII · likely foreign" },
    { key: "DII", title: "DII · likely domestic" },
    { key: "Other", title: "Other institutions" },
    { key: "Client", title: "Other clients" },
  ];
  const state = { data: null, who: "inst", kind: "all", focus: null, pinned: null, sig: "", seen: new Set(), model: null };

  // ---------- helpers ----------
  const fmtCr = (v) => "₹" + (Math.abs(v) >= 100 ? Math.round(Math.abs(v)).toLocaleString("en-IN")
    : Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 1 })) + " cr";
  const fmtNet = (v) => (v > 0 ? "▲ +" : v < 0 ? "▼ −" : "") + fmtCr(v);
  const fmtNum = (v, d = 0) => v == null ? "–" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d });
  const el = (tag, attrs, parent, text) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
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
  const ctx = document.createElement("canvas").getContext("2d");
  const width = (s, px, w = 600) => { ctx.font = `${w} ${px}px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`; return ctx.measureText(s).width; };
  const fit = (s, px, max, w = 600) => {
    if (width(s, px, w) <= max) return s;
    let lo = 0, hi = s.length;
    while (lo < hi) { const m = (lo + hi + 1) >> 1; width(s.slice(0, m) + "…", px, w) <= max ? (lo = m) : (hi = m - 1); }
    return lo ? s.slice(0, lo).trimEnd() + "…" : "";
  };
  // NSE names are all capitals. Title-case them but keep acronyms (HDFC, SBI, LLP, BNP): short, at most one vowel.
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
  // Group headings are uppercase with letter-spacing; measure them that way.
  const fitCaps = (s, max) => {
    const u = s.toUpperCase(), wOf = (x) => width(x, 11, 700) + x.length * 0.88;
    if (wOf(u) <= max) return u;
    let n = u.length; while (n > 1 && wOf(u.slice(0, n) + "…") > max) n--;
    return u.slice(0, n).trimEnd() + "…";
  };

  // ---------- tooltip ----------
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
  function build(deals) {
    const insts = new Map(), comps = new Map(), links = new Map();
    for (const d of deals) {
      if (!d.value_cr || !d.sym || !d.client || (d.side !== "BUY" && d.side !== "SELL")) continue;
      const g = d.group || "Client";
      const i = insts.get(d.client) || { id: "i:" + d.client, name: d.client, group: g, buy: 0, sell: 0, n: 0 };
      const c = comps.get(d.sym) || { id: "c:" + d.sym, sym: d.sym, name: d.name || "", buy: 0, sell: 0, n: 0 };
      const side = d.side === "BUY" ? "buy" : "sell";
      i[side] += d.value_cr; c[side] += d.value_cr; i.n++; c.n++;
      insts.set(d.client, i); comps.set(d.sym, c);
      const key = `${d.client}|${d.sym}|${side}`;
      const l = links.get(key) || { key, inst: i, comp: c, side, value: 0, qty: 0, kinds: new Set() };
      l.value += d.value_cr; l.qty += d.qty || 0; l.kinds.add(d.kind);
      links.set(key, l);
    }
    for (const n of [...insts.values(), ...comps.values()]) { n.gross = n.buy + n.sell; n.net = n.buy - n.sell; n.links = []; }
    for (const l of links.values()) { l.inst.links.push(l); l.comp.links.push(l); }
    const compList = [...comps.values()];
    const tol = (c) => Math.max(0.05, c.gross * 0.02);
    const sections = [
      { key: "buy", title: "▲ Net bought · biggest first", items: compList.filter((c) => c.net > tol(c)).sort((a, b) => b.gross - a.gross) },
      { key: "even", title: "Bought and sold about equally", items: compList.filter((c) => Math.abs(c.net) <= tol(c)).sort((a, b) => b.gross - a.gross) },
      { key: "sell", title: "▼ Net sold · smallest first", items: compList.filter((c) => c.net < -tol(c)).sort((a, b) => a.gross - b.gross) },
    ].filter((s) => s.items.length);
    const groups = GROUPS.map((g) => ({ ...g, items: [...insts.values()].filter((i) => i.group === g.key).sort((a, b) => b.gross - a.gross) }))
      .filter((g) => g.items.length);
    return { insts, comps, links: [...links.values()], sections, groups };
  }

  // Stack blocks of height max(minH, value*k) with gaps; headers take fixed space.
  function columnHeight(blocks, k, minH, gap, head) {
    let h = 0;
    for (const b of blocks) h += head + b.items.reduce((s, it) => s + Math.max(minH, it.gross * k) + gap, 0) + 10;
    return h;
  }

  // ---------- render ----------
  function render() {
    const host = $("flow"), empty = $("empty");
    const m = state.model;
    host.replaceChildren();
    hideTip();
    if (!m || !m.links.length) {
      host.hidden = true; empty.hidden = false; state.svg = null;
      renderEmpty(empty);
      renderDetail();
      return;
    }
    host.hidden = false; empty.hidden = true;

    const W = Math.max(320, host.clientWidth);
    const small = W < 640;
    const labelW = small ? 104 : Math.min(250, Math.max(150, W * 0.22));
    const nodeX = labelW + 8, nodeW = small ? 8 : 10;
    const compW = small ? 116 : Math.min(250, Math.max(160, W * 0.22));
    const compX = W - compW;
    const minH = small ? 22 : 26, gap = 4, head = 24;

    // Pick px-per-crore so the taller column fits a comfortable height.
    const nItems = Math.max(m.insts.size, m.comps.size);
    const target = Math.max(Math.min(innerHeight * 1.15, 1300), nItems * (minH + gap) * 1.35 + 120, 420);
    let lo = 0, hi = 50;
    for (let it = 0; it < 40; it++) {
      const k = (lo + hi) / 2;
      const h = Math.max(columnHeight(m.groups, k, minH, gap, head), columnHeight(m.sections, k, minH, gap, head));
      h > target ? (hi = k) : (lo = k);
    }
    const k = lo;
    const leftH = columnHeight(m.groups, k, minH, gap, head), rightH = columnHeight(m.sections, k, minH, gap, head);
    const H = Math.ceil(Math.max(leftH, rightH));

    const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "group", "aria-label":
      `${m.insts.size} institutions trading ${m.comps.size} stocks. Hover or focus a name to see its trades.` }, host);
    const wiresG = sv("g", {}, svg), sparksG = sv("g", { "aria-hidden": "true" }, svg), nodesG = sv("g", {}, svg);

    // Lay out a column of blocks.
    function layout(blocks, offset, place) {
      let y = offset;
      for (const b of blocks) {
        b.y = y; y += head;
        for (const it of b.items) { it.h = Math.max(minH, it.gross * k); it.y = y; y += it.h + gap; place(it); }
        y += 10;
      }
    }
    layout(m.groups, (H - leftH) / 2, () => {});
    layout(m.sections, (H - rightH) / 2, () => {});

    // Port positions: buys stacked on top of each node, sells below, ordered by the far end.
    // Every wire is the same width; the money is in the boxes and the tooltip.
    const WIRE = small ? 1.6 : 2;
    for (const i of m.insts.values()) stackPorts(i, "a", (l) => l.comp.y + l.comp.h / 2);
    for (const c of m.comps.values()) stackPorts(c, "b", (l) => l.inst.y + l.inst.h / 2);
    function stackPorts(node, end, other) {
      const ls = node.links.slice().sort((p, q) => (p.side === q.side ? other(p) - other(q) : p.side === "buy" ? -1 : 1));
      const step = Math.min(6, Math.max(WIRE + 1, (node.h - 4) / ls.length));
      let y = node.y + Math.max(0, (node.h - step * ls.length) / 2);
      for (const l of ls) { l[end] = y + step / 2; y += step; }
    }

    // Wires
    const x0 = nodeX + nodeW, x1 = compX;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    for (const l of m.links.sort((p, q) => q.value - p.value)) {
      const xm = (x0 + x1) / 2;
      const d = `M${x0},${l.a} C${xm},${l.a} ${xm},${l.b} ${x1},${l.b}`;
      const path = sv("path", { d, class: `wire ${l.side}`, "stroke-width": WIRE }, wiresG);
      if (!state.seen.has(l.key)) path.classList.add("enter");
      l.el = path;
      if (!reduce) {
        l.spark = sv("path", { d, class: `spark ${l.side}`, "stroke-width": WIRE }, sparksG);
        // Faster sparks for bigger money.
        l.spark.style.animationDuration = (2.2 - Math.min(1.4, Math.log10(1 + l.value) * 0.55)).toFixed(2) + "s";
      }
      path.addEventListener("pointermove", (e) => {
        path.classList.add("hot");
        showTip(e, `${title(l.inst.name)} ${l.side === "buy" ? "bought" : "sold"} ${l.comp.sym}`, [
          ["Value", fmtCr(l.value)], ["Quantity", fmtNum(l.qty)], ["Deal", [...l.kinds].join(" + ")]]);
      });
      path.addEventListener("pointerleave", () => { path.classList.remove("hot"); hideTip(); });
    }
    state.seen = new Set(m.links.map((l) => l.key));

    // Left column: group headings and institutions
    for (const g of m.groups) {
      const t = sv("text", { x: nodeX + nodeW, y: g.y + 15, "text-anchor": "end", class: "grp" }, nodesG);
      t.textContent = fitCaps(`${g.title} (${g.items.length})`, nodeX + nodeW);
      for (const i of g.items) drawInst(i);
    }
    function drawInst(i) {
      const g = node(i, `${title(i.name)}: bought ${fmtCr(i.buy)}, sold ${fmtCr(i.sell)}`);
      sv("rect", { x: 0, y: i.y, width: nodeX + nodeW, height: i.h, class: "hitbox" }, g);
      bar(g, nodeX, i.y, nodeW, i.h, i.buy, i.sell);
      const two = i.h >= 36;
      const cy = i.y + i.h / 2;
      const name = sv("text", { x: nodeX - 8, y: two ? cy - 3 : cy + 4.5, "text-anchor": "end", class: "lbl" }, g);
      name.textContent = fit(title(i.name), small ? 11.5 : 12.5, labelW - 6);
      if (small) name.style.fontSize = "11.5px";
      if (two) {
        const s = sv("text", { x: nodeX - 8, y: cy + 12, "text-anchor": "end", class: "lbl-2" }, g);
        s.textContent = fit(sideText(i), 11, labelW - 6, 400);
      }
    }

    // Right column: section headings and stocks
    for (const s of m.sections) {
      const t = sv("text", { x: compX, y: s.y + 15, class: "grp" }, nodesG);
      t.textContent = fitCaps(`${s.title} (${s.items.length})`, compW);
      for (const c of s.items) drawComp(c);
    }
    function drawComp(c) {
      const g = node(c, `${c.sym}: net ${fmtNet(c.net)}, bought ${fmtCr(c.buy)}, sold ${fmtCr(c.sell)}`);
      sv("rect", { x: compX, y: c.y, width: compW, height: c.h, rx: 6, class: "box" }, g);
      if (c.h > 8) sv("rect", { x: compX + nodeW, y: c.y, width: compW - nodeW, height: c.h, rx: 6, class: c.net >= 0 ? "tint-buy" : "tint-sell" }, g);
      bar(g, compX, c.y, nodeW, c.h, c.buy, c.sell);
      const tx = compX + nodeW + 8, inner = compW - nodeW - 14;
      const two = c.h >= 38;
      const cy = c.y + c.h / 2;
      const sym = sv("text", { x: tx, y: two ? cy - 3 : cy + 4.5, class: "lbl" }, g);
      const net = fmtNet(c.net);
      if (two) {
        sym.textContent = fit(c.sym, 12.5, inner);
        const s = sv("text", { x: tx, y: cy + 12, class: "lbl-2" }, g);
        s.textContent = fit(`net ${net}`, 11, inner, 400);
      } else {
        const netW = width(net, 11, 400);
        const symMax = inner - netW - 8;
        sym.textContent = symMax > 30 ? fit(c.sym, 12.5, symMax) : fit(c.sym, 12.5, inner);
        if (symMax > 30) {
          const s = sv("text", { x: compX + compW - 7, y: cy + 4, "text-anchor": "end", class: "lbl-2" }, g);
          s.textContent = net;
        }
      }
    }

    function bar(g, x, y, w, h, buy, sell) {
      const tot = buy + sell, gp = buy && sell && h > 10 ? 2 : 0;
      const hb = (h - gp) * (buy / tot);
      if (buy) sv("rect", { x, y, width: w, height: Math.max(0, hb), rx: Math.min(4, w / 2), class: "seg-buy" }, g);
      if (sell) sv("rect", { x, y: y + hb + gp, width: w, height: Math.max(0, h - hb - gp), rx: Math.min(4, w / 2), class: "seg-sell" }, g);
    }
    function node(n, label) {
      const g = sv("g", { class: "node", tabindex: 0, role: "button", "aria-label": label, "data-id": n.id }, nodesG);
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

  const sideText = (n) => [n.buy ? `▲ ${fmtCr(n.buy)}` : "", n.sell ? `▼ ${fmtCr(n.sell)}` : ""].filter(Boolean).join("   ");
  const lookup = (id) => !id || !state.model ? null : id.startsWith("i:") ? state.model.insts.get(id.slice(2)) : state.model.comps.get(id.slice(2));

  // ---------- focus ----------
  function setFocus(id) { state.focus = id; applyFocus(); }
  function pin(id) {
    state.pinned = state.pinned === id ? null : id;
    state.focus = state.pinned;
    applyFocus();
  }
  function applyFocus() {
    const m = state.model, n = lookup(state.focus);
    if (state.focus && !n) { state.focus = state.pinned = null; }
    if (state.svg && m) {
      state.svg.classList.toggle("focusing", !!n);
      for (const x of [...m.insts.values(), ...m.comps.values()]) x.el && x.el.classList.remove("hi", "pinned");
      for (const l of m.links) { l.el && l.el.classList.remove("hi"); l.spark && l.spark.classList.remove("hi"); }
      if (n) {
        n.el.classList.add("hi");
        if (state.pinned) n.el.classList.add("pinned");
        for (const l of n.links) {
          l.el.classList.add("hi"); l.spark && l.spark.classList.add("hi");
          l.inst.el.classList.add("hi"); l.comp.el.classList.add("hi");
        }
      }
    }
    renderDetail();
  }

  // ---------- side panel ----------
  function renderDetail() {
    const box = $("detail");
    box.replaceChildren();
    const m = state.model, n = lookup(state.focus);
    if (!n) return renderOverview(box, m);
    const isInst = n.id.startsWith("i:");
    el("div", { class: "kicker" }, box, isInst ? `${GROUPS.find((g) => g.key === n.group).title}` : "Stock");
    const h = el("h3", {}, box, isInst ? title(n.name) : n.sym);
    if (!isInst) {
      const st = (state.data.stocks || []).find((s) => s.sym === n.sym);
      if (st && st.ltp != null) {
        const b = el("span", { class: "badge" }, h, `₹${fmtNum(st.ltp, 2)} ${st.pct >= 0 ? "▲" : "▼"} ${Math.abs(st.pct).toFixed(2)}%`);
        b.title = "Live NSE price";
      }
      if (n.name) el("div", { class: "muted" }, box, title(n.name));
    }
    const sum = el("div", { class: "sum" }, box);
    for (const [lab, v] of [["Bought", fmtCr(n.buy)], ["Sold", fmtCr(n.sell)], ["Net", fmtNet(n.net)], ["Deals", String(n.n)]]) {
      const d = el("div", {}, sum); el("div", { class: "lab" }, d, lab); el("div", { class: "v" }, d, v);
    }
    const other = (l) => isInst ? l.comp : l.inst;
    const nameOf = (x) => x.sym || title(x.name);
    for (const side of ["buy", "sell"]) {
      const ls = n.links.filter((l) => l.side === side).sort((a, b) => b.value - a.value);
      if (!ls.length) continue;
      const head = el("h4", {}, box);
      const left = el("span", {}, head);
      el("i", { class: "tri " + side }, left);
      left.appendChild(document.createTextNode(isInst ? (side === "buy" ? "Buying" : "Selling") : (side === "buy" ? "Bought by" : "Sold by")));
      el("span", { class: "muted" }, head, `${ls.length}`);
      const ul = el("ul", { class: "rows" }, box);
      const max = ls[0].value;
      for (const l of ls) {
        const li = el("li", { tabindex: 0 }, ul);
        el("span", { class: "nm" }, li, nameOf(other(l)));
        el("span", { class: "val" }, li, fmtCr(l.value));
        const bar = el("span", { class: "bar " + side }, li);
        bar.style.width = Math.max(3, (l.value / max) * 100) + "%";
        const go = () => pin(other(l).id);
        li.addEventListener("click", go);
        li.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
      }
    }
    el("p", { class: "hint" }, box, state.pinned ? "Pinned. Click it again, or an empty spot, to unpin." : "Click to pin this view.");
  }

  function renderOverview(box, m) {
    el("div", { class: "kicker" }, box, "Today at a glance");
    el("h3", {}, box, "Where institutions are moving money");
    if (!m || !m.links.length) { el("p", { class: "hint" }, box, "Waiting for deals."); return; }
    let buy = 0, sell = 0;
    for (const i of m.insts.values()) { buy += i.buy; sell += i.sell; }
    const sum = el("div", { class: "sum" }, box);
    for (const [lab, v] of [["Bought", fmtCr(buy)], ["Sold", fmtCr(sell)], ["Institutions", String(m.insts.size)], ["Stocks", String(m.comps.size)]]) {
      const d = el("div", {}, sum); el("div", { class: "lab" }, d, lab); el("div", { class: "v" }, d, v);
    }
    const comps = [...m.comps.values()];
    const lists = [
      ["buy", "Most net bought", comps.filter((c) => c.net > 0).sort((a, b) => b.net - a.net).slice(0, 6)],
      ["sell", "Most net sold", comps.filter((c) => c.net < 0).sort((a, b) => a.net - b.net).slice(0, 6)],
    ];
    for (const [side, label, items] of lists) {
      if (!items.length) continue;
      const head = el("h4", {}, box);
      const left = el("span", {}, head); el("i", { class: "tri " + side }, left); left.appendChild(document.createTextNode(label));
      const ul = el("ul", { class: "rows" }, box);
      const max = Math.abs(items[0].net);
      for (const c of items) {
        const li = el("li", { tabindex: 0 }, ul);
        el("span", { class: "nm" }, li, c.sym);
        el("span", { class: "val" }, li, fmtNet(c.net));
        const bar = el("span", { class: "bar " + side }, li);
        bar.style.width = Math.max(3, (Math.abs(c.net) / max) * 100) + "%";
        li.addEventListener("click", () => pin(c.id));
        li.addEventListener("keydown", (e) => { if (e.key === "Enter") pin(c.id); });
      }
    }
    el("p", { class: "hint" }, box, "Hover a name on the left to light up its wires; click to pin it.");
  }

  function renderEmpty(box) {
    box.replaceChildren();
    const d = state.data;
    if (!d) {
      el("b", {}, box, LiveSource.local ? "Connecting to the local script…" : "Waiting for the first published snapshot");
      if (!LiveSource.local) el("div", {}, box, "The board appears here once the publishing computer runs  python scripts/live_board.py --publish");
      return;
    }
    if (d.deals_error && !(d.deals || []).length) {
      el("b", {}, box, "Couldn't load deals from NSE");
      el("div", {}, box, `${d.deals_error}. The script will keep retrying every 2 minutes.`);
      return;
    }
    if (!(d.deals || []).length) {
      el("b", {}, box, "No block or bulk deals reported yet today");
      el("div", {}, box, "Block deals appear after NSE's block windows (8:45–9:00 and 14:05–14:20). Bulk deals arrive after the close, usually by evening. The wires fill in as soon as NSE publishes them.");
      return;
    }
    el("b", {}, box, "No deals match these filters");
    el("div", {}, box, state.who === "inst"
      ? `None of today's ${d.deals.length} deals has an institution's name on it. Switch to "All clients" to see them.`
      : "Try \"All deals\".");
  }

  // ---------- table ----------
  function renderTable(deals) {
    const tb = document.querySelector("#deals tbody");
    tb.replaceChildren();
    for (const d of deals) {
      const tr = el("tr", {}, tb);
      el("td", { class: "client" }, tr, title(d.client || ""));
      el("td", {}, tr, d.group === "Other" ? "Other inst." : d.group || "Client");
      const side = el("td", {}, tr);
      el("span", { class: "dot " + (d.side === "BUY" ? "buy" : "sell") }, side);
      side.appendChild(document.createTextNode(d.side === "BUY" ? "Buy" : d.side === "SELL" ? "Sell" : d.side));
      el("td", {}, tr, d.sym || "");
      el("td", { class: "num" }, tr, d.value_cr == null ? "–" : fmtNum(d.value_cr, 2));
      el("td", { class: "num" }, tr, fmtNum(d.qty));
      el("td", { class: "num" }, tr, fmtNum(d.price, 2));
      el("td", {}, tr, d.kind || "");
      tr.addEventListener("click", () => { pin("i:" + d.client); $("flow").scrollIntoView({ behavior: "smooth", block: "start" }); });
    }
    $("deals-note").textContent = deals.length ? `${deals.length} deals, largest first` : "";
  }

  // ---------- header ----------
  function renderTotals(t) {
    const box = $("totals");
    box.replaceChildren();
    if (!t) return;
    for (const k of ["fii", "dii"]) {
      const v = t[k];
      if (!v || v.net == null) continue;
      const s = el("div", { class: "stat" }, box);
      el("div", { class: "lab" }, s, `${k.toUpperCase()} net, cash market · ${t.date}`);
      const val = el("div", { class: "v" }, s);
      el("i", { class: "tri " + (v.net >= 0 ? "buy" : "sell") }, val);
      val.appendChild(document.createTextNode((v.net >= 0 ? "+" : "−") + fmtCr(v.net)));
      el("div", { class: "sub" }, s, `bought ${fmtCr(v.buy || 0)} · sold ${fmtCr(v.sell || 0)}`);
    }
  }

  // NSE posts each day's bulk / block deals after the close, so during the day the list is the last session's.
  function dealsNote(d) {
    if (!d || !d.deals_date) return "";
    const norm = (s) => s.toLowerCase().split(/[- ]/).map((x, i) => i === 1 ? x.slice(0, 3) : x).join("-");
    const today = new Date().toLocaleDateString("en-GB", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric" });
    const old = norm(d.deals_date) !== norm(today);
    return ` · NSE deals as of ${d.deals_date}` + (old ? " (NSE posts today's deals after market close, around 5–7 pm)" : "");
  }

  function setStatus(d, err) {
    const pulse = $("pulse"), st = $("status");
    pulse.className = "pulse";
    const pub = LiveSource.describe(d, err);
    if (pub) {
      if (pub.cls) pulse.classList.add(pub.cls);
      else { void pulse.offsetWidth; pulse.classList.add("beat"); }
      st.textContent = pub.text + dealsNote(d);
      return;
    }
    const t = (s) => s ? new Date(s * 1000).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) : "–";
    if (!d.market_open) pulse.classList.add("closed");
    else { void pulse.offsetWidth; pulse.classList.add("beat"); }
    const deals = d.deals_updated ? `deals checked ${t(d.deals_updated)}` : "deals loading";
    st.textContent = `${d.market_open ? "Live" : "Market closed"} · ${deals}${dealsNote(d)}`;
  }

  // ---------- data ----------
  function apply() {
    const d = state.data;
    if (!d) return;
    const deals = (d.deals || []).filter((x) => (state.who === "all" || x.group) && (state.kind === "all" || x.kind === state.kind));
    const sig = JSON.stringify([state.who, state.kind, deals.map((x) => [x.client, x.sym, x.side, x.value_cr])]);
    renderTotals(d.totals);
    if (sig === state.sig) return renderDetail();
    state.sig = sig;
    state.model = build(deals);
    render();
    renderTable(deals);
  }

  async function poll() {
    try {
      state.data = await LiveSource.load();
      setStatus(state.data);
      apply();
    } catch (e) {
      console.error(e);
      setStatus(null, e);
      if (!state.data) { state.model = null; render(); }
    }
  }

  // ---------- controls ----------
  for (const b of document.querySelectorAll("[data-who]")) b.addEventListener("click", () => {
    document.querySelectorAll("[data-who]").forEach((x) => x.classList.toggle("on", x === b));
    state.who = b.dataset.who; apply();
  });
  for (const b of document.querySelectorAll("[data-kind]")) b.addEventListener("click", () => {
    document.querySelectorAll("[data-kind]").forEach((x) => x.classList.toggle("on", x === b));
    state.kind = b.dataset.kind; apply();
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
