/* Finanza : plan du mois, impôts, fiches de paye, veille, marché crypto, achats réguliers. Préfixe ou.
   Finanza calcule et conseille ; il ne fait ni virement ni ordre. */

const ouMonth = (m, o = { month: "long", year: "numeric" }) => new Date(`${m}-15T12:00:00`).toLocaleDateString("fr-FR", o).replace(/^./, (c) => c.toUpperCase());
const ouDay = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
const ouIn = (n) => (n === 0 ? "aujourd'hui" : n === 1 ? "demain" : n < 0 ? "passé" : n < 60 ? `dans ${n} jours` : `dans ${Math.round(n / 30.4)} mois`);
const ouFact = (k, v, cls = "") => `<div><span>${k}</span><b class="${cls}">${v}</b></div>`;
const ouTitle = (t) => { $("#sh-title").textContent = t; document.title = `${t} · Finanza`; };
const ouErr = (el, e) => { el.innerHTML = `<div class="cd-empty"><p>${esc(e.message)}</p>${/désactivée/.test(e.message) ? `<a class="btn secondary small" href="#/reglages/sources">Voir les sources</a>` : ""}</div>`; };
const ouGrid = (app) => { if (typeof fzgApply === "function") fzgApply(app); };
const ouTxt = (s) => esc(s).replace(/§([\d.]+)§/g, (_m, v) => cdMoney(+v, { dec: 0 }));       // montants du serveur, dans la devise affichée
const ouV = (f, n) => f.querySelector(`[name=${n}]`).value;

/* Champ « titre » avec propositions : renvoie le symbole choisi dans data-sym. kind() dit s'il faut chercher parmi les cryptos */
function ouPick(input, kind = () => "") {
  const wrap = input.closest(".ou-pick"), box = document.createElement("ul");
  box.className = "an-sugg"; box.hidden = true; wrap.appendChild(box);
  let t = 0, seq = 0;
  input.addEventListener("input", () => {
    delete input.dataset.sym; clearTimeout(t);
    const v = input.value.trim();
    if (v.length < 2) { box.hidden = true; return; }
    t = setTimeout(async () => {
      const my = ++seq, k = kind();
      let r;
      try { r = await api(`/sources/search?kind=${k}&q=${encodeURIComponent(v)}`); } catch (e) { r = []; toast(e.message); }
      if (my !== seq) return;
      box.innerHTML = r.map((x) => `<li><a href="#" data-s="${esc(x.symbol)}" data-n="${esc(x.name)}">${lgIcon(k === "crypto" ? k : "stock", x.symbol, x.name)}<span class="an-sn">${esc(x.name)}</span><small>${esc(x.symbol)}</small></a></li>`).join("") || `<li class="muted small">Aucun résultat.</li>`;
      box.hidden = false;
    }, 250);
  });
  const pick = (a) => { input.value = a.dataset.n; input.dataset.sym = a.dataset.s; input.dataset.name = a.dataset.n; box.hidden = true; };
  box.addEventListener("click", (e) => {
    const a = e.target.closest("[data-s]");
    if (!a) return;
    e.preventDefault(); e.stopPropagation(); pick(a);
  });
  input.addEventListener("keydown", (e) => {                 // flèches pour choisir, Entrée pour valider, Échap pour fermer
    const l = [...box.querySelectorAll("[data-s]")], i = l.findIndex((a) => a.classList.contains("on")), way = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (box.hidden || !l.length) return;
    if (way) { const n = i < 0 ? (way > 0 ? 0 : l.length - 1) : (i + way + l.length) % l.length; l.forEach((a, k) => a.classList.toggle("on", k === n)); l[n].scrollIntoView({ block: "nearest" }); }
    else if (e.key === "Enter") pick(l[Math.max(i, 0)]);
    else if (e.key === "Escape") box.hidden = true;
    else return;
    e.preventDefault(); e.stopPropagation();
  });
  input.addEventListener("blur", () => setTimeout(() => { box.hidden = true; }, 200));
}
const ouSym = (i) => (i.dataset.sym || i.value.trim()).toUpperCase();

/* ================= Plan du mois ================= */
function ouSteps(p) {
  if (p.need.length) {
    return `<div class="cd-empty"><p>Finanza calcule ton plan dès qu'il connaît tes revenus et tes dépenses d'un mois complet. Relie ta banque ou importe un relevé ; une fiche de paye suffit pour les revenus.</p>
      <a class="btn secondary small" href="#/budget/importer">Importer un relevé</a> <a class="btn secondary small" href="#/paie">Ajouter une fiche de paye</a></div>`;
  }
  if (!p.steps.length) return `<div class="cd-empty"><p>Rien à mettre de côté ce mois-ci : tes dépenses atteignent tes revenus.</p><a class="btn secondary small" href="#/budget">Voir le budget</a></div>`;
  return `<ul class="list ou-steps">${p.steps.map((s) => `<li class="${s.done ? "ok" : ""}"><button type="button" class="ou-ck" data-st="${esc(s.id)}" data-on="${s.done ? "" : "1"}" aria-pressed="${s.done}"
      aria-label="${s.done ? "Marquer à faire" : "Marquer fait"} : ${esc(s.title)}">${shIcon("check")}</button>
    <span class="t">${s.link ? `<a href="${s.link}">${esc(s.title)}</a>` : esc(s.title)}<small>${s.auto ? "Repéré dans tes comptes" : ouTxt(s.why)}</small></span><b class="r">${cdMoney(s.amount, { dec: 0 })}</b></li>`).join("")}</ul>`;
}
function ouWireSteps(el, redraw) {
  el.querySelectorAll("[data-st]").forEach((b) => b.addEventListener("click", async () => {
    try { redraw(await send(`/plan/${encodeURIComponent(b.dataset.st)}`, "PUT", { done: !!b.dataset.on })); } catch (e) { toast(e.message); }
  }));
}
async function ouPlan(app, _r, data) {
  ouTitle("Plan du mois");
  await cdProfile();
  const p = data || await api("/plan");
  if (!app.isConnected) return;
  const pct = p.capacity ? Math.min(100, Math.round((p.done / p.capacity) * 100)) : 0, cp = p.cushion_target ? Math.min(100, Math.round((p.cushion / p.cushion_target) * 100)) : 0;
  app.innerHTML = `<div class="topline"><h1>Plan du mois</h1></div><div class="dash" id="ou_grid">
    <section class="card" data-k="ou-plan" data-w="8"><div class="card-h"><h2>${esc(ouMonth(p.month))}</h2>${p.capacity ? `<span class="more">${pct} % fait</span>` : ""}</div>
      ${p.capacity ? `<div class="ou-hero"><b class="cd-big">${cdMoney(p.capacity, { dec: 0 })}</b><span class="muted small">à mettre de côté ce mois-ci${p.amount != null ? " (montant choisi)" : ""}</span></div>
      <div class="bu-bar"><i class="${pct >= 100 ? "done" : ""}" style="width:${pct}%"></i></div>` : ""}
      ${ouSteps(p)}${p.warnings.map((w) => `<p class="muted small">${ouTxt(w)}</p>`).join("")}
      ${p.steps.length ? `<p class="muted small">Une ligne se coche seule quand le virement apparaît dans tes comptes. Finanza ne fait aucun virement.</p>` : ""}</section>
    <section class="card" data-k="ou-base" data-w="4"><div class="card-h"><h2>Calcul</h2></div>
      <div class="dm-facts">${ouFact("Revenus", cdMoney(p.income, { dec: 0 }))}${ouFact("Dépenses", cdMoney(p.spent, { dec: 0 }))}${ouFact("Capacité", cdMoney(p.auto, { dec: 0 }))}</div>
      ${p.income_source ? `<p class="muted small">Revenus : ${esc(p.income_source)}.</p>` : ""}
      <h3 class="cd-h3">Coussin de sécurité</h3>
      <div class="ou-row"><b>${cdMoney(p.cushion, { dec: 0 })}</b><span class="muted small">${p.cushion_target ? `sur ${cdMoney(p.cushion_target, { dec: 0 })}` : "sur tes livrets"}</span></div>
      <div class="bu-bar"><i class="${cp >= 100 ? "done" : ""}" style="width:${cp}%"></i></div>
      <form class="cd-form" id="ou_ps" autocomplete="off"><label>Coussin visé (mois de dépenses)<input name="m" inputmode="numeric" value="${p.cushion_months}" required></label>
        <label>Montant à placer<input name="a" data-money inputmode="decimal" value="${p.amount ?? ""}" placeholder="Automatique"></label><button class="btn secondary" type="submit">Enregistrer</button></form></section>
  </div>`;
  ouWireSteps(app, (d) => ouPlan(app, _r, d));
  $("#ou_ps").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { ouPlan(app, _r, await send("/plan", "PUT", { cushion_months: ouV(e.target, "m"), amount: ouV(e.target, "a") })); toast("Enregistré."); } catch (err) { toast(err.message); }
  });
  ouGrid(app);
}
CD_CATALOG.plan = { title: "Plan du mois", desc: "Combien mettre de côté ce mois-ci et où, coché tout seul au fil de tes virements.", icon: "check", w: 6 };
CD_DRAW.plan = async (b, _c, data) => {
  const p = data || await api("/plan");
  b.innerHTML = `${p.capacity ? `<div class="ou-row"><b class="cd-big">${cdMoney(p.capacity, { dec: 0 })}</b><span class="muted small">${cdMoney(p.done, { dec: 0 })} fait</span></div>` : ""}${ouSteps(p)}`;
  ouWireSteps(b, (d) => CD_DRAW.plan(b, _c, d));
};
TOOLS.plan = { title: "Plan du mois", icon: "check", render: ouPlan };

