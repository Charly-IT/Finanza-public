/* Finanza : plan du mois. La paye et où elle va, les prochaines payes, les dépenses planifiées, les revenus et les charges. Préfixe pl.
   Finanza calcule et conseille ; il ne fait ni virement ni ordre. */

const PL_TABS = [["mois", "Ce mois-ci"], ["suite", "Prochaines payes"], ["planifiees", "Dépenses planifiées"], ["revenus", "Revenus et charges"]];
const PL_SPLIT = { charges: "Charges fixes", quotidien: "Quotidien", plaisir: "Plaisir", paye: "Déjà payé", planifiees: "Dépenses planifiées", coussin: "Coussin de sécurité",
  dettes: "Emprunts", objectifs: "Objectifs", placements: "Placements", reste: "À placer" };
const plDay = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", ...(new Date(`${d}T12:00:00`) - new Date() < 26e9 ? {} : { year: "numeric" }) });       // l'année, seulement au-delà de dix mois
const plName = (p) => (p.pay.known ? `Paye du ${plDay(p.pay.date)}` : ouMonth(p.month));
const plNum = (v) => (v == null ? "" : String(v).replace(".", ","));
const plCheck = (x, name = x.title) => `<button type="button" class="ou-ck" data-st="${esc(x.id)}" data-on="${x.done ? "" : "1"}" aria-pressed="${x.done}" aria-label="${x.done ? "Marquer à faire" : "Marquer fait"} : ${esc(name)}">${shIcon("check")}</button>`;

async function plRender(app, r) {
  const tab = PL_TABS.some(([k]) => k === r.tab) ? r.tab : "mois";
  ouTitle("Plan du mois");
  await cdProfile();
  if (!app.isConnected) return;
  app.innerHTML = `<div class="topline"><h1>Plan du mois</h1><span class="spacer"></span>${tab === "planifiees" ? `<button class="btn" type="button" id="pl_new">${shIcon("plus")}<span>Ajouter une dépense</span></button>` : ""}</div>
    <nav class="seg" role="tablist">${PL_TABS.map(([k, l]) => `<a href="#/plan${k === "mois" ? "" : `/${k}`}" role="tab" aria-selected="${k === tab}">${l}</a>`).join("")}</nav>
    <div id="pl_pane" class="set-pane"></div>`;
  return ({ suite: plNext, planifiees: plPlanned, revenus: plSettings }[tab] || plMonth)($("#pl_pane"));
}

/* ================= Ce mois-ci ================= */
function plSteps(p) {
  if (p.need.length) {
    return `<div class="cd-empty"><p>Finanza calcule ton plan dès qu'il connaît tes revenus et tes dépenses d'un mois complet. Relie ta banque ou importe un relevé ; une fiche de paye suffit pour les revenus.</p>
      <a class="btn secondary small" href="#/budget/importer">Importer un relevé</a> <a class="btn secondary small" href="#/plan/revenus">Saisir mes montants</a></div>`;
  }
  if (!p.steps.length) return `<div class="cd-empty"><p>Rien à mettre de côté ce mois-ci : tes dépenses atteignent tes revenus.</p><a class="btn secondary small" href="#/budget">Voir le budget</a></div>`;
  return `<ul class="list ou-steps">${p.steps.map((s) => `<li class="${s.done ? "ok" : ""}">${plCheck(s)}
    <span class="t">${s.link ? `<a href="${s.link}">${esc(s.title)}</a>` : esc(s.title)}<small>${s.auto ? "Repéré dans tes comptes" : ouTxt(s.why)}</small></span><b class="r">${cdMoney(s.amount, { dec: 0 })}</b></li>`).join("")}</ul>`;
}
const plDue = (p) => (p.due.length ? `<h3 class="cd-h3">À payer</h3><ul class="list ou-steps">${p.due.map((x) => `<li class="${x.done ? "ok" : ""}">${plCheck(x)}
    <span class="t"><a href="#/plan/planifiees">${esc(x.title)}</a><small>${esc(plDay(x.date))} · ${x.auto ? "repéré dans tes comptes" : x.missing ? `il manque ${cdMoney(x.missing)}` : "déjà de côté"}</small></span><b class="r">${cdMoney(x.amount, { dec: 0 })}</b></li>`).join("")}</ul>` : "");
