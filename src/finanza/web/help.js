/* Finanza : Réglages › Aide. Préfixe hp. */

const HP = [
  ["Premiers pas", `<p>La <a href="#/reglages/guide">mise en route</a> te guide étape par étape : profil, code, apparence, pages, sources, comptes et cartes.
    Tu peux la reprendre quand tu veux.</p>
    <p>Chaque page est une grille de cartes. <b>Ajouter une carte</b> ouvre le catalogue ; <b>Disposition</b> (en bas de la page) permet de déplacer,
    redimensionner ou retirer les cartes. Les pages se créent, se renomment et se rangent dans <a href="#/reglages/pages">Réglages › Pages</a>.</p>`],
  ["Comptes et soldes", `<p>Dans <a href="#/reglages/comptes">Réglages › Comptes</a>, ajoute chaque compte avec son solde. Chaque nouveau solde est gardé : c'est ce qui trace
    l'évolution de ton patrimoine. Un emprunt compte en moins.</p>
    <p>Un PEA, un compte-titres ou un portefeuille crypto peut être <b>relié</b> : indique tes titres et leur quantité (ou une adresse publique) et le solde
    se calcule tout seul. Note le prix de revient de chaque ligne pour voir tes plus-values.</p>
    <p>Pour aller plus vite :</p>
    <ul>
      <li><b>Connexion bancaire</b> (Réglages › Comptes) : tes comptes courants et livrets se mettent à jour seuls par Enable Banking,
        un service agréé gratuit pour relier tes propres comptes. L'accord se donne sur le site de ta banque et se renouvelle tous les 90 jours.</li>
      <li><b>Export du courtier</b> (fiche d'un PEA ou compte-titres) : importe le fichier « portefeuille » de ton espace client, les lignes et
        le prix de revient sont repris.</li>
      <li><b>Plateforme crypto</b> (fiche d'un compte crypto) : Binance, Coinbase, Kraken ou Bitpanda, avec une clé d'API en lecture seule.
        Une clé qui permet d'acheter ou de retirer est refusée quand la plateforme permet de le vérifier.</li>
    </ul>`],
  ["Sources de données", `<p><a href="#/reglages/sources">Réglages › Sources</a> liste des services gratuits, sans compte : cours de bourse et de crypto, taux de change,
    adresses publiques, inflation, taux de la BCE. Elles sont branchées d'office ; tu peux désinstaller celles dont tu ne veux pas. Tes montants ne sont jamais envoyés.</p>`],
  ["Budget", `<p>Dans l'espace client de ta banque, télécharge tes opérations au format <b>CSV</b> (parfois « Excel » ou « tableur »), puis
    <a href="#/budget/importer">Budget › Importer</a>. Les colonnes sont reconnues toutes seules et une opération n'est jamais importée deux fois.
    Avec l'<b>import automatique</b>, Finanza surveille ton dossier Téléchargements et importe chaque nouveau relevé tout seul.</p>
    <p>Classe une opération à la main : Finanza propose d'en faire une règle pour les suivantes. Un virement vers ton épargne se range dans une catégorie
    « mouvement interne » : il ne compte ni en dépense ni en revenu.</p>`],
  ["Objectifs et projection", `<p>Un <a href="#/objectifs">objectif</a> est un montant, avec une date si tu veux, relié aux comptes qui y servent. Finanza calcule l'effort
    mensuel et te dit si tu es dans les temps.</p>
    <p>La <a href="#/projection">projection</a> applique tes règles de calcul (rendement par type de compte, versements mensuels, inflation) pour estimer
    ton patrimoine dans 5 à 40 ans. C'est une estimation, pas une promesse.</p>`],
  ["Alertes", `<p><a href="#/reglages/alertes">Réglages › Alertes</a> : soldes à mettre à jour, cours qui franchit un prix, budget atteint, objectif atteint.
    Les alertes ne sont vérifiées que lorsque Finanza tourne. Pour être prévenu même fenêtre fermée, coche « Lancer Finanza au démarrage de Windows »
    en réinstallant Finanza.</p>`],
  ["Sauvegarde et changement de PC", `<p>Une copie est faite chaque jour ; les 30 dernières sont gardées. Pour changer de PC : <a href="#/reglages/sauvegarde">Réglages › Sauvegarde</a>,
    <b>Exporter mes données</b>, puis <b>Importer un export</b> sur l'autre PC. Ton code et tes appareils de déverrouillage restent propres à chaque PC.</p>`],
  ["Confidentialité et sécurité", `<p>Tout reste sur ton ordinateur, dans le dossier de données indiqué plus bas. Finanza n'a pas de compte en ligne, pas de publicité, pas de mesure d'audience.
    Les seules connexions sont celles des sources de données (désinstallables), de tes comptes reliés, et la vérification des mises à jour sur GitHub.</p>
    <p>Finanza ne demande jamais tes identifiants de banque, et refuse les phrases de récupération et les clés privées des portefeuilles crypto.
    Le code de verrouillage se règle dans <a href="#/reglages/securite">Réglages › Sécurité</a>.</p>`],
  ["Mises à jour", `<p>Finanza vérifie les nouvelles versions et te les propose ; l'installation prend moins d'une minute et Finanza se relance tout seul.
    Le détail de chaque version est dans <a href="#/reglages/maj">Réglages › Mises à jour</a>.</p>`],
];

async function setHelp(pane) {
  let folder = "";
  try { folder = (await api("/backups")).folder.replace(/[\\/]sauvegardes$/, ""); } catch { /* verrouillé */ }
  pane.innerHTML = `<section class="card hp">${HP.map(([t, body], i) => `<details ${i === 0 ? "open" : ""}><summary>${esc(t)}</summary><div class="hp-b">${body}</div></details>`).join("")}</section>
    <section class="card"><div class="card-h"><h2>À propos</h2></div>
      <p class="muted small hp-about">Finanza ${esc(state.version)} · logiciel libre et gratuit (licence MIT).<br>
        Dossier des données : <code>${esc(folder)}</code><br>
        Code source et signalement d'un problème : <a href="https://github.com/Charly-IT/Finanza-public" target="_blank" rel="noopener">github.com/Charly-IT/Finanza-public</a></p></section>`;
}
