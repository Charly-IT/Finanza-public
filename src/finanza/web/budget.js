/* Finanza : Budget (opérations, import de relevés, catégories, règles) et ses cartes. Préfixe bu. */

const BU = { cats: [], kinds: {} };
const buMonthName = (m) => { const d = new Date(`${m}-15T12:00:00`); const s = d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" }); return s[0].toUpperCase() + s.slice(1); };
const buThisMonth = () => new Date().toISOString().slice(0, 7);
const buSigned = (v) => `<span class="${v > 0 ? "pos" : ""}">${v > 0 ? "+" : "−"}${cdMoney(Math.abs(v)).replace(/^-/, "")}</span>`;
async function buLoadCats() { const r = await api("/budget/categories"); BU.cats = r.items; BU.kinds = r.kinds; return r; }
const buCat = (id) => BU.cats.find((c) => c.id === id);
const buCatSelect = (id, cur, none = "Sans catégorie") => `<select id="${id}" class="bu-sel">${[`<option value="">${none}</option>`,
  ...Object.entries(BU.kinds).map(([k, l]) => { const cs = BU.cats.filter((c) => c.kind === k); return cs.length ? `<optgroup label="${esc(l)}">${cs.map((c) => `<option value="${c.id}" ${c.id === cur ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</optgroup>` : ""; })].join("")}</select>`;
function buB64(buf) {
  const b = new Uint8Array(buf); let s = "";
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
  return btoa(s);
}
/* mot-clé proposé pour une règle : le mot le plus parlant du libellé */
function buKeyword(label) {
  const skip = /^(carte|cb|prlv|sepa|vir|virement|paiement|achat|retrait|recu|emis|de|du|la|le|les|des|par|x\d+|\d+[\/.]\d+.*|\d+)$/i;
  const w = label.split(/[\s*\/]+/).filter((x) => x.length > 2 && !skip.test(x));
  return (w[0] || label.split(" ")[0] || "").slice(0, 30);
}

/* ---------- écran Budget ---------- */
const BU_TABS = [["operations", "Opérations"], ["abonnements", "Abonnements"], ["importer", "Importer"], ["categories", "Catégories"], ["regles", "Règles"]];
async function buRender(app, r) {
  const tab = BU_TABS.some(([k]) => k === r.tab) ? r.tab : "operations";
  $("#sh-title").textContent = "Budget";
  document.title = "Budget · Finanza";
  app.innerHTML = `<div class="topline"><h1>Budget</h1></div>
    <nav class="seg" role="tablist">${BU_TABS.map(([k, l]) => `<a href="#/budget/${k}" role="tab" aria-selected="${k === tab}">${l}</a>`).join("")}</nav>
    <div id="bu_pane" class="set-pane"></div>`;
  const pane = $("#bu_pane");
  await buLoadCats();
  if (!pane.isConnected) return;
  if (tab === "abonnements") return buSubs(pane);
  if (tab === "importer") return buImport(pane);
  if (tab === "categories") return buCategories(pane);
  if (tab === "regles") return buRules(pane);
  return buOps(pane, r.tab === "a-classer" ? { month: "", cat: "none" } : {});
}

/* Opérations */
async function buOps(pane, f = {}) {
  const qs = new URLSearchParams({ month: f.month ?? "", cat: f.cat || "", q: f.q || "" });
  const d = await api(`/budget/tx?${qs}`);
  if (!pane.isConnected) return;
  if (f.month === undefined && d.months.length) return buOps(pane, { ...f, month: d.months[0] });
  if (!d.months.length) {
    pane.innerHTML = `<section class="card"><div class="cd-empty"><p>Aucune opération. Importe le relevé de ta banque pour commencer.</p>
      <a class="btn" href="#/budget/importer">${shIcon("up")}<span>Importer un relevé</span></a></div></section>`;
    return;
  }
  pane.innerHTML = `<div class="dash" id="bu_grid"><section class="card" data-k="bu-ops" data-w="8" data-h="7">
      <div class="card-h"><h2>Opérations</h2></div>
      <div class="bu-filters">
        <select id="bu_m" class="bu-sel"><option value="">Tous les mois</option>${d.months.map((m) => `<option value="${m}" ${m === f.month ? "selected" : ""}>${buMonthName(m)}</option>`).join("")}</select>
        <select id="bu_c" class="bu-sel"><option value="">Toutes les catégories</option><option value="none" ${f.cat === "none" ? "selected" : ""}>Sans catégorie</option>
          ${BU.cats.map((c) => `<option value="${c.id}" ${c.id === f.cat ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select>
        <input id="bu_q" type="search" placeholder="Rechercher" value="${esc(f.q || "")}">
      </div>
      <p class="muted small bu-count">${d.count} opération${d.count > 1 ? "s" : ""} · solde ${buSigned(d.total)}${d.count > d.items.length ? ` · ${d.items.length} affichées` : ""}</p>
      <ul class="list bu-ops">${d.items.map((t) => `<li data-id="${t.id}">
          <span class="t"><span translate="no" title="${esc(t.label)}">${esc(t.name)}</span><small>${cdDate(t.date)}${t.ia && t.cat ? " · classée par l'IA" : ""}</small></span>
          <span class="bu-c">${buCatSelect(`bu_s_${t.id}`, t.cat)}</span>
          <span class="r">${buSigned(t.amount)}</span>
          <button class="icon-btn" type="button" data-del aria-label="Supprimer l'opération ${esc(t.name)}">${shIcon("trash")}</button>
          <div class="bu-sug" hidden></div></li>`).join("") || `<li class="empty">Aucune opération pour ce filtre.</li>`}</ul>
      <details class="bu-add"><summary>Ajouter une opération à la main</summary>
        <form class="cd-form" id="bu_af"><label>Libellé<input id="bu_al" maxlength="140" required></label>
          <label>Montant<input id="bu_aa" inputmode="decimal" placeholder="-12,50" required></label>
          <label>Date<input id="bu_ad" type="date" value="${cdToday()}"></label>
          <button class="btn" type="submit">Ajouter</button></form></details>
    </section>
    <section class="card" data-k="bu-mois" data-w="4" data-h="3"><div class="card-h"><h2>Budget du mois</h2></div><div class="cd-b" id="bu_side_m"></div></section>
    <section class="card" data-k="bu-cats" data-w="4" data-h="4"><div class="card-h"><h2>Par catégorie</h2></div><div class="cd-b" id="bu_side_c"></div></section></div>`;
  Promise.resolve(CD_DRAW["budget-mois"](pane.querySelector("#bu_side_m"), {})).catch(() => {});
  Promise.resolve(CD_DRAW["budget-categories"](pane.querySelector("#bu_side_c"), {})).catch(() => {});
  const again = (extra = {}) => buOps(pane, { month: pane.querySelector("#bu_m").value, cat: pane.querySelector("#bu_c").value, q: pane.querySelector("#bu_q").value, ...extra });
  pane.querySelector("#bu_m").addEventListener("change", () => again());
  pane.querySelector("#bu_c").addEventListener("change", () => again());
  let t; pane.querySelector("#bu_q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => again(), 350); });
  pane.querySelectorAll(".bu-ops li[data-id]").forEach((li) => {
    const tx = d.items.find((x) => x.id === li.dataset.id);
    li.querySelector("select").addEventListener("change", async (e) => {
      const cat = e.target.value;
      try { await send(`/budget/tx/${tx.id}`, "PUT", { cat }); } catch (err) { toast(err.message); return; }
      const sug = li.querySelector(".bu-sug");
      const word = buKeyword(tx.label);
      if (!cat || !word) { sug.hidden = true; return; }
      sug.hidden = false;
      sug.innerHTML = `Toujours classer « <b>${esc(word)}</b> » dans ${esc(buCat(cat).name)} ? <button class="btn small" type="button">Créer la règle</button>`;
      sug.querySelector("button").addEventListener("click", async () => {
        try { const r = await send("/budget/rules", "POST", { contains: word, cat }); toast(r.applied ? `Règle créée, ${r.applied} autre${r.applied > 1 ? "s" : ""} opération${r.applied > 1 ? "s" : ""} classée${r.applied > 1 ? "s" : ""}.` : "Règle créée."); again(); }
        catch (err) { toast(err.message); }
      });
    });
    li.querySelector("[data-del]").addEventListener("click", async () => {
      try { await api(`/budget/tx/${tx.id}`, { method: "DELETE" }); li.remove(); } catch (err) { toast(err.message); }
    });
  });
  pane.querySelector("#bu_af").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await send("/budget/tx", "POST", { label: pane.querySelector("#bu_al").value, amount: pane.querySelector("#bu_aa").value, date: pane.querySelector("#bu_ad").value }); toast("Opération ajoutée."); again(); }
    catch (err) { toast(err.message); }
  });
}

