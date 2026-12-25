/* Finanza : idées d'investissement, plan d'achat et marchés (onglets de la page Analyse). Préfixe bo.
   Finanza cherche, calcule et conseille ; il ne passe aucun ordre. */

const BO = { t: 0, amount: null, week: "" };
const boSoon = (pane, fn, s = 4) => { clearTimeout(BO.t); BO.t = setTimeout(() => { if (pane.isConnected) fn(); }, s * 1000); };
const boBad = (el, e) => { if (el.isConnected) ouErr(el, e); };

/* ================= Mes titres (onglet Suivi) ================= */
async function boMine(card) {
  let l;
  try { l = await api("/titres"); } catch { return; }
  if (!card.isConnected || !l.length) return;
  card.hidden = false;
  $("#bo_mine").innerHTML = `<div class="an-tiles">${l.map((x) => `<a class="an-tile" href="#/analyse/${encodeURIComponent(x.ticker)}">
    <div class="an-tile-h">${lgIcon("stock", x.ticker, x.name)}<div><b>${esc(x.name)}</b><small>${esc(x.accounts.join(", "))}</small></div></div>
    <div class="an-tile-p"><b${lvAt(x.ticker, "sum", x.price, x.value)}>${cdMoney(x.value)}</b><span class="${cyCls(x.gain_pct, 1)}"${lvAt(x.ticker, "pct1", x.price, x.gain_pct)}>${x.gain_pct == null ? "" : anPct(x.gain_pct)}</span></div>
    ${x.spark && x.spark.length > 2 ? anSpark(x.spark) : ""}<div class="an-tile-a">${x.avis ? anBadge(x.avis) : `<span class="muted small">Avis en préparation</span>`}${x.rule && x.rule.action !== "garder" ? `<span class="pill cy-${AN_ACT[x.rule.action][1]}">${AN_ACT[x.rule.action][0]}</span>` : ""}</div></a>`).join("")}</div>`;
  ouGrid($("#app"));
}

/* ================= Idées ================= */
const boIdea = (x) => `<a class="an-tile bo-idea" href="#/analyse/${encodeURIComponent(x.ticker)}" data-pub>
  <div class="an-tile-h">${lgIcon("stock", x.ticker, x.name)}<div><b>${esc(x.name)}</b><small>${esc(x.ticker)}</small></div></div>
  <div class="an-tile-p"><b${lvAt(x.ticker, "px", x.price, x.currency)}>${anPx(x.price, x.currency)}</b><span class="${cyCls(x.change_pct)}"${lvAt(x.ticker, "day", x.price)}>${anPct(x.change_pct, 2)}</span></div>
  <p class="bo-why" translate="no">${esc(anReason(x))}</p><div class="an-tile-a">${anBadge(x)}</div></a>`;
