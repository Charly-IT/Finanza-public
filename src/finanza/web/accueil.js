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
const DM = { perf: null, vs: null };          // une seule lecture par affichage de page (remis à zéro par cdCtx)
async function dmPerf() { return DM.perf || (DM.perf = api("/performance").catch(() => ({ accounts: [] }))); }
async function dmPlan(ctx) { return ctx.plan || (ctx.plan = api("/plan").catch(() => null)); }

Object.assign(CD_CATALOG, {
  vue: { title: "Patrimoine total", desc: "Le total, ses variations, la part de chaque domaine et la courbe.", icon: "wallet", w: 9, own: true },
  "a-venir": { title: "À venir", desc: "Ta paye, tes dépenses planifiées, tes objectifs, tes impôts et les résultats de tes sociétés.", icon: "cal", w: 3 },
  "d-placements": { title: "Placements", desc: "PEA, compte-titres, assurance vie, épargne retraite : tes titres, tes plus-values et tes repères.", icon: "trend", w: 6, own: true },
  "d-epargne": { title: "Épargne", desc: "Livrets et épargne bloquée, avec ton coussin de sécurité ou tes objectifs.", icon: "target", w: 3, own: true },
  "d-crypto": { title: "Crypto", desc: "Tes comptes crypto et leur plus-value.", icon: "coins", w: 3, own: true },
  "d-banque": { title: "Banque", desc: "Tes comptes courants.", icon: "wallet", w: 3, own: true },
});
CD_ORDER.unshift("vue", "a-venir", "d-placements", "d-epargne", "d-crypto", "d-banque");

/* Somme des soldes connus ; aucun solde noté : total inconnu (« — »), et non zéro */
const dmSum = (list) => (list.some((a) => a.balance != null) ? list.reduce((s, a) => s + (a.balance || 0), 0) : null);
const dmRing = (pct) => `<svg viewBox="0 0 42 42" aria-hidden="true"><circle cx="21" cy="21" r="17" class="bg"/>${pct > 0 ? `
  <circle cx="21" cy="21" r="17" class="fg" stroke-dasharray="${(Math.min(100, pct) / 100) * 106.8} 106.8"/>` : ""}</svg>`;
const DM_GHOST = `<div class="dm-ghost" aria-hidden="true"><svg viewBox="0 0 400 160" preserveAspectRatio="none">
      <path d="M0 140 C 80 132, 140 118, 200 104 S 320 70, 400 40" /></svg></div>`;
/* Compte de placement ou crypto encore vide : la carte mène droit à sa fiche, où l'on ajoute ses titres */
const dmFill = (a) => `<button class="btn secondary small" type="button" data-acct="${esc(a.id)}">Compléter ${esc(a.name)}</button>`;
function dmFillOn(b) { b.querySelectorAll("[data-acct]").forEach((x) => x.addEventListener("click", () => cdAccount(x.dataset.acct, render))); }

function dmHead(k, total, extra = "") {
  const d = DM_DOM[k];
  return `<div class="dm-h"><a href="${dmHref(k)}"><span class="dm-dot" style="background:${d.color}"></span>${d.label}</a>
    <span><b>${cdMoney(total)}</b>${extra}</span></div>`;
}
/* Les plus grosses lignes d'un compte, sans ses espèces */
const dmTitles = (a) => ((a.auto && a.auto.lines) || []).filter((l) => l.kind !== "devise" && l.value > 0).sort((x, y) => y.value - x.value);
const dmLine = (l) => `<li><a href="${l.kind === "crypto" ? "#/crypto/" : "#/analyse/"}${encodeURIComponent(l.symbol)}">${lgIcon(l.kind === "crypto" ? "crypto" : "stock", l.symbol, l.name || l.symbol, l.isin)}<span translate="no">${esc(l.name || l.symbol)}</span><b>${cdMoney(l.value, { dec: 0 })}</b><small class="${dmCls(l.gain)}">${dmPct(l.gain_pct)}</small></a></li>`;
function dmAccTiles(list, perf, lines = 0) {
  if (lines && list.some((a) => dmTitles(a).length)) {
    return `<div class="dm-accs dm-acl">${list.map((a) => {
      const p = perf.find((x) => x.id === a.id), all = dmTitles(a), over = all.length - lines;
      return `<div class="dm-acc"><div class="dm-ah"><span class="t" translate="no">${esc(a.name)}</span><b>${a.balance == null ? "—" : cdMoney(a.balance, { dec: 0 })}</b></div>
        ${p ? `<small class="${dmCls(p.gain)}">${cdMoney(p.gain, { sign: true, dec: 0 })}${p.gain_pct != null ? ` · ${dmPct(p.gain_pct)}` : ""}</small>` : ""}
        ${all.length ? `<ul class="dm-ln">${all.slice(0, over > 1 ? lines - 1 : lines).map(dmLine).join("")}</ul>${over > 1 ? `<small class="muted">${over + 1} autres lignes</small>` : ""}` : ""}</div>`;
    }).join("")}</div>`;
  }
  return `<div class="dm-accs">${list.map((a) => {
    const p = perf && perf.find((x) => x.id === a.id);
    return `<div class="dm-acc"><span class="t">${esc(a.name)}</span><b>${a.balance == null ? "—" : cdMoney(a.balance)}</b>
      <small class="${p ? dmCls(p.gain) : "muted"}">${p && p.gain_pct != null ? dmPct(p.gain_pct) : esc(a.institution || (a.type_label !== a.name ? a.type_label : ""))}</small></div>`;
  }).join("")}</div>`;
}
/* Repères des placements. La comparaison lit des cours : elle arrive après le reste de la carte. */
async function dmMarks(box, list) {
  const cash = list.reduce((s, a) => s + ((a.auto && a.auto.lines) || []).reduce((t, l) => t + (l.kind === "devise" ? l.value || 0 : 0), 0), 0);
  const c = await (DM.vs || (DM.vs = api("/comparaison").catch(() => null)));
  if (!box || !box.isConnected) return;
  const sub = (t) => ` <small>${t}</small>`, f = [];
  if (c && c.diff != null) f.push(ouFact("Face à un ETF Monde", cdMoney(c.diff, { sign: true, dec: 0 }), dmCls(c.diff)));
  if (c && c.xirr != null) f.push(ouFact("Rendement par an", `${dmPct(c.xirr)}${c.bench_xirr != null ? sub(`ETF Monde ${dmPct(c.bench_xirr)}`) : ""}`));
  if (c && c.core) f.push(ouFact("Part d'ETF Monde", `${Math.round(c.core.pct)} %${sub(`cible ${Math.round(c.core.target)} %`)}`));
  if (cash >= 1) f.push(ouFact("Espèces", cdMoney(cash)));
  if (!f.length) return box.classList.contains("dm-marks") && box.remove();
  box.insertAdjacentHTML("beforeend", f.join(""));
  fzgApply();
}
/* Coussin de sécurité d'après le plan du mois : sa cible, l'argent promis aux dépenses planifiées mis à part */
function dmCushion(p) {
  if (!p || !(p.cushion_target > 0)) return null;
  const live = p.settings.living != null ? p.settings.living : p.spent, month = (m) => new Date(`${m}-15T12:00:00`).toLocaleDateString("fr-FR", { month: "short", year: "numeric" });
  return { pct: Math.min(100, Math.round((p.cushion / p.cushion_target) * 100)), months: live ? p.cushion / live : null, full: p.cushion >= p.cushion_target - .5 ? "Oui" : p.full ? month(p.full) : null };
}
const dmCushionRing = (p, c) => `<div class="dm-ring">${dmRing(c.pct)}<span>${c.pct} %</span>
    <div><small class="muted">Coussin de sécurité</small><b>${cdMoney(p.cushion, { dec: 0 })}</b><small class="muted">sur ${cdMoney(p.cushion_target, { dec: 0 })}</small></div></div>`;
