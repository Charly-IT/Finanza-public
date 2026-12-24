"""Lecture des classeurs Excel 97-2003 (.xls), que des banques donnent encore : le conteneur OLE2, puis les enregistrements BIFF5 et BIFF8.

Juste ce qu'il faut pour un relevé : les textes, les nombres, les dates et le résultat des formules de la feuille la plus longue."""
from __future__ import annotations

import datetime as dt
import re
import struct

SIGN = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
SHEET = 0x10


def is_date(i: int, code: str) -> bool:
    """Ce format de nombre montre-t-il une date ? `i` : son numéro, `code` : son écriture, quand le classeur la donne."""
    code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code).lower()
    return 14 <= i <= 17 or i == 22 or 27 <= i <= 36 or 50 <= i <= 58 or bool(re.search(r"[dj]", code) and re.search(r"m", code))


def _stream(raw: bytes) -> bytes:
    """Le flux « Workbook » (« Book » avant Excel 97), secteur après secteur."""
    u32 = lambda b, at: struct.unpack_from("<I", b, at)[0]  # noqa: E731
    words = lambda b: struct.unpack(f"<{len(b) // 4}I", b[:len(b) // 4 * 4])  # noqa: E731
    shifts = struct.unpack_from("<HH", raw, 30)
    if shifts not in ((9, 6), (12, 6)):                              # les deux seules tailles de secteur qui existent
        raise ValueError
    size, small = 1 << shifts[0], 1 << shifts[1]
    sector = lambda n: raw[(n + 1) * size:(n + 2) * size]  # noqa: E731

    def chain(n: int, following, get, unit: int = size) -> bytes:
        out = []
        while n < len(following) and len(out) <= len(raw) // unit:    # une suite qui tourne en rond ne dépasse jamais la taille du fichier
            out.append(get(n))
            n = following[n]
        return b"".join(out)
    where, more = list(struct.unpack_from("<109I", raw, 76)), u32(raw, 68)
    for _ in range(min(u32(raw, 72), 200)):
        *part, more = words(sector(more))
        where += part
    fat = [x for n in dict.fromkeys(where) if n < len(raw) // size for x in words(sector(n))]
    folder, entries = chain(u32(raw, 48), fat, sector), {}
    for i in range(0, len(folder) - 127, 128):
        e = folder[i:i + 128]
        name = "root" if e[66] == 5 else e[:max(0, struct.unpack_from("<H", e, 64)[0] - 2)].decode("utf-16-le", "replace").lower()
        entries.setdefault(name, (u32(e, 116), u32(e, 120)))
    start, length = entries.get("workbook") or entries["book"]
    if length >= u32(raw, 56):
        return chain(start, fat, sector)[:length]
    mini = chain(entries["root"][0], fat, sector)                    # petit classeur : rangé dans des secteurs de 64 octets
    return chain(start, words(chain(u32(raw, 60), fat, sector)), lambda n: mini[n * small:(n + 1) * small], small)[:length]


class _Shared:
    """Les textes partagés : une suite de blocs. Un texte coupé entre deux blocs reprend par un octet qui redit son codage."""
    def __init__(self, parts: list[bytes]) -> None:
        self.parts, self.p, self.i = parts, 0, 0

    def take(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            if self.i >= len(self.parts[self.p]):
                self.p, self.i = self.p + 1, 0
            got = self.parts[self.p][self.i:self.i + n - len(out)]
            self.i += len(got)
            out += got
        return out

    def text(self) -> str:
        n, flags = struct.unpack("<HB", self.take(3))
        runs = struct.unpack("<H", self.take(2))[0] if flags & 8 else 0
        far = struct.unpack("<I", self.take(4))[0] if flags & 4 else 0
        out = []
        while n:
            wide = 2 if flags & 1 else 1
            got = self.parts[self.p][self.i:self.i + n * wide]
            got = got[:len(got) // wide * wide]
            if not got:
                self.p, self.i = self.p + 1, 1
                flags = self.parts[self.p][0]
                continue
            out.append(got.decode("utf-16-le" if wide == 2 else "latin-1", "replace"))
            self.i += len(got)
            n -= len(got) // wide
        self.take(runs * 4 + far)
        return "".join(out)


def _rk(n: int) -> float:
    """Un nombre sur 30 bits : entier, ou le début d'un nombre à virgule ; parfois à diviser par cent."""
    v = float(struct.unpack("<i", struct.pack("<I", n))[0] >> 2) if n & 2 else struct.unpack("<d", struct.pack("<Q", (n & 0xFFFFFFFC) << 32))[0]
    return v / 100 if n & 1 else v


def rows(raw: bytes) -> list[list]:
    """Les lignes de la feuille la plus longue : textes, nombres, et dates en AAAA-MM-JJ. Un fichier abîmé ou protégé lève une erreur."""
    return cells(_stream(raw))


def cells(data: bytes) -> list[list]:
    recs, i = [], 0
    while i + 4 <= len(data):
        kind, n = struct.unpack_from("<HH", data, i)
        recs.append((kind, data[i + 4:i + 4 + n]))
        i += 4 + n
    new = any(k == 0x809 and d[:2] == b"\x00\x06" for k, d in recs[:1])      # BIFF8 : textes en Unicode
    page, base, codes, styles, shared = "cp1252", dt.date(1899, 12, 30), {}, [], []
    kinds, sheets, sheet, wait = [], [], {}, None

    def words(d: bytes, at: int, size: int = 2) -> str:
        n = d[at] if size == 1 else struct.unpack_from("<H", d, at)[0]
        at += size
        if not new:
            return d[at:at + n].decode(page, "replace")
        return d[at + 1:at + 1 + n * 2].decode("utf-16-le", "replace") if d[at] & 1 else d[at + 1:at + 1 + n].decode("latin-1")

    def put(d: bytes, v, c: int = -1, style: int = -1) -> None:
        r, c0, x = struct.unpack_from("<HHH", d)
        c, x = c0 if c < 0 else c, x if style < 0 else style
        if isinstance(v, float) and x < len(styles) and is_date(styles[x], codes.get(styles[x], "")) and 0 < v < 80000:
            v = (base + dt.timedelta(days=int(v))).isoformat()
        if c < 500:
            sheet.setdefault(r, {})[c] = v.strip() if isinstance(v, str) else v
    for at, (k, d) in enumerate(recs):
        if k == 0x809:                                               # début d'une partie : classeur, feuille ou graphique
            kinds.append(struct.unpack_from("<H", d, 2)[0])
            if kinds == [SHEET]:
                sheet = {}
                sheets.append(sheet)
        elif k == 0x0A and kinds:
            kinds.pop()
        elif k == 0x2F:
            raise ValueError                                         # protégé par un mot de passe
        elif k == 0x22 and d[:1] == b"\x01":
            base = dt.date(1904, 1, 1)
        elif k == 0x42 and not new:
            n = struct.unpack("<H", d[:2])[0]
            page = "mac-roman" if n in (10000, 32768) else f"cp{n}" if n in (437, 850, 852, 857, 858, 1250, 1251, 1253, 1254, 1257) else "cp1252"
        elif k == 0x41E:
            codes[struct.unpack_from("<H", d)[0]] = words(d, 2, 2 if new else 1)
        elif k == 0xE0:
            styles.append(struct.unpack_from("<H", d, 2)[0])
        elif k == 0xFC:
            end = next((j for j in range(at + 1, len(recs)) if recs[j][0] != 0x3C), len(recs))
            s = _Shared([d[8:], *(x for _, x in recs[at + 1:end])])
            shared = [s.text() for _ in range(struct.unpack_from("<I", d, 4)[0])]
        elif kinds != [SHEET]:                                       # un graphique posé sur la feuille a ses propres nombres
            continue
        elif k == 0xFD:
            put(d, shared[struct.unpack_from("<I", d, 6)[0]])
        elif k in (0x204, 0xD6):
            put(d, words(d, 6))
        elif k == 0x203:
            put(d, struct.unpack_from("<d", d, 6)[0])
        elif k == 0x27E:
            put(d, _rk(struct.unpack_from("<I", d, 6)[0]))
        elif k == 0xBD:
            c0 = struct.unpack_from("<H", d, 2)[0]
            for j in range((len(d) - 6) // 6):
                x, n = struct.unpack_from("<HI", d, 4 + 6 * j)
                put(d, _rk(n), c0 + j, x)
        elif k == 6:
            wait = d if d[12:14] == b"\xff\xff" and d[6] == 0 else None      # le résultat est un texte : il vient juste après
            if d[12:14] != b"\xff\xff":
                put(d, struct.unpack_from("<d", d, 6)[0])
        elif k == 0x207 and wait is not None:
            put(wait, words(d, 0))
            wait = None
    best = max(sheets, key=len, default={})
    return [[r.get(c, "") for c in range(max(r) + 1)] for _, r in sorted(best.items())]
