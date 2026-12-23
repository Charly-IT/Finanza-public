const SH_ICONS = {
  expand: '<path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  coin: '<circle cx="12" cy="12" r="9"/><path d="M9.5 7.5h3.8a2.2 2.2 0 0 1 0 4.4H9.5zm0 4.4h4.3a2.3 2.3 0 0 1 0 4.6H9.5zM11 6v1.5M11 16.5V18M13.4 6v1.5M13.4 16.5V18"/>',
  bars: '<path d="M5 20V11M10 20V5M15 20v-7M20 20V8"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.6-.9 1.2-1.8-.5-1-.1-2.2 1.2-2.2H17a4 4 0 0 0 4-4c0-5.5-4-10-9-10z"/><circle cx="7.5" cy="11" r="1.2"/><circle cx="10" cy="7" r="1.2"/><circle cx="15" cy="7.5" r="1.2"/>',
  mark: '<polyline points="3 16 9 10 13 14 21 6"/><polyline points="15 6 21 6 21 12"/>',
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  brief: '<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M8 7V5.5A2.5 2.5 0 0 1 10.5 3h3A2.5 2.5 0 0 1 16 5.5V7M3 13h18"/>',
  news: '<path d="M4 11a9 9 0 0 1 9 9M4 4a16 16 0 0 1 16 16"/><circle cx="5" cy="19" r="1.2"/>',
  wallet: '<rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18M16 15h2M6 6l9-3 2 3"/>',
  book: '<path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H20v15H6.5A1.5 1.5 0 0 0 5 19.5zM5 19.5A1.5 1.5 0 0 0 6.5 21H20"/>',
  flask: '<path d="M9 3h6M10 3v6l-5.2 8.7A2.2 2.2 0 0 0 6.7 21h10.6a2.2 2.2 0 0 0 1.9-3.3L14 9V3M7.5 15h9"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
  calc: '<rect x="5" y="3" width="14" height="18" rx="2.5"/><path d="M9 7.5h6M9 12h.01M12 12h.01M15 12h.01M9 16h.01M12 16h.01M15 16h.01"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
  gear: '<path d="M10.3 3.2h3.4l.5 2.4 1.6.9 2.3-.8 1.7 2.9-1.8 1.6v1.9l1.8 1.6-1.7 2.9-2.3-.8-1.6.9-.5 2.4h-3.4l-.5-2.4-1.6-.9-2.3.8-1.7-2.9 1.8-1.6V10.2L4.2 8.6l1.7-2.9 2.3.8 1.6-.9z"/><circle cx="12" cy="12" r="2.8"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
  grid: '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
  trend: '<polyline points="3 17 9 11 13 15 21 7"/><polyline points="15 7 21 7 21 13"/>',
  pie: '<path d="M21 12A9 9 0 1 1 12 3v9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/>',
  shield: '<path d="M12 3 4.5 6v5.5c0 4.6 3.2 8.3 7.5 9.5 4.3-1.2 7.5-4.9 7.5-9.5V6z"/><path d="m9 12 2 2 4-4"/>',
  coins: '<ellipse cx="9" cy="7" rx="6" ry="3"/><path d="M3 7v5c0 1.7 2.7 3 6 3s6-1.3 6-3V7M15 11.2c3.3.2 6 1.4 6 2.8v4c0 1.7-2.7 3-6 3-2.2 0-4.1-.6-5.1-1.5"/>',
  bell: '<path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 0 0 4 0"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  alert: '<path d="M12 3 2 20h20zM12 10v4M12 17h.01"/>',
  cal: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  arrow: '<path d="M7 17 17 7M9 7h8v8"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>',
  lock: '<rect x="4.5" y="10.5" width="15" height="10.5" rx="2.5"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3M12 15v2"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  eyeoff: '<path d="M10.6 5.1A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-2.7 3.6M6.6 6.6A17 17 0 0 0 2 12s3.6 7 10 7a9.7 9.7 0 0 0 5.4-1.6M3 3l18 18M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
  scan: '<path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M9 9.5v1M15 9.5v1M12 9.5V13h-1M9.5 16a3.5 3.5 0 0 0 5 0"/>',
  device: '<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
  sync: '<path d="M20 11a8 8 0 0 0-14.3-4.9L4 8M4 4v4h4M4 13a8 8 0 0 0 14.3 4.9L20 16M20 20v-4h-4"/>',
};
Object.assign(SH_ICONS, {
  pause: '<path d="M9 6v12M15 6v12"/>',
  help: '<path d="M21 11.5a8.5 8.5 0 0 1-12.4 7.6L3.5 20.5l1.4-4.6A8.5 8.5 0 1 1 21 11.5z"/><path d="M12 8v4M12 15h.01"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
});
const shIcon = (n) => `<svg class="fzi" viewBox="0 0 24 24" aria-hidden="true">${SH_ICONS[n] || ""}</svg>`;

