/* Mouvements de l'interface : courts, doux, jamais gênants. Entrée des pages et des cartes en cascade, pastille qui glisse
   sous l'onglet choisi, chiffres qui se déroulent, fondu des logos. Rien ne bouge si Windows demande de réduire les animations.
   Préfixe fx. Chargé avant app.js. */
const FX_OFF = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const FX_SEG = {};                 // dernière position de la pastille, par barre d'onglets
const FX = { calm: false };        // page mise à jour toute seule : rien ne s'anime

/* Barres d'onglets : une pastille unique glisse de l'ancien onglet au nouveau, même quand la page est redessinée */
function fxSeg(seg) {
  const on = seg.querySelector('[aria-selected="true"], [aria-pressed="true"], a.on, button.on');
  let pill = seg.querySelector(":scope > .fx-pill");
  if (!on) { if (pill) pill.style.opacity = "0"; return; }
  if (!pill) { pill = document.createElement("span"); pill.className = "fx-pill"; pill.setAttribute("aria-hidden", "true"); seg.prepend(pill); }
  seg.classList.add("fx-seg");
  const key = [...seg.children].filter((c) => c !== pill).map((c) => c.textContent.trim()).join("|").slice(0, 200);
  const box = { x: on.offsetLeft, y: on.offsetTop, w: on.offsetWidth, h: on.offsetHeight };
  const prev = FX_SEG[key];
  const put = (b) => { pill.style.transform = `translate(${b.x}px, ${b.y}px)`; pill.style.width = `${b.w}px`; pill.style.height = `${b.h}px`; };
  if (prev && !FX_OFF && (prev.x !== box.x || prev.w !== box.w) && !pill.dataset.set) {
    pill.style.transition = "none"; put(prev); pill.getBoundingClientRect();
    pill.style.transition = "";
  }
  put(box);
  pill.style.opacity = "1";
  pill.dataset.set = "1";
  FX_SEG[key] = box;
  // barre plus large que l'écran : elle glisse une fois jusqu'à l'onglet choisi. Jamais la page, ni la position donnée au doigt
  const at = `${box.x}:${seg.clientWidth}`;
  if (seg.scrollWidth > seg.clientWidth && seg.dataset.at !== at) seg.scrollTo({ left: box.x - (seg.clientWidth - box.w) / 2, behavior: FX_OFF || FX.calm ? "instant" : "smooth" });
  seg.dataset.at = at;
}

/* Chiffres clés : se déroulent de 0 à leur valeur à la première apparition (pas quand les montants sont masqués) */
const FX_NUM = /([+\-−]?)(\d{1,3}(?:[\s\u00a0\u202f]\d{3})+|\d+)(,\d+)?/;
function fxCount(el) {
  if (FX_OFF || el.dataset.fxc || document.body.classList.contains("fz-hide") || el.closest("[data-fzm]")) return;
  el.dataset.fxc = "1";
  if (FX.calm) return;
  const node = [...el.childNodes].find((n) => n.nodeType === 3 && FX_NUM.test(n.nodeValue));
  if (!node) return;
  const txt = node.nodeValue, m = txt.match(FX_NUM);
  const dec = m[3] ? m[3].length - 1 : 0;
  const target = parseFloat(m[2].replace(/\D/g, "") + (m[3] ? "." + m[3].slice(1) : ""));
  if (!Number.isFinite(target) || target < 10) return;
  const fmt = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
  const t0 = performance.now(), dur = 700;
  const step = (t) => {
    if (!node.isConnected) return;
    const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 4);
    if (k >= 1 || document.body.classList.contains("fz-hide")) { node.nodeValue = txt; return; }
    node.nodeValue = txt.replace(FX_NUM, `${m[1]}${fmt.format(target * e)}`);
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/* Cartes plus bas dans la page : apparaissent en arrivant à l'écran. Chaque carte cachée est surveillée dès qu'elle l'est,
   pour ne jamais rester invisible. */
const FX_IO = "IntersectionObserver" in window ? new IntersectionObserver((es) => es.forEach((e) => {
  if (!e.isIntersecting) return;
  e.target.classList.remove("fx-in-late"); e.target.classList.add("fx-in");
  e.target.addEventListener("animationend", () => e.target.classList.remove("fx-in"), { once: true });
  FX_IO.unobserve(e.target);
}), { rootMargin: "0px 0px 40px 0px" }) : null;

/* Nouvelles cartes : entrée en cascade, une seule fois par carte */
function fxCards(root) {
  let i = 0;
  root.querySelectorAll(".card:not([data-fxi]), .dm-stat:not([data-fxi])").forEach((c) => {
    c.dataset.fxi = "1";
    if (FX_OFF || FX.calm || c.closest(".sheet, .gd-back")) return;
    const r = c.getBoundingClientRect();
    if (r.top > window.innerHeight + 200) { if (FX_IO) { c.classList.add("fx-in-late"); FX_IO.observe(c); } return; }
    c.style.setProperty("--fx-i", Math.min(i++, 12));
    c.classList.add("fx-in");
    c.addEventListener("animationend", () => c.classList.remove("fx-in"), { once: true });
  });
}

let FX_RAF = 0;
function fxScan() {
  FX_RAF = 0;
  const app = document.getElementById("app");
  if (!app) return;
  fxCards(app);
  document.querySelectorAll(".seg").forEach(fxSeg);
  document.querySelectorAll(".sheet .grid a").forEach((a, i) => a.style.setProperty("--n", i));
  app.querySelectorAll(".big, .cd-big, .dm-total, .hm-total").forEach(fxCount);
}
function fxSoon() { if (!FX_RAF) FX_RAF = requestAnimationFrame(fxScan); }

const FX_OBS = new MutationObserver(fxSoon);
function fxWatch(app) { FX_OBS.disconnect(); FX_OBS.observe(app, { childList: true, subtree: true }); fxSoon(); }
function fxStart() {
  const app = document.getElementById("app");
  if (!app) return;
  fxWatch(app);
  window.addEventListener("resize", () => document.querySelectorAll(".seg").forEach(fxSeg));
  // Toast : glisse depuis le bas
  const t = document.getElementById("toast");
  if (t) new MutationObserver(() => { if (!t.hidden) { t.classList.remove("fx-toast"); void t.offsetWidth; t.classList.add("fx-toast"); } })
    .observe(t, { attributes: true, attributeFilter: ["hidden"], childList: true });
  fxSoon();
}
/* Nouvelle page : la précédente s'efface, la suivante arrive */
function fxPage() {
  const app = document.getElementById("app");
  if (!app || FX_OFF) return;
  app.classList.remove("fx-page"); void app.offsetWidth; app.classList.add("fx-page");
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", fxStart); else fxStart();
window.addEventListener("hashchange", fxPage);
