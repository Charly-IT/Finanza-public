/* Finanza : analyse d'une action (Investir / Attendre / Ne pas investir), liste de suivi, comparaison à un ETF Monde.
   Finanza conseille ; il ne passe aucun ordre. Préfixe an. */

const AN_CLS = { "Investir": "good", "Attendre": "mid", "Ne pas investir": "bad", "Pas assez de données": "unk" };
const AN_ICON = { "Investir": "check", "Attendre": "pause", "Ne pas investir": "close", "Pas assez de données": "help" };
const AN_LINE = { 1: ["✓", "pos"], 0: ["•", "muted"], "-1": ["✕", "neg"] };
const AN_RANGES = [["1j", "1J"], ["5j", "5J"], ["1m", "1M"], ["6m", "6M"], ["1a", "1A"], ["5a", "5A"], ["max", "Max"]];
const anRng = () => state.anRng || "1j";
const anZero = (v, d) => Math.abs(v) < 0.5 / 10 ** d;                 // arrondi à zéro : ni « -0,0 » ni « +0,0 »
const anNum = (v, d = 1) => (v == null || !Number.isFinite(+v) ? "—" : (anZero(v, d) ? 0 : +v).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−"));
const anPct = (v, d = 1, sign = true) => (v == null ? "—" : `${sign && v > 0 && !anZero(v, d) ? "+" : ""}${anNum(v, d)} %`);
const anPx = (v, cur) => (v == null ? "—" : new Intl.NumberFormat("fr-FR", { style: "currency", currency: cur || "EUR", currencyDisplay: "narrowSymbol", maximumFractionDigits: v >= 1000 ? 0 : v && Math.abs(v) < 0.01 ? cdPxDec(v) : 2 }).format(v).replace("-", "−"));
const anBig = (v, cur) => (v == null ? "—" : v >= 1e12 ? `${anNum(v / 1e12, 2)} T${cur ? ` ${cur}` : ""}` : v >= 1e9 ? `${anNum(v / 1e9, 1)} ${AN_BN}${cur ? ` ${cur}` : ""}` : `${anNum(v / 1e6, 0)} M${cur ? ` ${cur}` : ""}`);
const AN_BN = { en: "bn", es: "mil M", de: "Mrd", it: "Mld", pt: "mil M", nl: "mld" }[I18N_LANG] || "Md";
const anCol = (s) => (s == null ? "var(--muted)" : s >= 65 ? "var(--good)" : s >= 50 ? "var(--mid)" : "var(--bad)");

function anBadge(a, big = false) {
  if (!a || !a.decision) return "";
  if (a.pepite) return `<span class="an-badge gem${big ? " big" : ""}">Pépite${a.score != null && !big ? ` · ${a.score}` : ""}</span>`;
  const c = AN_CLS[a.decision] || "unk";
  return `<span class="an-badge ${c}${big ? " big" : ""}">${shIcon(AN_ICON[a.decision] || "help")}<span>${esc(a.decision)}</span>${a.score != null && !big ? ` · ${a.score}` : ""}</span>`;
}
const AN_HEAD = { "Investir": "Les points forts l'emportent nettement.", "Attendre": "Le dossier est correct, mais ce n'est pas le bon moment.", "Ne pas investir": "Trop de points faibles pour investir.", "Pas assez de données": "Pas assez de données fiables pour se prononcer." };
function anReason(a) {
  const s = String(a.headline || "").replace(/^(Oui, c'est une pépite|Oui|Non|Pas maintenant)\s*[.:]\s*/i, "").trim(), head = s && s[0].toUpperCase() + s.slice(1);
  if (!I18N_D) return head;
  if (a.points) return `${tr(a.points.label)}: ${a.points.items.map(tr).join(" · ")}`;     // énumération : chaque constat dans la langue choisie
  return trAll(head) || tr(AN_HEAD[a.decision] || "");
}
function anRing(score, size = 64) {
  const r = size / 2 - 5, c = 2 * Math.PI * r, col = anCol(score);
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" class="an-ring" role="img" aria-label="Conviction ${score} sur 100">
    <circle cx="${size / 2}" cy="${size / 2}" r="${r}" class="an-ring-bg"/>
    <circle cx="${size / 2}" cy="${size / 2}" r="${r}" stroke="${col}" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - (score || 0) / 100)}" class="an-ring-fg" transform="rotate(-90 ${size / 2} ${size / 2})"/>
    <text x="50%" y="50%" dy=".35em" text-anchor="middle">${score ?? "—"}</text></svg>`;
}
function anPillar(p, open) {
  const s = p.score, col = anCol(s);
  const lines = p.lines.map((l) => { const [ic, cls] = AN_LINE[l.s] || AN_LINE[0]; return `<li><span class="${cls}">${ic}</span>${esc(l.text)}</li>`; }).join("");
  return `<details class="an-pil"${open ? " open" : ""}><summary><span>${esc(p.name)}</span><b style="color:${col}">${s == null ? "n.d." : `${s}/100`}</b>
      <span class="an-bar"><i style="width:${s || 0}%;background:${col}"></i></span></summary>
    <ul class="an-lines">${lines || `<li class="muted">Aucune donnée</li>`}</ul></details>`;
}

/* ---------- recherche ---------- */
function anSearch() {
  return `<div class="an-search"><input id="an_q" type="search" placeholder="Une action ou un ETF : Apple, LVMH, MC.PA…" autocomplete="off" aria-label="Chercher une action">
    <ul class="an-sugg" id="an_sugg" hidden></ul></div>`;
}
function anWireSearch(app) {
  const q = $("#an_q", app), box = $("#an_sugg", app);
  let t = 0, seq = 0;
  q.addEventListener("input", () => {
    clearTimeout(t);
    const v = q.value.trim();
    if (v.length < 2) { box.hidden = true; return; }
    t = setTimeout(async () => {
      const my = ++seq;
      let r = [];
      try { r = await api(`/sources/search?q=${encodeURIComponent(v)}`); } catch (e) { box.innerHTML = `<li class="muted small">${esc(e.message)}</li>`; box.hidden = false; return; }
      if (my !== seq) return;
      box.innerHTML = r.length ? r.map((x) => `<li><a href="#/analyse/${encodeURIComponent(x.symbol)}">${lgIcon("stock", x.symbol, x.name)}<span class="an-sn">${esc(x.name)}</span><small>${esc(x.symbol)} · ${esc(x.exchange || x.type || "")}</small></a></li>`).join("")
        : `<li class="muted small">Aucun résultat.</li>`;
      box.hidden = false;
    }, 250);
  });
  q.addEventListener("keydown", (e) => { if (e.key === "Enter") { const a = box.querySelector("a"); if (a) location.hash = a.getAttribute("href"); else if (q.value.trim()) location.hash = `#/analyse/${encodeURIComponent(q.value.trim().toUpperCase())}`; } });
  document.addEventListener("click", (e) => { if (!e.target.closest(".an-search")) box.hidden = true; }, { once: true });
}

/* ---------- page d'accueil de l'analyse : recherche, liste de suivi, comparaison ---------- */
function anTile(x) {
  const ch = x.change_pct, a = x.avis;
  return `<a class="an-tile" href="#/analyse/${encodeURIComponent(x.ticker)}" data-pub>
    <div class="an-tile-h">${lgIcon("stock", x.ticker, x.name)}<div><b>${esc(x.name)}</b><small>${esc(x.ticker)}</small></div></div>
    <div class="an-tile-p"><b${lvAt(x.ticker, "px", x.price, x.currency)}>${anPx(x.price, x.currency)}</b><span class="${ch >= 0 ? "pos" : "neg"}"${lvAt(x.ticker, "day", x.price)}>${anPct(ch, 2)}</span></div>
    ${x.spark && x.spark.length > 2 ? anSpark(x.spark) : ""}
    <div class="an-tile-a">${a ? anBadge(a) : `<span class="muted small">Avis en préparation</span>`}</div></a>`;
}
function anSpark(v, up = v[v.length - 1] >= v[0]) {                    // couleur : sens de la courbe affichée
  const lo = Math.min(...v), hi = Math.max(...v), W = 120, H = 30;
  const d = v.map((p, i) => `${i ? "L" : "M"}${(i / (v.length - 1) * W).toFixed(1)},${(H - 2 - (p - lo) / (hi - lo || 1) * (H - 4)).toFixed(1)}`).join("");
  return `<svg class="an-spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path d="${d}" stroke="var(--${up ? "good" : "bad"})"/></svg>`;
}

async function anHome(app) {
  app.innerHTML = `${anSearch()}
    <div class="dash" id="ou_grid">
      <section class="card" data-k="an-lignes" data-w="12" id="an_mine" hidden><div class="card-h"><h2>Mes titres</h2></div><div id="bo_mine"></div></section>
      <section class="card" data-k="an-suivi" data-w="12" data-h="2"><div class="card-h"><h2>Liste de suivi</h2></div><div id="an_list"><p class="loading small">Chargement…</p></div></section>
      <section class="card" data-k="an-etf" data-w="12" data-h="5"><div class="card-h"><h2>Face à un ETF Monde</h2></div><div id="an_cmp"><p class="loading small">Chargement…</p></div></section>
    </div>`;
  anWireSearch(app);
  boMine($("#an_mine"));
  anList($("#an_list"));
  anCompare($("#an_cmp"));
}
async function anList(el) {
  let L;
  try { L = await api("/suivi"); } catch (e) { el.innerHTML = `<div class="cd-empty"><p>${esc(e.message)}</p></div>`; return; }
  el.innerHTML = L.length ? `<div class="an-tiles">${L.map(anTile).join("")}</div>`
    : `<div class="cd-empty"><p>Cherche une action ci-dessus, puis « Suivre » : elle apparaîtra ici avec son cours et l'avis de Finanza, tenu à jour.</p></div>`;
}

/* ---------- comparaison : tes placements face à un ETF MSCI World ---------- */
async function anCompare(el, data) {
  let c = data;
  if (!c) { try { c = await api("/comparaison"); } catch (e) { el.innerHTML = `<div class="cd-empty"><p>${esc(e.message)}</p></div>`; return; } }
  if (!c.accounts.length) {
    el.innerHTML = `<div class="cd-empty"><p>Ajoute un compte de placement (PEA, compte-titres, assurance vie…) pour le comparer à un ETF Monde.</p>
      <a class="btn secondary small" href="#/reglages/comptes">Ajouter un compte</a></div>`;
    return;
  }
  const better = c.ready && c.diff != null ? c.diff >= 0 : null;
  el.innerHTML = `${c.ready ? `<div class="an-cmp-k">
      <div><small>Tes placements</small><b class="cd-big">${cdMoney(c.value, { dec: 0 })}</b><span class="${c.xirr >= 0 ? "pos" : "neg"} small">${c.xirr != null ? `${anPct(c.xirr)} par an` : anPct(c.gain_pct)}</span></div>
      <div><small>Le même argent en ETF Monde</small><b class="cd-big">${cdMoney(c.bench_value, { dec: 0 })}</b><span class="${c.bench_xirr >= 0 ? "pos" : "neg"} small">${c.bench_xirr != null ? `${anPct(c.bench_xirr)} par an` : anPct(c.bench_gain_pct)}</span></div>
      <div><small>Écart</small><b class="cd-big ${better ? "pos" : "neg"}">${c.diff >= 0 ? "+" : ""}${cdMoney(c.diff, { dec: 0 })}</b><span class="muted small">${better ? "tu fais mieux que l'indice" : "l'indice aurait fait mieux"}</span></div>
    </div><div class="an-cmp-chart" id="an_cmp_chart"></div>
    <p class="muted small">Chaque versement noté achète l'ETF MSCI World (IWDA) le même jour. Versé : ${cdMoney(c.invested, { dec: 0 })} depuis le ${new Date(c.first).toLocaleDateString("fr-FR")}.</p>`
    : `<p class="muted small">Note la date et le montant de tes versements sur un compte : Finanza calcule ce que le même argent aurait donné dans un ETF Monde, aux mêmes dates.</p>`}
    <details class="an-flows"${c.ready ? "" : " open"}><summary>Versements notés</summary>
    ${c.accounts.map((a) => `<div class="an-acc" data-id="${esc(a.id)}"><div class="an-acc-h"><b>${esc(a.name)}</b><span class="muted small">${esc(a.type_label || "")} · ${cdMoney(a.balance, { dec: 0 })}</span></div>
      ${a.flows.length ? `<ul class="an-fl">${a.flows.map((f, i) => `<li><span>${new Date(f.date).toLocaleDateString("fr-FR")}</span><b class="${f.amount < 0 ? "neg" : ""}">${cdMoney(f.amount, { dec: 0 })}</b><button class="icon-btn sm" data-del="${i}" title="Retirer" aria-label="Retirer ce versement">${shIcon("trash")}</button></li>`).join("")}</ul>` : ""}
      <form class="an-fl-add"><input type="date" name="date" required max="${new Date().toISOString().slice(0, 10)}" aria-label="Date du versement">
        <input name="amount" inputmode="decimal" placeholder="Montant (− pour un retrait)" required aria-label="Montant"><button class="btn secondary small">Ajouter</button></form></div>`).join("")}
    </details>`;
  if (c.ready && c.series && c.series.length > 1) {
    fzChart($("#an_cmp_chart", el), { key: "an-cmp", money: true, candles: false,
      height: 180, fmt: (v) => cdMoney(v, { dec: 0 }),
      points: c.series.filter((p) => p.bench != null).map((p) => ({ t: `${p.date}T12:00:00`, c: p.bench })), color: "accent" });
  }
  el.querySelectorAll(".an-acc").forEach((box) => {
    const id = box.dataset.id;
    box.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      try { anCompare(el, await api(`/versements/${encodeURIComponent(id)}`, { method: "POST", body: JSON.stringify({ date: f.get("date"), amount: f.get("amount") }) })); toast("Versement noté."); }
      catch (err) { toast(err.message); }
    });
    box.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
      try { anCompare(el, await api(`/versements/${encodeURIComponent(id)}/${b.dataset.del}`, { method: "DELETE" })); } catch (err) { toast(err.message); }
    }));
  });
}

/* ---------- fiche d'une action ---------- */
async function anStock(app, ticker) {
  document.title = `${ticker} · Finanza`;
  app.innerHTML = `${anSearch()}<section class="card an-hd" id="an_hd"><p class="loading">${esc(ticker)}…</p></section>
    <div class="dash" id="an_grid">
      <section class="card" data-k="an-ligne" data-w="12" id="an_line" hidden></section>
      <section class="card an-hero" data-k="an-avis" data-w="8" data-h="6" id="an_avis"><p class="loading">Analyse de ${esc(ticker)} : comptes, cours sur 5 ans, analystes…</p></section>
      <section class="card" data-k="an-chiffres" data-w="4" data-h="6"><div class="card-h"><h2>Chiffres clés</h2></div><div id="an_figs"><p class="loading small">Chargement…</p></div></section>
      <section class="card" data-k="an-cours" data-w="8" data-h="5" data-pub><div class="card-h"><h2>Cours</h2><span class="spacer"></span>
        <div class="seg" role="group" aria-label="Période">${AN_RANGES.map(([k, l]) => `<button type="button" data-rng="${k}" aria-pressed="${k === anRng()}">${l}</button>`).join("")}</div></div>
        <div class="an-chart" id="an_chart"></div><div id="an_day"></div></section>
      <section class="card" data-k="an-consensus" data-w="4" data-h="5"><div class="card-h"><h2>Analystes</h2></div><div id="an_cons"><p class="loading small">Chargement…</p></div></section>
      <section class="card" data-k="an-achat" data-w="6" id="an_buy" hidden></section>
      <section class="card" data-k="an-actus" data-w="6" id="an_news" data-pub hidden></section>
    </div>`;
  anWireSearch(app);
  const here = () => app.isConnected && [ticker, encodeURIComponent(ticker)].some((t) => location.hash.startsWith(`#/analyse/${t}`));
  let a = null;
  const day = api(`/cours/${encodeURIComponent(ticker)}?range=1j`).then((c) => {             // le cours arrive tout de suite, l'analyse complète un peu après
    if (c.day) LV.day[ticker] = c.day;
    if (c.day && !a && here()) { document.title = `${c.day.name} · Finanza`; anHeader({ ticker, name: c.day.name, price: c.day.price, change_pct: c.day.change_pct, currency: c.currency }); }
    return c;
  });
  anChart(ticker, day);
  anLine($("#an_line"), ticker);
  app.querySelectorAll("[data-rng]").forEach((b) => b.addEventListener("click", () => {
    state.anRng = b.dataset.rng;
    app.querySelectorAll("[data-rng]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    anChart(ticker);
  }));
  try { a = await api(`/avis/${encodeURIComponent(ticker)}`); await day.catch(() => {}); }
  catch (e) {
    if (!app.isConnected) return;
    $("#an_hd").innerHTML = `<div class="an-hd-in"><h1>${esc(ticker)}</h1></div>`;
    $("#an_avis").innerHTML = `<div class="cd-empty"><p>${esc(e.message)}</p>${/désactivée/.test(e.message) ? `<a class="btn secondary small" href="#/reglages/sources">Activer Yahoo Finance</a>` : ""}</div>`;
    $("#an_figs").innerHTML = $("#an_cons").innerHTML = `<p class="muted small">Indisponible.</p>`;
    return;
  }
  if (!here()) return;
  document.title = `${a.name} · Finanza`;
  anHeader(a);
  anVerdict(a);
  anFigures(a);
  anConsensus(a);
  if (a.quote_type !== "INDEX") { $("#an_buy").hidden = false; ouBuy($("#an_buy"), a); }
  ouGrid(app);
  const news = await api(`/veille?ticker=${encodeURIComponent(ticker)}`).then((r) => r.items).catch(() => []), box = $("#an_news");
  if (!here() || !box || !news.length) return;
  box.hidden = false;
  box.innerHTML = `<div class="card-h"><h2>Actualités</h2></div>${ouNewsTop(news, 4)}`;
  box.querySelectorAll("details").forEach((x) => x.addEventListener("toggle", () => ouGrid(app)));
  ouGrid(app);
}
/* Ma ligne : position, seuil de sortie et conseil. Absente si le titre n'est pas détenu */
const AN_ACT = { vendre: ["Vendre", "bad"], alleger: ["Alléger", "mid"], garder: ["Garder", "good"] };
const AN_WHY = {
  seuil: () => "Le cours est passé sous ton seuil de sortie.",
  qualite: () => "Les comptes de l'entreprise sont devenus fragiles.",
  nouvelle: (x) => `Nouvelle grave : ${x.news}`,
  poids: (x) => `Cette ligne pèse ${anNum(x.weight, 0)} % de tes placements. Au-delà de 25 %, un seul titre pèse lourd.`,
};
async function anLine(el, ticker, data) {
  const x = data || await api(`/titres/${encodeURIComponent(ticker)}`).catch(() => ({}));
  if (!el.isConnected || !x.ticker) return;
  const [act, cls] = AN_ACT[x.action] || [], cur = x.currency, s = x.sale, open = !!el.querySelector("details[open]");
  el.hidden = false;
  el.innerHTML = `<div class="card-h"><h2>Ma ligne</h2><span class="muted small">${esc(x.accounts.join(", "))}</span><span class="spacer"></span>${act ? `<span class="pill cy-${cls}">${act}</span>` : ""}</div>
    ${x.why ? `<p class="an-do">${esc(AN_WHY[x.why](x))}${s ? ` <span>${x.sell < 2 ? `Vendre ${cyQty(x.sell)} action, soit environ ${cdMoney(s.amount)}.` : `Vendre ${cyQty(x.sell)} actions, soit environ ${cdMoney(s.amount)}.`}</span>${s.tax == null ? "" : ` <span>Impôt estimé : ${cdMoney(s.tax)}.</span>`}` : ""}</p>` : ""}
    <div class="dm-facts">${ouFact("Valeur", `<span${lvAt(x.ticker, "sum", x.price, x.value)}>${cdMoney(x.value)}</span>`)}
      ${ouFact("Plus-value", x.gain == null ? "—" : `${cdMoney(x.gain, { sign: true })}<small> ${anPct(x.gain_pct)}</small>`, x.gain == null ? "" : cyCls(x.gain))}
      ${ouFact("Quantité", cyQty(x.qty))}${ouFact("Prix moyen", x.pru == null ? "—" : anPx(x.pru, cur))}${ouFact("Part de tes placements", x.weight == null ? "—" : `${anNum(x.weight, 0)} %`)}
      ${x.share ? ouFact("Seuil de sortie", x.stop == null ? "—" : `${anPx(x.stop, cur)}${x.price ? `<small> ${anPct((x.stop / x.price - 1) * 100, 0)}</small>` : ""}`) : ""}</div>
    ${x.share ? `<details class="more" ${open ? "open" : ""}><summary>Date d'achat et seuil</summary><form class="cd-form cy-f" autocomplete="off"><label>Acheté le<input name="d" type="date" max="${cdToday()}" value="${esc(x.since || "")}"></label>
        <label>Seuil choisi (${esc(cur || "")})<input name="s" inputmode="decimal" value="${x.mine ?? ""}" placeholder="Calculé"></label><button class="btn secondary" type="submit">Enregistrer</button></form>
      <p class="muted small">Le seuil part du prix moyen et monte avec le cours, d'après l'amplitude habituelle du titre.</p></details>` : ""}`;
  const f = el.querySelector("form");
  if (f) {
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await anLine(el, ticker, await send(`/titres/${encodeURIComponent(ticker)}`, "PUT", { since: ouV(f, "d"), stop: ouV(f, "s") })); toast("Seuil recalculé."); } catch (err) { toast(err.message); }
    });
    el.querySelector("details").addEventListener("toggle", () => ouGrid($("#app")));
  }
  ouGrid($("#app"));
}
/* Yahoo donne le secteur et le pays en anglais */
const AN_SECTOR = { Technology: "Technologie", "Financial Services": "Finance", Healthcare: "Santé", "Consumer Cyclical": "Consommation cyclique", "Consumer Defensive": "Consommation de base", Industrials: "Industrie",
  Energy: "Énergie", Utilities: "Services publics", "Basic Materials": "Matériaux", "Real Estate": "Immobilier", "Communication Services": "Communication" };
