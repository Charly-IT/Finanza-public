/* Finanza : mise en route guidée.
   - un assistant pas à pas, ouvert tout seul au premier lancement ;
   - une carte « Mise en route » sur la première page tant que tout n'est pas fait ;
   - l'écran Réglages › Mise en route : chaque étape, son état, sa date, et le suivi.
   L'état est gardé par le serveur (/api/onboarding) : on reprend là où on s'est arrêté, sur n'importe quel appareil. */

const GD = { st: null, cur: null, el: null };
const GD_CURRENCIES = [["EUR", "Euro"], ["CHF", "Franc suisse"], ["GBP", "Livre sterling"], ["USD", "Dollar américain"], ["CAD", "Dollar canadien"]];
const GD_ACTIONS = { done: "terminée", skip: "passée", undo: "rouverte", auto: "faite depuis les réglages",
  started: "Mise en route commencée", new_steps: "Nouvelles étapes ajoutées", finished: "Mise en route terminée", hidden: "Carte masquée sur l'accueil", shown: "Carte affichée sur l'accueil" };

const gdWhen = (t) => (t ? new Date(t * 1000).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) : "");
const gdWhenFull = (t) => new Date(t * 1000).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" });
const gdStep = (id) => GD.st.steps.find((s) => s.id === id);
const gdTitle = (id) => (id && gdStep(id) ? gdStep(id).title : "");
const gdGo = (id) => { GD.cur = id; gdDraw(); };

async function gdLoad() { GD.st = await api("/onboarding"); return GD.st; }

/* ---------- assistant ---------- */
async function gdOpen(id) {
  if (!GD.st || !GD.st.started) GD.st = await send("/onboarding/start", "POST");
  GD.cur = id || GD.st.next || GD.st.steps[0].id;
  if (!GD.el) {
    GD.el = document.createElement("div");
    GD.el.className = "gd-back";
    GD.el.innerHTML = `<div class="gd" role="dialog" aria-modal="true" aria-labelledby="gd_t"></div>`;
    document.body.appendChild(GD.el);
    GD.el.addEventListener("keydown", (e) => { if (e.key === "Escape") gdClose(); });
  }
  document.documentElement.classList.add("gd-on");
  gdDraw();
}
function gdClose() {
  if (!GD.el) return;
  GD.el.remove(); GD.el = null;
  document.documentElement.classList.remove("gd-on");
  render();
}

function gdRail() {
  const s = GD.st;
  return `<div class="gd-rail">
    <div class="gd-brand"><span class="mark">${shIcon("mark")}</span><b>Mise en route</b></div>
    <div class="gd-prog" role="progressbar" aria-valuemin="0" aria-valuemax="${s.total}" aria-valuenow="${s.done}" aria-label="Progression">
      <i style="width:${Math.round((s.done / s.total) * 100)}%"></i></div>
    <p class="gd-count">${s.done} sur ${s.total} étapes terminées</p>
    <ol class="gd-steps">${s.steps.map((x, i) => `<li><button type="button" data-gd-go="${x.id}" class="${x.state}" ${x.id === GD.cur ? 'aria-current="step"' : ""}>
      <span class="gd-dot">${x.state === "done" ? shIcon("check") : i + 1}</span>
      <span class="gd-st"><b>${esc(x.title)}</b><small>${x.state === "done" ? `Fait le ${gdWhen(x.at)}` : x.state === "skipped" ? "Passée" : esc(x.desc)}</small></span>
    </button></li>`).join("")}</ol></div>`;
}

