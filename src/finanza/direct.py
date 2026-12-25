"""Cours en direct : le flux public de Yahoo Finance, lu par ce PC tant qu'une page affiche des cours.

Yahoo reçoit les codes affichés, rien d'autre. Le navigateur et le téléphone ne parlent qu'à Finanza.
Dès que plus aucune page ne demande de cours, la connexion se ferme."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import threading
import time
import urllib.parse
from typing import Optional

from .sources import SYMBOL_RE, UA, _CTX, _Https

URL = "wss://streamer.finance.yahoo.com/?version=2"
IDLE_S = 30             # une page fermée depuis ce temps ne compte plus
AGAIN_S = 15            # Yahoo oublie un abonnement qui n'est pas rappelé
FRESH_S = 90            # au-delà, un cours reçu n'est plus « en direct »
KEEP_S = 900            # au-delà, il n'est plus servi : la page garde le sien
MAX_CODES = 60
MAX_MSG = 1 << 20
SESSION = {8, 9, 11, 20}                # actions, indices, fonds et ETF : seuls les cours de la séance comptent


class Link:
    """Une connexion WebSocket (RFC 6455), le strict nécessaire : messages texte, ping et fermeture."""

    def __init__(self, url: str):
        u = urllib.parse.urlsplit(url)
        conn = _Https(u.hostname, u.port or 443, timeout=8, context=_CTX)
        conn.connect()
        self.sock, self.buf, self.part = conn.sock, bytearray(), b""
        key = base64.b64encode(os.urandom(16)).decode()
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {u.hostname}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           f"Sec-WebSocket-Version: 13\r\nOrigin: https://finance.yahoo.com\r\nUser-Agent: {UA}\r\n\r\n").encode())
        while b"\r\n\r\n" not in self.buf:
            got = self.sock.recv(4096)
            if not got or len(self.buf) > 16384:
                self.close()
                raise OSError("handshake")
            self.buf += got
        head, _, rest = bytes(self.buf).partition(b"\r\n\r\n")
        want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
        lines = head.split(b"\r\n")
        if b" 101 " not in lines[0] + b" " or not any(x.lower().startswith(b"sec-websocket-accept:") and x.split(b":", 1)[1].strip() == want for x in lines):
            self.close()
            raise OSError("handshake")
        self.buf = bytearray(rest)
        self.sock.settimeout(1)

    def send(self, text: str, op: int = 1) -> None:
        data, mask = text.encode() if isinstance(text, str) else text, os.urandom(4)
        n = len(data)
        self.sock.sendall(bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n)) + mask
                          + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _frame(self) -> Optional[tuple]:
        b = self.buf
        if len(b) < 2:
            return None
        n, i = b[1] & 127, 2
        if n > 125:
            size = 2 if n == 126 else 8
            if len(b) < 2 + size:
                return None
            n, i = int.from_bytes(b[2:2 + size], "big"), 2 + size
        if n > MAX_MSG or b[1] & 128:
            raise OSError("frame")
        if len(b) < i + n:
            return None
        out = b[0] & 128, b[0] & 15, bytes(b[i:i + n])
        del b[:i + n]
        return out

    def read(self) -> list[str]:
        """Les messages arrivés, après une seconde d'attente au plus."""
        try:
            got = self.sock.recv(65536)
            if not got:
                raise OSError("closed")
            self.buf += got
        except TimeoutError:
            pass
        out = []
        while (f := self._frame()) is not None:
            end, op, data = f
            if op == 8:
                raise OSError("closed")
            if op == 9:
                self.send(data, 10)
            elif op in (0, 1, 2):
                self.part += data
                if len(self.part) > MAX_MSG:
                    raise OSError("frame")
                if end:
                    out.append(self.part.decode("utf-8", "replace"))
                    self.part = b""
        return out

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def fields(raw: bytes) -> dict:
    """Un message protobuf, champ par champ (numéro → valeur)."""
    out, i = {}, 0

    def varint(i: int) -> tuple[int, int]:
        v = shift = 0
        while True:
            b = raw[i]
            v, i, shift = v | (b & 127) << shift, i + 1, shift + 7
            if b < 128:
                return v, i
            if shift > 63:
                raise ValueError("varint")
    while i < len(raw):
        key, i = varint(i)
        kind = key & 7
        if kind == 0:
            v, i = varint(i)
        elif kind == 1:
            v, i = struct.unpack_from("<d", raw, i)[0], i + 8
        elif kind == 5:
            v, i = struct.unpack_from("<f", raw, i)[0], i + 4
        elif kind == 2:
            n, i = varint(i)
            v, i = raw[i:i + n], i + n
        else:
            raise ValueError("type")
        out[key >> 3] = v
    return out


