// Cherche les textes de l'interface qui resteraient en français dans une autre langue. Appelé par test_langues.py :
//   node textes.mjs <dossier web> <fichier json des textes du serveur>
//     toutes les chaînes du code sont passées dans tr() ; ce qui ressort inchangé, en entier ou en partie, est écrit en JSON,
//     ainsi que les mots seuls de l'interface (« Nouveau ») qu'aucune langue ne connaît ;
//   node textes.mjs <dossier web> <fichier json de phrases> tr
//     la traduction de chaque phrase, par langue.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const [WEB, FICHIER, MODE] = process.argv.slice(2);
const read = (f) => fs.readFileSync(path.join(WEB, f), "utf8");
const FR = /(^|[^\p{L}])(le|la|les|l'|des|du|de|une|un|et|tes|ton|ta|sur|pour|dans|avec|jours?|mois|est|sont|ne|pas|depuis|par|au|aux|ce|cette|qui|que|chaque|comptes?|tout|toute|reste|aucune?|ajouter|importer|nouvelles?|opérations?|solde|sans|en|ou|ajout|changement|avant|après|adresse|suivie?s?|publics|montants?|choisie?s?|essais?|invalides?|introuvables?|fois|habitude)(?=$|[^\p{L}])|[éèêàçùûôîœ]/iu;
const TROU = "\u0001";

/* Chaînes d'un fichier JavaScript : "…", '…' et `…` (chaque ${…} devient un trou) */
function strings(src) {
  const out = [];
  let i = 0, prev = "";
  const quoted = (q) => {
    let s = "";
    for (i++; i < src.length && src[i] !== q; i++) {
      if (src[i] !== "\\") { s += src[i]; continue; }
      if (src[++i] === "u") { s += String.fromCharCode(parseInt(src.slice(i + 1, i + 5), 16)); i += 4; } else s += src[i] === "n" ? "\n" : src[i];
    }
    i++;
    return s;
  };
  const template = () => {
    let s = "";
    for (i++; i < src.length && src[i] !== "`";) {
      if (src[i] === "\\") { s += src[i + 1]; i += 2; } else if (src[i] === "$" && src[i + 1] === "{") { i += 2; code("}"); i++; s += TROU; } else s += src[i++];
    }
    i++;
    out.push([s, true]);
  };
  function code(end) {
    for (let d = 0; i < src.length;) {
      const c = src[i];
      if (end && c === end && d === 0) return;
      if (c === "{") d++;
      if (c === "}") d--;
      if (c === "/" && src[i + 1] === "/") { while (i < src.length && src[i] !== "\n") i++; continue; }
      if (c === "/" && src[i + 1] === "*") { i = src.indexOf("*/", i) + 2; continue; }
      if (c === '"' || c === "'") { out.push([quoted(c), false]); prev = "x"; continue; }
      if (c === "`") { template(); prev = "x"; continue; }
      if (c === "/" && /[(,=:[!&|?{};\n>]|^$/.test(prev)) {                 // expression régulière
        for (let cl = false, k = ++i; k <= src.length; k++, i = k) {
          if (src[k] === "\\") k++; else if (src[k] === "[") cl = true; else if (src[k] === "]") cl = false; else if (src[k] === "/" && !cl) { i = k + 1; break; }
        }
        prev = "x";
        continue;
      }
      if (!/\s/.test(c)) prev = c;
      i++;
    }
  }
  code("");
  return out;
}

/* Textes visibles : contenu des balises, et attributs placeholder, title, aria-label */
const seen = new Map(), mots = new Map();
const NOMS = new Set(("Finanza|Finanza \u0001|Enable Banking|Production|Ollama|Tailscale|ntfy|Face ID|Windows Hello|Face ID / Windows Hello|Crypto (CoinGecko)|Euro|CW8.PA, Bitcoin EUR…|" +
  "Arbitrum|Avalanche|BNB Chain|Base|Bitcoin|Cardano|Ethereum|Gnosis|Litecoin|Optimism|Polygon|Solana|" +                       // noms propres
  "Mld|Mrd|Enter|Escape|Backspace|Tab|Error|Content-Type|X-Fz-Rev|DOMContentLoaded|IntersectionObserver|PushManager").split("|"));      // mots du code
const MOT = /^[A-ZÀÉÈÊÎÔ][\p{L}'’-]{2,}( [\p{L}'’-]+){0,4} ?[:?…]?$/u;
function add(t, f, montre) {
  const s = t.replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
  if (/^([.#][\w-]|\/)/.test(s) || !/[a-zà-ÿ]{2}/.test(s.replaceAll(TROU, ""))) return;       // sélecteur, adresse, sigle
  if (FR.test(s)) { if (!seen.has(s)) seen.set(s, f); }
  else if ((montre || (!f.endsWith(".py") && MOT.test(s))) && !mots.has(s) && !NOMS.has(s) && !/[\\/]|^tailscale |\.com$/.test(s)) mots.set(s, f);
}
function texts(s, f, always, montre) {
  if (/<|(placeholder|title|aria-label)="/.test(s)) {
    montre ||= !f.endsWith(".py");
    for (const m of s.matchAll(/(?:placeholder|title|aria-label)="([^"]*)"/g)) add(m[1], f, montre);
    if (!/</.test(s)) return;
    s.replace(/<(style|script)[\s\S]*?<\/\1>/g, "").split(/<[^>]*>?/).forEach((x) => add(x.replace(/^[^<]*=("[^"]*")?[^>]*>/, ""), f, montre));
  } else if (always || /[ éèêàçùÀÉ]/.test(s) || /^[A-ZÀÉ]/.test(s)) add(s, f, montre);
}
const LUS = JSON.parse(fs.readFileSync(FICHIER, "utf8"));
if (!MODE) {
  for (const f of fs.readdirSync(WEB).filter((x) => x.endsWith(".js") && x !== "i18n.js" && x !== "sw.js").sort())
    strings(read(f)).forEach(([s, always]) => texts(s, f, always));
  texts(read("index.html"), "index.html", true);
  for (const [f, s, montre] of LUS) texts(s, f, false, montre);       // montre : message d'erreur ou nom de pays, affiché tel quel
}

/* Chaque trou est essayé avec un nombre, un montant, un nom, une date, un pourcentage… ; un trou au bord de la phrase est souvent
   une icône ou un morceau facultatif : la phrase est aussi essayée sans lui. */
const ESSAIS = [["5", "7", "9"], ["5 €", "7 €", "9 €"], ["5 €", "7 €", "9"], ["Zzz", "Yyy", "Xxx"], ["12 déc. 2026", "14 déc. 2026", "1 janv. 2027"], ["5 %", "7 %", "9 %"],
  ["mars 2026", "5 €", "7 €"], ["5 opérations", "7", "9"]];
const BORDS = [(x) => x, (x) => x.replace(/^\u0001+ ?/, ""), (x) => x.replace(/ ?\u0001+$/, ""), (x) => x.replace(/^\u0001+ ?| ?\u0001+$/g, ""),
  (x) => x.replace(/^\u0001+ ?/, "").replace(/(\p{L}\u0001)\u0001+$/u, "$1"), (x) => x.replace(/(\p{L}\u0001)\u0001+$/u, "$1")];
const out = {}, sans = {};
const LANGUES = ["en", "es", "de", "it", "pt", "nl"];
for (const lang of LANGUES) {
  const ctx = { localStorage: { getItem: () => lang, setItem() {} }, document: { body: null, documentElement: {}, addEventListener() {}, title: "" },
    NodeFilter: { SHOW_TEXT: 4 }, MutationObserver: class { observe() {} }, Intl, Date, console, LEFT: [], FR };
  vm.createContext(ctx);
  vm.runInContext(`${read("i18n.js")}
;{ const one = tr, known = (s) => { const k = s.trim().replace(/[\\u00a0\\u202f]/g, " ").replace(/\\s+/g, " "); return k in I18N_T || k.replace(I18N_NUM, "#") in I18N_T; };   // même mot dans les deux langues
  tr = (s) => { const t = one(s); if (t === s && FR.test(s) && !known(s)) LEFT.push(s); return t; };
globalThis.inconnu = (s) => one(s) === s && !known(s); }
globalThis.go = (s) => { LEFT.length = 0; const t = tr(s); return LEFT.filter((x) => t.includes(x)); };
globalThis.one = (s) => tr(s);
globalThis.blocks = Object.keys((I18N_Y[I18N_LANG] || {}).H || {});`, ctx);
  if (MODE) { out[lang] = LUS.map(ctx.one); continue; }
  const blocks = ctx.blocks.map((k) => k.split(/<[^>]*>/).map((x) => x.trim()).join("\u0002"));
  for (const [t, f] of seen) {
    if (f === "help.js" && blocks.some((b) => b.includes(t))) continue;       // paragraphe traduit en entier, avec ses liens
    let best = null;
    for (const b of new Set(BORDS.map((f2) => f2(t)))) for (const pl of ["s", "", "es"]) {
      const u = b.replace(new RegExp(`(\\p{L})${TROU}`, "gu"), `$1${pl}`);
      for (const v of ESSAIS) { let i = 0; const left = best && !best.length ? best : ctx.go(u.replaceAll(TROU, () => v[i++ % 3])); if (!best || left.length < best.length) best = left; }
    }
    if (best.length) (out[lang] ||= []).push([f, t.replaceAll(TROU, "¤"), best]);
  }
  for (const [t, f] of mots) {
    const essais = BORDS.flatMap((g) => ESSAIS.map((v) => { let i = 0; return g(t).replaceAll(TROU, () => v[i++ % 3]); }));
    if (!(f === "help.js" && blocks.some((b) => b.includes(t))) && essais.every(ctx.inconnu)) (sans[t] ||= [f, 0])[1]++;
  }
}
for (const [t, [f, n]] of Object.entries(sans)) if (n === LANGUES.length)
  for (const lang of LANGUES) (out[lang] ||= []).push([f, t.replaceAll(TROU, "¤"), [t]]);
console.log(JSON.stringify(out));
