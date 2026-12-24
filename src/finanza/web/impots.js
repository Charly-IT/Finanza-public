/* Finanza : impôts. Le calendrier du pays, la déclaration (ventes, dividendes, cases et formulaires), les enveloppes. Préfixe im. */

const IM_TABS = [["calendrier", "Calendrier"], ["declaration", "Déclaration"], ["enveloppes", "Enveloppes"]];
const IM_TYPES = { livret: "Livrets", epargne: "Épargne", bourse: "Bourse", assurance_vie: "Assurance vie", retraite: "Retraite", crypto: "Crypto", immobilier: "Immobilier" };
const imQty = (q) => `${(+q).toLocaleString("fr-FR", { maximumFractionDigits: 4 })} ${q > 1 ? "titres" : "titre"}`;
const imLand = (c) => { try { return new Intl.DisplayNames([typeof I18N_LOCALE === "string" ? I18N_LOCALE : "fr"], { type: "region" }).of(c) || c; } catch (e) { return c; } };

async function imRender(app, r) {
  const tab = IM_TABS.some(([k]) => k === r.tab) ? r.tab : "calendrier";
  ouTitle("Impôts");
  await cdProfile();
  if (!app.isConnected) return;
  app.innerHTML = `<div class="topline"><h1>Impôts</h1><span class="spacer"></span>${tab === "declaration" ? `<button class="btn" type="button" id="im_new">${shIcon("plus")}<span>Ajouter une vente</span></button>` : ""}</div>
    <nav class="seg" role="tablist">${IM_TABS.map(([k, l]) => `<a href="#/impots${k === "calendrier" ? "" : `/${k}`}" role="tab" aria-selected="${k === tab}">${l}</a>`).join("")}</nav>
    <div id="im_pane" class="set-pane"></div>`;
  const pane = $("#im_pane");
  return ({ declaration: imReport, enveloppes: imWraps }[tab] || imDates)(pane);
}

/* --- Calendrier --- */
function imRow(x) {
  return `<li class="${x.done ? "ok" : ""}"><button type="button" class="ou-ck" data-k2="${esc(x.key)}" data-on="${x.done ? "" : "1"}" aria-pressed="${x.done}" aria-label="${x.done ? "Marquer à faire" : "Marquer fait"} : ${esc(x.text)}">${shIcon("check")}</button>
    <span class="t">${esc(x.text)}<small>${ouDay(x.date)}${x.estimated ? " (date estimée)" : ""}${x.note ? ` · ${esc(x.note)}` : ""}</small></span>
    <span class="r"><span class="${x.days < 0 ? "neg" : x.days <= 14 ? "mid" : "muted"} small">${ouIn(x.days)}</span>${x.custom ? `<button class="icon-btn" type="button" data-rm="${esc(x.key)}" aria-label="Supprimer">${shIcon("trash")}</button>` : ""}</span></li>`;
}
async function imDates(pane, data) {
  const c = data || await api("/impots");
  if (!pane.isConnected) return;
  pane.innerHTML = `<div class="dash" id="ou_grid"><section class="card" data-k="ou-cal" data-w="12"><div class="card-h"><h2>Calendrier fiscal</h2><span class="more">${esc(c.country.name)}</span></div>
      ${c.items.length ? `<ul class="list ou-steps">${c.items.map(imRow).join("")}</ul>` : `<p class="empty">Pas encore de calendrier pour ce pays : ajoute tes propres échéances.</p>`}
      <div class="im-forms"><form class="cd-form" id="ou_ca" autocomplete="off"><label>Ajouter une échéance<input name="t" maxlength="120" placeholder="Ex. Payer la taxe d'habitation" required></label>
        <label>Date<input name="d" type="date" min="${cdToday()}" required></label><button class="btn secondary" type="submit">Ajouter</button></form>
      ${c.country.code === "FR" ? `<form class="cd-form" id="ou_dep" autocomplete="off"><label>Ton département (pour ta date limite)<input name="dep" maxlength="3" value="${esc(c.dep)}" placeholder="13"></label><button class="btn secondary" type="submit">Enregistrer</button></form>` : ""}</div>
      <p class="muted small">Un rappel part 7 jours avant (Réglages › Alertes). Les dates suivent les règles publiées, relues chaque jour ; vérifie toujours sur le site officiel des impôts.</p></section></div>`;
  const put = async (body) => { try { imDates(pane, await send("/impots", "PUT", body)); } catch (e) { toast(e.message); } };
  pane.querySelectorAll("[data-k2]").forEach((b) => b.addEventListener("click", () => put({ key: b.dataset.k2, done: !!b.dataset.on })));
  pane.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => put({ remove: b.dataset.rm })));
  $("#ou_ca").addEventListener("submit", (e) => { e.preventDefault(); put({ add: { text: ouV(e.target, "t"), date: ouV(e.target, "d") } }); });
  if ($("#ou_dep")) $("#ou_dep").addEventListener("submit", (e) => { e.preventDefault(); put({ dep: ouV(e.target, "dep") }); });
  ouGrid($("#app"));
}

