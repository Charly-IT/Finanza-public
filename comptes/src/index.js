/* Comptes facultatifs de Finanza.
   Ce serveur ne connaît que : pseudo, e-mail facultatif, langue, pays, version, système, jour d'inscription et de dernière activité.
   Un champ qui n'est pas dans la liste fait refuser toute la demande.
   Les données d'un compte arrivent en un seul paquet, chiffré sur l'appareil : la clé n'est jamais ici, le paquet ne peut pas être lu. */
import ADMIN from "./admin.html";
import CONF from "./confidentialite.html";

const JOUR = 86400, SESSION = { app: 180 * JOUR, admin: 12 * 3600 }, INACTIF_JOURS = 730;
const INFOS = { langue: /^[a-z]{2}$/, pays: /^[A-Z]{2}$/, version: /^\d{1,3}\.\d{1,3}\.\d{1,3}$/, systeme: /^(Windows|macOS|Linux|Autre)$/ };
const PSEUDO = /^[A-Za-z0-9][A-Za-z0-9._-]{2,19}$/, CLE = /^[0-9a-f]{64}$/, EMAIL = /^[^\s@<>"]{1,64}@[^\s@<>"]{1,180}\.[A-Za-z]{2,24}$/;
const MORCEAU = 1_500_000, PAQUET_MAX = 4 * MORCEAU, PAQUET = /^[A-Za-z0-9+/=]+$/, ENVELOPPE = /^[A-Za-z0-9+/=]{80,200}$/;
const RESERVES = new Set(["admin", "administrateur", "finanza", "support", "root", "moderateur"]);

class Refus extends Error { constructor(statut, msg) { super(msg); this.statut = statut; } }
const maintenant = () => Math.floor(Date.now() / 1000);
const jour = (t = Date.now()) => new Date(t).toISOString().slice(0, 10);
const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
const alea = (n = 32) => hex(crypto.getRandomValues(new Uint8Array(n)));
const sha = async (s) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
function egal(a, b) { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; }

const SECU = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "Strict-Transport-Security": "max-age=31536000" };
const json = (o, statut = 200, h = {}) => new Response(JSON.stringify(o), { status: statut, headers: { "Content-Type": "application/json; charset=utf-8", ...SECU, ...h } });
const txt = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
function page(html, env) {
  const n = alea(16);
  return new Response(html.replaceAll("__NONCE__", n).replaceAll("__CONTACT__", txt(env.CONTACT)).replaceAll("__RESPONSABLE__", txt(env.RESPONSABLE || "Finanza")), { headers: { "Content-Type": "text/html; charset=utf-8", ...SECU,
    "Content-Security-Policy": `default-src 'none'; script-src 'nonce-${n}'; style-src 'nonce-${n}'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'` } });
}

async function corps(req, permis) {
  const t = await req.text();
  if (t.length > 2000) throw new Refus(413, "Demande trop longue.");
  let o;
  try { o = JSON.parse(t || "{}"); } catch { throw new Refus(400, "Demande illisible."); }
  if (!o || typeof o !== "object" || Array.isArray(o)) throw new Refus(400, "Demande illisible.");
  for (const [k, v] of Object.entries(o)) {
    if (!permis.includes(k)) throw new Refus(400, "Champ refusé : ce serveur ne reçoit aucune autre information.");
    if (typeof v !== "string") throw new Refus(400, "Demande illisible.");
  }
  return o;
}
function infos(o) {
  const r = {};
  for (const [k, re] of Object.entries(INFOS)) if (o[k]) { if (!re.test(o[k])) throw new Refus(400, "Demande invalide."); r[k] = o[k]; }
  return r;
}
function email(v) {
  const e = (v || "").trim();
  if (e && !EMAIL.test(e)) throw new Refus(400, "Cette adresse e-mail n'est pas valide.");
  return e || null;
}
function identite(o) {
  const p = (o.pseudo || "").trim();
  if (!PSEUDO.test(p)) throw new Refus(400, "Pseudo : 3 à 20 lettres sans accent, chiffres, point ou tiret.");
  if (!CLE.test(o.cle || "")) throw new Refus(400, "Demande invalide.");
  return { p, k: p.toLowerCase() };
}

