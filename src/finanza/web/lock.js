"use strict";
/* Verrou de Finanza : écran de code (6 chiffres), Face ID / Windows Hello (passkey), reverrouillage après 15 min
   d'inactivité, et bouton œil qui masque les montants. Préfixe lk / LK_. Chargé avant app.js. */

const LK = { open: false, st: null, last: Date.now(), wait: [], busy: false };
const lkOpen = () => LK.open;

/* --- base64url <-> octets (WebAuthn) --- */
const lkBuf = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0)).buffer;
const lkB64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const lkNat = () => !!(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.fzNative);   // app iPhone Finanza
const lkNatCall = (m) => window.webkit.messageHandlers.fzNative.postMessage(m);
const lkPkOk = () => !lkNat() && !!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext);
const lkDevId = () => { try { return localStorage.getItem("fzDevId") || ""; } catch { return ""; } };

/* Nouvelle passkey (Face ID, Windows Hello) : la réponse de l'appareil, prête à envoyer au serveur. */
async function lkCreate(o) {
  let c;
  try {
    c = await navigator.credentials.create({ publicKey: { ...o, challenge: lkBuf(o.challenge), user: { ...o.user, id: lkBuf(o.user.id) },
      excludeCredentials: (o.excludeCredentials || []).map((x) => ({ ...x, id: lkBuf(x.id) })) } });
  } catch { throw new Error("Vérification annulée."); }
  return { id: c.id, clientDataJSON: lkB64(c.response.clientDataJSON), attestationObject: lkB64(c.response.attestationObject) };
}

/* Face ID ou Windows Hello sur cet appareil : la clé de l'app iPhone, ou la passkey du navigateur */
const lkBio = () => { const st = LK.st || {}; return lkNat() ? { can: true, on: st.devices > 0 && !!lkDevId() } : { can: !!st.passkey_ok, on: st.passkeys > 0 }; };
async function lkAdd() {
  if (!lkNat()) {
    await send("/sec/passkey", "POST", await lkCreate(await send("/sec/passkey/options", "POST")));
    if (LK.st) LK.st.passkeys = (LK.st.passkeys || 0) + 1;
    return;
  }
  let r;
  try { r = await lkNatCall({ action: "register" }); } catch { throw new Error("Vérification annulée."); }
  const k = await send("/sec/device", "POST", { pub: r.pub, name: "iPhone" });
  try { localStorage.setItem("fzDevId", k.id); } catch { /* rien */ }
  if (LK.st) LK.st.devices = (LK.st.devices || 0) + 1;
}

