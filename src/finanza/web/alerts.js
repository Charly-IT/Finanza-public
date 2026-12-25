/* Finanza : Réglages › Alertes et cloche du bandeau. Préfixe al. */

/* Une ligne par alerte : son genre, son réglage s'il y en a un (nom, valeur d'origine), puis ce qu'elle surveille */
const AL_KINDS = [
  ["paye", "days", 7, "jours avant une dépense planifiée, et les virements à faire dès que la paye arrive"],
  ["semaine", "", 0, "Le dimanche soir : patrimoine, budget, paye et dépenses à venir"],
  ["soldes", "days", 31, "jours sans nouveau solde, liaison à renouveler ou en panne, cryptos reçues ou sorties"],
  ["budget", "pct", 100, "% du budget d'une catégorie, ou un abonnement qui augmente"],
  ["fiscal", "days", 7, "jours avant une date"],
  ["objectif", "", 0, "Quand un objectif d'épargne est atteint"],
  ["dca", "", 0, "La veille et le jour d'un achat"],
  ["avis", "", 0, "Quand l'avis change sur une action détenue ou suivie, ou qu'elle passe sous ton seuil de sortie"],
];
const alNum = (v) => Number(v).toLocaleString("fr-FR", { maximumFractionDigits: Math.abs(v) < 1 ? 6 : 2 });
async function alBell() {
  const b = $("#sh-bell");
  if (!b) return;
  try { const s = await api("/alerts"); b.querySelector("em").textContent = s.unread || ""; b.querySelector("em").hidden = !s.unread; } catch { /* verrouillé */ }
}

