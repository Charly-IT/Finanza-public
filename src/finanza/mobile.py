"""Notifications sur le téléphone, au choix (désactivées d'office) :

- Web Push : directement dans l'app Finanza posée sur l'écran d'accueil (il faut l'adresse https). Le message est chiffré
  pour l'appareil (RFC 8291) : le service qui le transporte ne peut pas le lire ;
- ntfy : l'app gratuite ntfy, sans compte, sur un canal au nom secret. Ses messages passent en clair par ntfy.sh : les
  montants y sont donc masqués, sauf choix contraire."""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

from .db import atomic

KEY = "sec_mobile"            # propre à ce PC : ni exporté, ni synchronisé
MAX_DEVICES = 12
CONTACT = "https://github.com/Charly-IT/Finanza-public"     # exigé par le protocole ; aucune adresse personnelle
MONEY = re.compile(r"[-−+]?\d[\d  \u202f.,]*\s?(?:€|\$|£|EUR|USD|GBP|CHF|CAD)|(?:€|\$|£)\s?\d[\d.,]*")
# Services de notifications des navigateurs : rien n'est envoyé ailleurs
PUSH_HOSTS = ("push.apple.com", "fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _raw(pub) -> bytes:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return pub.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def encrypt(data: bytes, p256dh: str, auth: str) -> bytes:
    """Contenu « aes128gcm » d'une notification (RFC 8188 et 8291)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    ua = _unb64(p256dh)
    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua)
    me = ec.generate_private_key(ec.SECP256R1())
    mine, salt = _raw(me.public_key()), os.urandom(16)
    hk = lambda n, s, info, k: HKDF(algorithm=hashes.SHA256(), length=n, salt=s, info=info).derive(k)  # noqa: E731
    ikm = hk(32, _unb64(auth), b"WebPush: info\0" + ua + mine, me.exchange(ec.ECDH(), peer))
    cek, nonce = hk(16, salt, b"Content-Encoding: aes128gcm\0", ikm), hk(12, salt, b"Content-Encoding: nonce\0", ikm)
    return salt + struct.pack("!IB", 4096, len(mine)) + mine + AESGCM(cek).encrypt(nonce, data + b"\x02", None)


def vapid(endpoint: str, pem: str) -> str:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    key = serialization.load_pem_private_key(pem.encode(), None)
    u = urllib.parse.urlsplit(endpoint)
    msg = ".".join(_b64(json.dumps(x, separators=(",", ":")).encode()) for x in (
        {"typ": "JWT", "alg": "ES256"}, {"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 43200, "sub": CONTACT}))
    r, s = decode_dss_signature(key.sign(msg.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={msg}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={_b64(_raw(key.public_key()))}"


def _post(url: str, data: bytes, headers: dict) -> int:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method="POST"), timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


class Mobile:
    def __init__(self, db, post=_post):
        self.db, self.post = db, post

    def _st(self) -> dict:
        return self.db.kv_get(KEY, None) or {"devices": [], "ntfy": None, "hide": True}

    def _save(self, st: dict) -> None:
        self.db.kv_set(KEY, st)

    @atomic
    def _keys(self) -> str:
        st = self._st()
        if not st.get("pem"):
            from cryptography.hazmat.primitives import serialization as s
            from cryptography.hazmat.primitives.asymmetric import ec
            st["pem"] = ec.generate_private_key(ec.SECP256R1()).private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()).decode()
            self._save(st)
        return st["pem"]

    def state(self) -> dict:
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        pub = _b64(_raw(load_pem_private_key(self._keys().encode(), None).public_key()))
        st = self._st()
        return {"public": pub, "devices": [{"id": d["id"], "name": d["name"], "at": d["at"]} for d in st["devices"]], "ntfy": st.get("ntfy"), "hide": st.get("hide", True)}

    @atomic
    def subscribe(self, body: dict, name: str) -> dict:
        sub = (body or {}).get("subscription") or {}
        ep, k = str(sub.get("endpoint") or ""), sub.get("keys") or {}
        host = urllib.parse.urlsplit(ep).hostname or ""
        if not ep.startswith("https://") or not any(host == h or host.endswith("." + h) for h in PUSH_HOSTS):
            raise ValueError("Ce navigateur n'est pas pris en charge pour les notifications.")
        try:
            encrypt(b"x", k["p256dh"], k["auth"])
        except Exception:                                # noqa: BLE001
            raise ValueError("Abonnement invalide : réessaie.")
        st = self._st()
        st["devices"] = [d for d in st["devices"] if d["sub"]["endpoint"] != ep][-(MAX_DEVICES - 1):]
        st["devices"].append({"id": "m" + secrets.token_hex(4), "name": name[:60], "at": int(time.time()),
                              "sub": {"endpoint": ep, "keys": {"p256dh": k["p256dh"], "auth": k["auth"]}}})
        self._save(st)
        return self.state()

    @atomic
    def forget(self, did: str) -> dict:
        st = self._st()
        st["devices"] = [d for d in st["devices"] if d["id"] != did]
        self._save(st)
        return self.state()

    @atomic
    def settings(self, body: dict) -> dict:
        st = self._st()
        if "ntfy" in body:
            st["ntfy"] = (st.get("ntfy") or "finanza-" + secrets.token_urlsafe(18)) if body["ntfy"] else None
        if "hide" in body:
            st["hide"] = bool(body["hide"])
        self._save(st)
        return self.state()

    def send(self, title: str, body: str, link: str = "") -> int:
        """Envoie aux appareils choisis. Renvoie le nombre d'envois réussis ; un appareil désabonné est oublié."""
        st, ok, gone = self._st(), 0, set()
        for d in st["devices"]:
            try:
                data = encrypt(json.dumps({"title": title[:120], "body": body[:500], "url": "/" + link if link.startswith("#/") else "/"}, ensure_ascii=False).encode(), **d["sub"]["keys"])
                code = self.post(d["sub"]["endpoint"], data, {"Authorization": vapid(d["sub"]["endpoint"], self._keys()), "Content-Encoding": "aes128gcm",
                                                              "Content-Type": "application/octet-stream", "TTL": "86400", "Urgency": "normal"})
            except Exception as e:                       # noqa: BLE001
                print("Notification téléphone :", repr(e))
                continue
            ok += 200 <= code < 300
            if code in (404, 410):
                gone.add(d["id"])
        if gone:
            with self.db.lock:
                st = self._st()
                st["devices"] = [d for d in st["devices"] if d["id"] not in gone]
                self._save(st)
        if st.get("ntfy"):
            if st.get("hide", True):
                title, body = MONEY.sub("•••", title), MONEY.sub("•••", body)
            msg = {"topic": st["ntfy"], "title": title[:120], "message": body[:500]}
            if self.db.kv_get("sec_devices", None):         # app iPhone reliée : la notification l'ouvre à la bonne page
                msg["click"] = "finanza://app/" + (link if link.startswith("#/") else "")
            code = self.post("https://ntfy.sh/", json.dumps(msg).encode(), {"Content-Type": "application/json"})
            ok += 200 <= code < 300
        return ok
