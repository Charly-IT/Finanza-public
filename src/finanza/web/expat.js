/* Finanza : expatriation. Comparer des destinations : salaire net, coût de la vie, somme à avoir avant de partir. Préfixe ex. */

/* Pays dont la monnaie se convertit au cours du jour */
const EX_CUR = { AU: "AUD", BR: "BRL", CA: "CAD", CH: "CHF", CI: "XOF", CN: "CNY", CZ: "CZK", DK: "DKK", GB: "GBP", HK: "HKD", HU: "HUF", ID: "IDR", IL: "ILS", IN: "INR", IS: "ISK", JP: "JPY",
  KR: "KRW", MA: "MAD", MX: "MXN", MY: "MYR", NO: "NOK", NZ: "NZD", PH: "PHP", PL: "PLN", RO: "RON", SE: "SEK", SG: "SGD", SN: "XOF", TH: "THB", TR: "TRY", US: "USD", ZA: "ZAR",
  ...Object.fromEntries("AT BE BG CY DE EE ES FI FR GR HR IE IT LT LU LV MT NL PT SI SK".split(" ").map((c) => [c, "EUR"])) };
const exMoney = (v, cur) => new Intl.NumberFormat("fr-FR", { style: "currency", currency: cur, minimumFractionDigits: 0, maximumFractionDigits: 0 }).format(v || 0).replace("-", "−");
const exHK = () => (/^(de|nl)/.test(I18N_LOCALE) ? "Hongkong" : "Hong Kong");                     // le navigateur écrit « R.A.S. chinoise de Hong Kong »
const exLand = (c, name = "") => { let n = c; try { n = c === "HK" ? exHK() : new Intl.DisplayNames(I18N_LOCALE, { type: "region" }).of(c) || c; } catch { /* code affiché */ } return name && n.toLowerCase().includes(name.toLowerCase()) ? "" : n; };
const exNum = (v) => (v ? String(v).replace(".", ",") : "");