function gdDraw() {
  const box = GD.el.querySelector(".gd");
  const s = GD.st;
  if (GD.cur === "fin") {
    box.innerHTML = `${gdRail()}<section class="gd-main"><div class="gd-body gd-end">
        <span class="gd-big">${shIcon("check")}</span>
        <h2 id="gd_t">${s.finished ? "Tout est prêt" : "C'est noté"}</h2>
        <p class="muted">${s.finished ? "Finanza est configuré. Tu retrouves ce guide dans Réglages › Aide."
          : `Il reste ${s.total - s.done} étape${s.total - s.done > 1 ? "s" : ""} à faire. Tu les retrouves sur la première page et dans Réglages.`}</p>
      </div><footer class="gd-foot"><span class="spacer"></span><button class="btn" type="button" id="gd_end">Commencer</button></footer></section>`;
    box.querySelector("#gd_end").addEventListener("click", gdClose);
    gdWireRail(box);
    box.querySelector("#gd_end").focus();
    return;
  }
  if (GD.cur === "compte") {                                  // un compte existant : ses données remplissent toutes les étapes
    box.innerHTML = `${gdRail()}<section class="gd-main">
      <header class="gd-head"><span class="gd-of">Compte Finanza</span><button class="icon-btn" type="button" id="gd_x" title="Terminer plus tard" aria-label="Terminer plus tard">${shIcon("close")}</button></header>
      <div class="gd-body"><h2 id="gd_t">Retrouver mes données</h2><div id="gd_step"></div></div>
      <footer class="gd-foot"><button class="btn secondary" type="button" id="gd_prev">Retour</button></footer></section>`;
    gdWireRail(box);
    box.querySelector("#gd_x").addEventListener("click", gdClose);
    box.querySelector("#gd_prev").addEventListener("click", () => gdGo(s.next || s.steps[0].id));
    mcGuide(box.querySelector("#gd_step")).then(() => { const f = box.querySelector("#gd_step input"); if (f) f.focus({ preventScroll: true }); }).catch((e) => toast(e.message));
    return;
  }
  const st = gdStep(GD.cur);
  const i = s.steps.indexOf(st);
  box.innerHTML = `${gdRail()}<section class="gd-main">
    <header class="gd-head"><span class="gd-of">Étape ${i + 1} sur ${s.total}</span>
      <button class="icon-btn" type="button" id="gd_x" title="Terminer plus tard" aria-label="Terminer plus tard">${shIcon("close")}</button></header>
    <div class="gd-mprog" aria-hidden="true"><i style="width:${Math.round((s.done / s.total) * 100)}%"></i></div>
    <div class="gd-body"><h2 id="gd_t">${esc(st.title)}</h2><div id="gd_step"></div></div>
    <footer class="gd-foot">
      <button class="btn secondary" type="button" id="gd_prev" ${i === 0 ? "hidden" : ""}>Retour</button>
      <span class="spacer"></span>
      ${st.state === "done" ? "" : `<button class="btn secondary" type="button" id="gd_skip">Passer</button>`}
      <button class="btn" type="button" id="gd_ok">${st.state === "done" ? "Suivant" : "Continuer"}</button>
    </footer></section>`;
  gdWireRail(box);
  box.querySelector("#gd_x").addEventListener("click", gdClose);
  box.querySelector("#gd_prev").addEventListener("click", () => { GD.cur = s.steps[i - 1].id; gdDraw(); });
  const skip = box.querySelector("#gd_skip");
  if (skip) skip.addEventListener("click", () => gdAct(st.id, "skip"));
  const ok = box.querySelector("#gd_ok");
  const step = GD_STEPS[st.id];
  const pane = box.querySelector("#gd_step");
  Promise.resolve(step.draw(pane)).then(() => {
    const f = pane.querySelector("input:not([disabled]):not([type=checkbox])") || pane.querySelector("select, button");
    (f || ok).focus({ preventScroll: true });
  });
  ok.addEventListener("click", async () => {
    ok.disabled = true;
    try {
      if (step.save && (await step.save(pane)) === false) { ok.disabled = false; return; }
      await gdAct(st.id, "done");
    } catch (e) { toast(e.message); ok.disabled = false; }
  });
}
function gdWireRail(box) {
  box.querySelectorAll("[data-gd-go]").forEach((b) => b.addEventListener("click", () => gdGo(b.dataset.gdGo)));
}
async function gdAct(id, action) {
  GD.st = await send(`/onboarding/${id}`, "POST", { action });
  const after = GD.st.steps.slice(GD.st.steps.findIndex((x) => x.id === id) + 1).find((x) => x.state === "todo");
  GD.cur = after ? after.id : GD.st.next && GD.st.steps.find((x) => x.id === GD.st.next).state === "todo" ? GD.st.next : "fin";
  gdDraw();
}