/* Abonnements et charges qui reviennent chaque mois, repérés tout seuls */
const buSubRow = (x, own) => `<span class="dm-av">${shIcon((buCat(x.cat) || {}).icon || "receipt")}</span><span class="t"><span translate="no">${esc(x.name)}</span><small>${esc(plDay(x.next))}${own && x.months > 2 ? ` · depuis ${esc(ouMonth(x.since).toLowerCase())}` : ""}</small></span>
    <span class="r"><b>${cdMoney(x.amount)}</b>${x.up ? `<small class="neg">${cdMoney(x.up, { sign: true })}</small>` : ""}</span>`;
async function buSubs(pane, data) {
  const d = data || await api("/budget/abonnements");
  if (!pane.isConnected) return;
  const back = d.hidden ? `<div class="actions"><button class="btn secondary small" type="button" id="bu_sr">Réafficher ceux que j'ai écartés</button></div>` : "";
  pane.innerHTML = `<div class="dash" id="ou_grid"><section class="card" data-k="bu-abos" data-w="12"><div class="card-h"><h2>Abonnements et charges fixes</h2>${d.items.length ? `<span class="more">${d.items.length}</span>` : ""}</div>
    ${d.items.length ? `<div class="dm-facts">${ouFact("Par mois", cdMoney(d.month))}${ouFact("Par an", cdMoney(d.year, { dec: 0 }))}${ouFact("Prochain prélèvement", esc(plDay(d.items[0].next)))}</div>
      <ul class="list bu-abo" style="--n:${Math.ceil(d.items.length / 2)}">${d.items.map((x, i) => `<li${i === Math.ceil(d.items.length / 2) ? ' class="c2"' : ""}>${buSubRow(x, true)}<button class="icon-btn" type="button" data-h="${esc(x.key)}" title="Ce n'est pas un abonnement" aria-label="Écarter ${esc(x.name)}">${shIcon("close")}</button></li>`).join("")}</ul>`
      : `<div class="cd-empty"><p>Un prélèvement qui revient chaque mois apparaît ici tout seul, avec la date du prochain et une alerte s'il augmente.</p></div>`}${back}</section></div>`;
  const put = async (body) => { try { await buSubs(pane, await send("/budget/abonnements", "PUT", body)); } catch (e) { toast(e.message); } };
  pane.querySelectorAll("[data-h]").forEach((b) => b.addEventListener("click", () => put({ hide: b.dataset.h })));
  if (back) $("#bu_sr").addEventListener("click", () => put({}));
  ouGrid(pane);
}