const AN_LAND = { "United States": "US", "United Kingdom": "GB", France: "FR", Germany: "DE", Netherlands: "NL", Switzerland: "CH", Spain: "ES", Italy: "IT", Belgium: "BE", Ireland: "IE", Luxembourg: "LU", Denmark: "DK", Sweden: "SE",
  Norway: "NO", Finland: "FI", Austria: "AT", Portugal: "PT", Poland: "PL", Greece: "GR", Canada: "CA", Mexico: "MX", Brazil: "BR", Argentina: "AR", Uruguay: "UY", Japan: "JP", China: "CN", Taiwan: "TW", "South Korea": "KR", India: "IN",
  "Hong Kong": "HK", Singapore: "SG", Israel: "IL", Australia: "AU", Bermuda: "BM", "Cayman Islands": "KY" };
function anHeader(a) {
  const d = LV.day[a.ticker], px = d ? d.price : a.price, ch = d ? d.change_pct : a.change_pct;
  $("#an_hd").innerHTML = `<div class="an-hd-in" data-pub>
    <div class="an-hd-id">${lgIcon("stock", a.ticker, a.name)}<div><h1>${esc(a.name)}</h1>
      <span class="muted small">${esc(a.ticker)}${a.sector ? ` · ${esc(AN_SECTOR[a.sector] || a.sector)}` : ""}${a.country ? ` · ${esc(AN_LAND[a.country] ? exLand(AN_LAND[a.country]) : a.country)}` : ""}</span></div></div>
    <div class="an-hd-q"><div class="an-hd-px"><b class="an-price"${lvAt(a.ticker, "px", px, a.currency)}>${anPx(px, a.currency)}</b><span class="an-chg ${ch >= 0 ? "pos" : "neg"}"${lvAt(a.ticker, "day", px)}>${anPct(ch, 2)}</span></div>
      <div class="lv-s" data-lvs="${esc(a.ticker)}"></div></div>
    ${a.followed == null ? "" : `<div class="an-hd-btn"><button class="btn ${a.followed ? "secondary" : ""} small" id="an_follow" aria-pressed="${a.followed}">${a.followed ? `${shIcon("check")} Suivie` : `${shIcon("plus")} Suivre`}</button>
      <button class="icon-btn" id="an_ref" title="Actualiser l'analyse" aria-label="Actualiser l'analyse">${shIcon("sync")}</button></div>`}</div>`;
  lvSay($("#an_hd [data-lvs]"));
  lvSoon();
  if (a.followed == null) return;
  $("#an_follow").addEventListener("click", async () => {
    try {
      if (a.followed) { await api(`/suivi/${encodeURIComponent(a.ticker)}`, { method: "DELETE" }); a.followed = false; toast("Retirée de ta liste de suivi."); }
      else { await api(`/suivi/${encodeURIComponent(a.ticker)}`, { method: "PUT", body: JSON.stringify({ name: a.name }) }); a.followed = true; toast("Ajoutée à ta liste de suivi."); }
      anHeader(a);
    } catch (e) { toast(e.message); }
  });
  $("#an_ref").addEventListener("click", async (e) => {
    e.currentTarget.classList.add("spin");
    try { const n = await api(`/avis/${encodeURIComponent(a.ticker)}?refresh=true`); anHeader(n); anVerdict(n); anFigures(n); anConsensus(n); toast("Analyse à jour."); }
    catch (err) { toast(err.message); e.currentTarget?.classList.remove("spin"); }
  });
}
function anVerdict(a) {
  const c = a.pepite ? "good" : AN_CLS[a.decision] || "unk", t = a.thesis || {};
  const open = window.innerWidth >= 900;
  const li = (arr, cls = "") => (arr || []).map((x) => `<li${cls ? ` class="${cls}"` : ""}>${esc(x)}</li>`).join("");
  const el = $("#an_avis");
  el.className = `card an-hero ${c}`;
  el.innerHTML = `<div class="an-top"><div><div class="card-h" style="margin:0"><h2>Avis de Finanza</h2></div>
      <div class="an-verdict">${anBadge(a, true)}${a.potentiel != null ? `<span class="chip">Potentiel ${a.potentiel}/100</span>` : ""}</div></div>
      ${a.score != null ? `<div class="an-ringw">${anRing(a.score)}<small>conviction</small></div>` : ""}</div>
    <p class="an-head" translate="no">${esc(anReason(a))}</p>
    ${a.pillars.length ? `<div class="an-pils">${a.pillars.map((p) => anPillar(p, open)).join("")}</div>` : ""}
    <details class="an-why"><summary>Pourquoi, risques et ce qui ferait changer d'avis</summary>
      ${t.pourquoi && t.pourquoi.length ? `<p class="small"><b>Pourquoi</b></p><ul class="an-ul">${li(t.pourquoi)}</ul>` : ""}
      ${t.risques && t.risques.length ? `<p class="small"><b>Risques</b></p><ul class="an-ul">${li(t.risques, "neg")}</ul>` : ""}
      ${a.change_mind && a.change_mind.length ? `<p class="small"><b>L'avis change si</b></p><ul class="an-ul">${li(a.change_mind)}</ul>` : ""}
    </details>
    <p class="muted small an-src">Yahoo Finance · ${new Date(a.computed_at).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })} · horizon ${esc(a.horizon || "3 à 5 ans")}. Un avis, pas une garantie : c'est toi qui décides.</p>`;
}
function anFigures(a) {
  const f = a.figures || {}, fc = a.financial_currency, ev = (a.events || {}).next;
  const row = (k, v, cls = "") => `<div class="an-f"><span>${k}</span><b class="${cls}">${v}</b></div>`;
  if (a.quote_type && a.quote_type !== "EQUITY") {
    const crypto = a.quote_type === "CRYPTOCURRENCY";
    $("#an_figs").innerHTML = `<div class="an-figs" data-pub>
      ${row("Type", crypto ? "Crypto" : a.quote_type === "ETF" ? "ETF" : a.quote_type === "INDEX" ? "Indice" : "Fonds")}
      ${crypto ? "" : row("Frais annuels", f.fees_pct != null ? `${anNum(f.fees_pct, 2)} %` : "—", f.fees_pct > 1 ? "neg" : "")}
      ${row(`Rendement par an${f.cagr_years ? ` (${f.cagr_years} an${f.cagr_years > 1 ? "s" : ""})` : ""}`, anPct(f.cagr_pct), f.cagr_pct >= 0 ? "pos" : "neg")}
      ${row("Variations par an", f.volatility_pct != null ? `${anNum(f.volatility_pct, 0)} %` : "—")}
      ${row("Pire chute", f.drawdown_pct != null ? `${anNum(f.drawdown_pct, 0)} %` : "—", "neg")}
      ${row("Sur 1 an", `${anPx(f.low_52w, a.currency)} – ${anPx(f.high_52w, a.currency)}`)}
    </div>`;
    return;
  }
  $("#an_figs").innerHTML = `<div class="an-figs" data-pub>
    ${row("Capitalisation", anBig(a.market_cap, fc))}
    ${row("Chiffre d'affaires", anBig(f.revenue, fc))}
    ${row("Bénéfice net", anBig(f.net_income, fc), f.net_income < 0 ? "neg" : "")}
    ${row("Marge d'exploitation", anPct(f.operating_margin_pct, 1, false))}
    ${row("PER", f.pe ? anNum(f.pe, 1) : "—")}
    ${row("PER attendu", f.forward_pe ? anNum(f.forward_pe, 1) : "—")}
    ${row("Croissance attendue", anPct(f.growth_next_pct), f.growth_next_pct >= 0 ? "pos" : f.growth_next_pct < 0 ? "neg" : "")}
    ${row("Qualité", f.quality ? esc(f.quality) : "—")}
    ${row("Sur 1 an", `${anPx(f.low_52w, a.currency)} – ${anPx(f.high_52w, a.currency)}`)}
    ${row("Dividende par an", f.dividend ? `${anPx(f.dividend, a.currency)} <small>${anPct(f.dividend_pct, 1, false)}</small>` : "Aucun")}
    ${f.dividend && f.ex_dividend ? row(f.ex_dividend < cdToday() ? "Dernier détachement" : "Prochain détachement", anDate(f.ex_dividend)) : ""}
    ${row("Prochains résultats", ev && ev.date ? `${new Date(ev.date).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })}${ev.days != null ? ` · ${ev.days} j` : ""}` : "—")}
  </div>`;
}
function anConsensus(a) {
  const c = a.consensus || {}, b = c.bank_actions_30d;
  if (c.bull_share == null && c.target_upside_pct == null && c.rev_up_30d == null) {
    $("#an_cons").innerHTML = `<p class="muted small">${a.quote_type && a.quote_type !== "EQUITY" ? "Les analystes suivent les sociétés, pas les fonds ni les cryptos : l'avis s'appuie ici sur les performances, les frais et le risque." : "Pas d'avis d'analystes pour cette valeur."}</p>`;
    return;
  }
  const bull = c.bull_share != null ? Math.round(c.bull_share * 100) : null;
  $("#an_cons").innerHTML = `<div data-pub>
    ${bull != null ? `<div class="an-bull"><div class="an-bull-h"><span>Conseillent d'acheter</span><b>${bull} %</b></div>
      <span class="an-bar"><i style="width:${bull}%;background:${anCol(bull)}"></i></span>
      <span class="muted small">${c.analysts ? `${Math.round(c.analysts)} analystes` : ""}${c.bull_share_chg ? ` · ${c.bull_share_chg > 0 ? "+" : ""}${Math.round(c.bull_share_chg * 100)} pts en un mois` : ""}</span></div>` : ""}
    <div class="an-figs">
      <div class="an-f"><span>Objectif moyen</span><b class="${c.target_upside_pct >= 0 ? "pos" : "neg"}">${anPct(c.target_upside_pct, 0)}</b></div>
      <div class="an-f"><span>Prévisions relevées / baissées (30 j)</span><b>${c.rev_up_30d ?? "—"} / ${c.rev_down_30d ?? "—"}</b></div>
      <div class="an-f"><span>Bénéfice attendu l'an prochain (3 mois)</span><b class="${c.eps_chg_90d_1y >= 0 ? "pos" : "neg"}">${anPct(c.eps_chg_90d_1y)}</b></div>
      <div class="an-f"><span>Surprise aux derniers résultats</span><b class="${c.surprise_avg_pct >= 0 ? "pos" : "neg"}">${anPct(c.surprise_avg_pct)}</b></div>
      ${b ? `<div class="an-f"><span>Banques (30 j)</span><b>${b.upgrades + b.target_raises} ↑ · ${b.downgrades + b.target_cuts} ↓</b></div>` : ""}
    </div></div>`;
}
const anDate = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
async function anChart(ticker, day) {
  const box = $("#an_chart"), facts = $("#an_day");
  if (!box) return;
  const rng = anRng();
  try {
    const c = await (day && rng === "1j" ? day : api(`/cours/${encodeURIComponent(ticker)}?range=${rng}`)), d = c.day;
    if (!box.isConnected || rng !== anRng()) return;                        // période changée entre-temps
    if (d) LV.day[ticker] = d;
    facts.innerHTML = d ? `<div class="dm-facts">${ouFact("Ouverture", anPx(d.open, c.currency))}${ouFact("Plus haut", anPx(d.high, c.currency))}${ouFact("Plus bas", anPx(d.low, c.currency))}${ouFact("Clôture précédente", anPx(d.prev, c.currency))}</div>` : "";
    if (!c.points.length) { box.innerHTML = `<p class="muted small">Pas de cours.</p>`; ouGrid($("#app")); return; }
    lvChart(box, ticker, { key: `an-${ticker}-${c.range}`, height: 260, fmt: (v) => anPx(v, c.currency), ref: d ? d.prev : null,
      points: c.points.map((p) => ({ t: p.t, o: p.o, h: p.h, l: p.l, c: p.c })) },
    { span: { "1j": 300000, "5j": 1800000 }[rng] || 0, daily: ["1m", "6m", "1a"].includes(rng), redo: () => anChart(ticker) });
    ouGrid($("#app"));
  } catch (e) { box.innerHTML = `<p class="muted small">${esc(e.message)}</p>`; }
}

