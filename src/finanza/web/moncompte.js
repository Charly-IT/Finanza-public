/* Finanza : Réglages › Mon compte, et la reprise sur un nouvel appareil dans la mise en route. Compte facultatif ; les données partent
   chiffrées par cet appareil, le serveur ne peut pas les lire. Préfixe mc. */

const MC_INFOS = { langue: "Langue", pays: "Pays", version: "Version de Finanza", systeme: "Système" };
function mcSends(o) {                                        // montre exactement ce qui part en clair
  const v = { ...o, langue: I18N_NAMES[o.langue] || o.langue };
  return `<dl class="mc-dl">${Object.entries(MC_INFOS).filter(([k]) => v[k]).map(([k, l]) => `<div><dt>${l}</dt><dd>${esc(v[k])}</dd></div>`).join("")}</dl>
    <p class="muted small">S'y ajoutent ton pseudo, ton e-mail, le jour d'inscription et celui de ta dernière activité. Tes données sont chiffrées sur cet appareil : personne d'autre que toi ne peut les ouvrir.</p>`;
}
const mcDay = (d) => (d ? new Date(`${d}T12:00`).toLocaleDateString(I18N_LOCALE, { day: "numeric", month: "long", year: "numeric" }) : "");
const mcSeen = (d) => (d ? rgDay(new Date(`${d}T12:00`) / 1000)[0] : "");
const mcHead = (icon, title, text) => `<div class="rg-st">${shIcon(icon)}<div><b>${title}</b>${text ? `<p class="muted small">${text}</p>` : ""}</div></div>`;
/* Un bouton qui attend une réponse : inactif pendant l'échange, de nouveau prêt en cas de refus */
async function mcWait(b, fn) {
  b.disabled = true;
  try { await fn(); } catch (e) { toast(e.message); } finally { if (b.isConnected) b.disabled = false; }
}
/* Les données du compte viennent d'arriver : toute l'app repart avec elles, langue et thème compris */
async function mcBack(hash) {
  try {
    const p = await api("/profile");
    localStorage.setItem("fzLang", p.lang);
    if (p.theme) localStorage.setItem("finanzaTheme", p.theme);
  } catch { /* rien */ }
  location.hash = hash;
  location.reload();
}

/* ---------- créer un compte, se connecter, remplacer un mot de passe oublié ----------
   guide : dans la mise en route, dont le bouton « Continuer » envoie l'inscription. Renvoie la fonction qui envoie le formulaire. */