async function lkReq(path, body) {
  const r = await fetch(`/api${path}`, { method: body === undefined ? "GET" : "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "Erreur inattendue.");
  return j;
}

async function lkBoot() {
  lkFrom();
  try { LK.st = await lkReq("/auth/status"); } catch { LK.st = null; }
  lkWireTop();
  if (!LK.st || !LK.st.enabled || LK.st.state === "ok") { LK.open = true; lkIdleStart(); return; }
  return lkShow();
}

/* Affiche l'écran de verrouillage ; la promesse se résout au déverrouillage. */
function lkShow() {
  if (LK.open) LK.autoTried = false;
  if (!LK.open && document.getElementById("lock")) return new Promise((res) => LK.wait.push(res));
  if (LK.open) {
    LK.open = false;
    if (typeof apiClear === "function") apiClear();                  // aucune donnée ne reste sur l'appareil verrouillé
    const app = document.getElementById("app");
    if (app) app.innerHTML = "";
    if (typeof shShut === "function") shShut();                      // ni fenêtre ouverte par-dessus
  }
  document.body.classList.add("lk-on");
  let el = document.getElementById("lock");
  if (!el) { el = document.createElement("div"); el.id = "lock"; el.className = "lk"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", "Finanza verrouillée"); document.body.appendChild(el); }
  lkDraw();
  return new Promise((res) => LK.wait.push(res));
}

async function lkDraw() {
  const el = document.getElementById("lock");
  try { LK.st = await lkReq("/auth/status"); } catch { /* garde l'état connu */ }
  const st = LK.st || {};
  if (st.state === "ok") return lkDone(false);
  if (LK.lost) return lkLostDraw();
  const setup = st.state === "setup" || !!LK.token, ask = LK.token ? "Choisis un nouveau code" : "Crée ton code";
  const nat = !setup && lkNat() && st.devices > 0 && !!lkDevId();
  const pk = nat || (!setup && st.passkey_ok && st.passkeys > 0 && lkPkOk());
  const unlockBio = () => (nat ? lkDevice() : lkPasskey());
  const head = `<div class="lk-brand"><span class="mark">${shIcon("mark")}</span>Finanza</div>`;
  if (setup && !st.local) {
    el.innerHTML = `<div class="lk-box">${head}<div class="lk-ic">${shIcon("lock")}</div>
      <h1>Verrou à créer sur le PC</h1><p class="muted">Ouvre Finanza sur le PC pour créer ton code</p></div>`;
    return;
  }
  el.innerHTML = `<div class="lk-box">${head}
    <div class="lk-ic">${shIcon("lock")}</div>
    <h1 id="lk_t">${setup ? ask : "Entre ton code"}</h1>
    <div class="lk-dots" id="lk_dots" aria-live="polite">${"<i></i>".repeat(6)}</div>
    <p class="lk-msg" id="lk_msg" role="alert"></p>
    <div class="lk-pad" id="lk_pad">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `<button type="button" data-k="${n}">${n}</button>`).join("")}
      ${pk ? `<button type="button" class="lk-pk" id="lk_pk" aria-label="${/iPhone|iPad/.test(navigator.userAgent) ? "Face ID" : "Windows Hello"}" title="${/iPhone|iPad/.test(navigator.userAgent) ? "Face ID" : "Windows Hello"}">${shIcon("scan")}</button>` : "<span></span>"}
      <button type="button" data-k="0">0</button><button type="button" data-k="del" aria-label="Effacer">⌫</button></div>
    ${LK.token ? `<button type="button" class="lk-link" id="lk_lost">Revenir au code</button>` : setup ? "" : `<button type="button" class="lk-link" id="lk_lost">Code oublié ?</button>`}
  </div>`;
  let code = "", first = null;
  const dots = () => el.querySelectorAll("#lk_dots i").forEach((d, i) => d.classList.toggle("on", i < code.length));
  const msg = (t, bad = true) => { const m = el.querySelector("#lk_msg"); m.textContent = t; m.classList.toggle("bad", bad); };
  const shake = () => { const d = el.querySelector("#lk_dots"); d.classList.remove("shake"); void d.offsetWidth; d.classList.add("shake"); };
  const submit = async () => {
    if (LK.busy) return;
    if (setup && first === null) { first = code; code = ""; dots(); el.querySelector("#lk_t").textContent = "Confirme ton code"; msg("", false); return; }
    if (setup && code !== first) { first = null; code = ""; dots(); shake(); el.querySelector("#lk_t").textContent = ask; msg("Les deux codes ne correspondent pas."); return; }
    LK.busy = true;
    try { await lkReq(setup ? "/auth/setup" : "/auth/pin", { pin: code, token: LK.token }); LK.token = null; lkDone(true); }
    catch (e) { code = ""; dots(); shake(); msg(e.message); if (setup) { first = null; el.querySelector("#lk_t").textContent = ask; } }
    finally { LK.busy = false; }
  };
  const key = (k) => {
    if (LK.busy) return;
    if (k === "del") code = code.slice(0, -1);
    else if (code.length < 6) code += k;
    dots();
    if (code.length === 6) setTimeout(submit, 120);
  };
  el.querySelector("#lk_pad").addEventListener("click", (e) => { const b = e.target.closest("[data-k]"); if (b) key(b.dataset.k); });
  el.onkeydown = null;
  document.onkeydown = (e) => {
    if (LK.open) return;
    if (/^[0-9]$/.test(e.key)) { e.preventDefault(); key(e.key); }
    else if (e.key === "Backspace") { e.preventDefault(); key("del"); }
  };
  el.querySelector("#lk_lost")?.addEventListener("click", () => { LK.lost = !LK.token; LK.token = null; lkDraw(); });
  if (pk) ["#lk_pk"].forEach((s) => el.querySelector(s)?.addEventListener("click", () => unlockBio().catch((e) => msg(e.message))));
  // Pas de Face ID automatique : tu choisis entre le code et le bouton Face ID / Windows Hello.
}

/* --- Code oublié : sur le PC, Windows Hello confirme l'identité, puis un nouveau code remplace l'ancien ; rien n'est effacé.
   Windows Hello demande une adresse avec un nom : la page passe par localhost le temps de la vérification, puis revient
   avec un jeton à usage unique, valable quelques minutes. --- */
function lkFrom() {
  const [, k, v] = /^#(code-oublie|nouveau-code)=([\w-]+)$/.exec(location.hash) || [];
  if (!k) return;
  if (k === "nouveau-code") { LK.token = v; history.replaceState(null, "", "#/"); }
  else { LK.lost = LK.back = true; shSetTheme(v); }
}
function lkLostDraw(err) {
  const el = document.getElementById("lock"), pc = LK.st && LK.st.local;
  document.onkeydown = null;
  el.innerHTML = `<div class="lk-box"><div class="lk-brand"><span class="mark">${shIcon("mark")}</span>Finanza</div>
    <div class="lk-ic">${shIcon("lock")}</div><h1>Code oublié ?</h1>
    <p class="muted">${pc ? "Windows Hello vérifie que c'est bien toi, puis tu choisis un nouveau code. Tes données ne changent pas."
      : "Ouvre Finanza sur ton PC et touche « Code oublié ? » : tu y choisiras un nouveau code."}</p>
    <p class="lk-msg bad" id="lk_msg" role="alert">${esc(err || "")}</p>
    ${pc ? `<button type="button" class="btn" id="lk_go">${err ? "Réessayer" : "Continuer"}</button>` : ""}
    <button type="button" class="lk-link" id="lk_back">Revenir au code</button></div>`;
  const home = (hash = "") => location.replace(`${location.protocol}//127.0.0.1:${location.port}/${hash}`);
  el.querySelector("#lk_back").addEventListener("click", () => { LK.lost = false; if (LK.back) home(); else lkDraw(); });
  const go = async () => {
    const b = el.querySelector("#lk_go");
    b.disabled = true;
    try {
      if (!window.PublicKeyCredential || !(await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable()))
        throw new Error("Windows Hello n'est pas activé sur ce PC. Dans Windows, ouvre Paramètres › Comptes › Options de connexion, crée un code PIN, puis réessaie.");
      if (!LK.st.passkey_ok) { location.assign(`${location.protocol}//localhost:${location.port}/#code-oublie=${shTheme()}`); return; }
      const { token } = await lkReq("/auth/forgot", await lkCreate(await lkReq("/auth/forgot/options", {})));
      if (LK.back) return home(`#nouveau-code=${token}`);
      LK.lost = false; LK.token = token; lkDraw();
    } catch (e) { if (el.isConnected) lkLostDraw(e.message); }
  };
  if (pc) { el.querySelector("#lk_go").addEventListener("click", go); if (LK.back && !err) go(); }
}

async function lkPasskey() {
  const o = await lkReq("/auth/passkey/options", {});
  const pub = { ...o, challenge: lkBuf(o.challenge), allowCredentials: o.allowCredentials.map((c) => ({ ...c, id: lkBuf(c.id) })) };
  let c;
  try { c = await navigator.credentials.get({ publicKey: pub }); }
  catch { throw new Error("Face ID / Windows Hello annulé : utilise ton code."); }
  await lkReq("/auth/passkey", { id: c.id, clientDataJSON: lkB64(c.response.clientDataJSON),
    authenticatorData: lkB64(c.response.authenticatorData), signature: lkB64(c.response.signature) });
  lkDone(true);
}

/* App iPhone : vrai Face ID (clé du Secure Enclave), sans fenêtre « clé d'accès ». */
async function lkDevice() {
  const o = await lkReq("/auth/device/options", {});
  let r;
  try { r = await lkNatCall({ action: "sign", challenge: o.challenge }); }
  catch { throw new Error("Face ID annulé : utilise ton code."); }
  try { await lkReq("/auth/device", { id: lkDevId(), challenge: o.challenge, signature: r.signature }); }
  catch (e) { if (/inconnu/.test(e.message)) try { localStorage.removeItem("fzDevId"); } catch { /* rien */ } throw e; }
  lkDone(true);
}

function lkDone(rendered) {
  LK.open = true; LK.last = Date.now();
  document.body.classList.remove("lk-on");
  const lk = document.getElementById("lock");
  if (lk) {   // l'écran de verrouillage s'efface en douceur pendant que l'app apparaît
    lk.id = ""; lk.classList.add("lk-out");
    setTimeout(() => lk.remove(), 520);
  }
  document.onkeydown = null;
  lkIdleStart();
  lkWireTop();
  const w = LK.wait.splice(0);
  if (w.length) w.forEach((f) => f());
  else if (rendered && typeof render === "function") render();
  if (typeof shRefresh === "function") shRefresh();
}

/* Verrouiller tout de suite (bouton cadenas, ou 15 min sans toucher l'appli). */
async function lkLockNow() {
  if (!LK.open) return;
  try { await lkReq("/auth/lock", {}); } catch { /* le serveur verrouillera de lui-même */ }
  lkShow().then(() => typeof render === "function" && render());
}

function lkIdleStart() {
  if (LK.timer || !(LK.st && LK.st.enabled)) return;
  const touch = () => { LK.last = Date.now(); };
  ["pointerdown", "keydown", "wheel", "touchstart", "scroll"].forEach((ev) => window.addEventListener(ev, touch, { passive: true, capture: true }));
  const check = () => { if (LK.open && Date.now() - LK.last > (LK.st.idle_s || 900) * 1000) lkLockNow(); };
  LK.timer = setInterval(check, 15000);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") check(); });
}

/* --- bandeau : cadenas et œil --- */
function lkWireTop() {
  const lb = document.getElementById("sh-lock");
  if (lb) { lb.hidden = !(LK.st && LK.st.enabled); if (!lb.dataset.w) { lb.dataset.w = "1"; lb.addEventListener("click", lkLockNow); } }
  const eb = document.getElementById("sh-eye");
  if (eb && !eb.dataset.w) { eb.dataset.w = "1"; eb.addEventListener("click", () => lkHide(!document.body.classList.contains("fz-hide"))); }
  let on = false;
  try { on = localStorage.getItem("fzHide") === "1"; } catch { /* rien */ }
  lkHide(on, true);
}

/* --- Masquer les montants (comme Finary) : chaque somme d'argent devient « •••• € », dans le même texte, à la même place.
   Les pourcentages, dates, quantités et libellés restent visibles ; les graduations des graphiques en euros/dollars aussi
   sont masquées, mais pas les dates. Le nombre de points est fixe : la longueur ne trahit pas l'ordre de grandeur. --- */
const LK_DOTS = "••••";
const LK_CUR = "€|\\$US|\\$CA|\\$|£GB|£|CHF|HK\\$|SEK|DKK|NOK|¥|kr|zł|Kč|MAD|F\\s?CFA";
const LK_AMT = new RegExp(`([+\\-−]\\s?)?\\d{1,3}(?:[\\s\\u00a0\\u202f]\\d{3})*(?:[.,]\\d+)?\\s?(?:k|M|Md)?\\s?(${LK_CUR})(?![A-Za-z])|(${LK_CUR})\\s?([+\\-−]?)\\d[\\d\\s\\u00a0\\u202f]*(?:[.,]\\d+)?`, "g");
const LK_NUM = /^\s*[+\-−]?\d[\d\s  ]*(?:[.,]\d+)?\s*(?:k|M|Md)?\s*$/;
const LK_CUR_START = new RegExp(`^\\s*(?:[.,]\\d+\\s*)?(?:k|M|Md)?\\s*(${LK_CUR})`);
const LK_WHOLE = ".big:not(.av-badge), .hm-total, .cr-price";
const lkMaskStr = (m) => {
  const g = m.match(/^([+\-−])/) || m.match(/^(?:€|\$|£)\s?([+\-−])/);
  const cur = (m.match(new RegExp(`(${LK_CUR})`)) || [""])[0];
  const sign = g ? `${g[1]} ` : "";
  return m.trim().startsWith(cur) && cur ? `${cur} ${sign}${LK_DOTS}` : `${sign}${LK_DOTS} ${cur}`.trim();
};
let LK_OBS = null, LK_BUSY = false;
/* Données de marché (cours, capitalisations, actualité) : publiques, jamais masquées. Seul ton argent l'est. */
const LK_PUB_ROUTES = ["macro", "list", "watch", "lire", "cmarche", "avis"];
function lkPub(el) { const z = el.closest("[data-pub], [data-priv]"); return !!z && z.hasAttribute("data-pub"); }
function lkSkip(el) { return !el || !!el.closest(".amt, [data-fzm], script, style, textarea, input, select, #lock") || lkPub(el); }
function lkRoute(name) {
  const app = document.getElementById("app");
  if (app) app.toggleAttribute("data-pub", LK_PUB_ROUTES.includes(name));
}
function lkWrap(root) {
  if (LK_BUSY) return;
  LK_BUSY = true;
  try {
    // 1. Gros montants composés de plusieurs morceaux (« 1 900 » + « ,00 € ») et quantités détenues : masqués en bloc.
    const whole = [...root.querySelectorAll(`${LK_WHOLE}, .fz-q`)];
    if (root.matches && root.matches(`${LK_WHOLE}, .fz-q`)) whole.push(root);
    whole.forEach((el) => {
      if (el.closest("#lock") || lkPub(el) || el.dataset.fzmT === el.textContent) return;
      const t = el.textContent;
      if (el.classList.contains("fz-q")) {
        if (!/\d/.test(t)) return;
        el.dataset.fzm = el.innerHTML; el.textContent = LK_DOTS; el.dataset.fzmT = el.textContent;
        return;
      }
      const cur = (t.match(new RegExp(`(${LK_CUR})`)) || [""])[0];
      if (!cur || !/\d/.test(t)) return;
      el.dataset.fzm = el.innerHTML;
      const sign = (t.trim().match(/^([+\-−])/) || [""])[0];
      el.textContent = `${sign ? sign + "\u202f" : ""}${LK_DOTS} ${cur}`;
      el.dataset.fzmT = el.textContent;
    });
    // 2. Graduations des graphiques (chiffres seuls) : « 5,2 k » → « ••• » ; les dates restent.
    const texts = [...root.querySelectorAll("svg text")];
    if (root.matches && root.matches("svg text")) texts.push(root);
    texts.forEach((t) => {
      if (t.dataset.fzv !== undefined && t.textContent.includes(LK_DOTS.slice(1))) return;
      if (t.closest("#lock") || lkPub(t)) return;
      LK_AMT.lastIndex = 0;
      if (LK_AMT.test(t.textContent)) {          // somme avec sa devise (centre d'un anneau, étiquette) : masquée aussi
        t.dataset.fzv = t.textContent; LK_AMT.lastIndex = 0;
        t.textContent = t.textContent.replace(LK_AMT, (m) => lkMaskStr(m));
        return;
      }
      if (!LK_NUM.test(t.textContent) || t.closest(".gauge-wrap, .donut-wrap, .ring")) return;
      t.dataset.fzv = t.textContent; t.textContent = LK_DOTS.slice(1);
    });
    // 2 bis. Bulles natives des graphiques (<title> dans le SVG, affichées au survol) : les sommes y sont masquées aussi.
    const titles = [...root.querySelectorAll("svg title")];
    if (root.matches && root.matches("svg title")) titles.push(root);
    titles.forEach((t) => {
      if (t.dataset.fzv !== undefined || lkPub(t)) return;
      LK_AMT.lastIndex = 0;
      if (!LK_AMT.test(t.textContent)) return;
      t.dataset.fzv = t.textContent;
      LK_AMT.lastIndex = 0;
      t.textContent = t.textContent.replace(LK_AMT, (m) => lkMaskStr(m));
    });
    // 3. Sommes dans le texte, et nombres seuls suivis de leur devise dans l'élément voisin.
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => {
        const p = n.parentElement;
        if (!p || lkSkip(p) || p.closest("svg")) return NodeFilter.FILTER_REJECT;
        LK_AMT.lastIndex = 0;
        if (LK_AMT.test(n.nodeValue)) return NodeFilter.FILTER_ACCEPT;
        if (LK_NUM.test(n.nodeValue)) {
          const nx = n.nextSibling && n.nextSibling.nodeType === 1 ? n.nextSibling : (!n.nextSibling ? p.nextElementSibling : null);
          if (nx && LK_CUR_START.test(nx.textContent)) return NodeFilter.FILTER_ACCEPT;
        }
        return NodeFilter.FILTER_REJECT;
      } });
    const nodes = [];
    while (w.nextNode()) nodes.push(w.currentNode);
    nodes.forEach((n) => {
      const s = n.nodeValue, frag = document.createDocumentFragment();
      const span = (orig, masked) => { const sp = document.createElement("span"); sp.className = "amt"; sp.dataset.v = orig; sp.textContent = masked; return sp; };
      LK_AMT.lastIndex = 0;
      if (!LK_AMT.test(s)) { n.parentNode.replaceChild(span(s, s.replace(/\S[\s\S]*\S|\S/, (x) => (/^[+\-−]/.test(x) ? x[0] + " " : "") + LK_DOTS)), n); return; }
      let i = 0;
      LK_AMT.lastIndex = 0;
      for (const m of s.matchAll(LK_AMT)) {
        if (m.index > i) frag.appendChild(document.createTextNode(s.slice(i, m.index)));
        frag.appendChild(span(m[0], lkMaskStr(m[0])));
        i = m.index + m[0].length;
      }
      if (i < s.length) frag.appendChild(document.createTextNode(s.slice(i)));
      n.parentNode.replaceChild(frag, n);
    });
  } finally { LK_BUSY = false; }
}
function lkUnwrap() {
  document.querySelectorAll("[data-fzm]").forEach((el) => { el.innerHTML = el.dataset.fzm; delete el.dataset.fzm; delete el.dataset.fzmT; });
  document.querySelectorAll("svg text[data-fzv], svg title[data-fzv]").forEach((t) => { t.textContent = t.dataset.fzv; delete t.dataset.fzv; });
  document.querySelectorAll(".amt[data-v]").forEach((sp) => sp.replaceWith(document.createTextNode(sp.dataset.v)));
}
function lkHide(on, quiet) {
  document.body.classList.toggle("fz-hide", on);
  try { localStorage.setItem("fzHide", on ? "1" : "0"); } catch { /* rien */ }
  const eb = document.getElementById("sh-eye");
  if (eb) { eb.innerHTML = shIcon(on ? "eyeoff" : "eye"); eb.setAttribute("aria-pressed", String(on)); eb.title = on ? "Afficher les montants" : "Masquer les montants"; eb.setAttribute("aria-label", eb.title); }
  if (on) {
    lkWrap(document.body);
    if (!LK_OBS) {
      // Appelé avant l'affichage de l'image suivante (microtâche) : une nouvelle page n'apparaît jamais en clair.
      LK_OBS = new MutationObserver((recs) => {
        if (LK_BUSY) return;
        const roots = new Set();
        recs.forEach((r) => {
          const el = r.target.nodeType === 1 ? r.target : r.target.parentElement;
          if (el && el.isConnected) roots.add(el.closest(`${LK_WHOLE}, .fz-q`) || el.closest("svg") || el);
        });
        const list = [...roots].filter((el) => ![...roots].some((o) => o !== el && o.contains(el)));
        list.forEach((el) => lkWrap(el));
      });
      LK_OBS.observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  } else {
    if (LK_OBS) { LK_OBS.disconnect(); LK_OBS = null; }
    lkUnwrap();
  }
  if (!quiet) toast(on ? "Montants masqués." : "Montants visibles.");
}
