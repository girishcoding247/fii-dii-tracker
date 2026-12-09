(function () {
  "use strict";

  const fmt = (n) => (n == null ? "–" : Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 }));
  const cls = (n) => (n == null ? "flat" : n > 0 ? "buy" : n < 0 ? "sell" : "flat");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const sign = (n) => (n == null ? "–" : (n > 0 ? "+" : "") + fmt(n));

  async function loadJSON(path) {
    const r = await fetch(path, { cache: "no-cache" });
    if (!r.ok) throw new Error(path + " " + r.status);
    return r.json();
  }

  // ---------- Daily table ----------
  function renderDaily(data) {
    const tbody = document.querySelector("#daily tbody");
    const rows = [...(data.rows || [])].reverse();
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty">No data yet. The daily update has not run.</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map((r) => {
      const f = r.fii || {}, d = r.dii || {};
      return `<tr>
        <td>${esc(r.date)}</td>
        <td>${fmt(f.buy)}</td><td>${fmt(f.sell)}</td>
        <td class="${cls(f.net)}">${sign(f.net)}</td>
        <td>${fmt(d.buy)}</td><td>${fmt(d.sell)}</td>
        <td class="${cls(d.net)}">${sign(d.net)}</td>
      </tr>`;
    }).join("");
  }

  // ---------- Company table ----------
  let companies = [];

  function changeCell(v) {
    return `<td class="${cls(v)}">${sign(v)}${v == null ? "" : " pp"}</td>`;
  }

  function renderCompanies() {
    const q = document.getElementById("search").value.trim().toLowerCase();
    const sort = document.getElementById("sort").value;
    const onlyData = document.getElementById("onlyData").checked;

    let list = companies.filter((c) => {
      if (onlyData && !c.latest) return false;
      if (!q) return true;
      return c.symbol.toLowerCase().includes(q) || c.name.toLowerCase().includes(q);
    });

    const key = { fii_desc: ["fii_change", -1], fii_asc: ["fii_change", 1], dii_desc: ["dii_change", -1], dii_asc: ["dii_change", 1] };
    list.sort((a, b) => {
      if (sort === "name") return a.name.localeCompare(b.name);
      const [k, dir] = key[sort];
      const av = a[k], bv = b[k];
      if (av == null && bv == null) return a.symbol.localeCompare(b.symbol);
      if (av == null) return 1;
      if (bv == null) return -1;
      return (av - bv) * dir || a.symbol.localeCompare(b.symbol);
    });

    const shown = list.slice(0, 500);
    const tbody = document.querySelector("#companies tbody");
    tbody.innerHTML = shown.map((c) => {
      const l = c.latest || {};
      return `<tr>
        <td>${esc(c.symbol)}</td>
        <td>${esc(c.name)}</td>
        <td>${l.fii == null ? "–" : fmt(l.fii) + "%"}</td>
        ${changeCell(c.fii_change)}
        <td>${l.dii == null ? "–" : fmt(l.dii) + "%"}</td>
        ${changeCell(c.dii_change)}
        <td>${esc(l.quarter || "–")}</td>
      </tr>`;
    }).join("") || '<tr><td colspan="7" class="empty">No companies match.</td></tr>';

    document.getElementById("count").textContent =
      `Showing ${shown.length} of ${list.length} matching companies (${companies.length} total).`;
  }

  async function init() {
    try {
      const [daily, comp] = await Promise.all([
        loadJSON("data/daily.json").catch(() => ({ rows: [] })),
        loadJSON("data/companies.json").catch(() => ({ rows: [] })),
      ]);
      renderDaily(daily);
      companies = comp.rows || [];
      renderCompanies();
      const when = daily.updated || comp.updated;
      document.getElementById("updated").textContent =
        when ? "Last updated: " + new Date(when).toLocaleString("en-IN") : "No data yet.";
    } catch (e) {
      document.getElementById("updated").textContent = "Could not load data: " + e.message;
    }
    ["search", "sort", "onlyData"].forEach((id) =>
      document.getElementById(id).addEventListener(id === "search" ? "input" : "change", renderCompanies));
  }

  init();
})();