/* ================= Et si j'achète ? (fiche d'une action) ================= */
function ouBuy(el, a) {
  el.innerHTML = `<div class="card-h"><h2>Et si j'achète ?</h2></div>
    <form class="cd-form ou-buy" autocomplete="off"><label>Montant<input name="m" inputmode="decimal" placeholder="500" required></label>
      <label>Compte<select name="c" class="bu-sel"><option value="">Compte-titres</option></select></label><button class="btn" type="submit">Simuler</button></form><div class="ou-sim"></div>`;
  const f = el.querySelector("form"), out = el.querySelector(".ou-sim");
  api("/accounts").then((accs) => {
    const l = accs.filter((x) => x.group === "placements");
    if (l.length) f.querySelector("select").innerHTML = l.map((x) => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join("");
  }).catch(() => {});
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = f.querySelector("button"); btn.disabled = true;
    try {
      const r = await api(`/achat/${encodeURIComponent(a.ticker)}?montant=${encodeURIComponent(ouV(f, "m"))}&compte=${encodeURIComponent(ouV(f, "c"))}`);
      out.innerHTML = `<div class="dm-facts">${ouFact("Quantité", anNum(r.qty, r.qty >= 100 ? 0 : 2))}${ouFact("Frais d'achat", cdMoney(r.fees))}
          ${ouFact("Poids dans tes placements", `${anNum(r.weight, 0)} %`, r.weight > 60 ? "neg" : "")}${ouFact("Liquidités restantes", cdMoney(r.cash_after, { dec: 0 }), r.cash_after < 0 ? "neg" : "")}
          ${ouFact("Pire chute sur 10 ans", r.worst_pct == null ? "—" : `${anNum(r.worst_pct, 0)} %`, "neg")}${ouFact("Soit sur ta ligne", r.worst_loss == null ? "—" : `−${cdMoney(r.worst_loss, { dec: 0 })}`, "neg")}</div>
        ${r.warnings.length ? `<ul class="ou-warn">${r.warnings.map((w) => `<li>${shIcon("alert")}<span>${esc(w)}</span></li>`).join("")}</ul>` : `<p class="ou-fine">${shIcon("check")} Rien à signaler : cet achat reste équilibré.</p>`}
        <p class="muted small">S'il prend 10 %, il te reste ${cdMoney(r.net_if_10)} de gain${r.tax_rate ? ` après ${anNum(r.tax_rate, 1)} % d'impôt` : ""}. Une simulation, pas une prévision.</p>`;
    } catch (err) { out.innerHTML = `<p class="muted small">${esc(err.message)}</p>`; }
    btn.disabled = false;
    ouGrid($("#app"));
  });
}

