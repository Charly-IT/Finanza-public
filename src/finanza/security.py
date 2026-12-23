"""Verrou de Finanza : code PIN, passkeys (Face ID / Windows Hello) et sessions.

Rien de payant, aucune dépendance : PBKDF2 de la bibliothèque standard pour le code, et une vérification WebAuthn
écrite ici (CBOR minimal, ECDSA P-256 et RSA PKCS#1 v1.5) pour les passkeys.

- Le code n'est jamais stocké : seulement son empreinte PBKDF2-SHA256 (sel aléatoire, 300 000 itérations).
- Une session = un jeton aléatoire dans un cookie HttpOnly ; seule son empreinte SHA-256 est gardée.
- Inactivité de 15 min → la session est verrouillée ; durée maximale 30 jours.
- 5 codes faux → blocage 5 min, puis 30 min, puis 2 h.
- Le premier code ne peut être créé que depuis le PC lui-même (pas depuis Tailscale).
- Code oublié : sur le PC, Windows Hello confirme l'identité, puis un nouveau code remplace l'ancien. Rien n'est effacé.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from typing import Any, Optional

from .db import atomic

IDLE_S = 15 * 60
MAX_AGE_S = 30 * 86400
PIN_ITER = 300_000
CHALLENGE_TTL = 180
RENEW_TTL = 600                              # code oublié : temps laissé pour choisir le nouveau
LOG_MAX = 60


class AuthError(Exception):
    """Refus d'authentification (message affichable)."""