async function exRender(app) {
  ouTitle("Expatriation");
  await cdProfile();
  const s = await api("/expatriation");
  if (app.isConnected) exDraw(app, s);
}
function exDraw(app, s) {
  const m = s.months, y = Math.floor(m / 12), r = m % 12;
  const wait = !y ? `dans ${r} mois` : !r ? (y > 1 ? `dans ${y} ans` : "dans un an") : y > 1 ? `dans ${y} ans et ${r} mois` : `dans un an et ${r} mois`;
  app.innerHTML = `<div class="topline"><h1>Expatriation</h1><span class="spacer"></span>${ouAct("ex_new", "Ajouter une destination")}</div>
    <div id="ex_add"></div>
    <div class="dash" id="ou_grid"><section class="card" data-k="ex-top" data-w="12"><div class="pj-kpis ex-k">
        <div><small>Départ prévu</small><input type="month" id="ex_date" min="${s.first}" value="${s.date || ""}" aria-label="Mois du départ"><span class="muted small">${s.date ? wait : "Choisis le mois du départ"}</span></div>
        ${s.ready == null ? "" : `<div><small>Épargne prévue au départ</small><b class="cd-big">${cdMoney(s.ready, { dec: 0 })}</b><a class="small" href="#/projection">Voir la projection</a></div>`}
        ${s.best ? `<div><small>Là où tu épargnerais le plus</small><b class="cd-big" translate="no">${esc(s.best.name)}</b><span class="small pos">${cdMoney(s.best.save, { dec: 0 })} par mois</span></div>` : ""}</div></section>
      ${s.items.map((d) => exCard(d, s)).join("") || `<section class="card" data-k="ex-none" data-w="12"><div class="cd-empty"><p>Ajoute une destination : Finanza calcule le salaire net, ce qu'il te resterait chaque mois et la somme à avoir avant de partir.</p></div></section>`}</div>`;
  const again = (x) => exDraw(app, x);
  $("#ex_date").addEventListener("change", async (e) => { try { again(await send("/expatriation", "PUT", { date: e.target.value || null })); } catch (err) { toast(err.message); } });
  $("#ex_new").addEventListener("click", () => ($("#ex_add").firstChild ? ($("#ex_add").innerHTML = "") : exForm(s, null, again)));
  app.querySelectorAll("[data-ed]").forEach((b) => b.addEventListener("click", () => exForm(s, s.items.find((d) => d.id === b.dataset.ed), again)));
  const more = [...app.querySelectorAll(".ex-d")];                 // côte à côte, les détails s'ouvrent ensemble : ils se comparent
  more.forEach((x) => x.addEventListener("toggle", () => { if (window.innerWidth > 760) more.forEach((y) => { if (y.open !== x.open) y.open = x.open; }); }));
  ouGrid(app);
}
const exCard = (d, s) => {
  const h = d.home, loc = (v) => exMoney(v, d.currency), local = d.currency !== s.currency && h;
  const eur = (k) => (h ? cdMoney(h[k], { dec: 0 }) : loc(d[k])), two = (k) => `${eur(k)}${local ? `<small>${loc(d[k])}</small>` : ""}`;
  const li = (n, v) => `<li><span class="t">${esc(n)}</span><span class="r">${loc(v)}</span></li>`;
  const w = s.items.length === 1 ? 12 : s.items.length === 2 || s.items.length === 4 ? 6 : 4;
  return `<section class="card ex-c" data-k="ex-${d.id}" data-w="${w}"><div class="card-h"><h2><span translate="no">${esc(d.name)}</span>${d.country && exLand(d.country, d.name) ? `<small>${esc(exLand(d.country))}</small>` : ""}</h2><button class="btn secondary small" type="button" data-ed="${d.id}">Modifier</button></div>
    ${d.gross ? `<div class="ou-row"><b class="cd-big">${eur("net")}</b><span class="muted small">net par mois${local ? ` · ${loc(d.net)}` : ""}</span></div>` : `<p class="muted small">Ajoute le salaire brut pour savoir ce qu'il te resterait.</p>`}
    <div class="dm-facts">${ouFact("Dépenses", two("spend"))}${d.save == null ? "" : ouFact(`Épargne${d.save_pct > 0 ? ` · ${d.save_pct} %` : ""}`, two("save"), d.save >= 0 ? "pos" : "neg")}${ouFact("Installation", two("install"))}${ouFact("Loyer", two("rent"))}</div>
    <ul class="list ex-l"><li><span class="t">Pour partir tranquille<small>Installation et ${s.calm} mois de dépenses</small></span><b class="r">${eur("calm")}</b></li>
      ${d.ready ? `<li class="ex-b"><div class="bu-bar"><i class="${d.ready.ok ? "done" : ""}" style="width:${d.ready.pct}%"></i></div><small class="${d.ready.ok ? "pos" : "muted"}">${d.ready.ok ? "Couvert par ton épargne prévue" : `Il manquerait ${cdMoney(d.ready.missing, { dec: 0 })}`}</small></li>` : ""}
      <li><span class="t">Avec un contrat signé<small>Installation et un mois de dépenses</small></span><b class="r">${eur("least")}</b></li></ul>
    <details class="rg-more ex-d"><summary><span class="t">Détail</span></summary><div>
      <h3 class="cd-h3">Dépenses par mois</h3><ul class="list">${d.rent ? li("Loyer", d.rent) : ""}${d.costs.map((c) => li(c.name, c.amount)).join("")}</ul>
      ${d.install ? `<h3 class="cd-h3">Installation</h3><ul class="list">${d.advance ? li("Loyers d'avance", d.advance) : ""}${d.setup.map((c) => li(c.name, c.amount)).join("")}</ul>` : ""}
      ${d.gross ? `<h3 class="cd-h3">Salaire par mois</h3><ul class="list">${li("Brut", d.gross_month)}${d.social_month ? li("Cotisations", -d.social_month) : ""}${d.tax_month ? li("Impôt", -d.tax_month) : ""}</ul>` : ""}
      ${d.note ? `<p class="muted small" translate="no">${esc(d.note)}</p>` : ""}</div></details></section>`;
};
function exForm(s, d, again) {
  const box = $("#ex_add"), v = d || { country: "", currency: s.currency, per: "an", costs: ["Courses", "Transports", "Assurance santé", "Loisirs"].map((name) => ({ name })), setup: ["Voyage", "Meubles et équipement", "Démarches"].map((name) => ({ name })) };
  const lands = Object.keys(EX_CUR).map((c) => [c, exLand(c)]).sort((a, b) => a[1].localeCompare(b[1])), curs = [...new Set([...Object.values(EX_CUR), s.currency, v.currency])].sort();
  const f = (n, l, x, ph = "") => `<label>${l}<input name="${n}" data-money inputmode="decimal" value="${exNum(x)}" placeholder="${ph}"></label>`, u = (n, l, x, e, ph = "") => `<label>${l}<span class="pj-in"><input name="${n}" inputmode="decimal" value="${exNum(x)}" placeholder="${ph}"><em>${e}</em></span></label>`;
  box.innerHTML = `<section class="card ou-pf"><div class="card-h"><h2>${d ? `<span translate="no">${esc(d.name)}</span>` : "Nouvelle destination"}</h2></div><form autocomplete="off" id="ex_f"><div class="cd-form ex-f">
      <label>Destination<input name="name" maxlength="40" value="${esc(v.name || "")}" placeholder="Ex. une ville" required></label>
      <label>Pays<select name="country"><option value=""></option>${lands.map(([c, n]) => `<option value="${c}" ${c === v.country ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
      <label>Monnaie<select name="currency" translate="no">${curs.map((c) => `<option ${c === v.currency ? "selected" : ""}>${c}</option>`).join("")}</select></label>
      ${f("rent", "Loyer par mois", v.rent)}${f("gross", "Salaire brut", v.gross)}
      <label>Salaire donné<select name="per"><option value="an">par an</option><option value="mois" ${v.per === "mois" ? "selected" : ""}>par mois</option></select></label>
      ${u("social", "Cotisations", v.social, "%")}${u("tax", "Impôt", v.tax, "%", v.scale ? "Barème" : "")}${u("upfront", "Loyers d'avance", v.upfront, "mois")}
      <label class="ex-n">Note<input name="note" maxlength="400" value="${esc(v.note || "")}"></label></div>
      <div class="ex-r"><div><h3 class="cd-h3">Autres dépenses par mois</h3><div class="pl-rows" id="ex_costs"></div></div><div><h3 class="cd-h3">Installation</h3><div class="pl-rows" id="ex_setup"></div></div></div>
      <div class="actions"><button class="btn" type="submit">${d ? "Enregistrer" : "Ajouter"}</button>${d ? `<button class="btn secondary" type="button" id="ex_del">Supprimer</button>` : ""}<button class="btn secondary" type="button" id="ex_no">Annuler</button></div></form></section>`;
  const form = $("#ex_f"), line = (x) => `<input data-f="name" value="${esc(x.name || "")}" maxlength="40" placeholder="Nom" aria-label="Nom"><input data-f="amount" value="${exNum(x.amount)}" data-money inputmode="decimal" placeholder="Montant" aria-label="Montant">`;
  const costs = plRows($("#ex_costs"), v.costs, line, "Ajouter une dépense"), setup = plRows($("#ex_setup"), v.setup, line, "Ajouter une dépense");
  form.querySelector("[name=country]").addEventListener("change", (e) => { const c = EX_CUR[e.target.value]; if (c) form.querySelector("[name=currency]").value = c; });
  $("#ex_no").addEventListener("click", () => { box.innerHTML = ""; });
  if (d) bkConfirm($("#ex_del"), "Supprimer ?", async () => again(await api(`/expatriation/${d.id}`, { method: "DELETE" })));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(["name", "country", "currency", "rent", "gross", "per", "social", "tax", "upfront", "note"].map((k) => [k, ouV(form, k)]));
    try { again(await send(`/expatriation${d ? `/${d.id}` : ""}`, d ? "PUT" : "POST", { ...body, costs: costs().filter((x) => x.name && x.amount), setup: setup().filter((x) => x.name && x.amount) })); toast(d ? "Enregistré." : "Destination ajoutée."); } catch (err) { toast(err.message); }
  });
  shTop();
  if (!d) form.querySelector("input").focus({ preventScroll: true });
}

TOOLS.expatriation = { title: "Expatriation", icon: "globe", optional: true, desc: "Comparer des destinations : salaire net, coût de la vie et somme à avoir avant de partir.", render: exRender };
