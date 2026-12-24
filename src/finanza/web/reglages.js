/* Finanza : les Réglages. Une seule page : ce qui se change souvent s'y change, le reste y montre sa valeur du moment et s'ouvre d'un clic.
   Un écran par sujet, jamais plus d'un niveau. Préfixe rg. */

/* Les écrans : leur nom, et ce qui les dessine (alertes, banque, sources… sont dans leur propre fichier) */
const RG = {
  comptes: ["Comptes", (p) => setAccounts(p)],
  banque: ["Banque", (p) => setBank(p)],
  finary: ["Finary", (p) => setFinary(p)],
  ibkr: ["Interactive Brokers", (p) => setIbkr(p)],
  imports: ["Imports automatiques", (p) => setImports(p)],
  alertes: ["Alertes", (p) => setAlerts(p)],
  sources: ["Sources de données", (p) => setSources(p)],
  securite: ["Sécurité", (p) => setSecurity(p)],
  sauvegarde: ["Sauvegarde", (p) => setBackup(p)],
  appareils: ["Téléphone et autres PC", (p) => setDevices(p)],
  moncompte: ["Mon compte", (p) => setMyAccount(p)],
  pages: ["Pages et menu", (p) => { RG_POS.page = ""; return setPages(p); }],
  ia: ["IA locale", (p) => setAI(p)],
  maj: ["Mises à jour", (p) => setUpdate(p)],
  aide: ["Aide", (p) => setHelp(p)],
  guide: ["Mise en route", (p) => setGuide(p)],
};
const RG_POS = { y: 0, back: false, page: "" };              // « ‹ Réglages » ramène à l'endroit que l'on a quitté ; la page en cours de modification

/* Une ligne qui ouvre un écran. v : sa valeur du moment et, s'il faut attirer l'œil, « mid » ou « acc » ; raw : un nom propre, jamais traduit */
const rgLink = (tab, icon, v = [], raw = false) => `<li><a class="rg-r" href="#/reglages/${tab}">${shIcon(icon)}<span class="t">${RG[tab][0]}</span>
  <span class="rg-v ${v[1] || ""}" data-rg="${tab}" ${raw ? `translate="no"` : ""}>${esc(v[0] || "")}</span>${shIcon("next")}</a></li>`;
/* Une ligne à interrupteur : elle se touche sur toute sa largeur */
const rgSwitch = (attrs, name, on, small = "") => `<label class="rg-r"><span class="t">${name}${small ? `<small>${small}</small>` : ""}</span>
  <input type="checkbox" role="switch" class="sw" ${attrs} ${on ? "checked" : ""}></label>`;
/* Une partie repliée, avec sa valeur du moment à droite s'il y en a une */
const rgMore = (title, body, val = "") => `<details class="rg-more"><summary><span class="t">${title}</span>${val ? `<span class="rg-v">${val}</span>` : ""}</summary><div>${body}</div></details>`;
const rgDevice = (name) => shIcon(/iphone|ipad|android|phone|tablet/i.test(name) ? "device" : "pc");
const rgFail = (pane, e) => { pane.innerHTML = `<p class="empty">${esc(e.message)}</p>`; };
/* Un interrupteur enregistre tout de suite ; si le serveur refuse, il revient où il était */
const rgSave = (el, fn) => el.addEventListener("change", async () => {
  try { await fn(el.checked); } catch (e) { toast(e.message); if (el.isConnected) el.checked = !el.checked; }
});
const rgDir = (f) => (f.split(/[\\/]/).filter(Boolean).pop() || "").replace(/^Downloads$/, "Téléchargements");      // le nom du dossier suffit, son chemin est en infobulle
const rgDay = (t) => {
  if (!t) return ["Aucune", "mid"];
  const day = (d) => Math.round(new Date(d.getFullYear(), d.getMonth(), d.getDate(), 12) / 864e5), n = day(new Date()) - day(new Date(t * 1000));
  return n < 1 ? ["Aujourd'hui"] : n === 1 ? ["Hier"] : [`Il y a ${n} jours`, n > 3 ? "mid" : ""];
};
const rgBank = (s) => (s.bank_check ? ["À vérifier", "mid"] : !s.banks.length ? ["Non reliée"] : [s.banks.length > 1 ? `${s.banks.length} banques` : s.banks[0]]);

