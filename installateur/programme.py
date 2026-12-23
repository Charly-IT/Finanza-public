"""Fabrique Finanza.exe à partir du pythonw.exe officiel de Python : son nom, son icône, et ses bibliothèques rangées dans le dossier « moteur ».

Rien n'est compilé. Seules les ressources du fichier changent : l'icône, la description et le manifeste, qui dit à Windows de chercher
python312.dll dans moteur\\ (« assembly privé »). Le code reste celui de Python ; la signature de la Python Software Foundation est retirée,
elle ne correspond plus. Le résultat est toujours le même, à l'octet près.

Usage : python programme.py <dossier moteur, avec pythonw.exe> <finanza.ico> <Finanza.exe à écrire>"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ICONE, GROUPE, VERSION, MANIFESTE = 3, 14, 16, 24
LANGUE = 1033
NOMS = {"FileDescription": "Finanza", "ProductName": "Finanza", "InternalName": "Finanza", "OriginalFilename": "Finanza.exe",
        "CompanyName": "Les contributeurs de Finanza"}
IDENTITE = '<assemblyIdentity type="win32" name="moteur" version="1.0.0.0" processorArchitecture="amd64"/>'


def _rond(n: int, pas: int) -> int:
    return (n + pas - 1) // pas * pas


class Exe:
    """Un programme Windows 64 bits : ses sections et ses ressources."""
    def __init__(self, octets: bytes):
        self.b = bytearray(octets)
        pe = struct.unpack_from("<I", self.b, 60)[0]
        n, taille = struct.unpack_from("<H", self.b, pe + 6)[0], struct.unpack_from("<H", self.b, pe + 20)[0]
        self.o = pe + 24                                               # en-tête optionnel
        if self.b[pe:pe + 4] != b"PE\0\0" or struct.unpack_from("<H", self.b, self.o)[0] != 0x20B:
            raise ValueError("Programme Windows 64 bits attendu.")
        self.sections = [self.o + taille + 40 * i for i in range(n)]

    def repertoire(self, i: int) -> tuple[int, int]:
        return struct.unpack_from("<II", self.b, self.o + 112 + 8 * i)

    def _place(self, rva: int) -> int:
        for s in self.sections:
            virt, adr, brut, debut = struct.unpack_from("<IIII", self.b, s + 8)
            if adr <= rva < adr + max(virt, brut):
                return rva - adr + debut
        raise ValueError("Adresse hors du programme.")

    def ressources(self) -> dict[int, dict[int, bytes]]:
        base, out = self._place(self.repertoire(2)[0]), {}

        def lit(p: int, chemin: tuple) -> None:
            for k in range(sum(struct.unpack_from("<HH", self.b, base + p + 12))):
                nom, suite = struct.unpack_from("<II", self.b, base + p + 16 + 8 * k)
                if suite >> 31:
                    lit(suite & 0x7FFFFFFF, chemin + (nom,))
                else:
                    rva, n = struct.unpack_from("<II", self.b, base + suite)
                    d = self._place(rva)
                    out.setdefault(chemin[0], {})[chemin[1]] = bytes(self.b[d:d + n])
        lit(0, ())
        return out

    def remplace(self, res: dict[int, dict[int, bytes]]) -> bytes:
        """Le même programme avec ces ressources, sans signature."""
        s = next(x for x in self.sections if self.b[x:x + 5] == b".rsrc")
        r = self.sections[self.sections.index(s) + 1]                  # .reloc, la dernière : elle suit les ressources, où qu'elle soit
        if r != self.sections[-1]:
            raise ValueError("Sections inattendues.")
        pas, pas_fichier = struct.unpack_from("<II", self.b, self.o + 32)
        adr, ancien, debut = struct.unpack_from("<III", self.b, s + 12)
        r_virt, _, r_brut, r_debut = struct.unpack_from("<IIII", self.b, r + 8)
        reloc = bytes(self.b[r_debut:r_debut + r_brut])
        data = _section(res, adr)
        brut = _rond(len(data), pas_fichier)
        r_adr = _rond(adr + len(data), pas)
        struct.pack_into("<IIII", self.b, s + 8, len(data), adr, brut, debut)
        struct.pack_into("<IIII", self.b, r + 8, r_virt, r_adr, r_brut, debut + brut)
        for i, v in ((2, (adr, len(data))), (4, (0, 0)), (5, (r_adr, self.repertoire(5)[1]))):
            struct.pack_into("<II", self.b, self.o + 112 + 8 * i, *v)
        struct.pack_into("<I", self.b, self.o + 8, struct.unpack_from("<I", self.b, self.o + 8)[0] + brut - ancien)
        struct.pack_into("<I", self.b, self.o + 56, _rond(r_adr + r_virt, pas))
        self.b = self.b[:debut] + data.ljust(brut, b"\0") + reloc
        struct.pack_into("<I", self.b, self.o + 64, 0)
        struct.pack_into("<I", self.b, self.o + 64, _somme(self.b))
        return bytes(self.b)


def _somme(b: bytes) -> int:
    """La somme de contrôle que Windows attend dans l'en-tête."""
    t = sum(struct.unpack(f"<{len(b) // 2}H", bytes(b[:len(b) // 2 * 2])))
    while t >> 16:
        t = (t & 0xFFFF) + (t >> 16)
    return t + len(b)


def _section(res: dict[int, dict[int, bytes]], adr: int) -> bytes:
    """Les ressources rangées comme Windows les lit : par type, puis numéro, puis langue ; les données à la suite."""
    feuilles = [(t, i, res[t][i]) for t in sorted(res) for i in sorted(res[t])]
    debut2 = 16 + 8 * len(res)
    debut3 = debut2 + sum(16 + 8 * len(res[t]) for t in res)
    fiches = debut3 + 24 * len(feuilles)
    place = _rond(fiches + 16 * len(feuilles), 8)

    def table(entrees: list) -> bytes:
        return struct.pack("<IIHHHH", 0, 0, 0, 0, 0, len(entrees)) + b"".join(struct.pack("<II", *e) for e in entrees)
    un, deux, trois, liste, data = [], b"", b"", b"", b""
    k = 0
    for t in sorted(res):
        un.append((t, debut2 + len(deux) | 1 << 31))
        deux += table([(i, debut3 + 24 * (k + j) | 1 << 31) for j, i in enumerate(sorted(res[t]))])
        k += len(res[t])
    for k, (_, _, v) in enumerate(feuilles):
        trois += table([(LANGUE, fiches + 16 * k)])
        liste += struct.pack("<IIII", adr + place + len(data), len(v), 0, 0)
        data += v.ljust(_rond(len(v), 8), b"\0")
    return (table(un) + deux + trois + liste).ljust(place, b"\0") + data


def icone(ico: bytes) -> tuple[dict[int, bytes], bytes]:
    """Les images d'un fichier .ico, et leur table."""
    n = struct.unpack_from("<H", ico, 4)[0]
    images, groupe = {}, struct.pack("<HHH", 0, 1, n)
    for i in range(n):
        tete, taille, ou = struct.unpack_from("<8sII", ico, 6 + 16 * i)
        images[i + 1] = ico[ou:ou + taille]
        groupe += tete + struct.pack("<IH", taille, i + 1)
    return images, groupe


def _bloc(cle: str, valeur: bytes = b"", enfants: list = (), texte: bool = False) -> bytes:
    b = struct.pack("<HHH", 0, len(valeur) // (2 if texte else 1), texte) + (cle + "\0").encode("utf-16-le")
    b = b.ljust(_rond(len(b), 4), b"\0") + valeur
    for e in enfants:
        b = b.ljust(_rond(len(b), 4), b"\0") + e
    return struct.pack("<H", len(b)) + b[2:]


def description(origine: bytes) -> bytes:
    """Ce que Windows affiche (Gestionnaire des tâches, propriétés) : Finanza. La version et les droits restent ceux de Python."""
    texte = origine.decode("utf-16-le", "replace")

    def garde(cle: str) -> str:
        return texte.split(cle + "\0", 1)[1].lstrip("\0").split("\0", 1)[0]
    noms = {**NOMS, **{k: garde(k) for k in ("FileVersion", "ProductVersion", "LegalCopyright")}}
    fixe = origine[40:92]                                              # numéros de version, juste après la clé VS_VERSION_INFO
    if fixe[:4] != b"\xbd\x04\xef\xfe":
        raise ValueError("Description du programme illisible.")
    lignes = [_bloc(k, (v + "\0").encode("utf-16-le"), texte=True) for k, v in sorted(noms.items())]
    return _bloc("VS_VERSION_INFO", fixe, [_bloc("StringFileInfo", enfants=[_bloc("000004b0", enfants=lignes)]),
                                           _bloc("VarFileInfo", enfants=[_bloc("Translation", struct.pack("<HH", 0, 0x4B0))])])


def fabrique(moteur: Path, ico: Path, sortie: Path) -> None:
    exe = Exe((moteur / "pythonw.exe").read_bytes())
    res = exe.ressources()
    images, groupe = icone(ico.read_bytes())
    manifeste = res[MANIFESTE][1].decode("utf-8").strip()
    besoin = f"  <dependency>\n    <dependentAssembly>\n      {IDENTITE}\n    </dependentAssembly>\n  </dependency>\n</assembly>"
    sortie.write_bytes(exe.remplace({ICONE: images, GROUPE: {1: groupe}, VERSION: {1: description(res[VERSION][1])},
                                     MANIFESTE: {1: (manifeste.removesuffix("</assembly>") + besoin).encode("utf-8")}}))
    dll = sorted(p.name for p in moteur.glob("*.dll") if p.name.startswith(("python", "vcruntime")))
    (moteur / "moteur.manifest").write_text(
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">\n'
        f"  {IDENTITE}\n" + "".join(f'  <file name="{n}"/>\n' for n in dll) + "</assembly>\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    fabrique(*(Path(a) for a in sys.argv[1:4]))
