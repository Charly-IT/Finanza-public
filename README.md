# Finanza

Tableau de bord financier personnel, installé sur ton ordinateur. Tes données restent chez toi.

Finanza part d'une base vide : tu choisis tes pages, tes cartes, tes comptes, tes règles de calcul et ton apparence.

## État

En construction. La structure est là : verrou (code, Face ID / Windows Hello), pages à créer, renommer et ranger,
thèmes, grille de cartes. Le catalogue de cartes arrive ensuite.

## Essayer (développeurs)

```
pip install -r requirements.txt
cd src
python -m finanza
```

Puis ouvre http://127.0.0.1:8765. Les données vont dans `~/.finanza` (ou dans le dossier `FINANZA_DATA`).

## Principes

- **Local** : un petit serveur sur ton ordinateur, une base SQLite. Rien n'est envoyé ailleurs.
- **Gratuit** : uniquement des sources de données et des bibliothèques gratuites.
- **Lecture seule** : Finanza lit tes comptes et calcule. Il ne passe aucun ordre, aucun virement.

## Avertissement

Finanza est un outil de suivi et de calcul. Ce n'est pas un conseil en investissement : tes décisions restent les tiennes.

## Licence

MIT, voir [LICENSE](LICENSE).