async function renderSettings(app, r) {
  const sub = Object.hasOwn(RG, r.tab || ""), [title, draw] = sub ? RG[r.tab] : ["Réglages", rgHome];
  ouTitle(title);
  app.innerHTML = `<div class="topline rg-top">${sub ? `<a class="rg-back" href="#/reglages">${shIcon("back")}<span>Réglages</span></a>` : ""}<h1>${title}</h1></div>
    <div id="set_pane" class="rg"></div>`;
  const back = app.querySelector(".rg-back");
  if (back) back.addEventListener("click", () => { RG_POS.back = true; });
  return draw($("#set_pane"));
}

/* ---------- la page d'accueil des Réglages ---------- */
async function rgHome(pane) {
  const y = RG_POS.back ? RG_POS.y : 0;
  RG_POS.back = false;
  const [p, pays, s] = await Promise.all([api("/profile"), api("/pays"), api("/reglages")]);
  state.profile = p;
  if (!pane.isConnected) return;
  const g = s.guide, th = shTheme(), money = new Intl.DisplayNames(I18N_LOCALE, { type: "currency" });
  const curs = [...new Set([...GD_CURRENCIES.map(([c]) => c), ...pays.map((c) => c.currency), p.currency])]
    .map((c) => [c, money.of(c).replace(/^./, (x) => x.toUpperCase())]).sort((a, b) => a[1].localeCompare(b[1], I18N_LOCALE));
  const pick = (id, list, cur, raw) => `<select id="${id}" ${raw ? `translate="no"` : ""}>${list.map(([v, n]) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
  const field = (icon, name, id, html) => `<li><label class="rg-r" for="${id}">${shIcon(icon)}<span class="t">${name}</span>${html}</label></li>`;
  const card = (title, rows) => `<section class="card"><div class="card-h"><h2>${title}</h2></div><ul class="rg-l">${rows.join("")}</ul></section>`;
  const many = (n, one, more) => [n ? `${n} ${n > 1 ? more : one}` : "Aucun"];
  pane.classList.add("rg-home");
  pane.innerHTML = `${g.finished ? "" : `<section class="card rg-gd"><b>Mise en route</b>
      <span class="gd-prog" role="progressbar" aria-valuemin="0" aria-valuemax="${g.total}" aria-valuenow="${g.done}" aria-label="Progression"><i style="width:${Math.round((g.done / g.total) * 100)}%"></i></span>
      <span class="muted small">${g.done} sur ${g.total}</span><button class="btn small" type="button" id="rg_go">${g.done ? "Continuer" : "Commencer"}</button></section>`}
    ${card("Général", [
      field("user", "Prénom", "rg_n", `<input id="rg_n" maxlength="30" value="${esc(p.name)}" placeholder="Ton prénom" autocomplete="off">`),
      field("flag", "Pays", "rg_p", pick("rg_p", pays.map((c) => [c.code, c.name]), p.country)),
      field("coins", "Devise", "rg_c", pick("rg_c", curs, p.currency, true)),
      field("lang", "Langue", "rg_la", pick("rg_la", Object.entries(I18N_NAMES), p.lang, true)),
      `<li><div class="rg-r">${shIcon("palette")}<span class="t">Thème</span><span class="rg-th" role="group" aria-label="Thème">${SH_THEMES.map((t) =>
        `<button type="button" data-theme-pick="${t.id}" aria-pressed="${t.id === th}" title="${t.name}" aria-label="${t.name}" style="background:${t.sw[0]}"><i style="background:${t.sw[2]}"></i></button>`).join("")}</span></div></li>`,
      `<li class="rg-fd"><div class="rg-r">${shIcon("image")}<span class="t">Photo de fond</span><input type="file" id="rg_fi" accept="image/jpeg,image/png,image/webp" hidden>
        <button type="button" class="btn secondary small" id="rg_fd">${state.fond ? "Changer" : "Choisir"}</button><button type="button" class="icon-btn" id="rg_fx" title="Retirer la photo" aria-label="Retirer la photo" ${state.fond ? "" : "hidden"}>${shIcon("trash")}</button></div></li>`])}
    ${card("Finances", [
      rgLink("comptes", "wallet", many(s.accounts, "compte", "comptes")),
      rgLink("banque", "bank", rgBank(s), !s.bank_check && s.banks.length === 1),
      rgLink("imports", "inbox", [s.imports ? "Activés" : "Désactivés"]),
      rgLink("alertes", "bell", [s.alerts ? "Activées" : "Désactivées"]),
      rgLink("sources", "globe", [s.sources ? `${s.sources} activée${s.sources > 1 ? "s" : ""}` : "Désactivées"])])}
    ${card("Accès et sauvegarde", [
      rgLink("securite", "lock", [s.passkeys ? "Code et biométrie" : "Code à 6 chiffres"]),
      rgLink("sauvegarde", "box", rgDay(s.backup)),
      rgLink("appareils", "device", s.sync_check ? ["À vérifier", "mid"] : [s.sync ? "Synchronisé" : ""]),
      ...(state.comptes ? [rgLink("moncompte", "user", s.account_check ? ["À vérifier", "mid"] : [s.account || "Facultatif"], !!s.account && !s.account_check)] : [])])}
    ${card("Application", [
      rgLink("pages", "grid", many(state.pages.length, "page", "pages")),
      rgLink("ia", "chip"),
      rgLink("maj", "download", s.update ? [`${s.update} disponible`, "acc"] : [`Version ${state.version}`]),
      rgLink("aide", "help")])}`;
  if (y) window.scrollTo({ top: y, behavior: "instant" });
  pane.querySelectorAll("label.rg-r").forEach((l) => l.addEventListener("click", (e) => {      // toute la ligne ouvre la liste, pas seulement sa valeur
    const s = l.querySelector("select");
    if (!s || s.contains(e.target)) return;
    e.preventDefault(); s.focus();
    try { s.showPicker(); } catch { /* navigateur plus ancien */ }
  }));
  pane.addEventListener("click", (e) => { if (e.target.closest("a.rg-r")) RG_POS.y = window.scrollY; });
  const save = async (body) => { try { state.profile = await send("/profile", "PUT", body); return true; } catch (e) { toast(e.message); return false; } };
  let base = p.currency;
  const moved = () => {                                      // la monnaie des comptes a changé : le bouton du haut et l'affichage converti repartent de zéro
    $("#rg_c").value = state.profile.currency;
    if (state.profile.currency === base) return;
    base = state.profile.currency; CD_VIEW.cur = null; CD_VIEW.fx = 1;
    try { localStorage.removeItem("fzView"); } catch { /* rien */ }
    shBuild(); shHighlight("settings");
  };
  $("#rg_n").addEventListener("change", async (e) => { if (await save({ name: e.target.value })) toast("Enregistré."); });
  $("#rg_p").addEventListener("change", async (e) => { if (await save({ country: e.target.value })) { moved(); toast("Enregistré."); } });
  $("#rg_c").addEventListener("change", async (e) => { if (await save({ currency: e.target.value })) { moved(); toast("Enregistré."); } });
  $("#rg_la").addEventListener("change", async (e) => {
    if (!(await save({ lang: e.target.value }))) return;
    try { localStorage.setItem("fzLang", state.profile.lang); } catch { /* rien */ }
    location.reload();
  });
  pane.querySelectorAll("[data-theme-pick]").forEach((b) => b.addEventListener("click", () => { shSetTheme(b.dataset.themePick); save({ theme: b.dataset.themePick }); }));
  const fond = async (go) => {
    $("#rg_fd").disabled = $("#rg_fx").disabled = true;
    try { shFond(await go()); } catch (e) { toast(e.message); }
    if (!$("#rg_fd")) return;
    $("#rg_fd").disabled = $("#rg_fx").disabled = false; $("#rg_fi").value = "";
    $("#rg_fd").textContent = state.fond ? "Changer" : "Choisir"; $("#rg_fx").hidden = !state.fond;
  };
  $("#rg_fd").addEventListener("click", () => $("#rg_fi").click());
  $("#rg_fi").addEventListener("change", (e) => { const f = e.target.files[0]; if (f) fond(async () => send("/fond", "PUT", await rgPhoto(f))); });
  $("#rg_fx").addEventListener("click", () => fond(async () => { await send("/fond", "DELETE"); return null; }));
  if ($("#rg_go")) $("#rg_go").addEventListener("click", () => gdOpen());
  api("/ia").then((i) => {                                   // demande à Ollama : la page ne l'attend pas
    const v = pane.querySelector('[data-rg="ia"]');
    if (v) v.textContent = OU_JOB[i.job.state] ? "Installation…" : !i.ready ? "Non installée" : i.enabled ? "Activée" : "Désactivée";
  }).catch(() => {});
}

/* Photo de fond : réduite ici avant l'enregistrement. Plus elle est claire, plus elle est assombrie, pour que le texte reste lisible. */
async function rgPhoto(file) {
  let im;
  try { im = await createImageBitmap(file, { imageOrientation: "from-image" }); } catch { throw new Error("Image illisible. Choisis une photo JPG, PNG ou WebP."); }
  const draw = (from, w, h) => {
    const c = document.createElement("canvas"), g = c.getContext("2d");
    c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
    g.imageSmoothingQuality = "high"; g.drawImage(from, 0, 0, c.width, c.height);
    return c;
  };
  const k = Math.min(1, 2400 / Math.max(im.width, im.height)), big = draw(im, im.width * k, im.height * k);
  const px = draw(draw(big, 256, 256), 32, 32).getContext("2d").getImageData(0, 0, 32, 32).data, lum = [];
  for (let i = 0; i < px.length; i += 4) lum.push(.2126 * px[i] + .7152 * px[i + 1] + .0722 * px[i + 2]);
  const top = lum.sort((a, b) => a - b)[Math.floor(lum.length * .9)], dim = Math.round(Math.min(.85, Math.max(0, (top - 52) / Math.max(1, top - 10))) * 100);
  const blob = (type, q) => new Promise((ok) => big.toBlob(ok, type, q));
  let out = null;
  for (const q of [.82, .65, .45]) {
    out = await blob("image/webp", q);
    if (!out || out.type !== "image/webp") out = await blob("image/jpeg", q);      // Safari n'écrit pas le WebP
    if (out.size < 1200000) break;
  }
  const data = await new Promise((ok, ko) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1]); r.onerror = ko; r.readAsDataURL(out); });
  return { data, dim };
}

/* ---------- Banque, et imports automatiques ---------- */
async function setBank(pane) {
  await cdProfile();
  pane.innerHTML = `<section class="card" id="bk2_box"></section>`;
  return bk2Section($("#bk2_box"), null);
}
async function setImports(pane) {
  let accs, pay;
  try { [accs, pay] = await Promise.all([api("/accounts"), api("/paie")]); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  pane.innerHTML = `<section class="card" id="im_rel"></section><section class="card" id="im_pay"></section>`;
  buWatch($("#im_rel"), buAccounts(accs));
  ouPayWatch($("#im_pay"), pay.watch);
}

/* ---------- Pages et menu ---------- */
const ICONS = { home: "Maison", wallet: "Portefeuille", trend: "Courbe", pie: "Répartition", coins: "Pièces", target: "Objectif",
  cal: "Calendrier", list: "Liste", globe: "Monde", grid: "Grille", shield: "Bouclier", book: "Livre" };
function setPages(pane) {
  const ps = state.pages, open = RG_POS.page;
  const edit = (p) => `<div class="pg-ed"><label>Nom<input class="pg-name" value="${esc(tr(p.name))}" maxlength="40"></label>
      <div class="pg-ics" role="group" aria-label="Icône">${Object.entries(ICONS).map(([ic, l]) => `<button type="button" data-ic="${ic}" aria-pressed="${ic === p.icon}" title="${l}" aria-label="${l}">${shIcon(ic)}</button>`).join("")}</div>
      <div class="actions"><button class="btn small" type="button" data-ok>Terminé</button>
        ${ps.length > 1 ? `<button class="btn secondary small" type="button" data-del>${shIcon("trash")}<span>Supprimer la page</span></button>` : ""}</div></div>`;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Pages</h2><button class="btn secondary small" type="button" id="pg_new">${shIcon("plus")}<span>Ajouter</span></button></div>
      <ul class="rg-l pg-l">${ps.map((p, i) => `<li data-id="${esc(p.id)}"><div class="rg-r">${shIcon(p.icon)}
        <button class="t" type="button" data-edit aria-expanded="${p.id === open}">${esc(p.name)}</button>
        <button class="icon-btn" type="button" data-mv="-1" aria-label="Monter"${i === 0 ? " disabled" : ""}>${shIcon("up")}</button>
        <button class="icon-btn" type="button" data-mv="1" aria-label="Descendre"${i === ps.length - 1 ? " disabled" : ""}>${shIcon("down")}</button></div>${p.id === open ? edit(p) : ""}</li>`).join("")}</ul>
      <div class="actions" id="pg_def" hidden><button class="btn secondary small" type="button">${shIcon("plus")}<span></span></button></div></section>`;
  ouTools(pane);
  const show = (id) => { RG_POS.page = id; setPages(pane); };
  const menu = async () => { state.pages = await api("/pages"); shBuild(); shHighlight("settings"); };
  const act = (fn) => async () => { try { await fn(); await menu(); if (pane.isConnected) setPages(pane); } catch (err) { toast(err.message); } };
  $("#pg_new").addEventListener("click", act(async () => { RG_POS.page = (await send("/pages", "POST", { name: tr("Nouvelle page"), icon: "grid" })).id; }));
  pane.querySelectorAll(".pg-l > li").forEach((li) => {
    const id = li.dataset.id, name = li.querySelector(".pg-name"), rm = li.querySelector("[data-del]"), row = li.querySelector("[data-edit]");
    row.addEventListener("click", () => show(id === open ? "" : id));
    li.querySelectorAll("[data-mv]").forEach((b) => b.addEventListener("click", act(() => {
      const ids = ps.map((p) => p.id), i = ids.indexOf(id), j = i + +b.dataset.mv;
      [ids[i], ids[j]] = [ids[j], ids[i]];
      return send("/pages/order", "PUT", { ids });
    })));
    if (!name) return;
    // nom et icône : enregistrés sur place, sans redessiner l'écran sous le doigt
    const put = async (body) => { try { const p = await send(`/pages/${id}`, "PUT", body); await menu(); return p; } catch (err) { toast(err.message); return null; } };
    name.addEventListener("change", async () => { const p = await put({ name: name.value }); if (p) row.textContent = p.name; });
    name.addEventListener("keydown", (e) => { if (e.key === "Enter") name.blur(); });
    li.querySelectorAll("[data-ic]").forEach((b) => b.addEventListener("click", async () => {
      const p = await put({ icon: b.dataset.ic });
      if (!p) return;
      li.querySelector(".rg-r > .fzi").outerHTML = shIcon(p.icon);
      li.querySelectorAll("[data-ic]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    }));
    li.querySelector("[data-ok]").addEventListener("click", () => show(""));
    if (rm) bkConfirm(rm, "Supprimer la page et ses cartes ?", async () => { await api(`/pages/${id}`, { method: "DELETE" }); await menu(); show(""); });
    if (name.value === tr("Nouvelle page")) name.select();
  });
  api("/pages/defaults", { fresh: true }).then((d) => {
    const box = pane.querySelector("#pg_def");
    if (!box || !d.missing) return;
    box.hidden = false;
    box.querySelector("span").textContent = d.missing > 1 ? `Ajouter les ${d.missing} tableaux de bord d'origine` : "Ajouter le tableau de bord d'origine";
    box.querySelector("button").addEventListener("click", act(async () => {
      const r = await send("/pages/defaults", "POST", {}), n = r.added + r.filled;
      toast(n > 1 ? `${n} tableaux de bord ajoutés.` : "Tableau de bord ajouté.");
    }));
  }).catch(() => {});
}

/* ---------- Sécurité ---------- */
async function setSecurity(pane) {
  let s;
  try { s = await api("/sec"); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  const when = (t) => (t ? new Date(typeof t === "number" ? t * 1000 : t).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "");
  const nat = lkNat(), can = nat || s.passkey_ok, mine = nat && s.devices.some((d) => d.id === lkDevId());
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Déverrouillage</h2></div>
      <ul class="rg-l"><li><div class="rg-r">${shIcon("lock")}<span class="t">Code à 6 chiffres</span><button class="btn secondary small" type="button" id="sc_open" aria-expanded="false" aria-controls="sc_pin">Changer</button></div>
          <form class="rg-f" id="sc_pin" hidden><label>Code actuel<input id="sc_cur" type="password" inputmode="numeric" maxlength="6" autocomplete="current-password" required></label>
            <label>Nouveau code (6 chiffres)<input id="sc_new" type="password" inputmode="numeric" maxlength="6" autocomplete="new-password" required></label>
            <div class="actions"><button class="btn small" type="submit">Changer le code</button><button class="btn secondary small" type="button" id="sc_lost">Code oublié ?</button></div></form></li>
        <li><div class="rg-r">${shIcon("scan")}<span class="t">${nat ? "Face ID" : "Face ID / Windows Hello"}${can ? "" : `<small>Disponible avec une adresse nommée (https).</small>`}</span>
          ${mine ? `<span class="rg-v">Activé</span>` : can ? `<button class="btn secondary small" type="button" id="sc_pk">Ajouter cet appareil</button>` : ""}</div></li>
        ${s.devices.map((k) => `<li><div class="rg-r rg-in"><span class="t"><span translate="no">${esc(k.name)}</span><small>${when(k.created)}</small></span><button class="btn secondary small" type="button" data-dv="${esc(k.id)}">Retirer</button></div></li>`).join("")}
        ${s.passkeys.map((k) => `<li><div class="rg-r rg-in"><span class="t"><span translate="no">${esc(k.name)}</span><small>${when(k.created)}</small></span><button class="btn secondary small" type="button" data-pk="${esc(k.id)}">Retirer</button></div></li>`).join("")}
        <li><div class="rg-r">${shIcon("clock")}<span class="t">Verrouillage automatique</span><span class="rg-v">${Math.round((s.idle_s || 900) / 60)} min</span></div></li></ul></section>
    <section class="card"><div class="card-h"><h2>Appareils connectés</h2></div>
      ${s.sessions.length ? `<ul class="rg-l">${s.sessions.map((x) => `<li><div class="rg-r">${rgDevice(x.device || x.ua || "")}<span class="t"><span translate="no">${esc(x.device || x.ua || "Appareil")}</span><small>${when(x.active || x.created)}</small></span>
        ${x.current ? `<span class="rg-v">Cet appareil</span>` : `<button class="btn secondary small" type="button" data-ss="${esc(x.id)}">Déconnecter</button>`}</div></li>`).join("")}</ul>`
        : `<p class="muted small">Aucun appareil connecté pour l'instant.</p>`}
      ${s.log.length ? rgMore("Journal des connexions", `<ul class="list sc-log">${s.log.map((l) => `<li><span class="t">${esc(l.kind)}<small>${when(l.t)} · ${esc(l.device || "")}</small></span>
        <span class="r ${l.ok ? "pos" : "neg"}">${l.ok ? "réussie" : "refusée"}</span></li>`).join("")}</ul>`) : ""}</section>`;
  const f = $("#sc_pin"), pk = $("#sc_pk");
  $("#sc_open").addEventListener("click", (e) => { f.hidden = !f.hidden; e.currentTarget.setAttribute("aria-expanded", String(!f.hidden)); if (!f.hidden) $("#sc_cur").focus(); });
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await send("/sec/pin", "PUT", { current: $("#sc_cur").value, pin: $("#sc_new").value }); toast("Code changé."); setSecurity(pane); }
    catch (err) { toast(err.message); }
  });
  $("#sc_lost").addEventListener("click", () => { LK.lost = true; lkLockNow(); });
  const drop = (b, path, after) => bkConfirm(b, "Confirmer", async () => { await api(path, { method: "DELETE" }); if (after) after(); setSecurity(pane); });
  pane.querySelectorAll("[data-dv]").forEach((b) => drop(b, `/sec/device/${encodeURIComponent(b.dataset.dv)}`, () => {
    if (b.dataset.dv !== lkDevId()) return;
    try { localStorage.removeItem("fzDevId"); Promise.resolve(lkNatCall({ action: "reset" })).catch(() => {}); } catch { /* hors de l'app iPhone */ }
  }));
  pane.querySelectorAll("[data-pk]").forEach((b) => drop(b, `/sec/passkey/${encodeURIComponent(b.dataset.pk)}`));
  pane.querySelectorAll("[data-ss]").forEach((b) => drop(b, `/sec/session/${encodeURIComponent(b.dataset.ss)}`));
  if (pk) pk.addEventListener("click", async () => {
    try {
      await lkAdd();
      toast("Appareil ajouté."); setSecurity(pane);
    } catch (e) { toast(e.message); }
  });
}

/* ---------- Mises à jour ---------- */
async function setUpdate(pane, force = false) {
  pane.innerHTML = `<section class="card"><p class="muted">Vérification…</p></section>`;
  let u;
  try { u = await api(`/update${force ? "?force=true" : ""}`); } catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  pane.innerHTML = `<section class="card"><div class="rg-st">${shIcon(u.available ? "download" : u.error ? "alert" : "check")}<div>
      <b>${u.available ? `Version ${esc(u.latest)} disponible` : u.error ? "Vérification impossible" : "Finanza est à jour"}</b>
      <p class="muted small">${u.available ? (u.quiet ? "Elle s'installera quand tu n'utiliseras pas Finanza." : `Tu as la version ${esc(u.current)}.`) : u.error ? esc(u.error) : `Version ${esc(u.current)}`}</p></div></div>
    <div class="actions">${u.available ? (u.can_install ? `<button class="btn" type="button" id="um_go">Mettre à jour</button>`
      : `<a class="btn" href="${esc(u.url)}" target="_blank" rel="noopener noreferrer">Télécharger</a>`) : ""}
      <button class="btn secondary" type="button" id="um_chk">Vérifier maintenant</button>
      ${!u.available && nvSince("").length ? `<button class="btn secondary" type="button" id="um_nv">Voir les nouveautés</button>` : ""}</div>
    ${u.available && u.notes ? rgMore("Ce qui change", `<pre class="upd-notes">${esc(u.notes)}</pre>`) : ""}
    <ul class="rg-l rg-sep"><li>${rgSwitch('id="um_auto"', "Installer automatiquement", u.auto !== false, "En arrière-plan, quand tu n'utilises pas Finanza.")}</li></ul></section>`;
  rgSave($("#um_auto"), (on) => send("/update", "PUT", { auto: on }));
  const go = $("#um_go");
  if (go) go.addEventListener("click", () => updInstall(go));
  $("#um_chk").addEventListener("click", () => setUpdate(pane, true));
  if ($("#um_nv")) $("#um_nv").addEventListener("click", () => nvOpen(nvSince("").slice(0, 1)));
}
