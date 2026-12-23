/* Finanza : Réglages › Comptes › Connexion bancaire (Enable Banking). Préfixe bk2. */

const BK2_COUNTRIES = [["FR", "France"], ["BE", "Belgique"], ["LU", "Luxembourg"], ["DE", "Allemagne"], ["ES", "Espagne"], ["IT", "Italie"],
  ["NL", "Pays-Bas"], ["PT", "Portugal"], ["AT", "Autriche"], ["IE", "Irlande"], ["FI", "Finlande"], ["SE", "Suède"], ["DK", "Danemark"],
  ["NO", "Norvège"], ["PL", "Pologne"], ["EE", "Estonie"], ["LV", "Lettonie"], ["LT", "Lituanie"]];

/* Un compte que la banque vient d'apporter est peut-être déjà noté à la main : tant qu'on ne sait pas, il compterait deux fois. */
function bk2Same(list) {
  if (!list.length) return "";
  const twin = (x) => x.old.filter((o) => o.type === x.type).sort((a, b) => Math.abs((a.balance || 0) - (x.balance || 0)) - Math.abs((b.balance || 0) - (x.balance || 0)))[0];
  return `<div class="bk2-same"><h3 class="cd-h3">Est-ce le même compte ?</h3>
    <p class="muted small">Tu avais déjà noté un compte à la main. Si ta banque vient d'ajouter le même, réunis-les : il garde son nom et son historique, et n'est plus compté deux fois.</p>
    <ul class="list">${list.map((x) => `<li data-id="${esc(x.id)}"><span class="t">${esc(x.name)}<small>${esc(x.bank)}${x.balance == null ? "" : ` · ${cdMoney(x.balance)}`}</small></span>
      <span class="r"><select class="bu-sel" aria-label="Est-ce le même compte ?">${x.old.map((o) => `<option value="${esc(o.id)}" ${o === twin(x) ? "selected" : ""}>Le même que ${esc(o.name)}</option>`).join("")}
        <option value="" ${twin(x) ? "" : "selected"}>Un autre compte</option></select><button class="btn small" type="button">Valider</button></span></li>`).join("")}</ul></div>`;
}