/* ================= Impôts ================= */
function ouCalRow(x) {
  return `<li class="${x.done ? "ok" : ""}"><button type="button" class="ou-ck" data-k2="${esc(x.key)}" data-on="${x.done ? "" : "1"}" aria-pressed="${x.done}" aria-label="${x.done ? "Marquer à faire" : "Marquer fait"} : ${esc(x.text)}">${shIcon("check")}</button>
    <span class="t">${esc(x.text)}<small>${ouDay(x.date)}${x.estimated ? " (date estimée)" : ""}${x.note ? ` · ${esc(x.note)}` : ""}</small></span>
    <span class="r"><span class="${x.days < 0 ? "neg" : x.days <= 14 ? "mid" : "muted"} small">${ouIn(x.days)}</span>${x.custom ? `<button class="icon-btn" type="button" data-rm="${esc(x.key)}" aria-label="Supprimer">${shIcon("trash")}</button>` : ""}</span></li>`;
}
async function ouTax(app, _r, data) {
  ouTitle("Impôts");
  await cdProfile();
  const c = data || await api("/impots");
  if (!app.isConnected) return;
  app.innerHTML = `<div class="topline"><h1>Impôts</h1></div><div class="dash" id="ou_grid">
    <section class="card" data-k="ou-cal" data-w="7"><div class="card-h"><h2>Calendrier fiscal</h2><span class="more">${esc(c.country.name)}</span></div>
      ${c.items.length ? `<ul class="list ou-steps">${c.items.map(ouCalRow).join("")}</ul>` : `<p class="empty">Pas encore de calendrier pour ce pays : ajoute tes propres échéances.</p>`}
      <form class="cd-form ou-add" id="ou_ca" autocomplete="off"><label>Ajouter une échéance<input name="t" maxlength="120" placeholder="Ex. Payer la taxe d'habitation" required></label>
        <label>Date<input name="d" type="date" min="${cdToday()}" required></label><button class="btn secondary" type="submit">Ajouter</button></form>
      ${c.country.code === "FR" ? `<form class="cd-form ou-add" id="ou_dep" autocomplete="off"><label>Ton département (pour ta date limite)<input name="dep" maxlength="3" value="${esc(c.dep)}" placeholder="13"></label><button class="btn secondary" type="submit">Enregistrer</button></form>` : ""}
      <p class="muted small">Un rappel part 7 jours avant (Réglages › Alertes). Les dates suivent les règles publiées, relues chaque jour ; vérifie toujours sur le site officiel des impôts.</p></section>
    <section class="card" data-k="ou-env" data-w="5"><div class="card-h"><h2>Quelle enveloppe choisir ?</h2></div>
      <form class="cd-form ou-envf" id="ou_ev" autocomplete="off"><label>Montant de départ<span class="pj-in"><input name="a" inputmode="decimal" value="5000"><em>${esc(cdSym())}</em></span></label><label>Par mois<span class="pj-in"><input name="m" inputmode="decimal" value="200"><em>${esc(cdSym())}</em></span></label>
        <label>Durée<span class="pj-in"><input name="y" inputmode="numeric" value="10"><em>ans</em></span></label><button class="btn secondary" type="submit">Comparer</button></form><div id="ou_evr"></div></section>
    ${c.taxes ? `<section class="card" data-k="ou-tax" data-w="12"><div class="card-h"><h2>Fiscalité par placement</h2></div>
      <ul class="list pj-tax">${Object.entries(c.taxes).map(([k, t]) => `<li><span class="t">${esc(({ livret: "Livrets", epargne: "Épargne", bourse: "Bourse", assurance_vie: "Assurance vie", retraite: "Retraite", crypto: "Crypto", immobilier: "Immobilier" })[k] || k)}<small>${esc(t.note || "")}</small></span>
        <b class="r">${t.rate != null ? `${t.from ? "dès " : ""}${anNum(t.rate, t.rate % 1 ? 1 : 0)} %` : ""}</b></li>`).join("")}</ul><p class="muted small">${esc(c.source || "")}</p></section>` : ""}
  </div>`;
  const put = async (body) => { try { ouTax(app, _r, await send("/impots", "PUT", body)); } catch (e) { toast(e.message); } };
  app.querySelectorAll("[data-k2]").forEach((b) => b.addEventListener("click", () => put({ key: b.dataset.k2, done: !!b.dataset.on })));
  app.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => put({ remove: b.dataset.rm })));
  $("#ou_ca").addEventListener("submit", (e) => { e.preventDefault(); put({ add: { text: ouV(e.target, "t"), date: ouV(e.target, "d") } }); });
  if ($("#ou_dep")) $("#ou_dep").addEventListener("submit", (e) => { e.preventDefault(); put({ dep: ouV(e.target, "dep") }); });
  const cmp = async () => {
    const f = $("#ou_ev"), out = $("#ou_evr");
    try {
      const r = await api(`/impots/enveloppes?depart=${encodeURIComponent(ouV(f, "a") || 0)}&mois=${encodeURIComponent(ouV(f, "m") || 0)}&ans=${encodeURIComponent(parseInt(ouV(f, "y"), 10) || 0)}`);
      if (!r.rows.length) { out.innerHTML = `<p class="muted small">Pas encore de comparaison pour ce pays.</p>`; return; }
      const max = Math.max(...r.rows.map((x) => x.net || 0));
      out.innerHTML = `<ul class="ou-env">${r.rows.map((x) => `<li class="${x.id === r.best ? "best" : ""}"><div class="ou-row"><b>${esc(x.name)}</b>${x.id === r.best ? `<span class="pill gd-ok">Le plus avantageux</span>` : ""}<span class="spacer"></span>${x.info ? "" : `<b>${cdMoney(x.net, { dec: 0 })}</b>`}</div>
          ${x.info ? "" : `<div class="bu-bar"><i style="width:${(x.net / max) * 100}%"></i></div><small class="muted">net d'impôt, dont ${cdMoney(x.tax, { dec: 0 })} d'impôt${x.capped ? ` · plafond atteint : ${cdMoney(x.paid, { dec: 0 })} versés` : ""}</small>`}
          <small class="muted">${esc(x.note || "")}</small></li>`).join("")}</ul>
        <p class="muted small">${r.best ? `Écart avec ${esc(r.worst)} : ${cdMoney(r.saved, { dec: 0 })} à versements égaux. ` : ""}Rendement supposé : ${anNum(r.rate, 1)} % par an (${esc(r.rate_source)}), tout vendu à la fin.</p>`;
    } catch (e) { out.innerHTML = `<p class="muted small">${esc(e.message)}</p>`; }
    ouGrid(app);
  };
  $("#ou_ev").addEventListener("submit", (e) => { e.preventDefault(); cmp(); });
  cmp();
  ouGrid(app);
}
CD_CATALOG.impots = { title: "Calendrier fiscal", desc: "Les prochaines dates d'impôts de ton pays, à cocher.", icon: "cal", w: 6 };
CD_DRAW.impots = async (b, _c, data) => {
  const c = data || await api("/impots"), l = c.items.filter((x) => !x.done && x.days >= 0).slice(0, 5);
  b.innerHTML = l.length ? `<ul class="list ou-steps">${l.map(ouCalRow).join("")}</ul>` : `<p class="empty">Aucune échéance à venir.</p>`;
  b.querySelectorAll("[data-k2]").forEach((x) => x.addEventListener("click", async () => { try { CD_DRAW.impots(b, _c, await send("/impots", "PUT", { key: x.dataset.k2, done: true })); } catch (e) { toast(e.message); } }));
  b.querySelectorAll("[data-rm]").forEach((x) => x.remove());
};
TOOLS.impots = { title: "Impôts", icon: "receipt", render: ouTax };