/* Compte une tentative et refuse au-delà de la limite. */
async function limite(env, k, max, duree) {
  const t = maintenant();
  const r = await env.DB.prepare("INSERT INTO essais (k, n, fin) VALUES (?1, 1, ?2) ON CONFLICT (k) DO UPDATE SET n = CASE WHEN fin < ?3 THEN 1 ELSE n + 1 END, fin = CASE WHEN fin < ?3 THEN ?2 ELSE fin END RETURNING n")
    .bind(k, t + duree, t).first();
  if (r.n > max) throw new Refus(429, "Trop d'essais. Réessaie plus tard.");
}
const ip = async (req, env) => (await sha(`${env.SECRET}:${jour()}:${req.headers.get("CF-Connecting-IP") || "local"}`)).slice(0, 24);

async function ouvrir(env, compte, genre) {
  const jeton = alea();
  await env.DB.prepare("INSERT INTO sessions (jeton, compte, genre, fin) VALUES (?, ?, ?, ?)").bind(await sha(jeton), compte, genre, maintenant() + SESSION[genre]).run();
  return jeton;
}
async function lire(env, jeton, genre) {
  if (!CLE.test(jeton || "")) throw new Refus(401, "Connecte-toi.");
  const c = await env.DB.prepare("SELECT c.* FROM sessions s JOIN comptes c ON c.id = s.compte WHERE s.jeton = ? AND s.genre = ? AND s.fin > ? AND c.statut = 'actif'").bind(await sha(jeton), genre, maintenant()).first();
  if (!c || (genre === "admin" && c.role !== "admin")) throw new Refus(401, "Connecte-toi.");
  return c;
}
const porteur = (req) => (req.headers.get("Authorization") || "").replace(/^Bearer /, "");
const cookie = (req) => ((req.headers.get("Cookie") || "").match(/(?:^|;\s*)fz_admin=([0-9a-f]{64})/) || [])[1];
const poser = (req, j, age) => `fz_admin=${j}; Path=/admin; HttpOnly; SameSite=Strict; Max-Age=${age}${new URL(req.url).protocol === "https:" ? "; Secure" : ""}`;
const vue = (c) => ({ pseudo: c.pseudo, email: c.email, langue: c.langue, pays: c.pays, version: c.version, systeme: c.systeme, cree_le: c.cree_le, vu_le: c.vu_le, ...(c.role === "admin" ? { admin: true } : {}) });