const dmCushionFacts = (p, c) => `<div class="dm-facts dm-cu">${p.reserve >= 1 ? ouFact("Réservé", cdMoney(p.reserve, { dec: 0 })) : ""}${c.full ? ouFact("Plein", c.full) : ""}${c.months == null ? "" : ouFact("Couvre", `${dmNum(c.months)} mois`)}</div>`;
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
    <div class="dm-u-r">${DM_GHOST}</div></div>`;
}
/* Courbe d'une grande carte, avec 1M / 6M / 1A / Tout (période gardée sur l'appareil) */
const DM_CHART_HTML = `<div class="dm-u-r"><div class="dm-per" role="group" aria-label="Période">${[["1M", 31], ["6M", 183], ["1A", 366], ["Tout", 0]]
  .map(([l, d]) => `<button type="button" data-d="${d}">${l}</button>`).join("")}</div><div class="dm-chart"></div></div>`;
function dmChart(b, S, store, key, color = "accent") {
  const box = b.querySelector(".dm-chart");
  const cur = () => +(localStorage.getItem(store) ?? 0);
  if (S.length < 2) {
    b.querySelector(".dm-per").remove();
    box.innerHTML = `<div class="dm-soon">${DM_GHOST}<p class="muted small">La courbe apparaît dès que tu notes un deuxième solde, à une autre date.</p></div>`;
    return;
  }
  const draw = (days) => {
    b.querySelectorAll(".dm-per button").forEach((x) => x.classList.toggle("on", +x.dataset.d === days));
    const lim = days ? new Date(Date.now() - days * 864e5).toISOString().slice(0, 10) : "";
    let pts = S.filter((p) => p.date >= lim);
    if (pts.length < 2) pts = S.slice(-2);
    fzChart(box, { points: pts.map((p) => ({ t: `${p.date}T12:00:00`, c: p.value })), key, money: true, color,
      candles: false, height: Math.max(150, box.clientHeight - 4), fmt: (v) => cdMoney(v, { dec: 0 }) });
  };
  b.querySelectorAll(".dm-per button").forEach((x) => x.addEventListener("click", () => {
    localStorage.setItem(store, x.dataset.d); box.innerHTML = ""; box._fzc = null; draw(+x.dataset.d);
  }));
  draw(cur());
  let hh = box.clientHeight;                       // la grille fixe la hauteur de la carte après coup : la courbe suit
  new ResizeObserver(() => {
    if (!box.isConnected || Math.abs(box.clientHeight - hh) < 8) return;
    hh = box.clientHeight;
    box.innerHTML = ""; box._fzc = null; draw(cur());
  }).observe(box);
}
/* Variations d'une courbe : depuis hier, 30 jours, 1 an (sans doublon) */
function dmChips(S) {
  if (!S.length) return [];
  const last = S[S.length - 1];
  const day = (n) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);
  const at = (days, slack) => {          // le point de comparaison doit être proche de la date visée, sinon on ne dit rien
    const old = S.filter((p) => p.date <= day(days));
    const ref = old[old.length - 1];
    return ref && ref.date >= day(days + slack) ? last.value - ref.value : null;
  };
  const out = [[at(1, 0), "depuis hier"], [at(30, 15), "sur 30 jours"], [at(365, 90), "sur 1 an"]].filter(([v], i, a) => v != null && Math.abs(v) >= 0.5 && !a.slice(0, i).some(([u]) => u === v));
  if (!out.length && S.length > 1) {
    const prev = S[S.length - 2], d = last.value - prev.value;
    if (Math.abs(d) >= 0.5) out.push([d, `depuis le ${new Date(prev.date).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })}`]);
  }
  return out;
}
const dmChipsHtml = (S) => `<div class="dm-chg">${dmChips(S).map(([v, t]) => `<span class="${dmCls(v)}">${cdMoney(v, { sign: true, dec: 0 })} ${t}</span>`).join("")}</div>`;
async function dmAccounts(ctx) { return ctx.accs || (ctx.accs = api("/accounts")); }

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
    const dom = Object.fromEntries(Object.entries(w.series_by).map(([k, pts]) => [k, pts[pts.length - 1].value]));      // même lecture que le total
    const keys = Object.keys(DM_DOM).filter((k) => dom[k] > 0), pos = keys.filter((k) => k !== "dettes");
    const assets = pos.reduce((s, k) => s + dom[k], 0) || 1;
    const S = w.series;
    b.innerHTML = `<div class="dm-u dm-vue"><div class="dm-u-l">
        <div class="dm-kick">Patrimoine total</div>
        <div class="dm-total">${cdMoney(w.total, { dec: 0 })}</div>
        ${dmChipsHtml(S)}
        <div class="dm-bar" aria-hidden="true">${pos.map((k) => `<i style="width:${(dom[k] / assets) * 100}%;background:${DM_DOM[k].color}"></i>`).join("")}</div>
        <ul class="dm-leg">${keys.map((k) => `<li><a href="${dmHref(k)}"><i style="background:${DM_DOM[k].color}"></i>${DM_DOM[k].label}
          <b>${cdMoney(k === "dettes" ? -dom[k] : dom[k], { dec: 0 })}</b><small>${k === "dettes" ? "" : `${Math.round((dom[k] / assets) * 100)} %`}</small></a></li>`).join("")}</ul>
      </div>
      ${DM_CHART_HTML}</div>`;
    dmChart(b, S, "fz-vue-per", "wealth-home");
  },

  async "a-venir"(b, ctx) {
    const [accs, goals, plans, pays, suivi, mine, bank, plan, leave] = await Promise.all([dmAccounts(ctx), api("/goals").catch(() => []), api("/prevues").catch(() => ({ items: [] })),
      api("/impots").catch(() => ({ items: [] })), api("/suivi?cours=0").catch(() => []), api("/titres?cours=0").catch(() => []), api("/bank").catch(() => ({ same: [], sessions: [] })), dmPlan(ctx),
      ouShown("expatriation") ? api("/expatriation").catch(() => null) : null]);
    const today = cdToday(), days = (d) => Math.round((new Date(`${d}T12:00:00`) - new Date(`${today}T12:00:00`)) / 864e5);
    const short = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", ...(d.slice(0, 4) === today.slice(0, 4) || days(d) < 300 ? {} : { year: "numeric" }) });
    const soon = (d) => d && days(d) >= 0 && days(d) <= 120, named = Object.fromEntries(accs.map((a) => [a.id, a.name]));
    const pay = plan && plan.pay.known && !plan.pay.arrived && plan.pay.days >= 0 ? plan.pay : null, put = pay ? plan.steps.filter((x) => !x.done) : [];
    const firms = [...new Map([...suivi, ...mine].filter((x) => soon(x.next_results)).map((x) => [x.ticker, x])).values()];
    const ev = [
      ...(pay ? [{ icon: "wallet", t: "Paye", s: put.length ? put.slice(0, 2).map((x) => `${cdMoney(x.amount, { dec: 0 })} ${named[x.account] || x.title}`).join(" · ") : "Rien à mettre de côté", href: "#/plan", r: short(pay.date), rs: ouIn(pay.days), d: pay.date }] : []),
      ...bank.same.map((x) => ({ icon: "wallet", t: "Un compte en double ?", s: x.name, href: "#/reglages/banque", r: "à vérifier", rs: "" })),
      ...bank.sessions.filter((x) => x.ended || (x.until && days(x.until) <= 14)).map((x) => ({ icon: "sync", t: "Accord bancaire à renouveler", s: x.bank, href: "#/reglages/banque",
        r: x.until ? short(x.until) : "à faire", rs: x.ended ? "terminé" : ouIn(days(x.until)), d: x.ended ? "" : x.until })),
      ...accs.filter((a) => a.stale).map((a) => ({ icon: "sync", t: "Solde à mettre à jour", s: a.name, href: "#/reglages/comptes", r: "à faire", rs: a.date ? cdAge(a.age_days) : "" })),
      ...goals.filter((g) => g.date && !g.reached).sort((x, y) => (x.date < y.date ? -1 : 1)).map((g) => ({
        icon: g.icon || "target", t: g.name, s: `Reste ${cdMoney(g.left, { dec: 0 })}${g.monthly_needed ? ` · ${cdMoney(g.monthly_needed, { dec: 0 })} / mois` : ""}`,
        href: "#/objectifs", r: short(g.date), rs: days(g.date) < 0 ? "date dépassée" : ouIn(days(g.date)), d: g.date,
      })),
      ...plans.items.filter((o) => soon(o.date)).map((o) => ({ icon: o.icon, t: o.name, s: o.left ? `${cdMoney(o.saved, { dec: 0 })} de côté sur ${cdMoney(o.amount, { dec: 0 })}` : `${cdMoney(o.amount, { dec: 0 })} de côté`,
        href: "#/plan/planifiees", r: short(o.date), rs: ouIn(o.days), d: o.date })),
      ...pays.items.filter((u) => u.mine && !u.done && u.days >= 0 && u.days <= 60).slice(0, 4).map((u) => ({ icon: "receipt", t: u.text.replace(/\.$/, ""), s: u.estimated ? "Date estimée" : "Impôts", href: "#/impots", r: short(u.date), rs: ouIn(days(u.date)), d: u.date })),
      ...firms.map((x) => ({ icon: "bars", t: `Résultats de ${x.name}`, s: x.ticker, href: `#/analyse/${encodeURIComponent(x.ticker)}`, r: short(x.next_results), rs: ouIn(days(x.next_results)), d: x.next_results })),
    ].sort((x, y) => (x.d || "").localeCompare(y.d || ""));
    if (!ev.length) {
      b.innerHTML = `<div class="dm-none"><div>${shIcon("cal")}<p>Rien de prévu.</p><a class="dm-add" href="#/objectifs">${shIcon("plus")}<span>Fixer un objectif</span></a></div></div>`;
      return;
    }
    const list = (l) => `<ul class="dm-ev">${l.map((e) => `<li><a href="${e.href}"><span class="dm-av">${shIcon(SH_ICONS[e.icon] ? e.icon : "target")}</span>
      <span class="t"><span title="${esc(e.t)}">${esc(e.t)}</span><small>${esc(e.s)}</small></span><span class="r">${esc(e.r)}<small>${esc(e.rs)}</small></span></a></li>`).join("")}</ul>`;
    const go = leave && leave.date && leave.ready != null && leave.months > 0 ? leave : null, card = b.closest(".card");
    const show = (n) => { b.innerHTML = `${list(ev.slice(0, n))}${ev.length > n ? `<details class="bo-rest"><summary>${ev.length - n} de plus</summary>${list(ev.slice(n))}</details>` : ""}
      ${go ? `<a class="dm-go" href="#/expatriation"><span>Départ · ${new Date(`${go.date}-15T12:00:00`).toLocaleDateString("fr-FR", { month: "long", year: "numeric" })}<small>${ouIn(go.months * 30.4)}</small></span><b>${cdMoney(go.ready, { dec: 0 })}</b></a>` : ""}`; };
    show(ev.length);
    // d'un coup d'œil : les premiers, autant que la carte peut en montrer ; les autres sont repliés
    const room = (+(card && card.dataset.h) || 5) * 92 - (go ? 166 : 94), from = b.getBoundingClientRect().top, ends = [...b.querySelectorAll(".dm-ev > li")].map((x) => x.getBoundingClientRect().bottom - from);
    if (ends[ends.length - 1] > room) show(Math.max(3, ends.filter((y) => y <= room - 38).length));
  },

  async "d-placements"(b, ctx) {
    const list = (await dmAccounts(ctx)).filter((a) => dmDom(a) === "placements");
    if (!list.length) return dmEmpty(b, "placements", "Aucun PEA, compte-titres ni assurance vie.");
    const perf = (await dmPerf()).accounts, g = dmGain(list, perf);
    b.innerHTML = `${dmHead("placements", dmSum(list), g ? ` <small class="${dmCls(g.gain)}">${cdMoney(g.gain, { sign: true, dec: 0 })}${g.pct != null ? ` · ${dmPct(g.pct)}` : ""}</small>` : "")}
      ${dmAccTiles(list, perf, list.length < 3 ? 4 : 0)}<div class="dm-facts dm-marks"></div>`;
    dmMarks(b.querySelector(".dm-marks"), list);
  },

  async "d-epargne"(b, ctx) {
    const [accs, goals, plan] = await Promise.all([dmAccounts(ctx), api("/goals").catch(() => []), dmPlan(ctx)]);
    const list = accs.filter((a) => dmDom(a) === "epargne"), cu = dmCushion(plan);
    if (!list.length) return dmEmpty(b, "epargne", "Aucun livret ni épargne bloquée.");
    if (cu && (cu.pct < 100 || !goals.length)) {                   // tant que le coussin se remplit, c'est lui qui compte
      b.innerHTML = `${dmHead("epargne", dmSum(list))}<div class="dm-mid">${dmCushionRing(plan, cu)}</div>${dmCushionFacts(plan, cu)}`;
      return;
    }
    const open = goals.filter((g) => !g.reached), tgt = goals.reduce((s, g) => s + g.target, 0), cur = goals.reduce((s, g) => s + Math.min(g.current, g.target), 0);
    const pct = tgt > 0 ? Math.round((cur / tgt) * 100) : null;
    const month = open.reduce((s, g) => s + (g.monthly_needed || 0), 0);
    b.innerHTML = `${dmHead("epargne", dmSum(list))}
      ${pct == null ? dmAccTiles(list, null) : `<div class="dm-ring">${dmRing(pct)}<span>${pct} %</span>
        <div><small class="muted">Objectifs</small><b>${cdMoney(cur, { dec: 0 })}</b><small class="muted">sur ${cdMoney(tgt, { dec: 0 })}</small></div></div>`}
      <div class="dm-facts"><div><span>Comptes</span><b>${list.length}</b></div>
        ${pct != null ? `<div><span>Effort / mois</span><b>${month ? cdMoney(month, { dec: 0 }) : "—"}</b></div>` : ""}</div>`;
  },

  async "d-crypto"(b, ctx) {
    const list = (await dmAccounts(ctx)).filter((a) => dmDom(a) === "crypto");
    if (!list.length) return dmEmpty(b, "crypto", "Aucun compte crypto.");
    const perf = (await dmPerf()).accounts, g = dmGain(list, perf);
    b.innerHTML = `${dmHead("crypto", dmSum(list), g && g.pct != null ? ` <small class="${dmCls(g.gain)}">${dmPct(g.pct)}</small>` : "")}
      <ul class="dm-mini">${(list.some((a) => a.balance > .5) ? list.filter((a) => a.balance !== 0) : list).map((a) => `<li><span>${esc(a.name)}</span><b>${a.balance == null ? "—" : cdMoney(a.balance, { dec: 0 })}</b></li>`).join("")}</ul>`;
  },

  async "d-banque"(b, ctx) {
    const list = (await dmAccounts(ctx)).filter((a) => dmDom(a) === "banque");
    if (!list.length) return dmEmpty(b, "banque", "Aucun compte courant.");
    b.innerHTML = `${dmHead("banque", dmSum(list))}
      <ul class="dm-mini">${list.map((a) => `<li><span>${esc(a.name)}</span><b>${a.balance == null ? "—" : cdMoney(a.balance)}</b></li>`).join("")}</ul>`;
  },
});

