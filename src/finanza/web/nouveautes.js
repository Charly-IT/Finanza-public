/* Finanza : la fenêtre des nouveautés. Elle s'ouvre une seule fois après une mise à jour, puis à la demande (Réglages › Mises à jour).
   Une entrée par version qui apporte quelque chose, la plus récente d'abord. Une version de corrections n'en a pas : rien ne s'ouvre.
   Une entrée : v, deux dessins (NV_ART) avec leur légende, un bouton facultatif, et des parties de trois points, tous vrais et courts. */
const NV = [
  { v: "2.1.0", art: [["cats", "84 catégories"], ["doss", "Fiches de paye"]], go: ["#/budget/analyse", "Voir l'analyse du mois"], parts: [
    { cat: "Budget", t: "Des catégories précises, trouvées toutes seules",
      p: "Finanza lit le libellé de chaque opération et reconnaît le commerce, le virement ou l'abonnement. Tes catégories, tes budgets et tes choix ne changent pas.",
      l: [["list", "84 catégories", "Une catégorie détaillée s'ajoute quand une opération en a besoin."],
        ["sync", "Virements entre tes comptes", "Reconnus, ils ne comptent plus en revenus ni en dépenses."],
        ["check", "Un choix, tout le commerce", "Change une catégorie : Finanza propose de classer pareil les autres opérations."]] },
    { cat: "Budget", t: "L'analyse du mois",
      p: "Le rythme de tes dépenses, jour après jour, face à d'habitude.",
      l: [["trend", "Fin de mois estimée", "Calculée avec tes mois précédents et tes dépenses planifiées."],
        ["bars", "Ce qui monte, ce qui baisse", "Catégorie par catégorie."],
        ["receipt", "Plus grosses dépenses", "Et les commerces où tu vas le plus souvent."]] },
    { cat: "Paie", t: "Un dossier pour tes fiches de paye",
      p: "Dépose le PDF dans Documents › Finanza › Fiches de paye : la fiche s'ajoute toute seule.",
      l: [["folder", "À portée de main", "La page Paie montre le dossier et l'ouvre d'un clic."],
        ["alert", "À vérifier", "Un fichier illisible est signalé, avec la raison."],
        ["shield", "Tes fichiers restent intacts", "Finanza les lit sans les déplacer ni les modifier."]] },
    { up: true, cat: "Partout", t: "Des pages plus calmes, des liaisons plus sûres",
      p: "Une page ouverte se met à jour sans clignoter et garde sa place.",
      l: [["chip", "IA locale au choix", "Des modèles gratuits plus forts, si ton PC a assez de mémoire."],
        ["bank", "Finary et banque", "Leur page s'ouvre dans ton navigateur, puis te ramène dans Finanza."],
        ["globe", "Taux de la BCE", "Lu sur un second chemin quand le premier ne répond pas."]] },
  ] },
  { v: "2.0.0", art: [["mois", "Plan du mois"], ["vif", "Cours en direct"]], go: ["#/plan", "Voir le plan du mois"], parts: [
    { cat: "Plan du mois", t: "Ta paye, répartie dès qu'elle arrive",
      p: "Finanza repère ta paye, garde ce qu'il faut pour tes charges et tes dépenses prévues, puis te dit ce que tu peux épargner et placer.",
      l: [["cal", "Dépenses planifiées", "Assurance, vacances, cadeaux : chaque paye met sa part de côté."],
        ["sync", "Abonnements repérés", "Une alerte te prévient quand un prix augmente."],
        ["list", "Bilan de la semaine", "Le dimanche soir : ce que tu as dépensé et ce qu'il reste."]] },
    { cat: "Placements", t: "Les cours en direct",
      p: "Actions, fonds, indices et cryptos évoluent sous tes yeux, sans clé ni abonnement.",
      l: [["trend", "La séance du jour", "Chaque fiche a sa courbe d'un jour et de cinq jours."],
        ["bell", "Seuil de sortie", "Calculé pour chaque action que tu détiens, avec une alerte s'il est atteint."],
        ["news", "Actualités et dividendes", "Les nouvelles de la société et la date de détachement, sur sa fiche."]] },
    { cat: "Analyse", t: "Des idées et un plan d'achat à toi",
      p: "Chaque jour, Finanza passe en revue les grandes sociétés américaines et européennes et te montre les mieux notées.",
      l: [["wallet", "Plan d'achat", "Ton budget du mois, réparti entre tes fonds et tes actions, frais compris."],
        ["coins", "Crypto", "Prix moyen de chaque portefeuille, marché, et un simulateur en argent fictif."],
        ["bank", "Finary et Interactive Brokers", "Reliés en lecture seule, ces comptes se tiennent à jour tout seuls."]] },
    { cat: "Compte", t: "Tes données te suivent d'un appareil à l'autre",
      p: "Avec un compte Finanza, facultatif, tu retrouves tout en te connectant, sans rien relier de nouveau.",
      l: [["shield", "Chiffrées sur ton ordinateur", "Le serveur garde un paquet fermé qu'il ne peut pas lire."],
        ["device", "Plusieurs appareils", "Ce que tu changes sur l'un arrive sur l'autre."],
        ["lock", "Code de secours", "Il rouvre ton compte si tu oublies ton mot de passe."]] },
    { cat: "Projection", t: "Une projection qui suit ton plan",
      p: "Chaque compte avance à son rythme, avec tes versements, l'inflation et les impôts de ton pays.",
      l: [["target", "Dates clés", "Le mois où tu atteins ton coussin, un palier ou un objectif."],
        ["globe", "Expatriation", "Le reste à vivre comparé entre plusieurs villes, loyer et impôts compris."],
        ["receipt", "Impôts", "Tes ventes et tes dividendes, rangés par case de la déclaration."]] },
    { up: true, cat: "Partout", t: "Plus complet, et toujours à ta main",
      p: "De nouvelles cartes pour l'Accueil, l'Épargne, les Placements et les Dépenses, à poser où tu veux.",
      l: [["image", "Photo de fond", "Le thème Verre accepte la photo de ton choix."],
        ["book", "Fiches de paye", "L'original reste sur ton PC et se rouvre d'un clic."],
        ["check", "À faire", "Ta liste et tes charges fixes, sur la page de ton choix."]] },
  ] },
  { v: "1.16.0", art: [["reg", "Réglages sur une page"], ["rel", "Relevés de banque"]], go: ["#/reglages", "Ouvrir les réglages"], parts: [
    { cat: "Réglages", t: "Tous les réglages sur une seule page",
      p: "Ce qui change souvent se règle sur place. Le reste affiche sa valeur du moment et s'ouvre d'un clic.",
      l: [["check", "Enregistré tout de suite", "Un interrupteur, une liste : plus de bouton à chercher."],
        ["bank", "Un écran par sujet", "La banque, les imports automatiques et les alertes ont chacun le leur."],
        ["device", "Plus court sur téléphone", "Moitié moins à faire défiler."]] },
    { cat: "Budget", t: "Le relevé de ta banque en CSV, Excel, OFX ou QIF",
      p: "Télécharge tes opérations depuis l'espace client de ta banque : Finanza reconnaît les colonnes, dans sept langues.",
      l: [["list", "Colonnes au choix", "Format inconnu ? Montre la date, le libellé et le montant : Finanza s'en souvient."],
        ["sync", "Import annulable", "Un mauvais fichier ? « Derniers imports » retire ses opérations."],
        ["shield", "Toujours sans doublon", "Même si tu changes de format de fichier d'un mois à l'autre."]] },
    { up: true, cat: "Placements", t: "Le fichier de ton courtier, en CSV ou en Excel",
      p: "Les colonnes sont reconnues dans les sept langues de Finanza.",
      l: [["trend", "Relevé Interactive Brokers", "Le relevé d'activité complet est lu tel quel."],
        ["bars", "Classeurs Excel", "Les fichiers .xlsx et .xls s'importent directement."],
        ["coins", "Prix de revient", "Repris du fichier, ou calculé depuis le montant investi."]] },
  ] },
  { v: "1.15.0", art: [["maj", "Mise à jour en arrière-plan"], ["code", "Code oublié"]], go: ["#/reglages/maj", "Régler les mises à jour"], parts: [
    { cat: "Mises à jour", t: "Finanza se met à jour sans te déranger",
      p: "Les nouvelles versions s'installent en arrière-plan, quand tu n'utilises pas Finanza. Cette fenêtre te montre ensuite ce qui a changé.",
      l: [["sync", "Rien ne se ferme", "Ta fenêtre reste ouverte et la page se recharge toute seule."],
        ["shield", "Retour automatique", "Si une version ne démarre pas, la précédente reprend sa place."],
        ["gear", "À ton rythme", "Tu peux aussi installer les mises à jour toi-même."]] },
    { cat: "Sécurité", t: "Code oublié ? Windows Hello prend le relais",
      p: "Sur l'écran de verrouillage de ton PC, touche « Code oublié ? » : Windows vérifie que c'est toi, puis tu choisis un nouveau code.",
      l: [["scan", "Visage, empreinte ou PIN", "Ce que tu utilises déjà pour ouvrir Windows."],
        ["wallet", "Rien n'est effacé", "Tes comptes, ton budget et tes réglages restent en place."],
        ["device", "Appareils protégés", "Tes autres appareils devront se reconnecter."]] },
    { up: true, cat: "Banque", t: "Ta banque, sans doublon",
      p: "Une opération saisie à la main ou importée d'un relevé n'est plus comptée une seconde fois quand ta banque l'envoie.",
      l: [["list", "Même compte ?", "Finanza te demande si un compte relié est l'un de ceux que tu suis déjà."],
        ["cal", "Accord à renouveler", "Finanza te prévient dix jours avant la fin de l'accès à ta banque."],
        ["coins", "Autres devises", "Un compte en devise étrangère est converti au cours du jour."]] },
    { up: true, cat: "Partout", t: "Des pages toujours à jour",
      p: "Une page laissée ouverte suit tes données toute seule, même quand le changement vient de ton téléphone.",
      l: [["trend", "Sans attente", "Un site de cours en panne ne ralentit plus Finanza."],
        ["expand", "Ouverture plus rapide", "La fenêtre s'affiche sans attendre la fin du chargement."],
        ["globe", "Six langues complètes", "Anglais, espagnol, allemand, italien, portugais et néerlandais."]] },
  ] },
];

