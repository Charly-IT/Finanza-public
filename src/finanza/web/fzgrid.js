"use strict";
/* Grille des tableaux de bord : chaque carte occupe un nombre entier de colonnes (sur 12) et de rangées, alignées sur la
   même trame. En mode « Disposition », les cartes se déplacent (poignée en haut) et se redimensionnent (coin en bas à
   droite) ; la disposition est gardée sur le serveur, page par page. Sur téléphone : une colonne, l'ordre seul compte.
   Préfixe fzg / FZG_. Chargé avant app.js ; utilise $, esc, api, toast, shIcon. */

/* Trame de 46 px (30 + 16 d'espace). Une hauteur enregistrée vaut deux pas : les dispositions d'avant la 1.13 restent identiques. */
const FZG_ROW = 30, FZG_GAP = 16, FZG_U = FZG_ROW + FZG_GAP, FZG_COLS = 12, FZG_MAX_H = 32, FZG_AUTO_MAX = 90;
let FZG_MEM = {};
try { FZG_MEM = JSON.parse(sessionStorage.getItem("fzgMem") || "{}"); } catch { /* rien */ }
const FZG = { layouts: null, edit: false, saveT: null };
const FZG_SNAP = [3, 4, 6, 8, 9, 12];        // largeurs par défaut : quelques tailles seulement, pour une grille nette

/* Colonnes selon la place disponible : 12 sur grand écran, 6 sur écran moyen, 1 sur téléphone (l'ordre seul compte). */
const fzgCols = (g) => { const w = g ? g.clientWidth : window.innerWidth; return w >= 1080 ? 12 : w >= 620 ? 6 : 1; };
const fzgWide = (g) => fzgCols(g) > 1;
const fzgSlug = (t) => (t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40);

async function fzgLoad() {
  if (FZG.layouts) return FZG.layouts;
  try { FZG.layouts = await api("/layouts", { fresh: true }); } catch { FZG.layouts = {}; }
  return FZG.layouts;
}

