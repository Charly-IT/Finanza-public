"""Anciens classeurs Excel (.xls) : deux vrais fichiers, écrits par le pilote Excel de Windows avec des opérations inventées, et des
enregistrements fabriqués ici pour ce que ce pilote n'écrit pas."""
import base64
import random
import struct
import zlib

import pytest

from finanza import xls
from finanza.releves import read_statement
from tests.test_releves import CLASSEUR, classeur

EXCEL_97 = """
eNrtWl9sU1UY/+6ftms3yjYGmxPKpZMJA7QEAiO4rWN0yXT/6DbEDDLL1kkzWEfXmBASLSgmJhhJ5qOJQeKDifFPTIQHH4pPGmc0vCwxMQFjfNEXjRgfYPV3vnvbtd1taeMewN3v5jvn3u98v3O+e+
453/3OufeH72tuX/2s8Q7lUTsptJhykj1LJmUrVBPVGbLFVCqVLk9Z9EhRkKI44qRRgKaRx+gclUMbyJZ55tIDdG+3x55+Y+4nKT1eBD2P1mM0RSfZjikql2pJlrLvpxRMJXi0mlaMym1/pem/tC+e
xf0Sx0oV9NeA3eC1ugugGn4GROuMuhatKWXN/wJ05fxZa/4/ZPM/jSvFD1jz//9HYs7KYAWsgm1gEfM5wBVgJ9hlzJkHPX8RD65nn0BUD24APwZuBD8O3gjeBPaAN4M18BawF9wEfgK8FdwMfhK8Db
wd3ALeAd4J3mWMM4tWhpwVeMp2Gy04v3XcwUj4VL3J4+Fn8HE6QPuIOrXZUDwyOxkJT2h9kfFYdDY6GdcGJicj4+ED2shsOKaZ0CGurE2SsSx4F+duDAVZd9g8XET6iSTSNshOSc/Re4f6W1qNhcYx
2c8ab3Hq5dRNoq7rjPmRJbsxNL4WTuzVKxKPp/k1Uh8N4WSIQnidzfJZGC+YCE0a2hK0v5RL1ZbLqlspq+7y7FYx/YS2VKK2uyRtj7oHU76epCbMriYcPjx1DR3+kealgzjfRWYlHrUNXmJjIdgoBd
HCBJ0oUkEHXMym7AqeAhdrPb/co/bAQ3mLV1HIkuWVnUW/7SNpDGotEJsZLcp0q4prpOvwIvealvo59ahT8G97CjU6BlCxJpfKlzeYW5Zu7gLw7WbN5XdHoWbN9XKb78BR7J7Pw5cfLG5EsTs30zI3
wKwPbvNLiuhuSssKgpKakEtp+V+lyeUy5bQK5RIt72cbBgDr/5Mv315AvrOAvMVU7ihgj72A3IYgJ7+eOVml6oSSEnlNws55bULlfF3CwXldwsn5+kQF55QgzjckbKkX+b13GX54C457HEoZATfJag
VZZJFFq5dcD4shVvxvxf9W/G/F/1b8b8X/Vvy/zH6nsF/Nl7v1+1JXer1wCe/Fc1X6J4q+6MuRM5HwdDw6+7GkolBS6+Hv0t9YGninlCorl3o3C3GQjC1cJWsNcpE3cSv1zdvu8PipkBadCcdC45Ho
NIKAruj0eHgmHgWs58xMNBYPYy94KHR6Igr1rs7gcEBDGgx0D4wEYeNgsPeo1h8Y7u7tOYZ7Gerv6oZ+78ALgaAq9Lu/wZZy4HA32jvaE9SGOns7e4IBffVz16FvJg+j2SkrGLTIolW3+tEXHtW88K
iU6zJl6b2RX9aKj03CK1YhnYDPEuc1/Hathta9D/+41XdysGOM5S0s38HpRZYksvZctgpvi52XCyi5qQqPD73mzvUwBJ5oMPRSWGsefI3Br3N6lb9J0aAk/C4dpnmQ8Q9LRzqfnx+BLhqR3VmGi4Yq
5GrjPP05tp5lUo6sgWWyiUwxkakmMpuJzG4ic+TJ7hvLz3pO9StJLAIyVzKu5MyVgith0yuyi3UayP/Br35RJjFOzZTJXKeaVGTxihS4G55Lvx15c84vyuUcrMxYcQ9CW2bs39uOv/3VXXdSl2Twcz
peycErjLcbeCULX5fUJQL/nXh07+t4lfGagVcZ7zDwKuPPtrkWrs00JnWJkq7xuo635eBtjK8w8DbG/35E2Ls5qUsEfo+gWzrenoO3M95p4O2MZ+3PvUldIvC4+xueP3W8Q/+mauAdjHcZfe/Q+771
ml9gHYxla+rf8S8gaLmCzr9MrfQMAuH0sRfBNPF31tGldf2zgWGtKxYOxbHaHw6dPB0+4fPt9bXu9vn2+/a3y7X0Bf8S6M+azpswOZXcXwRdlpN7NMj6Ar666V/iJFZA
"""
EXCEL_95 = """
eNrtWF9sU1UY/+6frv/2p93aDebWXVsgMFYsgcDMYGspbVKywWgHwTDSlO4Ci7A7u8bEF61/MJJgNJmPJgbRBx+NCfBgtPgkiUSDJiQmJmiML/qgRowPQv3Od27be2txMKcRvF/znXPP73znd87tOd
93zrmffeq9ce7d3q+hQUZBgtsVJ7QYMMFo4AFw6NjtSqVSra9Ycl9JGjT8FUGBBMxhXoCn4F6kG2y1OReWsC19cOaRFxe/Etz4HHVybBf1/zgsV1wgCsb3udt2O5ywYrKc/ldS/k7/zHdv/cX6YPUu
3a4V8zZUp+Xnlv8vw/+VL16y/P8/5v9GP79l+f//TpjPiqgSqoxqQ2VnPjvw852TfAyA+Wx1/ttRO/gRELyonfr6sOT+E6cDZ9lmgxPOK3Z2CbhMq+FD1DLqN6jTuDd4JmbzBW1BO1ZUYvm8urCgmG
UXtvpWfh3TdlhNDJ2UdlG6k1bIDnhjzXHvsH6TOCRGqe5lSoOUtmMqwJf0vBn64GMWZ555lS1RBd5qm8gomdzcgpJRC7PHeL2A9e+Ld64Xl2gvLdH+zv0H5F70lZ7QUCgUmVaCpeDIdLheCMgD6EV9
htrDaXXmiNlEQSfrJ2BTxMxRLQfkteiEQbONkalu+CgMwrZseFCp95ANI18DwCyC4WC9GM2GA/I22ABbDI2zJXNbKtea6iVqGYMhGK21rA7H2NqA6QxjYw3dj8JGGDGTmEdQhwwU9WHcoEgEcLOiQF
nh+xrDBI79shQm3iUGDxAmgPm/suEcoN1vZmxDE2yoCTbYBHOasEVRBk9JqrDcW2qhvLMkU95VslMOJaDcV7LRmcOSf15Wav/vQvWh+ulOANCDugp1NWov6kOofaj9qAHUAQqqAA9T9AcIoa6xzhH/
urBZr14a/OAQeYSsY92EiU0wqQkmN8FsTbCWJpi9AZPFHn1UHZBU8ydyijavFnL5WW1OFj20dHHAENfm8up8UZPFDlrKfiRKnZrXCkVVFttoZftxDJncyRntadFFr9cN0be/i7IOBGLpgHgsPZVQME
0nkvsOpLmhSKtZLktiO5YYz6XA6e/3n1mMsnrRQOSjk4sfPWQyPX5Q2ZuYSo6nDrF2IrH8un76lY9utpc5UmNa5EySgakVS4xJhszeeJLZSwYGX5kjjOHqJyhvcgaZGBRiaMOSQO88vu+xRJo1kIni
iZ2u6+fne8sckaqkFzmFzUDRiiU+iHgseYXZ24jhh/1s2ANljjCGLUyucYYWA4MbS4xBgsRueosWIiDz94JljjAC/BcuBX7mBHYeO4igC0uMwA0HU2klExuPpdIJbkTTMnw+ykjsRELj6nkteh1D0O
c4L2chAynYgx8X4qgx2AqbaCmth8P1g+yexJQSL6i5ojqjTOWOnlSPRCJbI8ObI5Htke2j2NOF2rfvflwhkvkb+IOyP638+b+bfKEHdwq3NKE9OXtqVp0ragur+By4/bWuDZUjjR8ucClI1kXCukhY
FwnrIuH8E0aBq6Ff5vXGsdzrheM0xpaQjUKUITC5aiHSQyHSLXr0COWg9KqDHYlZtGnFdAb3CfbspVn3oM3v7/x0beLo5FiW8EHCN9Lzc/Rc0nmYrGUjwgPQWdrOAZ5Fi8uyjx0A1sXYUcc+mTuuKu
smn6emL1B6jk7Pgv7bDXkctv6njFXzH+EA2mJHoksfOOvAQa/yB/q92RQ=
"""
lit = lambda t: zlib.decompress(base64.b64decode(t))  # noqa: E731


