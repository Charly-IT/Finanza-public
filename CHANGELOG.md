# Nouveautés

Les installateurs de chaque version sont sur la page [Releases](https://github.com/Charly-IT/Finanza-public/releases).

## 2.1.2

Plan du mois, cours en direct, catégories précises, projection complète et compte Finanza chiffré : tout dans une seule app.

- **Plan du mois** : Finanza repère ta paye et la répartit entre tes charges, ton budget de vie, tes dépenses prévues, ton épargne et tes placements. Une ligne se coche quand le virement apparaît. Salaires à venir, prime et charges partagées compris.
- **Dépenses planifiées** : un montant, une date ; chaque paye met sa part de côté, et les dépenses annuelles repartent seules.
- **Abonnements et charges fixes** : repérés dans tes opérations, avec une alerte quand un prix augmente. Un bilan de la semaine arrive le dimanche soir.
- **Catégories** : 84 catégories détaillées, trouvées en lisant le libellé de chaque opération, dans sept langues. Tes catégories, tes budgets, tes règles et tes choix restent en place. Les virements entre tes comptes et vers tes livrets ne comptent plus en revenus ni en dépenses.
- **Analyse du mois** : le rythme de tes dépenses face à d'habitude, la fin de mois estimée, ce qui monte, ce qui baisse, et les commerces où tu vas le plus.
- **Cours en direct** : actions, fonds, indices et cryptos, sans clé. Chaque fiche a sa courbe d'une séance et de cinq jours.
- **Ta ligne sur chaque fiche** : ta position, un seuil de sortie, l'impôt estimé d'une vente, et une alerte quand le cours passe sous le seuil. Les actualités de la société, le PER, le dividende et sa date de détachement y sont aussi.
- **Idées et plan d'achat** : une recherche quotidienne parmi les grandes sociétés américaines et européennes, et ton budget du mois réparti entre tes fonds et tes actions, frais compris.
- **Crypto** : prix moyen de chaque portefeuille, fiche de chaque crypto, marché, et un simulateur en argent fictif.
- **Finary et Interactive Brokers** : tes comptes se tiennent à jour tout seuls, en lecture seule. Un compte déjà relié à ta banque n'est pas compté deux fois.
- **Compte Finanza** : tes comptes, tes analyses et tes réglages te suivent d'un appareil à l'autre, chiffrés sur ton ordinateur avant de partir. Un code de secours rouvre ton compte si tu oublies ton mot de passe.
- **Projection** : elle suit ton plan du mois, compte par compte, avec les dates clés et des « Et si… ».
- **Expatriation**, facultatif : le reste à vivre comparé entre plusieurs villes, impôts et loyer compris.
- **Impôts** : tes ventes et tes dividendes rangés par case de la déclaration, un prix de revient calculé selon la règle de ton pays, et la prime d'activité estimée pour la France.
- **Épargne** : mouvements, rendement, solde de fin de mois et liste à faire, en cartes à poser où tu veux.
- **Fiches de paye** : un PDF déposé dans Documents › Finanza › Fiches de paye s'ajoute tout seul, et un fichier illisible est signalé. L'original reste sur ton PC et se rouvre d'un bouton.
- **IA locale**, facultative : deux modèles gratuits plus forts au choix. Elle n'est consultée que pour les opérations que Finanza ne reconnaît pas.
- **Thème Verre** : la photo de fond de ton choix.
- **Alertes** : liaison à refaire, cryptos reçues ou sorties, avis qui change sur un titre détenu, seuil de sortie atteint.
- **Banque** : une application Enable Banking créée avec une autre adresse de retour fonctionne telle quelle.
- **Corrigé** : page qui disparaissait un instant à chaque mise à jour des données, page de Finary ou de la banque qui ne s'ouvrait pas depuis l'app Windows, taux de la Banque centrale européenne en erreur, variation du jour des titres européens, heures des courbes d'une séance, impôt d'un PEA dans « Et si j'achète ? », cartes impossibles à ajouter, retrait d'un livret pris pour un virement, page qui remontait toute seule quand les données changeaient, vides au bout des rangées de cartes sur un petit écran.

## 1.16.0

Réglages sur une seule page, relevés de banque en CSV, Excel, OFX ou QIF.

- **Réglages** : tout tient sur une page, en quatre groupes. Prénom, pays, devise, langue et thème s'y changent sur place ; le reste affiche sa valeur du moment et s'ouvre d'un clic. La banque, les imports automatiques et les alertes ont chacun leur écran, et les interrupteurs s'enregistrent tout de suite.
- **Banque** : la mise en place tient en trois étapes. Le fichier .pem suffit, l'identifiant est lu dans son nom.
- **Alertes** : le nombre de jours ou la part du budget se change sur la ligne de l'alerte, sans la supprimer.
- **Relevés de banque** : Finanza reconnaît les relevés de banques de France, de Belgique, de Suisse, d'Allemagne, d'Autriche, d'Espagne, d'Italie, du Portugal, des Pays-Bas, d'Irlande, du Royaume-Uni, des États-Unis et du Canada. Les fichiers Excel (.xlsx et .xls), OFX et QIF se lisent aussi.
- **Choisir les colonnes** : si ta banque n'est pas reconnue ou si une colonne est mal lue, indique où sont la date, le libellé et le montant. Finanza s'en souvient pour les relevés suivants. Une case inverse le sens des montants, pour les cartes qui écrivent les achats en positif.
- **Derniers imports** : un import s'annule d'un clic, avec toutes ses opérations.
- **Doublons** : une opération importée en CSV puis en OFX n'est comptée qu'une fois. Un paiement annulé ou refusé par la banque n'est plus compté, et les frais de Revolut le sont.
- **Solde** : il est repris sur davantage de relevés, et jamais quand le fichier ne donne que celui du début du mois.
- **Dates et montants** : « 12/22/2026 », « 20261222 », « 1'250.33 » ou « 2.460,00 » sont lus selon le pays et le reste du fichier.
- **Courtiers** : le fichier de positions s'importe aussi en Excel et dans les sept langues, avec le relevé complet d'Interactive Brokers.
- **Import automatique** : le dossier surveillé prend aussi les OFX, les QIF, et les fichiers Excel d'un format déjà importé une fois.
- **Installateur** : les propriétés du fichier affichent la version et l'éditeur.

## 1.15.1

Dossier d'installation rangé.

- **Dossier d'installation** : on n'y voit plus que Finanza et son désinstallateur. Le rangement se fait tout seul après la mise à jour, quand tu fermes Finanza ou que tu ne t'en sers pas.
- **Finanza.exe** : un double-clic l'ouvre, et Windows l'affiche avec son nom et son icône au lieu de ceux de Python.
- **Désinstallation** : la fenêtre dit que tes données restent sur ton PC, et dans quel dossier. Plus rien d'autre ne reste.

## 1.15.0

Mises à jour en arrière-plan, fenêtre des nouveautés et code oublié.

- **Mises à jour** : elles s'installent en arrière-plan, quand tu n'utilises pas Finanza, et ne ferment plus ta fenêtre. Si une version ne démarre pas, la précédente reprend sa place. Cette fois encore, Finanza se ferme une trentaine de secondes puis se rouvre tout seul.
- **Nouveautés** : après une mise à jour, une fenêtre te montre ce qui a changé. Tu la retrouves dans Réglages › Mises à jour.
- **Code oublié** : sur ton PC, Windows Hello vérifie que c'est toi, puis tu choisis un nouveau code. Rien n'est effacé.
- **Banque et relevés** : une opération saisie à la main, importée ou envoyée par ta banque n'est plus comptée deux fois. Les comptes en devise étrangère sont convertis, et Finanza te prévient dix jours avant la fin de l'accès à ta banque.
- **Pages à jour** : une page laissée ouverte suit tes données toute seule. Deux changements faits en même temps, sur le PC et sur le téléphone, sont gardés tous les deux.
- **Rapidité** : la fenêtre s'affiche sans attendre la fin du chargement, et un site en panne ne ralentit plus Finanza.
- **Langues** : les six langues sont complètes dès le premier écran, messages d'erreur et notifications compris.
- **Affichage** : plus de cartes invisibles en bas de page sur téléphone, tous les onglets des Réglages visibles sur PC, logos des cryptos dès la première ouverture, vrai prix des très petites cryptos.

## 1.14.2

Corrections d'affichage.

- **Réglages** : une page encore en train de charger ne vient plus s'afficher par-dessus celle que tu viens d'ouvrir.
- **Listes déroulantes** : elles prennent le style de l'app, dans tous les thèmes.
- **Logos** : les indices, l'or et le pétrole ont maintenant leur logo ou leur icône au lieu d'une simple lettre.
- **Thème Verre** : plus de bandeau gris en haut de la fenêtre, et la pastille des onglets suit la forme de la barre.

## 1.14.1

Finanza entièrement traduit, et des corrections.

- **Six langues complètes** : l'aide, les sources de données et les messages d'erreur sont maintenant traduits en anglais, espagnol, allemand, italien, portugais et néerlandais. Fini les textes restés en français ou en anglais.
- **Veille** : un article n'apparaît sous une société que si son titre parle vraiment d'elle.
- **Cryptos** : quand CoinGecko est saturé, les cours des principales cryptos viennent de Yahoo au lieu d'un message d'erreur.
- **Réglages** : les noms des sources et des icônes ne sont plus coupés.

## 1.14.0

Compte Finanza, facultatif.

- **Mon compte**, dans les Réglages : un pseudo, un mot de passe, et un e-mail si tu veux pouvoir récupérer ton compte. Finanza marche toujours entièrement sans.
- **Aucune donnée financière n'est envoyée** : seulement ta langue, ton pays, ta version de Finanza et ton système, une fois par jour au plus. Tu vois exactement ce qui part, et tu supprimes ton compte quand tu veux.
- Le mot de passe ne quitte pas ton ordinateur.

## 1.13.0

Nouvelle finition visuelle, sur toutes les pages et dans les 4 thèmes.

- **Cartes à la bonne taille** : leur hauteur suit leur contenu, sans grands vides, et elles restent alignées par rangée. Tes dispositions enregistrées ne changent pas.
- **Redimensionnement deux fois plus fin** en mode Disposition.
- **Un seul chiffre fort par carte**, graisses allégées, libellés en double retirés.
- **Courbes plus calmes** : trait fin, sans halo.
- **Couleurs cohérentes** : Placements, Épargne, Biens et Dettes gardent la même couleur partout.
- **Téléphone** : chiffres clés deux par deux, onglets sur une seule ligne qui défile, titre repris dans le bandeau au défilement, filtres du Budget lisibles en entier.
- Projection réorganisée ; Budget utilise toute la largeur ; le bouton pour signaler un problème s'appelle « Support » dans le menu.

Pour profiter des nouvelles tailles sur une page que tu as déjà réorganisée : Disposition, puis Réinitialiser la page.

## 1.12.0

- **Signaler un problème** : un bouton en bas du menu, dans Réglages › Aide, et sur la page quand une erreur s'affiche. Tu décris ce qui se passe, Finanza prépare le rapport, et tu le relis sur GitHub avant de le publier.
- Le rapport technique est facultatif : version, système, page ouverte, sources en panne et emplacement des erreurs dans le code. Jamais de montant, de nom, de compte ni de dossier. Finanza n'envoie rien tout seul.

## 1.11.1

Test complet de la 1.11 : corrections.

- **Budget** : un montant absurde ou une catégorie inexistante pouvait bloquer les pages Budget et Plan du mois. Ces saisies sont maintenant refusées.
- **Fiches de paye** : quand la fiche affiche aussi le cumul de l'année, c'est bien le montant du mois qui est lu.
- **Maroc, Sénégal, Côte d'Ivoire** : cours des cryptos, devises et conversions fonctionnent en dirham et en franc CFA.
- **Accueil** : « depuis hier » ne s'affiche que si le solde précédent date vraiment d'hier. « À venir » est rangé par date.
- **Services saturés** : si CoinGecko ou Yahoo refuse de répondre un moment, Finanza garde le dernier cours connu, 6 heures au plus.
- **Plan du mois** : tous les montants suivent le bouton € / $.
- **Logos** des cryptos dans la liste de suivi.
- **Langues** : environ 400 phrases traduites en anglais (avis, impôts des 11 pays, alertes, réglages). Dans les autres langues, une phrase non traduite s'affiche en anglais et non plus en français.

## 1.11.0

Finanza travaille tout seul.

**Nouvelles pages**
- **Plan du mois** : combien mettre de côté et où, d'après tes revenus et dépenses. Une ligne se coche seule quand le virement apparaît dans tes comptes.
- **Impôts** : le calendrier fiscal de 11 pays avec rappels, et la comparaison des enveloppes (PEA, compte-titres, assurance vie, ISA, CELI, Roth IRA…).
- **Paie** : tes fiches de paye en PDF, lues sur ton PC (France et 13 autres pays). Le fichier n'est pas gardé.
- **Veille** : l'actualité de tes sociétés et de l'économie.
- **Et si j'achète ?**, sur la fiche de chaque action : poids, frais, impôt et pire chute passée, avant de passer l'ordre.
- Au choix (Réglages › Pages) : **Marché crypto** et **Achats réguliers**, avec simulateur.

**Automatique**
- IA locale gratuite (Ollama), proposée à l'installation : Finanza l'installe, vérifie sa signature et choisit le modèle adapté au PC. Elle classe les opérations inconnues et résume l'actualité chaque matin. Ses choix sont signalés dans Budget ; elle peut se tromper.
- Fiches de paye lues dès qu'elles arrivent dans ton dossier (à activer dans Mise en route ou dans Paie).
- Soldes reliés, achats réguliers, rappels d'impôts et changements d'avis : suivis même sans ouvrir l'app.
- Mises à jour installées seules quand Finanza ne sert pas depuis 30 minutes. Réglable dans Réglages › Mises à jour.
- « Lancer Finanza au démarrage de Windows » est coché d'office dans l'installateur pour une nouvelle installation.

**Appareils**
- Synchronisation entre plusieurs PC par un dossier partagé, chiffrée avec ta phrase secrète.
- Notifications sur le téléphone, dans l'app Finanza ou par ntfy (montants masqués).

**Corrections**
- Les cartes « Liste de suivi » et « Face à un ETF Monde » peuvent enfin s'ajouter à une page.
- Le bouton « Supprimer » garde son icône après une demande de confirmation annulée.

Finanza ne fait toujours ni virement ni ordre de bourse. Les dates d'impôts marquées « estimée » ne sont pas encore officielles.

## 1.10.0

Test complet de l'app : corrections et ajouts.

- Recherche d'actions : les logos géants et la liste transparente (thème Verre) sont corrigés ; les contrats à terme n'encombrent plus les résultats.
- Analyse des ETF, fonds et cryptos : un vrai avis au lieu de « Pas assez de données ». Il compare le rendement au marché mondial et regarde les frais, la pire chute, l'agitation du cours et la tendance. Les ETF à effet de levier et les fonds trop chers sont écartés.
- Un symbole inconnu donne un message clair au lieu de « Yahoo a répondu 404 ».
- Carte « À venir » : elle affiche aussi les prochains résultats des actions suivies et les changements de loi annoncés dans ton pays (révision du taux du Livret A…).
- Projection : un emprunt sans mensualité notée ne gonfle plus de ses intérêts pendant 30 ans ; il reste stable.
- « Depuis hier » n'est plus affiché quand le solde précédent date de plusieurs semaines : la date réelle est indiquée.
- Formulaires (ajout de compte, import automatique) : les champs passent sur deux lignes au lieu d'être écrasés.
- Sécurité : messages clairs quand aucun appareil ni aucune connexion n'est enregistré.
- Nouvelle page Analyse traduite dans les 7 langues.

## 1.9.0

Analyse d'actions, liste de suivi, comparaison à un ETF Monde.

- Nouvelle page Analyse (Outils) : cherche n'importe quelle action ou ETF et obtiens un avis net, Investir, Attendre ou Ne pas investir, avec une note de conviction.
- L'avis regarde le passé (croissance, rentabilité, solidité), le présent (prix, tendance, marché) et l'avenir (prévisions et avis des analystes). Chaque point est expliqué, avec les risques et ce qui ferait changer d'avis.
- Fiche de l'action : cours sur 1 mois à 10 ans, chiffres clés, consensus des analystes, date des prochains résultats.
- Liste de suivi : suis des actions, leur cours et leur avis restent à jour tout seuls.
- Face à un ETF Monde : note tes versements, Finanza calcule ce que le même argent aurait donné dans un ETF MSCI World aux mêmes dates, et ton rendement annuel réel.
- Deux nouvelles cartes pour tes tableaux de bord : « Liste de suivi » et « Face à un ETF Monde ».
- Données gratuites de Yahoo Finance. Finanza conseille, il ne passe aucun ordre.

## 1.8.0

Règles par pays, 7 langues, logos en source, animations.

- Fiscalité par pays : France, Belgique, Allemagne, Espagne, Italie, Portugal, Pays-Bas, Suisse, Royaume-Uni, États-Unis, Canada. Taux des gains, épargne réglementée, comptes avantageux (PEA, ISA, CELI, pilier 3a…) et changements annoncés.
- Les règles se relisent chaque jour depuis GitHub : une nouvelle loi ou un nouveau taux s'applique sans attendre une mise à jour de Finanza. Une valeur douteuse est refusée.
- Projection : le patrimoine « après impôts » si tout était vendu, selon les règles du pays. Aux Pays-Bas, l'impôt annuel de la box 3 est retiré du rendement.
- Langues : français, anglais, espagnol, allemand, italien, portugais, néerlandais, à l'installation et dans Réglages › Profil.
- Logos : nouvelle source « Logos » dans Réglages › Sources (Financial Modeling Prep, CoinGecko, Parqet par ISIN).
- Animations : pages et cartes qui arrivent en douceur, pastille qui glisse sous l'onglet choisi, chiffres qui se déroulent, menus et fenêtres avec effet ressort et fond flouté. Coupées si Windows demande moins d'animations.
- Les cartes ne montrent plus d'ascenseur d'un pixel.

## 1.7.0

Pays, langue, logos et nouveaux connecteurs.

- Masquer : le bouton œil cache de nouveau tous les montants, en euros comme en dollars.
- En haut à droite : un bouton € / $ pour afficher les montants dans l'autre devise, et un bouton de mise à jour qui n'apparaît que lorsqu'une nouvelle version existe.
- Ton pays (profil et mise en route) : taux officiels de l'épargne réglementée, fiscalité des gains (flat tax 2026 à 31,4 %), inflation du pays.
- Règles de calcul automatiques : Livret A au taux officiel, actions d'après le rendement réel des marchés sur 10 ans (plafonné à 7 % par prudence), inflation Eurostat. Un taux écrit à la main reste prioritaire ; l'effacer revient à l'automatique.
- Nouvelle carte Fiscalité dans Projection.
- Français ou anglais, choisi à l'installation ou dans Réglages › Profil.
- Logos des actions, ETF et cryptos (gardés sur ce PC).
- Réglages : les cartes se rangent côte à côte.
- Nouveaux réseaux suivis en lecture seule : Base, Arbitrum, Optimism, BNB Chain, Polygon, Avalanche, Gnosis, Litecoin, Cardano.
- Nouvelles plateformes crypto : OKX, KuCoin, Bitstamp (clé en lecture seule).

## 1.6.0

Budget, Objectifs et Projection passent en cartes, comme les tableaux de bord.

- Budget : les opérations à gauche, le budget du mois et les dépenses par catégorie à droite.
- Objectifs : une carte Vue d'ensemble (épargné, visé, effort par mois, reste à mettre), puis une carte par objectif.
- Projection : la courbe en grande carte, Tes comptes à côté, Règles de calcul dessous.
- Les cartes se déplacent et se redimensionnent avec Disposition, et grandissent à la taille de leur contenu.

## 1.5.1

Les cartes ne défilent plus à l'intérieur.

- Une carte trop petite pour son contenu (Sentiment crypto, Inflation, Marchés, Cryptos…) grandit pour tout afficher, sans barre de défilement.
- Les cartes d'une même ligne gardent la même hauteur.
- S'applique aussi aux dispositions déjà enregistrées.

## 1.5.0

Toutes les pages prennent le modèle du Finanza d'origine.

- Placements : grande carte avec la valeur, la plus-value et la courbe ; Mes lignes et Marchés côte à côte ; Performance, Cryptos, Répartition, Sentiment ; tuiles Plus-values latentes, Investi, Part en crypto, Lignes.
- Épargne : grande carte avec la courbe et le coussin de sécurité (en mois de dépenses), À venir à côté ; tuiles Mis de côté ce mois, Effort par mois, Dépensé ce mois ; Objectifs, Projection, inflation et taux de la BCE.
- Dépenses : tuiles Revenus, Dépensé, Reste du mois, À classer, puis catégories, budget du mois, opérations et évolution.
- Patrimoine : Patrimoine total, comptes, soldes à mettre à jour, et un tableau Mois par mois domaine par domaine.
- Toutes ces cartes sont aussi dans « Ajouter une carte » ; une installation existante garde sa disposition.

## 1.4.1

Accueil plus net avant d'avoir ajouté ses comptes.

- Patrimoine total garde sa forme quand il est vide : 0 €, les domaines, la place de la courbe et un seul bouton « Ajouter mes comptes ».
- Placements, Épargne, Crypto et Banque : plus de « 0,00 € » ni de bouton répété, juste un lien « Ajouter » discret.
- À venir : même présentation quand rien n'est prévu.
- Budget du mois et Objectifs un peu moins hauts sur l'Accueil.

## 1.4.0

Nouveaux tableaux de bord par défaut, sur le modèle du Finanza d'origine.

- Accueil : grande carte Patrimoine total (variations, part de chaque domaine, courbe sur 1 mois, 6 mois, 1 an ou tout), « À venir » à côté, puis une carte par domaine : Placements, Épargne (avec l'avancée de tes objectifs), Crypto et Banque.
- Dépenses, Épargne, Placements et Patrimoine : nouvelles dispositions, avec des cartes de tailles différentes, sans trou dans la grille.
- Six nouvelles cartes dans « Ajouter une carte » : Patrimoine total, À venir, Placements, Épargne, Crypto, Banque.
- Une installation existante garde sa disposition : les nouvelles cartes s'ajoutent depuis « Ajouter une carte ».

## 1.3.0

Tout est prêt dès l'installation : il ne reste qu'à relier ou saisir tes comptes.

- Sources de cours et d'économie branchées d'office (Yahoo Finance, CoinGecko, BCE, Eurostat…) : les cartes Marchés, Cryptos, Inflation, Taux de la BCE et Sentiment s'affichent tout de suite. Chacune se désinstalle dans Réglages › Sources.
- Budget : catégories créées et plus de 100 mots de libellés déjà classés (Carrefour, SNCF, Netflix, pharmacie…). Tes opérations importées sont rangées toutes seules.
- Alertes prêtes : soldes à mettre à jour, budget dépassé, objectif atteint.
- Placements : cartes Marchés, Cryptos, Inflation, Taux de la BCE et Sentiment ajoutées.
- Mise en route réduite à 3 étapes : ton profil, ton code, tes comptes (avec la connexion bancaire directement dans l'étape).
- Une installation existante n'est pas modifiée.

## 1.2.0

Tableaux de bord prêts dès l'installation.

- Une installation neuve arrive avec cinq pages déjà garnies : Accueil, Dépenses, Épargne, Placements et Patrimoine. Chaque carte se renomme, se déplace, se retire, et chaque page se supprime comme avant.
- Déjà installé ? Réglages › Pages › « Tableaux de bord par défaut » ajoute ceux qui manquent, sans toucher à tes pages.
- Grille : les cartes d'une même ligne ont la même hauteur, les lignes restent alignées.

## 1.1.0

Connexions : tes comptes se mettent à jour seuls.

- Connexion bancaire (Réglages › Comptes) : comptes courants et livrets reliés par Enable Banking, accès agréé (DSP2) et gratuit pour tes propres comptes. Soldes et opérations lus toutes les 6 heures, en lecture seule. Ton identifiant de banque ne passe jamais par Finanza.
- Import automatique (Budget › Importer) : Finanza surveille un dossier, par exemple Téléchargements, et importe chaque nouveau relevé CSV. Le solde du compte suit quand le relevé le donne.
- Export du courtier (fiche d'un PEA ou compte-titres) : le fichier « portefeuille » de Boursorama, Bourse Direct, Fortuneo, Degiro, Interactive Brokers… est lu ligne par ligne, avec le prix de revient ; les codes ISIN sont traduits tout seuls.
- Plateformes crypto (fiche d'un compte crypto) : Binance, Coinbase, Kraken et Bitpanda, avec une clé d'API en lecture seule. Une clé qui permet d'acheter, de vendre ou de retirer est refusée quand la plateforme permet de le vérifier (Binance, Coinbase).
- Les clés d'accès sont chiffrées avec la protection de Windows, liées à ta session, et ne sont jamais exportées.

## 1.0.0

Finanza 1.0.

- Réglages › Aide : comment tout fonctionne, en quelques paragraphes (comptes, sources, budget, objectifs, projection, alertes, sauvegarde, confidentialité), et l'emplacement de tes données.
- Budget : relevés de Société Générale, LCL, Boursorama, La Banque Postale et N26 vérifiés, en plus de BNP, Crédit Agricole et Revolut.
- Projection : le graphique garde un texte net sur grand écran.
- Page du projet : captures d'écran et présentation complète.

## 0.12.0

Alertes et notifications Windows.

- Réglages › Alertes : soldes pas mis à jour depuis N jours, cours d'un titre ou d'une crypto qui passe au-dessus ou en dessous d'un prix, budget d'une catégorie atteint, objectif d'épargne atteint.
- Finanza vérifie toutes les 15 minutes et prévient par une notification Windows (désactivable), une seule fois par événement.
- Cloche dans le bandeau avec le nombre de nouvelles alertes, et l'historique des dernières notifications.

## 0.11.0

Bourse et crypto détaillées : prix de revient et plus-values.

- Fiche d'un compte relié : note le prix de revient (prix moyen d'achat) de chaque titre ou crypto, et d'une adresse suivie. Finanza affiche la plus-value de chaque ligne, en euros et en %.
- Assurance vie, PER ou compte non relié : note le montant versé pour suivre la plus-value du compte.
- Nouvelle carte Performance : plus-value totale, par compte, et les lignes qui comptent le plus.

## 0.10.0

Projection du patrimoine et règles de calcul.

- Nouvel outil Projection : ton patrimoine dans 5 à 40 ans, en euros courants et en euros d'aujourd'hui, avec ce que tu as versé, les gains, et une fourchette prudente à favorable.
- Règles de calcul : un rendement annuel par type de compte, que tu peux remplacer compte par compte ; un versement mensuel par compte (la mensualité pour un emprunt).
- Inflation officielle d'Eurostat si la source est installée, sinon le taux que tu choisis.
- Paliers : l'année où tu passes 25 000 €, 50 000 €, 100 000 €…
- Nouvelle carte Projection.

## 0.9.0

Objectifs d'épargne.

- Nouvel outil Objectifs : un nom, un montant, une date facultative, une icône, et les comptes qui y servent (ou un montant suivi à la main).
- Pour chaque objectif : ce qui est déjà là, l'effort mensuel pour tenir la date, l'avance ou le retard sur une progression régulière, et la date d'arrivée probable au rythme des 3 derniers mois.
- Nouvelle carte Objectifs.

## 0.8.0

Budget : relevés de banque, catégories et règles.

- Nouvel outil Budget (menu de gauche) : opérations, import, catégories, règles.
- Import du relevé CSV de ta banque : colonnes reconnues toutes seules (BNP, Société Générale, Crédit Agricole, LCL, Boursorama, La Banque Postale, Revolut, N26…), aperçu avant import, jamais de doublon.
- Catégories : une liste est proposée, tu gardes celles qui te servent. Budget mensuel facultatif par catégorie. Les mouvements internes (virement vers ton épargne) ne comptent ni en dépense ni en revenu.
- Règles : « le libellé contient CARREFOUR → Courses ». Quand tu classes une opération à la main, Finanza propose d'en faire une règle.
- Nouvelles cartes : Budget du mois (reste à vivre), Dépenses par catégorie, Revenus et dépenses sur six mois, Dernières opérations.

## 0.7.0

Sauvegarde et restauration.

- Une copie automatique chaque jour, les 30 dernières gardées (dossier « sauvegardes » à côté des données).
- Réglages › Sauvegarde : sauvegarder maintenant, restaurer une copie (deux clics), supprimer.
- Changer de PC : export de toutes tes données dans un fichier, puis import sur l'autre PC. Ton code et tes appareils de déverrouillage restent propres à chaque PC.
- Avant chaque restauration ou import, l'état actuel est sauvegardé.

## 0.6.1

Correction : la source BCE ne répondait pas sur certains PC.

- Les certificats de sécurité des services sont maintenant vérifiés par Windows lui-même, qui va chercher les autorités récentes qu'il ne connaît pas encore (celle de la BCE en faisait partie).
- Messages d'erreur plus précis : pas de connexion, service trop lent, certificat refusé, trop de demandes.

## 0.6.0

Sources de données : un catalogue de services gratuits, à installer au choix.

- Réglages › Sources : 9 sources sans compte ni clé. Yahoo Finance (bourse), CoinGecko (crypto), Frankfurter (devises BCE), mempool.space, Blockscout et Solana (adresses publiques en lecture seule), Alternative.me (sentiment crypto), Eurostat (inflation), BCE (taux directeur). Pour chacune : ce qu'elle apporte, ce qui est envoyé, et son suivi (dernier appel, erreurs). Rien n'est contacté tant qu'une source n'est pas installée.
- Comptes reliés : sur un PEA, un compte-titres ou un portefeuille crypto, ajoute tes titres et leur quantité (recherche par nom), ou une adresse publique. Le solde se calcule tout seul et s'ajoute à l'historique.
- Nouvelles cartes : Marchés, Cryptos, Devises, Inflation, Taux de la BCE, Sentiment crypto.
- Mise en route : nouvelle étape Tes sources.
- Finanza refuse toujours les phrases de récupération et les clés privées.

## 0.5.0

Comptes et premières cartes.

- Réglages › Comptes : ajoute tes comptes (courant, livrets, placements, biens, emprunts) avec leur solde. Chaque nouveau solde est gardé : l'historique se construit tout seul.
- Cartes : Patrimoine net, Répartition, Évolution du patrimoine, Comptes, Soldes à mettre à jour. Bouton « Ajouter une carte » sur chaque page ; Disposition pour les ranger, les redimensionner ou les retirer.
- Mise en route : deux nouvelles étapes, Tes comptes et Ton accueil.

## 0.4.0

Mise en route guidée.

- Au premier lancement, un assistant t'accompagne en 4 étapes : profil, sécurité, apparence, pages.
- Chaque étape peut être passée et reprise plus tard ; ce qui est déjà fait dans les Réglages est reconnu tout seul.
- Sur la première page, une carte montre où tu en es et la prochaine étape.
- Réglages › Mise en route : l'état de chaque étape, sa date, et le suivi de tout ce qui a été fait.

## 0.3.0

Finanza devient une vraie application.

- Finanza s'ouvre dans sa propre fenêtre, avec son icône dans la barre des tâches : plus de navigateur ni de barre d'adresse.
- Fermer la fenêtre arrête Finanza.
- Lancé au démarrage de Windows, Finanza tourne en arrière-plan ; l'icône ouvre la fenêtre.
- La fenêtre s'adapte à la taille de l'écran.

## 0.2.2

Version à jour partout.

- Page Nouveautés (CHANGELOG) et lien vers la dernière version dans le README.
- Une version ne peut plus être publiée sans ses notes, ni avec un numéro différent de celui de l'app.

## 0.2.1

Installateur aux couleurs de Finanza.

- Thème sombre Améthyste, quatre écrans : Bienvenue, Emplacement, Options, C'est prêt.
- Aucune demande de droits administrateur.

## 0.2.0

Première version à installer.

- Installateur Windows : choix du dossier, icône sur le Bureau, démarrage avec Windows au choix. Rien d'autre à installer.
- Mises à jour : Finanza prévient quand une nouvelle version sort (bandeau et Réglages › Mises à jour) et l'installe en un clic. Tes données ne sont pas touchées.
- Verrou par code, Face ID / Windows Hello, appareils connectés et journal des connexions.
- Pages à créer, renommer, ranger ; thèmes Améthyste, Minuit, Nacre et Verre.

Données : dossier `.finanza` de ton profil Windows. Adresse : http://127.0.0.1:8780