/* Coche ou décoche une ligne ; redraw reçoit le plan recalculé */
function plWire(el, redraw) {
  el.querySelectorAll("[data-st]").forEach((b) => b.addEventListener("click", async () => {
    try { redraw(await send(`/plan/${encodeURIComponent(b.dataset.st)}`, "PUT", { done: !!b.dataset.on })); } catch (e) { toast(e.message); }
  }));
}
/* Les achats du mois demandent des cours : ils arrivent après le reste */
async function plOrders(box, p, title = true) {
  if (!box || !p.steps.some((s) => s.link === "#/analyse/plan")) return;
  let d;
  try { d = await api("/plan/achats"); } catch { return; }
  if (!box.isConnected || (!d.orders.length && !d.note)) return;
  box.innerHTML = `${title ? `<h3 class="cd-h3">Achats du mois</h3>` : ""}${(d.moves || []).length ? `<p class="muted small">À virer : ${d.moves.map((m) => `${esc(m.name)} ${cdMoney(m.amount)}`).join(" · ")}</p>` : ""}
    <ul class="list ou-steps">${d.orders.map((o) => `<li class="${o.done ? "ok" : ""}">${plCheck(o, o.name)}
    <span class="t pl-o">${lgIcon("stock", o.ticker, o.name)}<span><a href="#/analyse/plan">${esc(o.name)}</a><small>${o.auto ? "Achat repéré dans tes comptes" : `${anNum(o.qty, o.qty % 1 ? 4 : 0)} × · ${esc(o.where)}`}</small></span></span><b class="r">${cdMoney(o.amount)}</b></li>`).join("")}</ul>
    ${d.orders.length ? "" : `<p class="muted small">${esc(d.note)}</p>`}`;
  plWire(box, () => plOrders(box, p, title));
  ouGrid(box.closest("main") || document);
}
const plMix = (p) => {
  const tot = p.split.reduce((s, x) => s + x.amount, 0);
  if (!tot) return "";
  return `<div class="cd-stack" aria-hidden="true">${p.split.map((x) => `<i class="pl-c-${x.id}" style="width:${(x.amount / tot) * 100}%"></i>`).join("")}</div>
    <ul class="cd-rep">${p.split.map((x) => `<li><span class="cd-sw pl-c-${x.id}"></span><span class="t">${PL_SPLIT[x.id]}</span><span class="p">${Math.round((x.amount / tot) * 100)} %</span><b>${cdMoney(x.amount, { dec: 0 })}</b></li>`).join("")}</ul>`;
};
function plFun(f, full) {
  const pct = f.budget ? Math.max(0, Math.round((f.left / f.budget) * 100)) : 0, over = f.left < 0;
  return `<div class="pl-funs${full ? " full" : ""}"><div class="dm-ring ${over ? "pl-over" : ""}">${dmRing(over ? 100 : pct)}<span>${over ? (f.budget ? Math.round((f.spent / f.budget) * 100) : 100) : pct} %</span>
      <div><small class="muted">${over ? "Dépassé de" : "Il reste"}</small><b>${cdMoney(Math.abs(f.left), { dec: 0 })}</b><small class="muted">${over ? `sur ${cdMoney(f.budget, { dec: 0 })}` : `${cdMoney(f.per_day)} par jour pendant ${f.days} jour${f.days > 1 ? "s" : ""}`}</small></div></div>
    ${full && f.items.length ? `<ul class="list pl-fun">${f.items.slice(0, 4).map((x) => `<li><span class="t"><span translate="no">${esc(x.name)}</span><small>${esc(plDay(x.date))}</small></span><span class="r">${buSigned(x.amount)}</span></li>`).join("")}</ul>` : ""}</div>`;
}
async function plMonth(pane, data) {
  const p = data || await api("/plan"), y = p.pay;
  if (!pane.isConnected) return;
  const pct = p.capacity ? Math.min(100, Math.round((p.done / p.capacity) * 100)) : 0, cp = p.cushion_target ? Math.min(100, Math.round((p.cushion / p.cushion_target) * 100)) : 0;
  pane.innerHTML = `<div class="dash" id="ou_grid">
    <section class="card" data-k="ou-plan" data-w="8"><div class="card-h"><h2>${esc(plName(p))}</h2>${p.capacity ? `<span class="more">${y.arrived || pct ? `${pct} % fait` : ouIn(y.days)}</span>` : ""}</div>
      ${p.capacity ? `<div class="pl-top"><div class="ou-hero"><b class="cd-big">${cdMoney(p.capacity, { dec: 0 })}</b><span class="muted small">à mettre de côté</span></div>
        ${y.keep ? `<div class="ou-hero"><b class="cd-big pl-2">${cdMoney(y.keep, { dec: 0 })}</b><span class="muted small">à garder pour vivre</span></div>` : ""}</div>
      <div class="bu-bar"><i class="${pct >= 100 ? "done" : ""}" style="width:${pct}%"></i></div>` : ""}
      ${plSteps(p)}<div id="pl_buy"></div>${plDue(p)}${p.warnings.map((w) => `<p class="muted small">${ouTxt(w)}</p>`).join("")}</section>
    ${p.split.length ? `<section class="card" data-k="pl-mix" data-w="4"><div class="card-h"><h2>Répartition</h2><a class="more" href="#/plan/revenus">Modifier</a></div>
      <div class="ou-row"><b>${cdMoney(y.net + y.bonus, { dec: 0 })}</b><span class="muted small">${y.bonus ? `dont prime ${cdMoney(y.bonus, { dec: 0 })}` : p.settings.net == null && p.income_source ? esc(p.income_source) : "de paye"}</span></div>${plMix(p)}</section>` : ""}
    ${p.fun ? `<section class="card" data-k="pl-fun" data-w="${p.cushion_target ? 8 : 12}"><div class="card-h"><h2 translate="no">${esc(p.fun.name)}</h2><a class="more" href="#/budget">Budget</a></div>${plFun(p.fun, true)}</section>` : ""}
    ${p.cushion_target ? `<section class="card" data-k="pl-coussin" data-w="${p.fun ? 4 : 12}"><div class="card-h"><h2>Coussin de sécurité</h2></div>
      <div class="ou-row"><b class="cd-big">${cdMoney(p.cushion, { dec: 0 })}</b><span class="muted small">sur ${cdMoney(p.cushion_target, { dec: 0 })}</span></div>
      <div class="bu-bar"><i class="${cp >= 100 ? "done" : ""}" style="width:${cp}%"></i></div>
      ${cp < 100 && p.full ? `<p class="muted small">Plein en ${esc(ouMonth(p.full).toLowerCase())}.</p>` : ""}${p.reserve ? `<p class="muted small">En plus, ${cdMoney(p.reserve, { dec: 0 })} attendent tes dépenses planifiées.</p>` : ""}</section>` : ""}</div>`;
  plWire(pane, (d) => plMonth(pane, d));
  ouGrid(pane);
  plOrders($("#pl_buy"), p);
}