/* ---------- cartes des pages Épargne, Placements, Dépenses, Patrimoine ---------- */
Object.assign(CD_CATALOG, {
  "h-placements": { title: "Placements · vue d'ensemble", desc: "Valeur de tes placements, plus-value, rendement et courbe.", icon: "trend", w: 12, own: true },
  "h-epargne": { title: "Épargne · vue d'ensemble", desc: "Ton épargne, son coussin en mois de dépenses et sa courbe.", icon: "target", w: 8, own: true },
  lignes: { title: "Mes lignes", desc: "Chaque titre et chaque crypto de tes comptes suivis, avec sa plus-value.", icon: "list", w: 6 },
  mois: { title: "Mois par mois", desc: "Ton patrimoine à chaque fin de mois, domaine par domaine.", icon: "cal", w: 12 },
  "fin-mois": { title: "Épargne en fin de mois", desc: "Ton épargne au dernier jour de chacun des douze derniers mois.", icon: "bars", w: 6 },
  "s-plusvalue": { title: "Plus-values latentes", desc: "Chiffre clé : ce que tes placements ont gagné.", icon: "trend", w: 2, own: true },
  "s-investi": { title: "Investi", desc: "Chiffre clé : ce que tu as mis dans tes placements.", icon: "coins", w: 2, own: true },
  "s-crypto": { title: "Part en crypto", desc: "Chiffre clé : la part des cryptos dans tes placements.", icon: "pie", w: 2, own: true },
  "s-lignes": { title: "Lignes", desc: "Chiffre clé : le nombre de titres et cryptos suivis.", icon: "list", w: 2, own: true },
  "s-coussin": { title: "Coussin de sécurité", desc: "Chiffre clé : ton épargne en mois de dépenses.", icon: "shield", w: 4, own: true },
  "s-effort": { title: "Effort par mois", desc: "Chiffre clé : ce qu'il faut mettre de côté chaque mois pour tes objectifs.", icon: "target", w: 4, own: true },
  "s-epargne-mois": { title: "Mis de côté ce mois", desc: "Chiffre clé : revenus moins dépenses du mois.", icon: "wallet", w: 4, own: true },
  "s-revenus": { title: "Revenus du mois", desc: "Chiffre clé : ce qui est entré ce mois-ci.", icon: "up", w: 3, own: true },
  "s-depense": { title: "Dépensé ce mois", desc: "Chiffre clé : ce qui est sorti ce mois-ci, comparé au mois dernier.", icon: "down", w: 3, own: true },
  "s-reste": { title: "Reste du mois", desc: "Chiffre clé : revenus moins dépenses, et budget restant.", icon: "wallet", w: 3, own: true },
  "s-noncl": { title: "À classer", desc: "Chiffre clé : les opérations du mois sans catégorie.", icon: "receipt", w: 3, own: true },
});
CD_ORDER.push("h-placements", "h-epargne", "lignes", "mois", "fin-mois", "s-plusvalue", "s-investi", "s-crypto", "s-lignes", "s-coussin", "s-effort",
  "s-epargne-mois", "s-revenus", "s-depense", "s-reste", "s-noncl");