# --------------------------------------------------------------------------------------------------- utilitaires
def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64u_dec(s: str) -> bytes:
    s = s.strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sha(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


# --------------------------------------------------------------------------------------------------- CBOR minimal
def cbor_decode(data: bytes, i: int = 0) -> tuple[Any, int]:
    """Décode un élément CBOR à partir de i ; renvoie (valeur, position suivante). Suffisant pour WebAuthn."""
    ib = data[i]
    major, info = ib >> 5, ib & 0x1F
    i += 1
    if info < 24:
        val = info
    elif info == 24:
        val = data[i]; i += 1
    elif info == 25:
        val = int.from_bytes(data[i:i + 2], "big"); i += 2
    elif info == 26:
        val = int.from_bytes(data[i:i + 4], "big"); i += 4
    elif info == 27:
        val = int.from_bytes(data[i:i + 8], "big"); i += 8
    else:
        raise ValueError("CBOR : longueur indéfinie non prise en charge")
    if major == 0:
        return val, i
    if major == 1:
        return -1 - val, i
    if major == 2:
        return bytes(data[i:i + val]), i + val
    if major == 3:
        return data[i:i + val].decode("utf-8"), i + val
    if major == 4:
        out = []
        for _ in range(val):
            v, i = cbor_decode(data, i)
            out.append(v)
        return out, i
    if major == 5:
        m = {}
        for _ in range(val):
            k, i = cbor_decode(data, i)
            v, i = cbor_decode(data, i)
            m[k] = v
        return m, i
    if major == 6:
        return cbor_decode(data, i)
    if major == 7:
        return {20: False, 21: True, 22: None}.get(info, None), i
    raise ValueError("CBOR invalide")


# --------------------------------------------------------------------------------------------------- ECDSA P-256
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _inv(x: int, m: int) -> int:
    return pow(x, -1, m)


def _jdouble(p):
    x, y, z = p
    if not y:
        return (0, 1, 0)
    ysq = y * y % _P
    s = 4 * x * ysq % _P
    m = (3 * x * x + _A * pow(z, 4, _P)) % _P
    nx = (m * m - 2 * s) % _P
    ny = (m * (s - nx) - 8 * ysq * ysq) % _P
    nz = 2 * y * z % _P
    return (nx, ny, nz)


def _jadd(p, q):
    if not p[2]:
        return q
    if not q[2]:
        return p
    x1, y1, z1 = p
    x2, y2, z2 = q
    z1z1, z2z2 = z1 * z1 % _P, z2 * z2 % _P
    u1, u2 = x1 * z2z2 % _P, x2 * z1z1 % _P
    s1, s2 = y1 * z2 * z2z2 % _P, y2 * z1 * z1z1 % _P
    if u1 == u2:
        return _jdouble(p) if s1 == s2 else (0, 1, 0)
    h, r = (u2 - u1) % _P, (s2 - s1) % _P
    h2 = h * h % _P
    h3 = h * h2 % _P
    u1h2 = u1 * h2 % _P
    nx = (r * r - h3 - 2 * u1h2) % _P
    ny = (r * (u1h2 - nx) - s1 * h3) % _P
    nz = h * z1 * z2 % _P
    return (nx, ny, nz)


def _jmul(p, k: int):
    r = (0, 1, 0)
    q = (p[0], p[1], 1)
    while k:
        if k & 1:
            r = _jadd(r, q)
        q = _jdouble(q)
        k >>= 1
    return r


def _affine(p):
    if not p[2]:
        return None
    zi = _inv(p[2], _P)
    return (p[0] * zi * zi % _P, p[1] * zi * zi * zi % _P)


def _on_curve(x: int, y: int) -> bool:
    return 0 <= x < _P and 0 <= y < _P and (y * y - (x * x * x + _A * x + _B)) % _P == 0


def der_sig(sig: bytes) -> tuple[int, int]:
    """Signature ECDSA encodée DER → (r, s)."""
    if len(sig) < 8 or sig[0] != 0x30:
        raise ValueError("signature DER invalide")
    i = 2 if sig[1] < 0x80 else 2 + (sig[1] & 0x7F)
    out = []
    for _ in range(2):
        if sig[i] != 0x02:
            raise ValueError("signature DER invalide")
        ln = sig[i + 1]
        out.append(int.from_bytes(sig[i + 2:i + 2 + ln], "big"))
        i += 2 + ln
    return out[0], out[1]


def es256_verify(x: int, y: int, msg: bytes, sig: bytes) -> bool:
    try:
        r, s = der_sig(sig)
    except (ValueError, IndexError):
        return False
    if not (1 <= r < _N and 1 <= s < _N) or not _on_curve(x, y):
        return False
    e = int.from_bytes(_sha(msg), "big")
    w = _inv(s, _N)
    pt = _affine(_jadd(_jmul(_G, e * w % _N), _jmul((x, y), r * w % _N)))
    return pt is not None and pt[0] % _N == r


# --------------------------------------------------------------------------------------------------- RSA
_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def rs256_verify(n: int, e: int, msg: bytes, sig: bytes) -> bool:
    k = (n.bit_length() + 7) // 8
    if len(sig) != k or n.bit_length() < 2048:
        return False
    em = pow(int.from_bytes(sig, "big"), e, n).to_bytes(k, "big")
    expected = b"\x00\x01" + b"\xff" * (k - len(_SHA256_PREFIX) - 32 - 3) + b"\x00" + _SHA256_PREFIX + _sha(msg)
    return hmac.compare_digest(em, expected)


def cose_key(cose: dict) -> dict:
    """Clé publique COSE → dict stockable."""
    kty, alg = cose.get(1), cose.get(3)
    if kty == 2 and alg == -7 and cose.get(-1) == 1:
        x, y = int.from_bytes(cose[-2], "big"), int.from_bytes(cose[-3], "big")
        if not _on_curve(x, y):
            raise AuthError("Clé de la passkey invalide.")
        return {"alg": -7, "x": hex(x), "y": hex(y)}
    if kty == 3 and alg == -257:
        return {"alg": -257, "n": hex(int.from_bytes(cose[-1], "big")), "e": hex(int.from_bytes(cose[-2], "big"))}
    raise AuthError("Type de passkey non pris en charge sur cet appareil.")


def verify_sig(key: dict, msg: bytes, sig: bytes) -> bool:
    if key.get("alg") == -7:
        return es256_verify(int(key["x"], 16), int(key["y"], 16), msg, sig)
    if key.get("alg") == -257:
        return rs256_verify(int(key["n"], 16), int(key["e"], 16), msg, sig)
    return False


def parse_auth_data(ad: bytes) -> dict:
    if len(ad) < 37:
        raise AuthError("Réponse de la passkey invalide.")
    flags = ad[32]
    out = {"rp_hash": ad[:32], "up": bool(flags & 1), "uv": bool(flags & 4), "at": bool(flags & 64),
           "count": int.from_bytes(ad[33:37], "big")}
    if out["at"]:
        ln = int.from_bytes(ad[53:55], "big")
        out["cred_id"] = ad[55:55 + ln]
        out["cose"], _ = cbor_decode(ad, 55 + ln)
    return out


# --------------------------------------------------------------------------------------------------- PIN
def pin_hash(pin: str, salt: Optional[bytes] = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITER)
    return {"salt": b64u(salt), "hash": b64u(h), "iter": PIN_ITER}


def pin_check(pin: str, rec: dict) -> bool:
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), b64u_dec(rec["salt"]), int(rec.get("iter", PIN_ITER)))
    return hmac.compare_digest(h, b64u_dec(rec["hash"]))


