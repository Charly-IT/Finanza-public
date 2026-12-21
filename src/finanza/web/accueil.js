/* Finanza : cartes de l'Accueil (vue d'ensemble, à venir, une carte par domaine).
   Préfixe dm / DM_. S'appuie sur cards.js (CD_CATALOG, CD_DRAW, cdMoney…). */

const DM_DOM = {
  placements: { label: "Placements", color: "var(--accent)", page: "placements" },
  epargne: { label: "Épargne", color: "var(--good)", page: "epargne" },
  crypto: { label: "Crypto", color: "#f7931a", page: "placements" },
  banque: { label: "Banque", color: "#8a8f9c", page: "patrimoine" },
  biens: { label: "Biens", color: "var(--mid)", page: "patrimoine" },
  dettes: { label: "Dettes", color: "var(--bad)", page: "patrimoine" },
};
const DM_GROUP = { liquidites: "banque", epargne: "epargne", placements: "placements", biens: "biens", dettes: "dettes" };
const dmDom = (a) => (a.type === "crypto" ? "crypto" : DM_GROUP[a.group] || "biens");
const dmHref = (k) => {
  const id = DM_DOM[k].page;
  return (state.pages || []).some((p) => p.id === id) ? `#/p/${id}` : "#/reglages/comptes";
};
const dmPct = (v) => (v == null ? "" : `${v >= 0 ? "+" : "−"}${Math.abs(v).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %`);
const dmCls = (v) => (v == null ? "" : v >= 0 ? "pos" : "neg");
const DM = { perf: null, perfT: 0 };
async function dmPerf() {
  if (!DM.perf || Date.now() - DM.perfT > 20000) { DM.perf = api("/performance").catch(() => ({ accounts: [] })); DM.perfT = Date.now(); }
  return DM.perf;
}

Object.assign(CD_CATALOG, {
  vue: { title: "Patrimoine total", desc: "Le total, ses variations, la part de chaque domaine et la courbe.", icon: "wallet", w: 9, own: true },
  "a-venir": { title: "À venir", desc: "Les échéances de tes objectifs et les soldes à mettre à jour.", icon: "cal", w: 3 },
  "d-placements": { title: "Placements", desc: "PEA, compte-titres, assurance vie, épargne retraite : comptes et plus-values.", icon: "trend", w: 6, own: true },
  "d-epargne": { title: "Épargne", desc: "Livrets et épargne bloquée, avec l'avancée de tes objectifs.", icon: "target", w: 3, own: true },
  "d-crypto": { title: "Crypto", desc: "Tes comptes crypto et leur plus-value.", icon: "coins", w: 3, own: true },
  "d-banque": { title: "Banque", desc: "Tes comptes courants.", icon: "wallet", w: 3, own: true },
});
CD_ORDER.unshift("vue", "a-venir", "d-placements", "d-epargne", "d-crypto", "d-banque");

