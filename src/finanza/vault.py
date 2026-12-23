"""Coffre des clés d'accès (plateformes crypto, banque) : chiffrées avec la protection de données de Windows (DPAPI),
liées à la session Windows de l'utilisateur. Une copie de la base sur un autre PC ou un autre compte ne peut pas les lire.

Les clés sont rangées sous une clé « sec_ » de la base : jamais exportées, jamais remplacées par une restauration."""
from __future__ import annotations

import base64
import json
import sys
from typing import Optional

from .db import Database, atomic

KEY = "sec_vault"


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    entropy_raw = b"Finanza"
    ebuf = ctypes.create_string_buffer(entropy_raw, len(entropy_raw))
    entropy = BLOB(len(entropy_raw), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    if protect:
        ok = fn(ctypes.byref(src), "Finanza", ctypes.byref(entropy), None, None, 0x1, ctypes.byref(out))
    else:
        ok = fn(ctypes.byref(src), None, ctypes.byref(entropy), None, None, 0x1, ctypes.byref(out))
    if not ok:
        raise ValueError("Clé illisible sur ce PC : saisis-la à nouveau.")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def seal(obj: dict) -> str:
    raw = json.dumps(obj).encode()
    if sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode()
    return "plain:" + base64.b64encode(raw).decode()      # autres systèmes : protégé par les droits du dossier de données


def unseal(s: str) -> dict:
    kind, _, b = s.partition(":")
    raw = base64.b64decode(b)
    if kind == "dpapi":
        if sys.platform != "win32":
            raise ValueError("Clé illisible sur ce PC : saisis-la à nouveau.")
        raw = _dpapi(raw, False)
    return json.loads(raw)


class Vault:
    def __init__(self, db: Database):
        self.db = db

    def get(self, name: str) -> Optional[dict]:
        s = (self.db.kv_get(KEY, None) or {}).get(name)
        return unseal(s) if s else None

    @atomic
    def put(self, name: str, obj: dict) -> None:
        v = self.db.kv_get(KEY, None) or {}
        v[name] = seal(obj)
        self.db.kv_set(KEY, v)

    @atomic
    def drop(self, name: str) -> None:
        v = self.db.kv_get(KEY, None) or {}
        if v.pop(name, None) is not None:
            self.db.kv_set(KEY, v)
