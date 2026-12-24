/* Essai complet du serveur de comptes, sur une base locale neuve : node test.mjs [adresse]
   Lancer avant : npx wrangler dev --local --port 8797 --test-scheduled */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
const B = process.argv[2] || "http://127.0.0.1:8797", CODE = readFileSync(new URL(".dev.vars", import.meta.url), "utf8").match(/CODE_ADMIN=(\w+)/)[1];
let n = 0;
const cle = () => randomBytes(32).toString("hex"), adresse = () => `10.0.${++n >> 8}.${n & 255}`;
async function q(m, p, o, h = {}) {
  const r = await fetch(B + p, { method: m, redirect: "manual", headers: { "CF-Connecting-IP": h.ip || adresse(), ...(o ? { "Content-Type": "application/json" } : {}), ...(h.j ? { Authorization: `Bearer ${h.j}` } : {}), ...(h.c ? { Cookie: h.c } : {}), ...(h.o === null ? {} : { Origin: h.o || B }) }, body: o ? JSON.stringify(o) : undefined });
  return { s: r.status, d: await r.json().catch(() => null), c: (r.headers.get("set-cookie") || "").split(";")[0], r };
}
async function paquet(j, v, t) {                                                    // dépose (t) ou relit le paquet d'un compte
  const r = await fetch(`${B}/v1/donnees`, { method: t === undefined ? "GET" : "PUT", headers: { "CF-Connecting-IP": adresse(), Authorization: `Bearer ${j}`, ...(v === undefined ? {} : { "X-Version": String(v) }) }, body: t });
  return { s: r.status, t: await r.text(), v: Number(r.headers.get("x-version")) };
}
const b64 = (n) => randomBytes(n).toString("base64"), env60 = () => b64(60);
const suf = randomBytes(3).toString("hex"), A = { pseudo: `Lea-${suf}`, cle: cle() }, base = { accord: "oui", langue: "fr", pays: "FR", version: "1.14.0", systeme: "Windows" };
// inscription
assert.equal((await q("POST", "/v1/inscription", { ...A, ...base, accord: "non" })).s, 400);
for (const x of [{ solde: "1200" }, { banque: "X" }, { pays: "France" }, { version: "ma banque" }, { email: "pasunmail" }, { pseudo: "a" }, { pseudo: "x<b>y" }, { cle: "motdepasse" }, { langue: 3 }]) assert.equal((await q("POST", "/v1/inscription", { ...A, ...base, ...x })).s, 400, JSON.stringify(x));
let r = await q("POST", "/v1/inscription", { ...A, ...base, email: "lea@example.org" });
assert.equal(r.s, 201); const j = r.d.jeton;
assert.deepEqual(Object.keys(r.d.compte).sort(), ["cree_le", "email", "langue", "pays", "pseudo", "systeme", "version", "vu_le"]);
assert.equal((await q("POST", "/v1/inscription", { ...A, pseudo: A.pseudo.toUpperCase(), ...base })).s, 409);
assert.equal((await q("POST", "/v1/inscription", { pseudo: "Admin", cle: cle(), ...base })).s, 409);
// connexion
assert.equal((await q("POST", "/v1/connexion", { ...A, cle: cle() })).s, 401);
assert.equal((await q("POST", "/v1/connexion", { pseudo: "personne", cle: cle() })).s, 401);
const j2 = (await q("POST", "/v1/connexion", A)).d.jeton; assert.ok(j2 && j2 !== j);
assert.equal((await q("GET", "/v1/moi", null, { j })).d.compte.email, "lea@example.org");
assert.equal((await q("GET", "/v1/moi")).s, 401);
assert.equal((await q("POST", "/v1/moi", { patrimoine: "5000" }, { j })).s, 400);
r = await q("POST", "/v1/moi", { version: "1.15.0", email: "" }, { j }); assert.equal(r.d.compte.version, "1.15.0"); assert.equal(r.d.compte.email, null);
await q("POST", "/v1/deconnexion", {}, { j: j2 }); assert.equal((await q("GET", "/v1/moi", null, { j: j2 })).s, 401);
// données du compte : un paquet fermé, jamais deux appareils l'un sur l'autre
const jd = (await q("POST", "/v1/connexion", A)).d.jeton, etat = async (x = j) => (await q("GET", "/v1/donnees/etat", null, { j: x })).d;
assert.deepEqual(await etat(), { version: 0, taille: 0, le: null, cles: null });
assert.equal((await q("GET", "/v1/donnees/etat")).s, 401); assert.equal((await paquet("0".repeat(64), 0, b64(90))).s, 401);
assert.equal((await paquet(j, 0, b64(90))).s, 409);                                 // pas encore de clé : rien ne s'enregistre
assert.equal((await paquet(j)).s, 404);
const E1 = env60(), E2 = env60();
assert.equal((await q("PUT", "/v1/donnees/cles", { action: "creer", mdp: "motdepasse", secours: E2 }, { j })).s, 400);
assert.equal((await q("PUT", "/v1/donnees/cles", { action: "creer", mdp: E1, secours: E2, cle: "x" }, { j })).s, 400);
assert.equal((await q("PUT", "/v1/donnees/cles", { action: "creer", mdp: E1, secours: E2 }, { j })).s, 200);
assert.equal((await q("PUT", "/v1/donnees/cles", { action: "creer", mdp: env60(), secours: env60() }, { j: jd })).s, 409);       // l'autre appareil n'écrase pas la clé
const p1 = b64(3000), gros = b64(3_600_000), v0 = (await etat()).version; assert.ok(v0 > 1.7e9);                                // jamais un numéro déjà servi
assert.equal((await paquet(j, v0, p1)).s, 200); assert.equal((await paquet(jd, v0, b64(300))).s, 409);
let x = await paquet(jd); assert.equal(x.t, p1); assert.equal(x.v, v0 + 1);
const course = await Promise.all([paquet(j, v0 + 1, gros), paquet(jd, v0 + 1, b64(500))]);     // deux appareils en même temps : un seul passe, entier
assert.deepEqual(course.map((c) => c.s).sort(), [200, 409]);
if (course[0].s === 409) assert.equal((await paquet(j, v0 + 2, gros)).s, 200);
x = await paquet(jd); assert.equal(x.t.length, gros.length); assert.equal(x.t, gros);                                            // relu en plusieurs morceaux, à l'identique
const ici = (await etat()).version; assert.equal(ici, x.v);
for (const [t, s] of [["court", 400], ["<script>".repeat(40), 400], [b64(4_600_000), 413]]) assert.equal((await paquet(j, ici, t)).s, s);
assert.equal((await paquet(j, "x", p1)).s, 400);
let d = await etat(); assert.deepEqual(d.cles, { mdp: E1, secours: E2 }); assert.equal(d.taille, gros.length); assert.ok(d.le > 1.7e9);
const E3 = env60(); await q("PUT", "/v1/donnees/cles", { secours: E3 }, { j }); assert.deepEqual((await etat()).cles, { mdp: E1, secours: E3 });
// mot de passe changé depuis l'app : l'ancien est exigé, la clé suit, les autres appareils sont déconnectés
const A2 = { ...A, cle: cle() }, E4 = env60();
assert.equal((await q("POST", "/v1/mot-de-passe", { ancienne: cle(), cle: A2.cle, mdp: E4 }, { j })).s, 403); assert.equal((await etat()).cles.mdp, E1);
const jn = (await q("POST", "/v1/mot-de-passe", { ancienne: A.cle, cle: A2.cle, mdp: E4 }, { j })).d.jeton;
assert.equal((await q("GET", "/v1/moi", null, { j })).s, 401); assert.equal((await q("GET", "/v1/moi", null, { j: jd })).s, 401);
assert.equal((await etat(jn)).cles.mdp, E4); assert.equal((await paquet(jn)).t, gros);
const jr = (await q("POST", "/v1/mot-de-passe", { ancienne: A2.cle, cle: A.cle }, { j: jn })).d.jeton; assert.equal((await etat(jr)).cles.mdp, E4);
// recommencer efface l'ancien paquet ; retirer ses données garde le compte
assert.equal((await q("PUT", "/v1/donnees/cles", { action: "recommencer", mdp: E1, secours: E2 }, { j: jr })).s, 200);
let e = await etat(jr); assert.equal(e.taille, 0); assert.ok(e.version > 1.7e9); assert.equal((await paquet(jr)).s, 404); assert.equal((await paquet(jr, e.version, p1)).s, 200);
assert.equal((await q("DELETE", "/v1/donnees", null, { j: jr })).s, 200); assert.equal((await etat(jr)).cles, null); assert.equal((await q("GET", "/v1/moi", null, { j: jr })).s, 200);
await q("PUT", "/v1/donnees/cles", { action: "creer", mdp: E1, secours: E2 }, { j: jr }); e = await etat(jr); assert.equal((await paquet(jr, e.version, p1)).s, 200);
assert.equal((await q("GET", "/v1/utilisateurs", null, { j: jr })).s, 403);          // la liste est réservée à l'admin
// limite d'essais
let s; for (let i = 0; i < 12; i++) s = (await q("POST", "/v1/connexion", { ...A, cle: cle() }, { ip: "9.9.9.9" })).s; assert.equal(s, 429);
// admin
for (const p of ["comptes"]) { assert.equal((await q("GET", `/admin/api/${p}`)).s, 401); assert.equal((await q("GET", `/admin/api/${p}`, null, { c: `fz_admin=${j}` })).s, 401); }
const P = { pseudo: "patron", cle: cle() };
assert.equal((await q("POST", "/admin/api/premier", { ...P, code: "faux" })).s, 401);
assert.equal((await q("POST", "/admin/api/premier", { ...P, code: CODE }, { o: "https://ailleurs.example" })).s, 403);
assert.equal((await q("POST", "/admin/api/premier", { ...P, code: CODE }, { o: null })).s, 403);
const deux = await Promise.all([q("POST", "/admin/api/premier", { ...P, code: CODE }), q("POST", "/admin/api/premier", { pseudo: "autre", cle: cle(), code: CODE })]);
assert.deepEqual(deux.map((x) => x.s).sort(), [201, 409]);                          // deux créations en même temps : une seule passe
const c = deux.find((x) => x.s === 201).c, set = deux.find((x) => x.s === 201).r.headers.get("set-cookie");
assert.match(set, /HttpOnly; SameSite=Strict/);
assert.equal((await q("POST", "/admin/api/connexion", A)).s, 401);                   // un membre n'entre pas
r = await q("GET", `/admin/api/comptes?q=${suf}`, null, { c }); assert.equal(r.d.trouves, 1);
assert.ok(!/hash|"sel"|jeton|reinit|secours|marque/.test(JSON.stringify(r.d)) && !JSON.stringify(r.d).includes(p1)); const id = r.d.comptes[0].id;
assert.deepEqual(Object.keys(r.d.donnees).sort(), ["n", "octets"]); assert.ok(r.d.donnees.n >= 1);                               // la place prise, rien d'autre
assert.equal((await q("GET", `/admin/api/comptes?q=${encodeURIComponent("' OR 1=1 --")}&tri=x;drop`, null, { c })).d.trouves, 0);
assert.equal((await q("GET", "/admin/api/comptes?q=patron", null, { c })).d.trouves, 0);
assert.equal((await q("POST", "/admin/api/compte", { id, action: "suspendre" }, { o: "https://ailleurs.example", c })).s, 403);
// mot de passe oublié : seulement pour un compte avec e-mail
assert.equal((await q("POST", "/admin/api/compte", { id, action: "code" }, { c })).s, 409);
await q("POST", "/v1/moi", { email: "lea@example.org" }, { j: jr });
const code = (await q("POST", "/admin/api/compte", { id, action: "code" }, { c })).d.code, N = { pseudo: A.pseudo, cle: cle() };
assert.equal((await q("POST", "/v1/nouveau-mot-de-passe", { ...N, code: "0000" })).s, 401);
r = await q("POST", "/v1/nouveau-mot-de-passe", { ...N, code: code.toLowerCase() }); assert.equal(r.s, 200);
assert.equal((await q("GET", "/v1/moi", null, { j: jr })).s, 401); assert.equal((await q("POST", "/v1/connexion", A)).s, 401);
assert.equal((await q("POST", "/v1/nouveau-mot-de-passe", { ...N, code })).s, 401);
// suspendre, réactiver, supprimer
await q("POST", "/admin/api/compte", { id, action: "suspendre" }, { c }); assert.equal((await q("GET", "/v1/moi", null, { j: r.d.jeton })).s, 401); assert.equal((await q("POST", "/v1/connexion", N)).s, 403);
await q("POST", "/admin/api/compte", { id, action: "reactiver" }, { c }); const j3 = (await q("POST", "/v1/connexion", N)).d.jeton;
assert.equal((await q("DELETE", "/v1/moi", null, { j: j3 })).s, 200); assert.equal((await q("POST", "/v1/connexion", N)).s, 401);
assert.equal((await q("GET", `/admin/api/comptes?q=${suf}`, null, { c })).d.trouves, 0);
// mot de passe admin : l'ancien est exigé, les autres sessions tombent
const patron = deux.findIndex((x) => x.s === 201) ? null : P;
if (patron) {
  const K = cle(), ja = (await q("POST", "/v1/connexion", P)).d;                     // l'admin se sert aussi de son compte dans l'app
  assert.equal(ja.compte.admin, true); assert.equal((await q("GET", "/admin/api/comptes", null, { c: `fz_admin=${ja.jeton}` })).s, 401);      // sans ouvrir la page admin
  r = await q("GET", "/v1/utilisateurs", null, { j: ja.jeton }); assert.equal(r.s, 200); assert.ok(!/"id"|email|hash|role/.test(JSON.stringify(r.d)));
  assert.equal((await q("DELETE", "/v1/moi", null, { j: ja.jeton })).s, 403);
  assert.equal((await q("GET", "/admin/api/enveloppe", null, { c })).d.mdp, null);
  await q("PUT", "/v1/donnees/cles", { action: "creer", mdp: E1, secours: E2 }, { j: ja.jeton }); assert.equal((await q("GET", "/admin/api/enveloppe", null, { c })).d.mdp, E1);
  assert.equal((await q("GET", "/admin/api/enveloppe")).s, 401);
  assert.equal((await q("POST", "/admin/api/mot-de-passe", { ancienne: P.cle, cle: K })).s, 401);
  assert.equal((await q("POST", "/admin/api/mot-de-passe", { ancienne: cle(), cle: K }, { c })).s, 403);
  assert.equal((await q("POST", "/admin/api/mot-de-passe", { ancienne: P.cle, cle: K }, { c, o: "https://ailleurs.example" })).s, 403);
  r = await q("POST", "/admin/api/mot-de-passe", { ancienne: P.cle, cle: K, mdp: E4 }, { c }); assert.equal(r.s, 200);
  assert.equal((await q("GET", "/v1/moi", null, { j: ja.jeton })).s, 401); assert.equal((await q("GET", "/admin/api/enveloppe", null, { c: r.c })).d.mdp, E4);
  assert.equal((await q("GET", "/admin/api/comptes", null, { c })).s, 401); assert.equal((await q("GET", "/admin/api/comptes", null, { c: r.c })).d.moi, "patron");
  assert.equal((await q("POST", "/admin/api/connexion", P)).s, 401); assert.equal((await q("POST", "/admin/api/connexion", { ...P, cle: K })).s, 200);
  await q("POST", "/admin/api/deconnexion", {}, { c: r.c }); assert.equal((await q("GET", "/admin/api/comptes", null, { c: r.c })).s, 401);
}
await q("POST", "/admin/api/deconnexion", {}, { c }); assert.equal((await q("GET", "/admin/api/comptes", null, { c })).s, 401);
assert.equal((await fetch(`${B}/__scheduled?cron=*`)).status, 200);
for (const p of ["/admin", "/confidentialite"]) { const x = await fetch(B + p); assert.equal(x.status, 200); assert.match(x.headers.get("content-security-policy"), /frame-ancestors 'none'/); assert.ok(!(await x.text()).includes("__NONCE__")); }
console.log("Serveur de comptes : tout est bon.");