/* ---------- outils ---------- */
const state = { pages: [], profile: null, version: "" };
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 3500);
}
function apiClear() { /* aucune donnée gardée sur l'appareil */ }
async function apiFetch(path, opts = {}) {
  // X-Fz-Bg : la page se met à jour toute seule. Ça ne compte pas comme une utilisation (verrouillage, mise à jour quand personne n'est là)
  const bg = opts.bg || Date.now() - LIVE.touch > 60000, get = !opts.method || opts.method === "GET";
  const headers = { "Content-Type": "application/json", ...(bg ? { "X-Fz-Bg": "1" } : {}) };
  let r;
  for (let i = 1; !r; i++) {
    try { r = await fetch(`/api${path}`, { method: opts.method || "GET", body: opts.body, headers, credentials: "same-origin" }); }
    catch {                                                    // le serveur passe la main à une nouvelle version : une lecture est reprise
      if (!get || i > 3) throw Object.assign(new Error("Finanza ne répond pas. Vérifie qu'il est ouvert sur ton PC."), { off: true });
      await new Promise((ok) => setTimeout(ok, i * 500));
    }
  }
  verSeen(r.headers.get("X-Fz-V"));
  if (r.status === 401) { if (typeof lkShow === "function") lkShow().then(render); throw new Error("Finanza est verrouillée."); }
  liveSeen(+r.headers.get("X-Fz-Rev"), !!opts.method && opts.method !== "GET");
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Erreur inattendue du serveur.");
  return body;
}
const api = apiFetch;
const send = (path, method, data) => api(path, { method, body: JSON.stringify(data ?? {}) });

