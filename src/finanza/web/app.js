const SH_ICONS = {
  edit: '<path d="M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17z"/><path d="M14.2 7.8l3 3"/>',
  gift: '<rect x="4" y="9.5" width="16" height="11" rx="2"/><path d="M3 9.5h18M12 9.5v11M12 9.5C9.3 9.5 7 8.3 7 6.3A2.2 2.2 0 0 1 9.2 4C11.2 4 12 7 12 9.5zM12 9.5c2.7 0 5-1.2 5-3.2A2.2 2.2 0 0 0 14.8 4C12.8 4 12 7 12 9.5z"/>',
  heart: '<path d="M12 20.3S4 15.6 4 9.9A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 8 2.3c0 5.7-8 10.4-8 10.4z"/>',
  car: '<path d="M3.5 16.5v-3.7l2.2-5A2 2 0 0 1 7.5 6.5h9a2 2 0 0 1 1.8 1.3l2.2 5v3.7zM4 12.5h16"/><circle cx="7.5" cy="17" r="1.8"/><circle cx="16.5" cy="17" r="1.8"/>',
  plane: '<path d="M21 3 3 10.5l6.8 2.7L12.5 20zM21 3 9.8 13.2"/>',
  expand: '<path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  coin: '<circle cx="12" cy="12" r="9"/><path d="M9.5 7.5h3.8a2.2 2.2 0 0 1 0 4.4H9.5zm0 4.4h4.3a2.3 2.3 0 0 1 0 4.6H9.5zM11 6v1.5M11 16.5V18M13.4 6v1.5M13.4 16.5V18"/>',
  bars: '<path d="M5 20V11M10 20V5M15 20v-7M20 20V8"/>',
  image: '<rect x="3.5" y="5" width="17" height="14" rx="2.5"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17.2l4.6-4.4 3.6 3.2 3-2.6 5 4.2"/>',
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
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  pause: '<path d="M9 6v12M15 6v12"/>',
  help: '<path d="M21 11.5a8.5 8.5 0 0 1-12.4 7.6L3.5 20.5l1.4-4.6A8.5 8.5 0 1 1 21 11.5z"/><path d="M12 8v4M12 15h.01"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
  pc: '<path d="M3 5h18v11H3zM8.5 20h7M12 16v4"/>',
  clock: '<path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13.5V12l3 2"/>',
  next: '<path d="m9 5 7 7-7 7"/>',
  back: '<path d="m15 5-7 7 7 7"/>',
  bank: '<path d="M3 9 12 4l9 5M4 10h16M5 10v9m4-9v9m6-9v9m4-9v9M3 20h18"/>',
  user: '<path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 8a8 8 0 0 1 16 0"/>',
  flag: '<path d="M6 21V4m0 1h12l-2.5 4L18 13H6"/>',
  lang: '<path d="M3.5 5.5h9M8 3.5v2m2.8 0c-.6 4-3 6.8-6.8 8.5m1.8-5.5c1 2.4 3 4.4 5.7 5.5M12 20.5l4.3-10.5 4.2 10.5M13.6 17h5.4"/>',
  box: '<path d="M4 7h16v13H4zM3 4h18v3H3zM9 11h6"/>',
  chip: '<path d="M8 8h8v8H8zM10 3v5m4-5v5m-4 8v5m4-5v5M3 10h5m-5 4h5m8-4h5m-5 4h5"/>',
  inbox: '<path d="M12 3v9.5M8.5 9l3.5 3.5L15.5 9M4 13.5h4a4 4 0 0 0 8 0h4V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19z"/>',
});
Object.assign(SH_ICONS, {                                       // catégories du budget
  cart: '<path d="M3 4h2l2.2 11.5h10.5l2.5-8H6"/><circle cx="9" cy="19" r="1.5"/><circle cx="17" cy="19" r="1.5"/>',
  bread: '<path d="M4.6 19.4a2.6 2.6 0 0 1 0-3.7L15.7 4.6a2.6 2.6 0 0 1 3.7 3.7L8.3 19.4a2.6 2.6 0 0 1-3.7 0z"/><path d="m7.6 13 2 2.4M11 9.6l2 2.4M14.4 6.2l2 2.4"/>',
  basket: '<path d="M3.5 10h17l-1.7 8.4a2 2 0 0 1-2 1.6H7.2a2 2 0 0 1-2-1.6zM7.5 10l3-6M16.5 10l-3-6M9.7 13.5v3M14.3 13.5v3"/>',
  fork: '<path d="M7 3v6M4 3v4a3 3 0 0 0 6 0V3M7 10v11M16 3v18M16 3c-2 2-3 5-3 8h3"/>',
  burger: '<path d="M4 10a8 7 0 0 1 16 0M3 12h18M4 15h16M5 18h14"/>',
  bag: '<path d="M5 9h14l1 11H4zM8 9V7a4 4 0 0 1 8 0v2"/>',
  cup: '<path d="M4 8h13v8a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4zM17 10h1a3 3 0 0 1 0 6h-1"/>',
  film: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 4v16M16 4v16M4 9h4M16 9h4M4 15h4M16 15h4"/>',
  ticket: '<path d="M4 7a2 2 0 0 0 0 4v2a2 2 0 0 0 0 4h16a2 2 0 0 0 0-4v-2a2 2 0 0 0 0-4zM12 8v2M12 14v2"/>',
  pad: '<path d="M7 9h10a4 4 0 0 1 3.8 5l-1 3a2 2 0 0 1-3.2 1l-2.1-2H9.5l-2.1 2a2 2 0 0 1-3.2-1l-1-3A4 4 0 0 1 7 9zM7 12v4M5 14h4M16 13h.1M18 15h.1"/>',
  dumbbell: '<path d="M3 9v6M6 7v10M18 7v10M21 9v6M6 12h12"/>',
  bed: '<path d="M3 19V9M3 15h18v4M21 12v7M6 15v-3a3 3 0 0 1 6 0v3M3 19v2M21 19v2"/>',
  dice: '<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="8" cy="8" r=".7"/><circle cx="16" cy="8" r=".7"/><circle cx="12" cy="12" r=".7"/><circle cx="8" cy="16" r=".7"/><circle cx="16" cy="16" r=".7"/>',
  smoke: '<path d="M3 15h14v4H3zM17 15h3v4h-3M8 12c-2-2 2-3 0-5M13 12c-2-2 2-3 0-5"/>',
  fuel: '<path d="M5 21V4h11v17M5 8h11M8 11h5v5H8zM16 7h2l2 3v7a2 2 0 0 1-4 0"/>',
  plug: '<path d="M8 4v5M16 4v5M6 9h12v3a6 6 0 0 1-12 0zM12 18v3"/>',
  road: '<path d="M8 21 10 3M16 21 14 3M12 6v3M12 12v3M12 18v2"/>',
  parking: '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M9 18V6h5a4 4 0 0 1 0 8H9"/>',
  train: '<path d="M6 20V7a6 6 0 0 1 12 0v13M6 15h12M9 20l-2 2M15 20l2 2M9 8h6"/>',
  bus: '<path d="M4 18V7a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v11zM4 13h16M7 18v3M17 18v3M8 8h8"/>',
  key: '<circle cx="8" cy="12" r="4"/><path d="M12 12h9M17 12v3M20 12v2"/>',
  tool: '<path d="M14 6a5 5 0 0 0-6 6l-5 5a2 2 0 0 0 3 3l5-5a5 5 0 0 0 6-6l-3 3-3-3z"/>',
  bolt: '<path d="M13 3 5 13h6l-1 8 9-11h-6z"/>',
  drop: '<path d="M12 3S5 11 5 15a7 7 0 0 0 14 0c0-4-7-12-7-12z"/>',
  sofa: '<path d="M5 12V9a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v3M3 12a2 2 0 0 1 4 0v5h10v-5a2 2 0 0 1 4 0v7H3zM5 19v2M19 19v2"/>',
  umbrella: '<path d="M3 12a9 9 0 0 1 18 0H3zM12 12v6a3 3 0 0 0 6 0"/>',
  play: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9 5 3-5 3z"/>',
  cloud: '<path d="M7 18h10a4 4 0 0 0 0-8 6 6 0 0 0-11-1 4.5 4.5 0 0 0 1 9z"/>',
  pill: '<path d="M13.4 4.6a4.24 4.24 0 0 1 6 6l-8.8 8.8a4.24 4.24 0 0 1-6-6zM9 9l6 6"/>',
  tooth: '<path d="M7 4c-3 0-4 2-4 5 0 4 2 11 4 11 2 0 2-6 5-6s3 6 5 6 4-7 4-11c0-3-1-5-4-5-2 0-3 1-5 1s-3-1-5-1z"/>',
  glasses: '<circle cx="7" cy="13" r="4"/><circle cx="17" cy="13" r="4"/><path d="M11 13h2M3 11l-1-2M21 11l1-2"/>',
  scissors: '<circle cx="6" cy="17" r="3"/><circle cx="6" cy="7" r="3"/><path d="m8 9 12 11M8 15 20 4"/>',
  shirt: '<path d="m8 4 4 2 4-2 5 3-3 5-2-1v10H8V11l-2 1-3-5z"/>',
  shop: '<path d="M4 10h16v11H4zM3 10l2-6h14l2 6M3 10a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0M9 21v-6h6v6"/>',
  toy: '<circle cx="12" cy="13.4" r="7"/><path d="M7.2 8.4a2.5 2.5 0 1 1 2.6-2.2M16.8 8.4a2.5 2.5 0 1 0-2.6-2.2M9.6 12.4h.01M14.4 12.4h.01M10.2 15.9c1.1.9 2.5.9 3.6 0"/>',
  paw: '<circle cx="6" cy="8" r="2"/><circle cx="12" cy="5" r="2"/><circle cx="18" cy="8" r="2"/><path d="M7 16a5 4 0 0 1 10 0c0 3-2 4-5 4s-5-1-5-4z"/>',
  cash: '<rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="3"/><path d="M6 9h.1M18 15h.1"/>',
  cap: '<path d="m3 9 9-5 9 5-9 5zM7 12v5c3 2 7 2 10 0v-5M21 9v6"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/>',
  undo: '<path d="M8.5 4.5 4 9l4.5 4.5M4 9h10a5.25 5.25 0 0 1 0 10.5h-4"/>',
  hand: '<circle cx="14.5" cy="6" r="3"/><path d="M3 13.2h3.2l2.6-.9c1-.3 2 0 2.7.8l.7.9h3.1a1.6 1.6 0 0 1 0 3.2h-3.6M16.6 15.6l2.6-1.7a1.4 1.4 0 0 1 1.8 2.1l-3.1 3.2a3.4 3.4 0 0 1-2.4 1H9.6L6.2 19H3"/>',
  stamp: '<path d="M8 12V9a4 4 0 0 1 8 0v3l3 3v2H5v-2zM4 20h16"/>',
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

/* ---------- thèmes : chaque appareil garde le sien ; le dernier choisi est proposé à un nouvel appareil ---------- */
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
  shAppIcon(th.id);
}
/* App installée (iPhone, Windows) : son icône prend les couleurs du thème. Dans un navigateur, rien ne se passe. */
let SH_ICON_T = null;
function shAppIcon(id) {
  clearTimeout(SH_ICON_T);
  SH_ICON_T = setTimeout(() => {
    try {
      if (lkNat()) { Promise.resolve(lkNatCall({ action: "icon", theme: id })).catch(() => {}); return; }
      const inv = (window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke) || (window.__TAURI_INTERNALS__ && window.__TAURI_INTERNALS__.invoke);
      if (inv) Promise.resolve(inv("set_theme_icon", { theme: id })).catch(() => {});
    } catch { /* app plus ancienne : icône fixe */ }
  }, 1200);
}

/* L'app Windows n'ouvre pas de nouvelle fenêtre : un lien vers un site s'y ouvre dans le navigateur (Edge, présent sur tout Windows). */
const shWin = () => !!(window.__TAURI_INTERNALS__ || window.__TAURI__) && navigator.userAgent.includes("Windows");
const shHere = (url) => (shWin() ? `<a class="btn secondary" href="${esc(url)}">Continuer ici</a>` : "");      // sans navigateur : dans cette fenêtre, et le retour ramène à Finanza
document.addEventListener("click", (e) => {
  const a = shWin() && !e.defaultPrevented && e.target.closest && e.target.closest('a[target="_blank"]');
  if (!a || !/^https?:$/.test(a.protocol)) return;
  e.preventDefault();
  location.href = `microsoft-edge:${a.href}`;
});

/* Photo de fond du thème Verre (Réglages) : f = { v: son numéro, d: part de noir en %, pour que le texte reste lisible } */
function shFond(f) {
  let el = document.getElementById("fond");
  state.fond = f || null;
  if (!f) { if (el) el.remove(); return; }
  if (!el) { el = document.createElement("div"); el.id = "fond"; el.setAttribute("aria-hidden", "true"); document.body.prepend(el); }
  const url = `/api/fond?v=${Number(f.v)}`, im = new Image();
  im.onload = () => { el.style.setProperty("--fd", Number(f.d) / 100); el.style.setProperty("--fi", `url("${url}")`); el.classList.add("on"); };
  im.src = url;
}

/* ---------- navigation : construite à partir des pages de l'utilisateur ---------- */
function route() {
  const [a, b] = location.hash.replace(/^#\/?/, "").split("/");
  if (a === "reglages") return { name: "settings", tab: b || "" };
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
    <nav class="sd-nav sd-tools" aria-label="Outils"><span class="sd-h">Outils</span>${ouList().filter(([k]) => ouShown(k)).map(([k, t]) => `<a class="sd-sp" href="#/${k}" data-route="t-${k}">${shIcon(t.icon)}<span>${esc(t.title)}</span></a>`).join("")}</nav>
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
    ${ouList().filter(([k]) => ouShown(k)).map(([k, t]) => `<a href="#/${k}" data-route="t-${k}">${shIcon(t.icon)}<span>${esc(t.title)}</span></a>`).join("")}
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
setInterval(updBanner, 6 * 3600 * 1000);

/* ---------- démarrage ---------- */
/* Chaque affichage a son propre conteneur : une page quittée pendant son chargement finit dans l'ancien, détaché, et ne recouvre plus la nouvelle.
   La même page redessinée ne rejoue pas son arrivée : elle disparaîtrait un instant. */
function freshApp(nav) {
  const old = $("#app"), app = old.cloneNode(false);
  if (nav) app.innerHTML = `<p class="loading">Chargement…</p>`; else app.append(...old.childNodes);
  app.classList.toggle("fx-still", !nav);
  old.replaceWith(app);
  fxWatch(app); fzgWatch(app);
  return app;
}
/* Le cadre d'un outil (titre, onglets) et la place de son contenu. Quand la page se met à jour toute seule, l'ancien contenu reste affiché
   jusqu'à ce que le nouveau soit prêt : elle ne se vide pas, et la lecture garde sa place. */
function toolFrame(app, id, html) {
  const old = FX.calm ? app.querySelector(`#${id}`) : null, kept = old ? [...old.childNodes] : [];
  app.innerHTML = html;
  const pane = app.querySelector(`#${id}`);
  if (kept.length) pane.replaceChildren(...kept);
  return pane;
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
const shTop = () => window.scrollTo({ top: 0, behavior: "instant" });      // les formulaires s'ouvrent sous le titre : on y remonte (une grille qui se redispose couperait un défilement doux)
function shShut() {                                                                         // fiche d'un compte, PDF : une fenêtre appartient à sa page
  document.querySelectorAll(".gd-back:has(.cd-cat)").forEach((b) => b.remove());
  if (!document.querySelector(".gd-back")) document.documentElement.classList.remove("gd-on");
}
window.addEventListener("hashchange", () => { shShut(); window.scrollTo({ top: 0, behavior: "instant" }); render(true); });

/* ---------- la page affichée suit les données ----------
   Le serveur numérote ses données (en-tête X-Fz-Rev). Si elles changent sans que cette page ait écrit (autre appareil, banque, relevé, cours du jour),
   la page se met à jour sur place. Jamais pendant une saisie, un déplacement de carte ou avec une fenêtre ouverte : elle attend la fin. */
const LIVE = { rev: 0, due: false, busy: false, typed: false, touch: Date.now(), day: "" };
const LIVE_TOOLS = ["budget", "objectifs", "plan", "projection", "paie", "dca", "impots", "crypto"];
function liveSeen(rev, own) {
  if (!(rev > LIVE.rev)) return;
  if (LIVE.rev && !own) { LIVE.due = true; setTimeout(liveDraw, 700); }
  LIVE.rev = rev;
}
async function liveDraw() {
  if (!LIVE.due || LIVE.busy || LIVE.typed || VER.next || FZG.edit || document.visibilityState !== "visible" || Date.now() - LIVE.touch < 5000
    || document.querySelector(".gd-back, .sheet.open, #lock") || /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) return;
  LIVE.due = false; LIVE.busy = FX.calm = true; LIVE.day = cdToday();
  if (window.scrollY) document.body.style.minHeight = `${document.documentElement.scrollHeight}px`;       // plus courte un instant, la page remonterait
  try {
    const [pages, tools] = await Promise.all([api("/pages"), api("/outils")]);
    if (JSON.stringify([pages, tools]) !== JSON.stringify([state.pages, state.tools])) { state.pages = pages; state.tools = tools; shBuild(); shHighlight(route().name); }
    const r = route(), p = pages.find((x) => x.id === r.pid);
    if (p) await cdLive($("#app"), p); else if (r.pid || LIVE_TOOLS.includes(r.tool)) await render();
  } catch { /* serveur arrêté ou verrouillé : au prochain passage */ }
  setTimeout(() => { LIVE.busy = FX.calm = false; document.body.style.minHeight = ""; }, 400);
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
  let h = {}, premier = false;                               // premier : ce navigateur n'a encore choisi aucun thème
  try { premier = !localStorage.getItem("finanzaTheme"); } catch { /* rien */ }
  shSetTheme(shTheme());
  try { h = await (await fetch("/api/health")).json(); } catch { /* hors ligne */ }
  if (premier && h.theme) shSetTheme(h.theme);
  state.version = h.version || ""; state.comptes = !!h.comptes;
  verSeen(h.version, true);
  if (VER.busy || shLang(h.lang)) return;
  if (typeof lkBoot === "function") await lkBoot();
  shFond(h.fond);
  await render();
  if (!premier && !h.theme && shTheme() !== "dark") send("/profile", "PUT", { theme: shTheme() }).catch(() => {});      // choisi avant que le thème ne suive les données
  if (typeof gdBoot === "function") await gdBoot();
  nvBoot();
  updBanner();
  if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(() => {});
})();
