/* Finanza : Réglages › Sauvegarde (copies automatiques, copies manuelles, export / import). Préfixe bk. */

const bkSize = (n) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} Ko` : `${(n / 1024 / 1024).toFixed(1).replace(".", ",")} Mo`);
const bkWhen = (t) => new Date(t * 1000).toLocaleString("fr-FR", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

/* deux clics pour une action lourde : le premier arme le bouton, le second agit */
function bkConfirm(btn, label, act) {
  btn.addEventListener("click", async () => {
    if (btn.dataset.armed !== "1") {
      btn.dataset.armed = "1"; const old = btn.innerHTML; btn.textContent = label; btn.classList.add("danger");
      setTimeout(() => { if (btn.isConnected) { btn.dataset.armed = ""; btn.innerHTML = old; btn.classList.remove("danger"); } }, 4000);
      return;
    }
    btn.disabled = true;
    try { await act(); } catch (e) { toast(e.message); btn.disabled = false; }
  });
}

async function setBackup(pane) {
  let b;
  try { b = await api("/backups"); } catch (e) { pane.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  if (!pane.isConnected) return;
  const last = b.items.find((x) => x.kind === "Automatique");
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Sauvegardes</h2><span class="more">${b.items.length}</span></div>
      <p class="muted small bk-intro">Une copie automatique chaque jour ; les ${b.keep} dernières sont gardées.${last ? ` Dernière : ${bkWhen(last.at)}.` : ""}<br>
        Dossier : <code>${esc(b.folder)}</code></p>
      <div class="actions"><button class="btn" type="button" id="bk_now">${shIcon("plus")}<span>Sauvegarder maintenant</span></button></div>
      ${b.items.length ? `<ul class="list bk-list">${b.items.map((x) => `<li><span class="t">${bkWhen(x.at)}<small>${esc(x.kind)} · ${bkSize(x.size)}</small></span>
        <span class="r"><button class="btn secondary small" type="button" data-restore="${esc(x.name)}">Restaurer</button>
        <button class="icon-btn" type="button" data-rm="${esc(x.name)}" aria-label="Supprimer la sauvegarde du ${bkWhen(x.at)}">${shIcon("trash")}</button></span></li>`).join("")}</ul>`
        : `<p class="empty">Aucune sauvegarde pour l'instant.</p>`}
    </section>
    <section class="card"><div class="card-h"><h2>Changer de PC</h2></div>
      <p class="muted small bk-intro">L'export réunit tes pages, comptes, soldes, sources et réglages dans un seul fichier. Importe-le dans Finanza sur l'autre PC.
        Ton code et tes appareils de déverrouillage restent propres à chaque PC.</p>
      <div class="actions"><a class="btn secondary" href="api/export" download>${shIcon("down")}<span>Exporter mes données</span></a>
        <label class="btn secondary bk-file">${shIcon("up")}<span>Importer un export</span><input type="file" id="bk_in" accept=".json,application/json" hidden></label></div>
      <p class="muted small" id="bk_msg" hidden></p>
    </section>`;
  const redraw = () => setBackup(pane);
  pane.querySelector("#bk_now").addEventListener("click", async (e) => {
    e.currentTarget.disabled = true;
    try { await send("/backups", "POST"); toast("Sauvegarde faite."); } catch (err) { toast(err.message); }
    redraw();
  });
  pane.querySelectorAll("[data-restore]").forEach((btn) => bkConfirm(btn, "Confirmer", async () => {
    await send(`/backups/${encodeURIComponent(btn.dataset.restore)}/restore`, "POST");
    toast("Données restaurées. L'état d'avant a été sauvegardé.");
    setTimeout(() => location.reload(), 900);
  }));
  pane.querySelectorAll("[data-rm]").forEach((btn) => bkConfirm(btn, "Supprimer ?", async () => {
    await api(`/backups/${encodeURIComponent(btn.dataset.rm)}`, { method: "DELETE" }); redraw();
  }));
  pane.querySelector("#bk_in").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const msg = pane.querySelector("#bk_msg");
    let doc;
    try { doc = JSON.parse(await f.text()); } catch { toast("Ce fichier n'est pas un export Finanza."); return; }
    if (doc.app !== "Finanza") { toast("Ce fichier n'est pas un export Finanza."); return; }
    msg.hidden = false;
    msg.innerHTML = `Export du ${esc(new Date(doc.exported).toLocaleString("fr-FR"))}. Il remplacera les données actuelles (elles sont sauvegardées avant).
      <button class="btn small" type="button" id="bk_go">Importer</button> <button class="btn secondary small" type="button" id="bk_no">Annuler</button>`;
    msg.querySelector("#bk_no").addEventListener("click", () => { msg.hidden = true; e.target.value = ""; });
    msg.querySelector("#bk_go").addEventListener("click", async (ev) => {
      ev.currentTarget.disabled = true;
      try { await send("/import", "POST", doc); toast("Données importées."); setTimeout(() => location.reload(), 900); }
      catch (err) { toast(err.message); ev.currentTarget.disabled = false; }
    });
  });
}