const MC_PSEUDO = { v: "" };                                 // gardé d'un formulaire à l'autre
function mcForm(box, mode, s, { done, go, guide = false }) {
  const neuf = mode === "inscription", code = mode === "code";
  const lead = neuf ? "Retrouve tes données et tes réglages sur tous tes appareils." : code ? "" : "Tes données et tes réglages reviennent sur cet appareil.";
  box.innerHTML = `${guide ? "" : `<div class="card-h"><h2>${neuf ? "Créer un compte" : code ? "Nouveau mot de passe" : "Se connecter"}</h2><span class="more">Facultatif</span></div>`}
    ${lead ? `<p class="${guide ? "gd-lead" : "muted small"}">${lead}</p>` : ""}
    <form class="${guide ? "gd-form" : "set-form"}" id="mc_f"><label for="mc_p">Pseudo</label><input id="mc_p" minlength="3" maxlength="20" autocomplete="username" autocapitalize="none" spellcheck="false" value="${esc(MC_PSEUDO.v)}" required>
      ${code ? `<label for="mc_c">Code reçu</label><input id="mc_c" maxlength="40" autocomplete="off" spellcheck="false" required>` : ""}
      <label for="mc_m">${code ? "Nouveau mot de passe" : "Mot de passe"}</label><input id="mc_m" type="password" maxlength="200" ${neuf || code ? `minlength="10" autocomplete="new-password" placeholder="10 caractères au moins"` : `autocomplete="current-password"`} required>
      ${neuf ? `<label for="mc_e">E-mail (facultatif)</label><input id="mc_e" type="email" aria-describedby="mc_eh" maxlength="240" autocomplete="email"><p class="muted small" id="mc_eh">Pour récupérer ton compte si tu oublies ton mot de passe.</p>
      <div class="mc-fold">${rgMore("Ce que le serveur peut lire", `${mcSends(s.sends)}<p class="small"><a href="${esc(s.privacy)}" target="_blank" rel="noopener noreferrer">Règles de confidentialité</a></p>`)}</div>
      <label class="al-sw mc-ok"><input type="checkbox" id="mc_a" required> <span>J'accepte que le serveur garde ces informations</span></label>` : ""}
      <div class="actions">${guide && neuf ? "" : `<button class="btn" type="submit">${neuf ? "Créer mon compte" : code ? "Changer le mot de passe" : "Se connecter"}</button>`}
        <button class="btn secondary" type="button" data-mc="${neuf || code ? "connexion" : "inscription"}">${neuf ? "J'ai déjà un compte" : code ? "Se connecter" : "Créer un compte"}</button></div></form>
    ${mode === "connexion" ? `<div class="mc-fold">${rgMore("Mot de passe oublié", `<p class="muted small">Demande un code avec le bouton Support, en donnant ton pseudo. Il arrive à l'e-mail de ton compte ; sans e-mail, crée un nouveau compte.</p>
      <div class="actions"><button class="btn secondary small" type="button" data-mc="code">J'ai reçu un code</button></div>`)}</div>` : ""}`;
  box.querySelectorAll("[data-mc]").forEach((b) => b.addEventListener("click", () => go(b.dataset.mc)));
  const f = $("#mc_f", box);
  $("#mc_p", f).addEventListener("input", (e) => { MC_PSEUDO.v = e.target.value; });
  const envoi = async () => {
    if (!f.reportValidity()) return null;
    const o = { pseudo: $("#mc_p", f).value.trim(), password: $("#mc_m", f).value };
    if (neuf) { o.email = $("#mc_e", f).value.trim(); o.accord = $("#mc_a", f).checked; }
    if (code) o.code = $("#mc_c", f).value;
    return send(`/compte/${mode}`, "POST", o);
  };
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    if (guide && neuf) { $("#gd_ok").click(); return; }
    mcWait(f.querySelector('[type="submit"]'), async () => { const r = await envoi(); if (r) await done(r); });
  });
  return envoi;
}

