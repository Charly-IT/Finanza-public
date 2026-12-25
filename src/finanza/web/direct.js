/* Finanza : cours en direct. Tant qu'une page affiche des cours, elle demande au serveur les derniers prix reçus ; lui seul lit le flux public. Préfixe lv.
   Un élément suivi porte data-lv (code) et data-f, ce qu'il affiche : px cours, cx cours d'une crypto, nb valeur d'un indice, day variation du jour,
   pct1 et pct2 variation depuis un départ, sum valeur d'une ligne. data-b : cours au moment de l'affichage. data-v : devise, pourcentage ou montant de départ. */

const LV = { t: 0, due: 0, day: {}, chart: null };
const LV_COINS = ["EUR", "USD", "GBP", "CAD", "JPY"];
const lvCoin = (sym) => (sym && LV_COINS.includes(cdBase()) ? `${String(sym).toUpperCase()}-${cdBase()}` : "");
const lvAt = (code, f, b, v = "") => (code && b > 0 && v !== null ? ` data-lv="${esc(code)}" data-f="${f}" data-b="${b}" data-v="${esc(v)}"` : "");
const lvFrom = (p, b, v) => ((1 + v / 100) * p / b - 1) * 100;
const LV_SHOW = {
  px: (p, b, v) => [anPx(p, v)], cx: (p) => [cyPx(p)], nb: (p, b, v) => [`${srNum(p)} ${v}`], sum: (p, b, v) => [cdMoney(v * p / b)],
  day: (p, b, v, x) => [anPct(x.c, 2), x.c], pct1: (p, b, v) => [anPct(lvFrom(p, b, v), 1), lvFrom(p, b, v)], pct2: (p, b, v) => [anPct(lvFrom(p, b, v), 2), lvFrom(p, b, v)],
};
const lvCoinCode = (code) => /-(EUR|USD|GBP|CAD|JPY)$/.test(code);

function lvDraw(q) {
  const hid = document.body.classList.contains("fz-hide");
  document.querySelectorAll("#app [data-lv]").forEach((el) => {
    const code = el.dataset.lv, x = q[code], b = +el.dataset.b, day = LV.day[code];
    if (!x || x.p == null || (hid && !el.closest("[data-pub]")) || (day && day.at > x.t)) return;
    if (lvCoinCode(code) && Math.abs(x.p / b - 1) > 0.1) return;                       // deux cryptos portent parfois le même sigle : le cours les départage
    const f = el.dataset.f, v = el.dataset.v, [text, n] = LV_SHOW[f](x.p, b, ["px", "nb"].includes(f) ? v : +v, x);
    if (n !== undefined) { if (n == null) return; el.classList.toggle("pos", n >= 0.005); el.classList.toggle("neg", n <= -0.005); }
    if (f === "sum") el.dataset.p = v * (x.p / b - 1);
    if (el.textContent === text) return;
    el.textContent = text;
    if (f === "px" || f === "cx") {
      const up = x.p >= +(el.dataset.p || b);
      el.classList.remove("lv-up", "lv-dn"); void el.offsetWidth; el.classList.add(up ? "lv-up" : "lv-dn");
      el.dataset.p = x.p;
    }
  });
  const tot = hid ? null : document.querySelector("#app [data-lvt]");                 // total d'un portefeuille : il suit ses lignes
  if (tot) tot.textContent = cdMoney([...document.querySelectorAll('#app [data-f="sum"]')].reduce((s, el) => s + (+el.dataset.p || 0), +tot.dataset.lvt));
  document.querySelectorAll("#app [data-lvs]").forEach((el) => lvSay(el, q[el.dataset.lvs]));
  const c = LV.chart, x = c && q[c.code];
  if (!c || !c.box.isConnected) { LV.chart = null; return; }
  if (c.redo && c.span && Date.now() - c.at > 300000) { c.at = Date.now(); c.redo(); return; }          // restée longtemps ouverte : les séances manquantes sont relues
  if (x && x.p != null) lvPoint(c, x);
}
/* Le dernier point du graphique suit le cours ; un nouveau point s'ouvre à chaque pas (5 minutes, un jour) */
function lvPoint(c, x) {
  const pts = c.d.points, last = pts[pts.length - 1], at = x.t * 1000, was = +new Date(last.t);
  if (at < was - 60000 || (lvCoinCode(c.code) && Math.abs(x.p / last.c - 1) > 0.1)) return;
  if (c.span ? at - was >= c.span : c.daily && new Date(last.t).toDateString() !== new Date(at).toDateString()) pts.push({ t: at, o: last.c, h: Math.max(last.c, x.p), l: Math.min(last.c, x.p), c: x.p });
  else { if (last.c === x.p && c.d.live === x.live) return; last.c = x.p; if (last.h != null) { last.h = Math.max(last.h, x.p); last.l = Math.min(last.l, x.p); } }
  c.d.live = x.live;
  fzChart(c.box, c.d);
}
/* span : pas d'un point en millisecondes pendant une séance ; daily : un point par jour ; sinon seul le dernier point bouge */
function lvChart(box, code, d, { span = 0, daily = false, redo = null } = {}) {
  LV.chart = code ? { box, code, d, span, daily, redo, at: Date.now() } : null;
  fzChart(box, d);
  lvSoon();
}
/* « En direct », « Différé de 15 min » ou l'heure de la dernière cotation, avec le cours dans la devise de l'utilisateur */
function lvSay(el, x) {
  const d = LV.day[el.dataset.lvs] || {}, live = x && x.live, p = live ? x.p : d.price, late = live ? x.late : 0;
  const say = live ? (late < 180 ? `<span class="lv-on">En direct</span>` : `<span>Différé de ${Math.max(5, Math.round(late / 300) * 5)} min</span>`)
    : d.at ? `<span>${d.live ? "Dernier cours" : "Clôture"}</span><span>${new Date(d.at * 1000).toLocaleString("fr-FR", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>` : "";
  const html = `${d.fx && p ? `<span>≈ ${anPx(p * d.fx, d.home)}</span>` : ""}${say}`;
  if (el.dataset.h !== html) { el.dataset.h = html; el.innerHTML = html; }
}

async function lvPoll() {
  clearTimeout(LV.t);
  let wait = 3;
  const codes = [...new Set([...document.querySelectorAll("#app [data-lv], #app [data-lvs]")].map((e) => e.dataset.lv || e.dataset.lvs))].slice(0, 60);
  if (codes.length && document.visibilityState === "visible" && !document.getElementById("lock")) {
    try { const r = await api(`/direct?s=${encodeURIComponent(codes.join(","))}`, { bg: true }); lvDraw(r.q); wait = r.next; } catch { wait = 30; }
  }
  lvPlan(wait * 1000);
}
function lvPlan(ms) { clearTimeout(LV.t); LV.due = Date.now() + ms; LV.t = setTimeout(lvPoll, ms); }
/* Une page vient d'afficher des cours : on les demande tout de suite */
function lvSoon() { if (LV.due - Date.now() > 400 || LV.due < Date.now()) lvPlan(400); }
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") lvSoon(); });
window.addEventListener("hashchange", () => { LV.chart = null; });
lvPlan(3000);