function dmHead(k, total, extra = "") {
  const d = DM_DOM[k];
  return `<div class="dm-h"><a href="${dmHref(k)}"><span class="dm-dot" style="background:${d.color}"></span>${d.label}</a>
    <span><b data-pub>${cdMoney(total)}</b>${extra}</span></div>`;
}
function dmAccTiles(list, perf) {
  return `<div class="dm-accs">${list.map((a) => {
    const p = perf && perf.find((x) => x.id === a.id);
    return `<div class="dm-acc"><span class="t">${esc(a.name)}</span><b data-pub>${a.balance == null ? "—" : cdMoney(a.balance)}</b>
      <small class="${p ? dmCls(p.gain) : "muted"}">${p && p.gain_pct != null ? dmPct(p.gain_pct) : esc(a.institution || a.type_label)}</small></div>`;
  }).join("")}</div>`;
}
const dmEmpty = (b, k, txt) => {          /* domaine sans compte : calme, un seul lien discret */
  const d = DM_DOM[k];
  b.innerHTML = `<div class="dm-h"><a href="${dmHref(k)}"><span class="dm-dot" style="background:${d.color}"></span>${d.label}</a>
      <a class="dm-add" href="#/reglages/comptes">${shIcon("plus")}<span>Ajouter</span></a></div>
    <div class="dm-none"><p>${esc(txt)}</p></div>`;
};
/* Patrimoine total avant le premier solde : la carte garde sa forme, vide, avec une seule action */
function dmVueEmpty(b) {
  b.innerHTML = `<div class="dm-u"><div class="dm-u-l">
      <div class="dm-kick">Patrimoine total</div>
      <div class="dm-total dm-zero">0 €</div>
      <p class="muted small dm-lead">Ajoute tes comptes, ou relie ta banque : ton patrimoine et sa courbe s'affichent ici.</p>
      <div class="dm-bar" aria-hidden="true"></div>
      <ul class="dm-leg">${["placements", "epargne", "crypto", "banque"].map((k) => `<li><a href="#/reglages/comptes"><i style="background:${DM_DOM[k].color}"></i>${DM_DOM[k].label}<b class="muted">—</b><small></small></a></li>`).join("")}</ul>
      <div><a class="btn" href="#/reglages/comptes">${shIcon("plus")}<span>Ajouter mes comptes</span></a></div>
    </div>
    <div class="dm-u-r"><div class="dm-ghost" aria-hidden="true"><svg viewBox="0 0 400 160" preserveAspectRatio="none">
      <path d="M0 140 C 80 132, 140 118, 200 104 S 320 70, 400 40" /></svg></div></div></div>`;
}
async function dmAccounts(ctx) { return ctx.accs || (ctx.accs = await api("/accounts")); }

/* Gain d'un ensemble de comptes, d'après la carte Performance */
function dmGain(list, perf) {
  const ps = perf.filter((p) => list.some((a) => a.id === p.id));
  if (!ps.length) return null;
  const gain = ps.reduce((s, p) => s + p.gain, 0), cost = ps.reduce((s, p) => s + p.cost, 0);
  return { gain, pct: cost > 0 ? (gain / cost) * 100 : null };
}