/* ---------- ce qu'il reste à faire pour que les données suivent le compte ; fin(réponse) quand tout est en place ---------- */
function mcSuite(box, r, fin) {
  const e = r.donnees.etat;
  if (r.souci) toast(r.souci);
  return r.code ? mcCode(box, r, fin) : e === "choix" ? mcChoix(box, r, fin) : e === "secours" ? mcSecours(box, r, fin) : fin(r);
}
function mcCode(box, r, fin) {
  box.innerHTML = `${mcHead("lock", "Ton code de secours", "Il rouvre tes données si tu oublies ton mot de passe. Garde-le ailleurs que sur cet appareil : personne ne peut te le redonner.")}
    <p class="mc-code" translate="no">${r.code.split("-").map((x) => `<span>${esc(x)}</span>`).join("")}</p>
    <div class="actions">${fin ? `<button class="btn" type="button" id="mc_ok">C'est noté</button>` : ""}<button class="btn secondary" type="button" id="mc_cp">Copier</button></div>`;
  $("#mc_cp", box).addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(r.code); toast("Copié."); }
    catch { getSelection().selectAllChildren($(".mc-code", box)); toast("Copie impossible ici : le texte est sélectionné, copie-le avec Ctrl + C."); }
  });
  if (fin) $("#mc_ok", box).addEventListener("click", (e) => mcWait(e.currentTarget, async () => fin(await send("/compte/code-note", "POST"))));
}
function mcChoix(box, r, fin) {
  const vide = r.donnees.vide;                               // le compte n'a encore rien, et les données d'ici suivaient un autre compte
  const go = async (garder) => fin(await send("/compte/choix", "POST", { garder }));
  box.innerHTML = `${mcHead("pc", "Cet appareil contient déjà des données", `<span>${vide ? "Elles viennent d'un autre compte." : "Lesquelles garder ?"}</span> <span>Une sauvegarde est faite avant.</span>`)}
    <div class="actions"><button class="btn" type="button" data-g="compte">${vide ? "Repartir de zéro" : "Celles de mon compte"}</button>
      <button class="btn secondary" type="button" data-g="ordinateur">${vide ? "Les mettre dans ce compte" : "Celles de cet appareil"}</button></div>`;
  $('[data-g="compte"]', box).addEventListener("click", (e) => mcWait(e.currentTarget, () => go("compte")));
  bkConfirm($('[data-g="ordinateur"]', box), vide ? "Confirmer" : "Remplacer celles du compte ?", () => go("ordinateur"));
}
function mcSecours(box, r, fin) {
  const go = async (o) => mcSuite(box, await send("/compte/secours", "POST", o), fin);
  box.innerHTML = `${mcHead("lock", "Entre ton code de secours", "Ton mot de passe a changé : ce code rouvre tes données.")}
    <form class="rg-f mc-sf"><label class="wide">Code de secours<input name="c" maxlength="40" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="XXXX-XXXX-XXXX-XXXX-XXXX-XXXX" required></label>
      <button class="btn" type="submit">Rouvrir mes données</button></form>
    <div class="mc-fold">${rgMore("Je n'ai plus ce code", `<p class="muted small">Personne ne peut rouvrir les données gardées en ligne. Elles seront remplacées par celles de cet appareil.</p>
      <div class="actions"><button class="btn secondary small" type="button" id="mc_zero">Recommencer avec cet appareil</button></div>`)}</div>`;
  const f = $(".mc-sf", box);
  f.addEventListener("submit", (e) => { e.preventDefault(); mcWait(f.querySelector("button"), () => go({ code: f.elements.c.value })); });
  bkConfirm($("#mc_zero", box), "Remplacer définitivement ?", () => go({ recommencer: true }));
}

