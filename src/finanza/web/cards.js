/* Finanza : cartes des pages et comptes.
   - catalogue des cartes (CD_CATALOG) : chaque page affiche les cartes que l'utilisateur y a ajoutées ;
   - place et taille : la grille fzgrid (mode Disposition) ;
   - Réglages › Comptes : comptes saisis à la main et historique de leurs soldes.
   Préfixe cd / CD_. Utilise $, esc, api, send, toast, shIcon, state. */

const TOOLS = {};   /* écrans « outils » (Budget, Objectifs, Projection) : { id: { title, icon, render(app, route) } } */

const CD_CATALOG = {
  patrimoine: { title: "Patrimoine net", desc: "Le total de tes comptes, dettes déduites, et sa variation sur 30 jours.", icon: "wallet", w: 4 },
  repartition: { title: "Répartition", desc: "Liquidités, épargne, placements, biens : la part de chacun.", icon: "pie", w: 4 },
  evolution: { title: "Évolution du patrimoine", desc: "La courbe de ton patrimoine net à chaque solde noté.", icon: "trend", w: 8 },
  comptes: { title: "Comptes", desc: "Tous tes comptes et leur dernier solde.", icon: "list", w: 6 },
  "a-jour": { title: "Soldes à mettre à jour", desc: "Les comptes dont le solde date de plus d'un mois, à corriger en un clic.", icon: "sync", w: 6 },
};
const CD_ORDER = ["patrimoine", "repartition", "evolution", "comptes", "a-jour"];
const CD = { types: null };

/* ---------- montants ---------- */
function cdBase() { return (state.profile && state.profile.currency) || "EUR"; }
/* Affichage dans une autre devise (bouton € / $ en haut) : les montants sont convertis au cours BCE du jour */
const CD_VIEW = { cur: null, fx: 1 };
try { const v = JSON.parse(localStorage.getItem("fzView") || "null"); if (v && v.cur && v.fx > 0) Object.assign(CD_VIEW, v); } catch { /* rien */ }
/* Symbole de la monnaie des comptes : celle où les montants se saisissent */
const cdSym = () => new Intl.NumberFormat("fr-FR", { style: "currency", currency: cdBase(), currencyDisplay: "narrowSymbol" }).formatToParts(0).find((x) => x.type === "currency").value;
function cdCur() { return CD_VIEW.cur && CD_VIEW.cur !== cdBase() ? CD_VIEW.cur : cdBase(); }
const cdOther = () => (cdBase() === "USD" ? "EUR" : "USD");
const CD_SYM = { EUR: "€", USD: "$", GBP: "£", CHF: "CHF", JPY: "¥", CAD: "C$" };
const cdViewSym = () => CD_SYM[cdCur()] || cdCur();
function cdWireCur() {
  const b = document.getElementById("sh-cur");
  if (!b || b.dataset.w) return;
  b.dataset.w = "1";
  const label = () => {
    const to = cdCur() === cdBase() ? cdOther() : cdBase();
    b.textContent = cdViewSym();
    b.title = `Afficher en ${to === "USD" ? "dollars" : to === "EUR" ? "euros" : to}`;
    b.setAttribute("aria-label", b.title);
    b.setAttribute("aria-pressed", String(cdCur() !== cdBase()));
  };
  label();
  b.addEventListener("click", async () => {
    if (cdCur() !== cdBase()) { CD_VIEW.cur = null; CD_VIEW.fx = 1; }
    else {
      try {
        const d = await api("/data/devises");
        const r = d.rates && d.rates[cdOther()];
        if (!r) throw new Error("Cours indisponible.");
        CD_VIEW.cur = cdOther(); CD_VIEW.fx = r;
      } catch (e) { toast(`Conversion impossible : ${e.message}`); return; }
    }
    try { localStorage.setItem("fzView", JSON.stringify(CD_VIEW)); } catch { /* rien */ }
    label();
    render();
  });
}
/* Logo d'une action, d'un ETF ou d'une crypto (gardé sur ce PC) ; à défaut, son initiale sur une pastille colorée */
/* Crypto saisie à la main : reconnue à son nom */
const LG_COIN = { bitcoin: "bitcoin", btc: "bitcoin", ethereum: "ethereum", eth: "ethereum", solana: "solana", sol: "solana", bnb: "binancecoin", xrp: "ripple", cardano: "cardano", dogecoin: "dogecoin", litecoin: "litecoin" };
/* Matières premières : pas de marque, donc un dessin (lingots, goutte, flamme) */
const LG_BARS = '<path d="M8.6 6.5h6.8l1.5 4.6H7.1zM4.6 13h6l1.4 4.5H3.1zM13.4 13h6l1.5 4.5h-8.9z"/>', LG_DROP = '<path d="M12 3.8c3 3.7 5.4 6.8 5.4 10a5.4 5.4 0 0 1-10.8 0c0-3.2 2.4-6.3 5.4-10z"/>';
const LG_NUM = (n) => `<text x="12" y="${n.length > 2 ? 15.6 : 16.6}" text-anchor="middle" font-size="${n.length > 2 ? 10 : 13}" font-weight="700">${n}</text>`;   // indices connus par leur nombre
const LG_DRAW = { "^GSPC": ["#d0232f", "#ffffff", LG_NUM("500")], "^DJI": ["#1f6fb8", "#ffffff", LG_NUM("30")], "GC=F": ["#e2b13c", "#3b2a05", LG_BARS], "SI=F": ["#c3cad4", "#2c3440", LG_BARS], "PL=F": ["#d9dde3", "#39424e", LG_BARS], "HG=F": ["#c9794a", "#35180a", LG_BARS],
  "BZ=F": ["#3f4a5a", "#ffffff", LG_DROP], "CL=F": ["#3f4a5a", "#ffffff", LG_DROP], "NG=F": ["#4b8fd8", "#ffffff", '<path d="M12.4 3.6c.5 3.2 4.9 5 4.9 9.9a5.3 5.3 0 0 1-10.6 0c0-2.200 1.100-3.700 2.300-4.900.2 1.300.8 2 1.500 2.300-.2-2.800.3-5.300 1.900-7.300z"/>'] };