async function verifier(env, req, o) {
  const { k } = identite(o), q = await ip(req, env);
  await limite(env, `ip:${q}`, 10, 900);
  await limite(env, `ps:${k}`, 100, 3600);
  const c = await env.DB.prepare("SELECT * FROM comptes WHERE pseudo_k = ?").bind(k).first();
  const h = await sha(`${c ? c.sel : "-"}:${o.cle}`);
  if (!c || !egal(h, c.hash)) throw new Refus(401, "Pseudo ou mot de passe incorrect.");
  if (c.statut !== "actif") throw new Refus(403, "Ce compte est suspendu.");
  await env.DB.prepare("DELETE FROM essais WHERE k IN (?, ?)").bind(`ip:${q}`, `ps:${k}`).run();
  return c;
}
/* Nouveau mot de passe : l'ancien est exigé, tous les appareils sont déconnectés, et la clé des données est enfermée par le nouveau. */
async function changer(env, c, o) {
  await limite(env, `chg:${c.id}`, 10, 900);
  if (!egal(await sha(`${c.sel}:${o.ancienne}`), c.hash)) throw new Refus(403, "Mot de passe actuel incorrect.");
  const sel = alea(16);
  await env.DB.batch([env.DB.prepare("UPDATE comptes SET sel = ?, hash = ? WHERE id = ?").bind(sel, await sha(`${sel}:${o.cle}`), c.id),
    ...(o.mdp ? [env.DB.prepare("UPDATE coffres SET mdp = ? WHERE compte = ?").bind(enveloppe(o.mdp), c.id)] : []),
    env.DB.prepare("DELETE FROM sessions WHERE compte = ?").bind(c.id), env.DB.prepare("DELETE FROM essais WHERE k = ?").bind(`chg:${c.id}`)]);
}
async function creer(env, o, role) {
  const { p, k } = identite(o), sel = alea(16), id = alea(12), i = infos(o);
  if (role === "membre" && RESERVES.has(k)) throw new Refus(409, "Ce pseudo n'est pas disponible.");
  const r = await env.DB.prepare("INSERT INTO comptes (id, pseudo, pseudo_k, email, sel, hash, role, langue, pays, version, systeme, cree_le, vu_le) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING")
    .bind(id, p, k, email(o.email), sel, await sha(`${sel}:${o.cle}`), role, i.langue ?? null, i.pays ?? null, i.version ?? null, i.systeme ?? null, jour(), jour()).run();
  if (!r.meta.changes) throw new Refus(409, role === "admin" ? "Le compte admin existe déjà, ou ce pseudo est pris." : "Ce pseudo n'est pas disponible.");
  return id;
}
const vider = (env, id) => [env.DB.prepare("DELETE FROM morceaux WHERE compte = ?").bind(id), env.DB.prepare("DELETE FROM coffres WHERE compte = ?").bind(id)];
const effacer = (env, id) => env.DB.batch([...vider(env, id), env.DB.prepare("DELETE FROM sessions WHERE compte = ?").bind(id), env.DB.prepare("DELETE FROM comptes WHERE id = ? AND role <> 'admin'").bind(id)]);
function enveloppe(v) { if (!ENVELOPPE.test(v || "")) throw new Refus(400, "Demande invalide."); return v; }

