/* Finanza : Réglages › Banque (Enable Banking), aussi proposé dans la mise en route. Préfixe bk2. */

const BK2_COUNTRIES = [["FR", "France"], ["BE", "Belgique"], ["LU", "Luxembourg"], ["DE", "Allemagne"], ["ES", "Espagne"], ["IT", "Italie"],
  ["NL", "Pays-Bas"], ["PT", "Portugal"], ["AT", "Autriche"], ["IE", "Irlande"], ["FI", "Finlande"], ["SE", "Suède"], ["DK", "Danemark"],
  ["NO", "Norvège"], ["PL", "Pologne"], ["EE", "Estonie"], ["LV", "Lettonie"], ["LT", "Lituanie"]];

/* Un compte que la banque vient d'apporter est peut-être déjà là : tant qu'on ne sait pas, il compterait deux fois. */
function bk2Same(list, why = "Tu avais déjà un compte de ce genre. Si ta banque vient d'ajouter le même, réunis-les : il garde son nom et son historique, et n'est plus compté deux fois.") {
  if (!list.length) return "";
  const twin = (x) => x.old.filter((o) => o.type === x.type).sort((a, b) => Math.abs((a.balance || 0) - (x.balance || 0)) - Math.abs((b.balance || 0) - (x.balance || 0)))[0];
  return `<div class="bk2-same"><div class="card-h"><h2>Est-ce le même compte ?</h2></div>
    <p class="muted small">${why}</p>
    <ul class="list">${list.map((x) => `<li data-id="${esc(x.id)}"><span class="t">${esc(x.name)}<small>${esc(x.bank)}${x.balance == null ? "" : ` · ${cdMoney(x.balance)}`}</small></span>
      <span class="r"><select class="bu-sel" aria-label="Est-ce le même compte ?">${x.old.map((o) => `<option value="${esc(o.id)}" ${o === twin(x) ? "selected" : ""}>Le même que ${esc(o.name)}</option>`).join("")}
        <option value="" ${twin(x) ? "" : "selected"}>Un autre compte</option></select><button class="btn small" type="button">Valider</button></span></li>`).join("")}</ul></div>`;
}