def tick(message: str) -> Optional[tuple[str, dict]]:
    """Un cours du flux : (code, {p: cours, c: variation du jour en %, t: heure de cotation}). Vide pour tout le reste."""
    try:
        m = json.loads(message)
        f = fields(base64.b64decode(m["message"], validate=True)) if m.get("type") == "pricing" else {}
        code, px = f.get(1, b"").decode(), f.get(2)
        if not SYMBOL_RE.fullmatch(code) or not isinstance(px, float) or not 0 < px < 1e12:
            return None
        if f.get(6) in SESSION and f.get(7) != 1:
            return None
        at = f.get(3, 0)
        at = ((at >> 1) ^ -(at & 1)) / 1000
        k = 0.01 if f.get(4) in (b"GBp", b"GBX", b"ILA") else 1.0
        num = lambda n: float(f"{f[n] * k:.7g}") if isinstance(f.get(n), float) and f[n] > 0 else None  # noqa: E731
        pct = f.get(8, 0.0)
        return code, {"p": num(2), "c": round(pct, 2) if isinstance(pct, float) and abs(pct) < 1e5 else None, "t": int(at), "h": num(10), "l": num(11)}
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, struct.error):
        return None


class Direct:
    def __init__(self, sources, link=Link):
        self.src, self.link = sources, link
        self.lock, self.wake = threading.Lock(), threading.Event()
        self.want: dict[str, float] = {}        # code affiché → dernière demande
        self.last: dict[str, dict] = {}         # code → dernier cours reçu
        self.since = 0.0
        self.job: Optional[threading.Thread] = None

    def ask(self, codes: list[str]) -> dict:
        """Les derniers cours reçus pour ces codes, et le nombre de secondes avant de redemander."""
        codes = [c for c in dict.fromkeys(codes) if SYMBOL_RE.fullmatch(c or "")][:MAX_CODES]
        if not codes or not self.src.installed("yahoo"):
            return {"q": {}, "next": 60}
        now = time.time()
        with self.lock:
            if any(c not in self.want for c in codes):
                self.since = now
                self.wake.set()
            self.want.update({c: now for c in codes})
            if self.job is None:
                self.job = threading.Thread(target=self._run, name="finanza-direct", daemon=True)
                self.job.start()
            q = {c: self.last[c] for c in codes if now - self.last.get(c, {}).get("at", 0) < KEEP_S}
        live = any(now - x["at"] < FRESH_S for x in q.values())
        return {"q": {c: {**{k: v for k, v in x.items() if k != "at"}, "live": now - x["at"] < FRESH_S, "late": max(0, int(x["at"] - x["t"]))} for c, x in q.items()},
                "next": 2 if live or now - self.since < 20 else 15}

    def _codes(self) -> set:
        """Les codes encore affichés. Plus aucun : le travail s'arrête (décidé sous le même verrou que la demande)."""
        now = time.time()
        with self.lock:
            self.want = {c: t for c, t in self.want.items() if now - t < IDLE_S}
            self.last = {c: x for c, x in self.last.items() if now - x["at"] < KEEP_S}
            if not self.want:
                self.job = None
            return set(self.want)

    def _run(self) -> None:
        rest = 2
        while self._codes():
            link, on, sent = None, set(), 0.0
            try:
                link = self.link(URL)
                while (codes := self._codes()):
                    now = time.monotonic()
                    if codes - on or now - sent > AGAIN_S:
                        link.send(json.dumps({"subscribe": sorted(codes)}))
                        sent = now
                    if on - codes:
                        link.send(json.dumps({"unsubscribe": sorted(on - codes)}))
                    on = codes
                    for m in link.read():
                        got = tick(m)
                        if got:
                            rest = 2
                            with self.lock:
                                self.last[got[0]] = {**got[1], "at": time.time()}
                return
            except (OSError, ValueError):
                self.wake.clear()
                self.wake.wait(rest)                # service injoignable : on attend de plus en plus longtemps
                rest = min(60, rest * 2)
            finally:
                if link:
                    link.close()
