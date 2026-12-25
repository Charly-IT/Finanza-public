/* Finanza : Réglages › Finary et Interactive Brokers, deux services qui tiennent des comptes à jour, en lecture seule. Préfixe se. */

const SE_FEED = { finary: "Tenu à jour par Finary.", ibkr: "Tenu à jour par Interactive Brokers." };
const seWhen = (t) => new Date(t * 1000).toLocaleString(I18N_LOCALE, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const seState = (v) => (v === "check" ? ["À vérifier", "mid"] : [v ? "Relié" : "Non relié"]);

/* Un compte qui vient d'arriver est peut-être déjà là, noté à la main ou donné par la banque */
function seSame(box, list, again) {
  if (!list.length) return;
  box.insertAdjacentHTML("afterbegin", bk2Same(list, "Un compte vient d'arriver, et un autre du même genre est déjà là. Si c'est le même, réunis-les : il ne sera plus compté deux fois."));
  box.querySelectorAll(".bk2-same li").forEach((li) => li.querySelector("button").addEventListener("click", (e) => mcWait(e.currentTarget, async () => {
    const old = li.querySelector("select").value;
    await send("/feeds/same", "POST", { id: li.dataset.id, old });
    toast(old ? "Comptes réunis." : "C'est noté.");
    again();
  })));
}
const seRows = (list) => (list.length ? `<ul class="rg-l">${list.map((a) => `<li><button class="rg-r" type="button" data-acc="${esc(a.id)}">${shIcon("wallet")}<span class="t" translate="no">${esc(a.name)}</span>
  ${a.institution ? `<span class="rg-v" translate="no">${esc(a.institution)}</span>` : ""}${shIcon("next")}</button></li>`).join("")}</ul>` : "");
const seOpen = (box, again) => box.querySelectorAll("[data-acc]").forEach((b) => b.addEventListener("click", () => cdAccount(b.dataset.acc, again)));

/* ---------- Finary ---------- */
async function setFinary(pane) {
  let s;
  try { [s] = await Promise.all([api("/finary"), cdProfile()]); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  const again = () => { if (pane.isConnected) setFinary(pane); };
  pane.innerHTML = `<section class="card" id="se_b"></section>`;
  const box = $("#se_b");
  if (!s.on) {
    box.innerHTML = `<p>Comptes, titres et prix de revient se mettent à jour tout seuls, en lecture seule. Tu te connectes sur la page de Finary : ton mot de passe ne passe jamais par Finanza.</p>
      ${s.lost || s.error ? `<p class="neg small">${s.lost ? "La connexion à Finary a expiré : reconnecte-toi." : esc(s.error)}</p>` : ""}
      <div class="actions"><button class="btn" type="button" id="se_go">Se connecter à Finary</button></div><div id="se_link"></div>`;
    $("#se_go").addEventListener("click", (e) => mcWait(e.currentTarget, async () => {
      const r = await send("/finary/start", "POST", { origin: location.origin }), link = $("#se_link");
      $("#se_go").parentElement.hidden = true;
      link.innerHTML = `<div class="bu-pv"><p>Donne ton accord sur la page de Finary. Finanza se met à jour quand tu reviens.</p>
        <div class="actions"><a class="btn" href="${esc(r.url)}" target="_blank" rel="noopener">Ouvrir la page de Finary</a>${shHere(r.url)}</div></div>`;
      const t0 = Date.now(), poll = setInterval(async () => {
        if (!link.isConnected || Date.now() - t0 > 15 * 60000) { clearInterval(poll); return; }
        try { if ((await api("/finary")).on) { clearInterval(poll); toast("Finary est relié."); again(); } } catch { /* hors ligne : on réessaie */ }
      }, 3000);
    }));
    return;
  }
  box.innerHTML = `${seRows(s.accounts) || `<p class="muted">Aucun compte lu pour l'instant.</p>`}
    ${s.error ? `<p class="neg small">${esc(s.error)}</p>` : ""}
    <p class="muted small">${s.last_sync ? `<span>Dernière lecture : ${seWhen(s.last_sync)}.</span> ` : ""}<span>Lecture toutes les heures.</span></p>
    <div class="actions"><button class="btn secondary small" type="button" id="se_sync">${shIcon("sync")}<span>Actualiser maintenant</span></button>
      <button class="btn secondary small" type="button" id="se_off">Déconnecter</button></div>
    ${s.off.length ? rgMore("Comptes écartés", `<ul class="rg-l">${s.off.map((x) => `<li><div class="rg-r"><span class="t" translate="no">${esc(x.name)}</span><button class="btn secondary small" type="button" data-key="${esc(x.key)}">Reprendre</button></div></li>`).join("")}</ul>`, String(s.off.length)) : ""}`;
  seSame(box, s.same, again);
  seOpen(box, again);
  $("#se_sync").addEventListener("click", (e) => mcWait(e.currentTarget, async () => { await send("/finary/sync", "POST"); toast("Comptes à jour."); again(); }));
  box.querySelectorAll("[data-key]").forEach((b) => b.addEventListener("click", () => mcWait(b, async () => { await send("/finary/again", "POST", { key: b.dataset.key }); again(); })));
  bkConfirm($("#se_off"), "Confirmer", async () => { await api("/finary", { method: "DELETE" }); toast("Finary est déconnecté. Les comptes restent, en saisie manuelle."); again(); });
}

/* ---------- Interactive Brokers ---------- */
async function setIbkr(pane) {
  let s;
  try { [s] = await Promise.all([api("/ibkr"), cdProfile()]); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  const again = () => { if (pane.isConnected) setIbkr(pane); };
  const form = `<form class="rg-f" id="se_f" autocomplete="off"><label>Jeton<input id="se_t" inputmode="numeric" maxlength="60" spellcheck="false" placeholder="Suite de chiffres" required></label>
      <label>Numéro de la requête<input id="se_q" inputmode="numeric" maxlength="20" spellcheck="false" placeholder="Suite de chiffres" required></label><button class="btn" type="submit">Relier</button></form>`;
  const file = `<p class="muted small">Un relevé Flex au format XML, téléchargé depuis ton espace client.</p>
    <div class="actions"><label class="btn secondary small bk-file">${shIcon("up")}<span>Choisir le fichier</span><input type="file" id="se_x" accept=".xml,text/xml" hidden></label></div>`;
  pane.innerHTML = `<section class="card" id="se_b"></section>`;
  const box = $("#se_b");
  box.innerHTML = s.on ? `${seRows(s.accounts)}
    ${s.error ? `<p class="neg small">${esc(s.error)}</p>` : ""}
    <p class="muted small">${s.last_sync ? `<span>Dernière lecture : ${seWhen(s.last_sync)}.</span> ` : ""}<span>Un relevé par jour.</span></p>
    <div class="actions"><button class="btn secondary small" type="button" id="se_sync">${shIcon("sync")}<span>Actualiser maintenant</span></button>
      <button class="btn secondary small" type="button" id="se_off">Déconnecter</button></div>
    ${rgMore("Remplacer le jeton", form)}${rgMore("Importer un relevé", file)}`
    : `<p>Positions, espèces, opérations et dividendes, en lecture seule : le jeton ne permet que de télécharger des relevés, ni ordre ni virement.</p>
      ${s.lost ? `<p class="neg small">Le jeton enregistré n'est pas lisible sur ce PC : saisis-le à nouveau.</p>` : ""}${seRows(s.accounts)}
      <ol class="rg-steps">
        <li><b>Crée la requête</b><p>Dans ton espace client, menu « Performance et rapports », puis « Flex Queries » : ajoute une « Activity Flex Query » au format XML, sur les 365 derniers jours, avec les sections Account Information, Cash Report, Cash Transactions, Open Positions et Trades. Note son numéro.</p></li>
        <li><b>Crée le jeton</b><p>Menu « Paramètres », puis « Flex Web Service » : coche le service et génère un jeton valable un an.</p></li>
        <li><b>Donne-les à Finanza</b>${form}<p>Ils restent chiffrés sur ce PC.</p></li></ol>
      ${rgMore("Importer un relevé", file)}`;
  seSame(box, s.same, again);
  seOpen(box, again);
  $("#se_f").addEventListener("submit", (e) => {
    e.preventDefault();
    const b = e.target.querySelector("button"), old = b.textContent;
    b.textContent = tr("Lecture du relevé…");
    mcWait(b, async () => {
      try { await send("/ibkr", "PUT", { token: $("#se_t").value, query: $("#se_q").value }); toast("Interactive Brokers est relié."); again(); }
      finally { b.textContent = old; }
    });
  });
  $("#se_x").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    try { await send("/ibkr/file", "POST", { data: buB64(await f.arrayBuffer()) }); toast("Relevé importé."); again(); } catch (err) { toast(err.message); e.target.value = ""; }
  });
  if (!s.on) return;
  $("#se_sync").addEventListener("click", (e) => mcWait(e.currentTarget, async () => { await send("/ibkr/sync", "POST"); toast("Compte à jour."); again(); }));
  bkConfirm($("#se_off"), "Confirmer", async () => { await api("/ibkr", { method: "DELETE" }); toast("Interactive Brokers est déconnecté. Les comptes restent, en saisie manuelle."); again(); });
}