/* Logo blanc sur fond transparent : invisible sur la pastille blanche, il reçoit un fond sombre */
function lgOn(img) {
  img.classList.add("on");
  try {
    const n = 16, c = document.createElement("canvas"); c.width = c.height = n;
    const x = c.getContext("2d", { willReadFrequently: true }); x.drawImage(img, 0, 0, n, n);
    const p = x.getImageData(0, 0, n, n).data;
    let seen = 0, pale = 0;
    for (let i = 0; i < p.length; i += 4) if (p[i + 3] > 60) { seen++; if (Math.min(p[i], p[i + 1], p[i + 2]) > 225) pale++; }
    if (seen && seen < n * n * 0.95 && pale > seen * 0.92) img.classList.add("dk");
  } catch { /* image illisible : elle garde la pastille blanche */ }
}
function lgIcon(kind, id, name, isin) {
  if (kind === "crypto" && !id) id = LG_COIN[String(name || "").trim().toLowerCase()];
  const dw = kind === "stock" && LG_DRAW[id];
  if (dw) return `<span class="lg lg-dw" style="background:${dw[0]};color:${dw[1]}" aria-hidden="true"><svg viewBox="0 0 24 24" fill="currentColor">${dw[2]}</svg></span>`;
  const t = String(name || id || "?").replace(/^[^A-Za-zÀ-ÿ0-9]+/, "");
  const hue = [...t].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  const ok = (x) => x && /^\^?[A-Za-z0-9.\-]+$/.test(x);
  const first = ok(id) ? `/api/logo/${kind}/${encodeURIComponent(id)}` : ok(isin) ? `/api/logo/isin/${encodeURIComponent(isin)}` : "";
  const alt = ok(id) && ok(isin) ? `/api/logo/isin/${encodeURIComponent(isin)}` : "";
  const img = first ? `<img src="${first}" alt="" loading="lazy" ${alt ? `data-alt="${alt}"` : ""} onload="lgOn(this)"
    onerror="if(this.dataset.alt){this.src=this.dataset.alt;this.removeAttribute('data-alt')}else this.remove()">` : "";
  return `<span class="lg" style="--lg-h:${hue}" aria-hidden="true"><b>${esc(t.slice(0, 1).toUpperCase())}</b>${img}</span>`;
}
/* Décimales d'un cours : assez pour que même une crypto à 0,0000066 € ne s'affiche jamais à zéro */
const cdPxDec = (v) => { const a = Math.abs(v || 0); return a >= 1000 ? 0 : !a || a >= 1 ? 2 : a >= 0.01 ? 4 : Math.min(12, 2 - Math.floor(Math.log10(a))); };
function cdMoney(v, opts = {}) {
  if (v == null || !Number.isFinite(+v)) return "—";
  let n = +v * (cdCur() !== cdBase() ? CD_VIEW.fx : 1);
  const dec = opts.dec ?? (Math.abs(n) >= 1000 ? 0 : 2);
  if (Math.abs(n) < 0.5 / 10 ** dec) n = 0;                            // arrondi à zéro : jamais « −0 € »
  try {
    return new Intl.NumberFormat("fr-FR", { style: "currency", currency: cdCur(), currencyDisplay: "narrowSymbol", minimumFractionDigits: dec, maximumFractionDigits: dec,
      signDisplay: opts.sign ? "exceptZero" : "auto" }).format(n).replace("-", "−");
  } catch { return `${n.toFixed(dec)} ${cdCur()}`; }
}
const cdDate = (d) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "");
const cdAge = (days) => (days == null ? "jamais noté" : days === 0 ? "aujourd'hui" : days === 1 ? "hier" : days < 31 ? `il y a ${days} jours`
  : days < 365 ? `il y a ${Math.round(days / 30)} mois` : "il y a plus d'un an");
