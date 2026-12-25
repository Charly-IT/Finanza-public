// Service worker : l'interface (jamais les données) s'ouvre depuis une copie locale, instantanément et hors ligne.
const CACHE = "finanza-shell-__VERSION__";
const SHELL = ["./", "index.html", "style.css", "i18n.js", "motion.js", "fzc.js", "fzgrid.js", "lock.js", "cards.js", "sources.js", "backup.js", "budget.js", "goals.js", "accueil.js", "projection.js", "analyse.js", "direct.js", "outils.js", "plan.js", "epargne.js", "impots.js", "expat.js", "crypto.js", "bourse.js", "support.js", "moncompte.js", "alerts.js", "help.js", "bank.js", "services.js", "guide.js", "nouveautes.js", "reglages.js", "app.js", "fonts/inter-latin.woff2", "manifest.webmanifest"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
// Notifications (Réglages › Alertes) : toucher la notification ouvre Finanza sur la bonne page
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data.json(); } catch { /* message vide */ }
  e.waitUntil(self.registration.showNotification(d.title || "Finanza", { body: d.body || "", icon: "icons/icon-192.png", badge: "icons/icon-192.png", data: { url: d.url || "/" } }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = new URL(e.notification.data.url || "/", location.origin);
  if (url.origin !== location.origin) return;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((cs) => {
    const c = cs[0];
    return c ? c.focus().then(() => c.navigate(url.href)).catch(() => self.clients.openWindow(url.href)) : self.clients.openWindow(url.href);
  }));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/") || url.origin !== location.origin) return;
  e.respondWith(caches.open(CACHE).then(async (c) => {
    const hit = await c.match(e.request, { ignoreSearch: true });
    const net = fetch(e.request.url, { cache: "no-cache", credentials: "same-origin" })
      .then((r) => { if (r.ok) c.put(e.request, r.clone()); return r; }).catch(() => hit);
    return hit || net;
  }));
});
