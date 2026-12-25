"use strict";
/* Moteur de graphiques Finanza (canvas) : courbe ou bougies, net sur tous les écrans (Retina), réticule et infobulle
   sans redessiner le graphique, transitions douces quand les données changent, mise à jour en direct du dernier cours.
   Une seule préférence pour toute l'app : courbe ou bougies (bouton dans chaque graphique, mémorisé). */

const FZC = { all: new Set(), mode: "line", colors: null };
try { FZC.mode = localStorage.getItem("fzChartMode") === "candle" ? "candle" : "line"; } catch { /* rien */ }

const FZC_ICON = {
  line: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 17l5-6 4 3 6-8 3 3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  candle: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3v4M7 15v6M17 3v3M17 13v8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><rect x="4.5" y="7" width="5" height="8" rx="1.2" fill="none" stroke="currentColor" stroke-width="2"/><rect x="14.5" y="6" width="5" height="7" rx="1.2" fill="currentColor"/></svg>`,
};

function fzcSetMode(m) {
  FZC.mode = m === "candle" ? "candle" : "line";
  try { localStorage.setItem("fzChartMode", FZC.mode); } catch { /* rien */ }
  FZC.all.forEach((c) => { if (!c.box.isConnected) { c.destroy(); return; } c.syncBtn(); c.intro(); });
}

/* Couleurs du thème, converties en rgb() (le canvas ne lit pas les variables CSS). */
function fzcColors() {
  if (FZC.colors) return FZC.colors;
  const probe = document.createElement("i");
  probe.style.cssText = "position:absolute;visibility:hidden;pointer-events:none";
  document.body.appendChild(probe);
  const read = (v, fb) => { probe.style.color = fb; probe.style.color = `var(${v}, ${fb})`; return getComputedStyle(probe).color || fb; };
  const c = {
    good: read("--good", "#3ddc97"), bad: read("--bad", "#ff6b81"), accent: read("--accent", "#7c9cff"),
    muted: read("--muted", "#8b93a7"), ink: read("--ink", "#ffffff"), grid: read("--chart-grid", "rgba(255,255,255,.08)"),
    line2: read("--line-2", "rgba(255,255,255,.18)"), card: read("--card-hi", "#1b1f2a"),
  };
  probe.remove();
  c.font = getComputedStyle(document.body).fontFamily || "Inter, system-ui, sans-serif";
  FZC.colors = c;
  return c;
}
function fzcAlpha(rgb, a) {
  const m = /rgba?\(([^)]+)\)/.exec(rgb || "");
  if (!m) return rgb;
  const [r, g, b] = m[1].split(",").map((x) => parseFloat(x));
  return `rgba(${r},${g},${b},${a})`;
}
/* Thème ou mode discret changé : on relit les couleurs et on redessine tout. */
new MutationObserver(() => { FZC.colors = null; FZC.all.forEach((c) => (c.box.isConnected ? c.render() : c.destroy())); })
  .observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
window.addEventListener("load", () => {
  let hid = document.body.classList.contains("fz-hide");
  new MutationObserver(() => {
    const h = document.body.classList.contains("fz-hide");
    if (h === hid) return;
    hid = h;
    FZC.all.forEach((c) => (c.box.isConnected ? c.render() : c.destroy()));
  }).observe(document.body, { attributes: true, attributeFilter: ["class"] });
});

function fzcTicks(lo, hi, n) {
  const raw = (hi - lo) / n || 1, p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw) || raw;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Math.round(v * 1e8) / 1e8);
  return { ticks: out, step };
}
const fzcEase = (t) => 1 - (1 - t) ** 3;
const FZC_MONTHS = Array.from({ length: 12 }, (_, m) => new Date(2026, m, 1).toLocaleDateString("fr-FR", { month: "short" }));   // dans la langue choisie (i18n.js)

function fzcMasked(box) {
  if (!document.body.classList.contains("fz-hide")) return false;
  if (box.closest("[data-pub]")) return false;
  return !(typeof lkPub === "function" && lkPub(box));
}

class FzChart {
  constructor(box) {
    this.box = box;
    box.classList.add("fzc");
    box.innerHTML = `<canvas class="fzc-main"></canvas><canvas class="fzc-over"></canvas><span class="fzc-dot"></span><div class="tip"></div>`;
    this.cv = box.querySelector(".fzc-main");
    this.ov = box.querySelector(".fzc-over");
    this.dot = box.querySelector(".fzc-dot");
    this.tip = box.querySelector(".tip");
    this.d = null; this.key = null; this.prog = 1; this.dom = null; this.hover = null; this.raf = 0;
    this.ro = new ResizeObserver(() => { if (this.box.isConnected) this.render(); else this.destroy(); });
    this.ro.observe(box);
    const ev = (e) => this.onPointer(e);
    this.ov.addEventListener("pointermove", ev);
    this.ov.addEventListener("pointerdown", ev);
    this.ov.addEventListener("pointerleave", () => this.clearHover());
    this.ov.addEventListener("pointerup", (e) => { if (e.pointerType !== "mouse") setTimeout(() => this.clearHover(), 1800); });
    FZC.all.add(this);
  }
  destroy() { this.ro.disconnect(); cancelAnimationFrame(this.raf); FZC.all.delete(this); if (this.box._fzc === this) delete this.box._fzc; }

  /* Bouton courbe / bougies, dans le coin du graphique */
  syncBtn() {
    let b = this.box.querySelector(":scope > .fzc-mode");
    if (this.d && this.d.candles === false) { if (b) b.remove(); return; }
    if (!b) {
      b = document.createElement("button");
      b.type = "button"; b.className = "fzc-mode";
      b.addEventListener("click", (e) => { e.stopPropagation(); fzcSetMode(FZC.mode === "candle" ? "line" : "candle"); });
      this.box.appendChild(b);
    }
    const next = FZC.mode === "candle" ? "line" : "candle";
    b.innerHTML = FZC_ICON[next];
    b.title = next === "candle" ? "Afficher en bougies" : "Afficher en courbe";
    b.setAttribute("aria-label", b.title);
  }

  /* d : { points:[{t,c,o?,h?,l?,v?}], key, ref, money, color:"auto"|"accent", span, live, fmt, height (ou une fonction : la courbe remplit la place de son cadre) }
     Projection : points avec lo et hi (fourchette) et w (seconde ligne, en pointillé), marks:[{i,label}] (dates à repérer),
     when(t) et extra(i, montant) pour l'infobulle. */
  set(d) {
    const pts = (d.points || []).map((p) => {
      const c = +p.c;
      return { t: typeof p.t === "number" ? p.t : Date.parse(p.t), c, o: p.o != null ? +p.o : null, h: p.h != null ? +p.h : null, l: p.l != null ? +p.l : null, v: +p.v || 0,
        ...(p.lo != null ? { lo: +p.lo, hi: +p.hi } : {}), ...(p.w != null ? { w: +p.w } : {}) };
    }).filter((p) => Number.isFinite(p.c) && Number.isFinite(p.t));
    const sameKey = this.key === d.key && this.d;
    this.d = { ...d, pts };
    this.key = d.key;
    this.syncBtn();
    if (!sameKey) this.intro(); else this.render(true);
  }

  intro() {
    if (!this.d) return;
    this.dom = null;
    this.clearHover();
    const t0 = performance.now(), dur = 650;
    cancelAnimationFrame(this.raf);
    const step = (now) => {
      this.prog = Math.min(1, (now - t0) / dur);
      this.render();
      if (this.prog < 1 && this.box.isConnected) this.raf = requestAnimationFrame(step);
    };
    if (document.hidden || matchMedia("(prefers-reduced-motion: reduce)").matches) { this.prog = 1; this.render(); return; }
    this.prog = 0;
    this.render();
    this.raf = requestAnimationFrame(step);
    clearTimeout(this.safety);           // si l'écran ne rafraîchit pas (onglet en arrière-plan), on termine quand même
    this.safety = setTimeout(() => { if (this.prog < 1) { cancelAnimationFrame(this.raf); this.prog = 1; this.render(); } }, dur + 150);
  }

  /* Bougies : celles de la source si elles existent, sinon regroupées à partir des cours (une bougie = plusieurs points). */
  candles(maxC) {
    const pts = this.d.pts, n = pts.length;
    const ohlc = pts.every((p) => p.o != null && p.h != null && p.l != null);
    const k = Math.max(1, Math.ceil(n / Math.max(8, maxC)));          // une bougie par jour tant que la place le permet
    const out = [];
    for (let i = 0; i < n; i += k) {
      const g = pts.slice(i, i + k);
      const prevC = i > 0 ? pts[i - 1].c : g[0].o ?? g[0].c;
      const o = ohlc ? g[0].o : prevC;
      const hs = g.map((p) => (ohlc ? p.h : p.c)), ls = g.map((p) => (ohlc ? p.l : p.c));
      const c = g[g.length - 1].c;
      out.push({ t: g[0].t, t2: g[g.length - 1].t, o, c, h: Math.max(o, c, ...hs), l: Math.min(o, c, ...ls), v: g.reduce((a, p) => a + p.v, 0), i0: i, i1: i + g.length - 1 });
    }
    return out;
  }

  layout() {
    const W = Math.max(200, Math.round(this.box.clientWidth || 600));
    const a = this.d.auto || [200, 340, 0.36];          // hauteur selon la largeur : [min, max, ratio]
    const H = (typeof this.d.height === "function" ? this.d.height() : this.d.height) || Math.round(Math.min(a[1], Math.max(a[0], W * a[2])));
    return { W, H };
  }

  fmtV(v, axis = false) {
    if (this.d.money && fzcMasked(this.box)) return "•••";
    if (this.d.fmt) return this.d.fmt(v, axis);
    const a = Math.abs(v);
    return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: a >= 1000 ? 0 : a >= 10 ? 2 : 4, minimumFractionDigits: a >= 1000 ? 0 : 2 }).format(v).replace("-", "−");
  }

  fmtT(t, unit) {
    const d = new Date(t);
    if (unit === "time") return `${String(d.getHours()).padStart(2, "0")}:00`;
    if (unit === "day") return d.toLocaleDateString("fr-FR", { weekday: "short", day: "numeric" });
    if (unit === "date") return d.toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
    if (unit === "year") return String(d.getFullYear());
    return `${FZC_MONTHS[d.getMonth()]}${this.multiYear ? ` ${String(d.getFullYear()).slice(2)}` : ""}`;
  }

  fmtFull(t) {
    if (this.d.when) return this.d.when(t);
    const d = new Date(t), span = (this.d.pts.at(-1).t - this.d.pts[0].t) / 864e5;
    return span <= 8 ? d.toLocaleString("fr-FR", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
      : d.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
  }

  /* Graduations du temps : là où l'heure, le jour, le mois ou l'année change, espacées d'au moins 70 px. */
  timeTicks(items, xAt, W) {
    const n = items.length;
    if (n < 2) return [];
    const span = (items[n - 1].t - items[0].t) / 864e5;
    this.multiYear = new Date(items[0].t).getFullYear() !== new Date(items[n - 1].t).getFullYear();
    let unit, keyOf;
    if (span <= 1.2) { unit = "time"; const hStep = W < 420 ? 2 : 1; keyOf = (t) => Math.floor(new Date(t).getHours() / hStep); }
    else if (span <= 9) { unit = "day"; keyOf = (t) => new Date(t).toDateString(); }
    else if (span <= 75) { unit = "date"; keyOf = (t) => { const d = new Date(t); return `${d.getMonth()}-${Math.floor((d.getDate() - 1) / 7)}`; }; }
    else if (span <= 900) { unit = "month"; keyOf = (t) => { const d = new Date(t); return `${d.getFullYear()}-${d.getMonth()}`; }; }
    else { unit = "year"; keyOf = (t) => new Date(t).getFullYear(); }
    const out = [];
    let prev = keyOf(items[0].t), lastX = -1e9;
    for (let i = 1; i < n; i++) {
      const k = keyOf(items[i].t);
      if (k !== prev) {
        const x = xAt(i);
        if (x - lastX >= 70 && x > 24 && x < W - 30) { out.push({ x, label: this.fmtT(items[i].t, unit) }); lastX = x; }
        prev = k;
      }
    }
    if (!out.length) out.push({ x: xAt(0) + 2, label: this.fmtT(items[0].t, unit === "time" ? "date" : unit), start: true });
    return out;
  }

  render(tween = false) {
    if (!this.d || !this.box.isConnected) return;
    const C = fzcColors(), dpr = Math.min(3, window.devicePixelRatio || 1);
    const { W, H } = this.layout();
    for (const cv of [this.cv, this.ov]) {
      if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
      cv.style.width = `${W}px`; cv.style.height = `${H}px`;
    }
    // le calque du survol se pose exactement sur le graphique (même si la boîte est plus grande ou aligne en bas)
    this.ov.style.top = `${this.cv.offsetTop}px`; this.ov.style.left = `${this.cv.offsetLeft}px`;
    const ctx = this.cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const pts = this.d.pts;
    if (pts.length < 2) {
      ctx.fillStyle = C.muted; ctx.font = `13px ${C.font}`; ctx.textAlign = "center";
      ctx.fillText(tr("Pas encore assez de données."), W / 2, H / 2);
      this.geo = null; this.dot.style.opacity = 0;
      return;
    }
    const candle = FZC.mode === "candle" && this.d.candles !== false;
    const vmaxRaw = Math.max(...pts.map((p) => p.v));
    const VB = vmaxRaw > 0 && this.d.volume !== false ? Math.round(Math.min(56, H * 0.17)) : 0;
    ctx.font = `11px ${C.font}`;
    // largeur de l'axe de droite selon les libellés
    const items0 = candle ? this.candles(Math.floor(W / 6)) : pts;
    const lo0 = Math.min(...items0.map((p) => (candle ? p.l : Math.min(p.c, p.lo ?? p.c, p.w ?? p.c))), ...(this.d.ref ? [this.d.ref] : []));
    const hi0 = Math.max(...items0.map((p) => (candle ? p.h : Math.max(p.c, p.hi ?? p.c, p.w ?? p.c))), ...(this.d.ref ? [this.d.ref] : []));
    const R = Math.max(46, Math.ceil(Math.max(ctx.measureText(this.fmtV(hi0, true)).width, ctx.measureText(this.fmtV(lo0, true)).width)) + 18);
    const P = { l: 6, r: R, t: 12, b: 24 + VB };
    const x0 = P.l, x1 = W - P.r, y0 = P.t, y1 = H - P.b;
    const items = candle ? this.candles(Math.floor((x1 - x0) / 6)) : pts;
    const n = items.length;
    let lo = lo0, hi = hi0;
    const pad = (hi - lo) * 0.1 || Math.abs(hi) * 0.01 || 1;
    lo -= pad; hi += pad;
    // transition douce de l'échelle quand le cours sort du cadre (direct)
    if (tween && this.prog >= 1 && this.dom && (Math.abs(this.dom.lo - lo) > 1e-9 || Math.abs(this.dom.hi - hi) > 1e-9) && !document.hidden) {
      const from = { ...this.dom }, to = { lo, hi }, t0 = performance.now();
      cancelAnimationFrame(this.raf);
      const step = (now) => {
        const k = fzcEase(Math.min(1, (now - t0) / 280));
        this.dom = { lo: from.lo + (to.lo - from.lo) * k, hi: from.hi + (to.hi - from.hi) * k };
        this.paint(ctx, C, { W, H, P, x0, x1, y0, y1, VB, items, n, candle });
        if (k < 1) this.raf = requestAnimationFrame(step); else this.dom = to;
      };
      this.raf = requestAnimationFrame(step);
      return;
    }
    if (!(this.prog < 1 && this.dom)) this.dom = { lo, hi };
    this.paint(ctx, C, { W, H, P, x0, x1, y0, y1, VB, items, n, candle });
  }

  paint(ctx, C, g) {
    const { W, H, x0, x1, y0, y1, VB, items, n, candle } = g;
    const { lo, hi } = this.dom;
    const dpr = Math.min(3, window.devicePixelRatio || 1);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const slot = (x1 - x0) / n;
    const xAt = candle ? (i) => x0 + (i + 0.5) * slot : (i) => x0 + (i / Math.max(1, n - 1)) * (x1 - x0);
    const yAt = (v) => y0 + (1 - (v - lo) / (hi - lo)) * (y1 - y0);
    const ref = this.d.ref;
    const lastV = items[n - 1].c, firstV = ref || (candle ? items[0].o : items[0].c);
    const up = lastV >= firstV;
    const col = this.d.color === "accent" ? C.accent : this.d.color === "trend" ? (up ? C.accent : C.bad) : up ? C.good : C.bad;
    this.geo = { ...g, xAt, yAt, slot, col, up };
    ctx.font = `11px ${C.font}`;
    ctx.textBaseline = "middle";
    // grille + axe des prix
    const { ticks } = fzcTicks(lo, hi, Math.max(3, Math.min(6, Math.round((y1 - y0) / 55))));
    ctx.strokeStyle = C.grid; ctx.lineWidth = 1; ctx.setLineDash([3, 5]);
    ctx.fillStyle = C.muted; ctx.textAlign = "left";
    const lastY = yAt(items[n - 1].c);
    for (const t of ticks) {
      const y = Math.round(yAt(t)) + 0.5;
      if (y < y0 - 1 || y > y1 + 1) continue;
      ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
      if (Math.abs(y - lastY) > 17) ctx.fillText(this.fmtV(t, true), x1 + 8, y);   // pas sous l'étiquette du dernier cours
    }
    ctx.setLineDash([]);
    // axe du temps
    ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
    for (const tk of this.timeTicks(items, xAt, W)) {
      ctx.textAlign = tk.start ? "left" : "center";
      ctx.fillText(tk.label, tk.x, H - 7);
    }
    // volumes
    if (VB) {
      const vmax = Math.max(...items.map((p) => p.v)) || 1, bw = Math.max(1, Math.min(candle ? slot * 0.68 : slot * 0.7 || 2, 12));
      const vb = H - 24, vtop = vb - VB + 8;
      items.forEach((p, i) => {
        if (!p.v) return;
        const h = (p.v / vmax) * (vb - vtop), upb = candle ? p.c >= p.o : i === 0 || p.c >= items[i - 1].c;
        ctx.fillStyle = fzcAlpha(upb ? C.good : C.bad, 0.32);
        ctx.fillRect(xAt(i) - bw / 2, vb - h, bw, h);
      });
    }
    // clôture de la veille
    if (ref && ref > lo && ref < hi) {
      const y = Math.round(yAt(ref)) + 0.5;
      ctx.strokeStyle = fzcAlpha(C.muted, 0.7); ctx.setLineDash([2, 4]);
      ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke(); ctx.setLineDash([]);
    }
    // apparition : révélation de gauche à droite
    const p = fzcEase(this.prog), cut = !candle && this.d.split >= 0 && this.d.split < n - 1 ? this.d.split : n - 1;      // après `split` : une estimation, en pointillé
    ctx.save();
    ctx.beginPath(); ctx.rect(0, 0, x0 + (x1 - x0) * p + 8, H); ctx.clip();
    if (candle) {
      const bw = Math.max(1.2, Math.min(slot * 0.66, 16));
      items.forEach((c, i) => {
        const x = Math.round(xAt(i)) + 0.5, upc = c.c >= c.o, cc = upc ? C.good : C.bad;
        ctx.strokeStyle = cc; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(x, yAt(c.h)); ctx.lineTo(x, yAt(c.l)); ctx.stroke();
        const yt = yAt(Math.max(c.o, c.c)), yb = yAt(Math.min(c.o, c.c)), bh = Math.max(1, yb - yt);
        ctx.fillStyle = upc ? fzcAlpha(cc, 0.9) : cc;
        if (bw >= 3 && ctx.roundRect) { ctx.beginPath(); ctx.roundRect(x - bw / 2, yt, bw, bh, Math.min(2, bw / 4)); ctx.fill(); }
        else ctx.fillRect(x - bw / 2, yt, bw, bh);
      });
    } else {
      const path = new Path2D();
      items.slice(0, cut + 1).forEach((q, i) => { const x = xAt(i), y = yAt(q.c); if (i) path.lineTo(x, y); else path.moveTo(x, y); });
      const area = new Path2D(path);
      area.lineTo(xAt(cut), y1); area.lineTo(xAt(0), y1); area.closePath();
      const gr = ctx.createLinearGradient(0, y0, 0, y1);
      gr.addColorStop(0, fzcAlpha(col, 0.14)); gr.addColorStop(0.6, fzcAlpha(col, 0.05)); gr.addColorStop(1, fzcAlpha(col, 0));
      if (items[0].lo != null) {                       // fourchette, à la place du dégradé
        const band = new Path2D();
        items.forEach((q, i) => { if (i) band.lineTo(xAt(i), yAt(q.hi)); else band.moveTo(xAt(0), yAt(q.hi)); });
        for (let i = n - 1; i >= 0; i--) band.lineTo(xAt(i), yAt(items[i].lo));
        band.closePath();
        ctx.fillStyle = fzcAlpha(col, 0.16); ctx.fill(band);
      } else { ctx.fillStyle = gr; ctx.fill(area); }
      if (items[0].w != null) {
        ctx.strokeStyle = C.muted; ctx.lineWidth = 1.4; ctx.setLineDash([5, 4]); ctx.beginPath();
        items.forEach((q, i) => { if (i) ctx.lineTo(xAt(i), yAt(q.w)); else ctx.moveTo(xAt(0), yAt(q.w)); });
        ctx.stroke(); ctx.setLineDash([]);
      }
      ctx.strokeStyle = col; ctx.lineWidth = 1.8; ctx.lineJoin = "round"; ctx.lineCap = "round";
      ctx.stroke(path);
      if (cut < n - 1) {
        ctx.strokeStyle = fzcAlpha(col, 0.75); ctx.setLineDash([0.5, 5]); ctx.beginPath();
        items.slice(cut).forEach((q, i) => { if (i) ctx.lineTo(xAt(cut + i), yAt(q.c)); else ctx.moveTo(xAt(cut), yAt(q.c)); });
        ctx.stroke(); ctx.setLineDash([]);
      }
    }
    ctx.restore();
    // dates à repérer : un trait fin et son nom en haut
    if (p >= 1) for (const m of this.d.marks || []) {
      if (m.i <= 0 || m.i >= n) continue;
      const x = Math.round(xAt(m.i)) + 0.5, y = yAt(items[m.i].c);
      ctx.strokeStyle = C.line2; ctx.lineWidth = 1; ctx.setLineDash([2, 4]);
      ctx.beginPath(); ctx.moveTo(x, y0 + 12); ctx.lineTo(x, y1); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(x, y, 3.5, 0, Math.PI * 2); ctx.fill();
      const w = ctx.measureText(m.label).width;
      ctx.fillStyle = C.ink; ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
      ctx.fillText(m.label, Math.max(x0, Math.min(x1 - w, x - w / 2)), y0 + 7);
      ctx.textBaseline = "middle";
    }
    // dernier cours : trait pointillé + étiquette sur l'axe
    const ly = yAt(lastV);
    if (p >= 1 && ly >= y0 - 2 && ly <= y1 + 2) {
      ctx.strokeStyle = fzcAlpha(col, 0.55); ctx.setLineDash([1, 3]);
      ctx.beginPath(); ctx.moveTo(x0, Math.round(ly) + 0.5); ctx.lineTo(x1, Math.round(ly) + 0.5); ctx.stroke(); ctx.setLineDash([]);
      this.pill(ctx, C, this.fmtV(lastV, true), x1 + 3, ly, col, "#fff");
    }
    // point final animé (en direct)
    const lx = xAt(cut), dy = cut < n - 1 ? yAt(items[cut].c) : ly;
    this.dot.style.opacity = p >= 1 ? 1 : 0;
    const size = `${W}x${H}`, moved = size !== this.size;           // il glisse avec un nouveau cours, jamais quand c'est le cadre qui change
    if (moved) this.dot.style.transition = "opacity .2s";
    this.dot.style.transform = `translate(${(lx + this.cv.offsetLeft).toFixed(1)}px, ${(dy + this.cv.offsetTop).toFixed(1)}px)`;
    if (moved) { void this.dot.offsetWidth; this.dot.style.transition = ""; this.size = size; }
    this.dot.style.setProperty("--c", col);
    this.dot.classList.toggle("live", !!this.d.live);
    this.dot.classList.toggle("hid", candle);
    if (this.hover != null) this.drawHover();
  }

  pill(ctx, C, text, x, y, bg, fg) {
    ctx.font = `600 11px ${C.font}`;
    const w = ctx.measureText(text).width + 12, h = 19, yy = Math.round(y - h / 2);
    ctx.fillStyle = bg;
    if (ctx.roundRect) { ctx.beginPath(); ctx.roundRect(x, yy, w, h, 6); ctx.fill(); } else ctx.fillRect(x, yy, w, h);
    const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(bg) || /^#(..)(..)(..)$/.exec(bg);   // fond clair : texte sombre
    if (m && fg === "#fff") {
      const [r, g, b] = m.slice(1, 4).map((v) => (m[0][0] === "#" ? parseInt(v, 16) : +v));
      if (0.299 * r + 0.587 * g + 0.114 * b > 150) fg = "#141218";
    }
    ctx.fillStyle = fg; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText(text, x + 6, yy + h / 2 + 0.5);
    ctx.font = `11px ${C.font}`;
  }

  /* Position du doigt / de la souris dans le repère du graphique (y compris plein écran tourné en paysage). */
  local(e) {
    const rot = this.box.closest(".fz-focus.rot");
    if (rot) {
      const inner = rot.querySelector(".fz-focus-in");
      const dx = e.clientX - window.innerWidth / 2, dy = e.clientY - window.innerHeight / 2;
      const lx = dy + inner.offsetWidth / 2, ly = -dx + inner.offsetHeight / 2;
      let ox = 0, oy = 0;
      for (let el = this.box; el && el !== inner; el = el.offsetParent) { ox += el.offsetLeft; oy += el.offsetTop; }
      return { x: lx - ox, y: ly - oy };
    }
    const r = this.ov.getBoundingClientRect();
    return { x: (e.clientX - r.left) * (this.ov.clientWidth / r.width || 1), y: (e.clientY - r.top) * (this.ov.clientHeight / r.height || 1) };
  }

  onPointer(e) {
    if (!this.geo) return;
    const { x } = this.local(e), g = this.geo;
    const i = g.candle ? Math.floor((x - g.x0) / g.slot) : Math.round(((x - g.x0) / (g.x1 - g.x0)) * (g.n - 1));
    this.hover = Math.max(0, Math.min(g.n - 1, i));
    this.drawHover();
  }

  clearHover() {
    this.hover = null;
    const ctx = this.ov.getContext("2d");
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, this.ov.width, this.ov.height);
    this.box.classList.remove("on");
  }

  drawHover() {
    const g = this.geo, i = this.hover;
    if (!g || i == null || i >= g.n) return;
    const C = fzcColors(), dpr = Math.min(3, window.devicePixelRatio || 1), ctx = this.ov.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, g.W, g.H);
    const it = g.items[i], x = Math.round(g.xAt(i)) + 0.5, y = g.yAt(it.c);
    ctx.strokeStyle = C.line2; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(x, g.y0); ctx.lineTo(x, g.H - 24); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(g.x0, Math.round(y) + 0.5); ctx.lineTo(g.x1, Math.round(y) + 0.5); ctx.stroke();
    ctx.setLineDash([]);
    if (g.candle) {
      const bw = Math.max(3, Math.min(g.slot * 0.66, 16)) + 6;
      ctx.strokeStyle = fzcAlpha(C.ink, 0.5); ctx.lineWidth = 1;
      ctx.strokeRect(x - bw / 2, g.yAt(it.h) - 3, bw, g.yAt(it.l) - g.yAt(it.h) + 6);
    } else {
      ctx.fillStyle = g.col; ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = C.card; ctx.lineWidth = 2.5; ctx.stroke();
    }
    this.pill(ctx, C, this.fmtV(it.c, true), g.x1 + 3, y, C.ink, "#fff");   // texte lisible quel que soit le thème
    // infobulle
    const prev = i > 0 ? g.items[i - 1].c : (this.d.ref || (g.candle ? it.o : null));
    const ch = prev ? (it.c / prev - 1) * 100 : null;
    const m = this.d.money && fzcMasked(this.box);
    const f = (v) => (m ? "•••" : this.fmtV(v));
    const when = g.candle && it.t2 && it.t2 !== it.t ? `${this.fmtFull(it.t)} → ${this.fmtFull(it.t2)}` : this.fmtFull(it.t);
    this.tip.innerHTML = g.candle
      ? `${esc(when)}<b>${f(it.c)}</b><span class="fzc-ohlc"><i>Ouv.</i>${f(it.o)}<i>Haut</i>${f(it.h)}<i>Bas</i>${f(it.l)}</span>${ch != null ? `<span class="${ch >= 0 ? "pos" : "neg"}">${ch >= 0 ? "+" : "−"}${Math.abs(ch).toFixed(2).replace(".", ",")} %</span>` : ""}`
      : `${esc(when)}<b>${f(it.c)}</b>${ch != null && !this.d.noChange ? `<span class="${ch >= 0 ? "pos" : "neg"}">${ch >= 0 ? "+" : "−"}${Math.abs(ch).toFixed(2).replace(".", ",")} %</span>` : ""}${it.v && this.d.volFmt ? `<span class="muted"> · vol. ${this.d.volFmt(it.v)}</span>` : ""}${this.d.extra ? this.d.extra(i, f) : ""}`;
    this.box.classList.add("on");
    const tw = this.tip.offsetWidth || 140, th = this.tip.offsetHeight || 50;
    let left = x + 14;
    if (left + tw > g.x1) left = x - tw - 14;
    const ox = this.cv.offsetLeft, oy = this.cv.offsetTop;
    this.tip.style.left = `${ox + Math.max(0, left)}px`;
    this.tip.style.top = `${oy + Math.max(0, Math.min(g.H - th - 26, y - th / 2))}px`;
  }
}

/* Un graphique par cadre : créé la première fois, mis à jour ensuite (pas de reconstruction à chaque cours). */
function fzChart(box, d) {
  if (!box) return null;
  let c = box._fzc;
  if (!c || !box.querySelector(":scope > canvas.fzc-main")) { if (c) c.destroy(); c = new FzChart(box); box._fzc = c; }
  c.set(d);
  return c;
}
