/* Finanza : objectifs d'épargne (écran Objectifs et carte). Préfixe go. */

const GO_ICONS = ["target", "home", "compass", "sun", "shield", "wallet", "coins", "brief", "book", "pie"];
const goMonths = (m) => (m < 1 ? "moins d'un mois" : m < 24 ? `${Math.round(m)} mois` : `${(m / 12).toFixed(1).replace(".", ",").replace(",0", "")} ans`);
function goStatus(g) {
  if (g.reached) return `<span class="pos">${shIcon("check")} Atteint</span>`;
  if (g.ahead == null) return g.eta ? `<span class="muted">À ce rythme : ${cdDate(g.eta)}</span>` : "";
  const tol = Math.max(20, g.target * 0.01);
  if (g.ahead >= tol) return `<span class="pos">${cdMoney(g.ahead)} d'avance</span>`;
  if (g.ahead <= -tol) return `<span class="neg">${cdMoney(-g.ahead)} de retard</span>`;
  return `<span class="muted">Dans les temps</span>`;
}
function goRow(g, full) {
  return `<div class="go-h"><span class="gd-pi">${shIcon(g.icon || "target")}</span>
      <span class="go-t"><b>${esc(g.name)}</b><small>${g.date ? `pour le ${cdDate(g.date)}` : "sans date"}${g.accounts.length ? "" : " · suivi à la main"}</small></span>
      <span class="go-v" data-pub><b>${cdMoney(g.current)}</b><small>sur ${cdMoney(g.target)}</small></span></div>
    <div class="bu-bar go-bar"><i class="${g.reached ? "done" : ""}" style="width:${g.pct}%"></i>${g.expected != null && !g.reached ? `<em style="left:${Math.min(100, (g.expected / g.target) * 100)}%" title="Progression régulière : ${cdMoney(g.expected)}"></em>` : ""}</div>
    <div class="go-f"><span>${goStatus(g)}</span>
      <span class="muted">${g.reached ? "" : g.monthly_needed != null ? `${cdMoney(g.monthly_needed)} / mois pendant ${goMonths(g.months_left)}` : `reste ${cdMoney(g.left)}`}</span></div>
    ${full && g.pace != null && !g.reached ? `<p class="muted small go-pace">Rythme des 3 derniers mois : ${g.pace >= 0 ? "+" : "−"}${cdMoney(Math.abs(g.pace))} / mois${g.eta ? `, arrivée probable le ${cdDate(g.eta)}` : ""}.</p>` : ""}`;
}

/* Synthèse de tous les objectifs : épargné, visé, effort par mois */
function goSummary(list) {
  const tgt = list.reduce((s, g) => s + g.target, 0), cur = list.reduce((s, g) => s + Math.min(g.current, g.target), 0);
  const pct = tgt > 0 ? Math.round((cur / tgt) * 100) : 0, done = list.filter((g) => g.reached).length;
  const month = list.filter((g) => !g.reached).reduce((s, g) => s + (g.monthly_needed || 0), 0);
  return `<section class="card go-sum" data-k="go-sum" data-w="4"><div class="card-h"><h2>Vue d'ensemble</h2><span class="more">${done} / ${list.length} atteint${done > 1 ? "s" : ""}</span></div>
    <div class="dm-ring"><svg viewBox="0 0 42 42" aria-hidden="true"><circle cx="21" cy="21" r="17" class="bg"/>
      <circle cx="21" cy="21" r="17" class="fg" stroke-dasharray="${(pct / 100) * 106.8} 106.8"/></svg><span>${pct} %</span>
      <div><small class="muted">Épargné</small><b data-pub>${cdMoney(cur, { dec: 0 })}</b><small class="muted" data-pub>sur ${cdMoney(tgt, { dec: 0 })}</small></div></div>
    <div class="dm-facts"><div><span>Effort / mois</span><b data-pub>${month ? cdMoney(month, { dec: 0 }) : "—"}</b></div>
      <div><span>Reste à mettre</span><b data-pub>${cdMoney(Math.max(0, tgt - cur), { dec: 0 })}</b></div></div></section>`;
}

