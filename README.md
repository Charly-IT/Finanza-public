# Finanza

[![Dernière version](https://img.shields.io/github/v/release/Charly-IT/Finanza-public?label=version)](https://github.com/Charly-IT/Finanza-public/releases/latest)

Tableau de bord financier personnel, installé sur ton ordinateur. Tes données restent chez toi.

Tout est prêt dès l'installation : tableaux de bord, sources de cours, catégories de budget, alertes. Tu relies ou saisis tes comptes,
puis tu modifies ce que tu veux : pages, cartes, règles de calcul, apparence.

## Installer (Windows)

1. Télécharge **Finanza-Setup** sur la page de la [dernière version](https://github.com/Charly-IT/Finanza-public/releases/latest).
2. Lance-le. Si Windows affiche « Windows a protégé votre ordinateur » : **Informations complémentaires**, puis **Exécuter quand même**.
3. Finanza s'ouvre dans sa propre fenêtre. Crée ton code.

Les mises à jour s'installent seules quand Finanza ne sert pas (réglable), après vérification de leur empreinte. Ce qui change à chaque version : [Nouveautés](CHANGELOG.md).

Pour enlever Finanza : **Désinstaller Finanza**, dans son dossier, ou la liste des applications de Windows. Tes données restent dans le dossier `.finanza` de ton compte Windows.

![Accueil](docs/accueil.png)

## Ce que fait Finanza

- **Patrimoine** : tes comptes (courant, livrets, assurance vie, PEA, crypto, emprunts…), leur évolution et leur répartition.
- **Connexions** : banque (Enable Banking, accès agréé DSP2, gratuit pour tes propres comptes), export du courtier, plateformes crypto
  (Binance, Coinbase, Kraken, Bitpanda, OKX, KuCoin, Bitstamp), Finary et Interactive Brokers en lecture seule, relevés importés tout seuls depuis ton dossier Téléchargements.
  Jamais d'identifiant de banque, jamais d'ordre ni de virement.
- **Bourse et crypto** : note tes titres et leur prix de revient, ou une adresse publique (Bitcoin, Ethereum, Solana, Base, Arbitrum, Polygon, BNB Chain, Litecoin, Cardano…) : la valeur et les plus-values se calculent seules.
- **Cours en direct** : actions, fonds, indices et cryptos, sans clé. Chaque action détenue a son seuil de sortie, avec une alerte quand le cours passe dessous.
- **Budget** : importe le relevé de ta banque (CSV, Excel, OFX ou QIF, colonnes reconnues dans sept langues), range chaque opération dans une catégorie précise en lisant son libellé (84 catégories), fixe un budget par catégorie. L'analyse du mois compare ton rythme à d'habitude et estime la fin du mois.
- **Objectifs** : un montant, une date, les comptes qui y servent ; Finanza calcule l'effort mensuel.
- **Projection** : ton patrimoine dans 5 à 40 ans, compte par compte, d'après ton plan du mois, tes rendements, l'inflation et les impôts de ton pays, avec des « Et si… ».
- **Analyse d'actions** : un avis net (Investir, Attendre, Ne pas investir) sur n'importe quelle action, avec le passé, le présent et l'avenir de la société, l'avis des analystes et le cours. Liste de suivi tenue à jour.
- **Face à un ETF Monde** : tes placements comparés au même argent placé aux mêmes dates dans un ETF MSCI World.
- **Plan du mois** : ta paye repérée et répartie entre charges, dépenses planifiées, coussin, objectifs et placements ; une ligne se coche quand le virement apparaît dans tes comptes.
- **Idées et plan d'achat** : une recherche quotidienne parmi les grandes sociétés américaines et européennes, et ton budget du mois réparti, frais compris.
- **Et si j'achète ?** : poids, frais, impôt et pire chute passée d'un achat envisagé, avant de passer l'ordre.
- **Impôts** : calendrier fiscal de 11 pays, rappels, ventes et dividendes rangés par case de la déclaration, et comparaison des enveloppes (PEA ou compte-titres, ISA, CELI, Roth IRA…).
- **Fiches de paye** : lues en PDF sur ton PC, pour la France et 13 autres pays. Un dossier leur est réservé : ce que tu y déposes s'ajoute tout seul.
- **Veille** : l'actualité de tes sociétés et de l'économie, résumée chaque matin par une **IA locale** facultative (Ollama) que Finanza installe et règle.
- **Facultatif** : marché crypto, simulateur en argent fictif, achats réguliers (DCA), comparaison de villes pour s'expatrier, notifications sur le téléphone.
- **Compte Finanza**, facultatif : tes comptes, tes analyses et tes réglages reviennent sur un autre PC, sans rien reconnecter. Tout est chiffré sur ton ordinateur avant de partir ; le serveur ne peut rien lire.
- **Plusieurs PC sans compte** : synchronisation par un dossier partagé, chiffrée avec ta phrase secrète.
- **Ton pays** : taux de l'épargne réglementée, fiscalité des gains et inflation de ton pays ; rendements calculés automatiquement d'après les marchés.
- **7 langues** (français, anglais, espagnol, allemand, italien, portugais, néerlandais), choisies à l'installation ; affichage en euros ou en dollars d'un clic.
- **Alertes** : notifications Windows quand un solde est à mettre à jour, qu'un cours franchit un prix, qu'un budget ou un objectif est atteint, qu'une date d'impôts approche ou qu'un avis change.
- **Sauvegarde** : copie automatique chaque jour, export et import pour changer de PC.
- **Personnalisable de A à Z** : pages, cartes déplaçables et redimensionnables, thèmes, règles de calcul, sources de données au choix.
- **Partout** : la même interface sur ordinateur et sur téléphone, avec un verrou (code, Windows Hello).

| Plan du mois | Budget |
| --- | --- |
| ![Plan du mois](docs/plan.png) | ![Budget](docs/budget.png) |

| Projection | Réglages |
| --- | --- |
| ![Projection](docs/projection.png) | ![Réglages](docs/reglages.png) |

<img src="docs/mobile.png" alt="Sur téléphone" width="260">

### Sources de données

Toutes gratuites et sans compte. Elles se coupent une par une dans Réglages › Sources de données, où tu vois ce que chacune reçoit. Tes montants ne sont jamais envoyés.

- **Bourse** : Yahoo Finance, Nasdaq et Forex Factory (agenda de la semaine).
- **Crypto** : CoinGecko, Alternative.me (sentiment du marché), Hyperliquid (simulateur en argent fictif, à activer).
- **Adresses publiques** : mempool.space (Bitcoin), Blockscout (Ethereum), Solana, nœuds publics de sept réseaux compatibles Ethereum, litecoinspace.org (Litecoin), Koios (Cardano).
- **Économie** : Banque centrale européenne, Eurostat, Trésor américain, Frankfurter (taux de change).
- **Actualités et logos** : Google Actualités ; Financial Modeling Prep, CoinGecko et Parqet.

## Essayer (développeurs)

```
pip install -r requirements.txt
cd src
python -m finanza
```

Puis ouvre http://127.0.0.1:8780. Les données vont dans `~/.finanza` (ou dans le dossier `FINANZA_DATA`).

Pour publier une version : écris `notes/<version>.md`, puis lance `outils/publier.ps1 -Version <version>`.
Le script met la version à jour partout, vérifie, puis envoie l'étiquette : GitHub fabrique l'installateur et le publie.

## Signaler un problème

Dans Finanza : **Support**, en bas du menu. Le rapport ne contient ni montant ni nom, et tu le relis avant de le publier.
Ou directement sur [GitHub](https://github.com/Charly-IT/Finanza-public/issues).

## Principes

- **Local** : un petit serveur sur ton ordinateur, une base SQLite. Rien n'est envoyé ailleurs, sauf ce que tu actives : synchronisation (fichier chiffré), notifications sur le téléphone et compte Finanza (facultatif ; tes données y sont chiffrées de bout en bout : voir [comptes/](comptes/LISEZMOI.md)).
- **Gratuit** : uniquement des sources de données et des bibliothèques gratuites.
- **Lecture seule** : Finanza lit tes comptes et calcule. Il ne passe aucun ordre, aucun virement.

## Avertissement

Finanza est un outil de suivi et de calcul. Ce n'est pas un conseil en investissement : tes décisions restent les tiennes.

## Licence

MIT, voir [LICENSE](LICENSE).
