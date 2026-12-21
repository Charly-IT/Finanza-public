/* Finanza : projection du patrimoine et règles de calcul. Préfixe pj. */

const PJ_YEARS = [5, 10, 15, 20, 30, 40];
const pjNum = (v) => (v == null ? "" : String(v).replace(".", ","));
const pjK = (v) => (Math.abs(v) >= 1e6 ? `${(v / 1e6).toFixed(1).replace(".", ",")} M€` : Math.abs(v) >= 1e3 ? `${Math.round(v / 1e3)} k€` : `${Math.round(v)} €`);

/* graphique : fourchette prudent / favorable, scénario central, montant versé */
/* Le graphique est dessiné à la largeur réelle de son cadre (texte net, pas étiré), et redessiné quand elle change. */
const PJ_PENDING = new Map();
let pjSeq = 0;
function pjSvg(series, h = 240) {
  const id = ++pjSeq;
  PJ_PENDING.set(id, { series, h });
  queueMicrotask(() => {
    const d = PJ_PENDING.get(id), el = document.querySelector(`[data-pj="${id}"]`);
    PJ_PENDING.delete(id);
    if (!el) return;
    let w0 = 0;
    new ResizeObserver(() => { const w = Math.round(el.clientWidth); if (w && w !== w0) { w0 = w; el.innerHTML = pjDraw(d.series, d.h, w); } }).observe(el);
  });
  return `<div class="pj-chart" data-pj="${id}" style="height:${h}px"></div>`;
}
function pjDraw(series, h, W) {
  const H = h, L = 52, R = 10, T = 10, B = 24;
  const max = Math.max(...series.map((p) => p.high), 1), min = Math.min(0, ...series.map((p) => p.low));
  const x = (i) => L + (i / Math.max(1, series.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - min) / (max - min || 1)) * (H - T - B);
  const line = (k) => series.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[k]).toFixed(1)}`).join("");
  const band = `${line("high")}${series.slice().reverse().map((p, i) => `L${x(series.length - 1 - i).toFixed(1)},${y(p.low).toFixed(1)}`).join("")}Z`;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => min + (max - min) * f);
  const step = Math.max(1, Math.ceil(series.length / 6));
  return `<svg class="pj-svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Projection du patrimoine">
    ${ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" class="pj-grid"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${pjK(t)}</text>`).join("")}
    ${series.map((p, i) => (i % step === 0 || i === series.length - 1 ? `<text x="${x(i)}" y="${H - 6}" text-anchor="${i === series.length - 1 ? "end" : i === 0 ? "start" : "middle"}">${p.year}</text>` : "")).join("")}
    <path d="${band}" class="pj-band"/><path d="${line("invested")}" class="pj-inv"/><path d="${line("nominal")}" class="pj-main"/>
  </svg>`;
}

async function pjRender(app, r, years) {
  $("#sh-title").textContent = "Projection";
  document.title = "Projection · Finanza";
  let p;
  try { p = await api(`/projection${years ? `?years=${years}` : ""}`); } catch (e) { app.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  const e = p.end, s = p.settings;
  if (!p.accounts.length) {
    app.innerHTML = `<div class="topline"><h1>Projection</h1></div><section class="card"><div class="cd-empty">
      <p>Ajoute tes comptes et leur solde : Finanza projettera ton patrimoine sur les années à venir, avec tes versements et les rendements que tu choisis.</p>
      <a class="btn secondary small" href="#/reglages/comptes">Ajouter des comptes</a></div></section>`;
    return;
  }
  app.innerHTML = `<div class="topline"><h1>Projection</h1><span class="spacer"></span>
      <label class="pj-h">Horizon <select id="pj_y" class="bu-sel">${PJ_YEARS.map((y) => `<option value="${y}" ${y === p.years ? "selected" : ""}>${y} ans</option>`).join("")}</select></label></div>
    <div class="dash" id="pj_grid"><section class="card pj-top" data-k="pj-top" data-w="8" data-h="5">
      <div class="card-h"><h2>Patrimoine projeté</h2></div>
      <div class="pj-kpis">
        <div><small>Dans ${p.years} ans (${e.year})</small><b class="cd-big" data-pub>${cdMoney(e.nominal, { dec: 0 })}</b>
          <span class="muted small">soit ${cdMoney(e.real, { dec: 0 })} d'aujourd'hui</span></div>
        <div><small>Versé</small><b data-pub>${cdMoney(e.invested, { dec: 0 })}</b><span class="muted small">dont ${cdMoney(p.monthly_total, { dec: 0 })} / mois</span></div>
        <div><small>Gains</small><b class="${p.gains >= 0 ? "pos" : "neg"}" data-pub>${cdMoney(p.gains, { dec: 0 })}</b><span class="muted small">rendements composés</span></div>
        <div><small>Fourchette</small><b data-pub>${pjK(e.low)} – ${pjK(e.high)}</b><span class="muted small">prudent – favorable</span></div>
      </div>
      ${pjSvg(p.series)}
      <div class="bu-leg pj-leg"><span><i class="pj-l-main"></i>Scénario central</span><span><i class="pj-l-band"></i>Prudent à favorable (±2 points)</span><span><i class="pj-l-inv"></i>Montant versé</span></div>
      ${p.milestones.length ? `<p class="pj-miles">${p.milestones.map((m) => `<span>${cdMoney(m.amount, { dec: 0 })} <b>${m.year}</b></span>`).join("")}</p>` : ""}
      <p class="muted small">Inflation : ${pjNum(p.inflation.value)} % par an (${esc(p.inflation.source)}). Les rendements passés ne garantissent pas les rendements futurs.</p>
    </section>
    <section class="card pj-side" data-k="pj-accs" data-w="4" data-h="9"><div class="card-h"><h2>Tes comptes</h2></div>
      <p class="muted small bu-intro">Laisse le rendement vide pour utiliser la règle du type de compte. Pour un emprunt, le versement est la mensualité.</p>
      <ul class="list pj-accs">${p.accounts.map((a) => `<li data-id="${a.id}"><span class="t">${esc(a.name)}<small>${esc(a.type_label)} · ${cdMoney(a.debt ? -a.balance : a.balance)}</small></span>
        <label>Rendement<span class="pj-in"><input data-k="rate" inputmode="decimal" value="${a.own_rate ? pjNum(a.rate) : ""}" placeholder="${pjNum(s.rates[a.type])}"><em>% / an</em></span></label>
        <label>${a.debt ? "Mensualité" : "Versement"}<span class="pj-in"><input data-k="monthly" inputmode="decimal" value="${a.monthly ? pjNum(a.monthly) : ""}" placeholder="0"><em>€ / mois</em></span></label></li>`).join("")}</ul>
    </section>
    <section class="card" data-k="pj-rules" data-w="8" data-h="4"><div class="card-h"><h2>Règles de calcul</h2></div>
      <p class="muted small bu-intro">Rendement annuel moyen retenu pour chaque type de compte. Pour un emprunt, c'est son taux d'intérêt.</p>
      <div class="pj-rates">${p.types.map((t) => `<label>${esc(t.label)}<span class="pj-in"><input data-rate="${t.id}" inputmode="decimal" value="${pjNum(s.rates[t.id])}"><em>%</em></span></label>`).join("")}</div>
      <div class="cd-form pj-infl"><label>Inflation<select id="pj_im" class="bu-sel">
          <option value="auto" ${s.inflation.mode === "auto" ? "selected" : ""}>Officielle (Eurostat), sinon le taux choisi</option>
          <option value="manuel" ${s.inflation.mode === "manuel" ? "selected" : ""}>Taux choisi</option>
          <option value="aucune" ${s.inflation.mode === "aucune" ? "selected" : ""}>Ne pas en tenir compte</option></select></label>
        <label>Taux choisi<span class="pj-in"><input id="pj_iv" inputmode="decimal" value="${pjNum(s.inflation.value)}"><em>% / an</em></span></label></div>
    </section></div>`;
  const redraw = () => pjRender(app, r, +$("#pj_y").value);
  const save = async (body) => { try { await send("/projection", "PUT", body); redraw(); } catch (err) { toast(err.message); redraw(); } };
  $("#pj_y").addEventListener("change", () => save({ years: +$("#pj_y").value }));
  app.querySelectorAll(".pj-accs li").forEach((li) => li.querySelectorAll("input").forEach((inp) => inp.addEventListener("change", () =>
    save({ accounts: { [li.dataset.id]: { [inp.dataset.k]: inp.value } } }))));
  app.querySelectorAll("[data-rate]").forEach((inp) => inp.addEventListener("change", () => save({ rates: { [inp.dataset.rate]: inp.value } })));
  $("#pj_im").addEventListener("change", () => save({ inflation: { mode: $("#pj_im").value, value: $("#pj_iv").value } }));
  $("#pj_iv").addEventListener("change", () => save({ inflation: { mode: $("#pj_im").value === "aucune" ? "manuel" : $("#pj_im").value, value: $("#pj_iv").value } }));
}

CD_CATALOG.projection = { title: "Projection", desc: "Ton patrimoine dans quelques années, avec tes versements et tes règles de calcul.", icon: "trend", w: 6 };
CD_ORDER.push("projection");
CD_DRAW.projection = async (b) => {
  const p = await api("/projection");
  if (!p.accounts.length) { b.innerHTML = `<div class="cd-empty"><p>Ajoute tes comptes pour voir la projection.</p></div>`; return; }
  b.innerHTML = `<div class="cd-big" data-pub>${cdMoney(p.end.nominal, { dec: 0 })}</div>
    <p class="cd-sub">en ${p.end.year}, dans ${p.years} ans · ${cdMoney(p.end.real, { dec: 0 })} d'aujourd'hui</p>
    ${pjSvg(p.series, 170)}<p class="small"><a href="#/projection">Ajuster la projection</a></p>`;
};

TOOLS.projection = { title: "Projection", icon: "trend", render: (app, r) => pjRender(app, r) };
