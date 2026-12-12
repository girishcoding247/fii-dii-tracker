/* Where the live pages get their data.
   - On your own computer (localhost): straight from scripts/live_board.py, every few seconds.
   - Anywhere else (the GitHub Pages site): the latest snapshot your computer pushed to the
     repo's "live-data" branch with  python scripts/live_board.py --publish  */
(() => {
  "use strict";
  const LOCAL = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname);

  // owner/repo: from <meta name="live-repo">, else from a github.io address (owner.github.io/repo/...).
  function repo() {
    const meta = document.querySelector('meta[name="live-repo"]');
    if (meta && meta.content) return meta.content;
    const m = location.hostname.match(/^([^.]+)\.github\.io$/);
    const first = location.pathname.split("/").filter(Boolean)[0];
    return m && first ? `${m[1]}/${first}` : null;
  }

  async function getJson(url, headers) {
    const r = await fetch(url, { cache: "no-store", headers });
    if (!r.ok) throw new Error(`${r.status} from ${new URL(url).hostname}`);
    return r.json();
  }

  async function loadPublished() {
    const rp = repo();
    if (!rp) throw new Error("no-repo");
    try {
      // GitHub's API serves the newest commit at once (60 requests an hour per visitor).
      return await getJson(`https://api.github.com/repos/${rp}/contents/live.json?ref=live-data`,
        { Accept: "application/vnd.github.raw+json" });
    } catch (e) {
      // Fallback: the raw file, which GitHub may cache for up to 5 minutes.
      return getJson(`https://raw.githubusercontent.com/${rp}/live-data/live.json?t=${Date.now()}`);
    }
  }

  window.LiveSource = {
    local: LOCAL,
    // How often pages should ask: the local script is cheap; the published copy changes every few minutes.
    pollMs: (localMs) => LOCAL ? localMs : 120000,
    load: () => LOCAL ? getJson("/api/board") : loadPublished(),
    // Status words for the header. Returns { text, cls } where cls is "", "closed" or "err".
    describe(d, err) {
      if (err) {
        if (LOCAL) return { text: "Lost contact with the local script. Retrying…", cls: "err" };
        return { text: "No published data yet. On the publishing computer run:  python scripts/live_board.py --publish", cls: "err" };
      }
      const t = (s) => new Date(s * 1000).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
      if (LOCAL) return null;
      const age = Date.now() / 1000 - (d.published || 0);
      if (!d.published) return { text: "Published snapshot", cls: "closed" };
      if (age > 20 * 60) return { text: `Last update ${t(d.published)} on ${new Date(d.published * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} · publisher offline`, cls: "closed" };
      if (d.error && d.deals_error) return { text: `Updated ${t(d.published)} · NSE is not answering the publishing computer: ${d.error}`, cls: "err" };
      return { text: `Updated ${t(d.published)} · refreshes every few minutes`, cls: d.market_open ? "" : "closed" };
    },
  };
})();
