/* Finanza : projection du patrimoine, « Et si… », dates clés, paliers et règles de calcul. Préfixe pj. */

const PJ_YEARS = [5, 10, 15, 20, 30, 40];
const pjNum = (v) => (v == null ? "" : String(v).replace(".", ","));
const pjM = (m) => ouMonth(m, { month: "long", year: "numeric" });
/* Montant court, pour l'axe et la fourchette : 54 k€ */
function pjK(v) {
  const n = v * (cdCur() !== cdBase() ? CD_VIEW.fx : 1) || 0;                 // jamais « −0 € »
  return new Intl.NumberFormat("fr-FR", { style: "currency", currency: cdCur(), currencyDisplay: "narrowSymbol", notation: "compact", minimumFractionDigits: 0, maximumFractionDigits: Math.abs(n) >= 1e6 ? 1 : 0 }).format(n).replace("-", "−");
}
/* Où en sera-t-on : « dans 20 ans », ou le mois visé */
const pjWhen = (p) => (p.years ? `Dans ${p.years} ans (${p.end.year})` : `En ${pjM(p.until).toLowerCase()}`);

const PJ_KIND = {
  salaire: { icon: "coins", t: () => "Nouveau salaire", r: (d) => `<b>${cdMoney(d.amount, { dec: 0 })}</b><small class="muted">par mois</small>` },
  coussin: { icon: "shield", t: () => "Coussin de sécurité plein", r: (d) => `<b>${cdMoney(d.amount, { dec: 0 })}</b>` },
  age: { icon: "bank", t: (d) => `${d.name} : ${d.years} ans`, r: () => `<b>Impôt réduit</b>` },
  objectif: { icon: "target", t: (d) => d.name, s: (d) => (d.reached && d.reached < d.month ? `atteint en ${pjM(d.reached).toLowerCase()}` : ""),
    r: (d) => (d.at == null ? `<b>${cdMoney(d.target, { dec: 0 })}</b>` : `<b class="${d.at >= d.target ? "pos" : ""}">${cdMoney(d.at, { dec: 0 })}</b><small class="muted">sur ${cdMoney(d.target, { dec: 0 })}</small>`) },
};

/* La courbe : scénario central, fourchette prudent / favorable, montant versé en pointillé, objectifs datés repérés */
function pjChart(box, p, height, key = "projection") {
  const c = p.curve, at = (m) => c.findIndex((x) => x.month >= m), by = {};
  (p.dates || []).forEach((d) => { const i = at(d.month); if (i > 0) (by[i] = by[i] || []).push(d); });
  fzChart(box, { points: c.map((x) => ({ t: `${x.month}-15T12:00:00`, c: x.nominal, lo: x.low, hi: x.high, w: x.invested })), key: `${key}-${p.months}`, money: true, color: "accent", candles: false, noChange: true, height,
    fmt: (v, axis) => (axis ? pjK(v) : cdMoney(v, { dec: 0 })), when: (t) => new Date(t).toLocaleDateString("fr-FR", { month: "long", year: "numeric" }),
    marks: Object.entries(by).map(([i, l]) => ({ i: +i, label: (l.find((d) => d.kind === "objectif") || {}).name || "" })),
    extra: (i, f) => [`${f(c[i].invested)} versés`, ...(by[i] || []).map((d) => esc(PJ_KIND[d.kind].t(d)))].map((x) => `<span class="fzc-x">${x}</span>`).join("") });
}

/* D'où vient l'inflation : « Inflation : 3,1 % par an (Eurostat, novembre 2026). » */
const pjInfl = (i) => (i.source === "aucune" ? "Inflation non comptée." : `Inflation : ${pjNum(i.value)} % par an (${esc(i.source)}${i.month ? `, ${new Date(i.month + "-15T12:00:00").toLocaleDateString("fr-FR", { month: "long", year: "numeric" })}` : ""}).`);