const cdToday = () => new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
async function cdProfile() { if (!state.profile) state.profile = await api("/profile"); return state.profile; }
async function cdTypes() { if (!CD.types) CD.types = await api("/accounts/types"); return CD.types; }

/* ---------- page : ses cartes ---------- */
/* Ce que plusieurs cartes d'une page lisent en commun */
async function cdCtx(p, list) {
  const need = new Set(list.map((c) => c.type));
  DM.perf = DM.vs = null;
  const [w, accs] = await Promise.all([
    ["patrimoine", "repartition", "evolution", "vue"].some((t) => need.has(t)) ? api("/wealth") : null,
    [...need].some((t) => ["comptes", "a-jour", "a-venir"].includes(t) || t.startsWith("d-")) ? api("/accounts") : null,
  ]);
  return { w, accs, page: p };
}
function cdDraw(el, ctx, fail) {
  const b = el.querySelector(".cd-b");
  try { return Promise.resolve(CD_DRAW[el.dataset.type](b, ctx)).catch((e) => fail(b, e)); } catch (e) { fail(b, e); return null; }
}
/* Données changées pendant que la page est ouverte : chaque carte se redessine à sa place, sans vider la page */
async function cdLive(app, p) {
  const els = [...app.querySelectorAll("#pg_grid > .cd-card")], list = await api(`/cards/${encodeURIComponent(p.id)}`);
  const ids = (a) => a.sort().join();
  if (!list.length || ids(list.map((c) => c.id)) !== ids(els.map((e) => e.dataset.k))) return render();      // cartes ajoutées ou retirées ailleurs
  const ctx = await cdCtx(p, list);
  if (!app.isConnected) return;
  await Promise.all(els.map((el) => cdDraw(el, ctx, () => {})));
  fzgApply(app);
}
async function cdRenderPage(app, p) {
  await cdProfile();
  const list = await api(`/cards/${encodeURIComponent(p.id)}`);
  const top = app.querySelector(".topline");
  if (top && !top.querySelector("#cd_add")) {
    top.insertAdjacentHTML("beforeend", `<button class="btn secondary small" type="button" id="cd_add">${shIcon("plus")}<span>Ajouter une carte</span></button>`);
    top.querySelector("#cd_add").addEventListener("click", () => cdCatalog(p));
  }
  const grid = app.querySelector("#pg_grid"), empty = app.querySelector("#pg_empty");
  if (!list.length) {
    grid.innerHTML = "";
    empty.hidden = false;
    empty.innerHTML = `<p>Aucune carte sur cette page.</p><button class="btn" type="button" id="cd_add2">${shIcon("plus")}<span>Ajouter une carte</span></button>`;
    empty.querySelector("#cd_add2").addEventListener("click", () => cdCatalog(p));
    return;
  }
  empty.hidden = true;
  const ctx = await cdCtx(p, list);
  grid.innerHTML = list.map((c, i) => {
    const m = CD_CATALOG[c.type];
    return `<section class="card cd-card" data-k="${esc(c.id)}" data-w="${c.w || m.w}"${c.h ? ` data-h="${+c.h}"` : ""} data-o="${i}" data-type="${c.type}"${m.own ? " data-own" : ""}>
      <div class="card-h"><h2>${esc(m.title)}</h2>
        <button class="icon-btn cd-x" type="button" data-cd-rm="${esc(c.id)}" title="Retirer la carte" aria-label="Retirer la carte ${esc(m.title)}">${shIcon("close")}</button></div>
      <div class="cd-b"></div></section>`;
  }).join("");
  const draws = [...grid.querySelectorAll(".cd-card")].map((el) => cdDraw(el, ctx, (b, e) => { b.innerHTML = `<p class="empty">${esc(e.message)}</p>`; }));
  grid.querySelectorAll("[data-cd-rm]").forEach((b) => b.addEventListener("click", async () => {
    try { await api(`/cards/${encodeURIComponent(p.id)}/${encodeURIComponent(b.dataset.cdRm)}`, { method: "DELETE" }); render(); }
    catch (e) { toast(e.message); }
  }));
  if (typeof fzgApply === "function") fzgApply(app);
  await Promise.all(draws);
  if (typeof fzgApply === "function") fzgApply(app);
}