async function bk2Section(box, done) {
  let s;
  try { s = await api("/bank"); } catch { box.remove(); return; }
  if (!s.configured) {
    box.innerHTML = `<div class="card-h"><h2>Connexion bancaire</h2></div>
      <p class="muted small bu-intro">Relie tes comptes courants et livrets : soldes et opérations se mettent à jour tout seuls, en lecture seule.
        Finanza passe par <b>Enable Banking</b>, un service agréé d'accès aux comptes (DSP2), gratuit pour relier tes propres comptes.
        Ton identifiant et ton mot de passe de banque ne passent jamais par Finanza : tu les donnes sur le site de ta banque.</p>
      ${s.lost ? `<p class="neg small">La clé enregistrée n'est pas lisible sur ce PC : relie à nouveau ton application.</p>` : ""}
      <details class="bk2-how"><summary>Créer ton application Enable Banking (5 minutes, une seule fois)</summary>
        <ol>
          <li>Crée un compte gratuit sur <a href="https://enablebanking.com/sign-in/" target="_blank" rel="noopener">enablebanking.com</a>,
            puis ajoute une application dans <a href="https://enablebanking.com/cp/applications" target="_blank" rel="noopener">Applications</a>.</li>
          <li>Choisis l'environnement <b>Production</b>, un nom au choix, et comme adresse de retour (redirect URL) :
            <code class="bk2-url">${esc(s.return_url)}</code> <button class="btn secondary small" type="button" id="bk2_cp">Copier</button></li>
          <li>Laisse le site créer la clé privée : un fichier <b>.pem</b> se télécharge.</li>
          <li>Active l'application en reliant <b>tes propres comptes</b> (accès restreint, gratuit).</li>
          <li>Copie ici l'identifiant de l'application et le fichier .pem.</li>
        </ol></details>
      <form class="cd-form bk2-f" id="bk2_f" autocomplete="off">
        <label>Identifiant de l'application<input id="bk2_id" placeholder="12345678-1234-1234-1234-123456789012" spellcheck="false" required></label>
        <label class="btn secondary bk-file">${shIcon("up")}<span id="bk2_fn">Choisir le fichier .pem</span><input type="file" id="bk2_pem" accept=".pem,.key,.txt" hidden></label>
        <button class="btn" type="submit">Relier</button></form>
      <p class="muted small">La clé reste chiffrée sur ce PC. Elle ne permet que de lire tes comptes.</p>`;
    let pem = "";
    box.querySelector("#bk2_cp").addEventListener("click", () => navigator.clipboard.writeText(s.return_url).then(() => toast("Adresse copiée.")));
    box.querySelector("#bk2_pem").addEventListener("change", async (e) => {
      const f = e.target.files[0];
      if (!f) return;
      pem = await f.text();
      box.querySelector("#bk2_fn").textContent = f.name;
    });
    box.querySelector("#bk2_f").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!pem) { toast("Choisis le fichier .pem."); return; }
      const btn = e.target.querySelector("button[type=submit]");
      btn.disabled = true;
      try { await send("/bank/config", "POST", { app_id: box.querySelector("#bk2_id").value, pem }); toast("Application reliée."); bk2Section(box, done); }
      catch (err) { toast(err.message); btn.disabled = false; }
    });
    return;
  }
  const soon = (d) => d && d <= new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);
  box.innerHTML = `<div class="card-h"><h2>Connexion bancaire</h2><span class="more">${esc(s.app_name || "Enable Banking")}</span></div>
    ${bk2Same(s.same)}
    ${s.sessions.length ? `<ul class="list bk2-ses">${s.sessions.map((x) => `<li data-id="${esc(x.id)}" data-bank="${esc(x.bank)}" data-country="${esc(x.country)}">
        <span class="t">${esc(x.bank)}<small>${x.accounts.map(esc).join(", ") || "aucun compte"}${x.until ? ` · ${x.ended ? `<span class="neg">accord terminé</span>` : `accord jusqu'au ${cdDate(x.until)}`}` : ""}</small></span>
        <span class="r">${x.ended || soon(x.until) ? `<button class="btn secondary small" type="button" data-renew>Renouveler</button>` : ""}
          <button class="icon-btn" type="button" data-del aria-label="Retirer ${esc(x.bank)}">${shIcon("trash")}</button></span></li>`).join("")}</ul>
      <p class="muted small">${s.last_sync ? `Dernière lecture : ${new Date(s.last_sync).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}. ` : ""}Lecture toutes les 6 heures.
        ${s.error ? `<br><span class="neg">${esc(s.error)}</span>` : ""}</p>
      <div class="actions"><button class="btn secondary small" type="button" id="bk2_sync">${shIcon("sync")}Actualiser maintenant</button></div>` : ""}
    <h3 class="cd-h3">${s.sessions.length ? "Ajouter une banque" : "Choisis ta banque"}</h3>
    <form class="cd-form bk2-add" id="bk2_add" autocomplete="off">
      <label>Pays<select id="bk2_c" class="bu-sel">${BK2_COUNTRIES.map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select></label>
      <label>Banque<input id="bk2_b" list="bk2_bl" placeholder="Chargement…" required><datalist id="bk2_bl"></datalist></label>
      <button class="btn" type="submit">Se connecter</button></form>
    <div id="bk2_go"></div>
    <p class="actions"><button class="btn secondary small" type="button" id="bk2_forget">Oublier l'application</button></p>`;
  const again = () => { bk2Section(box, done); if (done) done(); };
  if (s.same.length && box.closest("details")) box.closest("details").open = true;
  box.querySelectorAll(".bk2-same li").forEach((li) => li.querySelector("button").addEventListener("click", async (e) => {
    const old = li.querySelector("select").value;
    e.currentTarget.disabled = true;
    try { await send("/bank/same", "POST", { id: li.dataset.id, old }); toast(old ? "Comptes réunis." : "C'est noté."); again(); } catch (err) { toast(err.message); again(); }
  }));
  const loadBanks = async () => {
    const inp = box.querySelector("#bk2_b");
    inp.placeholder = "Chargement…";
    try {
      const list = await api(`/bank/banks?country=${box.querySelector("#bk2_c").value}`);
      box.querySelector("#bk2_bl").innerHTML = list.map((b) => `<option value="${esc(b.name)}">`).join("");
      inp.placeholder = `${list.length} banques, tape le nom`;
    } catch (err) { inp.placeholder = "Liste indisponible"; toast(err.message); }
  };
  box.querySelector("#bk2_c").addEventListener("change", loadBanks);
  loadBanks();
  const go = async (bankName, country) => {
    const pane = box.querySelector("#bk2_go");
    let r;
    try { r = await send("/bank/start", "POST", { bank: bankName, country, origin: location.origin }); } catch (err) { toast(err.message); return; }
    const before = s.sessions.map((x) => `${x.id}${x.until}`).join();
    pane.innerHTML = `<div class="bu-pv"><p>Donne ton accord sur le site de <b>${esc(bankName)}</b>. Finanza se met à jour quand tu reviens.</p>
      <div class="actions"><a class="btn" href="${esc(r.url)}" target="_blank" rel="noopener">Ouvrir le site de ma banque</a></div>
      <p class="muted small">Si Finanza ne se met pas à jour tout seul, colle ici l'adresse de la dernière page ouverte après ton accord :</p>
      <form class="cd-form bk2-paste" id="bk2_pf"><input id="bk2_pu" placeholder="https://…" spellcheck="false" required><button class="btn secondary" type="submit">Valider</button></form></div>`;
    pane.querySelector("#bk2_pf").addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await send("/bank/finish", "POST", { url: pane.querySelector("#bk2_pu").value.trim() }); toast("Banque reliée."); again(); } catch (err) { toast(err.message); }
    });
    const t0 = Date.now();
    const poll = setInterval(async () => {
      if (!document.body.contains(pane) || Date.now() - t0 > 15 * 60000) { clearInterval(poll); return; }
      try {
        const n = await api("/bank");
        if (n.sessions.map((x) => `${x.id}${x.until}`).join() !== before) { clearInterval(poll); toast("Banque reliée."); again(); }
      } catch { /* hors ligne : on réessaie */ }
    }, 3000);
  };
  box.querySelector("#bk2_add").addEventListener("submit", (e) => { e.preventDefault(); go(box.querySelector("#bk2_b").value.trim(), box.querySelector("#bk2_c").value); });
  box.querySelectorAll(".bk2-ses li").forEach((li) => {
    li.querySelector("[data-del]").addEventListener("click", (e) => bkConfirm(e.currentTarget, "Retirer", async () => {
      try { await api(`/bank/sessions/${encodeURIComponent(li.dataset.id)}`, { method: "DELETE" }); toast("Banque retirée. Les comptes restent, en saisie manuelle."); again(); }
      catch (err) { toast(err.message); }
    }));
    const rn = li.querySelector("[data-renew]");
    if (rn) rn.addEventListener("click", () => go(li.dataset.bank, li.dataset.country));
  });
  const sy = box.querySelector("#bk2_sync");
  if (sy) sy.addEventListener("click", async () => {
    sy.disabled = true;
    try { const r = await send("/bank/sync", "POST"); toast(r.error ? r.error : `${r.added} nouvelle${r.added > 1 ? "s" : ""} opération${r.added > 1 ? "s" : ""}.`); again(); }
    catch (err) { toast(err.message); sy.disabled = false; }
  });
  box.querySelector("#bk2_forget").addEventListener("click", (e) => bkConfirm(e.currentTarget, "Confirmer", async () => {
    try { await api("/bank/config", { method: "DELETE" }); toast("Application oubliée."); again(); } catch (err) { toast(err.message); }
  }));
}
