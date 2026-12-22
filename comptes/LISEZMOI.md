# Comptes Finanza

Petit serveur pour le compte **facultatif** de Finanza. Il garde : pseudo, e-mail si la personne le donne, langue, pays, version, système,
jour d'inscription et de dernière activité. Aucune donnée financière : une demande qui contient un autre champ est refusée en entier.
Le mot de passe ne quitte pas l'appareil ; le serveur ne reçoit qu'une clé dérivée (PBKDF2, 600 000 tours) et n'en garde qu'une empreinte.

- `src/index.js` : le serveur (Cloudflare Workers) ; `schema.sql` : la base (D1).
- `src/admin.html` : la page `/admin`, un seul compte admin possible.
- `src/confidentialite.html` : la page publique `/confidentialite`.

**Essayer sur son PC** : `npm ci`, écrire `SECRET=` (32 caractères au moins) et `CODE_ADMIN=` (16 au moins) dans `.dev.vars`, puis
`npx wrangler d1 execute finanza-comptes --local --file schema.sql`, `npx wrangler dev --local --port 8797 --test-scheduled` et `node test.mjs`.

**Mettre en ligne** : `mettre_en_ligne.ps1`, puis écrire l'adresse obtenue dans `SERVEUR` (`src/finanza/compte.py`).
Tant que cette adresse est vide, l'app n'affiche rien et n'envoie rien.

**Nom du responsable** (page de confidentialité) : `npx wrangler secret put RESPONSABLE`. Il reste chez Cloudflare, pas dans ce dépôt.

**Mot de passe admin** : bouton « Mot de passe » de la page `/admin`. S'il est perdu : `npx wrangler d1 execute finanza-comptes --remote --command "DELETE FROM comptes WHERE role = 'admin'"`,
puis `npx wrangler secret put CODE_ADMIN` avec un nouveau code (16 caractères au moins) et recréer le compte admin sur `/admin`. Les comptes des utilisateurs ne bougent pas.

Offre gratuite de Cloudflare : au-delà des limites du jour, le serveur répond une erreur jusqu'au lendemain, sans facturation. Finanza continue de marcher.
