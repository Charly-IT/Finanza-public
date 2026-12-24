/* Finanza : Réglages › Aide. Préfixe hp. */

const HP = [
  ["Premiers pas", `<p>La <a href="#/reglages/guide">mise en route</a> te guide en quatre étapes : ton profil, la sécurité, tes comptes et les automatisations.
    Tu peux la reprendre quand tu veux.</p>
    <p>Chaque page est une grille de cartes. <b>Ajouter une carte</b> ouvre le catalogue ; <b>Disposition</b> (en bas de la page) permet de déplacer,
    redimensionner ou retirer les cartes. Les pages se créent, se renomment et se rangent dans <a href="#/reglages/pages">Réglages › Pages et menu</a>.</p>`],
  ["Comptes et soldes", `<p>Dans <a href="#/reglages/comptes">Réglages › Comptes</a>, ajoute chaque compte avec son solde. Chaque nouveau solde est gardé : c'est ce qui trace
    l'évolution de ton patrimoine. Un emprunt compte en moins.</p>
    <p>Un PEA, un compte-titres ou un portefeuille crypto peut être <b>relié</b> : indique tes titres et leur quantité (ou une adresse publique) et le solde
    se calcule tout seul. Note le prix de revient de chaque ligne pour voir tes plus-values.</p>
    <p>Pour aller plus vite :</p>
    <ul>
      <li><b>Banque</b> (<a href="#/reglages/banque">Réglages › Banque</a>) : tes comptes courants et livrets se mettent à jour seuls par Enable Banking,
        un service agréé gratuit pour relier tes propres comptes. L'accord se donne sur le site de ta banque et se renouvelle tous les 3 à 6 mois, selon la banque. Finanza prévient avant la fin.</li>
      <li><b>Export du courtier</b> (fiche d'un PEA ou compte-titres) : importe le fichier « portefeuille » de ton espace client, les lignes et
        le prix de revient sont repris.</li>
      <li><b>Plateforme crypto</b> (fiche d'un compte crypto) : Binance, Coinbase, Kraken, Bitpanda, OKX, KuCoin ou Bitstamp, avec une clé d'API en lecture seule.
        Une clé qui permet d'acheter ou de retirer est refusée quand la plateforme permet de le vérifier.</li>
    </ul>`],
  ["Sources de données", `<p><a href="#/reglages/sources">Réglages › Sources de données</a> liste des services gratuits, sans compte : cours de bourse et de crypto, taux de change,
    adresses publiques, inflation, taux de la BCE. Elles sont activées d'office ; tu peux couper celles dont tu ne veux pas. Tes montants ne sont jamais envoyés.</p>`],
  ["Budget", `<p>Dans l'espace client de ta banque, télécharge tes opérations au format <b>CSV, Excel, OFX ou QIF</b>, puis
    <a href="#/budget/importer">Budget › Importer</a>. Les colonnes sont reconnues toutes seules et une opération n'est jamais importée deux fois.
    Si une colonne est mal lue, « Choisir les colonnes » la corrige, et Finanza s'en souvient. Un import s'annule dans « Derniers imports ».
    Avec <a href="#/reglages/imports">Réglages › Imports automatiques</a>, Finanza surveille ton dossier Téléchargements et importe chaque nouveau relevé tout seul.</p>
    <p>Classe une opération à la main : Finanza propose d'en faire une règle pour les suivantes. Un virement vers ton épargne se range dans une catégorie
    « mouvement interne » : il ne compte ni en dépense ni en revenu.</p>
    <p><a href="#/budget/abonnements">Abonnements</a> repère tout seul ce qui revient chaque mois.</p>`],
  ["Objectifs et projection", `<p>Un <a href="#/objectifs">objectif</a> est un montant, avec une date si tu veux, relié aux comptes qui y servent. Finanza calcule l'effort
    mensuel et te dit si tu es dans les temps.</p>
    <p>La <a href="#/projection">projection</a> suit ton plan du mois (paye, salaires à venir, dépenses planifiées) et tes règles de calcul pour estimer
    ton patrimoine, dans 5 à 40 ans ou à la date d'un objectif. « Et si… » essaie d'autres montants sans rien enregistrer. C'est une estimation, pas une promesse.</p>
    <p><a href="#/expatriation">Expatriation</a> compare des destinations : salaire net, coût de la vie, somme à avoir avant de partir. Elle s'affiche depuis <a href="#/reglages/pages">Pages et menu</a>.</p>`],
  ["Plan du mois", `<p>Le <a href="#/plan">plan du mois</a> part de ta paye : les charges, de quoi vivre, les dépenses planifiées, le coussin de sécurité, puis les placements.
    Une ligne se coche seule quand le virement apparaît dans tes comptes. Sans réglage, il utilise tes revenus et dépenses moyens ; précise-les dans <a href="#/plan/revenus">Revenus et charges</a>.</p>
    <p>Note ce qui est prévu (vacances, assurance, cadeaux) dans <a href="#/plan/planifiees">Dépenses planifiées</a> : la somme se répartit sur tes payes d'ici là.</p>`],
  ["Bourse", `<p>Dans <a href="#/analyse">Analyse</a>, chaque action reçoit un avis (investir, attendre, ne pas investir) calculé sur ses comptes, son prix et sa tendance.
    <a href="#/analyse/idees">Idées</a> passe en revue plus de 1 600 sociétés d'Amérique et d'Europe, une fois par jour.</p>
    <p>Le <a href="#/analyse/plan">plan d'achat</a> partage ton versement du mois entre un ETF monde et une action au plus, frais compris. Il dit quoi acheter, sur quel compte et combien virer.
    <a href="#/analyse/marches">Marchés</a> réunit la peur et l'avidité, les taux et l'agenda de la semaine. Un avis reste un calcul : il peut se tromper.</p>`],
  ["Crypto", `<p><a href="#/crypto">Crypto</a> tient le prix moyen de chaque crypto tout seul. Une arrivée lue sur ton adresse compte au cours du moment et reste « à confirmer » : indique le prix vraiment payé.</p>
    <p>Le <a href="#/crypto/simulateur">simulateur</a> joue avec de l'argent fictif sur les vrais cours. Aucun ordre réel ne part jamais.</p>`],
  ["Impôts et fiches de paye", `<p><a href="#/impots">Impôts</a> donne les dates de ton pays et compare les enveloppes (PEA, compte-titres, assurance vie, ISA…). Une date « estimée » n'est pas encore officielle.</p>
    <p>La <a href="#/impots/declaration">déclaration</a> réunit tes ventes et tes dividendes, avec le prix de revient calculé selon ton pays. En France, elle donne les cases et les formulaires à remplir.</p>
    <p><a href="#/paie">Paie</a> lit tes fiches de paye en PDF, de France et de la plupart des pays proposés. Vérifie toujours les montants lus : la mise en page change d'un logiciel de paie à l'autre.</p>`],
  ["IA locale", `<p><a href="#/reglages/ia">Réglages › IA locale</a> installe Ollama et le modèle adapté à ton PC. Elle classe les opérations inconnues et résume la veille. Elle peut se tromper :
    corrige une catégorie d'un clic dans Budget.</p>`],
  ["Téléphone et plusieurs PC", `<p><a href="#/reglages/appareils">Réglages › Téléphone et autres PC</a> explique comment ouvrir Finanza depuis ton téléphone.</p>
    <p data-comptes>Pour un autre PC, connecte-toi au même <a href="#/reglages/moncompte">compte Finanza</a> : tes comptes, tes analyses et tes réglages y reviennent, sans rien reconnecter.</p>
    <p>Sans compte, plusieurs PC se synchronisent par un dossier partagé et chiffré.</p>`],
  ["Ce que Finanza fait seul", `<ul><li>Soldes des comptes reliés, opérations de la banque, relevés et fiches de paye qui arrivent dans tes dossiers.</li><li>Classement des opérations, plan du mois, avis sur les actions suivies, achats réguliers.</li>
    <li>Rappels, règles fiscales de ton pays, sauvegarde chaque jour, synchronisation et mises à jour.</li></ul><p>Il ne fait jamais de virement ni d'ordre de bourse : ça, c'est toi. Il travaille tant qu'il est ouvert ou lancé au démarrage de Windows.</p>`],
  ["Alertes", `<p><a href="#/reglages/alertes">Réglages › Alertes</a> : solde ancien, liaison en panne, cryptos reçues, cours qui franchit un prix, budget atteint, objectif atteint, paye à répartir, bilan de la semaine, impôts, achats réguliers, changement d'avis.
    Les alertes ne sont vérifiées que lorsque Finanza tourne. Pour recevoir les alertes même fenêtre fermée, coche « Lancer Finanza au démarrage de Windows »
    en réinstallant Finanza.</p>`],
  ["Sauvegarde et changement de PC", `<p>Une copie est faite chaque jour ; les 30 dernières sont gardées. Pour changer de PC : <a href="#/reglages/sauvegarde">Réglages › Sauvegarde</a>,
    <b>Exporter mes données</b>, puis <b>Importer un export</b> sur l'autre PC. Ton code et tes appareils de déverrouillage restent propres à chaque PC.</p>`],
  ["Confidentialité et sécurité", `<p>Tout reste sur ton ordinateur, dans le dossier de données indiqué plus bas. Finanza n'a ni publicité, ni mesure d'audience.
    Les seules connexions sont celles des sources de données (que tu peux couper), de tes comptes reliés, et la vérification des mises à jour sur GitHub.</p>
    <p data-comptes>Le <a href="#/reglages/moncompte">compte Finanza</a> est facultatif. Il garde ton pseudo, ton e-mail si tu le donnes, ta langue, ton pays, ta version, ton système
    et ton dernier jour d'activité. Tes finances y sont chiffrées par ton ordinateur : seuls ton mot de passe et ton code de secours les ouvrent, et personne ne peut te les redonner.
    Sans compte, rien n'est envoyé.</p>
    <p>Finanza ne demande jamais tes identifiants de banque, et refuse les phrases de récupération et les clés privées des portefeuilles crypto.
    Le code de verrouillage se règle dans <a href="#/reglages/securite">Réglages › Sécurité</a>. Si tu l'oublies, touche <b>Code oublié ?</b>
    sur l'écran de verrouillage de ton PC : Windows Hello vérifie que c'est toi, puis tu en choisis un nouveau.</p>`],
  ["Mises à jour", `<p>Les nouvelles versions s'installent en arrière-plan, quand tu n'utilises pas Finanza : rien ne s'ouvre ni ne se ferme.
    À l'ouverture suivante, une fenêtre te montre les nouveautés. Tu peux préférer les installer toi-même,
    et revoir les nouveautés dans <a href="#/reglages/maj">Réglages › Mises à jour</a>.</p>`],
];