/* ---------- contenu de chaque étape ---------- */
const GD_STEPS = {
  profil: {
    async draw(p) {
      const pr = state.profile = await api("/profile");
      const known = GD_CURRENCIES.some(([c]) => c === pr.currency);
      const pays = await api("/pays");
      p.innerHTML = `${state.comptes && !pr.name ? `<div class="gd-alt">${shIcon("user")}<b>Déjà un compte Finanza ?</b>
          <button class="btn secondary small" type="button" id="gd_has">Se connecter</button></div>` : ""}
        <p class="gd-lead">Comment t'appeler, ton pays (taux d'épargne et fiscalité appliqués aux calculs) et ta monnaie.</p>
        <form class="gd-form" id="gd_pf" autocomplete="off">
          <label for="gd_n">Prénom</label><input id="gd_n" maxlength="30" value="${esc(pr.name)}" placeholder="Ton prénom">
          <label for="gd_p">Pays</label><select id="gd_p">${pays.map((c) => `<option value="${c.code}" ${c.code === pr.country ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>
          <label for="gd_c">Devise</label><select id="gd_c">${GD_CURRENCIES.map(([c, n]) => `<option value="${c}" ${c === pr.currency ? "selected" : ""}>${n} (${c})</option>`).join("")}
            ${known ? "" : `<option value="${esc(pr.currency)}" selected>${esc(pr.currency)}</option>`}</select>
        </form>`;
      p.querySelector("#gd_p").addEventListener("change", (e) => {
        const c = pays.find((x) => x.code === e.target.value), sel = p.querySelector("#gd_c");
        if (c && [...sel.options].some((o) => o.value === c.currency)) sel.value = c.currency;
      });
      p.querySelector("#gd_pf").addEventListener("submit", (e) => { e.preventDefault(); $("#gd_ok").click(); });
      const has = p.querySelector("#gd_has");
      if (has) has.addEventListener("click", () => gdGo("compte"));
    },
    async save(p) {
      const name = p.querySelector("#gd_n").value.trim();
      if (!name) throw new Error("Indique ton prénom, ou passe cette étape.");
      state.profile = await send("/profile", "PUT", { name, country: p.querySelector("#gd_p").value, currency: p.querySelector("#gd_c").value });
    },
  },
  securite: {
    draw(p) {
      const st = (typeof LK !== "undefined" && LK.st) || {};
      const min = Math.round((st.idle_s || 900) / 60);
      p.innerHTML = `<p class="gd-lead">Tes données sont protégées par ton code. Voici ce qui est en place.</p>
        <ul class="gd-checks">
          <li class="${st.configured === false ? "todo" : "ok"}">${shIcon(st.configured === false ? "alert" : "check")}<span><b>Code à 6 chiffres</b>
            <small>${st.configured === false ? "Pas encore créé." : "Créé. Tu peux le changer dans Réglages › Sécurité."}</small></span></li>
          <li class="ok">${shIcon("check")}<span><b>Verrouillage automatique</b><small>Après ${min} minutes sans activité.</small></span></li>
          <li class="${st.passkeys ? "ok" : "opt"}">${shIcon(st.passkeys ? "check" : "scan")}<span><b>Face ID / Windows Hello</b>
            <small>${st.passkeys ? "Activé sur cet appareil." : st.passkey_ok ? "Facultatif : déverrouiller sans taper le code."
              : "Facultatif. Disponible quand Finanza est ouvert depuis une adresse https (accès à distance)."}</small></span>
            ${!st.passkeys && st.passkey_ok ? `<button class="btn secondary small" type="button" id="gd_pk">Activer</button>` : ""}</li>
          <li class="ok">${shIcon("device")}<span><b>Données sur ce PC</b><small>Rien ne part ailleurs sans ton accord.</small></span></li>
        </ul>`;
      const pk = p.querySelector("#gd_pk");
      if (pk) pk.addEventListener("click", async () => {
        try {
          await send("/sec/passkey", "POST", await lkCreate(await send("/sec/passkey/options", "POST")));
          if (LK.st) LK.st.passkeys = (LK.st.passkeys || 0) + 1;
          toast("Appareil ajouté."); GD_STEPS.securite.draw(p);
        } catch (e) { toast(e.message); }
      });
    },
  },
};

GD_STEPS.comptes = {
  async draw(p) {
    const [accs, T] = await Promise.all([api("/accounts"), cdTypes()]);
    await cdProfile();
    p.innerHTML = `<p class="gd-lead">Tout le reste est déjà réglé : il ne manque que tes comptes. Relie ta banque pour que soldes et opérations
        arrivent tout seuls, ou ajoute un compte avec son solde du jour. Pour un PEA ou un compte crypto, ouvre sa fiche ensuite pour importer
        l'export du courtier ou relier la plateforme.</p>
      <div class="gd-bank">${rgMore("Relier ma banque", `<div id="gc_bank"></div>`)}</div>
      ${accs.length ? `<ul class="list gd-accs">${accs.map((a) => `<li><span class="t">${esc(a.name)}<small>${esc(a.type_label)}</small></span>
        <span class="r"><b>${a.balance == null ? "—" : cdMoney(a.group === "dettes" ? -a.balance : a.balance)}</b></span></li>`).join("")}</ul>` : ""}
      ${cdAddForm(T, "gc")}`;
    if (typeof bk2Section === "function") bk2Section(p.querySelector("#gc_bank"), () => GD_STEPS.comptes.draw(p));
    p.querySelector("#gc_f").addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await cdAddSubmit(e.target, "gc"); toast("Compte ajouté."); await GD_STEPS.comptes.draw(p); p.querySelector("#gc_n").focus(); }
      catch (err) { toast(err.message); }
    });
  },
  async save(p) {
    if (p.querySelector("#gc_n").value.trim()) await cdAddSubmit(p.querySelector("#gc_f"), "gc");    // compte tapé mais pas ajouté
    if (!(await api("/accounts")).length) throw new Error("Ajoute au moins un compte, ou passe cette étape.");
  },
};
GD_STEPS.auto = OU_GD;
GD_STEPS.finanza = MC_GD;

/* ---------- carte sur la première page ---------- */
async function gdCard(app) {
  let s;
  try { s = await gdLoad(); } catch { return; }
  if (s.finished || s.hidden || !app.isConnected) return;
  const old = app.querySelector("#gd_card");
  if (old) old.remove();
  const c = document.createElement("section");
  c.className = "card gd-card"; c.id = "gd_card";
  c.innerHTML = `<div class="card-h"><h2>Mise en route</h2><span class="more">${s.done} sur ${s.total}</span></div>
    <div class="gd-prog" aria-hidden="true"><i style="width:${Math.round((s.done / s.total) * 100)}%"></i></div>
    <div class="gd-card-row"><span class="gd-next"><small>Prochaine étape</small><b>${esc(gdTitle(s.next))}</b></span>
      <button class="btn" type="button" id="gd_go">${s.started ? "Continuer" : "Commencer"}</button>
      <button class="icon-btn" type="button" id="gd_hide" title="Masquer" aria-label="Masquer la mise en route">${shIcon("close")}</button></div>`;
  const top = app.querySelector(".topline");
  top ? top.after(c) : app.prepend(c);
  c.querySelector("#gd_go").addEventListener("click", () => gdOpen());
  c.querySelector("#gd_hide").addEventListener("click", async () => {
    try { await send("/onboarding/hidden", "PUT", { hidden: true }); c.remove(); toast("Masquée. Tu la retrouves dans Réglages."); }
    catch (e) { toast(e.message); }
  });
}

/* ---------- Réglages › Mise en route ---------- */
async function setGuide(pane) {
  let s;
  try { s = await gdLoad(); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  const chip = (x) => x.state === "done" ? `<span class="pill gd-ok">${shIcon("check")}Fait le ${gdWhen(x.at)}</span>`
    : x.state === "skipped" ? `<span class="pill gd-sk">Passée</span>` : `<span class="pill gd-td">À faire</span>`;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>${s.done} sur ${s.total} étapes terminées</h2></div>
      <div class="gd-prog" aria-hidden="true"><i style="width:${Math.round((s.done / s.total) * 100)}%"></i></div>
      <ul class="list gd-list">${s.steps.map((x, i) => `<li><span class="gd-n">${i + 1}</span>
        <span class="t">${esc(x.title)}<small>${esc(x.desc)}</small></span>
        <span class="r">${chip(x)}<button class="btn secondary small" type="button" data-gs="${x.id}">${x.state === "done" ? "Revoir" : "Ouvrir"}</button></span></li>`).join("")}</ul>
      ${s.finished ? "" : `<div class="actions"><button class="btn" type="button" id="gs_go">${s.started ? "Continuer" : "Commencer"}</button>
        ${s.hidden ? `<button class="btn secondary" type="button" id="gs_show">Afficher sur l'accueil</button>` : ""}</div>`}
      ${s.journal.length ? rgMore("Historique", `<ul class="list gd-log">${s.journal.map((j) => `<li><span class="t">${esc(j.step ? `${gdTitle(j.step)} : ${GD_ACTIONS[j.action] || j.action}` : GD_ACTIONS[j.action] || j.action)}</span>
        <span class="r muted small">${gdWhenFull(j.t)}</span></li>`).join("")}</ul>`) : ""}</section>`;
  const go = pane.querySelector("#gs_go");
  if (go) go.addEventListener("click", () => gdOpen());
  const show = pane.querySelector("#gs_show");
  if (show) show.addEventListener("click", async () => { await send("/onboarding/hidden", "PUT", { hidden: false }); setGuide(pane); });
  pane.querySelectorAll("[data-gs]").forEach((b) => b.addEventListener("click", () => gdOpen(b.dataset.gs)));
}

/* ---------- premier lancement : l'assistant s'ouvre tout seul ---------- */
async function gdBoot() {
  try { const s = await gdLoad(); if (!s.started && !s.finished) await gdOpen(); } catch { /* verrouillé ou hors ligne */ }
}