/* Les dessins, aux couleurs du thème (220 × 128) */
const NV_ART = {
  cats: `<rect class="nv-c0" x="30" y="8" width="138" height="88" rx="11"/><rect class="nv-c1" x="44" y="20" width="138" height="92" rx="11"/><g class="nv-ic nv-b" transform="translate(54 29.5) scale(.72)"><path d="M5 9h11v5.5a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4ZM16 10.5h1.5a2.3 2.3 0 0 1 0 4.6H16M8.5 3.5v2M12.5 3.5v2"/></g><rect class="nv-t1" x="79" y="36" width="38" height="5" rx="2.5"/><rect class="nv-f" x="138" y="33" width="32" height="11" rx="5.5"/><g class="nv-ic nv-b" transform="translate(54 54.5) scale(.72)"><path d="M3 4.5h2.2l2.3 10.2h9.8l2-7.2H6"/><path d="M8.8 19h.01M16 19h.01"/></g><rect class="nv-t1" x="79" y="61" width="46" height="5" rx="2.5"/><rect class="nv-t2" x="146" y="58" width="24" height="11" rx="5.5"/><g class="nv-ic nv-b" transform="translate(54 79.5) scale(.72)"><path d="M4 16.5v-4l2-5.5h12l2 5.5v4ZM4.5 12h15M7 16.5V19M17 16.5V19"/></g><rect class="nv-t1" x="79" y="86" width="32" height="5" rx="2.5"/><rect class="nv-t2" x="134" y="83" width="26" height="11" rx="5.5"/><circle class="nv-bd" cx="182" cy="106" r="19"/><g class="nv-ok" transform="translate(170.6 94.4) scale(.95)"><path d="M3.5 11.7V5.5a2 2 0 0 1 2-2h6.2a2 2 0 0 1 1.4.6l6.8 6.8a2 2 0 0 1 0 2.8l-6.2 6.2a2 2 0 0 1-2.8 0L4.1 13.1a2 2 0 0 1-.6-1.4Z"/><path d="M8.2 8.2h.01"/></g>`,
  doss: `<path class="nv-c0" d="M44 46a9 9 0 0 1 9-9h30a7 7 0 0 1 5 2l8 8h62a9 9 0 0 1 9 9v46H44Z"/><rect class="nv-c1" x="70" y="9" width="72" height="84" rx="9"/><rect class="nv-f" x="81" y="20" width="13" height="13" rx="4"/><rect class="nv-t2" x="100" y="24" width="30" height="5" rx="2.5"/><rect class="nv-t1" x="81" y="42" width="49" height="5" rx="2.5"/><path class="nv-c1" d="M35.3 66.2A9 9 0 0 1 44.2 56h122.6a9 9 0 0 1 8.9 10.2l-5.3 38a9 9 0 0 1-8.9 7.800H49.500a9 9 0 0 1-8.9-7.800Z"/><circle class="nv-bd" cx="182" cy="106" r="19"/><path class="nv-ok" d="m177.5 106.3 3.2 3.2 6-6.3"/>`,
  mois: `<rect class="nv-c0" x="30" y="8" width="138" height="88" rx="11"/><rect class="nv-c1" x="44" y="20" width="138" height="92" rx="11"/><rect class="nv-f" x="56" y="31" width="13" height="13" rx="4"/><rect class="nv-t2" x="75" y="35" width="32" height="5" rx="2.5"/>
    <path class="nv-ok" d="m57 59 2.5 2.5 4-5m-6.5 21 2.5 2.5 4-5m-6.5 21 2.5 2.5 4-5"/><rect class="nv-t1" x="70" y="57" width="62" height="5" rx="2.5"/><rect class="nv-t2" x="70" y="76" width="44" height="5" rx="2.5"/><rect class="nv-t1" x="70" y="95" width="54" height="5" rx="2.5"/>
    <circle class="nv-bd" cx="182" cy="106" r="19"/><path class="nv-ok" d="m177.5 106.3 3.2 3.2 6-6.3"/>`,
  vif: `<rect class="nv-c0" x="30" y="8" width="138" height="88" rx="11"/><rect class="nv-c1" x="44" y="20" width="138" height="92" rx="11"/><rect class="nv-f" x="56" y="31" width="13" height="13" rx="4"/><rect class="nv-t2" x="75" y="35" width="32" height="5" rx="2.5"/>
    <path class="nv-ar" d="M56 98V88C70 85 78 91 92 79S114 76 128 65 142 60 154 48V98Z"/><path class="nv-li" pathLength="1" d="M56 88C70 85 78 91 92 79S114 76 128 65 142 60 154 48"/>
    <circle class="nv-f" cx="154" cy="48" r="3.6"/><path class="nv-ic" d="M161 41a10 10 0 0 1 0 14M147 41a10 10 0 0 0 0 14M166 36a17 17 0 0 1 0 24"/>
    <circle class="nv-bd" cx="182" cy="106" r="19"/><path class="nv-ok" d="M172 106h4.5l3-7 5 14 3-7h4.5"/>`,
  rel: `<rect class="nv-c0" x="30" y="8" width="138" height="88" rx="11"/><rect class="nv-c1" x="44" y="20" width="138" height="92" rx="11"/><rect class="nv-f" x="56" y="31" width="13" height="13" rx="4"/><rect class="nv-t1" x="56" y="52" width="54" height="5" rx="2.5"/><rect class="nv-t2" x="137" y="52" width="33" height="5" rx="2.5"/><rect class="nv-t1" x="56" y="65" width="54" height="5" rx="2.5"/><rect class="nv-t2" x="137" y="65" width="33" height="5" rx="2.5"/><rect class="nv-t1" x="56" y="78" width="54" height="5" rx="2.5"/><rect class="nv-t2" x="137" y="78" width="33" height="5" rx="2.5"/><rect class="nv-t1" x="56" y="91" width="54" height="5" rx="2.5"/><rect class="nv-t2" x="137" y="91" width="33" height="5" rx="2.5"/><circle class="nv-bd" cx="182" cy="106" r="19"/><path class="nv-ok" d="M182 98v13m-5-5 5 5 5-5"/>`,
  reg: `<rect class="nv-c1" x="34" y="12" width="152" height="100" rx="11"/>${[26, 46, 66, 86].map((y, i) => `<rect class="${i % 2 ? "nv-t2" : "nv-f"}" x="48" y="${y}" width="12" height="12" rx="4"/><rect class="nv-t1" x="67" y="${y + 3.5}" width="${[42, 52, 36, 46][i]}" height="5" rx="2.5"/>${i === 1
    ? `<rect class="nv-f" x="150" y="${y}" width="22" height="12" rx="6"/><circle class="nv-c1" cx="166" cy="${y + 6}" r="4"/>`
    : `<rect class="nv-t2" x="${[136, 0, 142, 136][i]}" y="${y + 3.5}" width="${[24, 0, 18, 24][i]}" height="5" rx="2.5"/>${i < 3 ? `<path class="nv-ic" d="m167 ${y + 3} 3 3-3 3"/>` : ""}`}`).join("")}
    <circle class="nv-bd" cx="182" cy="106" r="19"/><path class="nv-ok" d="m177.5 106.3 3.2 3.2 6-6.3"/>`,
  maj: `<rect class="nv-c0" x="30" y="8" width="138" height="88" rx="11"/><rect class="nv-c1" x="44" y="20" width="138" height="92" rx="11"/>
    <rect class="nv-f" x="56" y="31" width="13" height="13" rx="4"/><rect class="nv-t2" x="75" y="35" width="32" height="5" rx="2.5"/><rect class="nv-t1" x="56" y="54" width="46" height="8" rx="4"/>
    <path class="nv-ar" d="M56 100V94C68 92 76 95 88 88S110 86 122 78 148 76 170 62V100Z"/><path class="nv-li" pathLength="1" d="M56 94C68 92 76 95 88 88S110 86 122 78 148 76 170 62"/>
    <circle class="nv-bd" cx="182" cy="106" r="19"/><circle class="nv-r0" cx="182" cy="106" r="11"/><circle class="nv-r1" pathLength="1" cx="182" cy="106" r="11"/><path class="nv-ok" d="m177.5 106.3 3.2 3.2 6-6.3"/>`,
  code: `<rect class="nv-c1" x="58" y="8" width="104" height="104" rx="22"/>
    <g class="nv-ic" transform="translate(85 20) scale(2.08)"><path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M9 9.5v1M15 9.5v1M12 9.5V13h-1M9.5 16a3.5 3.5 0 0 0 5 0"/></g>
    ${[85, 95, 105, 115, 125, 135].map((x, i) => `<circle class="${i < 4 ? "nv-f" : "nv-t2"}" cx="${x}" cy="92" r="3"/>`).join("")}
    <circle class="nv-bd" cx="166" cy="104" r="19"/><g class="nv-ok" transform="translate(154.6 91.6) scale(.95)"><rect x="4.5" y="10.5" width="15" height="10.5" rx="2.5"/><path d="M8 10.5V7.5a4 4 0 0 1 7.7-1.5"/></g>`,
};