/* ================= Fiches de paye ================= */
const ouFile = (f) => new Promise((ok, ko) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.onerror = () => ko(new Error("Fichier illisible.")); r.readAsDataURL(f); });
async function ouPay(app, _r, data) {
  ouTitle("Paie");
  await cdProfile();
  const s = data || await api("/paie"), l = s.last;
  if (!app.isConnected) return;
  app.innerHTML = `<div class="topline"><h1>Paie</h1><span class="spacer"></span><label class="btn bk-file">${shIcon("up")}<span>Ajouter une fiche de paye</span><input type="file" id="ou_pf" accept=".pdf,application/pdf" multiple hidden></label></div>
    <div id="ou_pform"></div><div class="dash" id="ou_grid">
    <section class="card" data-k="ou-net" data-w="12"><div class="card-h"><h2>Salaire net</h2>${l ? `<span class="more">${esc(ouMonth(l.month))}</span>` : ""}</div>
      ${l ? `<div class="ou-hero"><b class="cd-big">${cdMoney(l.paid)}</b>${s.change_1y != null ? `<span class="${s.change_1y >= 0 ? "pos" : "neg"} small">${anPct(s.change_1y)} sur un an</span>` : ""}</div>
        ${s.series.length > 1 ? `<div id="ou_pc"></div>` : ""}<div class="dm-facts">${ouFact("Brut", cdMoney(l.gross || null))}${ouFact("Impôt retenu", cdMoney(l.tax || null))}${ouFact("Net sur brut", l.gross ? `${anNum((l.paid / l.gross) * 100, 0)} %` : "—")}</div>`
        : `<div class="cd-empty"><p>Ajoute une fiche de paye en PDF : Finanza y lit le brut, l'impôt retenu et le net versé. Le fichier est lu sur ce PC et n'est pas gardé.</p><button class="btn secondary small" type="button" id="ou_man">Saisir à la main</button></div>`}</section>
    <section class="card" data-k="ou-auto" data-w="12"><ul class="rg-l">${rgLink("imports", "inbox", [s.watch.on ? "Activés" : "Désactivés"])}</ul></section>
    ${s.years.length ? `<section class="card" data-k="ou-years" data-w="12"><div class="card-h"><h2>Par année</h2></div><div class="ou-tw"><table class="ou-tab"><thead><tr><th>Année</th><th>Mois</th><th>Brut</th><th>Impôt retenu</th><th>Net versé</th></tr></thead>
      <tbody>${s.years.map((y) => `<tr><td>${y.year}</td><td>${y.months}</td><td>${cdMoney(y.gross || null, { dec: 0 })}</td><td>${cdMoney(y.tax || null, { dec: 0 })}</td><td><b>${cdMoney(y.paid, { dec: 0 })}</b></td></tr>`).join("")}</tbody></table></div></section>
    <section class="card" data-k="ou-slips" data-w="12"><div class="card-h"><h2>Fiches</h2><span class="more">${s.slips.length}</span></div><ul class="list">${s.slips.map((x) => `<li><span class="t">${esc(ouMonth(x.month))}<small>${x.employer ? `${esc(x.employer)} · ` : ""}${x.gross ? `brut ${cdMoney(x.gross)}` : "brut non noté"}${x.auto ? " · lue toute seule" : ""}</small></span>
      <span class="r"><b>${cdMoney(x.paid)}</b><button class="icon-btn" type="button" data-e="${x.id}" aria-label="Modifier">${shIcon("receipt")}</button><button class="icon-btn" type="button" data-d="${x.id}" aria-label="Supprimer">${shIcon("trash")}</button></span></li>`).join("")}</ul>
      <div class="actions"><button class="btn secondary small" type="button" id="ou_man">Saisir à la main</button></div></section>` : ""}</div>`;
  if (s.series.length > 1) fzChart($("#ou_pc"), { points: s.series.map((p) => ({ t: `${p.month}-15T12:00:00`, c: p.paid })), key: "paie", money: true, color: "accent", candles: false, height: 190, fmt: (v) => cdMoney(v, { dec: 0 }) });
  const form = (v, id) => new Promise((done) => {
    const box = $("#ou_pform");
    box.innerHTML = `<section class="card ou-pf"><div class="card-h"><h2>${id ? "Modifier la fiche" : v.paid ? "Vérifie les montants" : "Nouvelle fiche de paye"}</h2></div>
      ${v.doubt ? `<p class="mid small">Les montants lus semblent incohérents : corrige-les avant d'enregistrer.</p>` : ""}
      <form class="cd-form ou-pff" autocomplete="off"><label>Mois<input name="month" type="month" value="${esc(v.month || "")}" max="${cdToday().slice(0, 7)}" required ${id ? "disabled" : ""}></label>
        ${[["gross", "Brut"], ["net", "Net avant impôt"], ["tax", "Impôt retenu"], ["paid", "Net versé"]].map(([k, t]) => `<label>${t}<input name="${k}" inputmode="decimal" value="${v[k] ?? ""}" ${k === "paid" ? "required" : `placeholder="Facultatif"`}></label>`).join("")}
        <label>Employeur<input name="employer" maxlength="40" value="${esc(v.employer || "")}" placeholder="Facultatif"></label><button class="btn" type="submit">Enregistrer</button></form>
        <div class="actions"><button class="btn secondary small" type="button" data-x>Annuler</button></div></section>`;
    box.scrollIntoView({ block: "nearest" });
    const end = (d) => { box.innerHTML = ""; done(d); };
    box.querySelector("[data-x]").addEventListener("click", () => end(null));
    box.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const b = {};
      for (const k of ["month", "gross", "net", "tax", "paid", "employer"]) b[k] = ouV(e.target, k);
      try { end(await send(id ? `/paie/${id}` : "/paie", id ? "PUT" : "POST", b)); toast("Fiche enregistrée."); } catch (err) { toast(err.message); }
    });
  });
  $("#ou_pf").addEventListener("change", async (e) => {
    let last = null;
    for (const f of [...e.target.files]) {
      let v;
      try { v = await send("/paie/lire", "POST", { data: await ouFile(f) }); } catch (err) { toast(`${f.name} : ${err.message}`); if (!/main/.test(err.message)) continue; v = {}; }
      last = (await form(v)) || last;
    }
    if (last) ouPay(app, _r, last);
  });
  app.querySelectorAll("#ou_man").forEach((b) => b.addEventListener("click", async () => { const d = await form({}); if (d) ouPay(app, _r, d); }));
  app.querySelectorAll("[data-e]").forEach((b) => b.addEventListener("click", async () => { const d = await form(s.slips.find((x) => x.id === b.dataset.e), b.dataset.e); if (d) ouPay(app, _r, d); }));
  app.querySelectorAll("[data-d]").forEach((b) => bkConfirm(b, "Supprimer ?", async () => ouPay(app, _r, await api(`/paie/${b.dataset.d}`, { method: "DELETE" }))));
  ouGrid(app);
}
CD_CATALOG.paie = { title: "Salaire net", desc: "Ton dernier salaire et son évolution, d'après tes fiches de paye.", icon: "brief", w: 4 };
CD_DRAW.paie = async (b) => {
  const s = await api("/paie");
  if (!s.last) { b.innerHTML = `<div class="cd-empty"><p>Ajoute une fiche de paye pour suivre ton salaire.</p><a class="btn secondary small" href="#/paie">Ajouter une fiche de paye</a></div>`; return; }
  b.innerHTML = `<div class="cd-big">${cdMoney(s.last.paid)}</div><p class="cd-sub">${esc(ouMonth(s.last.month))}${s.change_1y != null ? ` · <span class="${s.change_1y >= 0 ? "pos" : "neg"}">${anPct(s.change_1y)}</span> sur un an` : ""}</p>${s.series.length > 2 ? anSpark(s.series.map((x) => x.paid), true) : ""}`;
};
/* Réglages › Imports automatiques : le dossier où arrivent les fiches de paye */
function ouPayWatch(box, w) {
  box.innerHTML = `<div class="card-h"><h2>Fiches de paye</h2></div>
    <p class="muted small">Les fiches de paye en PDF qui arrivent dans le dossier s'ajoutent toutes seules. Rien n'est gardé des autres fichiers.</p>
    <ul class="rg-l"><li>${rgSwitch('id="ou_pw"', "Ajouter les nouvelles fiches", w.on)}</li></ul>
    ${rgMore("Dossier", `<form class="rg-f" id="ou_pd"><label>Emplacement<input name="f" value="${esc(w.folder)}" spellcheck="false" required></label><button class="btn secondary" type="submit">Enregistrer</button></form>`, esc(rgDir(w.folder)))}`;
  const save = async (body) => ouPayWatch(box, (await send("/paie/dossier", "PUT", body)).watch);
  rgSave($("#ou_pw"), (on) => save({ on }));
  $("#ou_pd").addEventListener("submit", async (e) => { e.preventDefault(); try { await save({ folder: ouV(e.target, "f") }); toast("Enregistré."); } catch (err) { toast(err.message); } });
}
TOOLS.paie = { title: "Paie", icon: "brief", render: ouPay };

/* ================= Veille ================= */
const ouAgo = (t) => { const h = Math.round((Date.now() / 1000 - t) / 3600); return h < 1 ? "à l'instant" : h < 24 ? `il y a ${h} h` : `il y a ${Math.round(h / 24)} j`; };
const ouNews = (l) => `<ul class="list ou-news">${l.map((x) => `<li><a href="${esc(x.link)}" target="_blank" rel="noopener noreferrer"><span class="t"><span translate="no">${esc(x.title)}</span><small>${esc(x.source)} · ${ouAgo(x.at)}</small></span>
    ${x.company ? `<span class="chip">${esc(x.company)}</span>` : ""}${x.tone ? `<span class="ou-dot ${x.tone}" title="${x.tone === "good" ? "Titre plutôt positif" : "Titre plutôt négatif"}"></span>` : ""}</a></li>`).join("")}</ul>`;
async function ouWatch(app) {
  ouTitle("Veille");
  app.innerHTML = `<div class="topline"><h1>Veille</h1></div><p class="loading">Chargement…</p>`;
  let v;
  try { v = await api("/veille"); } catch (e) { app.innerHTML = `<div class="topline"><h1>Veille</h1></div><section class="card" id="ou_e"></section>`; ouErr($("#ou_e"), e); return; }
  if (!app.isConnected) return;
  const mine = v.items.filter((x) => x.ticker), eco = v.items.filter((x) => !x.ticker);
  app.innerHTML = `<div class="topline"><h1>Veille</h1></div><div class="dash" id="ou_grid">
    <section class="card" data-k="ou-brief" data-w="12"><div class="card-h"><h2>L'essentiel du jour</h2>${v.brief ? `<span class="more">${new Date(v.brief.at).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>` : ""}</div>
      <p id="ou_bt" ${v.brief ? 'translate="no"' : 'class="muted"'}>${v.brief ? esc(v.brief.text) : v.ai ? "Le résumé du jour se prépare tout seul chaque matin." : "L'IA locale peut résumer les titres du jour, sur ce PC et sans rien envoyer."}</p>
      <div class="actions">${v.ai ? `<button class="btn secondary small" type="button" id="ou_br">${shIcon("sync")}${v.brief ? "Refaire le résumé" : "Résumer maintenant"}</button>` : `<a class="btn secondary small" href="#/reglages/ia">Installer l'IA locale</a>`}</div>
      ${v.brief ? `<p class="muted small">Rédigé par l'IA de ce PC à partir de ${v.brief.count} titres, sans lire les articles : vérifie à la source.</p>` : ""}</section>
    <section class="card" data-k="ou-mine" data-w="6"><div class="card-h"><h2>Tes sociétés</h2><span class="more">${v.companies.length}</span></div>
      ${mine.length ? ouNews(mine) : `<div class="cd-empty"><p>${v.companies.length ? "Rien de neuf cette semaine sur tes sociétés." : "Suis une action dans Analyse, ou ajoute tes lignes à un compte : leurs actualités arrivent ici."}</p>${v.companies.length ? "" : `<a class="btn secondary small" href="#/analyse">Chercher une action</a>`}</div>`}</section>
    <section class="card" data-k="ou-eco" data-w="6"><div class="card-h"><h2>Économie</h2></div>${eco.length ? ouNews(eco) : `<p class="empty">Aucun titre pour l'instant.</p>`}</section></div>`;
  const b = $("#ou_br");
  if (b) b.addEventListener("click", async () => {
    b.disabled = true; $("#ou_bt").textContent = "L'IA de ce PC lit les titres… (jusqu'à une minute)";
    try { await send("/veille/resume", "POST"); ouWatch(app); } catch (e) { toast(e.message); ouWatch(app); }
  });
  ouGrid(app);
}
CD_CATALOG.veille = { title: "Veille", desc: "Les derniers titres sur tes sociétés et l'économie.", icon: "news", w: 6 };
CD_DRAW.veille = async (b) => { const v = await api("/veille"); b.innerHTML = `${v.brief ? `<p class="small" translate="no">${esc(v.brief.text)}</p>` : ""}${ouNews([...v.items.filter((x) => x.ticker).slice(0, 3), ...v.items.filter((x) => !x.ticker).slice(0, 3)])}<p class="small"><a href="#/veille">Toute la veille</a></p>`; };
TOOLS.veille = { title: "Veille", icon: "news", render: ouWatch };

/* ================= Marché crypto (facultatif) ================= */
async function ouCrypto(app) {
  ouTitle("Marché crypto");
  await cdProfile();
  app.innerHTML = `<div class="topline"><h1>Marché crypto</h1></div><p class="loading">Chargement…</p>`;
  let m, f = null;
  try { m = await api("/data/crypto-marche"); } catch (e) { app.innerHTML = `<div class="topline"><h1>Marché crypto</h1></div><section class="card" id="ou_e"></section>`; ouErr($("#ou_e"), e); return; }
  try { f = await api("/data/sentiment"); } catch { /* source facultative */ }
  if (!app.isConnected) return;
  const fv = f && (f.value ?? (f.last || {}).value), fl = f && (f.label || (f.last || {}).label), ch = (v) => `<td class="${v == null || anZero(v, 1) ? "" : v >= 0 ? "pos" : "neg"}">${anPct(v, 1)}</td>`;
  app.innerHTML = `<div class="topline"><h1>Marché crypto</h1></div><div class="dash" id="ou_grid" data-pub>
    <section class="card" data-k="ou-cg" data-w="12"><div class="dm-facts">${ouFact("Valeur totale", m.cap ? cdMoney(m.cap / 1e9, { dec: 0 }).replace(/([€$£]|[A-Z]{3})/, "Md$1") : "—")}${ouFact("Sur 24 h", anPct(m.change), m.change >= 0 ? "pos" : "neg")}
      ${ouFact("Part du bitcoin", m.btc_share != null ? `${anNum(m.btc_share, 0)} %` : "—")}${ouFact("Part d'ethereum", m.eth_share != null ? `${anNum(m.eth_share, 0)} %` : "—")}${fv != null ? ouFact("Sentiment", `${fv} · ${esc(fl || "")}`) : ""}</div></section>
    </div><section class="card ou-big" data-pub><div class="card-h"><h2>Les 50 premières</h2><span class="spacer"></span><input id="ou_cq" type="search" placeholder="Filtrer" aria-label="Filtrer les cryptos"></div>
      <div class="ou-tw"><table class="ou-tab ou-coins"><thead><tr><th>Crypto</th><th>Cours</th><th>24 h</th><th>7 j</th><th>30 j</th><th>Sous son record</th><th>7 jours</th></tr></thead><tbody>${m.coins.map((c) => `<tr data-n="${esc(`${c.name} ${c.symbol}`.toLowerCase())}">
        <td><span class="ou-coin">${lgIcon("crypto", c.id, c.name)}<span><b>${esc(c.name)}</b><small>${esc(c.symbol)}</small></span></span></td><td>${cdMoney(c.price, c.price < 1 ? { dec: cdPxDec(c.price) } : {})}</td>${ch(c.d1)}${ch(c.d7)}${ch(c.d30)}<td>${anPct(c.ath, 0)}</td><td class="ou-sp">${c.spark.length > 2 ? anSpark(c.spark, c.d7 >= 0) : ""}</td></tr>`).join("")}</tbody></table></div>
      <p class="muted small">Source : CoinGecko.</p></section>`;
  $("#ou_cq").addEventListener("input", (e) => { const q = e.target.value.trim().toLowerCase(); app.querySelectorAll(".ou-coins tbody tr").forEach((r) => { r.hidden = !!q && !r.dataset.n.includes(q); }); });
  ouGrid(app);
}
TOOLS.crypto = { title: "Marché crypto", icon: "coin", optional: true, desc: "Cours des 50 premières cryptos, sentiment et parts de marché.", render: ouCrypto };

/* ================= Achats réguliers (facultatif) ================= */
async function ouDca(app, _r, data) {
  ouTitle("Achats réguliers");
  await cdProfile();
  let L, accs;
  try { [L, accs] = await Promise.all([data || api("/dca"), api("/accounts")]); } catch (e) { app.innerHTML = `<div class="topline"><h1>Achats réguliers</h1></div><section class="card" id="ou_e"></section>`; ouErr($("#ou_e"), e); return; }
  if (!app.isConnected) return;
  const inv = accs.filter((a) => a.group === "placements"), px = (v, c) => anPx(v, c);
  app.innerHTML = `<div class="topline"><h1>Achats réguliers</h1></div><div class="dash" id="ou_grid">
    ${L.map((p) => `<section class="card" data-k="dca-${p.id}" data-w="6" data-id="${p.id}"><div class="card-h">${lgIcon("stock", p.ticker, p.name)}<h2>${esc(p.name)}</h2>${p.on ? "" : `<span class="pill gd-sk">En pause</span>`}</div>
      <p class="muted small">${px(p.amount, p.currency)} ${esc(p.every_label)}${p.account_name ? ` · ${esc(p.account_name)}` : ""}${p.next ? ` · prochain le ${ouDay(p.next)}` : ""}</p>
      <div class="dm-facts">${ouFact("Investi", px(p.invested, p.currency))}${ouFact("Valeur", px(p.value, p.currency))}${ouFact("Gain", p.gain == null ? "—" : `${px(p.gain, p.currency)}<small>${anPct(p.gain_pct)}</small>`, p.gain >= 0 ? "pos" : "neg")}${ouFact("Prix moyen", px(p.avg, p.currency))}</div>
      <details class="an-flows"><summary>${p.count} achat${p.count > 1 ? "s" : ""}</summary><ul class="an-fl">${p.buys.map((b) => `<li><span>${ouDay(b.d)} · ${px(b.px, p.currency)}</span><b>${px(b.amount, p.currency)}</b><button class="icon-btn sm" type="button" data-sk="${b.d}" title="Achat non fait" aria-label="Retirer l'achat du ${ouDay(b.d)}">${shIcon("trash")}</button></li>`).join("")}</ul></details>
      <div class="actions"><button class="btn secondary small" type="button" data-pause="${p.on ? "" : "1"}">${p.on ? "Mettre en pause" : "Reprendre"}</button><button class="btn secondary small" type="button" data-del>Supprimer</button></div></section>`).join("")}
    <section class="card" data-k="dca-new" data-w="6"><div class="card-h"><h2>Nouveau plan</h2></div>
      <form class="cd-form ou-df" id="ou_dn" autocomplete="off"><label class="ou-pick">Titre ou crypto<input name="s" placeholder="CW8.PA, Bitcoin EUR…" required></label><label>Montant<input name="a" inputmode="decimal" placeholder="100" required></label>
        <label>Fréquence<select name="e" class="bu-sel"><option value="mois">Chaque mois</option><option value="semaine">Chaque semaine</option></select></label><label>Premier achat<input name="d" type="date" value="${cdToday()}" required></label>
        <label>Compte<select name="c" class="bu-sel"><option value="">Aucun</option>${inv.map((a) => `<option value="${esc(a.id)}">${esc(a.name)}</option>`).join("")}</select></label><button class="btn" type="submit">Ajouter</button></form>
      <p class="muted small">Règle l'ordre automatique chez ton courtier ou ta plateforme. Ici, chaque échéance se note toute seule au cours du jour, avec un rappel la veille.</p></section>
    <section class="card" data-k="dca-sim" data-w="6"><div class="card-h"><h2>Et si j'avais commencé avant ?</h2></div>
      <form class="cd-form ou-df" id="ou_ds" autocomplete="off"><label class="ou-pick">Titre ou crypto<input name="s" placeholder="CW8.PA, Bitcoin EUR…" required></label><label>Montant par mois<input name="a" inputmode="decimal" value="100" required></label>
        <label>Durée<select name="y" class="bu-sel">${[1, 3, 5, 10, 15, 20].map((y) => `<option value="${y}" ${y === 5 ? "selected" : ""}>${y} an${y > 1 ? "s" : ""}</option>`).join("")}</select></label><button class="btn secondary" type="submit">Simuler</button></form><div id="ou_dr"></div></section></div>`;
  const redraw = (d) => ouDca(app, _r, d);
  app.querySelectorAll("[data-id]").forEach((c) => {
    const id = c.dataset.id;
    c.querySelectorAll("[data-sk]").forEach((b) => b.addEventListener("click", async () => { try { redraw(await send(`/dca/${id}`, "PUT", { skip: b.dataset.sk })); } catch (e) { toast(e.message); } }));
    c.querySelector("[data-pause]").addEventListener("click", async (e) => { try { redraw(await send(`/dca/${id}`, "PUT", { on: !!e.currentTarget.dataset.pause })); } catch (err) { toast(err.message); } });
    bkConfirm(c.querySelector("[data-del]"), "Supprimer ?", async () => redraw(await api(`/dca/${id}`, { method: "DELETE" })));
  });
  app.querySelectorAll(".ou-pick input").forEach((i) => ouPick(i));
  $("#ou_dn").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target, s = f.querySelector("[name=s]");
    try { redraw(await send("/dca", "POST", { ticker: ouSym(s), name: s.dataset.name || "", amount: ouV(f, "a"), every: ouV(f, "e"), start: ouV(f, "d"), account: ouV(f, "c") })); toast("Plan ajouté."); } catch (err) { toast(err.message); }
  });
  $("#ou_ds").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target, out = $("#ou_dr"), s = f.querySelector("[name=s]");
    try {
      const r = await api(`/dca/simuler?ticker=${encodeURIComponent(ouSym(s))}&montant=${encodeURIComponent(ouV(f, "a"))}&ans=${ouV(f, "y")}`);
      out.innerHTML = `<div class="dm-facts">${ouFact("Versé", px(r.paid, r.currency))}${ouFact("Valeur", px(r.value, r.currency), r.value >= r.paid ? "pos" : "neg")}${ouFact("Par an", anPct(r.year_pct))}${ouFact("En une seule fois", px(r.lump, r.currency))}</div><div id="ou_dc"></div>
        <p class="muted small">Sur ${anNum(r.years, 1)} ans, au pire moment la valeur était à ${anPct(r.worst_pct, 0)} des versements. Le passé ne garantit pas l'avenir.</p>`;
      fzChart($("#ou_dc"), { points: r.series.map((p) => ({ t: `${p.date}T12:00:00`, c: p.value })), key: "dca-sim", money: false, color: "accent", candles: false, height: 180, fmt: (v) => px(v, r.currency) });
    } catch (err) { out.innerHTML = `<p class="muted small">${esc(err.message)}</p>`; }
    ouGrid(app);
  });
  ouGrid(app);
}
CD_CATALOG.dca = { title: "Achats réguliers", desc: "Tes plans d'achat, leur prix moyen et leur gain.", icon: "sync", w: 6 };
CD_DRAW.dca = async (b) => {
  const L = await api("/dca");
  b.innerHTML = L.length ? `<ul class="list">${L.map((p) => `<li><span class="t">${esc(p.name)}<small>${anPx(p.amount, p.currency)} ${esc(p.every_label)}</small></span><span class="r"><b>${anPx(p.value, p.currency)}</b><small class="${p.gain >= 0 ? "pos" : "neg"}">${anPct(p.gain_pct)}</small></span></li>`).join("")}</ul>`
    : `<div class="cd-empty"><p>Programme un achat régulier pour suivre son prix moyen.</p><a class="btn secondary small" href="#/dca">Créer un plan</a></div>`;
};
TOOLS.dca = { title: "Achats réguliers", icon: "sync", optional: true, desc: "Suivi d'un montant investi chaque mois ou chaque semaine, et simulateur.", render: ouDca };
CD_ORDER.push("plan", "impots", "paie", "veille", "dca");

