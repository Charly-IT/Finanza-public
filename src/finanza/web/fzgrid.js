"use strict";
/* Grille des tableaux de bord : chaque carte occupe un nombre entier de colonnes (sur 12) et de rangées, alignées sur la
   même trame. En mode « Disposition », les cartes se déplacent (poignée en haut) et se redimensionnent (coin en bas à
   droite) ; la disposition est gardée sur le serveur, page par page. Sur téléphone : une colonne, l'ordre seul compte.
   Préfixe fzg / FZG_. Chargé avant app.js ; utilise $, esc, api, toast, shIcon. */

const FZG_ROW = 76, FZG_GAP = 16, FZG_COLS = 12, FZG_MAX_H = 16;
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
      let h = sz.h || +c.dataset.h || 0;
      const auto = !h, base = h;
      if (auto) {                                 // hauteur par défaut : ce qu'il faut au contenu, arrondi à la trame
        c.style.gridRow = "span 1";
        h = Math.ceil((c.scrollHeight + (c.offsetHeight - c.clientHeight) + 2 + FZG_GAP) / (FZG_ROW + FZG_GAP));
      } else {                                    // une carte n'est jamais plus petite que son contenu : rien ne défile dedans
        c.style.gridRow = `span ${h}`;
        h = Math.max(h, Math.ceil((c.scrollHeight + (c.offsetHeight - c.clientHeight) + 2 + FZG_GAP) / (FZG_ROW + FZG_GAP)));
      }
      placed.push({ c, span, auto, base, o: order.indexOf(k), h: Math.max(1, Math.min(FZG_MAX_H, h)) });
    });
    placed.sort((a, b) => a.o - b.o);              // cartes d'une même ligne sans hauteur gardée : celle de la plus haute,
    for (let i = 0; i < placed.length;) {          // pour que les lignes restent alignées
      let j = i, used = 0;
      while (j < placed.length && used + placed[j].span <= cols) used += placed[j++].span;
      if (j === i) j = i + 1;
      const row = placed.slice(i, j), top = Math.max(...row.map((x) => x.h)), tall = Math.max(0, ...row.map((x) => x.base));
      // cartes prévues à la même hauteur (ou sans hauteur) : celle de la plus haute ; les petites cartes empilées gardent la leur
      row.forEach((x) => { x.c.style.gridRow = `span ${x.auto || x.base === tall ? top : x.h}`; });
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
  if (Math.abs(window.scrollY - y0) > 1) window.scrollTo(0, y0);
  fzgBar();
}

function fzgState(g) {
  const cards = [...g.querySelectorAll(":scope > [data-fzk]")].sort((a, b) => (+a.style.order) - (+b.style.order));
  const size = {};
  cards.forEach((c) => {
    const w = +c.dataset.w12, h = +(c.style.gridRow.match(/span (\d+)/) || [])[1];
    if (w && h) size[c.dataset.fzk] = { w, h };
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
  if (b.parentElement !== document.getElementById("app")) document.getElementById("app").appendChild(b);   // en bas de page, jamais par-dessus une carte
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
    c.dataset.fzgSize = `${c.dataset.w12}/12 × ${h}`;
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
  FZG.obsT = setTimeout(() => fzgApply(), 120);
});
document.addEventListener("DOMContentLoaded", () => {
  const app = document.getElementById("app");
  if (app) FZG_OBS.observe(app, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"] });
});