/* Import d'un relevé */
const BU_FILES = ".csv,.txt,.tsv,.xlsx,.xls,.ofx,.qfx,.qif,text/csv";
const BU_ROLES = { date: "Date", label: "Libellé", amount: "Montant", debit: "Débit", credit: "Crédit", balance: "Solde" };
/* Un menu au-dessus de chaque colonne du fichier, pour un format inconnu ou mal lu */
function buColumns(p, open) {
  if (!p.head || !p.head.length) return "";
  const cols = Array.from({ length: Math.max(...p.head.map((r) => r.length)) }, (_, j) => j);
  return `<details class="bu-add bu-fix" ${open ? "open" : ""}><summary>Choisir les colonnes</summary>
    <div class="bu-cols"><table><thead><tr>${cols.map((j) => `<th><select data-col="${j}" aria-label="Colonne ${j + 1}"><option value="">Ignorer</option>${Object.entries(BU_ROLES).map(([k, l]) => `<option value="${k}" ${p.at[k] === j ? "selected" : ""}>${l}</option>`).join("")}</select></th>`).join("")}</tr></thead>
      <tbody translate="no">${p.head.map((r) => `<tr>${cols.map((j) => `<td>${esc(r[j] || "")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    <label class="al-sw"><input type="checkbox" data-flip ${p.flip ? "checked" : ""}> Inverser le sens des montants</label></details>`;
}
const buAccounts = (l) => l.filter((a) => ["courant", "livret", "epargne"].includes(a.type));        // ceux dont la banque donne un relevé
async function buImport(pane) {
  const accs = buAccounts(await api("/accounts")), auto = await api("/watch").catch(() => ({ rules: [] }));
  if (!pane.isConnected) return;
  const main = accs.filter((a) => a.type === "courant");
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Importer un relevé</h2></div>
      <p class="muted small bu-intro">Dans l'espace client de ta banque, télécharge tes opérations au format <b>CSV, Excel, OFX ou QIF</b>.
        Les colonnes sont reconnues toutes seules ; une opération déjà importée n'est jamais ajoutée deux fois.</p>
      <form class="cd-form bu-imp" id="bu_if">
        <label>Compte<select id="bu_acc" class="bu-sel"><option value="">Aucun en particulier</option>${accs.map((a) => `<option value="${a.id}" ${main.length === 1 && a === main[0] ? "selected" : ""}>${esc(a.name)}</option>`).join("")}</select></label>
        <label class="btn secondary bk-file">${shIcon("up")}<span>Choisir le fichier</span><input type="file" id="bu_file" accept="${BU_FILES}" hidden></label>
      </form>
      <div id="bu_prev"></div></section>
    <section class="card" id="bu_watch"><ul class="rg-l">${rgLink("imports", "inbox", [auto.rules.length ? "Activés" : "Désactivés"])}</ul></section>`;
  buImports(pane);
  const box = pane.querySelector("#bu_prev"), acc = pane.querySelector("#bu_acc");
  let file = null, cols;                           // le relevé lu, et les colonnes désignées ; relu dès que l'on change l'un, les autres ou le compte
  const look = async () => {
    const f = file, c = cols;
    if (!f) return;
    box.setAttribute("aria-busy", "true");
    if (!box.firstChild) box.innerHTML = `<p class="muted small">Lecture…</p>`;
    const body = { data: f.data, name: f.name, account: acc.value, ...(c ? { cols: c } : {}) };
    let p;
    try { p = await send("/budget/preview", "POST", body); } catch (err) { if (f === file) { file = null; box.innerHTML = `<p class="neg small">${esc(err.message)}</p>`; } return; } finally { box.removeAttribute("aria-busy"); }
    if (f === file && c === cols && body.account === acc.value) draw(p, body);
  };
  const draw = (p, body) => {
    const x = (box.querySelector(".bu-cols") || {}).scrollLeft || 0, open = !!p.choose || p.doubt || !!(box.querySelector(".bu-fix") || {}).open;
    const col = Object.entries(BU_ROLES).filter(([k]) => (p.columns || {})[k]).map(([k, l]) => `${l} : <b ${/^colonne \d+$/.test(p.columns[k]) ? "" : `translate="no"`}>${esc(p.columns[k])}</b>`).join(" · ");
    box.innerHTML = `<div class="bu-pv">${p.choose ? `<p><b translate="no">${esc(file.name)}</b></p><p class="small">${esc(p.choose)}</p>${buColumns(p, true)}` : `
        <p><b translate="no">${esc(file.name)}</b> · du ${cdDate(p.from)} au ${cdDate(p.to)}</p>
        ${col ? `<p class="muted small">Colonnes reconnues : ${col}</p>` : ""}
        <p>${p.new} nouvelle${p.new > 1 ? "s" : ""} opération${p.new > 1 ? "s" : ""}${p.dups ? ` · ${p.dups} déjà importée${p.dups > 1 ? "s" : ""}` : ""}${p.skipped ? ` · ${p.skipped} ligne${p.skipped > 1 ? "s" : ""} ignorée${p.skipped > 1 ? "s" : ""}` : ""}${p.new ? ` · ${p.categorized} classée${p.categorized > 1 ? "s" : ""} automatiquement` : ""}</p>
        ${p.accounts > 1 ? `<p class="small">Ce fichier contient ${p.accounts} comptes : toutes ses opérations iront sur celui que tu as choisi.</p>` : ""}
        ${p.doubt ? `<p class="small">Presque tous les montants sont positifs. Si ce sont des dépenses, inverse leur sens.</p>` : ""}
        ${p.sample.length ? `<ul class="list bu-ops">${p.sample.map((t) => `<li><span class="t"><span translate="no">${esc(t.label)}</span><small>${cdDate(t.date)}${t.cat && buCat(t.cat) ? ` · ${esc(buCat(t.cat).name)}` : ""}</small></span><span class="r">${buSigned(t.amount)}</span></li>`).join("")}</ul>` : ""}
        ${p.balance ? `<p>Solde du compte au ${cdDate(p.balance.date)} : <b>${cdMoney(p.balance.amount)}</b></p>` : ""}
        ${buColumns(p, open)}`}
        <div class="actions">${p.new || p.balance ? `<button class="btn" type="button" id="bu_go">${p.new ? `Importer ${p.new} opération${p.new > 1 ? "s" : ""}` : "Mettre à jour le solde"}</button>` : ""}
          <button class="btn secondary" type="button" id="bu_x">Annuler</button></div></div>`;
    if (box.querySelector(".bu-cols")) box.querySelector(".bu-cols").scrollLeft = x;
    box.querySelector("#bu_x").addEventListener("click", () => { box.innerHTML = ""; file = null; });
    box.querySelectorAll("[data-col]").forEach((m) => m.addEventListener("change", () => {
      const at = Object.fromEntries(Object.entries(p.at).filter(([, j]) => j !== +m.dataset.col)), k = m.value;
      if (k) at[k] = +m.dataset.col;
      if (k === "amount") { delete at.debit; delete at.credit; } else if (k === "debit" || k === "credit") delete at.amount;
      if (at.date != null && at.label != null && [at.amount, at.debit, at.credit].some((j) => j != null)) { cols = { ...at, flip: !!p.flip }; look(); }
      else draw({ choose: "Indique au moins la date, le libellé et le montant.", head: p.head, at, flip: p.flip }, body);
    }));
    const flip = box.querySelector("[data-flip]");
    if (flip) flip.addEventListener("change", () => { p.flip = flip.checked; if (p.choose) return; cols = { ...(cols || (p.own ? p.at : {})), flip: flip.checked }; look(); });
    const go = box.querySelector("#bu_go");
    if (go) go.addEventListener("click", async () => {
      go.disabled = true;
      try {
        const r = await send("/budget/import", "POST", body);
        toast([r.added ? `${r.added} opération${r.added > 1 ? "s" : ""} importée${r.added > 1 ? "s" : ""}.` : "", r.balance != null ? "Solde mis à jour." : ""].filter(Boolean).join(" ") || "Rien de nouveau dans ce relevé.");
        location.hash = BU.cats.length ? "#/budget/operations" : "#/budget/categories";
      } catch (err) { toast(err.message); go.disabled = false; }
    });
  };
  pane.querySelector("#bu_file").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    box.innerHTML = "";
    file = { name: f.name, data: buB64(await f.arrayBuffer()) };
    cols = undefined;
    e.target.value = "";                           // le même fichier peut être choisi à nouveau
    look();
  });
  acc.addEventListener("change", look);
}

/* Les derniers imports, que l'on peut annuler */
async function buImports(pane) {
  let d;
  try { d = await api("/budget/imports"); } catch (e) { return; }
  if (!pane || !pane.querySelector("#bu_watch")) return;       // un autre onglet est ouvert
  let box = pane.querySelector("#bu_done");
  if (!d.items.length) { if (box) box.remove(); return; }
  if (!box) { pane.insertAdjacentHTML("beforeend", `<section class="card" id="bu_done"></section>`); box = pane.lastElementChild; }
  box.innerHTML = `<div class="card-h"><h2>Derniers imports</h2></div><ul class="list bu-wl bu-un">${d.items.slice(0, 8).map((i) => `<li data-id="${i.id}"><span class="t"><span translate="no">${esc(i.name)}</span><small>${i.account_name ? `${esc(i.account_name)} · ` : ""}${new Date(i.at * 1000).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</small></span>
      <span class="r small">${i.added} opération${i.added > 1 ? "s" : ""}</span><button class="btn secondary small" type="button">Retirer</button></li>`).join("")}</ul>`;
  box.querySelectorAll("li").forEach((li) => li.querySelector("button").addEventListener("click", async () => {
    const i = d.items.find((x) => x.id === li.dataset.id);
    if (!confirm(tr(i.added > 1 ? `Retirer du budget les ${i.added} opérations de cet import ?` : "Retirer du budget l'opération de cet import ?"))) return;
    try { await api(`/budget/imports/${i.id}`, { method: "DELETE" }); toast("Import annulé."); buImports(pane); } catch (e) { toast(e.message); }
  }));
}

/* Catégories */
async function buCategories(pane) {
  const r = await buLoadCats();
  if (!pane.isConnected) return;
  const sug = r.suggested.filter((s) => !s.have);
  pane.innerHTML = `${!r.items.length ? `<section class="card"><div class="card-h"><h2>Pour commencer</h2></div>
      <p class="muted small bu-intro">Coche les catégories qui te servent. Tu pourras les renommer, en ajouter et en supprimer.</p>
      <div class="bu-sugg">${sug.map((s) => `<label class="chip"><input type="checkbox" value="${esc(s.name)}" checked> ${esc(s.name)}</label>`).join("")}</div>
      <div class="actions"><button class="btn" type="button" id="bu_sg">Créer ces catégories</button></div></section>` : ""}
    <section class="card"><div class="card-h"><h2>Catégories</h2><span class="more">${r.items.length}</span></div>
      <p class="muted small bu-intro">Un <b>mouvement interne</b> (virement vers ton épargne, remboursement entre tes comptes) ne compte ni en dépense ni en revenu.
        Le budget mensuel est facultatif.</p>
      ${r.items.length ? `<ul class="list bu-cats">${r.items.map((c) => `<li data-id="${c.id}">
          <span class="gd-pi">${shIcon(c.icon || "list")}</span>
          <input class="bu-name" value="${esc(tr(c.name))}" maxlength="40" aria-label="Nom">
          <select class="bu-sel bu-kind" aria-label="Type">${Object.entries(r.kinds).map(([k, l]) => `<option value="${k}" ${k === c.kind ? "selected" : ""}>${l}</option>`).join("")}</select>
          <input class="bu-bud ${c.kind !== "depense" ? "bu-nob" : ""}" inputmode="decimal" placeholder="Budget / mois" value="${c.budget ?? ""}" aria-label="Budget mensuel">
          <button class="icon-btn" type="button" data-del aria-label="Supprimer ${esc(c.name)}">${shIcon("trash")}</button></li>`).join("")}</ul>` : ""}
      <form class="cd-form" id="bu_cf"><label>Nouvelle catégorie<input id="bu_cn" maxlength="40" required></label>
        <label>Type<select id="bu_ck" class="bu-sel">${Object.entries(r.kinds).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select></label>
        <button class="btn" type="submit">Ajouter</button></form></section>`;
  const redraw = () => buCategories(pane);
  const sg = pane.querySelector("#bu_sg");
  if (sg) sg.addEventListener("click", async () => {
    const names = [...pane.querySelectorAll(".bu-sugg input:checked")].map((x) => x.value);
    try { await send("/budget/categories", "POST", { names }); toast("Catégories créées."); redraw(); } catch (e) { toast(e.message); }
  });
  pane.querySelectorAll(".bu-cats li").forEach((li) => {
    const id = li.dataset.id;
    const put = async (body) => { try { await send(`/budget/categories/${id}`, "PUT", body); await buLoadCats(); } catch (e) { toast(e.message); redraw(); } };
    li.querySelector(".bu-name").addEventListener("change", (e) => put({ name: e.target.value }));
    li.querySelector(".bu-kind").addEventListener("change", (e) => { put({ kind: e.target.value }); li.querySelector(".bu-bud").classList.toggle("bu-nob", e.target.value !== "depense"); });
    li.querySelector(".bu-bud").addEventListener("change", (e) => put({ budget: e.target.value }));
    bkConfirm(li.querySelector("[data-del]"), "Supprimer ?", async () => { await api(`/budget/categories/${id}`, { method: "DELETE" }); redraw(); });
  });
  pane.querySelector("#bu_cf").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await send("/budget/categories", "POST", { name: pane.querySelector("#bu_cn").value, kind: pane.querySelector("#bu_ck").value }); redraw(); } catch (err) { toast(err.message); }
  });
}

/* Règles */
async function buRules(pane) {
  const rules = await api("/budget/rules");
  if (!pane.isConnected) return;
  pane.innerHTML = `<section class="card"><div class="card-h"><h2>Règles de classement</h2><span class="more">${rules.length}</span></div>
      <p class="muted small bu-intro">Si le libellé contient le mot indiqué, l'opération va dans la catégorie choisie. Les règles s'appliquent à chaque import ;
        la plus récente l'emporte. Une catégorie choisie à la main n'est jamais changée.</p>
      ${BU.cats.length ? `<form class="cd-form" id="bu_rf"><label>Le libellé contient<input id="bu_rw" maxlength="60" placeholder="Ex. CARREFOUR" required></label>
        <label>Catégorie${buCatSelect("bu_rc", "", "Choisir")}</label><button class="btn" type="submit">Ajouter</button></form>`
        : `<p class="empty">Crée d'abord tes <a href="#/budget/categories">catégories</a>.</p>`}
      ${rules.length ? `<ul class="list bu-rules">${rules.map((r) => `<li><span class="t">« ${esc(r.contains)} »</span><span class="r">${esc((buCat(r.cat) || {}).name || "?")}</span>
        <button class="icon-btn" type="button" data-del="${r.id}" aria-label="Supprimer la règle ${esc(r.contains)}">${shIcon("trash")}</button></li>`).join("")}</ul>
        <div class="actions"><button class="btn secondary" type="button" id="bu_ra">Réappliquer à toutes les opérations</button></div>` : ""}
    </section>`;
  const redraw = () => buRules(pane);
  const f = pane.querySelector("#bu_rf");
  if (f) f.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { const r = await send("/budget/rules", "POST", { contains: pane.querySelector("#bu_rw").value, cat: pane.querySelector("#bu_rc").value }); toast(`Règle ajoutée${r.applied ? `, ${r.applied} opération${r.applied > 1 ? "s" : ""} classée${r.applied > 1 ? "s" : ""}` : ""}.`); redraw(); }
    catch (err) { toast(err.message); }
  });
  pane.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
    try { await api(`/budget/rules/${b.dataset.del}`, { method: "DELETE" }); redraw(); } catch (e) { toast(e.message); }
  }));
  const ra = pane.querySelector("#bu_ra");
  if (ra) ra.addEventListener("click", async () => {
    try { const r = await send("/budget/rules/apply", "POST", { all: true }); toast(`${r.applied} opération${r.applied > 1 ? "s" : ""} reclassée${r.applied > 1 ? "s" : ""}.`); } catch (e) { toast(e.message); }
  });
}

/* ---------- cartes ---------- */
Object.assign(CD_CATALOG, {
  "budget-mois": { title: "Budget du mois", desc: "Revenus, dépenses et reste à vivre du mois en cours.", icon: "wallet", w: 4 },
  "budget-categories": { title: "Dépenses par catégorie", desc: "Où part ton argent ce mois-ci, et où tu en es de chaque budget.", icon: "pie", w: 4 },
  "budget-evolution": { title: "Revenus et dépenses", desc: "Les six derniers mois, côte à côte.", icon: "bars", w: 4 },
  operations: { title: "Dernières opérations", desc: "Les opérations les plus récentes de tes relevés.", icon: "list", w: 4 },
});
CD_CATALOG.abonnements = { title: "Abonnements", desc: "Les prélèvements qui reviennent chaque mois, le prochain d'abord.", icon: "receipt", w: 4 };
CD_ORDER.push("budget-mois", "budget-categories", "budget-evolution", "operations", "abonnements");
async function buCardData(b) {
  const s = await api("/budget/summary");
  if (!s.has_data) {
    b.innerHTML = `<div class="cd-empty bu-none"><p>Importe le relevé de ta banque pour suivre ton budget.</p>
      <div class="dm-fill"><a class="btn secondary small" href="#/budget/importer">Importer un relevé</a><a class="btn secondary small" href="#/reglages/banque">Relier ma banque</a></div></div>`;
    return null;
  }
  return s;
}
Object.assign(CD_DRAW, {
  async "budget-mois"(b) {
    const s = await buCardData(b); if (!s) return;
    const pct = s.budget ? Math.min(100, (s.budget_spent / s.budget) * 100) : null, left = s.expected ? s.expected - s.spent : s.left;
    b.innerHTML = `<p class="cd-sub">${buMonthName(s.month)}</p>
      <div class="cd-big ${left < 0 ? "neg" : ""}">${cdMoney(left)}</div><p class="cd-sub">${s.expected ? "reste à vivre prévu" : "reste à vivre"}</p>
      <div class="cd-kv">${s.expected ? `<span title="D'après tes derniers mois : les revenus de celui-ci ne sont pas encore arrivés.">Revenus attendus<b>${cdMoney(s.expected)}</b></span>` : `<span>Revenus<b>${cdMoney(s.income)}</b></span>`}<span>Dépenses<b>${cdMoney(s.spent)}</b></span></div>
      ${pct != null ? `<div class="bu-bar"><i class="${pct >= 100 ? "over" : ""}" style="width:${pct}%"></i></div><p class="muted small">${cdMoney(s.budget_spent)} sur ${cdMoney(s.budget)} de budgets (${Math.round((s.budget_spent / s.budget) * 100)} %)</p>` : ""}
      ${s.uncategorized ? `<p class="small"><a href="#/budget/a-classer">${s.uncategorized} opération${s.uncategorized > 1 ? "s" : ""} à classer</a></p>` : ""}`;
  },
  async "budget-categories"(b) {
    const s = await buCardData(b); if (!s) return;
    if (!s.by_cat.length) { b.innerHTML = `<p class="empty">Aucune dépense en ${buMonthName(s.month).toLowerCase()}.</p>`; return; }
    const max = Math.max(...s.by_cat.map((c) => Math.max(c.spent, c.budget || 0)), 1);
    b.innerHTML = `<ul class="bu-cl">${s.by_cat.slice(0, 8).map((c) => `<li>
        <div class="bu-cl-h"><span>${esc(c.name)}</span><b>${cdMoney(c.spent)}${c.budget ? `<small class="muted"> / ${cdMoney(c.budget)}</small>` : ""}</b></div>
        <div class="bu-bar"><i class="${c.budget && c.spent > c.budget ? "over" : ""}" style="width:${(c.spent / (c.budget || max)) * 100}%"></i></div></li>`).join("")}</ul>
      <p class="small"><a href="#/budget/operations">Voir les opérations</a></p>`;
  },
  async "budget-evolution"(b) {
    const s = await buCardData(b); if (!s) return;
    const from = s.history.findIndex((h) => h.income || h.spent), H = s.history.slice(Math.min(Math.max(0, from), s.history.length - 3));      // pas de mois vides avant le premier relevé
    const max = Math.max(...H.flatMap((h) => [h.income, h.spent]), 1);
    b.innerHTML = `<div class="bu-hist bu-fill">${H.map((h) => `<div class="bu-hc" title="${esc(buMonthName(h.month))} : revenus ${cdMoney(h.income)}, dépenses ${cdMoney(h.spent)}">
        <div class="bu-hb"><i class="in" style="height:${(h.income / max) * 100}%"></i><i class="out" style="height:${(h.spent / max) * 100}%"></i></div>
        <small>${new Date(`${h.month}-15T12:00:00`).toLocaleDateString("fr-FR", { month: "short" })}</small></div>`).join("")}</div>
      <div class="bu-leg"><span><i class="in"></i>Revenus</span><span><i class="out"></i>Dépenses</span></div>`;
  },
  async abonnements(b) {
    const s = await buCardData(b); if (!s) return;
    const d = await api("/budget/abonnements");
    if (!Object.keys(BU.kinds).length) await buLoadCats();
    b.innerHTML = d.items.length ? `<div class="ou-row"><b class="cd-big">${cdMoney(d.month)}</b><span class="muted small">par mois</span></div>
      <ul class="list cy-l">${d.items.slice(0, 5).map((x) => `<li><a class="cy-a" href="#/budget/abonnements">${buSubRow(x)}</a></li>`).join("")}</ul>` : `<p class="empty">Aucun prélèvement régulier repéré pour l'instant.</p>`;
  },
  async operations(b) {
    const s = await buCardData(b); if (!s) return;
    if (!Object.keys(BU.kinds).length) await buLoadCats();
    b.innerHTML = `<ul class="list bu-ops">${s.last.map((t) => `<li><span class="t"><span translate="no" title="${esc(t.label)}">${esc(t.name)}</span><small>${cdDate(t.date)}${t.cat && buCat(t.cat) ? ` · ${esc(buCat(t.cat).name)}` : ""}</small></span><span class="r">${buSigned(t.amount)}</span></li>`).join("")}</ul>
      <p class="small"><a href="#/budget/operations">Toutes les opérations</a></p>`;
  },
});

TOOLS.budget = { title: "Budget", icon: "wallet", render: buRender };


/* Réglages › Imports automatiques : les relevés qui arrivent dans un dossier */
async function buWatch(box, accs) {
  let w;
  try { w = await api("/watch"); } catch (e) { box.remove(); return; }
  const has = w.rules.length > 0, again = () => buWatch(box, accs), fmt = (n) => `${n} opération${n > 1 ? "s" : ""}`;
  box.innerHTML = `<div class="card-h"><h2>Relevés de banque</h2>${has && accs.length ? `<button class="btn secondary small" type="button" id="bu_wnew">${shIcon("plus")}<span>Ajouter</span></button>` : ""}</div>
    <p class="muted small">Chaque relevé qui arrive dans le dossier est importé dans les 2 minutes, avec le solde s'il y figure. Les fichiers ne sont ni modifiés ni supprimés.</p>
    ${has ? `<ul class="rg-l">${w.rules.map((r) => `<li data-id="${r.id}"><div class="rg-r">${shIcon("inbox")}<span class="t"><span translate="no">${esc(r.account_name)}</span>
        <small><span>Dossier</span> <span title="${esc(r.folder)}">${esc(rgDir(r.folder))}</span>${r.pattern ? ` · <span>fichiers contenant « ${esc(r.pattern)} »</span>` : ""}</small></span>
        <button class="icon-btn" type="button" data-del aria-label="Arrêter la surveillance">${shIcon("trash")}</button></div></li>`).join("")}</ul>` : ""}
    ${!accs.length ? `<p class="muted small">Ajoute d'abord ton compte courant dans <a href="#/reglages/comptes">Réglages › Comptes</a>.</p>` : `
    <form class="rg-f" id="bu_wf" autocomplete="off" ${has ? "hidden" : ""}>
      <label>Compte<select id="bu_wa" required>${accs.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join("")}</select></label>
      <button class="btn" type="submit">Activer</button>
      ${rgMore("Dossier et fichiers", `<div class="rg-f"><label class="wide">Dossier<input id="bu_wd" value="${esc(w.downloads)}" spellcheck="false" required></label>
        <label>Nom du fichier contient<input id="bu_wp" maxlength="40" placeholder="Facultatif, ex. E0001234"></label></div>`, `<span id="bu_wv">${esc(rgDir(w.downloads))}</span>`)}</form>
    <div id="bu_wprev"></div>`}
    ${has ? `<div class="actions"><button class="btn secondary small" type="button" id="bu_wscan">${shIcon("sync")}Vérifier maintenant</button></div>` : ""}`;
  box.querySelectorAll("li[data-id]").forEach((li) => bkConfirm(li.querySelector("[data-del]"), "Arrêter ?", async () => { await api(`/watch/${li.dataset.id}`, { method: "DELETE" }); again(); }));
  const sc = box.querySelector("#bu_wscan"), nw = box.querySelector("#bu_wnew"), f = box.querySelector("#bu_wf");
  if (sc) sc.addEventListener("click", async () => {
    sc.disabled = true;
    try { const r = await send("/watch/scan", "POST"); toast(r.added ? `${fmt(r.added)} importée${r.added > 1 ? "s" : ""}.` : "Aucun nouveau relevé."); again(); } catch (e) { toast(e.message); sc.disabled = false; }
  });
  if (nw) nw.addEventListener("click", () => { f.hidden = !f.hidden; });
  if (f) box.querySelector("#bu_wd").addEventListener("change", (e) => { box.querySelector("#bu_wv").textContent = rgDir(e.target.value); });
  if (f) f.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = { folder: box.querySelector("#bu_wd").value, account: box.querySelector("#bu_wa").value, pattern: box.querySelector("#bu_wp").value };
    const pv = box.querySelector("#bu_wprev");
    const go = async (existing) => { try { await send("/watch", "POST", { ...body, existing }); toast("Import automatique activé."); again(); } catch (err) { toast(err.message); } };
    let p;
    try { p = await send("/watch/preview", "POST", body); } catch (err) { pv.innerHTML = `<p class="neg small">${esc(err.message)}</p>`; return; }
    if (!p.files.length) { go(false); return; }
    pv.innerHTML = `<div class="bu-pv"><p>${p.files.length} relevé${p.files.length > 1 ? "s" : ""} déjà dans ce dossier :</p>
        <ul class="list bu-wl">${p.files.slice(0, 5).map((x) => `<li><span class="t"><span translate="no">${esc(x.name)}</span><small>du ${cdDate(x.from)} au ${cdDate(x.to)}</small></span><span class="r small">${fmt(x.rows)}</span></li>`).join("")}</ul>
      <div class="actions"><button class="btn" type="button" data-w="1">Les importer aussi</button><button class="btn secondary" type="button" data-w="">Seulement les prochains</button></div></div>`;
    pv.querySelectorAll("[data-w]").forEach((b) => b.addEventListener("click", () => go(!!b.dataset.w)));
  });
}