/* ================= Prochaines payes ================= */
async function plNext(pane) {
  const p = await api("/plan"), l = p.ahead, sum = (f) => l.reduce((s, x) => s + f(x), 0);
  if (!pane.isConnected) return;
  if (!l.length) { pane.innerHTML = `<section class="card">${p.amount != null ? `<p class="empty">Le montant à placer est fixé à ${cdMoney(p.amount)} par mois.</p>` : plSteps(p)}</section>`; return; }
  const m0 = (v) => cdMoney(v, { dec: 0 });
  pane.innerHTML = `<div class="dash" id="ou_grid"><section class="card" data-k="pl-suite" data-w="12"><div class="card-h"><h2>Les douze prochaines payes</h2></div>
    <div class="dm-facts">${ouFact("À mettre de côté", m0(sum((x) => x.planned + x.cushion + x.rest)))}${ouFact("Vers les placements", m0(sum((x) => x.rest)))}${ouFact("Coussin plein", p.cushion >= p.cushion_target ? "Oui" : p.full ? esc(ouMonth(p.full, { month: "short", year: "numeric" })) : "Plus tard")}</div>
    <div class="ou-tw"><table class="ou-tab pl-tab"><thead><tr><th>Mois</th><th>Paye</th><th>À garder</th><th>Livrets</th><th>Placements</th></tr></thead><tbody>${l.map((x) => `<tr class="${x.month === p.full && p.cushion < p.cushion_target ? "on" : ""}">
      <td>${esc(ouMonth(x.month, { month: "short", year: "numeric" }))}</td><td>${m0(x.pay)}${x.bonus ? `<small class="pos">prime</small>` : ""}</td><td class="${x.tight ? "mid" : ""}">${m0(x.keep)}</td><td>${x.planned + x.cushion ? m0(x.planned + x.cushion) : "—"}</td><td><b>${x.rest ? m0(x.rest) : "—"}</b></td></tr>`).join("")}</tbody></table></div></section></div>`;
  ouGrid(pane);
}