Object.assign(CD_DRAW, {
  async vue(b, ctx) {
    const w = ctx.w || await api("/wealth");
    if (!w.with_balance) return dmVueEmpty(b);
    const accs = await dmAccounts(ctx);
    const dom = {};
    accs.forEach((a) => { if (a.balance != null) { const k = dmDom(a); dom[k] = (dom[k] || 0) + a.balance; } });
    const keys = Object.keys(DM_DOM).filter((k) => dom[k] > 0), pos = keys.filter((k) => k !== "dettes");
    const assets = pos.reduce((s, k) => s + dom[k], 0) || 1;
    const S = w.series, last = S[S.length - 1];
    const at = (days) => {
      const lim = new Date(Date.now() - days * 864e5).toISOString().slice(0, 10);
      const old = S.filter((p) => p.date <= lim);
      return old.length ? last.value - old[old.length - 1].value : null;
    };
    const chips = [[at(1), "depuis hier"], [at(30), "sur 30 jours"], [at(365), "sur 1 an"]].filter(([v], i, a) => v != null && Math.abs(v) >= 0.5 && !a.slice(0, i).some(([u]) => u === v));
    b.innerHTML = `<div class="dm-u"><div class="dm-u-l">
        <div class="dm-kick">Patrimoine total</div>
        <div class="dm-total" data-pub>${cdMoney(w.total, { dec: 0 })}</div>
        <div class="dm-chg">${chips.map(([v, t]) => `<span class="${dmCls(v)}">${cdMoney(v, { sign: true, dec: 0 })} ${t}</span>`).join("")}</div>
        <div class="dm-bar" aria-hidden="true">${pos.map((k) => `<i style="width:${(dom[k] / assets) * 100}%;background:${DM_DOM[k].color}"></i>`).join("")}</div>
        <ul class="dm-leg">${keys.map((k) => `<li><a href="${dmHref(k)}"><i style="background:${DM_DOM[k].color}"></i>${DM_DOM[k].label}
          <b data-pub>${cdMoney(k === "dettes" ? -dom[k] : dom[k], { dec: 0 })}</b><small>${k === "dettes" ? "" : `${Math.round((dom[k] / assets) * 100)} %`}</small></a></li>`).join("")}</ul>
      </div>
      <div class="dm-u-r"><div class="dm-per" role="group" aria-label="Période">${[["1M", 31], ["6M", 183], ["1A", 366], ["Tout", 0]]
        .map(([l, d]) => `<button type="button" data-d="${d}">${l}</button>`).join("")}</div><div class="dm-chart"></div></div></div>`;
    const box = b.querySelector(".dm-chart");
    const draw = (days) => {
      b.querySelectorAll(".dm-per button").forEach((x) => x.classList.toggle("on", +x.dataset.d === days));
      if (S.length < 2) { box.innerHTML = `<p class="muted small dm-wait">La courbe apparaît dès que tu notes un deuxième solde, à une autre date.</p>`; return; }
      const lim = days ? new Date(Date.now() - days * 864e5).toISOString().slice(0, 10) : "";
      let pts = S.filter((p) => p.date >= lim);
      if (pts.length < 2) pts = S.slice(-2);
      fzChart(box, { points: pts.map((p) => ({ t: `${p.date}T12:00:00`, c: p.value })), key: "wealth-home", money: true, color: "accent",
        candles: false, height: Math.max(150, box.clientHeight - 4), fmt: (v) => cdMoney(v, { dec: 0 }) });
    };
    const saved = +(localStorage.getItem("fz-vue-per") ?? 0);
    b.querySelectorAll(".dm-per button").forEach((x) => x.addEventListener("click", () => {
      localStorage.setItem("fz-vue-per", x.dataset.d); box.innerHTML = ""; box._fzc = null; draw(+x.dataset.d);
    }));
    draw(saved);
    let hh = box.clientHeight;                     // la grille fixe la hauteur de la carte après coup : la courbe suit
    new ResizeObserver(() => {
      if (!box.isConnected || Math.abs(box.clientHeight - hh) < 8) return;
      hh = box.clientHeight;
      box.innerHTML = ""; box._fzc = null;
      draw(+(localStorage.getItem("fz-vue-per") ?? 0));
    }).observe(box);
  },

  async "a-venir"(b, ctx) {
    const [accs, goals] = await Promise.all([dmAccounts(ctx), api("/goals").catch(() => [])]);
    const today = cdToday(), days = (d) => Math.round((new Date(`${d}T12:00:00`) - new Date(`${today}T12:00:00`)) / 864e5);
    const ev = [
      ...accs.filter((a) => a.stale).map((a) => ({ icon: "sync", t: "Solde à mettre à jour", s: a.name, href: "#/reglages/comptes", r: "à faire", rs: a.date ? cdAge(a.age_days) : "" })),
      ...goals.filter((g) => g.date && !g.reached).sort((x, y) => (x.date < y.date ? -1 : 1)).map((g) => ({
        icon: g.icon || "target", t: g.name, s: `Reste ${cdMoney(g.left, { dec: 0 })}${g.monthly_needed ? ` · ${cdMoney(g.monthly_needed, { dec: 0 })} / mois` : ""}`,
        href: "#/objectifs", r: new Date(`${g.date}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }), rs: `J−${days(g.date)}`,
      })),
    ];
    if (!ev.length) {
      b.innerHTML = `<div class="dm-none"><div>${shIcon("cal")}<p>Rien de prévu.</p><a class="dm-add" href="#/objectifs">${shIcon("plus")}<span>Fixer un objectif</span></a></div></div>`;
      return;
    }
    b.innerHTML = `<ul class="dm-ev">${ev.map((e) => `<li><a href="${e.href}"><span class="dm-av">${shIcon(SH_ICONS[e.icon] ? e.icon : "target")}</span>
      <span class="t">${esc(e.t)}<small data-pub>${esc(e.s)}</small></span><span class="r">${esc(e.r)}<small>${esc(e.rs)}</small></span></a></li>`).join("")}</ul>`;
  },

  async "d-placements"(b, ctx) {
    const list = (await dmAccounts(ctx)).filter((a) => dmDom(a) === "placements");
    if (!list.length) return dmEmpty(b, "placements", "Aucun PEA, compte-titres ni assurance vie.");
    const perf = (await dmPerf()).accounts, g = dmGain(list, perf);
    const tot = list.reduce((s, a) => s + (a.balance || 0), 0);
    b.innerHTML = `${dmHead("placements", tot, g ? ` <small class="${dmCls(g.gain)}">${cdMoney(g.gain, { sign: true, dec: 0 })}${g.pct != null ? ` · ${dmPct(g.pct)}` : ""}</small>` : "")}
      ${dmAccTiles(list, perf)}
      ${g ? `<div class="dm-facts"><div><span>Plus-value</span><b class="${dmCls(g.gain)}" data-pub>${cdMoney(g.gain, { sign: true })}</b></div>
        <div><span>Comptes</span><b>${list.length}</b></div></div>` : ""}`;
  },

  async "d-epargne"(b, ctx) {
    const [accs, goals] = await Promise.all([dmAccounts(ctx), api("/goals").catch(() => [])]);
    const list = accs.filter((a) => dmDom(a) === "epargne");
    if (!list.length) return dmEmpty(b, "epargne", "Aucun livret ni épargne bloquée.");
    const tot = list.reduce((s, a) => s + (a.balance || 0), 0);
    const open = goals.filter((g) => !g.reached), tgt = goals.reduce((s, g) => s + g.target, 0), cur = goals.reduce((s, g) => s + Math.min(g.current, g.target), 0);
    const pct = tgt > 0 ? Math.round((cur / tgt) * 100) : null;
    const month = open.reduce((s, g) => s + (g.monthly_needed || 0), 0);
    b.innerHTML = `${dmHead("epargne", tot)}
      ${pct == null ? dmAccTiles(list, null) : `<div class="dm-ring"><svg viewBox="0 0 42 42" aria-hidden="true"><circle cx="21" cy="21" r="17" class="bg"/>
          <circle cx="21" cy="21" r="17" class="fg" stroke-dasharray="${(pct / 100) * 106.8} 106.8"/></svg><span>${pct} %</span>
        <div><small class="muted">Objectifs</small><b data-pub>${cdMoney(cur, { dec: 0 })}</b><small class="muted" data-pub>sur ${cdMoney(tgt, { dec: 0 })}</small></div></div>`}
      <div class="dm-facts"><div><span>Comptes</span><b>${list.length}</b></div>
        ${pct != null ? `<div><span>Effort / mois</span><b data-pub>${month ? cdMoney(month, { dec: 0 }) : "—"}</b></div>` : ""}</div>`;
  },

  async "d-crypto"(b, ctx) {
    const list = (await dmAccounts(ctx)).filter((a) => dmDom(a) === "crypto");
    if (!list.length) return dmEmpty(b, "crypto", "Aucun compte crypto.");
    const perf = (await dmPerf()).accounts, g = dmGain(list, perf);
    const tot = list.reduce((s, a) => s + (a.balance || 0), 0);
    b.innerHTML = `${dmHead("crypto", tot, g && g.pct != null ? ` <small class="${dmCls(g.gain)}">${dmPct(g.pct)}</small>` : "")}
      <ul class="dm-mini">${list.map((a) => `<li><span>${esc(a.name)}</span><b data-pub>${a.balance == null ? "—" : cdMoney(a.balance, { dec: 0 })}</b></li>`).join("")}</ul>`;
  },

  async "d-banque"(b, ctx) {
    const list = (await dmAccounts(ctx)).filter((a) => dmDom(a) === "banque");
    if (!list.length) return dmEmpty(b, "banque", "Aucun compte courant.");
    const tot = list.reduce((s, a) => s + (a.balance || 0), 0);
    b.innerHTML = `${dmHead("banque", tot)}
      <ul class="dm-mini">${list.map((a) => `<li><span>${esc(a.name)}</span><b data-pub>${a.balance == null ? "—" : cdMoney(a.balance)}</b></li>`).join("")}</ul>`;
  },
});