/* ================= Réglages › IA locale ================= */
const OU_JOB = { download: "Téléchargement d'Ollama", verify: "Vérification de la signature", setup: "Installation", model: "Téléchargement du modèle" };
function ouAiBox(s) {
  const j = s.job, run = !!OU_JOB[j.state];
  return `${run ? `<p>${OU_JOB[j.state]}${j.pct != null ? ` : ${j.pct} %` : "…"}</p><div class="bu-bar"><i style="width:${j.pct ?? 100}%"></i></div><p class="muted small">Tu peux continuer à te servir de Finanza.</p>`
    : s.ready ? `<p class="ou-fine">${shIcon("check")} Prête : modèle ${esc(s.model)}.</p>`
      : `${j.state === "error" ? `<p class="neg small">${esc(j.error)}</p>` : ""}${s.installable || s.running ? `<button class="btn" type="button" data-ia-go>${shIcon("download")}<span>${s.running ? `Télécharger le modèle (${anNum(s.size_gb, 1)} Go)` : "Installer l'IA locale"}</span></button>
        ${s.running ? "" : `<p class="muted small">Environ ${anNum(2 + s.size_gb, 0)} Go à télécharger et 12 Go libres. Finanza vérifie la signature du programme et choisit le modèle adapté à ce PC (${s.memory_gb} Go de mémoire).</p>`}`
        : `<p class="muted small">Installe <a href="https://ollama.com/download" target="_blank" rel="noopener">Ollama</a>, puis reviens ici.</p>`}`}`;
}
function ouAiWire(el, redraw) {
  const b = el.querySelector("[data-ia-go]");
  if (b) b.addEventListener("click", async () => { b.disabled = true; try { await send("/ia/installer", "POST"); redraw(); } catch (e) { toast(e.message); b.disabled = false; } });
}
async function setAI(pane) {
  let s;
  try { s = await api("/ia"); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  pane.innerHTML = `<section class="card" id="ou_ia"><p>Une petite IA gratuite qui tourne sur ce PC. Elle classe les opérations que tes règles ne reconnaissent pas et résume la veille chaque matin. Tes données ne partent nulle part.</p>
      <div data-st>${ouAiBox(s)}</div>
      ${s.ready ? `<ul class="rg-l rg-sep"><li>${rgSwitch('id="ou_ion"', "Travailler en arrière-plan", s.enabled)}</li></ul>
        <div class="actions"><button class="btn secondary small" type="button" id="ou_ic">Classer les opérations maintenant</button></div>` : ""}
      ${s.ready || s.running ? rgMore("Changer de modèle", `<label class="ou-sel">Modèle utilisé<select id="ou_im">${s.choices.map((m) => `<option value="${m}" ${m === (s.model || s.recommended) ? "selected" : ""}>${m}${m === s.recommended ? " (conseillé pour ce PC)" : ""}</option>`).join("")}</select></label>
        <p class="muted small">Un modèle plus gros comprend mieux mais demande plus de mémoire. Il se télécharge s'il manque.</p>`) : ""}</section>`;
  ouAiWire(pane, () => setAI(pane));
  if ($("#ou_ion")) rgSave($("#ou_ion"), (on) => send("/ia", "PUT", { enabled: on }));
  if ($("#ou_ic")) $("#ou_ic").addEventListener("click", async (e) => {
    const b = e.currentTarget; b.disabled = true; b.textContent = "Classement en cours…";
    try { const r = await send("/ia/classer", "POST"); toast(r.done ? `${r.done} opération${r.done > 1 ? "s" : ""} classée${r.done > 1 ? "s" : ""}.` : "Rien de plus à classer."); } catch (err) { toast(err.message); }
    setAI(pane);
  });
  if ($("#ou_im")) $("#ou_im").addEventListener("change", async (e) => { try { await send("/ia", "PUT", { model: e.target.value }); await send("/ia/installer", "POST"); setAI(pane); } catch (err) { toast(err.message); } });
  if (OU_JOB[s.job.state]) setTimeout(() => { if (pane.isConnected && $("#ou_ia")) setAI(pane); }, 2000);
}

/* ================= Réglages › Téléphone et autres PC ================= */
async function setDevices(pane) {
  let s;
  try { s = await api("/synchro"); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  const https = location.protocol === "https:", port = location.port || 8780;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Téléphone et tablette</h2>${https ? `<span class="pill gd-ok">Adresse sécurisée</span>` : ""}</div>
      ${https ? `<p>Tu utilises déjà l'adresse sécurisée <b>${esc(location.host)}</b>. Ajoute Finanza à l'écran d'accueil (Partager › Sur l'écran d'accueil), puis active ses notifications dans <a href="#/reglages/alertes">Alertes</a>.</p>`
        : `<p>Le téléphone affiche le Finanza de ce PC, qui doit rester allumé.</p>
          <ol class="rg-steps"><li><b>Installe Tailscale sur ce PC et sur ton téléphone</b><p>C'est gratuit. Utilise le même compte sur les deux.</p>
              <a class="btn secondary small" href="https://tailscale.com/download" target="_blank" rel="noopener">Ouvrir Tailscale</a></li>
            <li><b>Lance cette commande dans un terminal du PC</b><span class="rg-copy"><code>tailscale serve --bg ${esc(port)}</code><button class="btn secondary small" type="button" id="ou_cp">Copier</button></span></li>
            <li><b>Ouvre sur le téléphone l'adresse en .ts.net qui s'affiche</b><p>Ajoute-la à l'écran d'accueil. Seuls tes appareils peuvent l'ouvrir, et ton code reste demandé.</p></li></ol>`}</section>
    <section class="card" id="ou_sy"><div class="card-h"><h2>Autres PC</h2>${s.on || s.compte ? `<span class="pill ${s.error ? "gd-sk" : "gd-ok"}">${s.error ? "À vérifier" : "Synchronisé"}</span>` : ""}</div>
      ${s.on ? `${s.error ? `<p class="neg small">${esc(s.error)}</p>` : ""}
          <ul class="rg-l"><li><div class="rg-r">${shIcon("pc")}<span class="t"><span translate="no">${esc(s.device)}</span></span><span class="rg-v">Ce PC</span></div></li>${s.peers.map((p) => `<li><div class="rg-r">${shIcon("pc")}<span class="t"><span translate="no">${esc(p.name)}</span><small>Vu le ${new Date(p.at * 1000).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}</small></span></div></li>`).join("")}</ul>
          <p class="muted small">Dossier : <code>${esc(s.folder)}</code><br>${s.at ? `Dernier passage : ${new Date(s.at * 1000).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}. ` : ""}Finanza synchronise toutes les 2 minutes.</p>
          <div class="actions"><button class="btn secondary small" type="button" id="ou_sn">${shIcon("sync")}Synchroniser maintenant</button><button class="btn secondary small" type="button" id="ou_so">Arrêter</button></div>`
        : s.compte ? `<ul class="rg-l"><li><a class="rg-r" href="#/reglages/moncompte">${shIcon("user")}<span class="t">Par ton compte Finanza</span>${shIcon("next")}</a></li></ul>`
        : `${state.comptes ? `<p>Connecte-toi au même compte Finanza sur chaque PC : tes données et tes réglages y reviennent, sans rien reconnecter.</p>
          <div class="actions"><a class="btn secondary small" href="#/reglages/moncompte">Mon compte</a></div>` : `<p>Garde les mêmes données sur plusieurs PC, sans compte ni serveur.</p>`}
          ${rgMore(state.comptes ? "Sans compte, par un dossier partagé" : "Synchroniser un autre PC", `<p class="muted small">Choisis un dossier déjà partagé entre tes PC (Syncthing, Google Drive, Dropbox, réseau…) et la même phrase secrète partout. Le fichier déposé est chiffré : le service de partage ne peut pas le lire.</p>
          <form class="rg-f" id="ou_sf" autocomplete="off"><label class="wide">Dossier partagé<input name="f" placeholder="C:\\Users\\…\\Partage" spellcheck="false" required></label>
            <label class="wide">Phrase secrète (12 caractères au moins)<input name="p" type="password" minlength="12" autocomplete="new-password" required></label><button class="btn" type="submit">Activer</button></form><div id="ou_sm"></div>
          <p class="muted small">Garde cette phrase : sans elle, le fichier est illisible. Le code, les clés de banque et de plateformes ne sont jamais copiés.</p>`)}`}</section>`;
  const cp = $("#ou_cp");
  if (cp) cp.addEventListener("click", async () => { try { await navigator.clipboard.writeText(`tailscale serve --bg ${port}`); toast("Copié."); } catch { toast("Copie impossible : sélectionne le texte."); } });
  if (s.on) {
    $("#ou_sn").addEventListener("click", async () => { try { const r = await send("/synchro/maintenant", "POST"); toast(r.error || (r.taken ? `${r.taken} élément${r.taken > 1 ? "s" : ""} repris.` : "Tout est à jour.")); state.pages = []; state.profile = null; setDevices(pane); } catch (e) { toast(e.message); } });
    bkConfirm($("#ou_so"), "Arrêter la synchronisation ?", async () => { await api("/synchro", { method: "DELETE" }); toast("Synchronisation arrêtée. Tes données restent sur ce PC."); setDevices(pane); });
    return;
  }
  if (s.compte) return;
  const f = $("#ou_sf"), go = async (mode) => {
    try { await send("/synchro", "POST", { folder: ouV(f, "f"), phrase: ouV(f, "p"), mode }); toast("Synchronisation activée."); location.hash = "#/reglages/appareils"; location.reload(); } catch (e) { toast(e.message); }
  };
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const l = await send("/synchro/dossier", "POST", { folder: ouV(f, "f") });
      if (!l.existing) { go("reprendre"); return; }
      $("#ou_sm").innerHTML = `<p><b>Ce dossier contient déjà les données d'un autre PC.</b> Que faire de celles d'ici ? Une sauvegarde est faite avant.</p>
        <div class="actions"><button class="btn" type="button" data-m="reprendre">Remplacer par celles de l'autre PC</button><button class="btn secondary" type="button" data-m="fusionner">Réunir les deux</button></div>`;
      $("#ou_sm").querySelectorAll("[data-m]").forEach((b) => b.addEventListener("click", () => go(b.dataset.m)));
    } catch (err) { toast(err.message); }
  });
}

