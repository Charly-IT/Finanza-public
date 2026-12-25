/* Finanza : Budget (opérations, import de relevés, catégories, règles) et ses cartes. Préfixe bu. */

const BU = { cats: [], more: [], find: {}, kinds: {}, open: new Set() };       // more : ce que le catalogue peut encore ajouter ; open : les groupes dépliés
const buMonthName = (m) => { const d = new Date(`${m}-15T12:00:00`); const s = d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" }); return s[0].toUpperCase() + s.slice(1); };
const buThisMonth = () => new Date().toISOString().slice(0, 7);
const buSigned = (v) => `<span class="${v > 0 ? "pos" : ""}">${v > 0 ? "+" : "−"}${cdMoney(Math.abs(v)).replace(/^-/, "")}</span>`;
async function buLoadCats() { const r = await api("/budget/categories"); Object.assign(BU, { cats: r.items, more: r.more, find: r.find, kinds: r.kinds }); return r; }
const buIcon = (c) => shIcon(c && SH_ICONS[c.icon] ? c.icon : "list");
const buCat = (id) => BU.cats.find((c) => c.id === id) || BU.more.find((c) => c.id === id);
const buAZ = (a, b) => tr(a.name).localeCompare(tr(b.name));
const buTops = () => BU.cats.filter((c) => !c.parent), buKids = (id) => BU.cats.filter((c) => c.parent === id).sort(buAZ), buMore = (id) => BU.more.filter((c) => c.parent === id).sort(buAZ);
const buFull = (id) => { const c = buCat(id), up = c && c.parent && buCat(c.parent); return c ? `${up ? `${esc(up.name)} › ` : ""}${esc(c.name)}` : "?"; };
const buFace = (id, none = "Sans catégorie") => { const c = buCat(id); return `${c ? buIcon(c) : shIcon("plus")}<span>${c ? esc(c.name) : none}</span>`; };

/* Choisir une catégorie : celles de l'utilisateur et tout ce que le catalogue peut y ajouter, par groupe.
   Rend son identifiant, « » pour aucune, et rien si l'on referme. */
function buPick(cur, kind = "depense", none = true) {
  return new Promise((done) => {
    const plain = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""), back = document.createElement("div");
    const one = (c, cls) => `<button class="${cls}" type="button" data-c="${c.id}" data-n="${esc(plain(tr(c.name)))}" data-q="${esc(plain([tr(c.name), BU.find[c.key || c.id.slice(2)], BU.find[c.group]].join(" ")))}"${c.id === cur ? ' aria-current="true"' : ""}>${buIcon(c)}<span>${esc(c.name)}</span></button>`;
    const block = (g, l) => `<li>${g ? one(g, "bu-ph") : `<b class="bu-ph">Autres catégories</b>`}<div class="bu-pk">${l.map((c) => one(c, "bu-po")).join("")}</div></li>`;
    back.className = "gd-back";
    back.innerHTML = `<div class="cd-cat bu-pick" role="dialog" aria-modal="true" aria-labelledby="bu_pt"><header class="gd-head"><h2 id="bu_pt">Catégorie</h2>
        <button class="icon-btn" type="button" data-close aria-label="Fermer">${shIcon("close")}</button></header>
      <input type="search" class="bu-pq" placeholder="Rechercher" aria-label="Rechercher" maxlength="40" autocomplete="off">
      <ul class="bu-pl">${[kind, ...Object.keys(BU.kinds).filter((k) => k !== kind)].map((k) => {
        const lost = BU.more.filter((c) => c.kind === k && !c.parent).sort(buAZ);
        return buTops().filter((c) => c.kind === k).map((g) => block(g, [...buKids(g.id), ...buMore(g.id)].sort(buAZ))).join("") + (lost.length ? block(null, lost) : "");
      }).join("")}</ul>
      <div class="bu-pf"><button class="btn small" type="button" data-new hidden></button>${none && cur ? `<button class="btn secondary small" type="button" data-c="">Sans catégorie</button>` : ""}</div></div>`;
    document.body.appendChild(back);
    document.documentElement.classList.add("gd-on");
    const from = document.activeElement, q = back.querySelector(".bu-pq"), make = back.querySelector("[data-new]");
    const close = (v) => { back.remove(); document.documentElement.classList.remove("gd-on"); if (from && from.isConnected) from.focus({ preventScroll: true }); done(v); };
    const word = () => q.value.replace(/\s+/g, " ").trim(), shown = () => [...back.querySelectorAll(".bu-pl [data-c]")].filter((b) => !b.hidden && !b.closest("li").hidden);
    q.addEventListener("input", () => {
      const w = plain(word());
      back.querySelectorAll(".bu-pl li").forEach((li) => {
        const g = li.querySelector(".bu-ph[data-q]"), all = !w || !!g && g.dataset.q.includes(w), l = [...li.querySelectorAll(".bu-po")];
        l.forEach((b) => { b.hidden = !all && !b.dataset.q.includes(w); });
        li.hidden = !all && l.every((b) => b.hidden);
      });
      make.hidden = w.length < 2 || [...back.querySelectorAll(".bu-pl [data-n]")].some((b) => b.dataset.n === w);
      make.textContent = `Créer « ${word()} »`;
    });
    back.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-c]");
      if (b) close(b.dataset.c);
      else if (e.target === back || e.target.closest("[data-close]")) close();
      else if (e.target.closest("[data-new]")) {
        make.disabled = true;
        try { BU.cats = await send("/budget/categories", "POST", { name: word(), kind }); close(BU.cats[BU.cats.length - 1].id); } catch (err) { toast(err.message); make.disabled = false; }
      }
    });
    back.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.stopPropagation(); close(); }
      if (e.key === "Enter" && e.target === q && word()) { e.preventDefault(); const l = shown(), b = l.find((x) => x.dataset.n.startsWith(plain(word()))) || l[0]; if (b) close(b.dataset.c); }
    });
    const on = back.querySelector("[aria-current]");
    if (on) on.scrollIntoView({ block: "center" });
    if (matchMedia("(hover: hover)").matches) q.focus({ preventScroll: true }); else back.querySelector("[data-close]").focus({ preventScroll: true });      // sur téléphone, le clavier cacherait la liste
  });
}
function buB64(buf) {
  const b = new Uint8Array(buf); let s = "";
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
  return btoa(s);
}