async function setHelp(pane) {
  setTimeout(() => { if (!state.comptes) pane.querySelectorAll("[data-comptes]").forEach((x) => x.remove()); });
  let folder = "";
  try { folder = (await api("/backups")).folder.replace(/[\\/]sauvegardes$/, ""); } catch { /* verrouillé */ }
  pane.innerHTML = `<section class="card"><ul class="rg-l">${rgLink("guide", "compass")}
      <li><a class="rg-r" href="#" role="button" data-support>${shIcon("help")}<span class="t">Signaler un problème<small>Un bug, un chiffre faux, une idée ? Le rapport ne contient ni montant ni nom, et tu le relis avant de l'envoyer.</small></span>${shIcon("next")}</a></li></ul></section>
    <section class="card hp">${HP.map(([t, body]) => rgMore(esc(t), `<div class="hp-b">${body}</div>`)).join("")}</section>
    <section class="card"><div class="card-h"><h2>À propos</h2></div>
      <p class="muted small hp-about">Finanza ${esc(state.version)} · logiciel libre et gratuit (licence MIT).<br>
        Dossier des données : <code>${esc(folder)}</code><br>
        Code source et signalement d'un problème : <a href="https://github.com/Charly-IT/Finanza-public" target="_blank" rel="noopener">github.com/Charly-IT/Finanza-public</a></p></section>`;
  i18nBlocks(pane);
}