/* ---------- thèmes (gardés sur l'appareil) ---------- */
const SH_THEMES = [
  { id: "dark", name: "Améthyste", light: false, bg: "#0e0d11", sw: ["#0e0d11", "#1f1d24", "#cfa6df"] },
  { id: "oled", name: "Minuit", light: false, bg: "#000000", sw: ["#000000", "#151518", "#d9d9de"] },
  { id: "light", name: "Nacre", light: true, bg: "#f4f1f5", sw: ["#f4f1f5", "#ffffff", "#8b4f99"] },
  { id: "glass", name: "Verre", light: false, bg: "#16181b", sw: ["linear-gradient(160deg,#1b2230,#19151a)", "rgba(255,255,255,.22)", "#8ec5ff"] },
];
const shThemeInfo = (id) => SH_THEMES.find((t) => t.id === id) || SH_THEMES[0];
function shTheme() { try { return shThemeInfo(localStorage.getItem("finanzaTheme") || "dark").id; } catch { return "dark"; } }
function shSetTheme(id) {
  const th = shThemeInfo(id);
  document.documentElement.dataset.theme = th.id;
  try { localStorage.setItem("finanzaTheme", th.id); } catch { /* rien */ }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = th.bg;
  document.querySelectorAll("[data-theme-pick]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.themePick === th.id)));
}

/* ---------- navigation : construite à partir des pages de l'utilisateur ---------- */
function route() {
  const [a, b] = location.hash.replace(/^#\/?/, "").split("/");
  if (a === "reglages") return { name: "settings", tab: b || "pages" };
  if (TOOLS[a]) return { name: `t-${a}`, tool: a, tab: b || "" };
  const pid = a === "p" && b ? b : (state.pages[0] || {}).id;
  return { name: `p-${pid}`, pid };
}
function shBuild() {
  const pages = state.pages;
  const link = (p, cls) => `<a class="${cls}" href="#/p/${esc(p.id)}" data-route="p-${esc(p.id)}">${shIcon(p.icon)}<span>${esc(p.name)}</span></a>`;
  $("#side").innerHTML = `
    <a class="sd-brand" href="#/" aria-label="Finanza, première page"><span class="mark">${shIcon("mark")}</span><b>Finanza</b></a>
    <nav class="sd-nav" aria-label="Pages">${pages.map((p) => link(p, "sd-sp")).join("")}</nav>
    <nav class="sd-nav sd-tools" aria-label="Outils"><span class="sd-h">Outils</span>${Object.entries(TOOLS).filter(([k]) => ouShown(k)).map(([k, t]) => `<a class="sd-sp" href="#/${k}" data-route="t-${k}">${shIcon(t.icon)}<span>${esc(t.title)}</span></a>`).join("")}</nav>
    <div class="sd-foot">
      <a class="sd-sp" href="#/reglages" data-route="settings">${shIcon("gear")}<span>Réglages</span></a>
      <a class="sd-sp" href="#" role="button" title="Signaler un problème" data-support>${shIcon("help")}<span>Support</span></a>
      <span class="sd-ver">Finanza ${esc(state.version)}</span></div>`;
  $("#top").innerHTML = `<div class="tb-row">
      <a class="logo" href="#/"><span class="mark">${shIcon("mark")}</span><span class="logo-t" id="sh-title">Finanza</span></a>
      <span class="spacer"></span>
      <div class="tb-acc" role="group" aria-label="Affichage">
        <a class="icon-btn sh-bell" id="sh-bell" href="#/reglages/alertes" title="Alertes" aria-label="Alertes">${shIcon("bell")}<em hidden></em></a>
        <button class="icon-btn" id="sh-eye" type="button" title="Masquer les montants" aria-label="Masquer les montants">${shIcon("eye")}</button>
        <button class="icon-btn sh-cur" id="sh-cur" type="button" title="Afficher en dollars" aria-label="Afficher en dollars">${esc(cdViewSym())}</button>
        <button class="icon-btn" id="sh-lock" type="button" title="Verrouiller" aria-label="Verrouiller Finanza" hidden>${shIcon("lock")}</button>
        <a class="icon-btn sh-upd" id="sh-upd" href="#/reglages/maj" title="Mise à jour disponible" aria-label="Mise à jour disponible" hidden>${shIcon("download")}<em></em></a>
        <a class="icon-btn tb-set" href="#/reglages" data-route="settings" title="Réglages" aria-label="Réglages">${shIcon("gear")}</a></div></div>`;
  const tab = pages.slice(0, 4);
  $("#tabbar").innerHTML = tab.map((p) => link(p, "")).join("")
    + `<button type="button" id="sh-more" aria-haspopup="dialog">${shIcon("grid")}<span>Menu</span></button>`;
  $("#sheet").innerHTML = `<div class="sh-grip" aria-hidden="true"></div><h4>Pages</h4><div class="grid">${pages.map((p) =>
    `<a href="#/p/${esc(p.id)}" data-route="p-${esc(p.id)}">${shIcon(p.icon)}<span>${esc(p.name)}</span></a>`).join("")}
    ${Object.entries(TOOLS).filter(([k]) => ouShown(k)).map(([k, t]) => `<a href="#/${k}" data-route="t-${k}">${shIcon(t.icon)}<span>${esc(t.title)}</span></a>`).join("")}
    <a href="#/reglages" data-route="settings">${shIcon("gear")}<span>Réglages</span></a>
    <a href="#" role="button" title="Signaler un problème" data-support>${shIcon("help")}<span>Support</span></a></div>`;
  $("#sh-more").addEventListener("click", () => { $("#sheet").classList.add("open"); $("#sheet-back").classList.add("open"); });
  if (typeof lkWireTop === "function") lkWireTop();
  cdWireCur();
  updBanner();
  api("/profile").then((p) => { state.profile = p; }).catch(() => {});
  document.documentElement.style.setProperty("--top-h", `${$("#top").offsetHeight}px`);
}
function shClose() { $("#sheet").classList.remove("open"); $("#sheet-back").classList.remove("open"); }
function shHighlight(name) {
  document.querySelectorAll("[data-route]").forEach((a) => (a.dataset.route === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
}

/* ---------- pages ---------- */
function renderPage(app, r) {
  const p = state.pages.find((x) => x.id === r.pid);
  if (!p) { location.hash = "#/"; return; }
  $("#sh-title").textContent = p.name;
  document.title = `${p.name} · Finanza`;
  app.innerHTML = `<div class="topline"><h1>${esc(p.name)}</h1><span class="spacer"></span></div>
    <div class="dash" id="pg_grid"></div>
    <div class="cd-none" id="pg_empty" hidden></div>`;
  if (p.id === state.pages[0].id && typeof gdCard === "function") gdCard(app);
  cdRenderPage(app, p).catch((e) => { app.querySelector("#pg_grid").innerHTML = `<p class="empty">${esc(e.message)}</p>`; });
}

/* ---------- réglages ---------- */
const SET_TABS = [["guide", "Mise en route"], ["pages", "Pages"], ["comptes", "Comptes"], ["sources", "Sources"], ["alertes", "Alertes"], ["ia", "IA locale"], ["appareils", "Appareils"], ["apparence", "Apparence"], ["profil", "Profil"], ["moncompte", "Mon compte"], ["securite", "Sécurité"], ["sauvegarde", "Sauvegarde"], ["maj", "Mises à jour"], ["aide", "Aide"]];
async function renderSettings(app, r) {
  $("#sh-title").textContent = "Réglages";
  document.title = "Réglages · Finanza";
  app.innerHTML = `<div class="topline"><h1>Réglages</h1></div>
    <nav class="seg" role="tablist">${SET_TABS.filter(([k]) => k !== "moncompte" || state.comptes).map(([k, l]) => `<a href="#/reglages/${k}" role="tab" aria-selected="${k === r.tab}">${l}</a>`).join("")}</nav>
    <div id="set_pane" class="set-pane"></div>`;
  const pane = $("#set_pane"), cur = app.querySelector('.seg [aria-selected="true"]');
  if (cur) cur.parentElement.scrollLeft = cur.offsetLeft - (cur.parentElement.clientWidth - cur.offsetWidth) / 2;       // onglet actif visible sur téléphone
  if (r.tab === "apparence") return setTheme(pane);
  if (r.tab === "profil") return setProfile(pane);
  if (r.tab === "securite") return setSecurity(pane);
  if (r.tab === "maj") return setUpdate(pane);
  if (r.tab === "guide") return setGuide(pane);
  if (r.tab === "comptes") return setAccounts(pane);
  if (r.tab === "sources") return setSources(pane);
  if (r.tab === "alertes") return setAlerts(pane);
  if (r.tab === "aide") return setHelp(pane);
  if (r.tab === "moncompte") return setMyAccount(pane);
  if (r.tab === "ia") return setAI(pane);
  if (r.tab === "appareils") return setDevices(pane);
  if (r.tab === "sauvegarde") return setBackup(pane);
  return setPages(pane);
}

const ICONS = { home: "Maison", wallet: "Portefeuille", trend: "Courbe", pie: "Répartition", coins: "Pièces", target: "Objectif",
  cal: "Calendrier", list: "Liste", globe: "Monde", grid: "Grille", shield: "Bouclier", book: "Livre" };
function setPages(pane) {
  const ps = state.pages;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Pages</h2><span class="more">${ps.length}</span></div>
    <ul class="list set-pages">${ps.map((p, i) => `<li data-id="${esc(p.id)}">
      <select class="pg-icon" aria-label="Icône de ${esc(p.name)}">${Object.entries(ICONS).map(([ic, l]) => `<option value="${ic}"${ic === p.icon ? " selected" : ""}>${l}</option>`).join("")}</select>
      <input class="pg-name" value="${esc(tr(p.name))}" maxlength="40" aria-label="Nom de la page">
      <span class="pg-act"><button class="icon-btn" data-mv="-1" aria-label="Monter"${i === 0 ? " disabled" : ""}>${shIcon("up")}</button>
      <button class="icon-btn" data-mv="1" aria-label="Descendre"${i === ps.length - 1 ? " disabled" : ""}>${shIcon("down")}</button>
      <button class="icon-btn" data-del aria-label="Supprimer"${ps.length < 2 ? " disabled" : ""}>${shIcon("trash")}</button></span></li>`).join("")}</ul>
    <form class="actions" id="pg_add"><input id="pg_new" maxlength="40" placeholder="Nom de la nouvelle page" aria-label="Nom de la nouvelle page">
      <button class="btn" type="submit">${shIcon("plus")} Ajouter</button></form></section>
    <section class="card" id="pg_def" hidden><div class="card-h"><h2>Tableaux de bord par défaut</h2></div>
      <p class="muted">Accueil, Dépenses, Épargne, Placements et Patrimoine, avec leurs cartes. Seules les pages qui manquent sont ajoutées ;
        une page du même nom restée vide reçoit ses cartes.</p>
      <div class="actions"><button class="btn" type="button" id="pg_def_go">${shIcon("plus")} <span></span></button></div></section>`;
  ouTools(pane);
  api("/pages/defaults", { fresh: true }).then((d) => {
    const box = pane.querySelector("#pg_def");
    if (!box || !d.missing) return;
    box.hidden = false;
    box.querySelector("#pg_def_go span").textContent = d.missing > 1 ? `Ajouter les ${d.missing} tableaux de bord` : "Ajouter le tableau de bord";
    box.querySelector("#pg_def_go").addEventListener("click", act(async () => {
      const r = await send("/pages/defaults", "POST", {});
      const n = r.added + r.filled;
      toast(n > 1 ? `${n} tableaux de bord ajoutés.` : "Tableau de bord ajouté.");
    }));
  }).catch(() => {});
  const reload = async () => { state.pages = await api("/pages"); shBuild(); setPages(pane); shHighlight("settings"); };
  const act = (fn) => async (e) => { try { await fn(e); await reload(); } catch (err) { toast(err.message); } };
  pane.querySelectorAll("li[data-id]").forEach((li) => {
    const id = li.dataset.id;
    li.querySelector(".pg-name").addEventListener("change", act((e) => send(`/pages/${id}`, "PUT", { name: e.target.value })));
    li.querySelector(".pg-icon").addEventListener("change", act((e) => send(`/pages/${id}`, "PUT", { icon: e.target.value })));
    li.querySelectorAll("[data-mv]").forEach((b) => b.addEventListener("click", act(() => {
      const ids = ps.map((p) => p.id), i = ids.indexOf(id), j = i + +b.dataset.mv;
      [ids[i], ids[j]] = [ids[j], ids[i]];
      return send("/pages/order", "PUT", { ids });
    })));
    li.querySelector("[data-del]").addEventListener("click", act(() => {
      const p = ps.find((x) => x.id === id);
      if (!confirm(tr(`Supprimer la page « ${p.name} » et sa disposition ?`))) throw new Error("Rien n'a été supprimé.");
      return api(`/pages/${id}`, { method: "DELETE" });
    }));
  });
  $("#pg_add").addEventListener("submit", act(async (e) => {
    e.preventDefault();
    await send("/pages", "POST", { name: $("#pg_new").value, icon: "grid" });
  }));
}

function setTheme(pane) {
  const cur = shTheme();
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Thème</h2><span class="src none">gardé sur cet appareil</span></div>
    <div class="th-grid">${SH_THEMES.map((t) => `<button type="button" class="th-card" data-theme-pick="${t.id}" aria-pressed="${t.id === cur}">
      <span class="th-prev" style="background:${t.sw[0]}"><i style="background:${t.sw[1]}"></i><i style="background:${t.sw[1]}"></i><b style="background:${t.sw[2]}"></b></span>
      <span class="th-name">${esc(t.name)}</span></button>`).join("")}</div></section>`;
  pane.querySelectorAll("[data-theme-pick]").forEach((b) => b.addEventListener("click", () => shSetTheme(b.dataset.themePick)));
}

async function setProfile(pane) {
  const p = state.profile = await api("/profile"), pays = await api("/pays");
  if (!pane.isConnected) return;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Profil</h2></div>
    <form class="set-form" id="pf"><label for="pf_n">Prénom</label><input id="pf_n" maxlength="30" value="${esc(p.name)}">
      <label for="pf_p">Pays</label><select id="pf_p" class="bu-sel">${pays.map((c) => `<option value="${c.code}" ${c.code === p.country ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>
      <label for="pf_c">Devise</label><input id="pf_c" maxlength="3" value="${esc(p.currency)}">
      <label for="pf_l">Langue</label><select id="pf_l" class="bu-sel">${Object.entries(I18N_NAMES).map(([k, n]) => `<option value="${k}" ${p.lang === k ? "selected" : ""}>${n}</option>`).join("")}</select>
      <div class="actions"><button class="btn" type="submit">Enregistrer</button></div></form></section>`;
  $("#pf_p").addEventListener("change", async () => { const c = (await api("/pays")).find((x) => x.code === $("#pf_p").value); if (c) $("#pf_c").value = c.currency; });
  $("#pf").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { state.profile = await send("/profile", "PUT", { name: $("#pf_n").value, country: $("#pf_p").value, currency: $("#pf_c").value, lang: $("#pf_l").value });
      if (state.profile.lang !== (localStorage.getItem("fzLang") || "fr")) { localStorage.setItem("fzLang", state.profile.lang); location.reload(); return; }
      toast("Profil enregistré."); }
    catch (err) { toast(err.message); }
  });
}

async function setSecurity(pane) {
  let s;
  try { s = await api("/sec"); } catch (e) { pane.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  if (!pane.isConnected) return;
  const when = (t) => (t ? new Date(typeof t === "number" ? t * 1000 : t).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "");
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Changer le code</h2></div>
      <form class="set-form" id="sc_pin"><label for="sc_cur">Code actuel</label><input id="sc_cur" type="password" inputmode="numeric" maxlength="6" autocomplete="current-password">
        <label for="sc_new">Nouveau code (6 chiffres)</label><input id="sc_new" type="password" inputmode="numeric" maxlength="6" autocomplete="new-password">
        <div class="actions"><button class="btn" type="submit">Changer</button><button class="btn secondary" type="button" id="sc_lost">Code oublié ?</button></div></form></section>
    <section class="card"><div class="card-h"><h2>Face ID / Windows Hello</h2></div>
      <ul class="list">${s.passkeys.map((k) => `<li><span class="t">${esc(k.name)}<small>${esc(k.rp_id)} · ${when(k.created)}</small></span>
        <span class="r"><button class="btn secondary" data-pk="${esc(k.id)}">Retirer</button></span></li>`).join("")}</ul>
      ${s.passkey_ok ? `<div class="actions"><button class="btn" id="sc_pk">Ajouter cet appareil</button></div>` : `<p class="muted small">Disponible avec une adresse nommée (https).</p>`}</section>
    <section class="card"><div class="card-h"><h2>Appareils connectés</h2></div>
      <ul class="list">${s.sessions.map((x) => `<li><span class="t">${esc(x.device || x.ua || "Appareil")}${x.current ? " · cet appareil" : ""}<small>${when(x.active || x.created)}</small></span>
        <span class="r">${x.current ? "" : `<button class="btn secondary" data-ss="${esc(x.id)}">Déconnecter</button>`}</span></li>`).join("")}</ul>
      ${s.sessions.length ? "" : `<p class="muted small">Aucun appareil connecté pour l'instant.</p>`}</section>
    <section class="card"><div class="card-h"><h2>Journal des connexions</h2></div>
      <ul class="list sc-log">${s.log.map((l) => `<li><span class="t">${esc(l.kind)}<small>${when(l.t)} · ${esc(l.device || "")}</small></span>
        <span class="r ${l.ok ? "pos" : "neg"}">${l.ok ? "réussie" : "refusée"}</span></li>`).join("")}</ul>
      ${s.log.length ? "" : `<p class="muted small">Aucune connexion enregistrée.</p>`}</section>`;
  $("#sc_pin").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await send("/sec/pin", "PUT", { current: $("#sc_cur").value, pin: $("#sc_new").value }); toast("Code changé."); e.target.reset(); }
    catch (err) { toast(err.message); }
  });
  $("#sc_lost").addEventListener("click", () => { LK.lost = true; lkLockNow(); });
  pane.querySelectorAll("[data-pk]").forEach((b) => b.addEventListener("click", async () => {
    try { await api(`/sec/passkey/${encodeURIComponent(b.dataset.pk)}`, { method: "DELETE" }); setSecurity(pane); } catch (e) { toast(e.message); }
  }));
  pane.querySelectorAll("[data-ss]").forEach((b) => b.addEventListener("click", async () => {
    try { await api(`/sec/session/${encodeURIComponent(b.dataset.ss)}`, { method: "DELETE" }); setSecurity(pane); } catch (e) { toast(e.message); }
  }));
  const pk = $("#sc_pk");
  if (pk) pk.addEventListener("click", async () => {
    try {
      await send("/sec/passkey", "POST", await lkCreate(await send("/sec/passkey/options", "POST")));
      toast("Appareil ajouté."); setSecurity(pane);
    } catch (e) { toast(e.message); }
  });
}

/* ---------- mises à jour ---------- */
/* Installation demandée par l'utilisateur : la page suit l'avancement, puis se recharge dès que la nouvelle version répond (verSeen) */
async function updInstall(btn) {
  btn.disabled = true; btn.textContent = "Téléchargement…";
  try {
    await send("/update/install", "POST");
    VER.now = true;
    for (const end = Date.now() + 300000; Date.now() < end;) {
      await new Promise((ok) => setTimeout(ok, 700));
      const u = await api("/update", { bg: true }).catch(() => null), j = u ? u.job || {} : { step: "restart" };
      if (j.error) throw new Error(j.error);
      btn.textContent = j.step === "download" ? `Téléchargement… ${j.pct || 0} %` : j.step === "restart" ? "Redémarrage…" : "Installation…";
    }
    throw new Error("La mise à jour n'a pas pu s'installer. Réessaie dans un moment.");
  } catch (e) { VER.now = false; toast(e.message); btn.disabled = false; btn.textContent = "Mettre à jour"; }
}
/* Bouton en haut : seulement si une nouvelle version existe et ne s'installera pas toute seule */
async function updBanner() {
  let u;
  try { u = await api("/update", { bg: true }); } catch { return; }
  const b = $("#sh-upd");
  if (!b) return;
  b.hidden = !u.available || u.quiet;
  if (u.available) { b.title = `Version ${u.latest} disponible`; b.setAttribute("aria-label", b.title); }
}
async function setUpdate(pane, force = false) {
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Mises à jour</h2></div><p class="muted">Vérification…</p></section>`;
  let u;
  try { u = await api(`/update${force ? "?force=true" : ""}`); } catch (e) { pane.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  if (!pane.isConnected) return;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Mises à jour</h2><span class="more">version ${esc(u.current)}</span></div>
    <p>${u.available ? (u.quiet ? `La version ${esc(u.latest)} s'installera quand tu n'utiliseras pas Finanza.` : `Version ${esc(u.latest)} disponible.`)
      : u.error ? esc(u.error) : "Tu as la dernière version."}</p>
    ${u.available && u.notes ? `<pre class="upd-notes">${esc(u.notes)}</pre>` : ""}
    <div class="actions">${u.available ? (u.can_install ? `<button class="btn" id="um_go">Mettre à jour</button>`
      : `<a class="btn" href="${esc(u.url)}" target="_blank" rel="noopener noreferrer">Télécharger</a>`) : ""}
      <button class="btn secondary" id="um_chk">Vérifier maintenant</button>
      ${nvSince("").length ? `<button class="btn secondary" id="um_nv">Voir les nouveautés</button>` : ""}</div>
    <label class="al-sw"><input type="checkbox" id="um_auto" ${u.auto === false ? "" : "checked"}> Installer automatiquement</label>
    <p class="muted small">Les nouvelles versions s'installent en arrière-plan, quand tu n'utilises pas Finanza, après vérification de leur empreinte.</p></section>`;
  $("#um_auto").addEventListener("change", async (e) => { try { await send("/update", "PUT", { auto: e.target.checked }); } catch (err) { toast(err.message); } });
  const go = $("#um_go");
  if (go) go.addEventListener("click", () => updInstall(go));
  $("#um_chk").addEventListener("click", () => setUpdate(pane, true));
  if ($("#um_nv")) $("#um_nv").addEventListener("click", () => nvOpen(nvSince("").slice(0, 1)));
}
setInterval(updBanner, 6 * 3600 * 1000);

/* ---------- démarrage ---------- */
/* Chaque affichage a son propre conteneur : une page quittée pendant son chargement finit dans l'ancien, détaché, et ne recouvre plus la nouvelle. */
function freshApp(nav) {
  const old = $("#app"), app = old.cloneNode(false);
  if (nav) app.innerHTML = `<p class="loading">Chargement…</p>`; else app.append(...old.childNodes);
  old.replaceWith(app);
  fxWatch(app); fzgWatch(app);
  return app;
}
async function render(nav = false) {
  const app = freshApp(nav);
  if (nav && VER.next && !document.querySelector(".gd-back")) return verGo(true);       // une nouvelle version attend : changer de page est le bon moment
  shClose();
  LIVE.due = LIVE.typed = false; LIVE.day = cdToday();
  try {
    if (!state.pages.length) { [state.pages, state.tools] = await Promise.all([api("/pages"), api("/outils")]); shBuild(); }
    const r = route();
    shHighlight(r.name);
    if (typeof alBell === "function") alBell();
    if (r.name === "settings") await renderSettings(app, r);
    else if (r.tool) await TOOLS[r.tool].render(app, r);
    else renderPage(app, r);
    if (app.isConnected) app.focus({ preventScroll: true });
  } catch (e) {
    if (!app.isConnected) return;
    if (!e.off) spNote(e.name || "Error", "app.js", 0);
    app.innerHTML = `<p class="empty">${esc(e.message)}</p><p>${e.off ? `<button class="btn secondary small" type="button" id="off_go">Réessayer</button>`
      : `<button class="btn secondary small" type="button" data-support>${shIcon("help")}<span>Signaler un problème</span></button>`}</p>`;
    if (e.off) $("#off_go").addEventListener("click", () => location.reload());
  }
}
window.addEventListener("hashchange", () => { window.scrollTo({ top: 0, behavior: "instant" }); render(true); });

/* ---------- la page affichée suit les données ----------
   Le serveur numérote ses données (en-tête X-Fz-Rev). Si elles changent sans que cette page ait écrit (autre appareil, banque, relevé, cours du jour),
   la page se met à jour sur place. Jamais pendant une saisie, un déplacement de carte ou avec une fenêtre ouverte : elle attend la fin. */
const LIVE = { rev: 0, due: false, busy: false, typed: false, touch: Date.now(), day: "" };
const LIVE_TOOLS = ["budget", "objectifs", "plan", "projection", "paie", "dca", "impots"];
function liveSeen(rev, own) {
  if (!(rev > LIVE.rev)) return;
  if (LIVE.rev && !own) { LIVE.due = true; setTimeout(liveDraw, 700); }
  LIVE.rev = rev;
}
async function liveDraw() {
  if (!LIVE.due || LIVE.busy || LIVE.typed || VER.next || FZG.edit || document.visibilityState !== "visible" || Date.now() - LIVE.touch < 5000
    || document.querySelector(".gd-back, .sheet.open, #lock") || /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) return;
  LIVE.due = false; LIVE.busy = FX.calm = true; LIVE.day = cdToday();
  try {
    const [pages, tools] = await Promise.all([api("/pages"), api("/outils")]);
    if (JSON.stringify([pages, tools]) !== JSON.stringify([state.pages, state.tools])) { state.pages = pages; state.tools = tools; shBuild(); shHighlight(route().name); }
    const r = route(), p = pages.find((x) => x.id === r.pid);
    if (p) await cdLive($("#app"), p); else if (r.pid || LIVE_TOOLS.includes(r.tool)) await render();
  } catch { /* serveur arrêté ou verrouillé : au prochain passage */ }
  setTimeout(() => { LIVE.busy = FX.calm = false; }, 400);
}
async function livePoll() {
  if (document.visibilityState !== "visible" || document.getElementById("lock")) return;
  try { await api("/rev", { bg: true }); } catch { return; }
  if (LIVE.day !== cdToday()) LIVE.due = true;                 // minuit passé : les dates et le mois changent
  liveDraw();
}
setInterval(livePoll, 20000);
document.addEventListener("visibilitychange", livePoll);
["pointerdown", "keydown", "wheel", "touchmove"].forEach((ev) => window.addEventListener(ev, () => { LIVE.touch = Date.now(); }, { passive: true, capture: true }));
document.addEventListener("input", (e) => { if (e.target.closest("#app")) LIVE.typed = true; }, true);

/* ---------- une nouvelle version s'est installée derrière la page ----------
   Chaque réponse du serveur porte sa version (en-tête X-Fz-V). Si ce n'est plus celle de cette page, la page se recharge : tout de suite si elle
   n'est pas à l'écran, sinon au prochain changement de page ou après une minute sans y toucher. Jamais pendant une saisie. */
const PAGE_V = (document.currentScript.src.match(/[?&]v=([\w.]+)/) || [])[1] || "";
const VER = { next: "", now: false, busy: false };
const verFree = () => !LIVE.typed && !FZG.edit && !document.querySelector(".gd-back, .sheet.open") && !/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName);
function verSeen(v, now) {
  if (!v || !PAGE_V || v === PAGE_V || VER.next === v) return;
  try { if (sessionStorage.getItem("fzMaj") === v) return; } catch { /* rien */ }      // déjà rechargée pour cette version : une fois suffit
  VER.next = v; verGo(now);
}
async function verGo(now) {
  if (!VER.next || VER.busy) return;
  if (!now && !VER.now && !(verFree() && (document.visibilityState !== "visible" || Date.now() - LIVE.touch > 60000))) return;
  VER.busy = true;
  try { sessionStorage.setItem("fzMaj", VER.next); } catch { /* rien */ }
  try {                                                      // téléphone : l'interface gardée sur l'appareil est remplacée d'abord, sinon l'ancienne reviendrait
    const sw = navigator.serviceWorker, reg = sw && await sw.getRegistration();
    if (reg) {
      const pris = new Promise((ok) => { sw.addEventListener("controllerchange", ok, { once: true }); setTimeout(ok, 8000); });
      await reg.update();
      if (reg.installing || reg.waiting) await pris;
    }
  } catch { /* hors ligne */ }
  location.reload();
}
setInterval(verGo, 2000);
setInterval(async () => {                                    // page cachée ou verrouillée : elle ne lit plus rien, elle se renseigne quand même
  if (document.visibilityState === "visible" && !document.getElementById("lock")) return;
  try { verSeen((await (await fetch("/api/health")).json()).version); } catch { /* serveur arrêté */ }
}, 60000);
/* Téléphone : le nom de la page passe dans le bandeau quand le grand titre est sorti de l'écran */
window.addEventListener("scroll", () => document.body.classList.toggle("sh-past", window.scrollY > 56), { passive: true });
$("#sheet-back").addEventListener("click", shClose);
$("#sheet").addEventListener("click", (e) => { if (e.target.closest("a")) shClose(); });
/* Langue du profil (choisie à l'installation ou sur un autre appareil) : appliquée avant tout affichage, écran du code compris.
   Renvoie true quand la page se recharge. */
function shLang(l) {
  if (!I18N_NAMES[l] || l === I18N_LANG) return false;
  try { localStorage.setItem("fzLang", l); if (localStorage.getItem("fzLang") !== l) return false; } catch { return false; }
  location.reload();
  return true;
}
(async () => {
  shSetTheme(shTheme());
  let h = {};
  try { h = await (await fetch("/api/health")).json(); } catch { /* hors ligne */ }
  state.version = h.version || ""; state.comptes = !!h.comptes;
  verSeen(h.version, true);
  if (VER.busy || shLang(h.lang)) return;
  if (typeof lkBoot === "function") await lkBoot();
  await render();
  if (typeof gdBoot === "function") await gdBoot();
  nvBoot();
  updBanner();
  if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(() => {});
})();