/* ---------- ce que l'app appelle ---------- */
const APP = {
  "POST /v1/inscription": async (req, env) => {
    const o = await corps(req, ["pseudo", "cle", "email", "accord", ...Object.keys(INFOS)]);
    if (o.accord !== "oui") throw new Refus(400, "Accepte d'abord les règles de confidentialité.");
    identite(o); email(o.email); infos(o);                               // tout est vérifié avant de compter l'essai
    await limite(env, `new:${await ip(req, env)}`, 5, 3600);
    const id = await creer(env, o, "membre");
    return json({ jeton: await ouvrir(env, id, "app"), compte: vue(await env.DB.prepare("SELECT * FROM comptes WHERE id = ?").bind(id).first()) }, 201);
  },
  "POST /v1/connexion": async (req, env) => {
    const c = await verifier(env, req, await corps(req, ["pseudo", "cle"]));     // l'admin aussi : cette session n'ouvre pas la page admin
    return json({ jeton: await ouvrir(env, c.id, "app"), compte: vue(c) });
  },
  "POST /v1/nouveau-mot-de-passe": async (req, env) => {
    const o = await corps(req, ["pseudo", "cle", "code"]), { k } = identite(o);
    await limite(env, `ip:${await ip(req, env)}`, 10, 900);
    const c = await env.DB.prepare("SELECT * FROM comptes WHERE pseudo_k = ? AND statut = 'actif'").bind(k).first();
    if (!c || !c.reinit || c.reinit_fin < maintenant() || !egal(c.reinit, await sha((o.code || "").trim().toUpperCase()))) throw new Refus(401, "Code incorrect ou expiré.");
    const sel = alea(16);
    await env.DB.batch([env.DB.prepare("UPDATE comptes SET sel = ?, hash = ?, reinit = NULL, reinit_fin = NULL WHERE id = ?").bind(sel, await sha(`${sel}:${o.cle}`), c.id),
      env.DB.prepare("DELETE FROM sessions WHERE compte = ?").bind(c.id)]);
    return json({ jeton: await ouvrir(env, c.id, "app"), compte: vue(c) });
  },
  "GET /v1/moi": async (req, env) => json({ compte: vue(await lire(env, porteur(req), "app")) }),
  "POST /v1/moi": async (req, env) => {                                    // une fois par jour : dernière activité et version
    const c = await lire(env, porteur(req), "app"), o = await corps(req, ["email", ...Object.keys(INFOS)]), i = infos(o);
    const n = { ...c, ...i, vu_le: jour(), ...("email" in o ? { email: email(o.email) } : {}) };
    await env.DB.batch([env.DB.prepare("UPDATE comptes SET email = ?, langue = ?, pays = ?, version = ?, systeme = ?, vu_le = ? WHERE id = ?").bind(n.email, n.langue, n.pays, n.version, n.systeme, n.vu_le, c.id),
      env.DB.prepare("UPDATE sessions SET fin = ? WHERE jeton = ?").bind(maintenant() + SESSION.app, await sha(porteur(req)))]);      // un appareil qui sert reste connecté
    return json({ compte: vue(n) });
  },
  "POST /v1/deconnexion": async (req, env) => {
    await env.DB.prepare("DELETE FROM sessions WHERE jeton = ? AND genre = 'app'").bind(await sha(porteur(req))).run();
    return json({ ok: true });
  },
  "DELETE /v1/moi": async (req, env) => {
    const c = await lire(env, porteur(req), "app");
    if (c.role === "admin") throw new Refus(403, "Le compte admin ne se supprime pas ici.");
    await effacer(env, c.id);
    return json({ ok: true });
  },
  "POST /v1/mot-de-passe": async (req, env) => {                          // la clé des données est enfermée à nouveau, dans la même écriture
    const c = await lire(env, porteur(req), "app"), o = await corps(req, ["ancienne", "cle", "mdp"]);
    if (!CLE.test(o.ancienne || "") || !CLE.test(o.cle || "")) throw new Refus(400, "Demande invalide.");
    await changer(env, c, o);
    return json({ jeton: await ouvrir(env, c.id, "app"), compte: vue(c) });
  },

  /* ---------- données du compte : un paquet fermé ---------- */
  "GET /v1/donnees/etat": async (req, env) => {
    const c = await lire(env, porteur(req), "app"), d = await env.DB.prepare("SELECT version, taille, le, mdp, secours FROM coffres WHERE compte = ?").bind(c.id).first();
    return json({ version: d ? d.version : 0, taille: d ? d.taille : 0, le: d ? d.le : null, cles: d ? { mdp: d.mdp, secours: d.secours } : null });
  },
  "PUT /v1/donnees/cles": async (req, env) => {
    const c = await lire(env, porteur(req), "app"), o = await corps(req, ["mdp", "secours", "action"]);
    await limite(env, `cles:${c.id}`, 20, 3600);
    if (o.action === "creer" || o.action === "recommencer") {             // nouvelle clé : l'ancien paquet, s'il existe, ne s'ouvrirait plus
      const neuf = env.DB.prepare("INSERT INTO coffres (compte, mdp, secours, version) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING").bind(c.id, enveloppe(o.mdp), enveloppe(o.secours), maintenant());
      const r = await env.DB.batch(o.action === "creer" ? [neuf] : [...vider(env, c.id), neuf]);
      if (!r.at(-1).meta.changes) throw new Refus(409, "Un autre appareil vient d'enregistrer des données.");
    } else {
      const r = await env.DB.prepare("UPDATE coffres SET mdp = coalesce(?, mdp), secours = coalesce(?, secours) WHERE compte = ?")
        .bind(o.mdp ? enveloppe(o.mdp) : null, o.secours ? enveloppe(o.secours) : null, c.id).run();
      if (!r.meta.changes) throw new Refus(409, "Ce compte n'a pas encore de données.");
    }
    return json({ ok: true });
  },
  "GET /v1/donnees": async (req, env) => {
    const c = await lire(env, porteur(req), "app");
    const { results: l } = await env.DB.prepare("SELECT m.version, m.texte FROM coffres d JOIN morceaux m ON m.compte = d.compte AND m.version = d.version WHERE d.compte = ? ORDER BY m.n").bind(c.id).all();
    if (!l.length) throw new Refus(404, "Ce compte n'a pas encore de données.");
    return new Response(l.map((x) => x.texte).join(""), { headers: { "Content-Type": "text/plain; charset=utf-8", "X-Version": String(l[0].version), ...SECU } });
  },
  "PUT /v1/donnees": async (req, env) => {
    const c = await lire(env, porteur(req), "app"), v = parseInt(req.headers.get("X-Version") || "", 10);
    if (!Number.isInteger(v) || v < 0) throw new Refus(400, "Demande invalide.");
    if (Number(req.headers.get("Content-Length") || 0) > PAQUET_MAX) throw new Refus(413, "Tes données sont trop grosses pour être gardées en ligne.");
    await limite(env, `don:${c.id}`, 60, 3600);
    const t = await req.text();
    if (t.length > PAQUET_MAX) throw new Refus(413, "Tes données sont trop grosses pour être gardées en ligne.");
    if (t.length < 40 || !PAQUET.test(t.slice(0, 400))) throw new Refus(400, "Demande invalide.");
    const marque = alea(12), q = [env.DB.prepare("UPDATE coffres SET version = version + 1, taille = ?, marque = ?, le = ? WHERE compte = ? AND version = ?").bind(t.length, marque, maintenant(), c.id, v)];
    for (let n = 0; n * MORCEAU < t.length; n++)                          // ne s'écrit que si la ligne ci-dessus a changé
      q.push(env.DB.prepare("INSERT INTO morceaux (compte, version, n, texte) SELECT compte, version, ?, ? FROM coffres WHERE compte = ? AND marque = ?").bind(n, t.slice(n * MORCEAU, (n + 1) * MORCEAU), c.id, marque));
    q.push(env.DB.prepare("DELETE FROM morceaux WHERE compte = ?1 AND version < (SELECT version FROM coffres WHERE compte = ?1)").bind(c.id));
    const r = await env.DB.batch(q);
    if (!r[0].meta.changes) throw new Refus(409, "Un autre appareil vient d'enregistrer des données.");
    return json({ version: v + 1 });
  },
  "DELETE /v1/donnees": async (req, env) => { await env.DB.batch(vider(env, (await lire(env, porteur(req), "app")).id)); return json({ ok: true }); },

  "GET /v1/utilisateurs": async (req, env) => {                           // l'admin, depuis son app : la liste seulement ; les actions restent sur la page admin
    if ((await lire(env, porteur(req), "app")).role !== "admin") throw new Refus(403, "Réservé à l'admin.");
    const r = await liste(env, new URL(req.url).searchParams);
    return json({ ...r, comptes: r.comptes.map(({ id, email, role, ...c }) => c) });
  },
};