const AN_TABS = [["suivi", "Suivi"], ["idees", "Idées"], ["plan", "Plan d'achat"], ["marches", "Marchés"]];
async function anRender(app, r) {
  clearTimeout(BO.t);
  ouTitle("Analyse");
  const t = decodeURIComponent(r.tab || "") || "suivi";
  if (!AN_TABS.some(([k]) => k === t)) return anStock(app, t.toUpperCase());
  await cdProfile();
  app.innerHTML = `<div class="topline"><h1>Analyse</h1></div><nav class="seg" role="tablist">${AN_TABS.map(([k, l]) => `<a href="#/analyse/${k}" role="tab" aria-selected="${k === t}">${l}</a>`).join("")}</nav>
    <div id="an_pane"><p class="loading">Chargement…</p></div>`;
  const pane = $("#an_pane");
  try { await { suivi: anHome, idees: boIdeas, plan: boPlan, marches: boMarkets }[t](pane); }
  catch (e) { if (!pane.isConnected) return; pane.innerHTML = `<section class="card" id="ou_e"></section>`; ouErr($("#ou_e"), e); }
}

/* ---------- cartes de tableau de bord ---------- */
CD_CATALOG.suivi = { title: "Liste de suivi", desc: "Les actions que tu suis, leur cours et l'avis de Finanza.", icon: "search", w: 6 };
CD_ORDER.push("suivi");
CD_DRAW.suivi = async (b) => anList(b);
CD_CATALOG["etf-monde"] = { title: "Face à un ETF Monde", desc: "Tes placements comparés au même argent investi dans un ETF MSCI World.", icon: "globe", w: 6 };
CD_ORDER.push("etf-monde");
CD_DRAW["etf-monde"] = async (b) => anCompare(b);

TOOLS.analyse = { title: "Analyse", icon: "search", render: anRender };