async function dmWealth(ctx) { return ctx.w || (ctx.w = api("/wealth")); }
async function dmBudget(ctx) { return ctx.bud || (ctx.bud = api("/budget/summary").catch(() => null)); }
async function dmGoals(ctx) { return ctx.goals || (ctx.goals = api("/goals").catch(() => [])); }
/* Dépenses moyennes des 3 derniers mois complets qui ont des relevés */
function dmAvgSpent(bud) {
  if (!bud || !bud.history) return null;
  const h = bud.history.filter((m) => m.month < bud.month && m.spent > 0).slice(-3);
  return h.length ? h.reduce((s, m) => s + m.spent, 0) / h.length : null;
}
const dmNum = (v, d = 1) => v.toLocaleString("fr-FR", { maximumFractionDigits: d }).replace("-", "−");

function dmHeroEmpty(b, kick, lead, open = []) {        /* open : comptes déjà créés, mais sans aucun solde */
  b.innerHTML = `<div class="dm-u"><div class="dm-u-l"><div class="dm-kick">${esc(kick)}</div><div class="dm-total dm-zero">${open.length ? "—" : cdMoney(0, { dec: 0 })}</div>
      <p class="muted small dm-lead">${esc(open.length ? "Ajoute tes titres, ou importe l'export de ton courtier : la valeur se calcule ensuite toute seule." : lead)}</p>
      <div class="dm-fill">${open.length ? open.slice(0, 3).map(dmFill).join("") : `<a class="btn" href="#/reglages/comptes">${shIcon("plus")}<span>Ajouter un compte</span></a>`}</div></div>
    <div class="dm-u-r">${DM_GHOST}</div></div>`;
  dmFillOn(b);
}
function dmStat(b, label, value, sub = "", cls = "", href = "") {
  const v = `<b class="${cls}">${value}</b>`;
  b.innerHTML = `<div class="dm-stat"><span>${esc(label)}</span>${href ? `<a href="${href}">${v}</a>` : v}<small>${sub}</small></div>`;
}