const cdNoAccount = (b, txt) => {
  b.innerHTML = `<div class="cd-empty"><p>${esc(txt)}</p><a class="btn secondary small" href="#/reglages/comptes">Ajouter un compte</a></div>`;
};

const CD_DRAW = {
  patrimoine(b, { w }) {
    if (!w.with_balance) return cdNoAccount(b, "Ajoute tes comptes et leur solde pour voir ton patrimoine.");
    const ch = w.change_30d;
    b.innerHTML = `<div class="cd-big">${cdMoney(w.total)}</div>
      <p class="cd-sub">${ch == null ? "Variation sur 30 jours : il faut un solde d'il y a plus d'un mois."
        : `<span class="${ch >= 0 ? "pos" : "neg"}">${cdMoney(ch, { sign: true })}</span> sur 30 jours`}</p>
      <div class="cd-kv"><span>Actifs<b>${cdMoney(w.assets)}</b></span><span>Dettes<b>${cdMoney(w.debts)}</b></span></div>`;
  },
  repartition(b, { w }) {
    const g = w.groups.filter((x) => x.id !== "dettes" && x.value > 0);
    if (!g.length) return cdNoAccount(b, "La répartition apparaît dès que tes comptes ont un solde.");
    const tot = g.reduce((s, x) => s + x.value, 0);
    b.innerHTML = `<div class="cd-stack" aria-hidden="true">${g.map((x, i) => `<i class="cd-g-${x.id}" style="width:${(x.value / tot) * 100}%"></i>`).join("")}</div>
      <ul class="cd-rep">${g.map((x, i) => `<li><span class="cd-sw cd-g-${x.id}"></span><span class="t">${esc(x.label)}</span>
        <span class="p">${Math.round((x.value / tot) * 100)} %</span><b>${cdMoney(x.value)}</b></li>`).join("")}</ul>`;
  },
  evolution(b, { w }) {
    if (w.series.length < 2) {
      return w.with_balance ? (b.innerHTML = `<div class="dm-soon">${DM_GHOST}<p class="muted small">La courbe apparaît dès que tu notes un deuxième solde, à une autre date.</p></div>`)
        : cdNoAccount(b, "Ajoute tes comptes et leur solde pour suivre ton patrimoine.");
    }
    b.innerHTML = `<div class="cd-chart"></div>`;
    fzChart(b.querySelector(".cd-chart"), { points: w.series.map((p) => ({ t: `${p.date}T12:00:00`, c: p.value })), key: "wealth",
      money: true, color: "accent", candles: false, height: 220, fmt: (v) => cdMoney(v, { dec: 0 }) });
  },
  comptes(b, { accs }) {
    if (!accs.length) return cdNoAccount(b, "Aucun compte pour l'instant.");
    b.innerHTML = `<ul class="list cd-acc">${accs.map((a) => `<li><span class="t">${esc(a.name)}<small>${esc(a.type_label)}${a.institution ? ` · ${esc(a.institution)}` : ""}${a.bank ? " · banque" : a.linked ? " · auto" : ""}</small></span>
        <span class="r"><b class="${a.group === "dettes" ? "neg" : ""}">${a.balance == null ? "—" : cdMoney(a.group === "dettes" ? -a.balance : a.balance)}</b>
        <small class="${a.stale ? "cd-old" : ""}">${a.date ? cdAge(a.age_days) : "aucun solde"}</small></span></li>`).join("")}</ul>
      <div class="actions"><a class="btn secondary small" href="#/reglages/comptes">Gérer les comptes</a></div>`;
  },
  "a-jour"(b, { accs }) {
    if (!accs.length) return cdNoAccount(b, "Aucun compte pour l'instant.");
    const old = accs.filter((a) => a.stale);
    if (!old.length) { b.innerHTML = `<div class="cd-empty cd-fine">${shIcon("check")}<p>Tous tes soldes datent de moins d'un mois.</p></div>`; return; }
    b.innerHTML = `<ul class="list cd-upd">${old.map((a) => `<li><span class="t">${esc(a.name)}<small>${a.date ? `${cdMoney(a.balance)} · ${cdAge(a.age_days)}` : "aucun solde"}</small></span>
      <form class="r cd-inl" data-acc="${esc(a.id)}"><input inputmode="decimal" placeholder="Solde du jour" aria-label="Solde du jour pour ${esc(a.name)}" required>
        <button class="btn small" type="submit">OK</button></form></li>`).join("")}</ul>`;
    b.querySelectorAll(".cd-inl").forEach((f) => f.addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await send(`/accounts/${encodeURIComponent(f.dataset.acc)}/balance`, "POST", { amount: f.querySelector("input").value, date: cdToday() }); toast("Solde enregistré."); render(); }
      catch (err) { toast(err.message); }
    }));
  },
};