const nvNum = (v) => { const m = /^(\d+)\.(\d+)\.(\d+)/.exec(v || ""); return m ? m[1] * 1e6 + m[2] * 1e3 + +m[3] : 0; };
const nvSince = (v) => NV.filter((x) => nvNum(x.v) > nvNum(v) && nvNum(x.v) <= nvNum(state.version)).slice(0, 3);

function nvOpen(list, first) {
  const el = document.createElement("div"), back = document.activeElement, { art, go } = list[0];
  el.className = "gd-back nv-back";
  el.innerHTML = `<div class="nv" tabindex="-1" role="dialog" aria-modal="true" aria-labelledby="nv_t">
    <div class="nv-ban" aria-hidden="true"><svg class="nv-bg" viewBox="0 0 640 200" preserveAspectRatio="none"><path d="M0 168C60 160 96 176 150 150S250 142 312 116 420 122 480 84 580 66 640 30V200H0Z"/></svg>
      ${art.map(([k, t]) => `<figure><svg viewBox="0 0 220 128">${NV_ART[k]}</svg><figcaption>${t}</figcaption></figure>`).join("")}</div>
    <div class="nv-head"><h2 id="nv_t">${first ? "Finanza a été mis à jour" : "Nouveautés"}</h2><button class="icon-btn" type="button" data-nv-x aria-label="Fermer">${shIcon("close")}</button></div>
    <div class="nv-body" tabindex="0" role="document">${list.flatMap((x) => x.parts).map((s) => `<section><p class="nv-k"><span class="pill${s.up ? " up" : ""}">${s.up ? "Amélioré" : "Nouveau"}</span><span>${s.cat}</span></p>
      <h3>${s.t}</h3><p>${s.p}</p><ul>${s.l.map(([i, b, t]) => `<li><span class="gd-pi">${shIcon(i)}</span><span><b>${b}</b><small>${t}</small></span></li>`).join("")}</ul></section>`).join("")}</div>
    <div class="nv-foot">${go ? `<a class="btn secondary" href="${go[0]}" data-nv-x>${go[1]}</a>` : ""}<button class="btn" type="button" data-nv-x>Continuer</button></div></div>`;
  const close = () => {
    el.remove(); document.documentElement.classList.remove("gd-on");
    if (first) send("/nouveautes/vu", "POST").catch(() => { /* hors ligne : elle reviendra une fois */ });
    if (back && back.isConnected) back.focus({ preventScroll: true });
  };
  el.addEventListener("click", (e) => { if (e.target === el || e.target.closest("[data-nv-x]")) close(); });
  el.addEventListener("keydown", (e) => {
    if (e.key === "Escape") return close();
    if (e.key !== "Tab") return;
    const f = [...el.querySelectorAll("button, a, .nv-body")], i = f.indexOf(document.activeElement), n = f.length;      // le clavier reste dans la fenêtre
    e.preventDefault(); f[(i + (e.shiftKey ? n - 1 : 1)) % n].focus();
  });
  document.body.appendChild(el);
  document.documentElement.classList.add("gd-on");
  el.querySelector(matchMedia("(hover: none)").matches ? ".nv" : ".nv-foot button").focus({ preventScroll: true });
}

async function nvBoot() {
  if (document.querySelector(".gd-back")) return;             // mise en route ouverte
  try { const l = nvSince((await api("/nouveautes")).seen); if (l.length) nvOpen(l, true); } catch { /* verrouillé ou hors ligne */ }
}