/* ================= Dépenses planifiées ================= */
const plWhen = (o) => `${esc(plDay(o.date))}${o.days <= 300 ? ` · ${ouIn(o.days)}` : ""}${o.yearly ? " · chaque année" : ""}`;
const plForm = (o) => `<form class="cd-form pl-f" autocomplete="off"><label class="pl-w">Nom<input name="name" maxlength="40" value="${esc(o.name || "")}" placeholder="Ex. Anniversaire, vacances, assurance" required></label>
    <label>Montant<input name="amount" data-money inputmode="decimal" value="${plNum(o.amount)}" required></label><label>Date<input name="date" type="date" value="${esc(o.date || "")}" required></label>
    <label>Déjà de côté<input name="saved" data-money inputmode="decimal" value="${plNum(o.saved)}" placeholder="0"></label>
    <label class="bo-ck pl-w"><input type="checkbox" name="yearly" ${o.yearly ? "checked" : ""}>Revient chaque année</label><button class="btn" type="submit">${o.id ? "Enregistrer" : "Ajouter"}</button></form>`;
const plBody = (f) => ({ name: ouV(f, "name"), amount: ouV(f, "amount"), date: ouV(f, "date"), saved: ouV(f, "saved"), yearly: f.querySelector("[name=yearly]").checked });
async function plPlanned(pane, data) {
  const d = data || await api("/prevues"), again = (x) => plPlanned(pane, x);
  if (!pane.isConnected) return;
  const first = d.items[0];
  pane.innerHTML = `<div id="pl_add"></div><div class="dash" id="ou_grid"><section class="card" data-k="pl-prevues" data-w="12"><div class="card-h"><h2>À venir</h2>${first ? `<span class="more">${d.items.length}</span>` : ""}</div>
      ${first ? `<div class="dm-facts">${ouFact("De côté", `${cdMoney(d.saved, { dec: 0 })} <span>sur ${cdMoney(d.total, { dec: 0 })}</span>`)}${ouFact(`Paye du ${plDay(d.next)}`, cdMoney(d.part, { dec: 0, sign: true }))}${ouFact("Prochaine dépense", `${esc(plDay(first.date))}`)}</div>
        <ul class="list pl-l" style="--n:${Math.ceil(d.items.length / 2)}">${d.items.map((o, i) => `<li data-id="${o.id}"${i === Math.ceil(d.items.length / 2) ? ' class="c2"' : ""}><button type="button" class="pl-r" aria-expanded="false"><span class="dm-av">${shIcon(o.icon)}</span>
        <span class="t">${esc(o.name)}<small>${plWhen(o)}</small><span class="bu-bar"><i class="${o.pct >= 100 ? "done" : ""}" style="width:${o.pct}%"></i></span></span>
        <span class="r"><b>${cdMoney(Math.min(o.saved, o.amount), { dec: 0 })}</b><small>sur ${cdMoney(o.amount, { dec: 0 })}</small></span></button><div class="pl-e" hidden></div></li>`).join("")}</ul>`
        : `<div class="cd-empty"><p>Anniversaire, vacances, assurance : note la dépense et sa date. Chaque paye met de côté ce qu'il faut, et la dépense annuelle repart toute seule.</p></div>`}</section></div>`;
  const plus = $("#pl_new");
  plus.onclick = () => {
    const box = $("#pl_add");
    if (box.firstChild) { box.innerHTML = ""; return; }
    box.innerHTML = `<section class="card ou-pf"><div class="card-h"><h2>Nouvelle dépense</h2></div>${plForm({})}</section>`;
    const f = box.querySelector("form");
    f.querySelector("input").focus();
    f.addEventListener("submit", async (e) => { e.preventDefault(); try { await again(await send("/prevues", "POST", plBody(f))); toast("Dépense ajoutée."); } catch (err) { toast(err.message); } });
  };
  pane.querySelectorAll(".pl-r").forEach((b) => b.addEventListener("click", () => {
    const li = b.closest("li"), box = li.querySelector(".pl-e"), o = d.items.find((x) => x.id === li.dataset.id), open = box.hidden;
    pane.querySelectorAll(".pl-e").forEach((x) => { x.hidden = true; x.innerHTML = ""; x.closest("li").querySelector(".pl-r").setAttribute("aria-expanded", "false"); });
    if (!open) { ouGrid(pane); return; }
    box.hidden = false; b.setAttribute("aria-expanded", "true");
    box.innerHTML = `${plForm(o)}<div class="actions"><button class="btn secondary small" type="button" data-p>C'est payé</button><button class="btn secondary small" type="button" data-d>Supprimer</button></div>`;
    const f = box.querySelector("form");
    f.addEventListener("submit", async (e) => { e.preventDefault(); try { await again(await send(`/prevues/${o.id}`, "PUT", plBody(f))); toast("Enregistré."); } catch (err) { toast(err.message); } });
    bkConfirm(box.querySelector("[data-d]"), "Supprimer ?", async () => again(await api(`/prevues/${o.id}`, { method: "DELETE" })));
    box.querySelector("[data-p]").addEventListener("click", () => {
      box.innerHTML = `<form class="cd-form pl-f" autocomplete="off"><label>Montant payé<input name="amount" data-money inputmode="decimal" value="${plNum(o.amount)}" required></label><button class="btn" type="submit">C'est payé</button></form>`;
      box.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        try { const r = await send(`/prevues/${o.id}/payee`, "POST", { amount: ouV(e.target, "amount") }); await again(r); toast(r.again ? `Reconduite pour le ${plDay(r.again)}.` : "Dépense payée."); } catch (err) { toast(err.message); }
      });
      ouGrid(pane);
    });
    ouGrid(pane);
  }));
  ouGrid(pane);
}