/* ---------- catalogue ---------- */
async function cdCatalog(p) {
  const have = new Set((await api(`/cards/${encodeURIComponent(p.id)}`)).map((c) => c.type));
  const back = document.createElement("div");
  back.className = "gd-back";
  back.innerHTML = `<div class="cd-cat" role="dialog" aria-modal="true" aria-labelledby="cd_t">
    <header class="gd-head"><h2 id="cd_t">Ajouter une carte</h2>
      <button class="icon-btn" type="button" data-close aria-label="Fermer">${shIcon("close")}</button></header>
    <p class="muted small cd-cat-sub">Sur la page « ${esc(p.name)} ». Tu pourras la déplacer et la redimensionner avec Disposition.</p>
    <ul class="cd-cat-list">${CD_ORDER.map((t) => {
      const m = CD_CATALOG[t];
      return `<li><span class="gd-pi">${shIcon(m.icon)}</span><span class="gd-pt"><b>${esc(m.title)}</b><small>${esc(m.desc)}</small></span>
        ${have.has(t) ? `<span class="pill gd-ok">${shIcon("check")}Ajoutée</span>` : `<button class="btn small" type="button" data-add="${t}">Ajouter</button>`}</li>`;
    }).join("")}</ul></div>`;
  document.body.appendChild(back);
  document.documentElement.classList.add("gd-on");
  const close = () => { back.remove(); document.documentElement.classList.remove("gd-on"); };
  back.addEventListener("click", (e) => { if (e.target === back || e.target.closest("[data-close]")) close(); });
  back.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  back.querySelectorAll("[data-add]").forEach((b) => b.addEventListener("click", async () => {
    try { await send(`/cards/${encodeURIComponent(p.id)}`, "POST", { type: b.dataset.add }); close(); toast("Carte ajoutée."); render(); }
    catch (e) { toast(e.message); }
  }));
  (back.querySelector("[data-add]") || back.querySelector("[data-close]")).focus();
}

/* ---------- Réglages › Comptes ---------- */
function cdTypeSelect(id, cur, T) {
  const groups = Object.entries(T.groups);
  return `<select id="${id}">${groups.map(([g, gl]) => `<optgroup label="${esc(gl)}">${T.types.filter((t) => t.group === g)
    .map((t) => `<option value="${t.id}" ${t.id === cur ? "selected" : ""}>${esc(t.label)}</option>`).join("")}</optgroup>`).join("")}</select>`;
}
function cdAddForm(T, idp = "ac") {
  return `<form class="cd-form" id="${idp}_f" autocomplete="off">
    <label for="${idp}_n">Nom<input id="${idp}_n" maxlength="40" placeholder="Ex. Compte courant" required></label>
    <label for="${idp}_t">Type${cdTypeSelect(`${idp}_t`, "courant", T)}</label>
    <label for="${idp}_b">Solde actuel<input id="${idp}_b" inputmode="decimal" placeholder="0,00"></label>
    <button class="btn" type="submit">${shIcon("plus")}<span>Ajouter</span></button></form>`;
}
async function cdAddSubmit(f, idp = "ac") {
  const b = f.querySelector(`#${idp}_b`).value.trim();
  return send("/accounts", "POST", { name: f.querySelector(`#${idp}_n`).value, type: f.querySelector(`#${idp}_t`).value, balance: b === "" ? null : b });
}

