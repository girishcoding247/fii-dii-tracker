(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const POLL_MS = 120000; // check for new data every 2 minutes
  const $ = (id) => document.getElementById(id);
  const state = { daily: [], companies: [], updated: null, range: 90, compQuarter: "" };

  // ---------- formatting ----------
  const inr = (n, d = 0) => Number(n).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const sign = (n) => (n > 0 ? "+" : n < 0 ? "−" : "");
  const money = (n, d = 0) => (n == null ? "–" : `${sign(n)}₹${inr(Math.abs(n), d)} Cr`);
  const moneyPlain = (n, d = 0) => (n == null ? "–" : `₹${inr(n, d)} Cr`);
  const pp = (n) => (n == null ? "–" : `${sign(n)}${Math.abs(n).toFixed(2)} pp`);
  const pct = (n) => (n == null ? "–" : `${n.toFixed(2)}%`);
  const dir = (n) => (n > 0 ? "buy" : n < 0 ? "sell" : "mid");
  const MONTHS = { JAN: 0, FEB: 1, MAR: 2, APR: 3, MAY: 4, JUN: 5, JUL: 6, AUG: 7, SEP: 8, OCT: 9, NOV: 10, DEC: 11 };
  function parseDate(s) {
    const m = /^(\d{1,2})-([A-Za-z]{3})-(\d{4})$/.exec(s || "");
    return m ? new Date(+m[3], MONTHS[m[2].toUpperCase()], +m[1]) : null;
  }
  const shortDate = (d) => d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
  const longDate = (d) => d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  function tickLabel(v, compact) {
    if (!compact) return sign(v) + inr(Math.abs(v));
    const a = Math.abs(v);
    return sign(v) + (a >= 1e5 ? inr(a / 1e5, a % 1e5 ? 1 : 0) + "L" : inr(a / 1e3, a % 1e3 ? 1 : 0) + "K");
  }

  // ---------- DOM helpers (labels are data: always textContent) ----------
  function svgEl(tag, attrs, parent) {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs) if (attrs[k] != null) el.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(el);
    return el;
  }
  function svgText(parent, x, y, text, cls, anchor) {
    const t = svgEl("text", { x, y, class: cls, "text-anchor": anchor || "start" }, parent);
    t.textContent = text;
    return t;
  }
  function htmlEl(tag, cls, text, parent) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    if (parent) parent.appendChild(el);
    return el;
  }
  function empty(container, msg) {
    container.replaceChildren(htmlEl("div", "empty", msg));
  }
  const textWidth = (s, px = 12) => String(s).length * px * 0.6;

  // ---------- scales ----------
  function niceTicks(lo, hi, count) {
    if (lo === hi) { hi = lo + 1; }
    const span = hi - lo;
    const step0 = Math.pow(10, Math.floor(Math.log10(span / count)));
    const err = span / count / step0;
    const step = step0 * (err >= 7.5 ? 10 : err >= 3.5 ? 5 : err >= 1.5 ? 2 : 1);
    const start = Math.floor(lo / step) * step, end = Math.ceil(hi / step) * step;
    const ticks = [];
    for (let v = start; v <= end + step / 2; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
    return ticks;
  }
  const linear = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);

  // Rounded data end, square at the baseline
  function vbar(x, w, y0, y1, r) {
    const h = Math.abs(y1 - y0);
    if (h < 0.5) return "";
    r = Math.min(r, w / 2, h);
    const s = y1 < y0 ? 1 : -1; // 1 = grows up
    return `M${x},${y0}V${y1 + s * r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 + s * r}V${y0}Z`;
  }
  function hbar(x0, x1, y, h, r) {
    const w = Math.abs(x1 - x0);
    if (w < 0.5) return "";
    r = Math.min(r, h / 2, w);
    const s = x1 > x0 ? 1 : -1; // 1 = grows right
    return `M${x0},${y}H${x1 - s * r}Q${x1},${y} ${x1},${y + r}V${y + h - r}Q${x1},${y + h} ${x1 - s * r},${y + h}H${x0}Z`;
  }

  // ---------- tooltip: values lead, labels follow ----------
  const tip = $("tip");
  function showTip(evt, head, rows) {
    tip.replaceChildren();
    htmlEl("div", "tip-h", head, tip);
    for (const r of rows) {
      const row = htmlEl("div", "tip-row", null, tip);
      const key = htmlEl("span", "tip-key", null, row);
      key.style.background = r.key ? `var(--${r.key})` : "transparent";
      htmlEl("b", null, r.value, row);
      htmlEl("span", null, r.label, row);
    }
    tip.hidden = false;
    let x, y;
    if (evt.clientX != null && evt.type !== "focus") { x = evt.clientX; y = evt.clientY; }
    else { const b = evt.target.getBoundingClientRect(); x = b.left + b.width / 2; y = b.top; }
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.min(window.innerWidth - w - 8, x + 14) + "px";
    tip.style.top = (y + 14 + h > window.innerHeight ? y - h - 10 : y + 14) + "px";
  }
  function hideTip() { tip.hidden = true; }
  function hoverable(target, container, mark, tipFn) {
    target.setAttribute("tabindex", "0");
    const on = (e) => { container.classList.add("hovering"); if (mark) mark.classList.add("hot"); tipFn(e); };
    const off = () => { container.classList.remove("hovering"); if (mark) mark.classList.remove("hot"); hideTip(); };
    target.addEventListener("pointermove", on);
    target.addEventListener("focus", on);
    target.addEventListener("pointerleave", off);
    target.addEventListener("blur", off);
  }

  // ---------- data in range ----------
  function rowsInRange() {
    const rows = state.daily.filter((r) => r._d);
    if (!state.range || !rows.length) return rows;
    const last = rows[rows.length - 1]._d;
    const from = new Date(last.getTime() - state.range * 86400000);
    return rows.filter((r) => r._d > from);
  }
  const net = (r, k) => (r[k] && r[k].net != null ? r[k].net : 0);

  // ---------- 1. latest session ----------
  function renderLatest(rows) {
    const last = state.daily[state.daily.length - 1];
    if (!last) {
      $("hero-value").textContent = "–";
      $("hero-note").textContent = "No data yet. Run scripts/publish_local.py to publish the first day.";
      ["tile-fii", "tile-dii"].forEach((id) => { $(id).replaceChildren(); $(id).hidden = true; });
      empty($("chart-buysell"), "No data yet.");
      return;
    }
    ["tile-fii", "tile-dii"].forEach((id) => { $(id).hidden = false; });
    $("latest-date").textContent = last._d ? longDate(last._d) : last.date;
    const total = net(last, "fii") + net(last, "dii");
    $("hero-value").textContent = money(total);
    const note = $("hero-note");
    note.replaceChildren(htmlEl("span", "dir " + dir(total), total > 0 ? "Institutions were net buyers" : total < 0 ? "Institutions were net sellers" : "Flat"));

    renderTile($("tile-fii"), "FII / FPI", last.fii, state.daily.slice(-12).map((r) => net(r, "fii")));
    renderTile($("tile-dii"), "DII", last.dii, state.daily.slice(-12).map((r) => net(r, "dii")));
    renderBuySell($("chart-buysell"), last);
  }

  function renderTile(el, label, v, series) {
    el.replaceChildren();
    v = v || {};
    htmlEl("div", "t-label", label, el);
    const val = htmlEl("div", "t-value", null, el);
    htmlEl("span", "dir " + dir(v.net), money(v.net), val);
    htmlEl("div", "t-sub", `Bought ${moneyPlain(v.buy)} · Sold ${moneyPlain(v.sell)}`, el);
    const spark = htmlEl("div", "t-spark", null, el);
    sparkline(spark, series);
  }

  function sparkline(container, vals) {
    const W = 112, H = 40, pad = 5;
    const svg = svgEl("svg", { width: W, height: H, "aria-hidden": "true" }, container);
    if (vals.length < 2) return;
    const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
    const x = linear(0, vals.length - 1, pad, W - pad), y = linear(lo, hi, H - pad, pad);
    svgEl("line", { x1: pad, x2: W - pad, y1: y(0), y2: y(0), class: "grid-line" }, svg);
    svgEl("polyline", { points: vals.map((v, i) => `${x(i)},${y(v)}`).join(" "), class: "spark-line" }, svg);
    const lastV = vals[vals.length - 1];
    svgEl("circle", { cx: x(vals.length - 1), cy: y(lastV), r: 4, class: "m-" + dir(lastV) + " ring" }, svg);
  }

  function renderBuySell(container, last) {
    container.replaceChildren();
    const items = [
      { group: "FII", label: "Bought", v: last.fii && last.fii.buy, key: "buy" },
      { group: "FII", label: "Sold", v: last.fii && last.fii.sell, key: "sell" },
      { group: "DII", label: "Bought", v: last.dii && last.dii.buy, key: "buy" },
      { group: "DII", label: "Sold", v: last.dii && last.dii.sell, key: "sell" },
    ];
    const W = Math.max(260, container.clientWidth), rowH = 26, gapG = 12, labW = 92, valW = 96;
    const H = items.length * rowH + gapG;
    const svg = svgEl("svg", { width: W, height: H, role: "img", "aria-label": "Amounts bought and sold by FIIs and DIIs in the latest session" }, container);
    const max = Math.max(1, ...items.map((i) => i.v || 0));
    const x = linear(0, max, labW, W - valW);
    svgEl("line", { x1: labW, x2: labW, y1: 0, y2: H, class: "base-line" }, svg);
    items.forEach((it, i) => {
      const y = i * rowH + (i >= 2 ? gapG : 0);
      if (i % 2 === 0) svgText(svg, 0, y + rowH + 4, it.group, "lbl");
      svgText(svg, labW - 10, y + rowH / 2 + 4, it.label, "lbl-2", "end");
      const bar = svgEl("path", { d: hbar(labW, x(it.v || 0), y + 5, 16, 4), class: "mark m-" + it.key }, svg);
      svgText(svg, x(it.v || 0) + 6, y + rowH / 2 + 4, moneyPlain(it.v), "val");
      const hit = svgEl("rect", { x: 0, y, width: W, height: rowH, class: "hit" }, svg);
      hoverable(hit, container, bar, (e) => showTip(e, `${it.group} · ${it.label.toLowerCase()}`, [{ value: moneyPlain(it.v, 2), label: it.label, key: it.key }]));
    });
  }

  // ---------- 2. daily flows ----------
  function sharedDomain(rows, valueFn) {
    let lo = 0, hi = 0;
    for (const r of rows) for (const k of ["fii", "dii"]) { const v = valueFn(r, k); lo = Math.min(lo, v); hi = Math.max(hi, v); }
    const t = niceTicks(lo, hi, 4);
    return [Math.min(0, t[0]), Math.max(0, t[t.length - 1]), t];
  }
  function cumulative(rows, k) {
    let s = 0;
    return rows.map((r) => (s += net(r, k)));
  }

  function axes(svg, ticks, y, m, W) {
    const compact = ticks.some((t) => Math.abs(t) >= 10000);
    for (const t of ticks) {
      svgEl("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), class: t === 0 ? "base-line" : "grid-line" }, svg);
      svgText(svg, m.l - 6, y(t) + 4, tickLabel(t, compact), "tick", "end");
    }
  }
  function xLabels(svg, rows, xc, yPos, plotW) {
    const n = rows.length, want = Math.max(2, Math.min(n, 5, Math.floor(plotW / 72)));
    const idx = new Set();
    for (let i = 0; i < want; i++) idx.add(Math.round((i * (n - 1)) / Math.max(1, want - 1)));
    idx.forEach((i) => svgText(svg, xc(i), yPos, rows[i]._d ? shortDate(rows[i]._d) : rows[i].date, "tick", i === 0 && n > 1 ? "start" : i === n - 1 && n > 1 ? "end" : "middle"));
  }

  function renderDaily(container, rows, k, dom) {
    container.replaceChildren();
    if (!rows.length) return empty(container, "No data in this range yet.");
    const W = Math.max(280, container.clientWidth), H = 190, m = { l: 52, r: 10, t: 16, b: 24 };
    const svg = svgEl("svg", { width: W, height: H, role: "img", "aria-label": `Daily ${k.toUpperCase()} net flow` }, container);
    const [lo, hi, ticks] = dom;
    const y = linear(lo, hi, H - m.b, m.t);
    axes(svg, ticks.filter((t) => t >= lo && t <= hi), y, m, W);
    const slot = (W - m.l - m.r) / rows.length;
    const bw = Math.max(1, Math.min(24, slot - 2));
    const xc = (i) => m.l + slot * i + slot / 2;
    rows.forEach((r, i) => {
      const v = net(r, k);
      const bar = svgEl("path", { d: vbar(xc(i) - bw / 2, bw, y(0), y(v), bw >= 6 ? 4 : 0), class: "mark m-" + dir(v) }, svg);
      const hit = svgEl("rect", { x: m.l + slot * i, y: m.t, width: slot, height: H - m.t - m.b, class: "hit" }, svg);
      const d = r[k] || {};
      hoverable(hit, container, bar, (e) => showTip(e, r._d ? longDate(r._d) : r.date, [
        { value: money(v, 2), label: v >= 0 ? "Net buying" : "Net selling", key: dir(v) },
        { value: moneyPlain(d.buy, 2), label: "Bought" },
        { value: moneyPlain(d.sell, 2), label: "Sold" },
      ]));
    });
    xLabels(svg, rows, xc, H - 6, W - m.l - m.r);
  }

  let clipSeq = 0;
  function renderCumulative(container, rows, k, dom) {
    container.replaceChildren();
    if (!rows.length) return empty(container, "No data in this range yet.");
    const W = Math.max(280, container.clientWidth), H = 158, m = { l: 52, r: 10, t: 24, b: 24 };
    const svg = svgEl("svg", { width: W, height: H, role: "img", "aria-label": `Running total of ${k.toUpperCase()} net flow` }, container);
    const [lo, hi, ticks] = dom;
    const y = linear(lo, hi, H - m.b, m.t);
    axes(svg, ticks.filter((t) => t >= lo && t <= hi), y, m, W);
    const cum = cumulative(rows, k);
    const slot = (W - m.l - m.r) / rows.length;
    const xc = (i) => m.l + slot * i + slot / 2;
    const pts = cum.map((v, i) => [xc(i), y(v)]);
    // Wash: green above zero, red below
    const id = "c" + ++clipSeq;
    const defs = svgEl("defs", {}, svg);
    svgEl("rect", { x: 0, y: 0, width: W, height: y(0) }, svgEl("clipPath", { id: id + "a" }, defs));
    svgEl("rect", { x: 0, y: y(0), width: W, height: H }, svgEl("clipPath", { id: id + "b" }, defs));
    const area = `M${pts[0][0]},${y(0)}` + pts.map((p) => `L${p[0]},${p[1]}`).join("") + `L${pts[pts.length - 1][0]},${y(0)}Z`;
    svgEl("path", { d: area, class: "wash-buy", "clip-path": `url(#${id}a)` }, svg);
    svgEl("path", { d: area, class: "wash-sell", "clip-path": `url(#${id}b)` }, svg);
    if (pts.length > 1) svgEl("path", { d: "M" + pts.map((p) => p.join(",")).join("L"), class: "cum-line" }, svg);
    const end = pts[pts.length - 1], endV = cum[cum.length - 1];
    svgEl("circle", { cx: end[0], cy: end[1], r: 4, class: "m-" + dir(endV) + " ring" }, svg);
    // End value sits above the plot, clear of the line
    svgText(svg, W - m.r, m.t - 5, money(endV), "val", "end");
    xLabels(svg, rows, xc, H - 6, W - m.l - m.r);

    // Crosshair snaps to the nearest day
    const cross = svgEl("line", { y1: m.t, y2: H - m.b, class: "cross", visibility: "hidden" }, svg);
    const dot = svgEl("circle", { r: 4, class: "ring", visibility: "hidden" }, svg);
    const overlay = svgEl("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, class: "hit" }, svg);
    const at = (e) => {
      const b = svg.getBoundingClientRect();
      const i = Math.max(0, Math.min(rows.length - 1, Math.floor((e.clientX - b.left - m.l) / slot)));
      cross.setAttribute("x1", xc(i)); cross.setAttribute("x2", xc(i)); cross.setAttribute("visibility", "visible");
      dot.setAttribute("cx", xc(i)); dot.setAttribute("cy", y(cum[i])); dot.setAttribute("class", "ring m-" + dir(cum[i]));
      dot.setAttribute("visibility", "visible");
      const r = rows[i], v = net(r, k);
      showTip(e, r._d ? longDate(r._d) : r.date, [
        { value: money(cum[i], 2), label: "Running total", key: dir(cum[i]) },
        { value: money(v, 2), label: "That day" },
      ]);
    };
    overlay.addEventListener("pointermove", at);
    overlay.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); hideTip(); });
  }

  function renderFlows() {
    const rows = rowsInRange();
    const dailyDom = sharedDomain(rows, net);
    const cums = { fii: cumulative(rows, "fii"), dii: cumulative(rows, "dii") };
    const cumDom = sharedDomain(rows.map((r, i) => i), (i, k) => cums[k][i]);
    renderDaily($("chart-fii-daily"), rows, "fii", dailyDom);
    renderDaily($("chart-dii-daily"), rows, "dii", dailyDom);
    renderCumulative($("chart-fii-cum"), rows, "fii", cumDom);
    renderCumulative($("chart-dii-cum"), rows, "dii", cumDom);
    renderDailyTable(rows);
  }

  // ---------- 3. company holdings ----------
  function renderSegments(container, k) {
    container.replaceChildren();
    const withChange = state.companies.filter((c) => c[k + "_change"] != null);
    if (!withChange.length) return empty(container, "No company data yet.");
    const parts = [
      { name: "Holding up", n: withChange.filter((c) => c[k + "_change"] > 0).length, cls: "buy", ink: "var(--on-mark)" },
      { name: "Unchanged", n: withChange.filter((c) => c[k + "_change"] === 0).length, cls: "mid", ink: "var(--mid-ink)" },
      { name: "Holding down", n: withChange.filter((c) => c[k + "_change"] < 0).length, cls: "sell", ink: "var(--on-mark)" },
    ];
    const total = withChange.length, W = Math.max(260, container.clientWidth), H = 28, gap = 2;
    const svg = svgEl("svg", { width: W, height: H, role: "img",
      "aria-label": parts.map((p) => `${p.name}: ${p.n} companies`).join(", ") }, container);
    const shown = parts.filter((p) => p.n > 0);
    const usable = W - gap * (shown.length - 1);
    let x = 0;
    for (const p of shown) {
      const w = (usable * p.n) / total;
      const block = svgEl("rect", { x, y: 0, width: w, height: H, rx: 4, class: "mark m-" + p.cls }, svg);
      const label = `${Math.round((p.n / total) * 100)}%`;
      if (textWidth(label) + 16 < w) {
        const t = svgText(svg, x + 8, H / 2 + 4, label, "in-label");
        t.style.fill = p.ink;
      }
      hoverable(block, container, block, (e) => showTip(e, p.name, [
        { value: inr(p.n), label: `companies (${((p.n / total) * 100).toFixed(1)}%)`, key: p.cls === "mid" ? null : p.cls },
      ]));
      x += w + gap;
    }
    const legend = htmlEl("div", "seg-legend", null, container);
    for (const p of parts) {
      const s = htmlEl("span", null, null, legend);
      const i = htmlEl("i", null, null, s);
      i.style.background = `var(--${p.cls})`;
      s.appendChild(document.createTextNode(`${p.name} · ${inr(p.n)}`));
    }
  }

  function renderMovers(container, k) {
    container.replaceChildren();
    const key = k + "_change";
    const rows = state.companies.filter((c) => c[key] != null && c[key] !== 0);
    if (!rows.length) return empty(container, "No company data yet.");
    const ups = rows.filter((c) => c[key] > 0).sort((a, b) => b[key] - a[key]).slice(0, 8);
    const downs = rows.filter((c) => c[key] < 0).sort((a, b) => b[key] - a[key]).slice(-8);
    const list = ups.concat(downs);
    const W = Math.max(280, container.clientWidth), rowH = 24, labW = 96, valW = 70;
    const H = list.length * rowH + 4;
    const svg = svgEl("svg", { width: W, height: H, role: "img", "aria-label": `Largest ${k.toUpperCase()} holding changes` }, container);
    const max = Math.max(...list.map((c) => Math.abs(c[key])));
    const x0 = labW + valW, x1 = W - valW;
    const zero = (x0 + x1) / 2;
    const x = linear(-max, max, x0, x1);
    svgEl("line", { x1: zero, x2: zero, y1: 0, y2: H, class: "base-line" }, svg);
    list.forEach((c, i) => {
      const v = c[key], y = i * rowH + 2;
      svgText(svg, labW - 6, y + rowH / 2 + 4, c.symbol, "lbl", "end");
      const bar = svgEl("path", { d: hbar(zero, x(v), y + 5, 14, 4), class: "mark m-" + dir(v) }, svg);
      svgText(svg, v > 0 ? x(v) + 6 : x(v) - 6, y + rowH / 2 + 4, pp(v), "val", v > 0 ? "start" : "end");
      const hit = svgEl("rect", { x: 0, y, width: W, height: rowH, class: "hit" }, svg);
      const now = c.latest && c.latest[k], before = c.previous && c.previous[k];
      hoverable(hit, container, bar, (e) => showTip(e, c.name, [
        { value: pp(v), label: `${k.toUpperCase()} holding change`, key: dir(v) },
        { value: `${pct(before)} → ${pct(now)}`, label: "Before → now" },
      ]));
      hit.addEventListener("click", () => findCompany(c.symbol));
      hit.addEventListener("keydown", (e) => { if (e.key === "Enter") findCompany(c.symbol); });
    });
  }

  function findCompany(symbol) {
    $("search").value = symbol;
    renderCompanyTable();
    $("h-table").scrollIntoView({ behavior: "smooth", block: "start" });
    const row = document.querySelector("#companies tbody tr");
    if (row) { row.classList.remove("flash"); void row.offsetWidth; row.classList.add("flash"); }
  }

  // ---------- 4. tables ----------
  function tint(td, v) {
    if (v == null || v === 0) return;
    const strength = Math.min(1, Math.abs(v) / 2) * 28 + 6; // % of the hue
    td.style.background = `color-mix(in srgb, var(--${dir(v)}) ${strength}%, transparent)`;
  }

  function renderCompanyTable() {
    const q = $("search").value.trim().toLowerCase();
    const sort = $("sort").value;
    const onlyData = $("onlyData").checked;
    const list = state.companies.filter((c) => {
      if (onlyData && !c.latest) return false;
      return !q || c.symbol.toLowerCase().includes(q) || c.name.toLowerCase().includes(q);
    });
    const keys = { fii_desc: ["fii_change", -1], fii_asc: ["fii_change", 1], dii_desc: ["dii_change", -1], dii_asc: ["dii_change", 1] };
    list.sort((a, b) => {
      if (sort === "name") return a.name.localeCompare(b.name);
      const [k, d] = keys[sort];
      if (a[k] == null && b[k] == null) return a.symbol.localeCompare(b.symbol);
      if (a[k] == null) return 1;
      if (b[k] == null) return -1;
      return (a[k] - b[k]) * d || a.symbol.localeCompare(b.symbol);
    });
    const tbody = $("companies").querySelector("tbody");
    tbody.replaceChildren();
    const shown = list.slice(0, 500);
    for (const c of shown) {
      const l = c.latest || {};
      const tr = htmlEl("tr", null, null, tbody);
      htmlEl("td", null, c.symbol, tr);
      htmlEl("td", null, c.name, tr);
      htmlEl("td", null, pct(l.fii), tr);
      tint(htmlEl("td", "chg", pp(c.fii_change), tr), c.fii_change);
      htmlEl("td", null, pct(l.dii), tr);
      tint(htmlEl("td", "chg", pp(c.dii_change), tr), c.dii_change);
      htmlEl("td", null, pct(l.promoter), tr);
      htmlEl("td", null, l.quarter || "–", tr);
    }
    if (!shown.length) {
      const td = htmlEl("td", "empty", state.companies.length ? "No companies match." : "No company data yet.", htmlEl("tr", null, null, tbody));
      td.colSpan = 8;
    }
    $("count").textContent = `Showing ${shown.length} of ${list.length} matching companies (${state.companies.length} listed).`;
  }

  function renderDailyTable(rows) {
    const tbody = $("daily").querySelector("tbody");
    tbody.replaceChildren();
    for (const r of [...rows].reverse()) {
      const tr = htmlEl("tr", null, null, tbody);
      htmlEl("td", null, r._d ? longDate(r._d) : r.date, tr);
      for (const k of ["fii", "dii"]) {
        const d = r[k] || {};
        htmlEl("td", null, moneyPlain(d.buy, 2), tr);
        htmlEl("td", null, moneyPlain(d.sell, 2), tr);
        tint(htmlEl("td", "chg", money(d.net, 2), tr), d.net && d.net / 1000);
      }
    }
    if (!rows.length) {
      const td = htmlEl("td", "empty", "No data yet.", htmlEl("tr", null, null, tbody));
      td.colSpan = 7;
    }
  }

  // ---------- render all ----------
  function renderAll() {
    renderLatest();
    renderFlows();
    const q = state.companies.find((c) => c.latest);
    $("comp-quarter").textContent = q ? `${q.latest.quarter} vs previous quarter` : "";
    renderSegments($("seg-fii"), "fii");
    renderSegments($("seg-dii"), "dii");
    renderMovers($("movers-fii"), "fii");
    renderMovers($("movers-dii"), "dii");
    renderCompanyTable();
  }

  // ---------- live refresh ----------
  async function loadJSON(path) {
    const r = await fetch(path + "?t=" + Date.now(), { cache: "no-store" });
    if (!r.ok) throw new Error(path + " " + r.status);
    return r.json();
  }
  function setStatus(ok) {
    const last = state.daily[state.daily.length - 1];
    const asOf = last && last._d ? `data as of ${longDate(last._d)}` : "no data published yet";
    const time = new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
    $("status").textContent = ok
      ? `Live · ${asOf} · checked ${time}`
      : `Could not reach the data · last checked ${time}`;
    const p = $("pulse");
    p.classList.toggle("stale", !ok);
    p.classList.remove("beat"); void p.offsetWidth; p.classList.add("beat");
  }

  async function refresh() {
    try {
      const [daily, comp] = await Promise.all([
        loadJSON("data/daily.json").catch(() => ({ rows: [] })),
        loadJSON("data/companies.json").catch(() => ({ rows: [] })),
      ]);
      const stamp = (daily.updated || "") + "|" + (comp.updated || "");
      if (stamp !== state.updated) {
        state.updated = stamp;
        state.daily = (daily.rows || []).map((r) => ({ ...r, _d: parseDate(r.date) }))
          .sort((a, b) => (a._d && b._d ? a._d - b._d : 0));
        state.companies = comp.rows || [];
        renderAll();
      }
      setStatus(true);
    } catch (e) {
      setStatus(false);
    }
  }

  // ---------- controls ----------
  document.querySelectorAll(".filters button").forEach((b) =>
    b.addEventListener("click", () => {
      document.querySelectorAll(".filters button").forEach((x) => x.classList.toggle("on", x === b));
      state.range = +b.dataset.range;
      renderFlows();
    }));
  $("search").addEventListener("input", renderCompanyTable);
  $("sort").addEventListener("change", renderCompanyTable);
  $("onlyData").addEventListener("change", renderCompanyTable);
  let resizeTimer;
  window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(renderAll, 150); });

  refresh();
  setInterval(refresh, POLL_MS);
})();