/* --- Déclaration --- */
async function imReport(pane, data) {
  const r = data || await api("/impots/declaration");
  if (!pane.isConnected) return;
  const d = r.dividends, money = (v, o = {}) => cdMoney(v, { ...o }), any = r.sales.length || d.gross || d.interest || d.withheld;
  const sale = (x) => `<li><span class="t">${esc(x.name)}<small>${ouDay(x.date)}${x.qty ? ` · ${imQty(x.qty)}` : ""}</small><small>Vendu ${money(x.proceeds)}, acheté ${money(x.cost)}</small>
      ${x.missing ? `<small class="mid">Achat inconnu pour ${imQty(x.missing)} : indique le prix de revient de la vente.</small>` : ""}
      ${x.missing || x.fixed ? `<form class="im-cost" data-cost="${esc(x.id)}" autocomplete="off"><input inputmode="decimal" aria-label="Prix de revient" placeholder="Prix de revient" value="${x.fixed ? x.cost : ""}"><button class="btn secondary small" type="submit">Enregistrer</button></form>` : ""}</span>
    <span class="r"><b class="${x.gain < 0 ? "neg" : "pos"}">${cdMoney(x.gain, { sign: true })}</b>${x.hand ? `<button class="icon-btn" type="button" data-del="${esc(x.id)}" aria-label="Supprimer">${shIcon("trash")}</button>` : ""}</span></li>`;
  pane.innerHTML = `<div class="dash" id="ou_grid">
    <section class="card" data-k="im-year" data-w="12"><div class="card-h"><h2>Revenus ${r.year}</h2>${r.years.length > 1 ? `<select class="bu-sel" id="im_y" aria-label="Année">${r.years.map((y) => `<option ${y === r.year ? "selected" : ""}>${y}</option>`).join("")}</select>` : ""}</div>
      <div class="dm-facts">${ouFact("Ventes", r.sales.length)}${ouFact("Plus-values", money(r.gains), r.gains ? "pos" : "")}${ouFact("Moins-values", money(r.losses), r.losses ? "neg" : "")}
        ${ouFact("Résultat net", cdMoney(r.net, { sign: true }), r.net < 0 ? "neg" : r.net > 0 ? "pos" : "")}${r.method === "none" ? "" : ouFact("Impôt estimé sur les ventes", r.tax == null ? "—" : money(r.tax))}</div>
      ${r.method_text ? `<p class="muted small">Prix de revient : ${esc(r.method_text)}, frais compris.${r.used ? ` ${money(r.used)} de moins-values passées déduites.` : ""}</p>` : ""}${r.note ? `<p class="muted small">${esc(r.note)}</p>` : ""}</section>
    ${r.boxes.length ? `<section class="card" data-k="im-box" data-w="6"><div class="card-h"><h2>Cases à remplir</h2></div>
      <ul class="list im-b">${r.boxes.map((b) => `<li><b class="im-k" translate="no">${esc(b.box)}</b><span class="t"><small>${esc(b.text)}</small></span><b class="r">${b.amount == null ? "à cocher" : money(b.amount, { dec: 0 })}</b></li>`).join("")}</ul></section>` : ""}
    ${r.forms.length ? `<section class="card" data-k="im-frm" data-w="6"><div class="card-h"><h2>Formulaires</h2></div>
      <ul class="list im-b">${r.forms.map((f) => `<li><b class="im-k" translate="no">${esc(f.form)}</b><span class="t"><small>${esc(f.text)}</small>${f.note ? `<small translate="no">${esc(f.note)}</small>` : ""}${f.entity ? `<small translate="no">${esc(f.entity)}</small>` : ""}</span></li>`).join("")}</ul></section>` : ""}
    <section class="card" data-k="im-sales" data-w="6"><div class="card-h"><h2>Ventes</h2>${r.sales.length ? `<span class="more">${r.sales.length}</span>` : ""}</div>
      ${r.sales.length ? `<ul class="list">${r.sales.map(sale).join("")}</ul>` : `<p class="empty">${r.broker ? `Aucune vente en ${r.year}.` : `Relie ton courtier, ou ajoute tes ventes à la main.`}</p>`}
      ${r.gaps.length ? `<p class="mid small">Prix ou cours de change manquant : ${r.gaps.map((g) => `${esc(g.name)}, ${ouDay(g.date)}`).join(" ; ")}.</p>` : ""}
      ${r.broker ? "" : `<div class="actions"><a class="btn secondary small" href="#/reglages/ibkr">Relier Interactive Brokers</a></div>`}</section>
    <section class="card" data-k="im-div" data-w="6"><div class="card-h"><h2>Dividendes et intérêts</h2><button class="btn secondary small" type="button" id="im_div">${shIcon("plus")}<span>Ajouter</span></button></div>
      <div class="dm-facts">${ouFact("Dividendes bruts", money(d.gross))}${ouFact("Retenue à la source", money(d.withheld))}${d.interest ? ouFact("Intérêts", money(d.interest)) : ""}</div>
      ${d.by.length || d.hand.length ? `<ul class="list">${d.by.map((x) => `<li><span class="t">${esc(imLand(x.code))}<small>Retenue ${money(x.withheld)}</small></span><b class="r">${money(x.gross)}</b></li>`).join("")}
        ${d.hand.map((x) => `<li><span class="t">${esc(x.name)}<small>${ouDay(x.date)}</small></span><span class="r"><b>${money(x.amount)}</b><button class="icon-btn" type="button" data-del="${esc(x.id)}" aria-label="Supprimer">${shIcon("trash")}</button></span></li>`).join("")}</ul>` : ""}</section>
    ${r.carry === 0 && !r.notes.length && !r.since ? "" : `<section class="card" data-k="im-more" data-w="12">
      ${r.carry === 0 ? "" : `<form class="cd-form im-loss" id="im_loss" autocomplete="off"><label>Moins-values des années passées à reporter<span class="pj-in"><input name="v" inputmode="decimal" value="${r.prior || ""}" placeholder="0"><em>${esc(cdSym())}</em></span></label><button class="btn secondary" type="submit">Enregistrer</button></form>`}
      ${r.notes.length ? `<ul class="im-notes">${r.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
      ${r.since ? `<p class="muted small"><span>Opérations du courtier connues depuis le ${ouDay(r.since)}.</span>${any ? " <span>Une estimation, à vérifier avant de déclarer.</span>" : ""}</p>` : any ? `<p class="muted small">Une estimation, à vérifier avant de déclarer.</p>` : ""}</section>`}
  </div>`;
  const again = async (p) => { try { imReport(pane, await p); } catch (e) { toast(e.message); } }, load = (y) => api(`/impots/declaration?annee=${y}`);
  const y = $("#im_y"); if (y) y.addEventListener("change", () => again(load(y.value)));
  pane.querySelectorAll("[data-cost]").forEach((f) => f.addEventListener("submit", async (e) => {
    e.preventDefault();
    again(send("/impots", "PUT", { cost: { id: f.dataset.cost, amount: f.querySelector("input").value } }).then(() => load(r.year)));
  }));
  pane.querySelectorAll("[data-del]").forEach((b) => bkConfirm(b, "Supprimer ?", async () => again(api(`/impots/lignes/${b.dataset.del}?annee=${r.year}`, { method: "DELETE" }))));
  if ($("#im_loss")) $("#im_loss").addEventListener("submit", (e) => { e.preventDefault(); again(send("/impots", "PUT", { losses: ouV(e.target, "v") }).then(() => load(r.year))); });
  const nw = $("#im_new"); if (nw) nw.onclick = () => imLine(pane, "vente");
  $("#im_div").onclick = () => imLine(pane, "dividende");
  ouGrid($("#app"));
}

/* Vente ou dividende saisi à la main */
function imLine(pane, kind) {
  const sale = kind === "vente";
  let box = $("#im_form");
  if (!box) { box = document.createElement("div"); box.id = "im_form"; box.className = "wide"; pane.prepend(box); }
  box.innerHTML = `<section class="card ou-pf"><div class="card-h"><h2>${sale ? "Nouvelle vente" : "Nouveau dividende"}</h2></div>
    <form class="cd-form im-f" autocomplete="off"><label>Titre<input name="name" maxlength="40" required></label><label>Date<input name="date" type="date" value="${cdToday()}" max="${cdToday()}" required></label>
      <label>${sale ? "Montant reçu" : "Montant brut"}<input name="amount" inputmode="decimal" placeholder="0,00" required></label>
      <label>${sale ? "Prix de revient" : "Retenue à la source"}<input name="cost" inputmode="decimal" ${sale ? `placeholder="Frais compris" required` : `placeholder="Facultatif"`}></label>
      <button class="btn" type="submit">Enregistrer</button></form>
    <div class="actions"><button class="btn secondary small" type="button" data-x>Annuler</button></div></section>`;
  box.scrollIntoView({ block: "nearest" });
  box.querySelector("[name=name]").focus();
  box.querySelector("[data-x]").addEventListener("click", () => box.remove());
  box.querySelector("form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const b = { kind };
    for (const k of ["name", "date", "amount", "cost"]) b[k] = ouV(e.target, k);
    try { const r = await send("/impots/lignes", "POST", b); toast("Enregistré."); imReport(pane, r); } catch (err) { toast(err.message); }
  });
}

/* --- Enveloppes --- */
async function imWraps(pane) {
  const c = await api("/impots");
  if (!pane.isConnected) return;
  pane.innerHTML = `<div class="dash" id="ou_grid"><section class="card" data-k="ou-env" data-w="${c.taxes ? 7 : 12}"><div class="card-h"><h2>Quelle enveloppe choisir ?</h2></div>
      <form class="cd-form ou-envf" id="ou_ev" autocomplete="off"><label>Montant de départ<span class="pj-in"><input name="a" inputmode="decimal" value="5000"><em>${esc(cdSym())}</em></span></label><label>Par mois<span class="pj-in"><input name="m" inputmode="decimal" value="200"><em>${esc(cdSym())}</em></span></label>
        <label>Durée<span class="pj-in"><input name="y" inputmode="numeric" value="10"><em>ans</em></span></label><button class="btn secondary" type="submit">Comparer</button></form><div id="ou_evr"></div></section>
    ${c.taxes ? `<section class="card" data-k="ou-tax" data-w="5"><div class="card-h"><h2>Fiscalité par placement</h2></div>
      <ul class="list pj-tax">${Object.entries(c.taxes).map(([k, t]) => `<li><span class="t">${esc(IM_TYPES[k] || k)}<small>${esc(t.note || "")}</small></span>
        <b class="r">${t.rate != null ? `${t.from ? "dès " : ""}${anNum(t.rate, t.rate % 1 ? 1 : 0)} %` : ""}</b></li>`).join("")}</ul><p class="muted small">${esc(c.source || "")}</p></section>` : ""}
    <section class="card" data-k="im-move" data-w="12" hidden></section></div>`;
  const cmp = async () => {
    const f = $("#ou_ev"), out = $("#ou_evr"), mv = pane.querySelector("[data-k=im-move]");
    try {
      const r = await api(`/impots/enveloppes?depart=${encodeURIComponent(ouV(f, "a") || 0)}&mois=${encodeURIComponent(ouV(f, "m") || 0)}&ans=${encodeURIComponent(parseInt(ouV(f, "y"), 10) || 0)}`);
      if (!r.rows.length) { out.innerHTML = `<p class="muted small">Pas encore de comparaison pour ce pays.</p>`; return; }
      const max = Math.max(...r.rows.map((x) => x.net || 0));
      out.innerHTML = `<ul class="ou-env">${r.rows.map((x) => `<li class="${x.id === r.best ? "best" : ""}"><div class="ou-row"><b>${esc(x.name)}</b>${x.id === r.best ? `<span class="pill gd-ok">Le plus avantageux</span>` : ""}<span class="spacer"></span>${x.info ? "" : `<b>${cdMoney(x.net, { dec: 0 })}</b>`}</div>
          ${x.info ? "" : `<div class="bu-bar"><i style="width:${(x.net / max) * 100}%"></i></div><small class="muted">net d'impôt, dont ${cdMoney(x.tax, { dec: 0 })} d'impôt${x.capped ? ` · plafond atteint : ${cdMoney(x.paid, { dec: 0 })} versés` : ""}</small>`}
          <small class="muted">${esc(x.note || "")}</small></li>`).join("")}</ul>
        <p class="muted small">${r.best ? `Écart avec ${esc(r.worst)} : ${cdMoney(r.saved, { dec: 0 })} à versements égaux. ` : ""}Rendement supposé : ${anNum(r.rate, 1)} % par an (${esc(r.rate_source)}), tout vendu à la fin.${r.aged ? " L'ancienneté de tes enveloppes est prise en compte." : ""}</p>`;
      mv.hidden = !r.movable.length;
      mv.innerHTML = r.movable.length ? `<div class="card-h"><h2>Actions qui iraient dans un PEA</h2></div><ul class="list">${r.movable.map((x) => `<li><span class="t">${esc(x.name)}<small>${esc(x.account)}${x.gain == null ? "" : ` · plus-value ${cdMoney(x.gain, { sign: true, dec: 0 })} · impôt si vendue ${cdMoney(x.tax, { dec: 0 })}`}</small></span><b class="r">${cdMoney(x.value, { dec: 0 })}</b></li>`).join("")}</ul>
        <p class="muted small">Une ligne ne se transfère pas : il faut la vendre, puis la racheter dans le PEA. Surtout utile quand la plus-value est faible.</p>` : "";
    } catch (e) { out.innerHTML = `<p class="muted small">${esc(e.message)}</p>`; }
    ouGrid($("#app"));
  };
  $("#ou_ev").addEventListener("submit", (e) => { e.preventDefault(); cmp(); });
  cmp();
}

CD_CATALOG.impots = { title: "Calendrier fiscal", desc: "Les prochaines dates d'impôts de ton pays, à cocher.", icon: "cal", w: 6 };
CD_DRAW.impots = async (b, _c, data) => {
  const c = data || await api("/impots"), l = c.items.filter((x) => x.mine && !x.done && x.days >= 0).slice(0, 5);
  b.innerHTML = l.length ? `<ul class="list ou-steps">${l.map(imRow).join("")}</ul>` : `<p class="empty">Aucune échéance à venir.</p>`;
  b.querySelectorAll("[data-k2]").forEach((x) => x.addEventListener("click", async () => { try { CD_DRAW.impots(b, _c, await send("/impots", "PUT", { key: x.dataset.k2, done: true })); } catch (e) { toast(e.message); } }));
  b.querySelectorAll("[data-rm]").forEach((x) => x.remove());
};
TOOLS.impots = { title: "Impôts", icon: "receipt", render: imRender };