async function setAccounts(pane) {
  await cdProfile();
  let accs, T, h;
  try { [accs, T, h] = await Promise.all([api("/accounts?archived=true"), cdTypes(), api("/reglages")]); }
  catch (e) { rgFail(pane, e); return; }
  if (!pane.isConnected) return;
  const act = accs.filter((a) => !a.archived), arch = accs.filter((a) => a.archived);
  const row = (a) => `<li><button type="button" class="cd-row" data-open="${esc(a.id)}">
      <span class="t">${esc(a.name)}<small>${esc(a.type_label)}${a.institution ? ` · ${esc(a.institution)}` : ""}${a.bank ? " · banque" : a.linked ? " · auto" : ""}</small></span>
      <span class="r"><b>${a.balance == null ? "—" : cdMoney(a.group === "dettes" ? -a.balance : a.balance)}</b>
        <small class="${a.stale ? "cd-old" : ""}">${a.date ? `${cdDate(a.date)}` : "aucun solde"}</small></span>
      ${shIcon("next")}</button></li>`;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>${act.length ? "Mes comptes" : "Ajouter un compte"}</h2>
      ${act.length ? `<button class="btn secondary small" type="button" id="ac_new" aria-expanded="false" aria-controls="ac_add">${shIcon("plus")}<span>Ajouter</span></button>` : ""}</div>
      <div id="ac_add" ${act.length ? "hidden" : ""}>${cdAddForm(T)}</div>
      ${act.length ? `<ul class="list cd-accs">${act.map(row).join("")}</ul>` : ""}
      ${arch.length ? rgMore("Comptes archivés", `<ul class="list cd-accs">${arch.map(row).join("")}</ul>`) : ""}</section>
    <section class="card"><ul class="rg-l">${rgLink("banque", "bank", rgBank(h), !h.bank_check && h.banks.length === 1)}
      ${rgLink("finary", "pie", seState(h.feeds.finary))}${rgLink("ibkr", "trend", seState(h.feeds.ibkr))}</ul></section>`;
  const nw = pane.querySelector("#ac_new"), box = pane.querySelector("#ac_add");
  if (nw) nw.addEventListener("click", () => { box.hidden = !box.hidden; nw.setAttribute("aria-expanded", String(!box.hidden)); if (!box.hidden) box.querySelector("input").focus(); });
  pane.querySelector("#ac_f").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await cdAddSubmit(e.target); toast("Compte ajouté."); setAccounts(pane); } catch (err) { toast(err.message); }
  });
  pane.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => cdAccount(b.dataset.open, () => setAccounts(pane))));
}

/* Fiche d'un compte : nouveau solde, historique, modification, archivage, suppression */
async function cdAccount(id, done) {
  const T = await cdTypes(), fr = ((await cdProfile()) || {}).country === "FR";
  const back = document.createElement("div");
  back.className = "gd-back";
  document.body.appendChild(back);
  document.documentElement.classList.add("gd-on");
  const close = () => { back.remove(); document.documentElement.classList.remove("gd-on"); done && done(); };
  back.addEventListener("click", (e) => { if (e.target === back || e.target.closest("[data-close]")) close(); });
  back.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  const draw = async () => {
    let a;
    try { a = await api(`/accounts/${encodeURIComponent(id)}`); } catch (e) { toast(e.message); close(); return; }
    back.innerHTML = `<div class="cd-cat cd-acct" role="dialog" aria-modal="true" aria-labelledby="ca_t">
      <header class="gd-head"><h2 id="ca_t">${esc(a.name)}</h2><button class="icon-btn" type="button" data-close aria-label="Fermer">${shIcon("close")}</button></header>
      <div class="cd-acct-b">
        <div class="cd-big">${a.balance == null ? "—" : cdMoney(a.group === "dettes" ? -a.balance : a.balance)}</div>
        <p class="cd-sub">${esc(a.type_label)}${a.date ? ` · solde du ${cdDate(a.date)}` : ""}</p>
        ${a.feed ? "" : `<form class="cd-form" id="ca_bal"><label>Nouveau solde<input id="ca_v" inputmode="decimal" placeholder="0,00" required></label>
          <label>Date<input id="ca_d" type="date" value="${cdToday()}" max="${cdToday()}" required></label>
          <button class="btn" type="submit">Enregistrer</button></form>`}
        <div id="ca_link"></div>
        <h3 class="cd-h3">Historique</h3>
        ${a.history.length ? `<ul class="list cd-hist">${a.history.map((h) => `<li><span class="t">${cdDate(h.date)}</span><span class="r"><b>${cdMoney(h.amount)}</b>
          <button class="icon-btn" type="button" data-del="${h.date}" aria-label="Supprimer le solde du ${cdDate(h.date)}">${shIcon("trash")}</button></span></li>`).join("")}</ul>`
          : `<p class="empty">Aucun solde noté.</p>`}
        <h3 class="cd-h3">Compte</h3>
        <form class="cd-form" id="ca_ed"><label>Nom<input id="ca_n" maxlength="40" value="${esc(a.name)}" required></label>
          <label>Type${cdTypeSelect("ca_t", a.type, T)}</label>
          <label>Banque<input id="ca_i" maxlength="40" value="${esc(a.institution || "")}" placeholder="Facultatif"></label>
          ${a.group !== "dettes" && a.group !== "liquidites" && !a.linked ? `<label>Montant versé<input id="ca_iv" inputmode="decimal" value="${a.invested ?? ""}" placeholder="Pour la plus-value"></label>` : ""}
          ${fr && (a.type === "assurance_vie" || a.type === "bourse" && /\bPEA\b/i.test(a.name)) ? `<label>Ouvert le<input id="ca_op" type="date" value="${esc(a.opened || "")}" max="${cdToday()}"></label>` : ""}
          <button class="btn secondary" type="submit">Enregistrer</button></form>
        <div class="actions"><button class="btn secondary" type="button" id="ca_arch">${a.archived ? "Désarchiver" : "Archiver"}</button>
          <button class="btn danger" type="button" id="ca_rm">Supprimer le compte</button></div>
      </div></div>`;
    srLinkSection(a, back.querySelector("#ca_link"), draw);
    if (!a.feed) back.querySelector("#ca_bal").addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await send(`/accounts/${encodeURIComponent(id)}/balance`, "POST", { amount: back.querySelector("#ca_v").value, date: back.querySelector("#ca_d").value }); toast("Solde enregistré."); draw(); }
      catch (err) { toast(err.message); }
    });
    back.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
      try { await api(`/accounts/${encodeURIComponent(id)}/balance/${b.dataset.del}`, { method: "DELETE" }); draw(); } catch (err) { toast(err.message); }
    }));
    back.querySelector("#ca_ed").addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await send(`/accounts/${encodeURIComponent(id)}`, "PUT", { name: back.querySelector("#ca_n").value, type: back.querySelector("#ca_t").value, institution: back.querySelector("#ca_i").value,
        ...(back.querySelector("#ca_iv") ? { invested: back.querySelector("#ca_iv").value } : {}), ...(back.querySelector("#ca_op") ? { opened: back.querySelector("#ca_op").value } : {}) }); toast("Compte enregistré."); draw(); }
      catch (err) { toast(err.message); }
    });
    back.querySelector("#ca_arch").addEventListener("click", async () => {
      try { await send(`/accounts/${encodeURIComponent(id)}`, "PUT", { archived: !a.archived }); toast(a.archived ? "Compte désarchivé." : "Compte archivé : il n'est plus compté."); draw(); }
      catch (err) { toast(err.message); }
    });
    back.querySelector("#ca_rm").addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      if (!btn.dataset.sure) { btn.dataset.sure = "1"; btn.textContent = "Confirmer : supprimer le compte et ses soldes"; return; }
      try { await api(`/accounts/${encodeURIComponent(id)}`, { method: "DELETE" }); toast("Compte supprimé."); close(); }
      catch (err) { toast(err.message); }
    });
    back.querySelector(a.feed ? "[data-close]" : "#ca_v").focus();
  };
  draw();
}
