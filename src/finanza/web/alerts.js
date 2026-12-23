/* Finanza : Réglages › Alertes et cloche du bandeau. Préfixe al. */

function alDesc(r) {
  if (r.kind === "soldes") return `Un compte n'a pas de nouveau solde depuis ${r.days} jours, ou l'accord d'une banque se termine`;
  if (r.kind === "cours") return `${esc(r.symbol)} passe ${r.dir === "above" ? "au-dessus de" : "en dessous de"} ${String(r.price).replace(".", ",")}${r.last_price != null ? ` <span class="muted">(dernier cours ${String(Math.round(r.last_price * 100) / 100).replace(".", ",")})</span>` : ""}`;
  if (r.kind === "budget") return `Une catégorie atteint ${r.pct} % de son budget du mois`;
  if (r.kind === "fiscal") return `Une date du calendrier fiscal arrive dans moins de ${r.days} jours`;
  if (r.kind === "dca") return "La veille et le jour d'un achat régulier";
  if (r.kind === "avis") return "L'avis de Finanza change sur une action suivie";
  return "Un objectif d'épargne est atteint";
}
async function alBell() {
  const b = $("#sh-bell");
  if (!b) return;
  try { const s = await api("/alerts"); b.querySelector("em").textContent = s.unread || ""; b.querySelector("em").hidden = !s.unread; } catch { /* verrouillé */ }
}

async function setAlerts(pane) {
  let s;
  try { s = await send("/alerts", "PUT", { seen: true }); } catch (e) { pane.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  alBell();
  if (!pane.isConnected) return;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Alertes</h2><span class="more">${s.rules.length}</span></div>
      <p class="muted small bu-intro">Finanza vérifie tes alertes toutes les 15 minutes, tant qu'il est ouvert ou lancé en arrière-plan.</p>
      <label class="al-sw"><input type="checkbox" id="al_win" ${s.windows ? "checked" : ""}> Notifications Windows</label>
      <button class="btn secondary small" type="button" id="al_test">Envoyer une notification d'essai</button>
      ${s.rules.length ? `<ul class="list al-rules">${s.rules.map((r) => `<li data-id="${r.id}"><label class="al-sw"><input type="checkbox" ${r.on ? "checked" : ""} aria-label="Activer"></label>
          <span class="t">${esc(s.kinds[r.kind])}<small>${alDesc(r)}${r.error ? ` · <span class="neg">${esc(r.error)}</span>` : ""}</small></span>
          <button class="icon-btn" type="button" data-del aria-label="Supprimer l'alerte">${shIcon("trash")}</button></li>`).join("")}</ul>` : ""}
      <h3 class="cd-h3">Nouvelle alerte</h3>
      <form class="cd-form al-form" id="al_f" autocomplete="off">
        <label>Type<select id="al_k" class="bu-sel">${Object.entries(s.kinds).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select></label>
        <span id="al_p" class="al-p"></span>
        <button class="btn" type="submit">Ajouter</button></form>
    </section>
    <section class="card"><div class="card-h"><h2>Dernières notifications</h2></div>
      ${s.log.length ? `<ul class="list al-log">${s.log.map((n) => `<li><span class="t">${esc(n.title)}<small>${esc(n.body)}</small></span>
        <span class="r muted small">${new Date(n.at * 1000).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span></li>`).join("")}</ul>`
        : `<p class="empty">Aucune notification pour l'instant.</p>`}
    </section>
    <section class="card" id="al_ph"></section>`;
  ouPhone($("#al_ph"));
  const redraw = () => setAlerts(pane);
  const params = () => {
    const k = $("#al_k").value, p = $("#al_p");
    p.innerHTML = k === "soldes" ? `<label>Après<span class="pj-in"><input id="al_days" inputmode="numeric" value="31"><em>jours</em></span></label>`
      : k === "budget" ? `<label>Seuil<span class="pj-in"><input id="al_pct" inputmode="numeric" value="100"><em>% du budget</em></span></label>`
      : k === "fiscal" ? `<label>Prévenir<span class="pj-in"><input id="al_days" inputmode="numeric" value="7"><em>jours avant</em></span></label>`
      : k === "cours" ? `<label>Marché<select id="al_src" class="bu-sel"><option value="bourse">Bourse (Yahoo)</option><option value="crypto">Crypto (CoinGecko)</option></select></label>
          <label>Code<input id="al_sym" placeholder="CW8.PA ou bitcoin" required></label>
          <label>Quand le cours passe<select id="al_dir" class="bu-sel"><option value="above">au-dessus de</option><option value="below">en dessous de</option></select></label>
          <label>Prix<input id="al_pr" inputmode="decimal" required></label>` : "";
  };
  $("#al_k").addEventListener("change", params);
  params();
  $("#al_win").addEventListener("change", async (e) => { try { await send("/alerts", "PUT", { windows: e.target.checked }); } catch (err) { toast(err.message); } });
  $("#al_test").addEventListener("click", async () => {
    try { const r = await send("/alerts/test", "POST"); toast(r.ok ? "Notification envoyée." : "Windows n'a pas affiché la notification (vérifie Paramètres › Système › Notifications)."); } catch (e) { toast(e.message); }
  });
  pane.querySelectorAll(".al-rules li").forEach((li) => {
    li.querySelector("input").addEventListener("change", async (e) => { try { await send(`/alerts/${li.dataset.id}`, "PUT", { on: e.target.checked }); } catch (err) { toast(err.message); } });
    li.querySelector("[data-del]").addEventListener("click", async () => { try { await api(`/alerts/${li.dataset.id}`, { method: "DELETE" }); redraw(); } catch (err) { toast(err.message); } });
  });
  $("#al_f").addEventListener("submit", async (e) => {
    e.preventDefault();
    const k = $("#al_k").value, v = (id) => (pane.querySelector(id) || {}).value;
    const body = { kind: k, days: v("#al_days"), pct: v("#al_pct"), source: v("#al_src"), symbol: v("#al_sym"), dir: v("#al_dir"), price: v("#al_pr") };
    try {
      if (k === "cours") await srLoad();
      if (k === "cours" && !srOn(body.source === "crypto" ? "coingecko" : "yahoo") && !(await srInstall(body.source === "crypto" ? "coingecko" : "yahoo"))) return;
      await send("/alerts", "POST", body); toast("Alerte ajoutée."); redraw();
    } catch (err) { toast(err.message); }
  });
}