async function bk2Section(box, done) {
  let s;
  try { s = await api("/bank"); } catch { box.remove(); return; }
  /* La banque était déjà reliée par une autre installation de ce PC : un bouton suffit, sans nouvel accord */
  const old = s.resume.length ? `<div class="card-h"><h2>Déjà reliée sur ce PC</h2></div>
    <ul class="rg-l">${s.resume.map((x) => `<li><div class="rg-r">${shIcon("bank")}<span class="t"><span translate="no">${esc(x.bank)}</span>${x.until ? `<small>accord jusqu'au ${cdDate(x.until)}</small>` : ""}</span></div></li>`).join("")}</ul>
    <div class="actions"><button class="btn" type="button" id="bk2_rs">Reprendre cette liaison</button></div>` : "";
  const resume = () => {
    const b = box.querySelector("#bk2_rs");
    if (b) b.addEventListener("click", () => mcWait(b, async () => {
      try { await send("/bank/resume", "POST"); toast("Banque reliée."); if (done) done(); } finally { bk2Section(box, done); }
    }));
  };
  if (!s.configured) {
    const steps = `<p>Soldes et opérations se mettent à jour tout seuls, en lecture seule. Ton mot de passe de banque ne passe jamais par Finanza : tu le donnes sur le site de ta banque.</p>
      ${s.lost ? `<p class="neg small">La clé enregistrée n'est pas lisible sur ce PC : relie à nouveau ton application.</p>` : ""}
      <ol class="rg-steps">
        <li><b>Crée un compte sur Enable Banking</b><p>Un service agréé d'accès aux comptes (DSP2), gratuit pour relier les tiens.</p>
          <a class="btn secondary small" href="https://enablebanking.com/sign-in/" target="_blank" rel="noopener">Ouvrir Enable Banking</a></li>
        <li><b>Ajoute une application</b><p>Dans <a href="https://enablebanking.com/cp/applications" target="_blank" rel="noopener">Applications</a>, choisis l'environnement « Production », un nom au choix, et colle cette adresse de retour (redirect URL) :</p>
          <span class="rg-copy"><code>${esc(s.return_url)}</code><button class="btn secondary small" type="button" id="bk2_cp">Copier</button></span>
          <p>Un fichier .pem se télécharge. Active ensuite l'application en reliant tes propres comptes.</p></li>
        <li><b>Donne le fichier .pem à Finanza</b>
          <form class="rg-f" id="bk2_f" autocomplete="off"><label class="btn secondary bk-file">${shIcon("up")}<span id="bk2_fn">Choisir le fichier .pem</span><input type="file" id="bk2_pem" accept=".pem,.key,.txt" hidden></label>
            <label class="wide" id="bk2_idl" hidden>Identifiant de l'application<input id="bk2_id" placeholder="12345678-1234-1234-1234-123456789012" spellcheck="false" required></label>
            <button class="btn" type="submit" hidden>Relier</button></form>
          <p>Il reste chiffré sur ce PC et ne permet que de lire tes comptes.</p></li></ol>`;
    box.innerHTML = old ? old + rgMore("Relier une autre application", steps) : steps;
    resume();
    let pem = "";
    const f = box.querySelector("#bk2_f"), go = f.querySelector("button[type=submit]"), id = box.querySelector("#bk2_id");
    box.querySelector("#bk2_cp").addEventListener("click", () => navigator.clipboard.writeText(s.return_url).then(() => toast("Adresse copiée.")));
    box.querySelector("#bk2_pem").addEventListener("change", async (e) => {
      const x = e.target.files[0];
      if (!x) return;
      pem = await x.text();
      const fn = box.querySelector("#bk2_fn");
      fn.setAttribute("translate", "no"); fn.textContent = x.name;
      id.value = (x.name.match(/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/i) || [id.value])[0];      // Enable Banking nomme le fichier avec l'identifiant
      box.querySelector("#bk2_idl").hidden = go.hidden = false;
      (id.value ? go : id).focus();
    });
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!pem) { toast("Choisis le fichier .pem."); return; }
      go.disabled = true;
      try { await send("/bank/config", "POST", { app_id: id.value, pem }); toast("Application reliée."); bk2Section(box, done); }
      catch (err) { toast(err.message); go.disabled = false; }
    });
    return;
  }
  const soon = (d) => d && d <= new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);
  const home = (state.profile || {}).country, add = `<form class="rg-f" id="bk2_add" autocomplete="off">
      <label>Pays<select id="bk2_c">${BK2_COUNTRIES.map(([k, l]) => `<option value="${k}" ${k === home ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <label class="grow">Banque<input id="bk2_b" list="bk2_bl" placeholder="Chargement…" required><datalist id="bk2_bl"></datalist></label>
      <button class="btn" type="submit">Se connecter</button></form>`;
  box.innerHTML = `${bk2Same(s.same)}
    ${s.sessions.length ? `<ul class="rg-l">${s.sessions.map((x) => `<li data-ses="${esc(x.id)}" data-bank="${esc(x.bank)}" data-country="${esc(x.country)}"><div class="rg-r">${shIcon("bank")}
        <span class="t"><span translate="no">${esc(x.bank)}</span><small>${x.accounts.length ? `<span translate="no">${x.accounts.map(esc).join(", ")}</span>` : "<span>aucun compte</span>"}${x.until ? ` · <span ${x.ended ? `class="neg"` : ""}>${x.ended ? "accord terminé" : `accord jusqu'au ${cdDate(x.until)}`}</span>` : ""}</small></span>
        ${x.ended || soon(x.until) ? `<button class="btn small" type="button" data-renew>Renouveler</button>` : ""}
        <button class="icon-btn" type="button" data-del aria-label="Retirer ${esc(x.bank)}">${shIcon("trash")}</button></div></li>`).join("")}</ul>
      <div id="bk2_go"></div>
      ${s.error ? `<p class="neg small">${esc(s.error)}</p>` : ""}
      <p class="muted small">${s.last_sync ? `Dernière lecture : ${new Date(s.last_sync).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}. ` : ""}Lecture toutes les 6 heures.</p>
      <div class="actions"><button class="btn secondary small" type="button" id="bk2_sync">${shIcon("sync")}Actualiser maintenant</button></div>
      ${rgMore("Ajouter une banque", add)}` : `${old}<div class="card-h"><h2>Choisis ta banque</h2></div>${add}<div id="bk2_go"></div>`}
    ${rgMore("Application Enable Banking", `<p class="muted small">Sans elle, Finanza ne lit plus tes banques. Les comptes restent, en saisie manuelle.</p>
      <button class="btn secondary small" type="button" id="bk2_forget">Oublier l'application</button>`, s.app_name ? `<span translate="no">${esc(s.app_name)}</span>` : "")}`;
  const again = () => { bk2Section(box, done); if (done) done(); };
  resume();
  const outer = box.closest("details");
  if (s.same.length && outer) outer.open = true;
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
      <div class="actions"><a class="btn" href="${esc(r.url)}" target="_blank" rel="noopener">Ouvrir le site de ma banque</a>${shHere(r.url)}</div>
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
  box.querySelectorAll("[data-ses]").forEach((li) => {
    li.querySelector("[data-del]").addEventListener("click", (e) => bkConfirm(e.currentTarget, "Retirer", async () => {
      try { await api(`/bank/sessions/${encodeURIComponent(li.dataset.ses)}`, { method: "DELETE" }); toast("Banque retirée. Les comptes restent, en saisie manuelle."); again(); }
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
