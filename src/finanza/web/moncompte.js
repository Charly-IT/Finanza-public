/* Finanza : Réglages › Mon compte. Compte facultatif, sans aucune donnée financière. Préfixe mc. */

const MC_INFOS = { langue: "Langue", pays: "Pays", version: "Version de Finanza", systeme: "Système" };
function mcSends(o) {                                        // montre exactement ce qui part
  const v = { ...o, langue: I18N_NAMES[o.langue] || o.langue };
  return `<dl class="mc-dl">${Object.entries(MC_INFOS).filter(([k]) => v[k]).map(([k, l]) => `<div><dt>${l}</dt><dd>${esc(v[k])}</dd></div>`).join("")}</dl>`;
}
const mcDay = (d) => (d ? new Date(`${d}T12:00`).toLocaleDateString(I18N_LOCALE, { day: "numeric", month: "long", year: "numeric" }) : "");

async function setMyAccount(pane, mode = "inscription") {
  let s;
  try { s = await api("/compte"); } catch (e) { pane.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  if (!pane.isConnected) return;
  if (!s.enabled) { pane.innerHTML = `<section class="card"><p class="empty">Les comptes ne sont pas encore ouverts.</p></section>`; return; }
  if (s.account) return mcIn(pane, s);
  const neuf = mode === "inscription", code = mode === "code";
  pane.innerHTML = `<section class="card mc"><div class="card-h"><h2>${neuf ? "Créer un compte" : code ? "Nouveau mot de passe" : "Se connecter"}</h2><span class="more">Facultatif</span></div>
    <p class="muted small">Finanza marche entièrement sans compte. Tes finances restent sur cet ordinateur dans tous les cas.</p>
    <form class="set-form" id="mc_f"><label for="mc_p">Pseudo</label><input id="mc_p" minlength="3" maxlength="20" autocomplete="username" autocapitalize="none" spellcheck="false" required>
      ${neuf ? `<label for="mc_e">E-mail (facultatif)</label><input id="mc_e" type="email" aria-describedby="mc_eh" maxlength="240" autocomplete="email"><p class="muted small" id="mc_eh">Seul moyen de récupérer ton compte si tu oublies ton mot de passe.</p>` : ""}
      ${code ? `<label for="mc_c">Code reçu</label><input id="mc_c" maxlength="40" autocomplete="off" spellcheck="false" required>` : ""}
      <label for="mc_m">Mot de passe</label><input id="mc_m" type="password" maxlength="200" ${neuf || code ? `minlength="10" autocomplete="new-password" placeholder="10 caractères au moins"` : `autocomplete="current-password"`} required>
      ${neuf ? `<details class="mc-see"><summary>Voir ce qui est envoyé avec le pseudo</summary>${mcSends(s.sends)}<p class="muted small">S'y ajoutent le jour d'inscription et le jour de dernière activité.</p></details>
      <label class="al-sw mc-ok"><input type="checkbox" id="mc_a" required> J'accepte que ces informations soient gardées</label>
      <p class="small"><a href="${esc(s.privacy)}" target="_blank" rel="noopener noreferrer">Règles de confidentialité</a></p>` : ""}
      <div class="actions"><button class="btn" type="submit">${neuf ? "Créer mon compte" : code ? "Changer le mot de passe" : "Se connecter"}</button>
        <button class="btn secondary" type="button" data-mc="${neuf ? "connexion" : "inscription"}">${neuf ? "J'ai déjà un compte" : "Créer un compte"}</button>
        ${mode === "connexion" ? `<button class="btn secondary" type="button" data-mc="code">J'ai un code</button>` : ""}</div></form>
    ${mode === "connexion" ? `<p class="muted small">Mot de passe oublié : demande un code avec le bouton Support, en donnant ton pseudo. Il arrive à l'e-mail de ton compte ; sans e-mail, crée un nouveau compte.</p>` : ""}</section>`;
  pane.querySelectorAll("[data-mc]").forEach((b) => b.addEventListener("click", () => setMyAccount(pane, b.dataset.mc)));
  const f = $("#mc_f"), go = f.querySelector('[type="submit"]');
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    go.disabled = true;
    const o = { pseudo: $("#mc_p").value.trim(), password: $("#mc_m").value };
    if (neuf) { o.email = $("#mc_e").value.trim(); o.accord = $("#mc_a").checked; }
    if (code) o.code = $("#mc_c").value;
    try { const r = await send(`/compte/${mode}`, "POST", o); if (pane.isConnected) mcIn(pane, r); toast(neuf ? "Compte créé." : "Connexion réussie."); }
    catch (err) { toast(err.message); go.disabled = false; }
  });
}

function mcIn(pane, s) {
  const c = s.account;
  pane.innerHTML = `<section class="card mc"><div class="card-h"><h2>${esc(c.pseudo)}</h2><span class="more"><span>Compte créé le</span> <span>${esc(mcDay(c.cree_le))}</span></span></div>
    <form class="set-form" id="mc_ef"><label for="mc_e2">E-mail (facultatif)</label><input id="mc_e2" type="email" maxlength="240" autocomplete="email" value="${esc(c.email || "")}">
      <div class="actions"><button class="btn" type="submit">Enregistrer</button><button class="btn secondary" type="button" id="mc_out">Se déconnecter</button></div></form></section>
    <section class="card mc"><div class="card-h"><h2>Ce que ton compte contient</h2></div>${mcSends(c)}
      <p class="muted small">Mis à jour une fois par jour quand Finanza est ouvert. Aucun montant, aucun compte, aucun nom de banque n'est envoyé.</p>
      <p class="small"><a href="${esc(s.privacy)}" target="_blank" rel="noopener noreferrer">Règles de confidentialité</a></p></section>
    <section class="card mc"><div class="card-h"><h2>Supprimer mon compte</h2></div><p class="muted small">Ton compte est effacé du serveur. Tes données sur cet ordinateur ne changent pas.</p>
      <div class="actions"><button class="btn secondary" type="button" id="mc_del">Supprimer mon compte</button></div></section>`;
  $("#mc_ef").addEventListener("submit", async (e) => { e.preventDefault(); try { mcIn(pane, await send("/compte/email", "POST", { email: $("#mc_e2").value })); toast("Enregistré."); } catch (err) { toast(err.message); setMyAccount(pane, "connexion"); } });
  $("#mc_out").addEventListener("click", async () => { try { await api("/compte/session", { method: "DELETE" }); setMyAccount(pane, "connexion"); } catch (err) { toast(err.message); } });
  $("#mc_del").addEventListener("click", async () => {
    if (!confirm(tr("Supprimer définitivement ton compte ?"))) return;
    try { await api("/compte", { method: "DELETE" }); toast("Compte supprimé."); setMyAccount(pane); } catch (err) { toast(err.message); setMyAccount(pane, "connexion"); }
  });
}