function boJob(j) {
  const pct = j.total ? Math.round(j.done / j.total * 100) : 0, cours = j.step === "cours";
  return `<div class="bo-job"><div class="ou-row"><b>${cours ? "Lecture des cours" : "Analyse des meilleures"}</b><span class="spacer"></span><span class="muted small">${j.total ? `${anNum(j.done, 0)} sur ${anNum(j.total, 0)}` : ""}</span></div>
    <div class="bu-bar" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><i style="width:${pct}%"></i></div></div>`;
}
async function boIdeas(pane, data) {
  const d = data || await api("/idees"), n = d.counts || {};
  if (!pane.isConnected) return;
  const again = () => boIdeas(pane).catch((e) => toast(e.message));
  if (d.job) boSoon(pane, again);
  const group = (k, title, l) => (l.length ? `<section class="card" data-k="${k}" data-w="12"><div class="card-h"><h2>${title}</h2><span class="muted small">${l.length}</span></div><div class="an-tiles">${l.map(boIdea).join("")}</div></section>` : "");
  const old = pane.querySelector(".bo-job");
  if (old && d.job && d.at === +pane.dataset.at) { old.outerHTML = boJob(d.job); return; }       // recherche en cours : seule la barre avance
  pane.dataset.at = d.at || 0;
  pane.innerHTML = `<div class="dash" id="ou_grid"><section class="card" data-k="bo-tri" data-w="12"><div class="card-h"><h2>Recherche</h2><span class="spacer"></span>${d.at ? `<span class="muted small">${srAgo(d.at)}</span>` : ""}
      ${d.job ? "" : `<button class="icon-btn" type="button" id="bo_go" title="Relancer la recherche" aria-label="Relancer la recherche">${shIcon("sync")}</button>`}</div>
      ${d.job ? boJob(d.job) : ""}${d.error && !d.job ? `<p class="neg small">${esc(d.error)}</p>` : ""}
      ${d.at ? `<div class="dm-facts bo-n" data-pub>${ouFact("Sociétés lues", anNum(d.read, 0))}${ouFact("À investir", n.Investir || 0, "pos")}${ouFact("À attendre", n.Attendre || 0)}${ouFact("À éviter", n["Ne pas investir"] || 0)}</div>` : ""}
      ${!d.at && !d.job ? `<p class="muted small">Finanza lit un an de cours des grandes sociétés américaines et européennes, puis analyse les meilleures.</p>` : ""}</section>
    ${group("bo-pepites", "Pépites", d.pepites)}${group("bo-investir", "Aussi à investir", d.investir)}
    ${d.at && !d.pepites.length && !d.investir.length ? `<section class="card" data-k="bo-vide" data-w="12"><p class="empty">Aucune société ne passe tous les critères aujourd'hui.</p></section>` : ""}</div>
    ${d.at ? `<p class="muted small bo-foot">Une idée n'est pas une garantie de gain.</p>` : ""}`;
  const b = $("#bo_go");
  if (b) b.addEventListener("click", async () => { try { await boIdeas(pane, await send("/idees", "POST")); } catch (e) { toast(e.message); } });
  ouGrid(pane);
}

/* ================= Plan d'achat ================= */
const BO_MOOD = { peur: "bad", euphorie: "mid", calme: "good" };
const boQty = (o) => (o.kind === "core" ? (o.qty > 1 ? `${anNum(o.qty, 0)} parts` : "1 part") : o.qty === 1 ? "1 action" : `${(+o.qty).toLocaleString("fr-FR", { maximumFractionDigits: 4 })} ${o.qty < 2 ? "action" : "actions"}`);
function boOrder(o, names) {
  return `<li><a class="cy-a" href="#/analyse/${encodeURIComponent(o.ticker)}">${lgIcon("stock", o.ticker, o.name)}<span class="t">${esc(o.name)}<small>${boQty(o)} à ${cdMoney(o.price)} · ${esc(names[o.where])}</small></span>
    <span class="r">${cdMoney(o.amount)}<small>${o.fee ? `+ ${cdMoney(o.fee)} de frais` : "sans frais"}</small></span></a>
    <p class="bo-pour">${o.why.map((w) => `<span>${ouTxt(w)}</span>`).join("")}</p></li>`;
}
async function boPlan(pane, data) {
  const d = data || await api(`/plan-achat${BO.amount == null ? "" : `?montant=${encodeURIComponent(BO.amount)}`}`), s = d.settings, m = d.mood, f = s.fees;
  if (!pane.isConnected) return;
  const redraw = () => boPlan(pane).catch((e) => toast(e.message)), pct = Math.round(s.core_pct), now = d.core_pct_now;
  if (d.searching) boSoon(pane, () => { if (!pane.contains(document.activeElement) || document.activeElement.tagName !== "INPUT") redraw(); }, 8);
  const r = d.reserve, acts = d.orders.length, row = (k, v) => `<div class="an-f"><span>${k}</span><b>${v}</b></div>`;
  pane.innerHTML = `<div class="dash" id="ou_grid">
    <section class="card" data-k="bo-acheter" data-w="8"><div class="card-h"><h2>${d.month ? esc(ouMonth(d.month)) : "Ce mois-ci"}</h2><span class="spacer"></span><span class="pill cy-${BO_MOOD[m.level] || "mid"}">${esc(m.label)}</span></div>
      <form class="cd-form bo-f" id="bo_af" autocomplete="off"><label>À investir<input name="m" data-money inputmode="decimal" value="${d.deposit ? String(d.deposit).replace(".", ",") : ""}" placeholder="300"></label><button class="btn secondary" type="submit">Calculer</button></form>
      ${acts ? `<ul class="list cy-l bo-o">${d.orders.map((o) => boOrder(o, d.names)).join("")}</ul>
        <div class="dm-facts">${ouFact("Total avec frais", cdMoney(d.total))}${ouFact("Reste en espèces", cdMoney(d.cash_after))}</div>` : `<p class="empty">${d.deposit ? "Ce montant ne suffit pas encore pour un achat : il attend en espèces." : "Indique le montant que tu veux placer ce mois-ci."}</p>`}
      ${r ? `<p class="muted small">${r.whole ? `${esc(r.name)} : il manque ${cdMoney(r.missing)} pour une action entière.` : `${esc(r.name)} : il manque ${cdMoney(r.missing)} pour que les frais restent raisonnables.`}</p>` : ""}
      ${d.searching ? `<p class="muted small">Recherche d'actions en cours : le plan se complétera tout seul.</p>` : d.note && d.deposit ? `<p class="muted small">${ouTxt(d.note)}</p>` : ""}
      ${m.strict ? `<p class="muted small">${esc(m.text)}</p>` : ""}</section>
    <section class="card" data-k="bo-repartition" data-w="4"><div class="card-h"><h2>Répartition</h2></div>
      <div class="bo-mix" role="img" aria-label="ETF ${pct} %, actions ${100 - pct} %"><i style="width:${pct}%"></i>${now == null ? "" : `<u style="left:${Math.min(100, now)}%"></u>`}</div>
      <div class="ou-row"><span><b>${pct} %</b> ETF</span><span class="spacer"></span><span><b>${100 - pct} %</b> actions</span></div>
      <div class="an-figs bo-figs">${now == null ? "" : row("Part de l'ETF aujourd'hui", `${anNum(now, 0)} %`)}${d.deposit ? `${row("Ce mois-ci vers l'ETF", cdMoney(d.to_core))}${row("Ce mois-ci vers une action", cdMoney(d.to_sat))}
        ${d.transfers.main ? row(`À virer sur ${esc(d.names[d.main])}`, cdMoney(d.transfers.main)) : ""}${d.transfers.cto ? row(`À virer sur ${esc(d.names.cto)}`, cdMoney(d.transfers.cto)) : ""}` : ""}</div>
      <details class="bo-set"><summary>Réglages</summary><form class="cd-form" id="bo_sf" autocomplete="off">
        <label class="ou-pick">ETF<input name="core" value="${esc(s.core_name || s.core)}" data-sym="${esc(s.core)}" required></label><label class="bo-w">Part de l'ETF (%)<input name="pct" inputmode="decimal" value="${String(s.core_pct).replace(".", ",")}" required></label>
        ${d.has.pea ? `<label>Frais du PEA (%)<input name="pp" inputmode="decimal" value="${String(f.pea_pct).replace(".", ",")}"></label><label>Minimum par ordre<input name="pm" data-money inputmode="decimal" value="${String(f.pea_min).replace(".", ",")}"></label>` : ""}
        <label>Frais compte-titres (%)<input name="cp" inputmode="decimal" value="${String(f.cto_pct).replace(".", ",")}"></label><label>Minimum par ordre<input name="cm" data-money inputmode="decimal" value="${String(f.cto_min).replace(".", ",")}"></label>
        <label class="bo-ck"><input type="checkbox" name="fr" ${f.cto_fractions ? "checked" : ""}>Fractions d'action possibles</label><button class="btn secondary" type="submit">Enregistrer</button></form></details></section>
    ${d.waits.length ? `<section class="card" data-k="bo-attendre" data-w="12"><div class="card-h"><h2>Pas ce mois-ci</h2><a class="more" href="#/analyse/idees">Idées</a></div><ul class="list cy-l">${d.waits.map((w) => `<li><a class="cy-a" href="#/analyse/${encodeURIComponent(w.ticker)}">${lgIcon("stock", w.ticker, w.name)}
      <span class="t">${esc(w.name)}<small>${ouTxt(w.why)}</small>${w.detail ? `<small translate="no">${esc(w.detail)}</small>` : ""}</span><span class="r"></span></a></li>`).join("")}</ul></section>` : ""}</div>`;
  ouPick($("#bo_sf [name=core]"));
  $("#bo_af").addEventListener("submit", (e) => { e.preventDefault(); BO.amount = ouV(e.target, "m").trim() || null; redraw(); });
  $("#bo_sf").addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = e.target, v = (n) => (q.querySelector(`[name=${n}]`) ? ouV(q, n) : undefined);
    try {
      await send("/plan-achat", "PUT", { core: ouSym(q.querySelector("[name=core]")), core_pct: v("pct"), fees: { pea_pct: v("pp"), pea_min: v("pm"), cto_pct: v("cp"), cto_min: v("cm"), cto_fractions: q.querySelector("[name=fr]").checked } });
      toast("Enregistré."); redraw();
    } catch (err) { toast(err.message); }
  });
  ouGrid(pane);
}

/* ================= Marchés ================= */
const BO_FEAR = (v) => (v < 25 ? "neg" : v < 45 ? "mid" : v <= 55 ? "" : "pos");
async function boFear(b) {
  const d = await api("/marches/peur"), row = (k, v) => ouFact(k, v == null ? "—" : v);
  if (!b.isConnected) return;
  b.innerHTML = `<div class="cd-big" data-pub>${d.value}<small class="muted"> / 100</small></div><p class="cd-sub ${BO_FEAR(d.value)}">${esc(d.label)}</p>
    <div class="sr-gauge" aria-hidden="true"><i style="left:${d.value}%"></i></div><div class="sr-gauge-l muted small"><span>Peur</span><span>Avidité</span></div>
    <div class="dm-facts bo-ago" data-pub>${row("Hier", d.day)}${row("7 jours", d.week)}${row("1 mois", d.month)}${row("1 an", d.year)}</div>
    <details class="bo-set"${window.innerWidth > 1100 && !b.closest(".cd-card") ? " open" : ""}><summary>Détail</summary><ul class="cy-bars bo-parts">${d.parts.map((p) => `<li><span>${esc(p.name)}</span><span class="cy-tr"><i style="width:${p.value}%"></i></span><b>${p.value}</b></li>`).join("")}</ul>
      <p class="muted small">Calculé par Finanza d'après la bourse américaine, chaque mesure étant située dans ses douze derniers mois.</p></details>`;
}
/* Crypto : la jauge du tableau de bord, puis le dernier mois jour par jour */
async function boCrypto(b) {
  await CD_DRAW.sentiment(b);
  const s = ((await api("/data/sentiment")).series || []).map((x) => x.value);
  if (!b.isConnected || s.length < 5) return;
  b.insertAdjacentHTML("beforeend", `<h3 class="cd-h3">30 jours</h3><svg class="bo-curve bo-month" viewBox="0 0 300 100" preserveAspectRatio="none" role="img" aria-label="Indice des trente derniers jours, de 0 à 100"><line x1="0" x2="300" y1="50" y2="50"/><path d="${s.map((v, i) => `${i ? "L" : "M"}${(i / (s.length - 1) * 300).toFixed(1)},${(100 - v).toFixed(1)}`).join("")}"/></svg>`);
}
function boCurve(l) {
  const v = l.map((x) => x.value), lo = Math.min(...v), hi = Math.max(...v), W = 300, H = 70, at = (x, i) => [(i + 0.5) / l.length * W, H - 8 - (x.value - lo) / (hi - lo || 1) * (H - 16)];
  const p = l.map(at);
  return `<svg class="bo-curve" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Courbe des taux, d'un mois à trente ans"><path d="${p.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("")}"/></svg>
    <div class="bo-x muted" style="--n:${l.length}">${l.map((x) => `<span><b>${srNum(x.value, 2)}</b>${esc(x.name)}</span>`).join("")}</div>`;
}
async function boRates(b) {
  const d = await api("/marches/taux"), diff = d.ten != null && d.ten_month != null ? d.ten - d.ten_month : null, gap = (v) => (v == null ? "—" : `${v > 0 ? "+" : ""}${srNum(v, 2)} pt`);
  if (!b.isConnected) return;
  b.innerHTML = `<div data-pub><div class="cd-big">${srNum(d.ten, 2)} %</div><p class="cd-sub">à 10 ans${diff == null ? "" : ` · ${gap(diff)} en un mois`}</p>${boCurve(d.curve)}
    <div class="dm-facts">${ouFact("10 ans − 2 ans", gap(d.gap_2y), d.gap_2y < 0 ? "neg" : "")}${ouFact("10 ans − 3 mois", gap(d.gap_3m), d.gap_3m < 0 ? "neg" : "")}</div></div>`;
}
async function boZone(b) {
  const row = (k, v, id = "") => `<div class="an-f"><span>${k}</span><b${id ? ` id="${id}"` : ""}>${v}</b></div>`, wait = `<small>…</small>`;
  const mo = (m) => ouMonth(m, { month: "short" }).toLowerCase();
  b.innerHTML = `<div class="an-figs" data-pub>${row("Taux de la BCE", wait, "bo_bce")}<div id="bo_inf"></div><div id="bo_liv"></div></div>`;
  const zone = api("/marches/zone").then((d) => { if (b.isConnected) $("#bo_inf").innerHTML = `${row("Inflation, zone euro", `${srNum(d.zone.value, 1)} % <small>${mo(d.zone.month)}</small>`)}${d.home ? row(`Inflation, ${esc(tr(d.country))}`, `${srNum(d.home.value, 1)} % <small>${mo(d.home.month)}</small>`) : ""}`; });
  const bank = api("/marches/epargne").then((d) => {
    if (!b.isConnected) return;
    const l = d.livret;
    $("#bo_bce").textContent = `${srNum(d.rate, 2)} %`;
    $("#bo_liv").innerHTML = `${d.next ? row(`BCE le ${srDay(d.next.date)}`, `${srNum(d.next.value, 2)} %`) : ""}${l ? `${row("Livret A", `${srNum(l.rate, 1)} %`)}${l.estimate != null ? row(`Livret A${l.next ? ` au ${ouDay(l.next)}` : ""}, estimé`, `${srNum(l.estimate, 1)} %`) : ""}` : ""}`;
    ouGrid($("#app"));
  });
  const got = await Promise.allSettled([zone, bank]);
  if (!b.isConnected) return;
  if (got.every((x) => x.status === "rejected")) throw got[0].reason;
  if (got[1].status === "rejected") $("#bo_bce").innerHTML = `<small>${/désactivée/.test(got[1].reason.message) ? "source désactivée" : "indisponible"}</small>`;
}
const BO_CODE = { EU: "ZE" };
/* « 0.2% », « 215K » : écrits comme les autres nombres de l'app */
const boVal = (s) => String(s).split(" / ").map((x) => {
  const m = /^([-+]?\$?)([\d,]+(?:\.\d+)?)([%KMBT]?)$/.exec(x.trim());
  if (!m) return esc(x);
  const d = (m[2].split(".")[1] || "").length;
  return `${m[1].replace("-", "−")}${anNum(+m[2].replace(/,/g, ""), d)}${{ "%": " %", K: " k", M: " M", B: ` ${AN_BN}`, T: " T" }[m[3]] || ""}`;
}).join(" / ");
const boDay = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric" }).replace(/^./, (c) => c.toUpperCase());
function boEvent(e) {
  const v = [e.actual && `<b>${boVal(e.actual)}</b>`, e.forecast && `attendu ${boVal(e.forecast)}`, e.previous && `avant ${boVal(e.previous)}`].filter(Boolean).join(" · ");
  const name = I18N_LANG === "fr" ? esc(e.name) : `<span translate="no">${esc(e.en)}</span>`;
  return `<li class="${e.major ? "on" : ""}"><span class="bo-h">${e.time || "—"}<i>${esc(BO_CODE[e.code] || e.code)}</i></span><span class="t">${name}${v ? `<small>${v}</small>` : ""}</span></li>`;
}
function boDayBox(d, open) {
  const top = d.events.filter((e) => e.major), rest = d.events.filter((e) => !e.major), shown = top.length ? top : rest.splice(0, 4);
  const firm = (r, sub) => `<li><a class="bo-firm" href="#/analyse/${encodeURIComponent(r.ticker)}">${lgIcon("stock", r.ticker, r.name)}<span class="t">${esc(r.name || r.ticker)}<small>${sub}</small></span></a></li>`;
  const none = !d.events.length && !d.earnings.length && !d.dividends.length;
  return `<details class="bo-day${d.today ? " today" : ""}"${open ? " open" : ""}><summary><b>${boDay(d.date)}</b></summary>
    ${shown.length ? `<ul class="bo-ev">${shown.map(boEvent).join("")}</ul>` : ""}${rest.length ? `<details class="bo-rest"><summary>${rest.length} de plus</summary><ul class="bo-ev">${rest.map(boEvent).join("")}</ul></details>` : ""}
    ${d.earnings.length ? `<h3>Résultats</h3><ul class="bo-ev">${d.earnings.map((r) => firm(r, r.when || "dans la journée")).join("")}</ul>` : ""}
    ${d.dividends.length ? `<h3>Dividendes</h3><ul class="bo-ev">${d.dividends.map((r) => firm(r, r.amount ? `${anNum(r.amount, 2)} $ par action` : "")).join("")}</ul>` : ""}
    ${none ? `<p class="muted small">${d.missing ? "Pas encore publié." : "Rien de prévu."}</p>` : ""}</details>`;
}
async function boAgenda(b) {
  const d = await api(`/marches/agenda${BO.week ? `?semaine=${BO.week}` : ""}`), wide = window.innerWidth > 1100, today = cdToday();
  if (!b.isConnected) return;
  const go = (k, l, ic) => `<button class="icon-btn" type="button" data-week="${d[k]}" title="${l}" aria-label="${l}">${shIcon(ic)}</button>`;
  b.innerHTML = `<div class="bo-nav">${go("prev", "Semaine précédente", "back")}<b>Semaine du ${ouDay(d.week)}</b>${go("next", "Semaine suivante", "next")}${d.current ? "" : `<button class="btn secondary small" type="button" data-week="">Cette semaine</button>`}</div>
    <div class="bo-week">${d.days.map((x) => boDayBox(x, wide || !d.current || x.date >= today)).join("")}</div>`;
  b.querySelectorAll("[data-week]").forEach((x) => x.addEventListener("click", async () => {
    BO.week = x.dataset.week; b.classList.add("bo-wait");
    try { await boAgenda(b); } catch (e) { boBad(b, e); }
    b.classList.remove("bo-wait"); ouGrid($("#app"));
  }));
}
async function boMarkets(pane) {
  const card = (k, title, w, body = "") => `<section class="card" data-k="bo-${k}" data-w="${w}"><div class="card-h"><h2>${title}</h2></div><div data-bo="${k}">${body || `<p class="loading small">Chargement…</p>`}</div></section>`;
  pane.innerHTML = `<div class="dash" id="ou_grid">${card("indices", "Indices", 4)}${card("peur", "Peur et avidité, actions", 4)}${card("crypto", "Peur et avidité, crypto", 4)}
    ${card("taux", "Taux américains", 4)}${card("zone", "Zone euro", 4)}${card("devises", "Devises", 4)}${card("agenda", "Agenda", 12)}</div>`;
  ouGrid(pane);
  const draw = { indices: CD_DRAW.marches, peur: boFear, crypto: boCrypto, taux: boRates, agenda: boAgenda, devises: CD_DRAW.devises, zone: boZone };
  await Promise.all(Object.entries(draw).map(async ([k, fn]) => {              // chaque carte arrive à son rythme
    const b = pane.querySelector(`[data-bo="${k}"]`);
    try { await fn(b); } catch (e) { boBad(b, e); }
    if (b.isConnected) ouGrid(pane);
  }));
}