/* ================= Revenus et charges ================= */
/* Petites lignes à remplir : une de plus au clic, une de moins à la croix */
function plRows(box, rows, line, label) {
  const one = (v) => { const li = document.createElement("div"); li.className = "pl-row"; li.innerHTML = `${line(v)}<button type="button" class="icon-btn" data-x aria-label="Retirer">${shIcon("close")}</button>`; return li; };
  box.innerHTML = `<button type="button" class="btn secondary small" data-add>${shIcon("plus")}<span>${label}</span></button>`;
  const plus = box.firstElementChild;
  rows.forEach((v) => plus.before(one(v)));
  box.addEventListener("click", (e) => {
    const x = e.target.closest("[data-x]");
    if (x) { x.closest(".pl-row").remove(); ouGrid($("#app")); }
    if (e.target.closest("[data-add]")) { const li = one({}); plus.before(li); li.querySelector("input").focus(); ouGrid($("#app")); }
  });
  return () => [...box.querySelectorAll(".pl-row")].map((li) => Object.fromEntries([...li.querySelectorAll("[data-f]")].map((i) => [i.dataset.f, i.type === "checkbox" ? i.checked : i.value.trim()])));
}
async function plSettings(pane) {
  const [p] = await Promise.all([api("/plan"), buLoadCats()]), s = p.settings, own = s.charges.length > 0;
  if (!pane.isConnected) return;
  const auto = (v) => (v == null ? "Automatique" : `Automatique : ${String(cdMoney(v, { dec: 0 })).replace(/<[^>]*>/g, "")}`), months = Array.from({ length: 12 }, (_, i) => new Date(2026, i, 15).toLocaleDateString("fr-FR", { month: "long" }));
  const card = (k, t, body, w = 6) => `<section class="card" data-k="pl-${k}" data-w="${w}"><form class="pl-s" data-s="${k}" autocomplete="off"><div class="card-h"><h2>${t}</h2></div>${body}<div class="actions"><button class="btn secondary" type="submit">Enregistrer</button></div></form></section>`;
  const money = (n, l, v, ph) => `<label>${l}<input name="${n}" data-money inputmode="decimal" value="${plNum(v)}" placeholder="${esc(ph || "")}"></label>`;
  pane.innerHTML = `<div class="dash" id="ou_grid">
    ${card("in", "Revenus", `<div class="cd-form pl-g"><label>Jour de paye<input name="day" inputmode="numeric" value="${s.day ?? ""}" placeholder="${p.pay.auto_day ? `Automatique : le ${p.pay.auto_day}` : "Automatique"}"></label>${money("net", "Salaire net par mois", s.net, auto(p.income))}
      <label>Mois de la prime<select name="bm">${months.map((m, i) => `<option value="${i + 1}" ${(s.bonus ? s.bonus.month : 12) === i + 1 ? "selected" : ""}>${m}</option>`).join("")}</select></label>${money("ba", "Montant de la prime", s.bonus && s.bonus.amount, "Aucune")}</div>
      <h3 class="cd-h3">Salaires à venir</h3><div class="pl-rows" id="pl_raises"></div>`)}
    ${card("out", "Budget de vie", `<div class="cd-form pl-g">${money("living", "Dépenses par mois, tout compris", s.living, auto(p.spent))}
      <label>Budget plaisir<select name="fun"><option value="">Automatique</option>${BU.cats.filter((c) => c.kind === "depense" && c.budget).map((c) => `<option value="${c.id}" ${c.id === s.fun ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label></div>
      <h3 class="cd-h3">Charges fixes</h3>${!own && p.fixed.length ? `<p class="muted small">Repérées dans tes opérations. Modifie la liste pour la tenir toi-même.</p>` : ""}<div class="pl-rows pl-ch" id="pl_charges"></div>`)}
    ${card("save", "Épargne", `<div class="cd-form pl-g">${money("cushion", "Coussin visé", s.cushion, `${p.cushion_months} mois de dépenses`)}<label>Ou en mois de dépenses<input name="cushion_months" inputmode="numeric" value="${p.cushion_months}"></label>
      ${money("save", "Épargne minimale par mois", s.save, "Aucune")}${money("amount", "Montant à mettre de côté", s.amount, auto(p.auto))}</div>
      <label class="bo-ck"><input type="checkbox" name="first" ${s.first ? "checked" : ""}>Remplir le coussin avant de placer</label>`)}
    ${card("extra", "Dépenses imprévues", `<p class="muted small">Déjà payées avec une paye : elles baissent ce qu'elle met de côté.</p><div class="pl-rows pl-ex" id="pl_extra"></div>`)}</div>`;
  const inp = (f, v, a = "") => `<input data-f="${f}" value="${esc(v ?? "")}" ${a}>`, cash = (v) => inp("amount", plNum(v), `data-money inputmode="decimal" placeholder="Montant" aria-label="Montant"`);
  const raises = plRows($("#pl_raises"), s.raises, (v) => `${inp("from", v.from, `type="month" aria-label="À partir de"`)}${inp("net", plNum(v.net), `data-money inputmode="decimal" placeholder="Salaire net" aria-label="Salaire net"`)}`, "Ajouter un salaire");
  const charges = plRows($("#pl_charges"), p.fixed, (v) => `${inp("name", v.name, `maxlength="40" placeholder="Loyer, assurance, téléphone" aria-label="Nom"`)}${cash(v.amount)}<label class="chip" title="Payée par un proche : le montant part à l'épargne"><input type="checkbox" data-f="helped" ${v.helped ? "checked" : ""}> Payée par un proche</label>`, "Ajouter une charge");
  const extra = plRows($("#pl_extra"), s.extra, (v) => `${inp("month", v.month || p.month, `type="month" aria-label="Paye du mois"`)}${inp("name", v.name, `maxlength="40" placeholder="Nom" aria-label="Nom"`)}${cash(v.amount)}`, "Ajouter une dépense");
  let touched = own;
  $("#pl_charges").addEventListener("input", () => { touched = true; });
  $("#pl_charges").addEventListener("click", (e) => { if (e.target.closest("[data-x]")) touched = true; });
  const read = { in: (f) => ({ day: ouV(f, "day"), net: ouV(f, "net"), bonus: { month: ouV(f, "bm"), amount: ouV(f, "ba") }, raises: raises().filter((r) => r.from && r.net) }),
    out: (f) => ({ living: ouV(f, "living"), fun: ouV(f, "fun"), ...(touched ? { charges: charges() } : {}) }),
    save: (f) => ({ cushion: ouV(f, "cushion"), cushion_months: ouV(f, "cushion_months") || 0, save: ouV(f, "save"), amount: ouV(f, "amount"), first: f.querySelector("[name=first]").checked }),
    extra: () => ({ extra: extra().filter((x) => x.month && x.name && x.amount) }) };
  pane.querySelectorAll(".pl-s").forEach((f) => f.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await send("/plan", "PUT", read[f.dataset.s](f)); toast("Enregistré."); await plSettings(pane); } catch (err) { toast(err.message); }
  }));
  ouGrid(pane);
}

/* ================= Cartes ================= */
CD_CATALOG.plan = { title: "Plan du mois", desc: "Combien mettre de côté à chaque paye et où, coché tout seul au fil de tes virements.", icon: "check", w: 6 };
CD_DRAW.plan = async (b, _c, data) => {
  const p = data || await api("/plan");
  const y = p.pay, prov = (p.split.find((x) => x.id === "planifiees") || {}).amount, k = (n, v) => (v >= .5 ? ouFact(n, cdMoney(v, { dec: 0 })) : "");
  b.innerHTML = `${p.capacity ? `<div class="ou-row"><b class="cd-big">${cdMoney(p.capacity, { dec: 0 })}</b><span class="muted small">${p.pay.known && !p.pay.arrived ? `${esc(plName(p))}, ${ouIn(p.pay.days)}` : `${cdMoney(p.done, { dec: 0 })} fait`}</span></div>` : ""}${plSteps(p)}
    ${p.capacity && y.net ? `<div class="dm-facts pl-f">${k("Paye", y.net + y.bonus)}${k("À garder pour vivre", y.keep)}${k("Dépenses planifiées", prov)}${y.helped >= .5 ? ouFact(p.settings.helper ? `Payé par <span translate="no">${esc(p.settings.helper)}</span>` : "Payé par un proche", cdMoney(y.helped, { dec: 0 })) : ""}</div>` : ""}`;
  plWire(b, (d) => CD_DRAW.plan(b, _c, d));
};
CD_CATALOG.plaisir = { title: "Budget plaisir", desc: "Ce qu'il te reste ce mois-ci pour te faire plaisir, et par jour.", icon: "sun", w: 4 };
CD_DRAW.plaisir = async (b) => {
  const p = await api("/plan");
  b.innerHTML = p.fun ? plFun(p.fun, true) : `<div class="cd-empty"><p>Donne un budget à une catégorie de loisirs : Finanza calcule ce qu'il te reste par jour.</p><a class="btn secondary small" href="#/budget/categories">Choisir un budget</a></div>`;
};
CD_CATALOG.planifiees = { title: "Dépenses planifiées", desc: "Anniversaires, vacances, assurance : ce qui arrive et ce qui est déjà de côté.", icon: "cal", w: 4 };
CD_DRAW.planifiees = async (b) => {
  const d = await api("/prevues"), l = d.items.slice(0, 5);
  b.innerHTML = l.length ? `<ul class="list cy-l">${l.map((o) => `<li><a class="cy-a" href="#/plan/planifiees"><span class="dm-av">${shIcon(o.icon)}</span><span class="t">${esc(o.name)}<small>${esc(plDay(o.date))} · ${ouIn(o.days)}</small></span>
      <span class="r"><b>${cdMoney(o.amount, { dec: 0 })}</b><small class="${o.left ? "muted" : "pos"}">${o.left ? `reste ${cdMoney(o.left, { dec: 0 })}` : "de côté"}</small></span></a></li>`).join("")}</ul>`
    : `<div class="cd-empty"><p>Note une dépense à venir : chaque paye met de côté ce qu'il faut.</p><a class="btn secondary small" href="#/plan/planifiees">Ajouter une dépense</a></div>`;
};
CD_CATALOG["s-plaisir"] = { title: "Budget plaisir (chiffre)", desc: "Chiffre clé : ce qu'il te reste ce mois-ci pour te faire plaisir.", icon: "sun", w: 4, own: true };
CD_DRAW["s-plaisir"] = async (b) => {
  const f = (await api("/plan")).fun;
  if (!f) return dmStat(b, "Budget plaisir", "—", "choisis un budget", "", "#/budget/categories");
  dmStat(b, "Budget plaisir", cdMoney(f.left, { dec: 0 }), f.left < 0 ? `dépassé, sur ${cdMoney(f.budget, { dec: 0 })}` : `restants sur ${cdMoney(f.budget, { dec: 0 })} · ${f.days} jour${f.days > 1 ? "s" : ""}`, f.left < 0 ? "neg" : "", "#/plan");
};
CD_CATALOG.charges = { title: "Charges fixes", desc: "Ce que tu paies chaque mois, et ce que quelqu'un prend en charge.", icon: "receipt", w: 4 };
CD_DRAW.charges = async (b) => {
  const p = await api("/plan"), l = p.fixed || [], tot = l.reduce((s, x) => s + x.amount, 0), help = l.filter((x) => x.helped).reduce((s, x) => s + x.amount, 0);
  b.innerHTML = l.length ? `<div class="ou-row"><b class="cd-big">${cdMoney(tot - help, { dec: 0 })}</b><span class="muted small">par mois${help ? ` · ${cdMoney(tot, { dec: 0 })} au total` : ""}</span></div>
      <ul class="list">${l.map((x) => `<li><span class="t"><span translate="no">${esc(x.name)}</span>${x.helped ? `<small>${p.settings.helper ? `payé par <span translate="no">${esc(p.settings.helper)}</span>` : "payé par quelqu'un d'autre"}</small>` : ""}</span><b class="r ${x.helped ? "muted" : ""}">${cdMoney(x.amount, { dec: 0 })}</b></li>`).join("")}</ul>`
    : `<div class="cd-empty"><p>Note tes charges fixes : loyer, assurance, téléphone.</p><a class="btn secondary small" href="#/plan/revenus">Ajouter mes charges</a></div>`;
};
CD_CATALOG.achats = { title: "Achats du mois", desc: "Ce que ton plan d'achat prévoit ce mois-ci, coché tout seul quand l'achat est fait.", icon: "trend", w: 6 };
CD_DRAW.achats = async (b) => {
  const p = await api("/plan"), x = p.steps.find((s) => s.link === "#/analyse/plan");
  b.innerHTML = x ? `<div class="pl-ords"></div>` : "";
  if (x) await plOrders(b.firstElementChild, p, false);
  if (b.textContent.trim()) return;
  b.innerHTML = `<div class="cd-empty"><p>${p.full && p.cushion < p.cushion_target ? "Rien à acheter ce mois-ci : la paye remplit d'abord ton coussin de sécurité." : "Rien à acheter ce mois-ci."}</p><a class="btn secondary small" href="#/analyse/plan">Voir le plan d'achat</a></div>`;
};
CD_ORDER.push("plan", "planifiees", "charges", "plaisir", "s-plaisir", "achats");
TOOLS.plan = { title: "Plan du mois", icon: "check", render: plRender };
