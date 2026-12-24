/* Finanza : sources de données (catalogue d'API gratuites) et comptes reliés.
   Préfixe sr / SR_. Utilise $, esc, api, send, toast, shIcon, state, cdMoney, CD_CATALOG, CD_DRAW. */

const SR = { list: null };
const SR_CHAINS = [["btc", "Bitcoin", "mempool"], ["eth", "Ethereum", "blockscout"], ["sol", "Solana", "solana"], ["base", "Base", "evm"],
  ["arbitrum", "Arbitrum", "evm"], ["optimism", "Optimism", "evm"], ["bsc", "BNB Chain", "evm"], ["polygon", "Polygon", "evm"],
  ["avalanche", "Avalanche", "evm"], ["gnosis", "Gnosis", "evm"], ["ltc", "Litecoin", "litecoinspace"], ["ada", "Cardano", "koios"]];
const SR_ICON = { Logos: "grid", Bourse: "trend", Crypto: "coins", Devises: "globe", Blockchain: "shield", "Économie": "bars" };
const srAgo = (t) => {
  if (!t) return "jamais";
  const s = Math.max(0, Date.now() / 1000 - t);
  return s < 90 ? "à l'instant" : s < 3600 ? `il y a ${Math.round(s / 60)} min` : s < 86400 ? `il y a ${Math.round(s / 3600)} h` : `il y a ${Math.round(s / 86400)} j`;
};
async function srLoad() { SR.list = await api("/sources"); return SR.list; }
const srName = (id) => ((SR.list || []).find((s) => s.id === id) || {}).name || id;
const srOn = (id) => !!((SR.list || []).find((s) => s.id === id) || {}).installed;

async function srInstall(id, btn) {
  if (btn) { btn.disabled = true; btn.textContent = "Installation…"; }
  try {
    const s = await send(`/sources/${id}`, "POST");
    toast(`${s.name} installée.`);
    await srLoad();
    return true;
  } catch (e) { toast(e.message); if (btn) { btn.disabled = false; btn.textContent = "Installer"; } return false; }
}

/* Une ligne du catalogue (Réglages et mise en route) */
function srItem(s, full = true) {
  const needs = s.needs.filter((n) => !srOn(n));
  const state = s.installed
    ? s.last_error && (s.error_at || 0) > (s.last_ok || 0) ? `<span class="pill gd-sk">Erreur</span>` : ""
    : "";
  return `<li class="sr-item ${s.installed ? "on" : ""}" data-sr="${s.id}">
    <div class="sr-top"><span class="gd-pi">${shIcon(SR_ICON[s.category] || "globe")}</span>
      <span class="gd-pt"><b>${esc(s.name)}</b><small>${esc(s.category)} · ${esc(s.site)}</small></span>${state}
      ${s.installed ? `<button class="btn secondary small" type="button" data-sr-off="${s.id}">Désinstaller</button>`
        : `<button class="btn small" type="button" data-sr-on="${s.id}">Installer</button>`}</div>
    <p class="sr-desc">${esc(s.desc)}</p>
    ${full ? `<ul class="sr-gives">${s.gives.map((g) => `<li>${shIcon("check")}${esc(g)}</li>`).join("")}</ul>
      <p class="sr-sends"><b>Envoyé :</b> ${esc(s.sends)}</p>` : ""}
    ${needs.length ? `<p class="sr-need">Utilise aussi ${needs.map((n) => `<b>${esc(srName(n))}</b>`).join(", ")} pour les prix.</p>` : ""}
    ${s.installed && full ? `<p class="sr-track">Installée ${srAgo(s.installed_at)} · ${!s.calls ? "pas encore utilisée" : s.last_ok ? `dernier appel réussi ${srAgo(s.last_ok)} · ${s.calls} appel${s.calls > 1 ? "s" : ""}` : "aucun appel réussi"}
      ${s.last_error && (s.error_at || 0) > (s.last_ok || 0) ? `<br><span class="neg">${esc(s.last_error)} (${srAgo(s.error_at)})</span>` : ""}</p>` : ""}
  </li>`;
}
function srWire(root, redraw) {
  root.querySelectorAll("[data-sr-on]").forEach((b) => b.addEventListener("click", async () => {
    const s = SR.list.find((x) => x.id === b.dataset.srOn);
    const ok = await srInstall(s.id, b);
    for (const n of ok ? s.needs.filter((x) => !srOn(x)) : []) await srInstall(n);     // la source des prix vient avec
    redraw();
  }));
  root.querySelectorAll("[data-sr-off]").forEach((b) => b.addEventListener("click", async () => {
    try { await api(`/sources/${b.dataset.srOff}`, { method: "DELETE" }); await srLoad(); toast("Source désinstallée."); redraw(); }
    catch (e) { toast(e.message); }
  }));
}