@pytest.mark.parametrize("fichier", [EXCEL_97, EXCEL_95], ids=["Excel 97-2003", "Excel 95"])
def test_vrais_classeurs(fichier):
    r = read_statement(lit(fichier))
    assert [(x["date"], x["label"], x["amount"]) for x in r["rows"]] == [
        ("2026-12-22", "CARTE CARREFOUR", -2.5), ("2026-12-22", "PRLV NETFLIX", -3.87), ("2026-12-22", "SNCF", -5.24), ("2026-12-21", "LOYER", -6.61),
        ("2026-12-21", "CAFÉ", -7.98), ("2026-12-21", "EDF", -9.35), ("2026-12-20", "VIR SALAIRE", 2460.0)]
    assert r["balance"] == {"amount": 1250.33, "date": "2026-12-22"} and r["format"] == "Excel" and r["columns"]["label"] == "Concepto"


rec = lambda k, d=b"": struct.pack("<HH", k, len(d)) + d  # noqa: E731
case = lambda k, r, c, d, x=0: rec(k, struct.pack("<HHH", r, c, x) + d)  # noqa: E731
debut = lambda k: rec(0x809, struct.pack("<HHHH", 0x600, k, 0, 0))  # noqa: E731
FIN = rec(0x0A)


def classeur97(feuille: bytes, globales: bytes = b"") -> list[list]:
    styles = b"".join(rec(0xE0, struct.pack("<HH16x", 0, f)) for f in (0, 14, 164)) + rec(0x41E, struct.pack("<HHB", 164, 8, 0) + b"dd/mm/yy")
    return xls.cells(debut(5) + styles + globales + FIN + debut(0x10) + feuille + FIN)