/* ---------- page admin ---------- */
const COLS = "id, pseudo, email, role, statut, langue, pays, version, systeme, cree_le, vu_le";
const TRIS = { recent: "cree_le DESC, pseudo_k", vu: "vu_le DESC, pseudo_k", pseudo: "pseudo_k" };
async function liste(env, u) {
  const q = (u.get("q") || "").trim().toLowerCase().slice(0, 60), p = Math.max(0, Math.min(9999, parseInt(u.get("page")) || 0));
  const filtre = "role <> 'admin' AND (?1 = '' OR instr(pseudo_k, ?1) OR instr(lower(coalesce(email, '')), ?1))", il = (n) => jour(Date.now() - n * JOUR * 1000);
  const [rows, n, s, pays, vers, place] = await env.DB.batch([
    env.DB.prepare(`SELECT ${COLS} FROM comptes WHERE ${filtre} ORDER BY ${TRIS[u.get("tri")] || TRIS.recent} LIMIT 50 OFFSET ?2`).bind(q, p * 50),
    env.DB.prepare(`SELECT count(*) n FROM comptes WHERE ${filtre}`).bind(q),
    env.DB.prepare("SELECT count(*) total, coalesce(sum(vu_le >= ?1), 0) actifs7, coalesce(sum(vu_le >= ?2), 0) actifs30, coalesce(sum(cree_le >= ?2), 0) nouveaux30, coalesce(sum(statut = 'suspendu'), 0) suspendus FROM comptes WHERE role <> 'admin'").bind(il(7), il(30)),
    env.DB.prepare("SELECT coalesce(pays, '?') k, count(*) n FROM comptes WHERE role <> 'admin' GROUP BY 1 ORDER BY 2 DESC LIMIT 6"),
    env.DB.prepare("SELECT coalesce(version, '?') k, count(*) n FROM comptes WHERE role <> 'admin' GROUP BY 1 ORDER BY 2 DESC LIMIT 6"),
    env.DB.prepare("SELECT count(*) n, coalesce(sum(taille), 0) octets FROM coffres WHERE taille > 0")]);      // la place prise, jamais ce qu'il y a dedans
  return { comptes: rows.results, trouves: n.results[0].n, page: p, chiffres: s.results[0], pays: pays.results, versions: vers.results, donnees: place.results[0] };
}
const ADM = {
  "GET /admin/api/etat": async (req, env) => json({ pret: !!(await env.DB.prepare("SELECT 1 FROM comptes WHERE role = 'admin'").first()) }),
  "POST /admin/api/premier": async (req, env) => {                        // une seule fois : la base refuse un deuxième admin
    const o = await corps(req, ["pseudo", "cle", "code"]);
    await limite(env, `adm:${await ip(req, env)}`, 5, 3600);
    if (await env.DB.prepare("SELECT 1 FROM comptes WHERE role = 'admin'").first()) throw new Refus(409, "Le compte admin existe déjà.");
    if (!env.CODE_ADMIN || env.CODE_ADMIN.length < 16 || !egal(await sha(o.code || ""), await sha(env.CODE_ADMIN))) throw new Refus(401, "Code d'installation incorrect.");
    const id = await creer(env, o, "admin");
    return json({ ok: true }, 201, { "Set-Cookie": poser(req, await ouvrir(env, id, "admin"), SESSION.admin) });
  },
  "POST /admin/api/connexion": async (req, env) => {
    const c = await verifier(env, req, await corps(req, ["pseudo", "cle"]));
    if (c.role !== "admin") throw new Refus(401, "Pseudo ou mot de passe incorrect.");
    await env.DB.prepare("UPDATE comptes SET vu_le = ? WHERE id = ?").bind(jour(), c.id).run();
    return json({ ok: true }, 200, { "Set-Cookie": poser(req, await ouvrir(env, c.id, "admin"), SESSION.admin) });
  },
  "GET /admin/api/enveloppe": async (req, env) => {                       // la clé des données de l'admin, enfermée par son mot de passe
    const c = await lire(env, cookie(req), "admin"), d = await env.DB.prepare("SELECT mdp FROM coffres WHERE compte = ?").bind(c.id).first();
    return json({ mdp: d ? d.mdp : null });
  },
  "POST /admin/api/mot-de-passe": async (req, env) => {                   // l'ancien mot de passe est redemandé ; les autres appareils sont déconnectés
    const c = await lire(env, cookie(req), "admin"), o = await corps(req, ["ancienne", "cle", "mdp"]);
    if (!CLE.test(o.ancienne || "") || !CLE.test(o.cle || "")) throw new Refus(400, "Demande invalide.");
    await changer(env, c, o);
    return json({ ok: true }, 200, { "Set-Cookie": poser(req, await ouvrir(env, c.id, "admin"), SESSION.admin) });
  },
  "POST /admin/api/deconnexion": async (req, env) => {
    await env.DB.prepare("DELETE FROM sessions WHERE jeton = ?").bind(await sha(cookie(req) || "")).run();
    return json({ ok: true }, 200, { "Set-Cookie": poser(req, "", 0) });
  },
  "GET /admin/api/comptes": async (req, env) => {
    const moi = await lire(env, cookie(req), "admin");
    return json({ moi: moi.pseudo, ...await liste(env, new URL(req.url).searchParams) });
  },
  "POST /admin/api/compte": async (req, env) => {
    await lire(env, cookie(req), "admin");
    const o = await corps(req, ["id", "action"]), c = await env.DB.prepare("SELECT id, email FROM comptes WHERE id = ? AND role <> 'admin'").bind(o.id || "").first();
    if (!c) throw new Refus(404, "Compte introuvable.");
    if (o.action === "suspendre") await env.DB.batch([env.DB.prepare("UPDATE comptes SET statut = 'suspendu' WHERE id = ?").bind(c.id), env.DB.prepare("DELETE FROM sessions WHERE compte = ?").bind(c.id)]);
    else if (o.action === "reactiver") await env.DB.prepare("UPDATE comptes SET statut = 'actif' WHERE id = ?").bind(c.id).run();
    else if (o.action === "supprimer") await effacer(env, c.id);
    else if (o.action === "code") {                                       // à envoyer à l'e-mail du compte : la personne choisit elle-même son nouveau mot de passe
      if (!c.email) throw new Refus(409, "Ce compte n'a pas d'e-mail : impossible de vérifier que c'est bien cette personne.");
      const code = alea(8).toUpperCase().match(/.{4}/g).join("-");
      await env.DB.prepare("UPDATE comptes SET reinit = ?, reinit_fin = ? WHERE id = ?").bind(await sha(code), maintenant() + JOUR, c.id).run();
      return json({ code });
    } else throw new Refus(400, "Action inconnue.");
    return json({ ok: true });
  },
};

