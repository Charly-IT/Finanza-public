/* Finanza : cartes de l'épargne (mouvements, rendement, réserve) et liste « À faire ». Préfixe ep. */

const EP_KIND = { versement: "Versement", retrait: "Retrait", interets: "Intérêts", transfert: "D'un livret à l'autre" };
const epDate = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", ...(d.slice(0, 4) === cdToday().slice(0, 4) ? {} : { year: "numeric" }) });

/* ================= Mouvements ================= */
Object.assign(CD_CATALOG, {
  mouvements: { title: "Mouvements d'épargne", desc: "Ce qui entre et sort de tes livrets, avec le total de l'année.", icon: "sync", w: 6 },
  rendement: { title: "Ce que rapporte ton épargne", desc: "Le taux de tes livrets, l'inflation et les intérêts d'une année.", icon: "trend", w: 12 },
  "s-reserve": { title: "Réservé aux dépenses planifiées", desc: "Chiffre clé : ce qui est déjà de côté pour tes dépenses planifiées.", icon: "cal", w: 4, own: true },
  afaire: { title: "À faire", desc: "Une liste à cocher, à toi de la remplir.", icon: "check", w: 4 },
});
CD_ORDER.push("mouvements", "rendement", "s-reserve", "afaire");

CD_DRAW.mouvements = async (b, _c, data) => {
  const d = data || await api("/epargne/mouvements");
  if (!d.accounts.length) return cdNoAccount(b, "Ajoute un livret : ses mouvements s'affichent ici.");
  const who = Object.fromEntries(d.accounts.map((a) => [a.id, a.name])), many = d.accounts.length > 1, mine = d.accounts.filter((a) => !a.auto);
  const row = (x) => {
    const n = x.name || EP_KIND[x.kind], own = [x.note, many ? who[x.account] : ""].filter(Boolean).map((t) => `<span translate="no">${esc(t)}</span>`);
    const sub = [...(x.name && x.kind === "transfert" ? [EP_KIND.transfert] : []), ...own].join(" · ");
    return `<li><div class="cy-a"><span class="dm-av">${shIcon(x.kind === "interets" ? "coins" : x.kind === "transfert" ? "sync" : x.amount > 0 ? "up" : "down")}</span>
      <span class="t">${x.name ? `<span translate="no">${esc(n)}</span>` : esc(n)}<small>${epDate(x.date)}${sub ? ` · ${sub}` : ""}</small></span><span class="r">${buSigned(x.amount)}</span></div></li>`;
  };
  const list = (l) => `<ul class="list cy-l">${l.map(row).join("")}</ul>`, top = 5;
  b.innerHTML = `<div class="dm-facts ep-f">${ouFact(`Versé en ${d.year}`, cdMoney(d.in, { dec: 0 }), d.in ? "pos" : "")}${ouFact(d.outs > 1 ? `Retiré en ${d.outs} fois` : "Retiré", cdMoney(d.out, { dec: 0 }))}${d.interest ? ouFact("Intérêts", cdMoney(d.interest, { dec: 0 }), "pos") : ""}</div>
    ${d.items.length ? list(d.items.slice(0, top)) : `<p class="muted small">Aucun mouvement pour l'instant.</p>`}
    ${d.items.length > top ? `<details class="bo-rest"><summary>${d.items.length - top} de plus</summary>${list(d.items.slice(top))}</details>` : ""}
    ${mine.length ? `<div><button class="btn secondary small" type="button" data-new>Noter un mouvement</button></div>
    <form class="cd-form ep-n" hidden autocomplete="off"><label>Sens<select name="way"><option value="ajout">Versement</option><option value="retrait">Retrait</option></select></label>
      <label>Montant<input name="amount" data-money inputmode="decimal" placeholder="0,00" required></label><label>Libellé<input name="name" maxlength="40" placeholder="Facultatif"></label>
      <label>Date<input name="date" type="date" value="${cdToday()}" max="${cdToday()}" required></label>
      ${mine.length > 1 ? `<label>Livret<select name="account">${mine.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join("")}</select></label>` : ""}<button class="btn" type="submit">Noter</button></form>` : ""}`;
  const f = b.querySelector("form"), more = b.querySelector("details");
  if (more) more.addEventListener("toggle", () => fzgApply());
  if (!f) return;
  b.querySelector("[data-new]").addEventListener("click", () => { f.hidden = !f.hidden; fzgApply(); if (!f.hidden) f.querySelector("[name=amount]").focus(); });
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { const r = await send("/epargne/mouvements", "POST", { account: mine[0].id, ...Object.fromEntries(new FormData(f)) }); toast("Mouvement noté."); await CD_DRAW.mouvements(b, _c, r); fzgApply(); } catch (err) { toast(err.message); }
  });
};

/* ================= Rendement ================= */
CD_DRAW.rendement = async (b) => {
  const d = await api("/epargne/rendement");
  if (d.rate == null) return cdNoAccount(b, "Ajoute un livret avec son solde : Finanza calcule ce qu'il rapporte.");
  const pc = (v, s = "%") => `${v < 0 ? "−" : ""}${Math.abs(v).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} ${s}`;
  b.innerHTML = `<div class="dm-facts ep-y">${ouFact(d.one ? `Taux · ${esc(d.one)}` : "Taux moyen", pc(d.rate))}${d.inflation.source === "aucune" ? "" : ouFact("Inflation", pc(d.inflation.value))}
      ${d.real == null ? "" : ouFact("Rendement réel", `${d.real > 0 ? "+" : ""}${pc(d.real, "pt")}`, d.real < 0 ? "neg" : "pos")}${ouFact(d.taxed ? "Intérêts sur un an, avant impôt" : "Intérêts sur un an", `≈ ${cdMoney(d.gain, { dec: 0 })}`)}</div>
    ${d.better ? `<p class="muted small">${esc(d.better.name)} : ${pc(d.better.rate)}${d.better.name === "LEP" ? ", sous condition de revenus" : ""}.</p>` : ""}`;
  if (!d.livret) return;
  try {
    const m = await api("/marches/epargne"), l = m.livret, box = b.querySelector(".ep-y");
    if (box && l && l.estimate != null && l.next) { box.insertAdjacentHTML("beforeend", ouFact(`Livret A au ${ouDay(l.next)}, estimé`, `≈ ${pc(l.estimate)}`)); fzgApply(); }
  } catch { /* source des taux coupée : le reste suffit */ }
};
CD_DRAW["s-reserve"] = async (b) => {
  const [p, o] = await Promise.all([api("/plan"), api("/prevues")]), n = o.items[0];
  if (!n) return dmStat(b, "Réservé aux dépenses planifiées", "—", "aucune dépense notée", "", "#/plan/planifiees");
  dmStat(b, "Réservé aux dépenses planifiées", cdMoney(p.reserve || 0, { dec: 0 }), `prochaine : <span translate="no">${esc(n.name)}</span>, ${ouIn(n.days)}`, "", "#/plan/planifiees");
};

/* ================= À faire ================= */
CD_DRAW.afaire = async (b, _c, data) => {
  const d = data || await api("/afaire"), open = d.items.filter((x) => !x.done), past = d.items.filter((x) => x.done);
  const row = (x) => `<li class="${x.done ? "ok" : ""}"><button class="ou-ck" type="button" data-ck="${x.id}" aria-pressed="${!!x.done}" aria-label="${x.done ? "Décocher" : "Marquer comme fait"} : ${esc(x.text)}">${shIcon("check")}</button>
    <span class="t"><span translate="no">${esc(x.text)}</span>${x.note ? `<small translate="no">${esc(x.note)}</small>` : ""}</span><button class="icon-btn" type="button" data-rm="${x.id}" aria-label="Supprimer ${esc(x.text)}">${shIcon("trash")}</button></li>`;
  const list = (l) => `<ul class="list ou-steps ep-t">${l.map(row).join("")}</ul>`;
  b.innerHTML = `${d.items.length ? `<div class="ou-row"><span class="muted small">${d.done} fait${d.done > 1 ? "s" : ""} sur ${d.items.length}</span></div><div class="bu-bar"><i class="${open.length ? "" : "done"}" style="width:${(d.done / d.items.length) * 100}%"></i></div>` : ""}
    ${open.length ? list(open) : ""}${past.length ? `<details class="bo-rest"><summary>Déjà fait</summary>${list(past)}</details>` : ""}
    <form class="ep-a" autocomplete="off"><input name="text" maxlength="160" placeholder="Ajouter une ligne" aria-label="Ajouter une ligne" required><button class="icon-btn" type="submit" aria-label="Ajouter">${shIcon("plus")}</button></form>`;
  const redo = async (r) => { await CD_DRAW.afaire(b, _c, r); fzgApply(); }, act = async (fn) => { try { await redo(await fn()); } catch (e) { toast(e.message); } };
  const more = b.querySelector("details");
  if (more) more.addEventListener("toggle", () => fzgApply());
  b.querySelectorAll("[data-ck]").forEach((x) => x.addEventListener("click", () => act(() => send(`/afaire/${x.dataset.ck}`, "PUT", { done: x.getAttribute("aria-pressed") !== "true" }))));
  b.querySelectorAll("[data-rm]").forEach((x) => x.addEventListener("click", () => act(() => api(`/afaire/${x.dataset.rm}`, { method: "DELETE" }))));
  b.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); act(() => send("/afaire", "POST", { text: e.target.text.value })); });
};