/* Clé stable de chaque carte : son id, sinon data-k, sinon son titre, sinon sa place. */
function fzgKeys(grid) {
  const seen = {};
  return [...grid.children].filter((c) => c.nodeType === 1 && !c.hidden && c.matches("section, .card, [data-k]")).map((c, i) => {
    const hd = c.querySelector("h2, .kicker, .hm-h");
    const txt = (hd?.textContent || "").split(/[·●•(]|\d/)[0].trim().split(/\s+/).slice(0, 4).join(" ");
    // identifiant sans « _ » : c'est la forme des dispositions déjà enregistrées (« pj_all » -> « pjall »)
    let k = c.dataset.k || (c.id || hd?.id || "").replace(/_/g, "") || fzgSlug(txt) || `c${i}`;
    if (seen[k]) k = `${k}-${++seen[k]}`; else seen[k] = 1;
    c.dataset.fzk = k;
    return c;
  });
}

function fzgDefaultW(c) {
  const m = (c.className.match(/\bc-(\d+)\b/) || [])[1];
  const w = m ? +m : +(c.dataset.w || 12);
  if (w === 7) return 8;                   // 7 + 5 -> 8 + 4 : la paire remplit toujours la ligne
  if (w === 5) return 4;
  return FZG_SNAP.reduce((a, b) => (Math.abs(b - w) < Math.abs(a - w) ? b : a), 12);
}

function fzgPage(grid) {
  const r = (typeof route === "function" && route().name) || "page";
  const all = [...document.querySelectorAll("#app .fzg")];
  return `${r}${all.indexOf(grid) > 0 ? `:${all.indexOf(grid)}` : ""}`;
}

/* Applique la disposition gardée (ou celle par défaut) à toutes les grilles de la page. */
async function fzgApply(root = document.getElementById("app")) {
  const grids = [...root.querySelectorAll(".dash, .hm")].filter((g) => !g.closest(".fz-focus") && !g.classList.contains("hm-loading")
    && !g.querySelector(":scope > .qt-col"));      // fiches (action, crypto) : colonnes libres, hauteur du contenu
  if (!grids.length) return;
  const L = await fzgLoad();
  const y0 = window.scrollY;           // la mesure des hauteurs (span 1) raccourcit la page un instant : on garde la position
  grids.forEach((g) => {
    g.classList.add("fzg");
    g.classList.remove("fixed");
    g.style.height = "";
    const page = fzgPage(g);
    g.dataset.fzgPage = page;
    const cards = fzgKeys(g);
    const lay = L[page] || {};
    const order = [...(lay.order || [])];
    const natural = [...cards].sort((a, b) => (a.dataset.o ?? 999) - (b.dataset.o ?? 999));    // ordre par défaut de la page
    natural.forEach((c) => { if (!order.includes(c.dataset.fzk)) order.push(c.dataset.fzk); });
    const cols = fzgCols(g), f = FZG_COLS / cols;
    g.dataset.cols = cols;
    g.classList.toggle("fzg-on", cols > 1);
    g.style.gridTemplateColumns = cols > 1 ? `repeat(${cols}, minmax(0, 1fr))` : "";
    const placed = [];
    cards.forEach((c) => {
      const k = c.dataset.fzk, sz = (lay.size || {})[k] || {};
      c.style.order = order.indexOf(k);
      if (cols === 1) { c.style.gridColumn = ""; c.style.gridRow = ""; return; }
      const w12 = Math.max(2, Math.min(FZG_COLS, sz.w || +c.dataset.w || fzgDefaultW(c)));
      c.dataset.w12 = w12;
      const span = Math.max(1, Math.ceil(w12 / f));
      c.style.gridColumn = `span ${span}`;
      const user = sz.h ? Math.round(sz.h * 2) : 0, base = Math.round((+c.dataset.h || 0) * 2);
      const body = c.classList.contains("cd-card") ? c.querySelector(":scope > .cd-b") : null, waiting = !!body && !body.childElementCount;
      c.style.gridRow = "span 1";
      const foot = body ? Math.max(0, parseFloat(getComputedStyle(c).paddingBottom) - 6) : 0;       // sa marge du bas n'est pas dans scrollHeight : c'est .cd-b qui déborde
      let need = Math.ceil((c.scrollHeight + foot + (c.offsetHeight - c.clientHeight) + 2 + FZG_GAP) / FZG_U);
      const mem = `${page}:${k}:${w12}`;
      const side = !waiting && c.querySelector(".dm-u-l");     // mesurée sur son texte : la courbe, elle, remplit la place donnée
      if (side && side.scrollHeight) need = Math.max(Math.ceil(([...side.children].reduce((n, x) => Math.max(n, x.offsetTop + x.offsetHeight), 0) - side.offsetTop + 48 + FZG_GAP) / FZG_U), Math.round(base * .9), 6);
      if (waiting) need = FZG_MEM[mem] || base || need;         // pas encore remplie : sa dernière hauteur connue, pour que rien ne bouge
      else FZG_MEM[mem] = need;
      placed.push({ c, span, user, base, o: order.indexOf(k), h: Math.max(1, Math.min(FZG_AUTO_MAX, user ? Math.max(user, need) : need)) });
    });
    if (cols === 1) {                    // téléphone : les chiffres clés vont par deux ; le dernier d'une série impaire prend toute la largeur
      let run = [];
      const end = () => { run.forEach((c, i) => c.classList.toggle("fzg-solo", run.length % 2 === 1 && i === run.length - 1)); run = []; };
      [...cards].sort((a, b) => a.style.order - b.style.order).forEach((c) => { if ((c.dataset.type || "").startsWith("s-")) run.push(c); else end(); });
      end();
    }
    try { sessionStorage.setItem("fzgMem", JSON.stringify(FZG_MEM)); } catch { /* rien */ }
    placed.sort((x, y) => x.o - y.o);
    /* Une rangée = les cartes qui remplissent la largeur ; toutes prennent la hauteur de la plus haute. Les petites cartes
       prévues l'une sous l'autre au bout de la rangée se partagent cette même hauteur. */
    for (let i = 0; i < placed.length;) {
      let j = i, used = 0;
      const wide = (x, span) => { x.span = span; x.c.style.gridColumn = `span ${span}`; };
      if (cols === 6) {                  // écran moyen : quatre chiffres clés vont deux par deux, au lieu de trois et un seul étiré
        let n = i;
        while (n < placed.length && placed[n].span === 2 && (placed[n].c.dataset.type || "").startsWith("s-")) n++;
        if (n - i === 4) placed.slice(i, n).forEach((x) => wide(x, 3));
      }
      while (j < placed.length && used + placed[j].span <= cols) used += placed[j++].span;
      if (j === i) j = i + 1;
      if (cols === 6 && used && used < cols && (i || j < placed.length)) {       // les largeurs arrondies laissent un vide au bout : la dernière carte le prend
        wide(placed[j - 1], placed[j - 1].span + cols - used); used = cols;
      }
      const row = placed.slice(i, j), tall = Math.max(...row.map((x) => x.base));
      // cartes courtes d'un côté de la rangée (à droite, ou à gauche) : celles qui suivent se rangent dessous
      let t = row.length, k = 0;
      while (t > 1 && row[t - 1].base && row[t - 1].base < tall) t--;
      if (t === row.length) while (k < row.length - 1 && row[k].base && row[k].base < tall) k++;
      const short = t < row.length ? row.slice(t) : row.slice(0, k), layers = [short], room = short.reduce((n, x) => n + x.span, 0);
      if (short.length && used === cols) {
        for (let sum = short[0].base; j < placed.length;) {
          const layer = []; let w = 0, q = j;
          while (q < placed.length && placed[q].base && w + placed[q].span <= room) { w += placed[q].span; layer.push(placed[q++]); }
          if (!layer.length || w !== room || sum + layer[0].base > tall) break;
          sum += layer[0].base; layers.push(layer); j = q;
        }
      }
      const heads = layers.length > 1 ? row.filter((x) => !short.includes(x)) : row, piles = layers.length > 1 ? layers : [];
      const high = piles.map((l) => Math.max(...l.map((x) => x.h)));
      const sum = high.reduce((n, x) => n + x, 0), top = Math.max(...heads.map((x) => x.h), sum);
      // tout en bas de la page, face à une très longue liste, une petite carte garde sa hauteur : pas de grand cadre vide
      const free = j >= placed.length && row.length > 1, own = (h) => free && h * 1.6 < top;
      heads.forEach((x) => { x.c.style.gridRow = `span ${x.user || (piles.length && own(x.h)) ? x.h : top}`; });
      let left = top;
      piles.forEach((l, n) => {
        const h = own(sum) ? high[n] : n === piles.length - 1 ? left : high[n] + Math.floor((top - sum) / piles.length);
        left -= h;
        l.forEach((x) => { x.c.style.gridRow = `span ${x.user ? x.h : h}`; });
      });
      i = j;
    }
    requestAnimationFrame(() => cards.forEach((c) => c.classList.toggle("fzg-more", cols > 1 && c.scrollHeight - c.clientHeight > 4 && c.scrollTop + c.clientHeight < c.scrollHeight - 4)));
    cards.forEach((c) => { if (!c.dataset.fzgSc) { c.dataset.fzgSc = "1"; c.addEventListener("scroll", () => c.classList.toggle("fzg-more", c.scrollTop + c.clientHeight < c.scrollHeight - 4), { passive: true }); } });
    if (FZG.edit) fzgDecorate(g);
    const sig = cards.map((c) => `${c.dataset.fzk}:${c.style.gridColumn}:${c.style.gridRow}:${c.style.order}`).join("|") + `|${g.clientWidth}`;
    const seen = (g.dataset.fzgSeen || "").split("\n");
    if (sig !== g.dataset.fzgSig && !seen.includes(sig)) {   // tailles changées : les graphiques se redessinent à la bonne taille
      g.dataset.fzgSeen = [sig, ...seen].slice(0, 4).join("\n");   // un graphique qui fait varier la hauteur de sa carte ne relance pas en boucle
      g.dataset.fzgSig = sig;
      clearTimeout(FZG.rsT);
      FZG.rsT = setTimeout(() => window.dispatchEvent(new Event("resize")), 60);
    } else g.dataset.fzgSig = sig;
  });
  if (Math.abs(window.scrollY - y0) > 1) window.scrollTo({ top: y0, behavior: "instant" });      // le défilement doux du site ferait voir l'aller-retour
  fzgBar();
}

function fzgState(g) {
  const cards = [...g.querySelectorAll(":scope > [data-fzk]")].sort((a, b) => (+a.style.order) - (+b.style.order));
  const size = {};
  cards.forEach((c) => {
    const w = +c.dataset.w12, h = +(c.style.gridRow.match(/span (\d+)/) || [])[1];
    if (w && h) size[c.dataset.fzk] = { w, h: h / 2 };
  });
  const prev = (FZG.layouts || {})[g.dataset.fzgPage] || {};
  return { order: cards.map((c) => c.dataset.fzk), size: fzgWide(g) ? size : (prev.size || {}) };
}

function fzgSave(g) {
  const page = g.dataset.fzgPage, st = fzgState(g);
  FZG.layouts = { ...(FZG.layouts || {}), [page]: st };
  clearTimeout(FZG.saveT);
  FZG.saveT = setTimeout(() => api(`/layouts/${encodeURIComponent(page)}`, { method: "PUT", body: JSON.stringify(st) }).catch((e) => toast(e.message)), 400);
}

/* ---------- mode Disposition ---------- */
function fzgBar() {
  let b = document.getElementById("fzg-bar");
  const has = document.querySelector("#app .fzg > [data-fzk]");
  if (!has) { b?.remove(); return; }
  if (!b) {
    b = document.createElement("div");
    b.id = "fzg-bar";
  }
  const app = document.getElementById("app"), head = !FZG.edit && window.innerWidth >= 1024 ? app.querySelector(":scope > .topline") : null;      // sur PC, avec le titre ; sinon en bas de page
  if (b.parentElement !== (head || app)) { if (head) (head.querySelector(":scope > .spacer") || head.querySelector(":scope > h1")).after(b); else app.appendChild(b); }
  const html = FZG.edit
    ? `<span class="fzg-hint">${fzgWide(document.querySelector("#app .fzg")) ? "Glisse les cartes par leur poignée, redimensionne-les par le coin" : "Glisse les cartes pour changer l'ordre"}</span>
       <button class="btn secondary small" type="button" data-fzg="reset">Réinitialiser la page</button><button class="btn small" type="button" data-fzg="done">Terminé</button>`
    : `<button class="fzg-toggle" type="button" data-fzg="edit" title="Modifier la disposition">${shIcon("grid")}<span>Disposition</span></button>`;
  b.classList.toggle("on", FZG.edit);
  if (b.dataset.html === html && b.firstElementChild) return;   // inchangée : la réécrire relancerait la mise en page sans fin
  b.dataset.html = html;
  b.innerHTML = html;
  b.querySelector('[data-fzg="edit"]')?.addEventListener("click", () => fzgEdit(true));
  b.querySelector('[data-fzg="done"]')?.addEventListener("click", () => fzgEdit(false));
  b.querySelector('[data-fzg="reset"]')?.addEventListener("click", async () => {
    const pages = [...document.querySelectorAll("#app .fzg")].map((g) => g.dataset.fzgPage);
    for (const p of pages) {
      delete FZG.layouts[p];
      try { await api(`/layouts/${encodeURIComponent(p)}`, { method: "DELETE" }); } catch (e) { toast(e.message); }
    }
    document.querySelectorAll("#app .fzg > [data-fzk]").forEach((c) => { c.style.gridColumn = ""; c.style.gridRow = ""; c.style.order = ""; });
    fzgApply();
    toast("Disposition d'origine rétablie.");
  });
}

function fzgEdit(on) {
  FZG.edit = on;
  document.body.classList.toggle("fzg-edit", on);
  document.querySelectorAll("#app .fzg").forEach((g) => (on ? fzgDecorate(g) : g.querySelectorAll(".fzg-h, .fzg-r").forEach((x) => x.remove())));
  fzgBar();
}

function fzgDecorate(g) {
  g.querySelectorAll(":scope > [data-fzk]").forEach((c) => {
    if (c.querySelector(":scope > .fzg-h")) return;
    const h = document.createElement("button");
    h.type = "button"; h.className = "fzg-h"; h.setAttribute("aria-label", "Déplacer la carte"); h.innerHTML = "<i></i><i></i><i></i>";
    c.appendChild(h);
    h.addEventListener("pointerdown", (e) => fzgDrag(e, g, c));
    if (fzgWide(g)) {
      const r = document.createElement("button");
      r.type = "button"; r.className = "fzg-r"; r.setAttribute("aria-label", "Redimensionner la carte");
      c.appendChild(r);
      r.addEventListener("pointerdown", (e) => fzgResize(e, g, c));
    }
  });
}

function fzgDrag(e, g, c) {
  e.preventDefault();
  c.classList.add("fzg-moving");
  const move = (ev) => {
    c.style.visibility = "hidden";
    const t = document.elementFromPoint(ev.clientX, ev.clientY)?.closest("[data-fzk]");
    c.style.visibility = "";
    if (!t || t === c || t.parentElement !== g) return;
    const cards = [...g.querySelectorAll(":scope > [data-fzk]")].sort((a, b) => (+a.style.order) - (+b.style.order));
    const from = cards.indexOf(c), to = cards.indexOf(t);
    cards.splice(from, 1);
    cards.splice(to, 0, c);
    cards.forEach((x, i) => { x.style.order = i; });
  };
  const up = () => {
    c.classList.remove("fzg-moving");
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    fzgSave(g);
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
}

function fzgResize(e, g, c) {
  e.preventDefault();
  const cols = fzgCols(g), f = FZG_COLS / cols;
  const colW = (g.clientWidth - FZG_GAP * (cols - 1)) / cols;
  const r0 = c.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY;
  c.classList.add("fzg-sizing");
  const move = (ev) => {
    const w = Math.max(1, Math.min(cols, Math.round((r0.width + ev.clientX - x0 + FZG_GAP) / (colW + FZG_GAP))));
    const h = Math.max(1, Math.min(FZG_MAX_H, Math.round((r0.height + ev.clientY - y0 + FZG_GAP) / (FZG_ROW + FZG_GAP))));
    c.style.gridColumn = `span ${w}`;
    c.style.gridRow = `span ${h}`;
    c.dataset.w12 = Math.min(FZG_COLS, Math.max(2, w * f));
    c.dataset.fzgSize = `${c.dataset.w12}/12 × ${String(h / 2).replace(".", ",")}`;
  };
  const up = () => {
    c.classList.remove("fzg-sizing");
    delete c.dataset.fzgSize;
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    fzgSave(g);
    window.dispatchEvent(new Event("resize"));          // les graphiques reprennent la nouvelle taille
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
}

let fzgWas = null;
window.addEventListener("resize", () => {
  const g = document.querySelector("#app .fzg"), c = g ? fzgCols(g) : null;
  if (g && String(c) !== g.dataset.cols && c !== fzgWas) { fzgWas = c; fzgApply(); }
});

/* Contenu chargé après coup (cartes qui se remplissent, carte qui apparaît) : les hauteurs par défaut se recalculent. */
const FZG_OBS = new MutationObserver((ms) => {
  const real = (n) => n.nodeType === 1 && !n.matches(".fzg-h, .fzg-r, .tip, .fzg-h *");   // ni texte (cours en direct), ni poignées
  if (!ms.some((m) => m.type === "attributes" || [...m.addedNodes, ...m.removedNodes].some(real))) return;
  clearTimeout(FZG.obsT);
  FZG.obsT = setTimeout(() => fzgApply(), ms.some((m) => m.attributeName === "open") ? 420 : 120);      // un volet s'ouvre : sa carte grandit une fois l'ouverture finie
});
function fzgWatch(app) { FZG_OBS.disconnect(); FZG_OBS.observe(app, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "open"] }); }
document.addEventListener("DOMContentLoaded", () => { const app = document.getElementById("app"); if (app) fzgWatch(app); });