async function setAlerts(pane) {
  let s;
  try { s = await send("/alerts", "PUT", { seen: true }); } catch (e) { rgFail(pane, e); return; }
  alBell();
  if (!pane.isConnected) return;
  const rule = (k) => s.rules.find((r) => r.kind === k), px = s.rules.filter((r) => r.kind === "cours");
  const err = (r) => (r && r.error ? `<small class="neg">${esc(r.error)}</small>` : "");
  const one = ([k, key, def, txt]) => {
    const r = rule(k), on = !!r && r.on;
    if (!key) return `<li>${rgSwitch(`data-al="${k}"`, esc(s.kinds[k]), on, txt)}</li>`;
    return `<li><div class="rg-r"><span class="t"><label for="al_${k}">${esc(s.kinds[k])}</label><small><input class="rg-n" inputmode="numeric" maxlength="3" data-n="${k}" value="${(r || {})[key] || def}" aria-label="${esc(s.kinds[k])}"> <span>${txt}</span></small>${err(r)}</span>
      <input type="checkbox" role="switch" class="sw" id="al_${k}" data-al="${k}" ${on ? "checked" : ""}></div></li>`;
  };
  const log = (l) => `<ul class="list al-log">${l.map((n) => `<li><span class="t">${/^#\//.test(n.link || "") ? `<a href="${esc(n.link)}">${esc(n.title)}</a>` : esc(n.title)}<small>${esc(n.body)}</small></span>
    <span class="r muted small">${new Date(n.at * 1000).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span></li>`).join("")}</ul>`;
  pane.innerHTML = `${s.log.length ? `<section class="card"><div class="card-h"><h2>Dernières notifications</h2></div>${log(s.log.slice(0, 4))}
      ${s.log.length > 4 ? rgMore("Voir les précédentes", log(s.log.slice(4))) : ""}</section>` : ""}
    <section class="card"><div class="card-h"><h2>Me prévenir</h2></div><ul class="rg-l">${AL_KINDS.map(one).join("")}</ul></section>
    <section class="card"><div class="card-h"><h2>Cours</h2><button class="btn secondary small" type="button" id="al_new" aria-expanded="false" aria-controls="al_f">${shIcon("plus")}<span>Ajouter</span></button></div>
      ${px.length ? `<ul class="rg-l">${px.map((r) => `<li data-id="${r.id}"><div class="rg-r">${lgIcon(r.source === "crypto" ? "crypto" : "stock", r.symbol, r.symbol)}<span class="t"><span translate="no">${esc(r.symbol)}</span>
          <small><span>${r.dir === "above" ? "au-dessus de" : "en dessous de"}</span> <span>${alNum(r.price)}</span>${r.last_price != null ? ` · <span>dernier cours ${alNum(r.last_price)}</span>` : ""}</small>${err(r)}</span>
          <button class="icon-btn" type="button" data-del aria-label="Supprimer l'alerte">${shIcon("trash")}</button><input type="checkbox" role="switch" class="sw" data-px aria-label="Activer" ${r.on ? "checked" : ""}></div></li>`).join("")}</ul>` : `<p class="muted small">Une notification quand une action ou une crypto passe le prix de ton choix.</p>`}
      <form class="rg-f al-f" id="al_f" autocomplete="off" hidden>
        <label>Marché<select id="al_src"><option value="bourse">Bourse</option><option value="crypto">Crypto</option></select></label>
        <label class="ou-pick">Titre ou crypto<input id="al_sym" placeholder="Nom ou code" required></label>
        <label>Quand le cours passe<select id="al_dir"><option value="above">au-dessus de</option><option value="below">en dessous de</option></select></label>
        <label>Prix<input id="al_pr" inputmode="decimal" required></label>
        <button class="btn" type="submit">Ajouter</button></form></section>
    <section class="card"><div class="card-h"><h2>Où les recevoir</h2></div>
      ${s.desk ? `<ul class="rg-l"><li>${rgSwitch('id="al_win"', "Notifications Windows", s.windows, "Vérification toutes les 15 minutes, tant que Finanza est ouvert ou lancé en arrière-plan.")}</li></ul>
      <div class="actions"><button class="btn secondary small" type="button" id="al_test">Envoyer un essai</button></div>
      ${rgMore("Sur le téléphone", `<div id="al_ph"></div>`)}` : `<div id="al_ph"></div>`}</section>`;
  ouPhone($("#al_ph"));
  const val = (k) => { const [, key] = AL_KINDS.find((x) => x[0] === k), n = pane.querySelector(`[data-n="${k}"]`); return key ? { [key]: n.value } : {}; };
  pane.querySelectorAll("[data-al]").forEach((c) => rgSave(c, async (on) => {
    const k = c.dataset.al, r = rule(k);
    s = r ? await send(`/alerts/${r.id}`, "PUT", { on }) : await send("/alerts", "POST", { kind: k, ...val(k) });
  }));
  pane.querySelectorAll("[data-n]").forEach((n) => n.addEventListener("change", async () => {
    const k = n.dataset.n, r = rule(k), [, key, def] = AL_KINDS.find((x) => x[0] === k);
    if (!r) return;                                           // pas encore activée : la valeur part avec l'interrupteur
    try { s = await send(`/alerts/${r.id}`, "PUT", val(k)); toast("Enregistré."); } catch (e) { toast(e.message); n.value = r[key] || def; }
  }));
  if (s.desk) rgSave($("#al_win"), (on) => send("/alerts", "PUT", { windows: on }));
  if (s.desk) $("#al_test").addEventListener("click", async () => {
    try { const r = await send("/alerts/test", "POST"); toast(r.ok ? "Notification envoyée." : "Windows n'a pas affiché la notification (vérifie Paramètres › Système › Notifications)."); } catch (e) { toast(e.message); }
  });
  pane.querySelectorAll("li[data-id]").forEach((li) => {
    rgSave(li.querySelector("[data-px]"), (on) => send(`/alerts/${li.dataset.id}`, "PUT", { on }));
    li.querySelector("[data-del]").addEventListener("click", async () => { try { await api(`/alerts/${li.dataset.id}`, { method: "DELETE" }); setAlerts(pane); } catch (e) { toast(e.message); } });
  });
  const f = $("#al_f"), sym = $("#al_sym"), src = $("#al_src");
  $("#al_new").addEventListener("click", (e) => { f.hidden = !f.hidden; e.currentTarget.setAttribute("aria-expanded", String(!f.hidden)); if (!f.hidden) sym.focus(); });
  ouPick(sym, () => src.value);
  src.addEventListener("change", () => { sym.value = ""; delete sym.dataset.sym; });
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    const need = src.value === "crypto" ? "coingecko" : "yahoo";
    try {
      await srLoad();
      if (!srOn(need) && !(await srInstall(need))) return;
      if (!sym.dataset.sym) {                                 // tapé sans choisir : le code exact passe, sinon la liste tranche
        const q = sym.value.trim(), l = await api(`/sources/search?kind=${src.value}&q=${encodeURIComponent(q)}`).catch(() => []);
        if (l.length && !l.some((x) => x.symbol.toLowerCase() === q.toLowerCase())) { toast("Choisis le titre dans la liste."); sym.focus(); sym.dispatchEvent(new Event("input")); return; }
      }
      await send("/alerts", "POST", { kind: "cours", source: src.value, symbol: sym.dataset.sym || sym.value.trim(), dir: $("#al_dir").value, price: $("#al_pr").value });
      toast("Alerte ajoutée."); setAlerts(pane);
    } catch (err2) { toast(err2.message); }
  });
}