/* ---------- cartes de tableau de bord ---------- */
Object.assign(CD_CATALOG, {
  idees: { title: "Idées d'investissement", desc: "Les meilleures actions du moment, cherchées chaque jour parmi les grandes sociétés.", icon: "mark", w: 6 },
  peur: { title: "Peur et avidité, actions", desc: "L'humeur de la bourse américaine, de 0 à 100.", icon: "pie", w: 4 },
  agenda: { title: "Agenda économique", desc: "Statistiques, résultats et dividendes de la semaine.", icon: "cal", w: 12 },
});
CD_ORDER.push("idees", "peur", "agenda");
CD_DRAW.idees = async (b) => {
  const d = await api("/idees"), l = [...d.pepites, ...d.investir].slice(0, 6);
  b.innerHTML = l.length ? `<ul class="list cy-l">${l.map((x) => `<li><a class="cy-a" href="#/analyse/${encodeURIComponent(x.ticker)}" data-pub>${lgIcon("stock", x.ticker, x.name)}<span class="t">${esc(x.name)}<small>${anPx(x.price, x.currency)}</small></span><span class="r">${anBadge(x)}</span></a></li>`).join("")}</ul>`
    : d.job ? boJob(d.job) : `<div class="cd-empty"><p>${esc(d.error || "Aucune société ne passe tous les critères aujourd'hui.")}</p></div>`;
};
CD_DRAW.peur = (b) => boFear(b);
CD_DRAW.agenda = (b) => boAgenda(b);