def test_nombres_formules_et_textes():
    entier = lambda n, cent=0: struct.pack("<i", n << 2 | 2 | cent)  # noqa: E731
    f = (case(0x203, 0, 0, struct.pack("<d", 46378), 1) + case(0x27E, 0, 1, entier(-4210, 1)) + case(0x27E, 0, 2, entier(12))                    # date, -42,10 en centièmes, 12
         + rec(0xBD, struct.pack("<HH", 1, 0) + struct.pack("<H", 2) + entier(46376) + struct.pack("<H", 0) + entier(-7) + struct.pack("<H", 1))    # deux nombres groupés, dont une date
         + case(6, 2, 0, struct.pack("<d", 3.5) + b"\0" * 8) + case(6, 2, 1, b"\0\0\0\0\0\0\xff\xff" + b"\0" * 8) + rec(0x207, struct.pack("<HB", 4, 1) + "CAF\u0116".encode("utf-16-le"))
         + debut(0x20) + case(0x203, 0, 0, struct.pack("<d", 999)) + FIN                                                                            # un graphique a ses propres nombres
         + case(0x204, 3, 0, struct.pack("<HB", 3, 0) + b"FIN"))
    assert classeur97(f) == [["2026-12-22", -42.1, 12.0], ["2026-12-20", -7.0], [3.5, "CAF\u0116"], ["FIN"]]
    assert classeur97(case(0x203, 0, 0, struct.pack("<d", 44916), 1), rec(0x22, b"\1\0")) == [["2026-12-22"]]                                   # années comptées depuis 1904
    with pytest.raises(ValueError):
        classeur97(f, rec(0x2F, b"\0" * 6))                                                                                                        # protégé par un mot de passe


def test_texte_coupe_entre_deux_blocs():
    # « CARREFOUR€ » commence sur 8 bits et finit sur 16 dans le bloc suivant ; le deuxième texte a une mise en forme, elle aussi coupée
    a = struct.pack("<II", 2, 2) + struct.pack("<HB", 10, 0) + b"CARRE"
    b = b"\1" + "FOUR€".encode("utf-16-le") + struct.pack("<HBH", 4, 8, 2) + b"SNCF" + b"\0" * 3
    f = case(0xFD, 0, 0, struct.pack("<I", 0)) + case(0xFD, 0, 1, struct.pack("<I", 1))
    assert classeur97(f, rec(0xFC, a) + rec(0x3C, b) + rec(0x3C, b"\0" * 5)) == [["CARREFOUR€", "SNCF"]]


def test_fichier_piege():
    """Des secteurs répétés et une suite qui tourne en rond ne remplissent jamais la mémoire : ce qui est lu reste de la taille du fichier."""
    b = bytearray(lit(EXCEL_97))
    fat, dossier = struct.unpack_from("<I", b, 76)[0], struct.unpack_from("<I", b, 48)[0]
    assert len(xls._stream(bytes(b))) <= len(b)
    struct.pack_into("<109I", b, 76, *[fat] * 109)                                       # la même table, 109 fois
    struct.pack_into("<I", b, (fat + 1) * 512 + dossier * 4, dossier)                    # le dossier se suit lui-même
    assert len(xls._stream(bytes(b))) <= len(b) and read_statement(bytes(b))["rows"]
    struct.pack_into("<H", b, 30, 2)                                                     # secteurs de 4 octets : n'existe pas
    with pytest.raises(ValueError, match="Classeur Excel illisible"):
        read_statement(bytes(b))


def test_fichiers_abimes():
    """Un fichier tronqué ou modifié est lu ou refusé avec une phrase claire, jamais avec une erreur interne."""
    rnd, phrases = random.Random(7), ("Classeur Excel illisible", "Fichier illisible", "Colonnes introuvables", "Aucune opération", "Le fichier est vide", "Fichier trop gros")
    for source in (lit(EXCEL_97), lit(EXCEL_95), classeur(CLASSEUR)):
        for _ in range(120):
            b = bytearray(source)
            for _ in range(rnd.randrange(1, 12)):
                b[rnd.randrange(8, len(b))] = rnd.randrange(256)
            try:
                read_statement(bytes(b[:rnd.randrange(9, len(b))] if rnd.random() < .4 else b))
            except ValueError as e:
                assert str(e).startswith(phrases), e