export default {
  async fetch(req, env) {
    const u = new URL(req.url), cle = `${req.method} ${u.pathname}`;
    try {
      if (cle === "GET /") return Response.redirect(`${u.origin}/confidentialite`, 302);
      if (cle === "GET /confidentialite") return page(CONF, env);
      if (cle === "GET /admin") return page(ADMIN, env);
      const f = APP[cle] || ADM[cle];
      if (!f) throw new Refus(404, "Introuvable.");
      if (!env.SECRET || env.SECRET.length < 32) throw new Refus(503, "Serveur pas encore configuré.");
      if (ADM[cle] && req.method !== "GET" && req.headers.get("Origin") !== u.origin) throw new Refus(403, "Demande venue d'un autre site : refusée.");
      return await f(req, env);
    } catch (e) {
      if (e instanceof Refus) return json({ detail: e.message }, e.statut);
      console.error(cle.slice(0, 60), e.name);                            // jamais le contenu de la demande
      return json({ detail: "Le serveur a un problème. Réessaie plus tard." }, 500);
    }
  },
  async scheduled(_, env) {
    const t = maintenant(), vieux = jour(Date.now() - INACTIF_JOURS * JOUR * 1000);
    await env.DB.batch([
      env.DB.prepare("DELETE FROM essais WHERE fin < ?").bind(t),
      env.DB.prepare("DELETE FROM comptes WHERE vu_le < ? AND role <> 'admin'").bind(vieux),
      env.DB.prepare("DELETE FROM sessions WHERE fin < ? OR compte NOT IN (SELECT id FROM comptes)").bind(t),
      env.DB.prepare("DELETE FROM coffres WHERE compte NOT IN (SELECT id FROM comptes)"),
      env.DB.prepare("DELETE FROM morceaux WHERE compte NOT IN (SELECT compte FROM coffres)")]);
  },
};