/* ---------- écran Budget ---------- */
const BU_TABS = [["operations", "Opérations"], ["analyse", "Analyse du mois"], ["abonnements", "Abonnements"], ["importer", "Importer"], ["categories", "Catégories"], ["regles", "Règles"]];
async function buRender(app, r) {
  const tab = BU_TABS.some(([k]) => k === r.tab) ? r.tab : "operations";
  $("#sh-title").textContent = "Budget";
  document.title = "Budget · Finanza";
  const pane = toolFrame(app, "bu_pane", `<div class="topline"><h1>Budget</h1></div>
    <nav class="seg" role="tablist">${BU_TABS.map(([k, l]) => `<a href="#/budget/${k}" role="tab" aria-selected="${k === tab}">${l}</a>`).join("")}</nav>
    <div id="bu_pane" class="set-pane"></div>`);
  await buLoadCats();
  if (!pane.isConnected) return;
  if (tab === "analyse") return buMonth(pane);
  if (tab === "abonnements") return buSubs(pane);
  if (tab === "importer") return buImport(pane);
  if (tab === "categories") return buCategories(pane);
  if (tab === "regles") return buRules(pane);
  const want = BU.want || {};
  BU.want = null;
  return buOps(pane, r.tab === "a-classer" ? { month: "", cat: "none" } : want);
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
  const boxes = [["budget-mois", "#bu_side_m"], ["budget-categories", "#bu_side_c"]], was = boxes.map(([, s]) => [...(pane.querySelector(s)?.childNodes || [])]);
  pane.innerHTML = `<div class="dash" id="bu_grid"><section class="card" data-k="bu-ops" data-w="8" data-h="7">
      <div class="card-h"><h2>Opérations</h2></div>
      <div class="bu-filters">
        <select id="bu_m" class="bu-sel"><option value="">Tous les mois</option>${d.months.map((m) => `<option value="${m}" ${m === f.month ? "selected" : ""}>${buMonthName(m)}</option>`).join("")}</select>
        <select id="bu_c" class="bu-sel"><option value="">Toutes les catégories</option><option value="none" ${f.cat === "none" ? "selected" : ""}>Sans catégorie</option>
          ${buTops().map((g) => [g, ...buKids(g.id)].map((c) => `<option value="${c.id}" ${c.id === f.cat ? "selected" : ""}>${c.parent ? "\u2003" : ""}${esc(c.name)}</option>`).join("")).join("")}</select>
        <input id="bu_q" type="search" placeholder="Rechercher" value="${esc(f.q || "")}">
      </div>
      <p class="muted small bu-count">${d.count} opération${d.count > 1 ? "s" : ""} · solde ${buSigned(d.total)}${d.count > d.items.length ? ` · ${d.items.length} affichées` : ""}</p>
      <ul class="list bu-ops">${d.items.map((t) => `<li data-id="${t.id}">
          <span class="t"><span translate="no" title="${esc(t.label)}">${esc(t.name)}</span><small>${cdDate(t.date)}${t.ia && t.cat ? " · classée par l'IA" : ""}</small></span>
          <span class="bu-c"><button class="bu-cb${t.cat ? "" : " none"}" type="button" aria-haspopup="dialog">${buFace(t.cat)}</button></span>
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
  boxes.forEach(([, s], i) => pane.querySelector(s).append(...was[i]));       // les deux cartes de droite restent affichées jusqu'à leurs nouveaux chiffres
  const side = () => boxes.forEach(([k, s]) => Promise.resolve(CD_DRAW[k](pane.querySelector(s), { month: f.month })).catch(() => {}));
  side();
  ouGrid(pane);
  const again = (extra = {}) => buOps(pane, { month: pane.querySelector("#bu_m").value, cat: pane.querySelector("#bu_c").value, q: pane.querySelector("#bu_q").value, ...extra });
  pane.querySelector("#bu_m").addEventListener("change", () => again());
  pane.querySelector("#bu_c").addEventListener("change", () => again());
  let t; pane.querySelector("#bu_q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => again(), 350); });
  pane.querySelectorAll(".bu-ops li[data-id]").forEach((li) => {
    const tx = d.items.find((x) => x.id === li.dataset.id);
    const btn = li.querySelector(".bu-cb"), sug = li.querySelector(".bu-sug");
    btn.addEventListener("click", async () => {
      const cat = await buPick(tx.cat, tx.amount < 0 ? "depense" : "revenu");
      if (cat === undefined || cat === (tx.cat || "")) return;
      let r;
      try { r = await send(`/budget/tx/${tx.id}`, "PUT", { cat }); if (cat.startsWith("k:")) await buLoadCats(); } catch (err) { toast(err.message); return; }
      tx.cat = r.cat;
      btn.innerHTML = buFace(r.cat);
      btn.classList.toggle("none", !r.cat);
      li.querySelector(".t small").textContent = cdDate(tx.date);
      side();
      sug.hidden = !r.like;
      if (!r.like) return;
      sug.innerHTML = `<span>${r.like > 1 ? `Classer pareil les ${r.like} autres opérations de` : "Classer pareil l'autre opération de"} <b translate="no">${esc(tx.name.split(" · ")[0])}</b> ?</span><button class="btn small" type="button">Oui</button>`;
      sug.querySelector("button").addEventListener("click", async () => {
        try { await send(`/budget/tx/${tx.id}`, "PUT", { cat: r.cat, all: true }); again(); } catch (err) { toast(err.message); }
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

/* Analyse du mois : le rythme des dépenses face à d'habitude, ce qui change, et où le mois devrait finir */
const bm0 = (v, sign) => cdMoney(v, { dec: 0, sign });
const bmDay = (d) => new Date(`${d.month}-${String(d.day).padStart(2, "0")}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
const bmRow = (icon, name, sub, val) => `<span class="dm-av">${icon}</span><span class="t">${name}<small>${sub}</small></span><span class="r">${val}</span>`, bmShop = (n) => `<span translate="no">${esc(n)}</span>`;
function bmChart(box, d, height) {                          // la courbe du mois, celle d'habitude en tirets, et la fin de mois estimée en pointillé
  const at = (j) => `${d.month}-${String(j).padStart(2, "0")}T12:00:00`, now = d.curve[d.day - 1] || 0, rest = d.end == null ? 0 : d.end - now;
  const u = d.usual, left = u.length ? u[d.days - 1] - u[d.day - 1] : 0;
  const pts = Array.from({ length: d.end == null ? d.day : d.days }, (_, i) => ({ t: at(i + 1), ...(u.length ? { w: u[i] } : {}),
    c: i < d.day ? d.curve[i] : now + rest * (left > 1 ? (u[i] - u[d.day - 1]) / left : (i + 1 - d.day) / (d.days - d.day)) }));
  if (pts.length < 2) { box.hidden = true; return; }
  fzChart(box, { points: pts, key: `bm-${d.month}`, money: true, color: "accent", candles: false, noChange: true, height, ...(d.end == null ? {} : { split: d.day - 1 }),
    fmt: (v) => bm0(v), when: (t) => new Date(t).toLocaleDateString("fr-FR", { day: "numeric", month: "long" }),
    extra: (i, f) => `${i >= d.day ? `<span class="fzc-x">estimation</span>` : ""}${u.length ? `<span class="fzc-x">${f(u[i])} d'habitude</span>` : ""}` });
}
const bmSay = (d) => (d.gap == null ? "" : `${Math.abs(d.gap) < 1 ? "comme d'habitude" : d.gap > 0 ? `<span class="neg">${bm0(d.gap)} de plus que d'habitude</span>` : `<span class="pos">${bm0(-d.gap)} de moins que d'habitude</span>`}${d.planned > 0 ? " · hors dépenses planifiées" : ""}`);
async function buMonth(pane, month) {
  const d = await api(`/budget/analyse${month ? `?month=${month}` : ""}`);
  if (!pane.isConnected) return;
  if (!month && !d.count && d.months.length && d.months[0] !== d.month) return buMonth(pane, d.months[0]);       // rien encore ce mois-ci : le dernier mois connu
  if (!d.months.length) {
    pane.innerHTML = `<section class="card"><div class="cd-empty"><p>Aucune opération. Importe le relevé de ta banque pour commencer.</p>
      <a class="btn" href="#/budget/importer">${shIcon("up")}<span>Importer un relevé</span></a></div></section>`;
    return;
  }
  const inc = d.expected || d.income, open = (cat) => `href="#/budget/operations" data-cat="${esc(cat || "none")}"`, icon = (id) => buIcon(buCat(id));
  const facts = [
    d.usual_now != null && ["D'habitude à cette date", bm0(d.usual_now)], d.end != null && ["Fin de mois estimée", bm0(d.end)],
    inc > 0 && [d.expected ? "Revenus attendus" : "Revenus", bm0(inc)], inc > 0 && [d.end != null ? "Reste estimé" : "Reste", bm0(inc - (d.end ?? d.spent)), inc < (d.end ?? d.spent) ? "neg" : ""],
    d.planned > 0 && ["Dépenses planifiées", bm0(d.planned)], d.small.n > 4 && [`Achats de moins de ${bm0(d.small.under)}`, `${d.small.n} · ${bm0(d.small.amount)}`]].filter(Boolean);
  const card = (k, w, title, body, more = "") => `<section class="card" data-k="bm-${k}" data-w="${w}"><div class="card-h"><h2>${title}</h2>${more}</div>${body}</section>`;
  const list = (l, none) => (l.length ? `<ul class="list cy-l">${l.map((x) => `<li><a class="cy-a" ${x[0]}>${x[1]}</a></li>`).join("")}</ul>` : `<p class="empty">${none}</p>`);
  pane.innerHTML = `<div class="dash" id="bm_grid">
    ${card("rythme", 8, "Dépenses", `<div class="cd-big">${cdMoney(d.spent)}</div><p class="cd-sub">${[d.now ? `au ${bmDay(d)}` : "", bmSay(d)].filter(Boolean).join(" · ") || "&nbsp;"}</p>
      <div class="bm-c" id="bm_c"></div><div class="bu-leg"><span><i class="bm-l"></i>Ce mois</span>${d.usual.length ? `<span><i class="bm-l u"></i>D'habitude</span>` : ""}${d.end != null ? `<span><i class="bm-l e"></i>Estimation</span>` : ""}</div>`,
      `<select id="bm_m" class="bu-sel" aria-label="Mois">${d.months.map((m) => `<option value="${m}" ${m === d.month ? "selected" : ""}>${buMonthName(m)}</option>`).join("")}</select>`)}
    ${card("reperes", 4, "Repères", `<ul class="bm-f">${facts.map(([k, v, c]) => `<li><span>${k}</span><b class="${c || ""}">${v}</b></li>`).join("")}</ul>
      ${d.budgets.length ? `<ul class="bu-cl bm-b">${d.budgets.map((c) => `<li><div class="bu-cl-h"><span>${esc(c.name)}</span><b>${cdMoney(c.spent)}<small class="muted"> / ${cdMoney(c.budget)}</small></b></div>
        <div class="bu-bar"><i class="${c.spent > c.budget ? "over" : ""}" style="width:${Math.min(100, Math.max(0, (c.spent / c.budget) * 100))}%"></i></div>${c.end != null && c.end > c.spent + 1 ? `<small class="muted">Fin de mois estimée : ${bm0(c.end)}</small>` : ""}</li>`).join("")}</ul>` : ""}`)}
    ${card("change", 4, "Par rapport à d'habitude", d.base < 2 ? `<p class="empty">La comparaison commence après deux mois complets d'opérations.</p>` : list(d.moves.slice(0, 6).map((x) => [open(x.id), bmRow(buIcon(x), `<span>${esc(x.name)}</span>`, `${bm0(x.spent)} au lieu de ${bm0(x.usual)}`, `<b class="${x.gap > 0 ? "neg" : "pos"}">${bm0(x.gap, true)}</b>`)]), "Rien d'inhabituel."))}
    ${card("top", 4, "Plus grosses dépenses", list(d.top.map((x) => [open(x.cat), bmRow(icon(x.cat), bmShop(x.name), cdDate(x.date), `<b>${cdMoney(x.amount)}</b>`)]), "Aucune dépense."))}
    ${card("commerces", 4, "Commerces fréquents", list(d.shops.map((x) => [open(x.cat), bmRow(icon(x.cat), bmShop(x.name), `${x.n} fois`, `<b>${cdMoney(x.amount)}</b>`)]), "Aucun commerce visité plusieurs fois."))}</div>`;
  bmChart(pane.querySelector("#bm_c"), d, 230);
  pane.querySelector("#bm_m").addEventListener("change", (e) => buMonth(pane, e.target.value));
  pane.querySelectorAll("[data-cat]").forEach((a) => a.addEventListener("click", () => { BU.want = { month: d.month, cat: a.dataset.cat }; }));
  ouGrid(pane);
}

/* Abonnements et charges qui reviennent chaque mois, repérés tout seuls */
const buSubRow = (x, own) => `<span class="dm-av">${buCat(x.cat) ? buIcon(buCat(x.cat)) : shIcon("receipt")}</span><span class="t"><span translate="no">${esc(x.name)}</span><small>${esc(plDay(x.next))}${own && x.months > 2 ? ` · depuis ${esc(ouMonth(x.since).toLowerCase())}` : ""}</small></span>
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

/* Catégories : les groupes, et ce que chacun contient */
const buPlace = (c) => {                                    // une catégorie est soit principale (et d'un type), soit rangée dans une autre
  const tops = buTops().filter((g) => g.id !== (c || {}).id && (!c || g.kind === c.kind)), alone = !c || !buKids(c.id).length;
  return `<option value="" disabled ${c ? "hidden" : ""}></option><optgroup label="Catégorie principale">${Object.entries(BU.kinds).map(([k, l]) => `<option value="k:${k}" ${(c ? !c.parent && c.kind === k : k === "depense") ? "selected" : ""}>${l}</option>`).join("")}</optgroup>
    ${alone && tops.length ? `<optgroup label="Rangée dans">${tops.map((g) => `<option value="${g.id}" ${c && c.parent === g.id ? "selected" : ""}>${esc(g.name)}</option>`).join("")}</optgroup>` : ""}`;
};
const buPlaced = (v) => (v.startsWith("k:") ? { kind: v.slice(2), parent: "" } : { parent: v });
const buCatRow = (c) => `<span class="gd-pi">${buIcon(c)}</span>
          <input class="bu-name" value="${esc(tr(c.name))}" maxlength="40" aria-label="Nom">
          <select class="bu-sel bu-kind" aria-label="Type">${buPlace(c)}</select>
          <input class="bu-bud ${c.kind !== "depense" ? "bu-nob" : ""}" inputmode="decimal" placeholder="Budget / mois" value="${c.budget ?? ""}" aria-label="Budget mensuel">
          <button class="icon-btn" type="button" data-del aria-label="Supprimer ${esc(c.name)}">${shIcon("trash")}</button>`;
async function buCategories(pane) {
  const r = await buLoadCats();
  if (!pane.isConnected) return;
  const sug = r.suggested.filter((s) => !s.have);
  pane.innerHTML = `${!r.items.length ? `<section class="card"><div class="card-h"><h2>Pour commencer</h2></div>
      <p class="muted small bu-intro">Coche les catégories qui te servent. Tu pourras les renommer, en ajouter et en supprimer.</p>
      <div class="bu-sugg">${sug.map((s) => `<label class="chip"><input type="checkbox" value="${esc(s.name)}" checked> ${esc(s.name)}</label>`).join("")}</div>
      <div class="actions"><button class="btn" type="button" id="bu_sg">Créer ces catégories</button></div></section>` : ""}
    <section class="card"><div class="card-h"><h2>Catégories</h2><span class="more">${r.items.length}</span></div>
      <p class="muted small bu-intro">Une catégorie détaillée s'ajoute toute seule quand une opération en a besoin. Un <b>mouvement interne</b> (virement vers ton épargne,
        remboursement entre tes comptes) ne compte ni en dépense ni en revenu.</p>
      ${r.items.length ? `<ul class="list bu-cats">${buTops().map((g) => { const kids = buKids(g.id), more = buMore(g.id); return `<li data-id="${g.id}">${buCatRow(g)}
          ${kids.length || more.length ? `<details class="bu-in" ${BU.open.has(g.id) ? "open" : ""}><summary><span>${kids.length ? kids.map((c) => esc(c.name)).join(" · ") : "Ajouter une catégorie détaillée"}</span></summary>
            ${kids.length ? `<ul>${kids.map((c) => `<li data-id="${c.id}">${buCatRow(c)}</li>`).join("")}</ul>` : ""}
            ${more.length ? `<div class="bu-pk">${more.map((c) => `<button class="bu-po" type="button" data-key="${c.id.slice(2)}">${shIcon("plus")}<span>${esc(c.name)}</span></button>`).join("")}</div>` : ""}</details>` : ""}</li>`; }).join("")}</ul>` : ""}
      <form class="cd-form" id="bu_cf"><label>Nouvelle catégorie<input id="bu_cn" maxlength="40" required></label>
        <label>Type<select id="bu_ck" class="bu-sel">${buPlace()}</select></label>
        <button class="btn" type="submit">Ajouter</button></form></section>`;
  i18nBlocks(pane);
  const redraw = () => buCategories(pane);
  const sg = pane.querySelector("#bu_sg");
  if (sg) sg.addEventListener("click", async () => {
    const names = [...pane.querySelectorAll(".bu-sugg input:checked")].map((x) => x.value);
    try { await send("/budget/categories", "POST", { names }); toast("Catégories créées."); redraw(); } catch (e) { toast(e.message); }
  });
  pane.querySelectorAll(".bu-cats li").forEach((li) => {
    const id = li.dataset.id, own = (s) => li.querySelector(`:scope > ${s}`);
    const put = async (body, all) => { try { await send(`/budget/categories/${id}`, "PUT", body); await buLoadCats(); if (all) redraw(); } catch (e) { toast(e.message); redraw(); } };
    own(".bu-name").addEventListener("change", (e) => put({ name: e.target.value }));
    own(".bu-kind").addEventListener("change", (e) => { if (!e.target.value.startsWith("k:")) BU.open.add(e.target.value); put(buPlaced(e.target.value), true); });
    own(".bu-bud").addEventListener("change", (e) => put({ budget: e.target.value }));
    bkConfirm(own("[data-del]"), "Supprimer ?", async () => { await api(`/budget/categories/${id}`, { method: "DELETE" }); redraw(); });
    const fold = own("details");
    if (fold) fold.addEventListener("toggle", () => BU.open[fold.open ? "add" : "delete"](id));
  });
  pane.querySelectorAll("[data-key]").forEach((b) => b.addEventListener("click", async () => {
    try { await send("/budget/categories", "POST", { key: b.dataset.key }); redraw(); } catch (e) { toast(e.message); }
  }));
  pane.querySelector("#bu_cf").addEventListener("submit", async (e) => {
    e.preventDefault();
    const at = pane.querySelector("#bu_ck").value;
    try { await send("/budget/categories", "POST", { name: pane.querySelector("#bu_cn").value, ...buPlaced(at) }); BU.open.add(at); redraw(); } catch (err) { toast(err.message); }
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
        <label>Catégorie<button class="bu-cb none" id="bu_rc" type="button" aria-haspopup="dialog">${buFace("", "Choisir")}</button></label><button class="btn" type="submit">Ajouter</button></form>`
        : `<p class="empty">Crée d'abord tes <a href="#/budget/categories">catégories</a>.</p>`}
      ${rules.length ? `<ul class="list bu-rules">${rules.map((r) => `<li><span class="t">« ${esc(r.contains)} »</span><span class="r">${buFull(r.cat)}</span>
        <button class="icon-btn" type="button" data-del="${r.id}" aria-label="Supprimer la règle ${esc(r.contains)}">${shIcon("trash")}</button></li>`).join("")}</ul>
        <div class="actions"><button class="btn secondary" type="button" id="bu_ra">Réappliquer à toutes les opérations</button></div>` : ""}
    </section>`;
  const redraw = () => buRules(pane);
  const f = pane.querySelector("#bu_rf"), c = pane.querySelector("#bu_rc");
  let cat = "";
  if (c) c.addEventListener("click", async () => {
    const v = await buPick(cat, "depense", false);
    if (v) { cat = v; c.innerHTML = buFace(v); c.classList.remove("none"); }
  });
  if (f) f.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { const r = await send("/budget/rules", "POST", { contains: pane.querySelector("#bu_rw").value, cat }); if (cat.startsWith("k:")) await buLoadCats(); toast(`Règle ajoutée${r.applied ? `, ${r.applied} opération${r.applied > 1 ? "s" : ""} classée${r.applied > 1 ? "s" : ""}` : ""}.`); redraw(); }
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
CD_CATALOG["budget-analyse"] = { title: "Analyse du mois", desc: "Le rythme de tes dépenses face à d'habitude, et la fin de mois estimée.", icon: "trend", w: 6 };
CD_CATALOG.abonnements = { title: "Abonnements", desc: "Les prélèvements qui reviennent chaque mois, le prochain d'abord.", icon: "receipt", w: 4 };
CD_ORDER.push("budget-mois", "budget-analyse", "budget-categories", "budget-evolution", "operations", "abonnements");
async function buCardData(b, month) {
  const s = await api(`/budget/summary${month ? `?month=${month}` : ""}`);
  if (!s.has_data) {
    b.innerHTML = `<div class="cd-empty bu-none"><p>Importe le relevé de ta banque pour suivre ton budget.</p>
      <div class="dm-fill"><a class="btn secondary small" href="#/budget/importer">Importer un relevé</a><a class="btn secondary small" href="#/reglages/banque">Relier ma banque</a></div></div>`;
    return null;
  }
  return s;
}
Object.assign(CD_DRAW, {
  async "budget-mois"(b, c = {}) {
    const s = await buCardData(b, c.month); if (!s) return;
    const pct = s.budget ? Math.min(100, (s.budget_spent / s.budget) * 100) : null, left = s.expected ? s.expected - s.spent : s.left;
    b.innerHTML = `<p class="cd-sub">${buMonthName(s.month)}</p>
      <div class="cd-big ${left < 0 ? "neg" : ""}">${cdMoney(left)}</div><p class="cd-sub">${s.expected ? "reste à vivre prévu" : "reste à vivre"}</p>
      <div class="cd-kv">${s.expected ? `<span title="D'après tes derniers mois : les revenus de celui-ci ne sont pas encore arrivés.">Revenus attendus<b>${cdMoney(s.expected)}</b></span>` : `<span>Revenus<b>${cdMoney(s.income)}</b></span>`}<span>Dépenses<b>${cdMoney(s.spent)}</b></span></div>
      ${pct != null ? `<div class="bu-bar"><i class="${pct >= 100 ? "over" : ""}" style="width:${pct}%"></i></div><p class="muted small">${cdMoney(s.budget_spent)} sur ${cdMoney(s.budget)} de budgets (${Math.round((s.budget_spent / s.budget) * 100)} %)</p>` : ""}
      ${s.uncategorized ? `<p class="small"><a href="#/budget/a-classer">${s.uncategorized} opération${s.uncategorized > 1 ? "s" : ""} à classer</a></p>` : ""}`;
  },
  async "budget-categories"(b, card = {}) {
    const s = await buCardData(b, card.month); if (!s) return;
    if (!s.by_cat.length) { b.innerHTML = `<p class="empty">Aucune dépense en ${buMonthName(s.month).toLowerCase()}.</p>`; return; }
    const max = Math.max(...s.by_cat.map((c) => Math.max(c.spent, c.budget || 0)), 1);
    const sum = (c) => `<b>${cdMoney(c.spent)}${c.budget ? `<small class="muted"> / ${cdMoney(c.budget)}</small>` : ""}</b>`;
    const line = (c) => `<div class="bu-cl-h"><span>${esc(c.name)}</span>${sum(c)}</div><div class="bu-bar"><i class="${c.budget && c.spent > c.budget ? "over" : ""}" style="width:${Math.min(100, Math.max(0, (c.spent / (c.budget || max)) * 100))}%"></i></div>`;
    b.innerHTML = `<ul class="bu-cl">${s.by_cat.slice(0, 8).map((c) => `<li>${c.subs.length ? `<details data-g="${c.id}" ${BU.open.has(`m${c.id}`) ? "open" : ""}><summary>${line(c)}</summary>
        <ul>${c.subs.map((x) => `<li><a href="#/budget/operations" data-cat="${x.id}">${buIcon(x)}<span>${esc(x.name)}</span>${sum(x)}</a></li>`).join("")}</ul></details>` : line(c)}</li>`).join("")}</ul>
      <p class="small"><a href="#/budget/operations">Voir les opérations</a></p>`;
    b.querySelectorAll("details").forEach((d) => d.addEventListener("toggle", () => BU.open[d.open ? "add" : "delete"](`m${d.dataset.g}`)));
    b.querySelectorAll("[data-cat]").forEach((a) => a.addEventListener("click", (e) => {
      const want = { month: s.month, cat: a.dataset.cat }, pane = b.closest("#bu_pane");
      if (pane) { e.preventDefault(); buOps(pane, want); } else BU.want = want;
    }));
  },
  async "budget-analyse"(b) {
    const s = await buCardData(b); if (!s) return;
    const d = await api("/budget/analyse");
    b.innerHTML = `<div class="cd-big">${cdMoney(d.spent)}</div><p class="cd-sub">${[`au ${bmDay(d)}`, bmSay(d)].filter(Boolean).join(" · ")}</p><div class="bm-c"></div>
      <p class="small">${d.end != null ? `<span class="muted">Fin de mois estimée : ${bm0(d.end)}</span> · ` : ""}<a href="#/budget/analyse">Voir l'analyse</a></p>`;
    bmChart(b.querySelector(".bm-c"), d, 150);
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