/* ---------- Réglages › Mon compte ---------- */
async function setMyAccount(pane, mode = "inscription") {
  let s;
  try { s = await api("/compte"); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  if (!s.enabled) { pane.innerHTML = `<section class="card"><p class="empty">Les comptes ne sont pas encore ouverts.</p></section>`; return; }
  if (s.account) { mcIn(pane, s); return; }
  pane.innerHTML = `<section class="card mc"></section>`;
  const box = pane.firstElementChild;
  mcForm(box, mode, s, { go: (m) => setMyAccount(pane, m), done: (r) => mcSuite(box, r, (x) => mcFin(pane, x, mode === "inscription")) });
}
/* Une connexion a pu tout remplacer : l'app repart. Un compte neuf n'a rien changé ici. */
const mcFin = (pane, r, neuf) => (r.donnees.etat === "on" && !neuf ? mcBack("#/reglages/moncompte") : pane.isConnected && mcIn(pane, r));

function mcIn(pane, s) {
  const c = s.account, d = s.donnees, on = d.etat === "on";
  const pw = (id, label, kind) => `<label class="wide">${label}<input id="${id}" type="password" maxlength="200" ${kind === "new" ? `minlength="10" placeholder="10 caractères au moins"` : ""} autocomplete="${kind}-password" required></label>`;
  pane.innerHTML = `<section class="card mc"><div class="card-h"><h2 translate="no">${esc(c.pseudo)}</h2><span class="more">${c.admin ? `<span class="pill gd-ok">Admin</span>` : `<span>Compte créé le</span> <span>${esc(mcDay(c.cree_le))}</span>`}</span></div><div id="mc_d"></div></section>
    ${c.admin ? `<section class="card" id="mc_u"></section>` : ""}
    <section class="card mc">
      ${rgMore("E-mail", `<form class="rg-f" id="mc_ef"><label class="grow">E-mail (facultatif)<input id="mc_e2" type="email" maxlength="240" autocomplete="email" value="${esc(c.email || "")}"></label><button class="btn" type="submit">Enregistrer</button></form>
        <p class="muted small">Pour récupérer ton compte si tu oublies ton mot de passe.</p>`, c.email ? `<span translate="no">${esc(c.email)}</span>` : "Aucun")}
      ${rgMore("Mot de passe", `<form class="rg-f" id="mc_pf"><input type="text" autocomplete="username" value="${esc(c.pseudo)}" hidden>${pw("mc_p1", "Mot de passe actuel", "current")}${pw("mc_p2", "Nouveau mot de passe", "new")}<button class="btn" type="submit">Changer le mot de passe</button></form>
        <p class="muted small">Tes autres appareils te le redemanderont.</p>`)}
      ${on ? rgMore("Code de secours", `<p class="muted small">Il rouvre tes données si tu oublies ton mot de passe. Un nouveau code remplace l'ancien.</p>
        <div class="actions"><button class="btn secondary small" type="button" id="mc_nc">Créer un nouveau code</button></div>`, d.note ? "" : `<span class="mid">À noter</span>`) : ""}
      ${rgMore("Ce que le serveur peut lire", `${mcSends(c)}<p class="small"><a href="${esc(s.privacy)}" target="_blank" rel="noopener noreferrer">Règles de confidentialité</a></p>`)}
      ${on ? rgMore("Retirer mes données", `<p class="muted small">Elles sont effacées du serveur et restent sur tes appareils, qui ne se synchronisent plus.</p>
        <div class="actions"><button class="btn secondary small" type="button" id="mc_rm">Retirer mes données</button></div>`) : ""}
      ${c.admin ? "" : rgMore("Supprimer mon compte", `<p class="muted small">Ton compte est effacé du serveur, avec les données qui y sont gardées. Celles de cet appareil ne changent pas.</p>
        <div class="actions"><button class="btn secondary small" type="button" id="mc_del">Supprimer mon compte</button></div>`)}
      <div class="actions"><button class="btn secondary" type="button" id="mc_out">Se déconnecter</button></div></section>`;
  const box = $("#mc_d", pane), on2 = (id, fn) => { const f = $(id, pane); f.addEventListener("submit", (e) => { e.preventDefault(); mcWait(f.querySelector("button"), fn); }); };
  mcData(pane, box, s);
  on2("#mc_ef", async () => { mcIn(pane, await send("/compte/email", "POST", { email: $("#mc_e2").value })); toast("Enregistré."); });
  on2("#mc_pf", async () => { mcIn(pane, await send("/compte/mot-de-passe", "POST", { ancien: $("#mc_p1").value, nouveau: $("#mc_p2").value })); toast("Mot de passe changé."); });
  if (on) {
    bkConfirm($("#mc_nc", pane), "Remplacer l'ancien ?", () => mcNew(pane, box));
    bkConfirm($("#mc_rm", pane), "Confirmer", async () => { mcIn(pane, await api("/compte/donnees", { method: "DELETE" })); toast("Données retirées du serveur."); });
  }
  $("#mc_out", pane).addEventListener("click", (e) => mcWait(e.currentTarget, async () => { await api("/compte/session", { method: "DELETE" }); await setMyAccount(pane, "connexion"); }));
  if (!c.admin) $("#mc_del", pane).addEventListener("click", (e) => {
    if (confirm(tr("Supprimer définitivement ton compte ?"))) mcWait(e.currentTarget, async () => { await api("/compte", { method: "DELETE" }); toast("Compte supprimé."); await setMyAccount(pane); });
  });
  if (c.admin) mcUsers($("#mc_u", pane), s.admin);
}
async function mcNew(pane, box) {                            // le nouveau code s'affiche en haut, à la place de l'état des données
  mcCode(box, await send("/compte/code-secours", "POST"), (x) => mcIn(pane, x));
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* Où en sont les données du compte. L'écran se remet à jour tout seul en s'ouvrant : aucun bouton à toucher */
function mcData(pane, box, s, passe = true) {
  const d = s.donnees, fin = (r) => mcFin(pane, r);
  if (d.etat === "choix") { mcChoix(box, s, fin); return; }
  if (d.etat === "secours") { mcSecours(box, s, fin); return; }
  if (d.etat !== "on" && d.etat !== "attente") {              // compte ouvert, mais la clé des données n'est pas sur cet appareil
    const ferme = d.etat === "cle";
    box.innerHTML = `${mcHead("alert", ferme ? "Tes données ne s'ouvrent plus ici" : "Tes données restent sur cet appareil", ferme ? "Entre ton mot de passe pour les rouvrir." : "Entre ton mot de passe pour les retrouver sur tes autres appareils.")}
      <form class="rg-f mc-sf"><input type="text" autocomplete="username" value="${esc(s.account.pseudo)}" hidden><label class="grow">Mot de passe<input name="m" type="password" maxlength="200" autocomplete="current-password" required></label>
        <button class="btn" type="submit">${ferme ? "Rouvrir" : "Activer"}</button></form>`;
    const f = $(".mc-sf", box);
    f.addEventListener("submit", (e) => {
      e.preventDefault();
      mcWait(f.querySelector("button"), async () => { const r = await send("/compte/relier", "POST", { password: f.elements.m.value }); await mcSuite(box, r, (x) => mcFin(pane, x, !!r.code)); });
    });
    return;
  }
  const ok = d.etat === "on" && !d.error;
  box.innerHTML = `${mcHead(ok ? "check" : "alert", ok ? "Données synchronisées" : d.etat === "on" ? "Synchronisation en attente" : "Tes données ne sont pas encore arrivées",
      d.error ? esc(d.error) : d.at ? `Dernier passage : ${new Date(d.at * 1000).toLocaleString(I18N_LOCALE, { dateStyle: "short", timeStyle: "short" })}` : "")}
    ${ok ? "" : `<div class="actions"><button class="btn secondary small" type="button" id="mc_now">Réessayer</button></div>`}
    ${ok && !d.note ? `<div class="mc-warn">${shIcon("lock")}<span>Ton code de secours n'est pas encore noté.</span><button class="btn secondary small" type="button" id="mc_n2">Créer un nouveau code</button></div>` : ""}
    <ul class="rg-l rg-sep">${d.appareils.map((a) => `<li><div class="rg-r">${rgDevice(a.nom)}<span class="t"><span translate="no">${esc(a.nom)}</span></span><span class="rg-v">${a.ici ? "Cet appareil" : esc(mcSeen(a.vu))}</span></div></li>`).join("")}</ul>`;
  const now = async () => {
    const r = await send("/compte/donnees/maintenant", "POST"), e = r.donnees.etat;
    if (!box.isConnected || box.querySelector(".mc-code")) return;
    if (!r.account) { toast("Tu as été déconnecté de ton compte. Reconnecte-toi."); await setMyAccount(pane, "connexion"); }
    else if (e !== d.etat) await mcFin(pane, r, d.etat !== "attente");
    else mcData(pane, box, r, false);
  };
  if ($("#mc_now", box)) $("#mc_now", box).addEventListener("click", (e) => mcWait(e.currentTarget, now));
  if ($("#mc_n2", box)) $("#mc_n2", box).addEventListener("click", (e) => mcWait(e.currentTarget, () => mcNew(pane, box)));
  if (passe) now().catch(() => {});
}

/* ---------- admin : qui utilise Finanza, sans aucune donnée ---------- */
async function mcUsers(box, url) {
  const get = (q, page) => api(`/compte/utilisateurs?${new URLSearchParams({ q, page })}`);
  let r, q = "", page = 0, turn = 0, late = 0;
  try { r = await get(q, page); }
  catch (e) { box.innerHTML = `<div class="card-h"><h2>Utilisateurs</h2></div><p class="empty">${esc(e.message)}</p>`; return; }
  if (!box.isConnected) return;
  const n = r.chiffres, land = new Intl.DisplayNames(I18N_LOCALE, { type: "region" }), num = (x) => (x || 0).toLocaleString(I18N_LOCALE);
  const line = (u) => `<li><div class="rg-r">${shIcon("user")}<span class="t"><span translate="no">${esc(u.pseudo)}</span><small translate="no">${esc([u.pays && land.of(u.pays), u.version, u.systeme].filter(Boolean).join(" · "))}</small></span>
    ${u.statut === "suspendu" ? `<span class="rg-v mid">Suspendu</span>` : `<span class="rg-v">${esc(mcSeen(u.vu_le))}</span>`}</div></li>`;
  box.innerHTML = `<div class="card-h"><h2>Utilisateurs</h2><a class="more" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Page admin</a></div>
    <div class="dm-facts">${ouFact("Comptes", num(n.total))}${ouFact("Actifs sur 7 jours", num(n.actifs7))}${ouFact("Nouveaux sur 30 jours", num(n.nouveaux30))}</div>
    ${n.total > 8 ? `<form class="rg-f" role="search"><label class="wide">Rechercher un pseudo<input type="search" maxlength="60" autocomplete="off"></label></form>` : ""}
    <ul class="rg-l rg-sep"></ul><div class="actions" hidden><button class="btn secondary small" type="button">Afficher la suite</button></div>`;
  const list = $("ul", box), more = $(".actions", box), f = $("form", box);
  const show = (x) => {
    list.insertAdjacentHTML("beforeend", x.comptes.map(line).join(""));
    if (!list.children.length) list.innerHTML = `<li><p class="empty">${q ? "Aucun résultat." : "Aucun utilisateur pour l'instant."}</p></li>`;
    more.hidden = x.trouves <= (page + 1) * 50;
  };
  const load = async () => {
    const t = ++turn;
    try {
      const x = await get(q, page);
      if (t !== turn || !box.isConnected) return;            // réponse d'une recherche déjà remplacée
      if (!page) list.innerHTML = "";
      show(x);
    } catch (e) { toast(e.message); }
  };
  if (f) {
    f.addEventListener("submit", (e) => e.preventDefault());
    f.addEventListener("input", (e) => { clearTimeout(late); late = setTimeout(() => { q = e.target.value.trim(); page = 0; load(); }, 250); });
  }
  more.firstElementChild.addEventListener("click", () => { page += 1; load(); });
  show(r);
}

/* ---------- mise en route ---------- */
const MC_GD = {                                              // étape « Compte Finanza », facultative
  async draw(p) {
    const s = await api("/compte");
    p.envoi = null;
    if (s.account) {
      p.innerHTML = `<ul class="gd-checks"><li class="ok">${shIcon("check")}<span><b translate="no">${esc(s.account.pseudo)}</b><small>Tes données et tes réglages suivent ce compte.</small></span></li></ul>`;
      return;
    }
    p.envoi = mcForm(p, "inscription", s, { guide: true, go: () => gdGo("compte") });
  },
  async save(p) {                                            // false : l'étape n'est pas finie
    if (p.code) await send("/compte/code-note", "POST");
    if (!p.envoi) return true;
    const r = await p.envoi();
    if (!r) return false;
    p.envoi = null;
    if (r.souci) toast(r.souci);
    if (!r.code) return true;
    p.code = true; mcCode(p, r, null);
    return false;
  },
};
/* « Déjà un compte » : ses données remplissent toutes les étapes */
async function mcGuide(p, mode = "connexion") {
  const s = await api("/compte");
  if (!p.isConnected) return;
  const fin = (r) => (r.donnees.etat === "on" ? mcBack("#/") : gdOpen());
  if (s.account && ["choix", "secours"].includes(s.donnees.etat)) { mcSuite(p, s, fin); return; }
  mcForm(p, mode, s, { guide: true, go: (m) => (m === "inscription" ? gdGo("finanza") : mcGuide(p, m)), done: (r) => mcSuite(p, r, fin) });
}