/* Les chiffres du haut, les dates et les paliers : redessinés aussi pendant un essai « Et si… » */
function pjKpis(p) {
  const e = p.end, g = p.goals.find((x) => x.month === p.until && x.at != null);
  return `<div><small>${pjWhen(p)}</small><b class="cd-big">${cdMoney(e.nominal, { dec: 0 })}</b>
      <span class="muted small">soit ${cdMoney(e.real, { dec: 0 })} d'aujourd'hui</span>
      ${g ? `<span class="small pj-g"><span translate="no">${esc(g.name)}</span> <b class="${g.at >= g.target ? "pos" : ""}">${cdMoney(g.at, { dec: 0 })}</b></span>` : ""}</div>
    <div><small>Versé</small><b>${cdMoney(e.invested, { dec: 0 })}</b><span class="muted small">dont ${cdMoney(p.monthly_total, { dec: 0 })} / mois</span></div>
    <div><small>Gains</small><b class="${p.gains >= 0 ? "pos" : "neg"}">${cdMoney(p.gains, { dec: 0 })}</b><span class="muted small">rendements composés</span></div>
    ${p.tax != null ? `<div><small>Après impôts</small><b>${cdMoney(p.after_tax, { dec: 0 })}</b><span class="muted small">${cdMoney(p.tax, { dec: 0 })} d'impôt si tout est vendu</span></div>` : ""}
    <div><small>Fourchette</small><b>${pjK(e.low)} – ${pjK(e.high)}</b><span class="muted small">prudent – favorable</span></div>`;
}
const pjDates = (p) => `<ul class="list cy-l">${p.dates.map((d) => { const k = PJ_KIND[d.kind], s = k.s ? k.s(d) : "";
  return `<li><div class="cy-a"><span class="dm-av">${shIcon(k.icon)}</span><span class="t">${d.kind === "objectif" ? `<span translate="no">${esc(k.t(d))}</span>` : esc(k.t(d))}<small>${esc(pjM(d.month))}${s ? ` · ${s}` : ""}</small></span><span class="r">${k.r(d)}</span></div></li>`; }).join("")}</ul>`;
const pjMiles = (p) => `<ul class="list">${p.milestones.map((m) => `<li><span class="t">${cdMoney(m.amount, { dec: 0 })}</span><span class="r">${esc(pjM(m.month))}</span></li>`).join("")}</ul>`;

/* « Et si… » : les montants du plan et le rendement, essayés sans rien enregistrer */
function pjTry(p, invested) {
  const s = p.plan, f = (n, l, v) => `<label>${l}<input name="${n}" data-money inputmode="decimal" value="${pjNum(v)}"></label>`;
  return `<section class="card" data-k="pj-si" data-w="4" data-h="${p.milestones.length ? 5 : 8}"><div class="card-h"><h2>Et si…</h2></div>
    <form id="pj_si" autocomplete="off"><div class="cd-form pl-g">${s.amount != null ? f("amount", "À mettre de côté par mois", s.amount) : f("net", "Paye nette", s.net) + f("living", "Budget de vie", s.living)}
      ${f("cushion", "Coussin de sécurité", s.target)}${invested ? `<label>Rendement des placements<span class="pj-in"><input name="rate" inputmode="decimal" value="${pjNum(invested.rate)}"><em>% / an</em></span></label>` : ""}</div>
      ${s.amount != null ? "" : `<h3 class="cd-h3">Salaires à venir</h3><div class="pl-rows" id="pj_raises"></div>`}
      <p class="pj-diff" id="pj_diff" hidden></p>
      <div class="actions"><button class="btn secondary" type="submit" id="pj_keep" disabled>Garder ces réglages</button><button class="btn secondary" type="button" id="pj_undo" hidden>Annuler</button></div></form></section>`;
}
function pjWireTry(p, show, redraw) {
  const form = $("#pj_si");
  if (!form) return;
  const inp = (f, v, a) => `<input data-f="${f}" value="${esc(v ?? "")}" ${a}>`;
  const raises = $("#pj_raises") ? plRows($("#pj_raises"), p.plan.raises, (v) => `${inp("from", v.from, `type="month" aria-label="À partir de"`)}${inp("net", pjNum(v.net), `data-money inputmode="decimal" placeholder="Salaire net" aria-label="Salaire net"`)}`, "Ajouter un salaire") : () => [];
  const read = () => ({ ...Object.fromEntries([...form.querySelectorAll("[name]")].map((i) => [i.name, i.value.trim()])), raises: raises().filter((r) => r.from && r.net) });
  const first = read(), str = JSON.stringify(first);
  let timer = 0, turn = 0;
  const attempt = () => { clearTimeout(timer); timer = setTimeout(async () => {
    const body = read(), same = JSON.stringify(body) === str, n = ++turn;
    $("#pj_keep").disabled = same; $("#pj_undo").hidden = same;
    let t = p;
    if (!same) { try { t = await send("/projection/et-si", "POST", body); } catch (e) { if (n === turn) toast(e.message); return; } }
    if (n !== turn || !form.isConnected) return;
    show(t);
    const d = t.end.nominal - p.end.nominal, el = $("#pj_diff");
    el.hidden = same;
    el.innerHTML = `<b class="${d >= 0 ? "pos" : "neg"}">${cdMoney(d, { dec: 0, sign: true })}</b> <span class="muted small">en ${pjM(p.until).toLowerCase()}, par rapport à ton plan</span>`;
    ouGrid($("#app"));
  }, 350); };
  form.addEventListener("input", attempt);
  form.addEventListener("click", (e) => { if (e.target.closest("[data-x]")) attempt(); });
  $("#pj_undo").addEventListener("click", redraw);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const b = read(), plan = {};
    for (const k of ["amount", "net", "living", "cushion"]) if (k in b && b[k] !== first[k]) plan[k] = b[k];
    try {
      if (JSON.stringify(b.raises) !== JSON.stringify(first.raises) || plan.net != null) {      // la paye d'aujourd'hui, si elle vient d'un salaire déjà noté, ne se perd pas
        const old = plan.net != null ? [] : (await api("/plan")).settings.raises.filter((r) => !p.plan.raises.some((x) => x.from === r.from));
        plan.raises = [...old, ...b.raises];
      }
      if (Object.keys(plan).length) await send("/plan", "PUT", plan);
      if (b.rate != null && b.rate !== first.rate) {
        const own = p.accounts.filter((a) => PJ_INVEST.includes(a.type));
        await send("/projection", "PUT", { rates: Object.fromEntries(own.map((a) => [a.type, b.rate])), accounts: Object.fromEntries(own.filter((a) => a.own_rate).map((a) => [a.id, { rate: b.rate }])) });
      }
      toast("Enregistré.");
      redraw();
    } catch (err) { toast(err.message); }
  });
}
const PJ_INVEST = ["bourse", "assurance_vie", "retraite"];

async function pjRender(app) {
  $("#sh-title").textContent = "Projection";
  document.title = "Projection · Finanza";
  let p, goals;
  try { [p, goals] = await Promise.all([api("/projection"), api("/goals"), cdProfile()]); } catch (e) { app.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  if (!app.isConnected) return;
  const s = p.settings, on = p.plan.on, today = cdToday().slice(0, 7);
  const aims = goals.filter((g) => g.date && g.date.slice(0, 7) > today).sort((a, b) => a.date.localeCompare(b.date)), dated = !p.years;
  if (!p.accounts.length) {
    app.innerHTML = `<div class="topline"><h1>Projection</h1></div><section class="card"><div class="cd-empty">
      <p>Ajoute tes comptes et leur solde : Finanza projettera ton patrimoine sur les années à venir, avec tes versements et les rendements que tu choisis.</p>
      <a class="btn secondary small" href="#/reglages/comptes">Ajouter des comptes</a></div></section>`;
    return;
  }
  const invested = p.accounts.filter((a) => PJ_INVEST.includes(a.type)).sort((a, b) => b.monthly - a.monthly || b.balance - a.balance)[0];
  const placed = p.accounts.filter((a) => a.group === "placements"), miles = `<section class="card" data-k="pj-miles" data-w="4" data-h="${on ? 3 : 8}" ${p.milestones.length ? "" : "hidden"}><div class="card-h"><h2>Paliers</h2></div><div id="pj_miles"></div></section>`;
  app.innerHTML = `<div class="topline"><h1>Projection</h1><span class="spacer"></span>
      <label class="pj-h">Horizon <select id="pj_y" class="bu-sel">${aims.map((g, i) => `<option value="${g.date.slice(0, 7)}" translate="no" ${dated && aims.findIndex((x) => x.date.slice(0, 7) === p.until) === i ? "selected" : ""}>${esc(g.name)}</option>`).join("")}
        ${dated && !aims.some((g) => g.date.slice(0, 7) === p.until) ? `<option value="${p.until}" selected>${esc(pjM(p.until))}</option>` : ""}${PJ_YEARS.concat(p.years && !PJ_YEARS.includes(p.years) ? p.years : []).sort((a, b) => a - b).map((y) => `<option value="${y}" ${y === p.years ? "selected" : ""}>${y} ans</option>`).join("")}</select></label></div>
    <div class="dash" id="pj_grid"><section class="card pj-top" data-k="pj-top" data-w="${on || p.milestones.length ? 8 : 12}" data-h="8">
      <div class="card-h"><h2>Patrimoine projeté</h2></div>
      <div class="pj-kpis" id="pj_kpis"></div><div id="pj_chart"></div>
      <div class="bu-leg pj-leg"><span><i class="pj-l-main"></i>Scénario central</span><span><i class="pj-l-band"></i>Prudent à favorable (±2 points)</span><span><i class="pj-l-inv"></i>Montant versé</span></div>
      <p class="muted small">${pjInfl(p.inflation)} Les rendements passés ne garantissent pas les rendements futurs.</p>
    </section>
    ${on ? pjTry(p, invested) : ""}
    ${miles}
    <section class="card" data-k="pj-dates" data-w="6" ${p.dates.length ? "" : "hidden"}><div class="card-h"><h2>Dates clés</h2></div><div id="pj_dates"></div></section>
    <section class="card pj-side" data-k="pj-accs" data-w="6"><div class="card-h"><h2>Tes comptes</h2></div>
      ${p.plan.known ? `<label class="rg-r pj-sw"><span class="t">Suivre le plan du mois<small>Paye, prime, salaires à venir et dépenses planifiées</small></span><input type="checkbox" role="switch" class="sw" id="pj_follow" ${on ? "checked" : ""}></label>`
        : `<p class="muted small bu-intro">La projection suivra ta paye, tes hausses de salaire et ta prime une fois notées dans <a href="#/plan/revenus">Revenus et charges</a>.</p>`}
      <ul class="list pj-accs${on && placed.length < 2 && !p.accounts.some((a) => a.debt) ? " one" : ""}"><li class="pj-h" aria-hidden="true"><span></span><span>Rendement</span>${on && placed.length > 1 ? "<span>Part à placer</span>" : on ? "" : "<span>Versement</span>"}</li>${p.accounts.filter((a) => a.id !== "~").map((a) => `<li data-id="${a.id}"><span class="t">${esc(a.name)}<small>${esc(a.type_label)} · ${cdMoney(a.debt ? -a.balance : a.balance)}${on && !a.debt && a.monthly >= 1 ? ` · ${cdMoney(a.monthly, { dec: 0 })} / mois` : ""}</small></span>
        <label>Rendement<span class="pj-in"><input data-k="rate" inputmode="decimal" value="${a.own_rate ? pjNum(a.rate) : ""}" placeholder="${pjNum(a.own_rate ? s.rates[a.type] : a.rate)}"><em>% / an</em></span></label>
        ${!on || a.debt ? `<label${a.debt ? ' class="own"' : ""}>${a.debt ? "Mensualité" : "Versement"}<span class="pj-in"><input data-k="monthly" inputmode="decimal" value="${a.monthly ? pjNum(a.monthly) : ""}" placeholder="0"><em>${esc(cdSym())} / mois</em></span></label>`
          : placed.length > 1 && a.group === "placements" ? `<label>Part à placer<span class="pj-in"><input data-k="share" inputmode="decimal" value="${a.share ? pjNum(a.share) : ""}" placeholder="${invested && a.id === invested.id && !placed.some((x) => x.share) ? 100 : 0}"><em>%</em></span></label>` : ""}</li>`).join("")}</ul>
    </section>
    <section class="card" data-k="pj-rules" data-w="${p.dates.length ? 12 : 6}"><div class="card-h"><h2>Règles de calcul</h2><span class="more">${esc(s.country.name)}</span></div>
      <p class="muted small bu-intro">Taux automatiques : épargne réglementée de ton pays, rendement réel des marchés. Écris un taux pour le remplacer ; efface-le pour revenir à l'automatique.</p>
      <div class="pj-rates">${p.types.map((t) => { const own = s.own_rates.includes(t.id), a = s.auto[t.id];
        return `<label>${esc(t.label)}<span class="pj-in"><input data-rate="${t.id}" inputmode="decimal" value="${own ? pjNum(s.rates[t.id]) : ""}" placeholder="${pjNum(a ? a.rate : s.rates[t.id])}"><em>%</em></span>
          <small class="pj-src ${own ? "" : "auto"}">${own ? "choisi" : `auto · ${esc(a ? a.source : "")}`}</small></label>`; }).join("")}</div>
      <div class="cd-form pj-infl"><label>Inflation<select id="pj_im" class="bu-sel">
          <option value="auto" ${s.inflation.mode === "auto" ? "selected" : ""}>Officielle (Eurostat), sinon le taux choisi</option>
          <option value="manuel" ${s.inflation.mode === "manuel" ? "selected" : ""}>Taux choisi</option>
          <option value="aucune" ${s.inflation.mode === "aucune" ? "selected" : ""}>Ne pas en tenir compte</option></select></label>
        <label>Taux choisi<span class="pj-in"><input id="pj_iv" inputmode="decimal" value="${pjNum(s.inflation.value)}"><em>% / an</em></span></label>
        <label>Hausse des versements<span class="pj-in"><input id="pj_up" inputmode="decimal" value="${s.growth ? pjNum(s.growth) : ""}" placeholder="0"><em>% / an</em></span></label></div>
    </section>
    <section class="card" data-k="pj-pays" data-w="12"><div class="card-h"><h2>Fiscalité</h2><a class="more" href="#/reglages">${esc(s.country.name)}</a></div>
      ${s.country.detailed || s.country.regulated.length ? `<div class="pj-two">${p.types.some((t) => (s.country.taxes || {})[t.id]) ? `<div><h3 class="cd-h3">Impôt sur les gains</h3><ul class="list pj-tax">${p.types.filter((t) => s.country.taxes[t.id]).map((t) => { const x = s.country.taxes[t.id];
        return `<li><span class="t">${esc(t.label)}<small>${esc(x.note || "")}</small></span><span class="r"><b>${x.rate == null ? "—" : `${x.from ? "dès " : ""}${pjNum(x.rate)} %`}</b></span></li>`; }).join("")}</ul></div>` : ""}<div>
      ${s.country.regulated.length ? `<h3 class="cd-h3">Épargne réglementée</h3><ul class="list pj-tax">${s.country.regulated.map((r) => `<li><span class="t">${esc(r.name)}<small>depuis le ${new Date(r.since + "T12:00:00").toLocaleDateString("fr-FR")}</small></span><span class="r"><b>${pjNum(r.rate)} %</b></span></li>`).join("")}</ul>` : ""}
      ${s.country.envelopes.length ? `<h3 class="cd-h3">Comptes avantageux</h3><ul class="list pj-tax">${s.country.envelopes.map((e) => `<li><span class="t">${esc(e.name)}<small>${esc(e.note)}</small></span></li>`).join("")}</ul>` : ""}
      ${s.country.upcoming.length ? `<h3 class="cd-h3">À venir</h3><ul class="list pj-tax">${s.country.upcoming.map((u) => `<li><span class="t">${esc(u.text)}<small>${new Date(u.date + "T12:00:00").toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}</small></span></li>`).join("")}</ul>` : ""}</div></div>
      <p class="muted small sr-foot">${esc(s.country.tax_source || "")} Règles du ${new Date(s.country.rules_version + "T12:00:00").toLocaleDateString("fr-FR")}, relues chaque jour.</p>`
      : `<div class="cd-empty"><p>La fiscalité détaillée de ce pays n'est pas encore disponible : les gains sont affichés avant impôt.</p></div>`}</section></div>`;
  const redraw = () => pjRender(app);
  const save = async (body) => { try { await send("/projection", "PUT", body); } catch (err) { toast(err.message); } redraw(); };
  const show = (x) => {
    $("#pj_kpis").innerHTML = pjKpis(x);
    pjChart($("#pj_chart"), x, () => $("#pj_chart").clientHeight);
    for (const [id, l, draw] of [["#pj_dates", x.dates, pjDates], ["#pj_miles", x.milestones, pjMiles]]) { $(id).innerHTML = draw(x); $(id).parentElement.hidden = !l.length; }
  };
  show(p);
  pjWireTry(p, show, redraw);
  $("#pj_y").addEventListener("change", () => { const v = $("#pj_y").value; save(v.includes("-") ? { until: v } : { years: +v }); });
  if ($("#pj_follow")) $("#pj_follow").addEventListener("change", (e) => save({ follow: e.target.checked }));
  $("#pj_up").addEventListener("change", () => save({ growth: $("#pj_up").value || 0 }));
  app.querySelectorAll(".pj-accs li").forEach((li) => li.querySelectorAll("input").forEach((inp) => inp.addEventListener("change", () =>
    save({ accounts: { [li.dataset.id]: { [inp.dataset.k]: inp.value } } }))));
  app.querySelectorAll("[data-rate]").forEach((inp) => inp.addEventListener("change", () => save({ rates: { [inp.dataset.rate]: inp.value } })));
  $("#pj_im").addEventListener("change", () => save({ inflation: { mode: $("#pj_im").value, value: $("#pj_iv").value } }));
  $("#pj_iv").addEventListener("change", () => save({ inflation: { mode: $("#pj_im").value === "aucune" ? "manuel" : $("#pj_im").value, value: $("#pj_iv").value } }));
  ouGrid(app);
}

CD_CATALOG.projection = { title: "Projection", desc: "Ton patrimoine dans quelques années, avec tes versements et tes règles de calcul.", icon: "trend", w: 6 };
CD_ORDER.push("projection");
CD_DRAW.projection = async (b) => {
  const p = await api("/projection");
  if (!p.accounts.length) { b.innerHTML = `<div class="cd-empty"><p>Ajoute tes comptes pour voir la projection.</p></div>`; return; }
  b.innerHTML = `<div class="cd-big">${cdMoney(p.end.nominal, { dec: 0 })}</div>
    <p class="cd-sub">${p.years ? `en ${p.end.year}, dans ${p.years} ans` : `en ${pjM(p.until).toLowerCase()}`} · ${cdMoney(p.end.real, { dec: 0 })} d'aujourd'hui</p>
    <div class="cd-chart"></div><p class="small"><a href="#/projection">Ajuster la projection</a></p>`;
  pjChart(b.querySelector(".cd-chart"), p, 170, "projection-carte");
};

TOOLS.projection = { title: "Projection", icon: "trend", render: (app) => pjRender(app) };