def valid_pin(pin: str) -> bool:
    return isinstance(pin, str) and len(pin) == 6 and pin.isdigit() and len(set(pin)) > 1 \
        and pin not in ("123456", "654321", "012345", "123123")


def device_label(ua: str) -> str:
    ua = ua or ""
    os_ = "iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Android" if "Android" in ua \
        else "Windows" if "Windows" in ua else "Mac" if "Mac OS" in ua else "Appareil"
    br = "Edge" if "Edg/" in ua else "Brave" if "Brave" in ua else "Chrome" if "Chrome/" in ua and "CriOS" not in ua \
        else "Chrome" if "CriOS" in ua else "Firefox" if "Firefox" in ua else "Safari" if "Safari" in ua else ""
    return f"{os_} · {br}" if br else os_


# --------------------------------------------------------------------------------------------------- gardien
class Guard:
    """État du verrou (stocké dans la table kv) et sessions."""

    def __init__(self, db, now=time.time):
        self.db = db
        self.now = now
        self._lock = threading.RLock()
        self._pin_lock = threading.Lock()     # un essai de code à la fois : le compteur d'échecs reste exact
        self._chal: dict[str, tuple[str, float]] = {}
        self._sessions: dict[str, dict] = dict(db.kv_get("sec_sessions", {}) or {})
        self._dirty_at = 0.0

    # ---- état
    def configured(self) -> bool:
        return bool(self.db.kv_get("sec_pin"))

    def passkeys(self, rp_id: Optional[str] = None) -> list[dict]:
        ks = self.db.kv_get("sec_passkeys", []) or []
        return [k for k in ks if rp_id is None or k.get("rp_id") == rp_id]

    def blocked_until(self) -> float:
        f = self.db.kv_get("sec_fail", {}) or {}
        return float(f.get("until", 0)) if float(f.get("until", 0)) > self.now() else 0.0

    @atomic
    def log(self, kind: str, ok: bool, ua: str = "", ip: str = "", note: str = "") -> None:
        lg = self.db.kv_get("sec_log", []) or []
        lg.insert(0, {"t": self.now(), "kind": kind, "ok": ok, "device": device_label(ua), "ip": ip, "note": note})
        self.db.kv_set("sec_log", lg[:LOG_MAX])

    @atomic
    def _fail(self) -> None:
        f = self.db.kv_get("sec_fail", {}) or {}
        n = int(f.get("n", 0)) + 1
        until = 0.0
        if n >= 5 and n % 5 == 0:
            until = self.now() + {5: 300, 10: 1800}.get(n, 7200)
        self.db.kv_set("sec_fail", {"n": n, "until": until})

    def _ok(self) -> None:
        self.db.kv_set("sec_fail", {"n": 0, "until": 0})

    # ---- sessions
    def _save(self, force: bool = False) -> None:
        if force or self.now() - self._dirty_at > 60:
            self._dirty_at = self.now()
            cutoff = self.now() - MAX_AGE_S
            self._sessions = {k: v for k, v in self._sessions.items() if v["created"] > cutoff}
            self.db.kv_set("sec_sessions", self._sessions)

    def new_session(self, ua: str, ip: str, method: str) -> str:
        tok = secrets.token_urlsafe(32)
        with self._lock:
            t = self.now()
            self._sessions[_sha(tok.encode()).hex()] = {"created": t, "active": t, "device": device_label(ua),
                                                         "ip": ip, "method": method}
            self._save(force=True)
        return tok

    def check(self, tok: Optional[str], bg: bool = False) -> str:
        """'ok', 'locked' (session inactive depuis 15 min) ou 'none'."""
        if not tok:
            return "none"
        key = _sha(tok.encode()).hex()
        with self._lock:
            s = self._sessions.get(key)
            if not s:
                return "none"
            t = self.now()
            if t - s["created"] > MAX_AGE_S:
                self._sessions.pop(key, None)
                self._save(force=True)
                return "none"
            if s.get("locked") or t - s["active"] > IDLE_S:
                return "locked"
            if not bg:
                s["active"] = t
                self._save()
            return "ok"

    def lock(self, tok: Optional[str]) -> None:
        if not tok:
            return
        with self._lock:
            s = self._sessions.get(_sha(tok.encode()).hex())
            if s:
                s["locked"] = True
                self._save(force=True)

    def end(self, tok: Optional[str]) -> None:
        with self._lock:
            if tok and self._sessions.pop(_sha(tok.encode()).hex(), None) is not None:
                self._save(force=True)

    def list_sessions(self, current: Optional[str]) -> list[dict]:
        cur = _sha(current.encode()).hex() if current else ""
        out = []
        for k, s in sorted(self._sessions.items(), key=lambda kv: -kv[1]["active"]):
            out.append({"id": k[:16], "device": s.get("device"), "ip": s.get("ip"), "created": s["created"],
                        "active": s["active"], "method": s.get("method"), "current": k == cur,
                        "locked": bool(s.get("locked")) or self.now() - s["active"] > IDLE_S})
        return out

    def revoke(self, sid: str, keep: Optional[str] = None) -> int:
        keep_k = _sha(keep.encode()).hex() if keep else ""
        with self._lock:
            ks = [k for k in self._sessions if (sid == "*" and k != keep_k) or (sid != "*" and k.startswith(sid))]
            for k in ks:
                self._sessions.pop(k, None)
            self._save(force=True)
        return len(ks)

    # ---- PIN
    def set_pin(self, pin: str, current: Optional[str] = None, local: bool = False) -> None:
        rec = self.db.kv_get("sec_pin")
        if rec:
            if current is None or not pin_check(current, rec):
                self._fail()
                raise AuthError("Code actuel incorrect.")
        elif not local:
            raise AuthError("Le premier code se crée sur le PC lui-même.")
        if not valid_pin(pin):
            raise AuthError("Choisis 6 chiffres, pas une suite évidente.")
        self.db.kv_set("sec_pin", pin_hash(pin))
        self._ok()

    def login_pin(self, pin: str) -> None:
        with self._pin_lock:
            self._login_pin(pin)

    def _login_pin(self, pin: str) -> None:
        if self.blocked_until():
            raise AuthError(f"Trop d'essais : réessaie dans {int((self.blocked_until() - self.now()) // 60) + 1} min.")
        rec = self.db.kv_get("sec_pin")
        if not rec:
            raise AuthError("Aucun code créé.")
        if not (isinstance(pin, str) and pin.isdigit() and pin_check(pin, rec)):
            self._fail()
            left = 5 - int((self.db.kv_get("sec_fail", {}) or {}).get("n", 0)) % 5
            if self.blocked_until():
                raise AuthError("Code incorrect. Trop d'essais : appli bloquée quelques minutes.")
            raise AuthError(f"Code incorrect ({left} essai{'s' if left > 1 else ''} avant blocage).")
        self._ok()

    # ---- passkeys
    def challenge(self, purpose: str, ttl: int = CHALLENGE_TTL) -> str:
        c = b64u(secrets.token_bytes(32))
        with self._lock:
            t = self.now()
            self._chal = {k: v for k, v in self._chal.items() if v[1] > t}
            self._chal[c] = (purpose, t + ttl)
        return c

    def _take_challenge(self, c: str, purpose: str) -> None:
        with self._lock:
            v = self._chal.pop(c, None)
        if not v or v[0] != purpose or v[1] < self.now():
            raise AuthError("Demande expirée : réessaie.")

    def _client_data(self, cdj: bytes, typ: str, purpose: str, origin: str) -> None:
        try:
            cd = json.loads(cdj)
        except ValueError:
            raise AuthError("Réponse de la passkey invalide.")
        if cd.get("type") != typ:
            raise AuthError("Réponse de la passkey invalide.")
        if cd.get("origin") != origin:
            raise AuthError("Passkey utilisée depuis une autre adresse.")
        self._take_challenge(cd.get("challenge", ""), purpose)

    def _created(self, body: dict, purpose: str, rp_id: str, origin: str) -> dict:
        """Passkey qui vient d'être créée : bonne adresse, demande en cours, et identité confirmée par l'appareil."""
        self._client_data(b64u_dec(body.get("clientDataJSON", "")), "webauthn.create", purpose, origin)
        att, _ = cbor_decode(b64u_dec(body.get("attestationObject", "")))
        ad = parse_auth_data(att.get("authData", b""))
        if not hmac.compare_digest(ad["rp_hash"], _sha(rp_id.encode())):
            raise AuthError("Passkey créée pour une autre adresse.")
        if not (ad["up"] and ad["uv"] and ad.get("cred_id")):
            raise AuthError("Face ID / Windows Hello n'a pas confirmé ton identité.")
        return ad

    def reg_options(self, rp_id: str) -> dict:
        return {"challenge": self.challenge("reg"), "rp": {"id": rp_id, "name": "Finanza"},
                "user": {"id": b64u(b"finanza-owner"), "name": "finanza", "displayName": "Finanza"},
                "pubKeyCredParams": [{"type": "public-key", "alg": -7}, {"type": "public-key", "alg": -257}],
                "authenticatorSelection": {"userVerification": "required", "residentKey": "preferred",
                                           "authenticatorAttachment": "platform"},
                "hints": ["client-device"],
                "attestation": "none", "timeout": 120000,
                "excludeCredentials": [{"type": "public-key", "id": k["id"]} for k in self.passkeys(rp_id)]}

    def register(self, body: dict, rp_id: str, origin: str, ua: str) -> dict:
        ad = self._created(body, "reg", rp_id, origin)
        key = cose_key(ad["cose"])
        rec = {"id": b64u(ad["cred_id"]), "rp_id": rp_id, "key": key, "count": ad["count"], "created": self.now(),
               "name": (body.get("name") or device_label(ua))[:40], "used": None}
        with self.db.lock:
            self.db.kv_set("sec_passkeys", [k for k in self.passkeys() if k["id"] != rec["id"]] + [rec])
        return {"id": rec["id"], "name": rec["name"]}

    def auth_options(self, rp_id: str) -> dict:
        return {"challenge": self.challenge("auth"), "rpId": rp_id, "userVerification": "required", "timeout": 60000,
                "hints": ["client-device"],
                "allowCredentials": [{"type": "public-key", "id": k["id"]} for k in self.passkeys(rp_id)]}

    def login_passkey(self, body: dict, rp_id: str, origin: str) -> str:
        if self.blocked_until():
            raise AuthError("Trop d'essais : réessaie dans quelques minutes.")
        cid = body.get("id", "")
        rec = next((k for k in self.passkeys() if k["id"] == cid and k["rp_id"] == rp_id), None)
        if rec is None:
            raise AuthError("Passkey inconnue : utilise ton code.")
        cdj = b64u_dec(body.get("clientDataJSON", ""))
        self._client_data(cdj, "webauthn.get", "auth", origin)
        adb = b64u_dec(body.get("authenticatorData", ""))
        ad = parse_auth_data(adb)
        if not hmac.compare_digest(ad["rp_hash"], _sha(rp_id.encode())) or not (ad["up"] and ad["uv"]):
            raise AuthError("Face ID / Windows Hello n'a pas confirmé ton identité.")
        if not verify_sig(rec["key"], adb + _sha(cdj), b64u_dec(body.get("signature", ""))):
            raise AuthError("Signature de la passkey invalide.")
        if ad["count"] and rec.get("count") and ad["count"] <= rec["count"]:
            raise AuthError("Passkey clonée détectée : utilise ton code.")
        rec["count"], rec["used"] = ad["count"], self.now()
        with self.db.lock:
            self.db.kv_set("sec_passkeys", [rec if k["id"] == rec["id"] else k for k in self.passkeys()])
        self._ok()
        return rec["name"]

    @atomic
    def delete_passkey(self, cid: str) -> None:
        self.db.kv_set("sec_passkeys", [k for k in self.passkeys() if k["id"] != cid])

    # ---- code oublié (sur le PC)
    def forgot_options(self, rp_id: str) -> dict:
        """Demande à Windows Hello de confirmer l'identité ; la passkey créée au passage n'est pas gardée."""
        return {**self.reg_options(rp_id), "challenge": self.challenge("oubli"), "excludeCredentials": [],
                "authenticatorSelection": {"userVerification": "required", "residentKey": "discouraged", "authenticatorAttachment": "platform"}}

    def forgot(self, body: dict, rp_id: str, origin: str) -> str:
        """Jeton à usage unique qui permet de choisir un nouveau code. L'ancien reste valable jusque-là."""
        self._created(body, "oubli", rp_id, origin)
        return self.challenge("nouveau code", RENEW_TTL)

    def renew_pin(self, pin: str, token: str) -> None:
        if not valid_pin(pin):
            raise AuthError("Choisis 6 chiffres, pas une suite évidente.")
        self._take_challenge(token, "nouveau code")
        with self.db.lock:
            self.db.kv_set("sec_pin", pin_hash(pin))
            self._ok()
        self.revoke("*")                     # les autres appareils se reconnectent, avec le nouveau code ou leur passkey

    # ---- clé d'appareil (app iPhone native : Face ID + Secure Enclave)
    def devices(self) -> list[dict]:
        return self.db.kv_get("sec_devices", []) or []

    @atomic
    def add_device(self, pub_b64: str, name: str) -> dict:
        raw = b64u_dec(pub_b64 or "")
        if len(raw) != 65 or raw[0] != 4:
            raise AuthError("Clé d'appareil invalide.")
        x, y = int.from_bytes(raw[1:33], "big"), int.from_bytes(raw[33:], "big")
        if not _on_curve(x, y):
            raise AuthError("Clé d'appareil invalide.")
        rec = {"id": b64u(secrets.token_bytes(12)), "name": (name or "iPhone")[:40], "key": {"alg": -7, "x": hex(x), "y": hex(y)},
               "created": self.now(), "used": None}
        ds = [d for d in self.devices() if d["key"] != rec["key"]]
        ds.append(rec)
        self.db.kv_set("sec_devices", ds)
        return {"id": rec["id"], "name": rec["name"]}

    @atomic
    def delete_device(self, did: str) -> None:
        self.db.kv_set("sec_devices", [d for d in self.devices() if d["id"] != did])

    def login_device(self, body: dict) -> str:
        if self.blocked_until():
            raise AuthError("Trop d'essais : réessaie dans quelques minutes.")
        rec = next((d for d in self.devices() if d["id"] == body.get("id")), None)
        if rec is None:
            raise AuthError("Appareil inconnu : utilise ton code.")
        c = str(body.get("challenge", ""))
        self._take_challenge(c, "dev")
        if not verify_sig(rec["key"], b"finanza-device:" + c.encode(), b64u_dec(body.get("signature", ""))):
            raise AuthError("Signature de l'appareil invalide.")
        rec["used"] = self.now()
        with self.db.lock:
            self.db.kv_set("sec_devices", [rec if d["id"] == rec["id"] else d for d in self.devices()])
        self._ok()
        return rec["name"]

    def reset(self) -> None:
        """Réinitialisation complète (commande sur le PC) : code, passkeys et sessions effacés."""
        for k in ("sec_pin", "sec_passkeys", "sec_sessions", "sec_fail", "sec_devices"):
            self.db.kv_set(k, None)
        self._sessions = {}


if __name__ == "__main__":     # python -m finanza.security reset   (code oublié, sur un ordinateur sans Windows Hello)
    import sys

    from .db import Database, default_data_dir

    if sys.argv[1:] != ["reset"]:
        print("Usage : python -m finanza.security reset")
        sys.exit(1)
    db_file = default_data_dir() / "finanza.db"
    if not db_file.exists():                  # ne jamais créer une base vide à côté de la vraie
        print(f"Base introuvable : {db_file}. Définis FINANZA_DATA vers le dossier qui contient finanza.db.")
        sys.exit(1)
    print(f"Base utilisée : {db_file}")
    Guard(Database(str(db_file))).reset()
    print("Verrou réinitialisé : crée un nouveau code depuis le PC.")