async function goRender(app) {
  $("#sh-title").textContent = "Objectifs";
  document.title = "Objectifs · Finanza";
  const [list, accs] = await Promise.all([api("/goals"), api("/accounts")]);
  const own = accs.filter((a) => a.group !== "dettes");
  app.innerHTML = `<div class="topline"><h1>Objectifs</h1><span class="spacer"></span>
      <button class="btn" type="button" id="go_new">${shIcon("plus")}<span>Nouvel objectif</span></button></div>
    <div id="go_form"></div>
    ${list.length ? `<div class="dash go-list">${goSummary(list)}${list.map((g) => `<section class="card go-card" data-k="go-${g.id}" data-w="4" data-id="${g.id}">${goRow(g, true)}
        <div class="actions"><button class="btn secondary small" type="button" data-edit>Modifier</button>
          <button class="btn secondary small" type="button" data-del>Supprimer</button></div></section>`).join("")}</div>`
      : `<section class="card"><div class="cd-empty"><p>Un objectif, c'est un montant à atteindre (un voyage, un apport, un fonds d'urgence), avec ou sans date.
        Relie-le à tes comptes : Finanza calcule l'effort mensuel et te dit si tu es dans les temps.</p></div></section>`}`;
  const form = (g) => {
    const box = $("#go_form");
    const cur = g || { name: "", target: "", date: "", accounts: [], saved: 0, icon: "target" };
    box.innerHTML = `<section class="card go-edit"><div class="card-h"><h2>${g ? "Modifier l'objectif" : "Nouvel objectif"}</h2></div>
      <form id="go_f" autocomplete="off">
        <div class="cd-form go-f1"><label>Nom<input id="go_n" maxlength="40" value="${esc(cur.name)}" placeholder="Ex. Voyage au Japon" required></label>
          <label>Montant à atteindre<input id="go_t" inputmode="decimal" value="${cur.target}" placeholder="5 000" required></label>
          <label>Date (facultatif)<input id="go_d" type="date" value="${cur.date || ""}" min="${cdToday()}"></label></div>
        <p class="go-lbl">Icône</p><div class="go-icons">${GO_ICONS.map((i) => `<label><input type="radio" name="go_i" value="${i}" ${i === cur.icon ? "checked" : ""}><span>${shIcon(i)}</span></label>`).join("")}</div>
        <p class="go-lbl">Comptes qui servent à cet objectif</p>
        ${own.length ? `<div class="go-accs">${own.map((a) => `<label class="chip"><input type="checkbox" value="${a.id}" ${cur.accounts.includes(a.id) ? "checked" : ""}> ${esc(a.name)}</label>`).join("")}</div>` : ""}
        <div class="cd-form go-saved" ${cur.accounts.length ? "hidden" : ""}><label>Déjà mis de côté (si aucun compte n'est coché)<input id="go_s" inputmode="decimal" value="${cur.saved || ""}" placeholder="0"></label></div>
        <div class="actions"><button class="btn" type="submit">${g ? "Enregistrer" : "Créer l'objectif"}</button><button class="btn secondary" type="button" id="go_x">Annuler</button></div>
      </form></section>`;
    const sv = box.querySelector(".go-saved");
    box.querySelectorAll(".go-accs input").forEach((c) => c.addEventListener("change", () => { sv.hidden = !!box.querySelector(".go-accs input:checked"); }));
    box.querySelector("#go_x").addEventListener("click", () => { box.innerHTML = ""; });
    box.querySelector("#go_f").addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = { name: box.querySelector("#go_n").value, target: box.querySelector("#go_t").value, date: box.querySelector("#go_d").value,
        icon: (box.querySelector("[name=go_i]:checked") || {}).value || "target",
        accounts: [...box.querySelectorAll(".go-accs input:checked")].map((c) => c.value), saved: box.querySelector("#go_s").value || 0 };
      try { await send(g ? `/goals/${g.id}` : "/goals", g ? "PUT" : "POST", body); toast(g ? "Objectif enregistré." : "Objectif créé."); goRender(app); }
      catch (err) { toast(err.message); }
    });
    box.querySelector("#go_n").focus();
    box.scrollIntoView({ block: "nearest" });
  };
  $("#go_new").addEventListener("click", () => form(null));
  app.querySelectorAll(".go-list .go-card").forEach((li) => {
    const g = list.find((x) => x.id === li.dataset.id);
    li.querySelector("[data-edit]").addEventListener("click", () => form(g));
    bkConfirm(li.querySelector("[data-del]"), "Supprimer ?", async () => { await api(`/goals/${g.id}`, { method: "DELETE" }); goRender(app); });
  });
}

CD_CATALOG.objectifs = { title: "Objectifs", desc: "Où tu en es de chaque objectif d'épargne, et l'effort mensuel nécessaire.", icon: "target", w: 6 };
CD_ORDER.push("objectifs");
CD_DRAW.objectifs = async (b) => {
  const list = await api("/goals");
  if (!list.length) {
    b.innerHTML = `<div class="cd-empty"><p>Fixe-toi un objectif : un montant, une date, les comptes qui y servent.</p>
      <a class="btn secondary small" href="#/objectifs">Créer un objectif</a></div>`;
    return;
  }
  b.innerHTML = `<ul class="go-mini">${list.slice(0, 4).map((g) => `<li>${goRow(g, false)}</li>`).join("")}</ul>
    <p class="small"><a href="#/objectifs">${list.length > 4 ? `Tous les objectifs (${list.length})` : "Gérer les objectifs"}</a></p>`;
};

TOOLS.objectifs = { title: "Objectifs", icon: "target", render: goRender };