Object.assign(CD_DRAW, {
  async "h-placements"(b, ctx) {
    const [w, accs] = await Promise.all([dmWealth(ctx), dmAccounts(ctx)]);
    const mine = accs.filter((a) => dmDom(a) === "placements"), list = mine.filter((a) => a.balance != null);
    if (!list.length) return dmHeroEmpty(b, "Placements · PEA, compte-titres, assurance vie", "Ajoute tes comptes de placement : leur valeur, leur plus-value et leur courbe s'affichent ici.", mine);
    const perf = (await dmPerf()).accounts, g = dmGain(list, perf);
    const tot = list.reduce((s, a) => s + a.balance, 0), S = (w.series_by || {}).placements || [];
    const cost = perf.filter((p) => list.some((a) => a.id === p.id)).reduce((s, p) => s + p.cost, 0);
    b.innerHTML = `<div class="dm-u"><div class="dm-u-l">
        <div class="dm-kick">Placements · ${list.map((a) => esc(a.name)).slice(0, 3).join(" + ")}${list.length > 3 ? "…" : ""}</div>
        <div class="dm-total">${cdMoney(tot, { dec: 0 })}</div>
        ${dmChipsHtml(S)}
        <div class="dm-facts">
          <div><span>Investi</span><b>${cost ? cdMoney(cost, { dec: 0 }) : "—"}</b></div>
          <div><span>Plus-value</span><b class="${g ? dmCls(g.gain) : ""}">${g ? cdMoney(g.gain, { sign: true, dec: 0 }) : "—"}${g && g.pct != null ? ` <small class="${dmCls(g.gain)}">${dmPct(g.pct)}</small>` : ""}</b></div></div>
        ${g ? "" : `<p class="muted small dm-lead">Note tes prix de revient dans la fiche de chaque compte pour voir ta plus-value.</p>`}
      </div>${DM_CHART_HTML}</div>`;
    dmChart(b, S, "fz-plc-per", "wealth-plc");
    dmMarks(b.querySelector(".dm-facts"), list);
  },

  async "h-epargne"(b, ctx) {
    const [w, accs, bud, plan] = await Promise.all([dmWealth(ctx), dmAccounts(ctx), dmBudget(ctx), dmPlan(ctx)]);
    const list = accs.filter((a) => dmDom(a) === "epargne" && a.balance != null), cu = dmCushion(plan);
    if (!list.length) return dmHeroEmpty(b, "Épargne · livrets et épargne bloquée", "Ajoute tes livrets : ton épargne, ton coussin de sécurité et leur courbe s'affichent ici.");
    const tot = list.reduce((s, a) => s + a.balance, 0), S = (w.series_by || {}).epargne || [];
    const avg = dmAvgSpent(bud), months = avg ? tot / avg : null, pct = months == null ? 0 : Math.min(100, (months / 6) * 100);
    b.innerHTML = `<div class="dm-u"><div class="dm-u-l">
        <div class="dm-kick">Épargne · ${list.map((a) => esc(a.name)).slice(0, 3).join(" + ")}${list.length > 3 ? "…" : ""}</div>
        <div class="dm-total">${cdMoney(tot, { dec: 0 })}</div>
        ${dmChipsHtml(S)}
        ${cu ? `<div class="dm-mid">${dmCushionRing(plan, cu)}</div>${dmCushionFacts(plan, cu)}` : months == null ? `<p class="muted small dm-lead">Importe un relevé dans Budget : Finanza calcule combien de mois de dépenses ton épargne couvre.</p>`
          : `<div class="dm-ring">${dmRing(pct)}<span>${dmNum(months)}</span>
            <div><small class="muted">Coussin de sécurité</small><b>${dmNum(months)} mois</b><small class="muted">de dépenses (${cdMoney(avg, { dec: 0 })} / mois) · 3 à 6 conseillés</small></div></div>`}
      </div>${DM_CHART_HTML}</div>`;
    dmChart(b, S, "fz-epa-per", "wealth-epa", "auto");
  },

  async lignes(b, ctx) {
    const mine = (await dmAccounts(ctx)).filter((a) => ["placements", "crypto"].includes(dmDom(a))), accs = mine.filter((a) => a.balance != null);
    if (!mine.length) return cdNoAccount(b, "Ajoute un PEA, un compte-titres ou un compte crypto.");
    if (!accs.length) {
      b.innerHTML = `<div class="cd-empty"><p>Tes lignes s'affichent ici dès que tu ajoutes tes titres ou tes cryptos dans la fiche du compte.</p><div class="dm-fill">${mine.slice(0, 3).map(dmFill).join("")}</div></div>`;
      return dmFillOn(b);
    }
    const rows = accs.flatMap((a) => {
      const ls = (a.auto && a.auto.lines) || [];
      const kind = dmDom(a) === "crypto" ? "crypto" : "stock";
      return ls.length ? ls.map((l) => ({ name: l.name || l.symbol, sub: a.name, value: l.value, pct: l.gain_pct, gain: l.gain, kind, sym: l.symbol, isin: l.isin, cash: l.kind === "devise",
          href: l.kind === "crypto" ? `#/crypto/${encodeURIComponent(l.symbol)}` : l.kind === "bourse" ? `#/analyse/${encodeURIComponent(l.symbol)}` : null }))
        : [{ name: a.name, sub: a.type_label, value: a.balance, pct: null, gain: null, kind, sym: null }];
    }).filter((r, _i, all) => r.value !== 0 || !all.some((x) => x.value > 0)).sort((x, y) => (y.value || 0) - (x.value || 0));
    b.innerHTML = `<ul class="list cy-l">${rows.map((r) => {
      const t = r.href ? "a" : "span";
      return `<li><${t} class="cy-a"${r.href ? ` href="${r.href}"` : ""}>${r.cash ? `<span class="lg dm-cash">${shIcon("wallet")}</span>` : lgIcon(r.kind, r.sym, r.name, r.isin)}<span class="t">${esc(r.name)}${r.sub && r.sub !== r.name ? `<small>${esc(r.sub)}</small>` : ""}</span>
        <span class="r"><b>${cdMoney(r.value)}</b><small class="${dmCls(r.gain)}">${r.pct != null ? dmPct(r.pct) : ""}</small></span></${t}></li>`; }).join("")}</ul>`;
  },

  async "fin-mois"(b, ctx) {
    const S = ((await dmWealth(ctx)).series_by || {}).epargne || [], out = [], now = cdToday().slice(0, 7);
    if (!S.length) return cdNoAccount(b, "Ajoute un livret : son solde de chaque fin de mois s'affiche ici.");
    for (let m = now; out.length < 12 && m >= S[0].date.slice(0, 7);) {
      const p = S.filter((x) => x.date.slice(0, 7) <= m).pop(), [y, k] = m.split("-").map(Number);
      out.unshift([m, p.value]);
      m = k === 1 ? `${y - 1}-12` : `${y}-${String(k - 1).padStart(2, "0")}`;
    }
    const max = Math.max(...out.map(([, v]) => v), 1), name = (m) => new Date(`${m}-15T12:00:00`).toLocaleDateString("fr-FR", { month: "short" });
    b.innerHTML = `<div class="dm-fm">${out.map(([m, v]) => `<div class="${m === now ? "on" : ""}"><b>${cdMoney(v, { dec: 0 })}</b><i style="height:${(Math.max(0, v) / max) * 100}%"></i><small>${name(m)}</small></div>`).join("")}</div>`;
  },

  async mois(b, ctx) {
    const w = await dmWealth(ctx);
    const SB = w.series_by || {}, doms = ["banque", "epargne", "placements", "crypto", "biens", "dettes"].filter((k) => SB[k] && SB[k].length);
    if (!w.series.length) return cdNoAccount(b, "Ajoute tes comptes et leur solde : chaque fin de mois s'ajoute ici.");
    const first = w.series[0].date.slice(0, 7), now = cdToday().slice(0, 7), months = [];
    for (let m = now; m >= first && months.length < 24;) {
      months.push(m);
      const [y, mm] = m.split("-").map(Number);
      m = mm === 1 ? `${y - 1}-12` : `${y}-${String(mm - 1).padStart(2, "0")}`;
    }
    const at = (S, m) => { let v = null; for (const p of S) { if (p.date.slice(0, 7) <= m) v = p.value; else break; } return v; };
    const rows = months.map((m) => ({ m, v: doms.map((k) => at(SB[k], m)), t: at(w.series, m) }));
    b.innerHTML = `<div class="dm-tbl-w"><table class="dm-tbl"><thead><tr><th>Mois</th>${doms.map((k) => `<th class="dm-dc">${DM_DOM[k].label}</th>`).join("")}<th>Total</th><th>Variation</th></tr></thead>
      <tbody>${rows.map((r, i) => {
        const prev = rows[i + 1] ? rows[i + 1].t : null, d = prev != null && r.t != null ? r.t - prev : null;
        const lab = new Date(`${r.m}-15T12:00:00`).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
        return `<tr><td>${lab}${i === 0 ? ' <small class="muted">en cours</small>' : ""}</td>${r.v.map((v, j) => `<td class="dm-dc">${v == null ? "—" : cdMoney(doms[j] === "dettes" ? -v : v, { dec: 0 })}</td>`).join("")}
          <td><b>${r.t == null ? "—" : cdMoney(r.t, { dec: 0 })}</b></td><td class="${d != null && Math.abs(d) < 0.5 ? "muted" : dmCls(d)}">${d == null ? "" : cdMoney(d, { sign: true, dec: 0 })}</td></tr>`;
      }).join("")}</tbody></table></div>`;
  },

  async "s-plusvalue"(b) {
    const p = await dmPerf();
    if (!p.accounts.length) return dmStat(b, "Plus-values latentes", "—", "note tes prix de revient", "", "#/reglages/comptes");
    dmStat(b, "Plus-values latentes", cdMoney(p.gain, { sign: true, dec: 0 }), p.gain_pct != null ? dmPct(p.gain_pct) : "", dmCls(p.gain));
  },
  async "s-investi"(b) {
    const p = await dmPerf();
    if (!p.accounts.length) return dmStat(b, "Investi", "—", "note tes prix de revient", "", "#/reglages/comptes");
    dmStat(b, "Investi", cdMoney(p.cost, { dec: 0 }), `vaut ${cdMoney(p.value, { dec: 0 })}`);
  },
  async "s-crypto"(b, ctx) {
    const accs = await dmAccounts(ctx), sum = (k) => accs.filter((a) => dmDom(a) === k).reduce((s, a) => s + (a.balance || 0), 0);
    const c = sum("crypto"), all = c + sum("placements");
    dmStat(b, "Part en crypto", all > 0 ? `${Math.round((c / all) * 100)} %` : "—", all > 0 ? cdMoney(c, { dec: 0 }) : "aucun placement");
  },
  async "s-lignes"(b, ctx) {
    const accs = (await dmAccounts(ctx)).filter((a) => ["placements", "crypto"].includes(dmDom(a)));
    const n = accs.reduce((s, a) => s + (((a.auto && a.auto.lines) || []).length || 1), 0);
    dmStat(b, "Lignes", accs.length ? String(n) : "—", accs.length ? `sur ${accs.length} compte${accs.length > 1 ? "s" : ""}` : "aucun placement");
  },
  async "s-coussin"(b, ctx) {
    const [accs, bud, plan] = await Promise.all([dmAccounts(ctx), dmBudget(ctx), dmPlan(ctx)]), cu = dmCushion(plan);
    if (cu && cu.months != null) return dmStat(b, "Coussin de sécurité", `${dmNum(cu.months)} mois`, `couverts · ${cdMoney(plan.cushion, { dec: 0 })} sur ${cdMoney(plan.cushion_target, { dec: 0 })}`, cu.months >= 3 ? "pos" : "mid", "#/plan");
    const tot = accs.filter((a) => dmDom(a) === "epargne").reduce((s, a) => s + (a.balance || 0), 0), avg = dmAvgSpent(bud);
    if (!avg) return dmStat(b, "Coussin de sécurité", "—", "importe un relevé dans Budget", "", "#/budget");
    const m = tot / avg;
    dmStat(b, "Coussin de sécurité", `${dmNum(m)} mois`, `de dépenses · ${cdMoney(tot, { dec: 0 })}`, m >= 3 ? "pos" : "mid");
  },
  async "s-effort"(b, ctx) {
    const open = (await dmGoals(ctx)).filter((g) => !g.reached && g.monthly_needed);
    if (!open.length) return dmStat(b, "Effort par mois", "—", "aucun objectif daté", "", "#/objectifs");
    dmStat(b, "Effort par mois", cdMoney(open.reduce((s, g) => s + g.monthly_needed, 0), { dec: 0 }), `pour ${open.length} objectif${open.length > 1 ? "s" : ""}`);
  },
  async "s-epargne-mois"(b, ctx) {
    const bud = await dmBudget(ctx);
    if (!bud || !bud.has_data) return dmStat(b, "Mis de côté ce mois", "—", "importe un relevé dans Budget", "", "#/budget");
    if (bud.expected) return dmStat(b, "Mis de côté ce mois", "—", "revenus du mois pas encore reçus");
    dmStat(b, "Mis de côté ce mois", cdMoney(bud.left, { sign: true, dec: 0 }), "revenus moins dépenses", dmCls(bud.left));
  },
  async "s-revenus"(b, ctx) {
    const bud = await dmBudget(ctx);
    if (!bud || !bud.has_data) return dmStat(b, "Revenus du mois", "—", "importe un relevé", "", "#/budget");
    dmStat(b, "Revenus du mois", cdMoney(bud.income, { dec: 0 }), bud.expected ? `environ ${cdMoney(bud.expected, { dec: 0 })} attendus` : `${bud.count} opération${bud.count > 1 ? "s" : ""} ce mois`);
  },
  async "s-depense"(b, ctx) {
    const bud = await dmBudget(ctx);
    if (!bud || !bud.has_data) return dmStat(b, "Dépensé ce mois", "—", "importe un relevé", "", "#/budget");
    const prev = (bud.history || []).filter((m) => m.month < bud.month).slice(-1)[0];
    dmStat(b, "Dépensé ce mois", cdMoney(bud.spent, { dec: 0 }), prev && prev.spent ? `${cdMoney(prev.spent, { dec: 0 })} le mois dernier` : "");
  },
  async "s-reste"(b, ctx) {
    const bud = await dmBudget(ctx);
    if (!bud || !bud.has_data) return dmStat(b, "Reste du mois", "—", "importe un relevé", "", "#/budget");
    const left = bud.expected ? bud.expected - bud.spent : bud.left;
    const sub = bud.expected ? "prévu avec les revenus attendus" : bud.budget ? `budget : ${cdMoney(bud.budget - bud.budget_spent, { dec: 0 })} restants` : "revenus moins dépenses";
    dmStat(b, "Reste du mois", cdMoney(left, { sign: true, dec: 0 }), sub, dmCls(left));
  },
  async "s-noncl"(b, ctx) {
    const bud = await dmBudget(ctx);
    if (!bud || !bud.has_data) return dmStat(b, "À classer", "—", "importe un relevé", "", "#/budget");
    dmStat(b, "À classer", String(bud.uncategorized), bud.uncategorized ? "opérations sans catégorie" : "tout est classé", bud.uncategorized ? "mid" : "pos", bud.uncategorized ? "#/budget/a-classer" : "#/budget");
  },
});
