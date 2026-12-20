# Finanza

[![Dernière version](https://img.shields.io/github/v/release/Charly-IT/Finanza-public?label=version)](https://github.com/Charly-IT/Finanza-public/releases/latest)

Tableau de bord financier personnel, installé sur ton ordinateur. Tes données restent chez toi.

Finanza part d'une base vide : tu choisis tes pages, tes cartes, tes comptes, tes règles de calcul et ton apparence.

## Installer (Windows)

1. Télécharge **Finanza-Setup** sur la page de la [dernière version](https://github.com/Charly-IT/Finanza-public/releases/latest).
2. Lance-le. Si Windows affiche « Windows a protégé votre ordinateur » : **Informations complémentaires**, puis **Exécuter quand même**.
3. Finanza s'ouvre dans sa propre fenêtre. Crée ton code.

Les mises à jour se font depuis l'app : un bandeau prévient quand une nouvelle version sort. Ce qui change à chaque version : [Nouveautés](CHANGELOG.md).

## État

En construction. La structure est là : installateur et mises à jour, mise en route guidée, verrou (code, Face ID / Windows Hello),
pages à créer, renommer et ranger, thèmes, comptes saisis à la main, cartes (patrimoine, répartition, évolution, marchés, cryptos, devises, inflation…), catalogue de sources de données gratuites à installer au choix (cours de bourse et crypto, taux de change, adresses publiques Bitcoin, Ethereum et Solana, Eurostat, BCE).

## Essayer (développeurs)

```
pip install -r requirements.txt
cd src
python -m finanza
```

Puis ouvre http://127.0.0.1:8780. Les données vont dans `~/.finanza` (ou dans le dossier `FINANZA_DATA`).

Pour publier une version : écris `notes/<version>.md`, puis lance `outils/publier.ps1 -Version <version>`.
Le script met la version à jour partout, vérifie, puis envoie l'étiquette : GitHub fabrique l'installateur et le publie.

## Principes

- **Local** : un petit serveur sur ton ordinateur, une base SQLite. Rien n'est envoyé ailleurs.
- **Gratuit** : uniquement des sources de données et des bibliothèques gratuites.
- **Lecture seule** : Finanza lit tes comptes et calcule. Il ne passe aucun ordre, aucun virement.

## Avertissement

Finanza est un outil de suivi et de calcul. Ce n'est pas un conseil en investissement : tes décisions restent les tiennes.

## Licence

MIT, voir [LICENSE](LICENSE).
