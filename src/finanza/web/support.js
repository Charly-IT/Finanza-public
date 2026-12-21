/* Finanza : signaler un problème. Le rapport s'affiche en entier avant l'envoi, que l'utilisateur fait lui-même sur GitHub. Préfixe sp. */

const SP = { errs: [] };
/* Erreurs de l'interface : le type et la ligne seulement, jamais le message (il pourrait citer une donnée) */
function spNote(type, file, line) {
  const at = `${String(file || "").split("/").pop().split("?")[0] || "?"}:${line || 0}`;
  const old = SP.errs.find((e) => e.type === type && e.at === at);
  if (old) old.n += 1; else { SP.errs.push({ type, at, n: 1 }); SP.errs = SP.errs.slice(-10); }
}
window.addEventListener("error", (e) => { if (e.message && !/ResizeObserver/.test(e.message)) spNote((e.error && e.error.name) || "Error", e.filename, e.lineno); });
window.addEventListener("unhandledrejection", (e) => {
  const r = e.reason, m = String((r && r.stack) || "").match(/([\w.-]+\.js)[^:]*:(\d+)/);
  if (m) spNote(r.name || "Error", m[1], m[2]);
});

const SP_KINDS = { bug: "Quelque chose ne marche pas", chiffre: "Un chiffre est faux", idee: "Une idée ou une question" };
/* Dernière protection : ce que l'utilisateur écrit est public, on retire ce qui ressemble à une donnée sensible */
const spClean = (s) => String(s)
  .replace(/\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,4})?\b/g, "[IBAN retiré]")
  .replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, "[e-mail retiré]")
  .replace(/\b(?:0x[0-9a-fA-F]{40,64}|bc1[a-z0-9]{20,90}|[1-9A-HJ-NP-Za-km-z]{32,90})\b/g, "[adresse retirée]")
  .replace(/([A-Za-z]:\\Users\\)[^\\\s]+/g, "$1…");
function spPage(h) {                                       // la page, sans le titre suivi ni l'identifiant d'une page perso
  const [a, b] = h.replace(/^#\/?/, "").split("/");
  return a === "p" || !a ? "tableau de bord" : a === "analyse" && b ? "analyse d'un titre" : [a, b].filter(Boolean).join("/");
}
function spBody(o, d) {
  const L = [`**${SP_KINDS[o.kind]}**`, "", spClean(o.text).trim()];
  if (o.steps.trim()) L.push("", "**Comment le reproduire**", "", spClean(o.steps).trim());
  if (o.tech && d) {
    L.push("", "---", `- Finanza ${d.version}${d.installed ? " (installée)" : ""} · Python ${d.python}`, `- ${d.system}`, `- Page : ${o.page} · écran ${innerWidth}×${innerHeight} · thème ${shTheme()}`, `- Langue ${d.lang} · pays ${d.country}`);
    if (d.sources_down.length) L.push(`- Sources en panne : ${d.sources_down.join(", ")}`);
    d.errors.forEach((e) => L.push(`- Serveur : ${e.type} dans ${e.at || "?"} (${e.where})${e.n > 1 ? ` ×${e.n}` : ""}`));
    SP.errs.forEach((e) => L.push(`- Interface : ${e.type} dans ${e.at}${e.n > 1 ? ` ×${e.n}` : ""}`));
  }
  return L.join("\n");
}
async function spOpen() {
  if (document.querySelector(".sp-box")) return;
  if (typeof shClose === "function") shClose();
  const page = spPage(location.hash), back = document.createElement("div"), focus = document.activeElement;
  let d = null;
  try { d = await api("/support"); } catch (e) { toast(e.message); return; }
  back.className = "gd-back";
  back.innerHTML = `<div class="cd-cat sp-box" role="dialog" aria-modal="true" aria-labelledby="sp_t">
    <header class="gd-head"><h2 id="sp_t">Signaler un problème</h2><button class="icon-btn" type="button" data-close aria-label="Fermer">${shIcon("close")}</button></header>
    <form class="sp-f" autocomplete="off">
      <label>De quoi s'agit-il ?<select name="kind" class="bu-sel">${Object.entries(SP_KINDS).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select></label>
      <label>En une phrase<input name="title" maxlength="100" required placeholder="Ex. La page Impôts reste vide"></label>
      <label>Ce qui se passe<textarea name="text" rows="4" maxlength="2500" required placeholder="Ce que tu vois, et ce que tu attendais"></textarea></label>
      <label>Comment le reproduire<textarea name="steps" rows="2" maxlength="1000" placeholder="Facultatif"></textarea></label>
      <p class="ou-fine sp-warn">${shIcon("alert")}<span>Le message sera public. N'écris ni montant, ni nom, ni numéro de compte.</span></p>
      <label class="al-sw"><input type="checkbox" name="tech" checked> Joindre les informations techniques</label>
      <details class="sp-see"><summary>Voir ce qui sera envoyé</summary><pre></pre></details>
      <div class="actions"><a class="btn" target="_blank" rel="noopener noreferrer" role="button" data-go>Continuer sur GitHub</a>
        <button class="btn secondary" type="button" data-copy>Copier le rapport</button></div>
      <p class="muted small">Finanza n'envoie rien : le rapport s'ouvre sur GitHub, où tu le relis avant de le publier. Il faut un compte GitHub (gratuit).
        <a href="${esc(d.issues)}" target="_blank" rel="noopener noreferrer">Voir les problèmes déjà signalés</a></p>
    </form></div>`;
  document.body.appendChild(back);
  document.documentElement.classList.add("gd-on");
  const f = back.querySelector("form"), go = back.querySelector("[data-go]"), pre = back.querySelector("pre");
  const close = () => { back.remove(); document.documentElement.classList.remove("gd-on"); if (focus && focus.isConnected) focus.focus(); };
  const val = () => ({ kind: f.kind.value, title: spClean(f.title.value).trim(), text: f.text.value, steps: f.steps.value, tech: f.tech.checked, page });
  const draw = () => {
    const o = val(), body = spBody(o, d);
    pre.textContent = `${o.title || "…"}\n\n${body}`;
    go.href = `${d.issues}/new?${new URLSearchParams({ title: o.title, body })}`;
  };
  f.addEventListener("input", draw);
  f.addEventListener("submit", (e) => { e.preventDefault(); go.click(); });
  go.addEventListener("click", (e) => { draw(); if (!f.reportValidity()) e.preventDefault(); });
  back.querySelector("[data-copy]").addEventListener("click", async () => {
    draw();
    try { await navigator.clipboard.writeText(pre.textContent); toast("Rapport copié."); }
    catch { back.querySelector("details").open = true; getSelection().selectAllChildren(pre); toast("Copie impossible ici : le texte est sélectionné, copie-le avec Ctrl + C."); }
  });
  back.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) close(); });      // pas de fermeture en cliquant à côté : le texte saisi serait perdu
  back.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  draw();
  f.title.focus();
}
document.addEventListener("click", (e) => { if (e.target.closest("[data-support]")) { e.preventDefault(); spOpen(); } });