/* ---------- Réglages › Sources ---------- */
async function setSources(pane, cat = "") {
  try { await srLoad(); } catch (e) { pane.innerHTML = `<p class="empty">${esc(e.message)}</p>`; return; }
  if (!pane.isConnected) return;
  const cats = [...new Set(SR.list.map((s) => s.category))];
  const shown = SR.list.filter((s) => !cat || s.category === cat);
  const n = SR.list.filter((s) => s.installed).length;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Sources de données</h2><span class="more">${n} installée${n > 1 ? "s" : ""} sur ${SR.list.length}</span></div>
      <p class="muted small sr-intro">Des services gratuits, sans compte ni clé. Rien n'est contacté tant que tu n'installes pas une source ; tes montants ne sont jamais envoyés.</p>
      <div class="chips">${["", ...cats].map((c) => `<button class="chip" type="button" data-cat="${esc(c)}" aria-pressed="${c === cat}">${c ? esc(c) : "Toutes"}</button>`).join("")}</div>
      <ul class="sr-list">${shown.map((s) => srItem(s)).join("")}</ul></section>`;
  pane.querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => setSources(pane, b.dataset.cat)));
  srWire(pane, () => setSources(pane, cat));
}

/* ---------- cartes de données ---------- */
const SR_CARDS = {
  marches: { title: "Marchés", desc: "CAC 40, S&P 500, Nasdaq, MSCI World, or et pétrole : cours et variation du jour.", icon: "trend", w: 6, src: "yahoo" },
  cryptos: { title: "Cryptos", desc: "Bitcoin, Ethereum et les principales cryptos : cours et variation sur 24 h.", icon: "coins", w: 6, src: "coingecko" },
  devises: { title: "Devises", desc: "Taux de change de référence de la BCE face à ta devise.", icon: "globe", w: 4, src: "frankfurter" },
  inflation: { title: "Inflation", desc: "Hausse des prix sur un an en France, mois par mois (Eurostat).", icon: "bars", w: 4, src: "eurostat" },
  sentiment: { title: "Sentiment crypto", desc: "L'indice de peur et d'avidité du marché crypto, de 0 à 100.", icon: "alert", w: 4, src: "feargreed" },
  bce: { title: "Taux de la BCE", desc: "Le taux directeur de la Banque centrale européenne.", icon: "target", w: 4, src: "bce" },
};
Object.assign(CD_CATALOG, SR_CARDS);
CD_ORDER.push(...Object.keys(SR_CARDS));
const srPct = (v) => (v == null ? "" : `<span class="${v >= 0 ? "pos" : "neg"}">${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(2).replace(".", ",")} %</span>`);
const srDay = (s) => new Date(`${s}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
const srNum = (v, d = 2) => (v == null ? "—" : (+v).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−"));
async function srCardData(b, what) {
  const meta = SR_CARDS[what];
  if (!SR.list) await srLoad();
  if (!srOn(meta.src)) {
    b.innerHTML = `<div class="cd-empty"><p>Cette carte utilise la source ${esc(srName(meta.src))}.</p>
      <button class="btn secondary small" type="button" data-inst="${meta.src}">Installer ${esc(srName(meta.src))}</button></div>`;
    b.querySelector("[data-inst]").addEventListener("click", async (e) => { if (await srInstall(meta.src, e.currentTarget)) render(); });
    return null;
  }
  b.innerHTML = `<p class="muted small">Chargement…</p>`;
  try { return await api(`/data/${what}`); }
  catch (e) { b.innerHTML = `<div class="cd-empty"><p>${esc(e.message)}</p></div>`; return null; }
}
Object.assign(CD_DRAW, {
  async marches(b) {
    const d = await srCardData(b, "marches"); if (!d) return;
    b.innerHTML = `<ul class="list sr-q">${d.map((q) => q.error ? `<li><span class="t">${esc(q.symbol)}</span><span class="r muted small">indisponible</span></li>`
      : `<li>${lgIcon("stock", q.symbol, q.name)}<span class="t">${esc(q.name)}<small>${esc(q.symbol)}</small></span><span class="r"><b data-pub>${srNum(q.price)} ${esc(q.currency)}</b>${srPct(q.change_pct)}</span></li>`).join("")}</ul>`;
  },
  async cryptos(b) {
    const d = await srCardData(b, "cryptos"); if (!d) return;
    b.innerHTML = `<ul class="list sr-q">${d.map((q) => `<li>${lgIcon("crypto", q.symbol, q.name)}<span class="t">${esc(q.name)}</span><span class="r"><b data-pub>${cdMoney(q.price, { dec: q.price < 10 ? 4 : q.price < 1000 ? 2 : 0 })}</b>${srPct(q.change_pct)}</span></li>`).join("")}</ul>`;
  },
  async devises(b) {
    const d = await srCardData(b, "devises"); if (!d) return;
    const pick = ["USD", "GBP", "CHF", "JPY", "CAD", "EUR"].filter((c) => d.rates[c] != null).slice(0, 5);
    b.innerHTML = `<ul class="list sr-q">${pick.map((c) => `<li><span class="t">1 ${esc(d.base)} en ${c}</span><span class="r"><b data-pub>${srNum(d.rates[c], 4)}</b></span></li>`).join("")}</ul>
      <p class="muted small sr-foot">Taux BCE du ${new Date(`${d.date}T12:00:00`).toLocaleDateString("fr-FR")}</p>`;
  },
  async inflation(b) {
    const d = await srCardData(b, "inflation"); if (!d) return;
    const m = (s) => new Date(`${s}-15T12:00:00`).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
    const max = Math.max(...d.series.map((x) => Math.abs(x.value)), 0.1);
    b.innerHTML = `<div class="cd-big" data-pub>${srNum(d.last.value, 1)} %</div><p class="cd-sub">sur un an, en ${m(d.last.month)} (France)</p>
      <div class="sr-bars" aria-hidden="true">${d.series.map((x) => `<i style="height:${Math.max(4, (Math.abs(x.value) / max) * 100)}%" title="${esc(m(x.month))} : ${srNum(x.value, 1)} %"></i>`).join("")}</div>`;
  },
  async sentiment(b) {
    const d = await srCardData(b, "sentiment"); if (!d) return;
    const tone = d.value < 25 ? "neg" : d.value < 45 ? "mid" : d.value <= 55 ? "" : "pos";
    b.innerHTML = `<div class="cd-big" data-pub>${d.value}<small class="muted"> / 100</small></div><p class="cd-sub ${tone}">${esc(d.label)}</p>
      <div class="sr-gauge" aria-hidden="true"><i style="left:${d.value}%"></i></div>
      <div class="sr-gauge-l muted small"><span>Peur</span><span>Avidité</span></div>`;
  },
  async bce(b) {
    const d = await srCardData(b, "bce"); if (!d) return;
    b.innerHTML = `<div class="cd-big" data-pub>${srNum(d.rate, 2)} %</div>
      <p class="cd-sub">Taux de la facilité de dépôt, depuis le ${srDay(d.since)}</p>
      ${d.next ? `<p class="cd-sub"><b>${srNum(d.next.value, 2)} %</b> à partir du ${srDay(d.next.date)}</p>` : ""}`;
  },
});

/* ---------- fiche d'un compte : le relier à une source ---------- */
const SR_LINKABLE = { bourse: "bourse", assurance_vie: "bourse", retraite: "bourse", crypto: "crypto" };
async function srLinkSection(a, box, redraw) {
  const kind = SR_LINKABLE[a.type];
  if (!kind) { box.innerHTML = ""; return; }
  if (!SR.list) await srLoad();
  const srcId = kind === "crypto" ? "coingecko" : "yahoo";
  const pos = a.positions || [];
  const auto = a.auto || {};
  const lines = auto.lines || [];
  box.innerHTML = `<h3 class="cd-h3">Suivi automatique</h3>
    ${!srOn(srcId) ? `<div class="cd-empty"><p>Relie ce compte à ${esc(srName(srcId))} : indique tes ${kind === "crypto" ? "cryptos" : "titres"} et leur quantité, le solde se calcule tout seul.</p>
        <button class="btn secondary small" type="button" id="sl_inst">Installer ${esc(srName(srcId))}</button></div>` : `
      <p class="muted small">${a.linked ? auto.error ? `<span class="neg">${esc(auto.error)}</span>` : auto.at ? `Solde calculé ${srAgo(auto.at)}.` : "Calcul au prochain affichage."
        : `Ajoute tes ${kind === "crypto" ? "cryptos" : "titres"} : le solde se calculera tout seul et s'ajoutera à l'historique.`}</p>
      ${pos.length || lines.length ? `<ul class="list sr-pos">${(lines.length ? lines : pos).map((p) => { const own = p.kind && pos.find((x) => x.symbol === p.symbol); return `<li><span class="t">${esc(p.name || p.symbol)}<small>${esc(p.symbol)} · ${srNum(p.qty, p.qty % 1 ? 6 : 0)}${p.price != null ? ` × ${srNum(p.price)} ${esc(p.currency)}` : ""}</small>
          ${own ? `<label class="sr-pru">PRU <input data-pru="${esc(p.symbol)}" inputmode="decimal" value="${own.pru != null ? srNum(own.pru).replace(/\s/g, "") : ""}" placeholder="—" aria-label="Prix de revient unitaire de ${esc(p.symbol)}"> ${esc(p.kind === "crypto" ? (state.profile || {}).currency || "EUR" : p.currency || "")}</label>` : ""}</span>
        <span class="r">${p.value != null ? `<b>${cdMoney(p.value)}</b>` : ""}${p.gain != null ? `<small class="${p.gain >= 0 ? "pos" : "neg"}">${p.gain >= 0 ? "+" : "−"}${cdMoney(Math.abs(p.gain))}${p.gain_pct != null ? ` (${p.gain >= 0 ? "+" : "−"}${srNum(Math.abs(p.gain_pct))} %)` : ""}</small>` : ""}</span>
        ${own ? `<button class="icon-btn" type="button" data-rmpos="${esc(p.symbol)}" aria-label="Retirer ${esc(p.symbol)}">${shIcon("trash")}</button>` : "<span></span>"}</li>`; }).join("")}</ul>` : ""}
      <form class="cd-form sr-addpos" id="sl_f" autocomplete="off">
        <label>${kind === "crypto" ? "Crypto" : "Titre (nom ou code)"}<input id="sl_q" list="sl_dl" placeholder="${kind === "crypto" ? "Ex. bitcoin" : "Ex. MSCI World, CW8.PA"}" required><datalist id="sl_dl"></datalist></label>
        <label>Quantité<input id="sl_n" inputmode="decimal" placeholder="0" required></label>
        <label>Prix de revient (facultatif)<input id="sl_p" inputmode="decimal" placeholder="Prix moyen d'achat"></label>
        <button class="btn" type="submit">Ajouter</button></form>
      ${kind === "bourse" ? `<div class="sr-imp"><label class="btn secondary small bk-file">${shIcon("up")}<span>Importer l'export du courtier</span><input type="file" id="sl_file" accept=".csv,.txt,.tsv,.xlsx,.xls,text/csv" hidden></label>
        <span class="muted small">Fichier « portefeuille » ou « positions », en CSV ou en Excel, depuis ton espace client.</span></div><div id="sl_ipv"></div>` : ""}
      ${kind === "crypto" ? `<form class="cd-form sr-addr" id="sl_a" autocomplete="off">
        <label>Réseau<select id="sl_ch">${SR_CHAINS.map(([k, l]) => `<option value="${k}" ${(a.address || {}).chain === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label>Adresse publique suivie<input id="sl_ad" value="${esc((a.address || {}).addr || "")}" placeholder="Ton adresse de réception" spellcheck="false"></label>
        <label>Prix de revient<input id="sl_ap" inputmode="decimal" value="${(a.address || {}).pru != null ? a.address.pru : ""}" placeholder="Facultatif"></label>
        <button class="btn secondary" type="submit">${a.address ? "Modifier" : "Suivre"}</button></form>
        <p class="muted small">Lecture seule. N'indique jamais ta phrase de récupération ni ta clé privée : Finanza les refuse.</p>
        <div id="sl_ex"></div>` : ""}
      ${a.linked ? `<div class="actions"><button class="btn secondary small" type="button" id="sl_r">${shIcon("sync")}<span>Actualiser maintenant</span></button></div>` : ""}`}`;
  const exBox = box.querySelector("#sl_ex");
  if (exBox) srExchange(a, exBox, redraw);
  const fileIn = box.querySelector("#sl_file");
  if (fileIn) fileIn.addEventListener("change", async () => {
    const f = fileIn.files[0], pv = box.querySelector("#sl_ipv");
    if (!f) return;
    pv.innerHTML = `<p class="muted small">Lecture et recherche des titres…</p>`;
    let p;
    try { p = await send("/positions/preview", "POST", { data: buB64(await f.arrayBuffer()) }); } catch (err) { pv.innerHTML = `<p class="neg small">${esc(err.message)}</p>`; fileIn.value = ""; return; }
    pv.innerHTML = `<div class="bu-pv"><p><b>${esc(f.name)}</b> · ${p.rows.length} ligne${p.rows.length > 1 ? "s" : ""}${p.skipped ? ` · ${p.skipped} ignorée${p.skipped > 1 ? "s" : ""} (espèces, totaux)` : ""}</p>
      <p class="muted small">Vérifie le code de chaque titre : c'est lui qui donne le cours.</p>
      <ul class="list sr-ipv">${p.rows.map((x, i) => `<li data-i="${i}"><span class="t">${esc(x.name || x.isin)}<small>${esc(x.isin)}${x.isin ? " · " : ""}${srNum(x.qty, x.qty % 1 ? 6 : 0)} titre${x.qty > 1 ? "s" : ""}${x.pru ? ` · PRU ${srNum(x.pru)}` : ""}</small></span>
        <input class="sr-isym ${x.symbol && !x.guess ? "" : "warn"}" value="${esc(x.symbol || "")}" placeholder="Code" aria-label="Code Yahoo de ${esc(x.name || x.isin)}" spellcheck="false"></li>`).join("")}</ul>
      <div class="actions"><button class="btn" type="button" id="sl_igo">Remplacer les lignes du compte</button><button class="btn secondary" type="button" id="sl_ix">Annuler</button></div></div>`;
    pv.querySelector("#sl_ix").addEventListener("click", () => { pv.innerHTML = ""; fileIn.value = ""; });
    pv.querySelector("#sl_igo").addEventListener("click", async (e) => {
      const next = [...pv.querySelectorAll(".sr-ipv li")].map((li) => ({ ...p.rows[li.dataset.i], sym: li.querySelector("input").value.trim() }))
        .filter((x) => x.sym).map((x) => ({ kind: "bourse", symbol: x.sym, qty: x.qty, pru: x.pru ?? "", name: x.name }));
      if (!next.length) { toast("Indique au moins un code."); return; }
      e.target.disabled = true;
      try {
        await send(`/accounts/${a.id}`, "PUT", { positions: next });
        await send("/accounts/refresh", "POST", { id: a.id });
        toast(`${next.length} ligne${next.length > 1 ? "s" : ""} importée${next.length > 1 ? "s" : ""}.`); redraw();
      } catch (err) { toast(err.message); e.target.disabled = false; }
    });
  });
  const inst = box.querySelector("#sl_inst");
  if (inst) inst.addEventListener("click", async () => { if (await srInstall(srcId, inst)) srLinkSection(a, box, redraw); });
  const q = box.querySelector("#sl_q");
  if (q) {
    let t;
    q.addEventListener("input", () => {
      clearTimeout(t);
      t = setTimeout(async () => {
        if (q.value.trim().length < 2) return;
        try {
          const r = await api(`/sources/search?kind=${kind}&q=${encodeURIComponent(q.value.trim())}`);
          box.querySelector("#sl_dl").innerHTML = r.map((x) => `<option value="${esc(x.symbol)}">${esc(x.name)}${x.exchange ? ` · ${esc(x.exchange)}` : ""}</option>`).join("");
        } catch { /* recherche indisponible : on peut taper le code */ }
      }, 300);
    });
    box.querySelector("#sl_f").addEventListener("submit", async (e) => {
      e.preventDefault();
      const next = [...pos, { kind, symbol: q.value.trim(), qty: box.querySelector("#sl_n").value, pru: box.querySelector("#sl_p").value }];
      try { await send(`/accounts/${a.id}`, "PUT", { positions: next }); await send("/accounts/refresh", "POST", { id: a.id }); toast("Position ajoutée."); redraw(); }
      catch (err) { toast(err.message); }
    });
  }
  box.querySelectorAll("[data-pru]").forEach((inp) => inp.addEventListener("change", async () => {
    const next = pos.map((p) => (p.symbol === inp.dataset.pru ? { ...p, pru: inp.value } : p));
    try { await send(`/accounts/${a.id}`, "PUT", { positions: next }); await send("/accounts/refresh", "POST", { id: a.id }); redraw(); } catch (err) { toast(err.message); }
  }));
  box.querySelectorAll("[data-rmpos]").forEach((b) => b.addEventListener("click", async () => {
    try { await send(`/accounts/${a.id}`, "PUT", { positions: pos.filter((p) => p.symbol !== b.dataset.rmpos) }); redraw(); } catch (err) { toast(err.message); }
  }));
  const af = box.querySelector("#sl_a");
  if (af) af.addEventListener("submit", async (e) => {
    e.preventDefault();
    const v = box.querySelector("#sl_ad").value.trim();
    const ch = box.querySelector("#sl_ch").value;
    const need = Object.fromEntries(SR_CHAINS.map(([k, , s]) => [k, s]))[ch];
    try {
      if (v && !srOn(need) && !(await srInstall(need))) return;
      await send(`/accounts/${a.id}`, "PUT", { address: v ? { chain: ch, addr: v, pru: box.querySelector("#sl_ap").value } : null });
      if (v) await send("/accounts/refresh", "POST", { id: a.id });
      toast(v ? "Adresse suivie." : "Adresse retirée."); redraw();
    } catch (err) { toast(err.message); }
  });
  const r = box.querySelector("#sl_r");
  if (r) r.addEventListener("click", async () => {
    r.disabled = true;
    try { await send("/accounts/refresh", "POST", { id: a.id }); redraw(); } catch (err) { toast(err.message); r.disabled = false; }
  });
}

/* ---------- carte Performance : plus-values ---------- */
CD_CATALOG.performance = { title: "Performance", desc: "Plus-values de tes placements : ce que tu as investi, ce que ça vaut, ligne par ligne.", icon: "trend", w: 6 };
CD_ORDER.push("performance");
CD_DRAW.performance = async (b) => {
  const p = await api("/performance");
  const sgn = (v) => `${v >= 0 ? "+" : "−"}${cdMoney(Math.abs(v))}`;
  if (!p.accounts.length) {
    b.innerHTML = `<div class="cd-empty"><p>Note le prix de revient de tes titres et cryptos (fiche du compte), ou le montant versé sur une assurance vie : Finanza calcule tes plus-values.</p>
      <a class="btn secondary small" href="#/reglages/comptes">Mes comptes</a></div>`;
    return;
  }
  const lines = p.accounts.flatMap((a) => a.lines.map((l) => ({ ...l, acc: a.name, crypto: /crypto/i.test(a.type_label) }))).filter((l) => l.gain != null).sort((x, y) => Math.abs(y.gain) - Math.abs(x.gain)).slice(0, 5);
  b.innerHTML = `<div class="cd-big ${p.gain >= 0 ? "pos" : "neg"}">${sgn(p.gain)}</div>
    <p class="cd-sub">${p.gain_pct != null ? `${p.gain_pct >= 0 ? "+" : "−"}${srNum(Math.abs(p.gain_pct))} % · ` : ""}${cdMoney(p.value)} pour ${cdMoney(p.cost)} investis</p>
    <ul class="list sr-q">${p.accounts.map((a) => `<li><span class="t">${esc(a.name)}<small>${esc(a.type_label)}${a.partial ? " · lignes sans prix de revient exclues" : ""}</small></span>
      <span class="r"><b>${cdMoney(a.value)}</b><span class="${a.gain >= 0 ? "pos" : "neg"}">${sgn(a.gain)}${a.gain_pct != null ? ` (${srNum(Math.abs(a.gain_pct))} %)` : ""}</span></span></li>`).join("")}</ul>
    ${lines.length ? `<h3 class="cd-h3">Lignes qui comptent le plus</h3><ul class="list sr-q">${lines.map((l) => `<li>${lgIcon(l.crypto ? "crypto" : "stock", l.symbol, l.name || l.symbol, l.isin)}<span class="t">${esc(l.name || l.symbol)}<small>${esc(l.acc)}</small></span>
      <span class="r"><span class="${l.gain >= 0 ? "pos" : "neg"}">${sgn(l.gain)}</span><small class="muted">${l.gain_pct != null ? `${l.gain_pct >= 0 ? "+" : "−"}${srNum(Math.abs(l.gain_pct))} %` : ""}</small></span></li>`).join("")}</ul>` : ""}`;
};


/* ---------- plateforme d'échange crypto, en lecture seule ---------- */
async function srExchange(a, box, redraw) {
  if (!SR.ex) { try { SR.ex = await api("/exchanges"); } catch { return; } }
  const EX = SR.ex;
  if (a.exchange) {
    const e = EX[a.exchange.id] || { name: a.exchange.id };
    box.innerHTML = `<h3 class="cd-h3">Plateforme d'échange</h3>
      <p class="small">Relié à <b>${esc(e.name)}</b>, en lecture seule, depuis le ${new Date(a.exchange.since * 1000).toLocaleDateString("fr-FR")}.</p>
      <div class="actions"><button class="btn secondary small" type="button" id="sl_exdel">Retirer la clé</button></div>`;
    box.querySelector("#sl_exdel").addEventListener("click", (ev) => bkConfirm(ev.target, "Confirmer le retrait", async () => {
      try { await api(`/accounts/${a.id}/exchange`, { method: "DELETE" }); toast("Clé retirée de ce PC."); redraw(); } catch (err) { toast(err.message); }
    }));
    return;
  }
  box.innerHTML = `<h3 class="cd-h3">Plateforme d'échange</h3>
    <p class="muted small">Relie ce compte à ta plateforme avec une clé d'API <b>en lecture seule</b> : Finanza lit tes soldes, il ne peut ni acheter, ni vendre, ni retirer.
      La clé reste chiffrée sur ce PC.</p>
    <form class="cd-form sr-exf" id="sl_exf" autocomplete="off">
      <label>Plateforme<select id="sl_exid">${Object.entries(EX).map(([k, e]) => `<option value="${k}">${esc(e.name)}</option>`).join("")}</select></label>
      <p class="muted small sr-exhelp" id="sl_exhelp"></p>
      <label>Clé d'API<input id="sl_exk" spellcheck="false" autocomplete="off" required></label>
      <label id="sl_exsl">Secret<textarea id="sl_exs" rows="2" spellcheck="false" autocomplete="off"></textarea></label>
      <label id="sl_expl">Phrase secrète de la clé (passphrase)<input id="sl_exp" type="password" spellcheck="false" autocomplete="off"></label>
      <label class="al-sw" id="sl_exrl"><input type="checkbox" id="sl_exr"> Ma clé n'a que le droit de consulter</label>
      <button class="btn secondary" type="submit">Relier</button></form>`;
  const sel = box.querySelector("#sl_exid");
  const sync = () => {
    const e = EX[sel.value];
    box.querySelector("#sl_exhelp").textContent = e.help;
    box.querySelector("#sl_exsl").hidden = !e.fields.includes("secret");
    box.querySelector("#sl_expl").hidden = !e.fields.includes("passphrase");
    box.querySelector("#sl_exrl").hidden = e.check;
    box.querySelector("#sl_exs").rows = sel.value === "coinbase" ? 5 : 2;
  };
  sel.addEventListener("change", sync);
  sync();
  box.querySelector("#sl_exf").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const btn = ev.target.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      await send(`/accounts/${a.id}/exchange`, "POST", { exchange: sel.value, key: box.querySelector("#sl_exk").value,
        secret: box.querySelector("#sl_exs").value, passphrase: box.querySelector("#sl_exp").value, readonly: box.querySelector("#sl_exr").checked });
      toast(`${EX[sel.value].name} relié.`); redraw();
    } catch (err) { toast(err.message); btn.disabled = false; }
  });
}
