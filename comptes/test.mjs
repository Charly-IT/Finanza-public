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
assert.ok(!/hash|"sel"|jeton|reinit/.test(JSON.stringify(r.d))); const id = r.d.comptes[0].id;
assert.equal((await q("GET", `/admin/api/comptes?q=${encodeURIComponent("' OR 1=1 --")}&tri=x;drop`, null, { c })).d.trouves, 0);
assert.equal((await q("GET", "/admin/api/comptes?q=patron", null, { c })).d.trouves, 0);
assert.equal((await q("POST", "/admin/api/compte", { id, action: "suspendre" }, { o: "https://ailleurs.example", c })).s, 403);
// mot de passe oublié : seulement pour un compte avec e-mail
assert.equal((await q("POST", "/admin/api/compte", { id, action: "code" }, { c })).s, 409);
await q("POST", "/v1/moi", { email: "lea@example.org" }, { j });
const code = (await q("POST", "/admin/api/compte", { id, action: "code" }, { c })).d.code, N = { pseudo: A.pseudo, cle: cle() };
assert.equal((await q("POST", "/v1/nouveau-mot-de-passe", { ...N, code: "0000" })).s, 401);
r = await q("POST", "/v1/nouveau-mot-de-passe", { ...N, code: code.toLowerCase() }); assert.equal(r.s, 200);
assert.equal((await q("GET", "/v1/moi", null, { j })).s, 401); assert.equal((await q("POST", "/v1/connexion", A)).s, 401);
assert.equal((await q("POST", "/v1/nouveau-mot-de-passe", { ...N, code })).s, 401);
// suspendre, réactiver, supprimer
await q("POST", "/admin/api/compte", { id, action: "suspendre" }, { c }); assert.equal((await q("GET", "/v1/moi", null, { j: r.d.jeton })).s, 401); assert.equal((await q("POST", "/v1/connexion", N)).s, 403);
await q("POST", "/admin/api/compte", { id, action: "reactiver" }, { c }); const j3 = (await q("POST", "/v1/connexion", N)).d.jeton;
assert.equal((await q("DELETE", "/v1/moi", null, { j: j3 })).s, 200); assert.equal((await q("POST", "/v1/connexion", N)).s, 401);
assert.equal((await q("GET", `/admin/api/comptes?q=${suf}`, null, { c })).d.trouves, 0);
// mot de passe admin : l'ancien est exigé, les autres sessions tombent
const patron = deux.findIndex((x) => x.s === 201) ? null : P;
if (patron) {
  const K = cle();
  assert.equal((await q("POST", "/admin/api/mot-de-passe", { ancienne: P.cle, cle: K })).s, 401);
  assert.equal((await q("POST", "/admin/api/mot-de-passe", { ancienne: cle(), cle: K }, { c })).s, 403);
  assert.equal((await q("POST", "/admin/api/mot-de-passe", { ancienne: P.cle, cle: K }, { c, o: "https://ailleurs.example" })).s, 403);
  r = await q("POST", "/admin/api/mot-de-passe", { ancienne: P.cle, cle: K }, { c }); assert.equal(r.s, 200);
  assert.equal((await q("GET", "/admin/api/comptes", null, { c })).s, 401); assert.equal((await q("GET", "/admin/api/comptes", null, { c: r.c })).d.moi, "patron");
  assert.equal((await q("POST", "/admin/api/connexion", P)).s, 401); assert.equal((await q("POST", "/admin/api/connexion", { ...P, cle: K })).s, 200);
  await q("POST", "/admin/api/deconnexion", {}, { c: r.c }); assert.equal((await q("GET", "/admin/api/comptes", null, { c: r.c })).s, 401);
}
await q("POST", "/admin/api/deconnexion", {}, { c }); assert.equal((await q("GET", "/admin/api/comptes", null, { c })).s, 401);
assert.equal((await fetch(`${B}/__scheduled?cron=*`)).status, 200);
for (const p of ["/admin", "/confidentialite"]) { const x = await fetch(B + p); assert.equal(x.status, 200); assert.match(x.headers.get("content-security-policy"), /frame-ancestors 'none'/); assert.ok(!(await x.text()).includes("__NONCE__")); }
console.log("Serveur de comptes : tout est bon.");