/* ================= Réglages › Alertes : téléphone ================= */
async function ouPhone(box) {
  let m;
  try { m = await api("/mobile"); } catch { box.remove(); return; }
  const can = "serviceWorker" in navigator && "PushManager" in window && location.protocol === "https:";
  box.innerHTML = `${m.devices.length ? `<ul class="rg-l">${m.devices.map((d) => `<li><div class="rg-r">${shIcon("device")}<span class="t"><span translate="no">${esc(d.name)}</span><small>Ajouté le ${new Date(d.at * 1000).toLocaleDateString("fr-FR")}</small></span><button class="icon-btn" type="button" data-f="${d.id}" aria-label="Retirer">${shIcon("trash")}</button></div></li>`).join("")}</ul>` : ""}
    ${can ? `<button class="btn secondary small" type="button" id="ou_ps2">Activer sur cet appareil</button>` : `<p class="muted small">Ouvre Finanza depuis ton téléphone à son adresse sécurisée (<a href="#/reglages/appareils">Téléphone et autres PC</a>), puis reviens ici pour l'activer.</p>`}
    <ul class="rg-l rg-sep"><li>${rgSwitch('id="ou_nt"', "Passer par l'app ntfy", !!m.ntfy, "Sans adresse sécurisée ni compte. Les messages passent par le serveur ntfy.sh, montants masqués.")}</li>
      ${m.ntfy ? `<li>${rgSwitch('id="ou_nh"', "Masquer les montants", m.hide)}</li>` : ""}</ul>
    ${m.ntfy ? `<p class="small">Dans l'app gratuite <a href="https://ntfy.sh" target="_blank" rel="noopener">ntfy</a>, abonne-toi au canal <code>${esc(m.ntfy)}</code></p>` : ""}
    ${m.ntfy || m.devices.length ? `<div class="actions"><button class="btn secondary small" type="button" id="ou_pt">Envoyer un essai</button></div>` : ""}`;
  const save = async (b) => { try { await send("/mobile", "PUT", b); ouPhone(box); } catch (e) { toast(e.message); } };
  $("#ou_nt", box).addEventListener("change", (e) => save({ ntfy: e.target.checked }));
  if ($("#ou_nh", box)) $("#ou_nh", box).addEventListener("change", (e) => save({ hide: e.target.checked }));
  if ($("#ou_pt", box)) $("#ou_pt", box).addEventListener("click", async () => { try { const r = await send("/mobile/essai", "POST"); toast(r.sent ? "Notification envoyée." : "L'envoi a échoué."); } catch (e) { toast(e.message); } });
  box.querySelectorAll("[data-f]").forEach((b) => b.addEventListener("click", async () => { try { await api(`/mobile/${b.dataset.f}`, { method: "DELETE" }); ouPhone(box); } catch (e) { toast(e.message); } }));
  const p = $("#ou_ps2", box);
  if (p) p.addEventListener("click", async () => {
    try {
      if (await Notification.requestPermission() !== "granted") throw new Error("Notifications refusées : autorise-les dans les réglages du téléphone.");
      const reg = await navigator.serviceWorker.ready;
      const old = await reg.pushManager.getSubscription();
      if (old) await old.unsubscribe();
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: lkBuf(m.public) });
      await send("/mobile", "POST", { subscription: sub.toJSON() });
      toast("Notifications activées sur cet appareil."); ouPhone(box);
    } catch (e) { toast(e.message || "Activation impossible."); }
  });
}

/* ================= Réglages › Pages et menu : les outils ================= */
const ouShown = (k) => (state.tools || {})[k] ?? !TOOLS[k].optional;
function ouTools(pane) {
  pane.insertAdjacentHTML("beforeend", `<section class="card"><div class="card-h"><h2>Outils du menu</h2></div><ul class="rg-l">${Object.entries(TOOLS).map(([k, t]) =>
    `<li>${rgSwitch(`data-tool="${k}"`, esc(t.title), ouShown(k), esc(t.desc || "")).replace(`<span class="t">`, `${shIcon(t.icon)}<span class="t">`)}</li>`).join("")}</ul></section>`);
  pane.querySelectorAll("[data-tool]").forEach((c) => rgSave(c, async (on) => { state.tools = await send("/outils", "PUT", { [c.dataset.tool]: on }); shBuild(); shHighlight("settings"); }));
}

/* ================= Mise en route › Automatisations ================= */
const OU_GD = {
  async draw(p) {
    const [pay, u, ia] = await Promise.all([api("/paie"), api("/update").catch(() => ({ auto: true })), api("/ia")]);
    p.innerHTML = `<p class="gd-lead">Finanza travaille seul : soldes, classement, plan du mois, rappels d'impôts et sauvegardes sont déjà automatiques. Choisis le reste.</p>
      <ul class="gd-checks ou-auto"><li><span><b><label for="oa_p">Lire mes fiches de paye</label></b><small title="${esc(pay.watch.folder)}">Dès qu'un PDF arrive dans le dossier ${esc(rgDir(pay.watch.folder))}. Les autres fichiers sont ignorés.</small></span><input type="checkbox" role="switch" class="sw" id="oa_p" checked></li>
        <li><span><b><label for="oa_u">Installer les mises à jour</label></b><small>En arrière-plan, quand tu n'utilises pas Finanza.</small></span><input type="checkbox" role="switch" class="sw" id="oa_u" ${u.auto !== false ? "checked" : ""}></li>
        <li><span><b><label for="oa_i">IA locale</label></b><small>${ia.ready ? "Déjà installée." : `Classe tes opérations et résume l'actualité, sur ce PC. Environ ${anNum(2 + ia.size_gb, 0)} Go à télécharger, en arrière-plan.`}</small></span><input type="checkbox" role="switch" class="sw" id="oa_i" ${ia.ready ? "checked disabled" : ""}></li></ul>`;
  },
  async save(p) {
    await send("/paie/dossier", "PUT", { on: p.querySelector("#oa_p").checked });
    await send("/update", "PUT", { auto: p.querySelector("#oa_u").checked });
    const i = p.querySelector("#oa_i");
    if (i.checked && !i.disabled) { await send("/ia/installer", "POST"); toast("L'IA locale s'installe en arrière-plan."); }
  },
};
