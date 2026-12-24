"""Données du compte : tout revient sur un autre appareil, rien ne part en clair, personne n'écrase personne."""
import json
import secrets
import time

import pytest
from fastapi.testclient import TestClient

from finanza import compte as cp
from finanza import donnees as dn
from finanza.api import create_app
from finanza.vault import Vault

MDP = "un mot de passe à moi"


class Serveur:
    """Le serveur de comptes en mémoire : mêmes réponses que comptes/src/index.js, et tout ce qu'il a reçu."""

    def __init__(self):
        self.c, self.recu, self.panne, self.vieux, self.t = {}, [], False, False, 1_790_000_000

    def _moi(self, token):
        if self.panne:
            raise cp.Hors("Le serveur de comptes ne répond pas. Réessaie plus tard.")
        m = next((x for x in self.c.values() if token in x["jetons"]), None)
        if m is None:
            raise PermissionError("Connecte-toi.")
        return m

    def _ouvre(self, m):
        j = secrets.token_hex(32)
        m["jetons"].add(j)
        return {"jeton": j, "compte": {"pseudo": m["pseudo"], "email": None, "cree_le": "2026-12-24"}}

    def http(self, method, path, body, token=""):
        self.recu.append(json.dumps(body))
        if path == "/v1/inscription":
            if body["pseudo"].lower() in self.c:
                raise cp.Conflit("Ce pseudo n'est pas disponible.")
            m = self.c[body["pseudo"].lower()] = {"pseudo": body["pseudo"], "cle": body["cle"], "jetons": set(), "coffre": None}
            return self._ouvre(m)
        if path in ("/v1/connexion", "/v1/nouveau-mot-de-passe"):
            if self.panne:
                raise cp.Hors("Le serveur de comptes ne répond pas. Réessaie plus tard.")
            m = self.c.get(body["pseudo"].lower())
            if path != "/v1/connexion" and m:
                m["cle"], m["jetons"] = body["cle"], set()
            if m is None or m["cle"] != body["cle"]:
                raise ValueError("Pseudo ou mot de passe incorrect.")
            return self._ouvre(m)
        m = self._moi(token)
        k = m["coffre"]
        if path.startswith("/v1/donnees") and self.vieux:
            raise cp.Absent("Introuvable.")
        if path == "/v1/donnees/etat":
            return {"version": k["version"], "taille": len(k["paquet"]), "le": 0, "cles": dict(k["cles"])} if k else {"version": 0, "taille": 0, "le": None, "cles": None}
        if path == "/v1/donnees/cles":
            a = body.get("action")
            assert set(body) <= {"action", "mdp", "secours"} and all(80 <= len(body[x]) <= 200 for x in ("mdp", "secours") if x in body)
            if a == "creer" and k:
                raise cp.Conflit("Un autre appareil vient d'enregistrer des données.")
            if a in ("creer", "recommencer"):
                self.t += 1000
                m["coffre"] = {"version": self.t, "paquet": "", "cles": {"mdp": body["mdp"], "secours": body["secours"]}}
            else:
                k["cles"].update({x: body[x] for x in ("mdp", "secours") if x in body})
            return {"ok": True}
        if path == "/v1/donnees" and method == "DELETE":
            m["coffre"] = None
            return {"ok": True}
        if path == "/v1/mot-de-passe":
            if m["cle"] != body["ancienne"]:
                raise ValueError("Mot de passe actuel incorrect.")
            m["cle"], m["jetons"] = body["cle"], set()
            if body.get("mdp") and k:
                k["cles"]["mdp"] = body["mdp"]
            return self._ouvre(m)
        if path == "/v1/deconnexion":
            m["jetons"].discard(token)
            return {"ok": True}
        if path == "/v1/moi" and method == "DELETE":
            self.c.pop(m["pseudo"].lower())
            return {"ok": True}
        raise AssertionError(path)

    def brut(self, texte, version, token):
        k = self._moi(token)["coffre"]
        if texte is None:
            return k["paquet"], k["version"]
        self.recu.append(texte)
        if not k or k["version"] != version:
            raise cp.Conflit("Un autre appareil vient d'enregistrer des données.")
        k["paquet"], k["version"] = texte, version + 1
        return "", version + 1


@pytest.fixture
def monde(tmp_path, monkeypatch):
    monkeypatch.setenv("FINANZA_COMPTES", "https://comptes.example.org")
    vrai = cp.hashlib.pbkdf2_hmac
    monkeypatch.setattr(cp.hashlib, "pbkdf2_hmac", lambda h, p, s, n, *a: vrai(h, p, s, min(n, 1000), *a))      # même calcul, moins de tours
    s = Serveur()

    def poste(nom):
        a = create_app(str(tmp_path / nom / "f.db"), lock=False)
        a.state.compte.http, a.state.compte.brut = s.http, s.brut
        c = TestClient(a)
        c.d, c.db = a.state.donnees, a.state.donnees.db
        c.passe = lambda: c.post("/api/compte/donnees/maintenant").json()
        c.noms = lambda: sorted(x["name"] for x in c.get("/api/accounts").json())
        c.etat = lambda: c.get("/api/compte").json()["donnees"]["etat"]
        c.entre = lambda pw=MDP, quoi="connexion", **k: c.post(f"/api/compte/{quoi}", json={"pseudo": "Lea", "password": pw, **k})
        return c
    return s, poste


def _rempli(c):
    """Un ordinateur qui a déjà servi : comptes, opérations, objectif, alerte, banque et plateforme reliées."""
    c.put("/api/profile", json={"name": "Prudence", "country": "BE"})
    liv = c.post("/api/accounts", json={"name": "Livret Secret", "type": "livret", "balance": 98765.43}).json()
    cry = c.post("/api/accounts", json={"name": "Bitpanda", "type": "crypto", "balance": 12}).json()
    c.post("/api/goals", json={"name": "Voyage", "target": 900})
    c.post("/api/alerts", json={"kind": "cours", "source": "bourse", "symbol": "AIR.PA", "dir": "above", "price": 321})
    c.delete("/api/sources/news")
    Vault(c.db).put("ex_" + cry["id"], {"key": "CLE-PLATEFORME", "secret": "SECRET-PLATEFORME"})
    Vault(c.db).put("bank", {"pem": "PEM-DE-LA-BANQUE"})
    Vault(c.db).put("finary", {"client": "app-f", "access": "ACCES-FINARY", "refresh": "SUITE-FINARY", "end": 0})
    Vault(c.db).put("finary_pending", {"state": "en-cours"})
    c.db.kv_set("finary", {"known": [{"key": "pea", "name": "PEA"}], "at": 5, "ok": 5})
    Vault(c.db).put("ibkr", {"token": "JETON-COURTIER", "query": "77"})
    c.db.kv_set("bank", {"app_id": "app-1", "app_name": "Mienne", "sessions": [{"id": "s1", "bank": "Banque X", "accounts": [liv["id"]]}], "pending": {"state": "local"}, "synced_at": 5})
    c.db.kv_set("watch", {"rules": [{"id": "w1", "folder": "C:/Prive"}]})
    c.db.kv_set("sec_pin", {"local": "A"})
    return liv, cry


def test_tout_revient_sur_un_autre_appareil(monde):
    s, poste = monde
    a = poste("a")
    _, cry = _rempli(a)
    r = a.entre(quoi="inscription", accord=True).json()
    assert r["donnees"]["etat"] == "on" and r["donnees"]["error"] is None and not r["donnees"]["note"]
    code = r["code"]
    assert len(code.replace("-", "")) == 24 and "code" not in a.get("/api/compte").json()                       # montré une seule fois
    envoye = "\n".join(s.recu)
    for prive in ("Prudence", "Livret", "98765", "Voyage", "PLATEFORME", "PEM-DE", "ACCES-FINARY", "SUITE-FINARY", "JETON-COURTIER", "Banque X", "AIR.PA", MDP, code, code.replace("-", "")):
        assert prive not in envoye, prive
    b = poste("b")
    b.db.kv_set("sec_pin", {"local": "B"})
    r = b.entre().json()
    assert r["donnees"]["etat"] == "on" and "code" not in r                                                     # aucune question sur un ordinateur neuf
    assert b.noms() == a.noms() == ["Bitpanda", "Livret Secret"] and b.get("/api/goals").json()[0]["name"] == "Voyage"
    assert b.get("/api/profile").json()["name"] == "Prudence" and b.get("/api/wealth").json()["total"] == a.get("/api/wealth").json()["total"]
    assert Vault(b.db).get("ex_" + cry["id"])["secret"] == "SECRET-PLATEFORME" and Vault(b.db).get("bank")["pem"] == "PEM-DE-LA-BANQUE"
    assert Vault(b.db).get("finary")["refresh"] == "SUITE-FINARY" and Vault(b.db).get("ibkr") == {"token": "JETON-COURTIER", "query": "77"}
    assert not Vault(b.db).get("finary_pending") and b.get("/api/finary").json()["on"] and b.get("/api/ibkr").json()["on"]
    assert b.get("/api/bank").json()["configured"] and [x["bank"] for x in b.get("/api/bank").json()["sessions"]] == ["Banque X"]
    assert [x["symbol"] for x in b.get("/api/alerts").json()["rules"] if x["kind"] == "cours"] == ["AIR.PA"]
    assert not next(x for x in b.get("/api/sources").json() if x["id"] == "news")["installed"]
    assert b.get("/api/pages").json() == a.get("/api/pages").json() and b.get("/api/budget/categories").json() == a.get("/api/budget/categories").json()
    # propre à chaque appareil : code, dossiers, connexion bancaire en cours, session du compte
    assert b.db.kv_get("sec_pin") == {"local": "B"} and b.db.kv_get("watch") is None and "pending" not in b.db.kv_get("bank")
    doc = dn.ouvrir(b.d._secret(dn.CLE), "lea", s.c["lea"]["coffre"]["paquet"])
    for u in doc["units"]:
        k = json.loads(u)
        assert not k[0].startswith(("sec_", "sync_", "watch", "backup_")) and not (k[0] == "~coffre" and k[2] in dn.ICI), u
    b.passe()
    a.passe()
    assert len(a.get("/api/compte").json()["donnees"]["appareils"]) == 2


def test_deux_appareils_le_meme_jour(monde, monkeypatch):
    s, poste = monde
    a, b = poste("a"), poste("b")
    liv, _ = _rempli(a)
    a.entre(quoi="inscription", accord=True)
    b.entre()
    ici = [int(time.time())]
    monkeypatch.setattr(dn.time, "time", lambda: ici[0])
    ici[0] += 5
    a.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 50})
    b.put(f"/api/accounts/{liv['id']}", json={"name": "Livret A"})
    b.delete(f"/api/goals/{b.get('/api/goals').json()[0]['id']}")
    envois = len([x for x in s.recu if len(x) > 1000])
    b.passe()
    ici[0] += 5
    assert a.passe()["repris"] > 0
    b.passe()
    assert a.noms() == b.noms() == ["Bitpanda", "Livret A", "PEA"] and a.get("/api/goals").json() == b.get("/api/goals").json() == []
    assert len([x for x in s.recu if len(x) > 1000]) == envois + 2
    n = len(s.recu)
    assert a.passe()["repris"] == 0 and b.passe()["repris"] == 0
    assert all(x == "null" for x in s.recu[n:])                                                                 # plus rien à échanger : rien ne repart
    # un appareil passe pendant que l'autre dépose : personne n'est écrasé
    brut, course = s.brut, []

    def pendant(texte, version, token):
        if texte is not None and not course:
            course.append(1)
            b.passe()
        return brut(texte, version, token)
    ici[0] += 5
    a.post("/api/accounts", json={"name": "D'un côté", "type": "courant", "balance": 1})
    b.post("/api/accounts", json={"name": "De l'autre", "type": "courant", "balance": 2})
    a.app.state.compte.brut = pendant
    a.passe()
    b.passe()
    assert course and a.noms() == b.noms() == ["Bitpanda", "D'un côté", "De l'autre", "Livret A", "PEA"]
    # une clé retirée d'un côté disparaît de l'autre
    ici[0] += 5
    Vault(a.db).drop("bank")
    a.passe()
    b.passe()
    assert Vault(b.db).get("bank") is None


def test_ordinateur_deja_rempli(monde):
    s, poste = monde
    a, b, c = poste("a"), poste("b"), poste("c")
    _rempli(a)
    a.entre(quoi="inscription", accord=True)
    b.post("/api/accounts", json={"name": "Ancien", "type": "courant", "balance": 3})
    assert b.entre().json()["donnees"]["etat"] == "choix" and b.noms() == ["Ancien"]                            # rien ne bouge avant la réponse
    b.passe()
    assert b.noms() == ["Ancien"] and b.post("/api/compte/choix", json={"garder": "x"}).status_code == 422
    assert b.post("/api/compte/choix", json={"garder": "compte"}).json()["donnees"]["etat"] == "on"
    assert b.noms() == a.noms()
    copies = [x for x in b.get("/api/backups").json()["items"] if "restauration" in x["name"]]
    assert copies and b.post(f"/api/backups/{copies[0]['name']}/restore").status_code == 200 and b.noms() == ["Ancien"]      # ce qui était là se retrouve
    c.post("/api/accounts", json={"name": "Portable", "type": "courant", "balance": 4})
    c.entre()
    assert c.post("/api/compte/choix", json={"garder": "ordinateur"}).json()["donnees"]["etat"] == "on"
    a.passe()
    assert a.noms() == c.noms() == ["Portable"] and a.get("/api/goals").json() == []


def test_autre_personne_sur_le_meme_ordinateur(monde):
    s, poste = monde
    a = poste("a")
    _rempli(a)
    a.entre(quoi="inscription", accord=True)
    a.delete("/api/compte/session")
    assert a.d._secret(dn.CLE) is None and a.noms() == ["Bitpanda", "Livret Secret"]                             # la clé part, les données restent
    r = a.post("/api/compte/inscription", json={"pseudo": "Tom", "password": MDP, "accord": True}).json()
    assert r["donnees"]["etat"] == "choix" and r["donnees"]["vide"] and not s.c["tom"]["coffre"]["paquet"]       # celles de Lea ne partent pas chez Tom
    a.post("/api/compte/choix", json={"garder": "compte"})
    assert a.noms() == [] and len(a.get("/api/pages").json()) > 1 and a.get("/api/budget/categories").json()      # un Finanza neuf
    assert a.d._secret(dn.CLE) and Vault(a.db).get("bank") is None
    a.delete("/api/compte/session")
    a.entre()
    a.post("/api/compte/choix", json={"garder": "compte"})
    assert a.noms() == ["Bitpanda", "Livret Secret"]


def test_mot_de_passe_oublie(monde):
    s, poste = monde
    a, b, c = poste("a"), poste("b"), poste("c")
    _rempli(a)
    code = a.entre(quoi="inscription", accord=True).json()["code"]
    neuf = "un tout autre mot de passe"
    assert b.entre(neuf, "code", code="ABCD").json()["donnees"]["etat"] == "secours" and b.noms() == []
    assert b.post("/api/compte/secours", json={"code": "ABCD-EFGH"}).status_code == 422
    assert b.post("/api/compte/secours", json={"code": dn.nouveau_code()}).status_code == 422
    assert b.post("/api/compte/secours", json={"code": code.lower().replace("-", " ")}).json()["donnees"]["etat"] == "on"
    assert b.noms() == ["Bitpanda", "Livret Secret"]
    assert "Reconnecte-toi" in a.passe()["donnees"].get("error", "Reconnecte-toi") and a.get("/api/compte").json()["account"] is None
    assert a.entre(neuf).json()["donnees"]["etat"] == "on"                                                       # le même appareil reprend, sans question
    # déconnecté puis mot de passe remplacé, sur un appareil qui suivait déjà ce compte : le code suffit, et ce qui a changé ici entre-temps part
    a.delete("/api/compte/session")
    a.post("/api/accounts", json={"name": "Ajouté hors ligne", "type": "courant", "balance": 5})
    assert a.entre("un troisième mot de passe", "code", code="ABCD").json()["donnees"]["etat"] == "secours"
    assert a.post("/api/compte/secours", json={"code": code}).json()["donnees"]["etat"] == "on"
    assert b.entre("un troisième mot de passe").json()["donnees"]["etat"] == "on" and b.noms() == a.noms() == ["Ajouté hors ligne", "Bitpanda", "Livret Secret"]
    # nouveau code : l'ancien ne vaut plus
    code2 = b.post("/api/compte/code-secours", json={}).json()["code"]
    assert code2 != code and not b.get("/api/compte").json()["donnees"]["note"] and b.post("/api/compte/code-note", json={}).json()["donnees"]["note"]
    tiers = "encore un autre mot de passe"
    c.entre(tiers, "code", code="ABCD")
    assert c.post("/api/compte/secours", json={"code": code}).status_code == 422
    # plus de code du tout : on repart de cet ordinateur, et les anciens appareils le savent
    r = c.post("/api/compte/secours", json={"recommencer": True}).json()
    assert r["donnees"]["etat"] == "on" and r["code"] not in (code, code2)
    assert b.entre(tiers).json()["donnees"]["etat"] == "choix"


def test_cle_changee_ailleurs(monde):
    s, poste = monde
    a, b = poste("a"), poste("b")
    _rempli(a)
    a.entre(quoi="inscription", accord=True)
    b.entre()
    k = s.c["lea"]
    cle = dn.os.urandom(32)
    k["coffre"] = {"version": k["coffre"]["version"] + 5000, "paquet": "", "cles": {"mdp": dn.enfermer(dn.cle_mdp("lea", MDP), "mdp", "lea", cle), "secours": "x"}}
    b.post("/api/accounts", json={"name": "Neuf", "type": "courant", "balance": 1})
    b.passe()
    assert b.etat() == "cle" and k["coffre"]["paquet"] == "" and "Neuf" in b.noms()                              # rien n'est écrasé avec une vieille clé
    k["coffre"]["paquet"] = dn.fermer(cle, "Lea", {"format": 1, "units": {}})
    a.passe()
    assert a.etat() == "cle"


def test_changer_de_mot_de_passe(monde):
    s, poste = monde
    a, b = poste("a"), poste("b")
    _rempli(a)
    a.entre(quoi="inscription", accord=True)
    b.entre()
    neuf = "le nouveau mot de passe"
    for corps in ({"ancien": "faux mot de passe", "nouveau": neuf}, {"ancien": MDP, "nouveau": "court"}, {"ancien": MDP, "nouveau": MDP}):
        assert a.post("/api/compte/mot-de-passe", json=corps).status_code == 422
    assert a.post("/api/compte/mot-de-passe", json={"ancien": MDP, "nouveau": neuf}).json()["donnees"]["etat"] == "on"
    b.passe()
    assert b.get("/api/compte").json()["account"] is None and b.entre().status_code == 422
    assert b.entre(neuf).json()["donnees"]["etat"] == "on"
    assert poste("c").entre(neuf).json()["donnees"]["etat"] == "on"


def test_retirer_et_supprimer(monde):
    s, poste = monde
    a, b = poste("a"), poste("b")
    _rempli(a)
    a.entre(quoi="inscription", accord=True)
    b.entre()
    assert a.delete("/api/compte/donnees").json()["donnees"]["etat"] == "off" and s.c["lea"]["coffre"] is None
    b.passe()
    assert b.etat() == "off" and b.noms() == a.noms() == ["Bitpanda", "Livret Secret"] and b.get("/api/compte").json()["account"]
    n = len(s.recu)
    assert a.d.run() == 0 and len(s.recu) == n                                                                    # retirées : plus rien ne part
    assert a.post("/api/compte/relier", json={"password": "faux mot de passe"}).status_code == 422
    r = a.post("/api/compte/relier", json={"password": MDP}).json()
    assert r["donnees"]["etat"] == "on" and r["code"]
    a.delete("/api/compte")
    assert "lea" not in s.c and a.etat() == "off" and a.d._secret(dn.CLE) is None and a.noms() == ["Bitpanda", "Livret Secret"]


def test_pannes(monde):
    s, poste = monde
    a, b = poste("a"), poste("b")
    _rempli(a)
    a.entre(quoi="inscription", accord=True)
    s.panne = True
    a.post("/api/accounts", json={"name": "Hors ligne", "type": "courant", "balance": 1})
    assert "ne répond pas" in a.passe()["donnees"]["error"]
    s.panne = False
    assert a.passe()["donnees"]["error"] is None
    # première reprise coupée en route : elle recommence seule
    brut, b.app.state.compte.brut = b.app.state.compte.brut, lambda *x: (_ for _ in ()).throw(cp.Hors("Le serveur de comptes ne répond pas. Réessaie plus tard."))
    assert b.entre().json()["donnees"]["etat"] == "attente" and b.noms() == [] and len(b.get("/api/pages").json()) > 1
    b.app.state.compte.brut = brut
    b.d.run()
    assert b.etat() == "on" and "Hors ligne" in b.noms()


def test_serveur_pas_encore_a_jour(monde):
    s, poste = monde
    s.vieux = True
    a = poste("a")
    r = a.entre(quoi="inscription", accord=True).json()
    assert r["account"]["pseudo"] == "Lea" and r["donnees"]["etat"] == "off" and "code" not in r and "souci" not in r
    assert a.post("/api/compte/relier", json={"password": MDP}).status_code == 422
    assert a.d.run() == 0


def test_cle_illisible_ici(monde, monkeypatch):
    """Base copiée d'un autre PC : une clé que ce PC ne sait pas lire n'est pas une clé supprimée."""
    s, poste = monde
    a, b = poste("a"), poste("b")
    _, cry = _rempli(a)
    a.entre(quoi="inscription", accord=True)
    b.entre()
    n, vrai = "ex_" + cry["id"], Vault.get
    monkeypatch.setattr(Vault, "get", lambda self, x: (_ for _ in ()).throw(ValueError("Clé illisible")) if x == n and self.db is b.db else vrai(self, x))
    b.d._clair = ("", {}, frozenset())
    b.post("/api/accounts", json={"name": "Autre", "type": "courant", "balance": 1})
    b.passe()
    a.passe()
    assert "Autre" in a.noms() and vrai(Vault(a.db), n)["key"] == "CLE-PLATEFORME"


def test_operation_lue_deux_fois(monde):
    """La même opération bancaire, lue par deux appareils avant de se parler, n'est comptée qu'une fois ; la catégorie choisie à la main reste."""
    s, poste = monde
    a, b = poste("a"), poste("b")
    liv, _ = _rempli(a)
    a.entre(quoi="inscription", accord=True)
    b.entre()
    ligne = lambda: [{"date": "2026-12-20", "label": "CB BOULANGERIE", "amount": -4.2}]                          # noqa: E731
    from finanza.budget import Budget
    assert Budget(a.db).add_rows(ligne(), liv["id"]) == Budget(b.db).add_rows(ligne(), liv["id"]) == 1
    t = Budget(b.db)._tx()[0]
    cat = Budget(b.db).categories()[1]["id"]
    Budget(b.db).update(t["id"], {"cat": cat})
    for c in (a, b, a, b):
        c.passe()
    assert len(Budget(a.db)._tx()) == len(Budget(b.db)._tx()) == 1 and Budget(a.db)._tx() == Budget(b.db)._tx()
    assert Budget(a.db)._tx()[0]["cat"] == cat


def test_le_compte_remplace_le_dossier(monde, tmp_path):
    s, poste = monde
    a = poste("a")
    (tmp_path / "partage").mkdir()
    _rempli(a)
    assert a.post("/api/synchro", json={"folder": str(tmp_path / "partage"), "phrase": "une phrase bien longue"}).json()["on"]
    a.entre(quoi="inscription", accord=True)
    assert not a.get("/api/synchro").json()["on"] and a.etat() == "on"
    assert a.post("/api/synchro", json={"folder": str(tmp_path / "partage"), "phrase": "une phrase bien longue"}).status_code == 422


def test_reglage_d_une_version_plus_recente(monde):
    s, poste = monde
    a, b = poste("a"), poste("b")
    _rempli(a)
    a.entre(quoi="inscription", accord=True)
    a.db.kv_set("sync_plus", {"~futur": {"x": 1}})
    a.passe()
    b.entre()
    b.post("/api/accounts", json={"name": "Autre", "type": "courant", "balance": 1})
    b.passe()
    a.passe()
    assert a.db.kv_get("sync_plus") == b.db.kv_get("sync_plus") == {"~futur": {"x": 1}} and "Autre" in a.noms()
    k = s.c["lea"]["coffre"]
    k["paquet"], k["version"] = dn.fermer(a.d._secret(dn.CLE), "lea", {"format": 99, "units": {}}), k["version"] + 1
    assert "plus récente" in a.passe()["donnees"]["error"] and "Autre" in a.noms()


def test_boites_et_code():
    cle, kek = dn.os.urandom(32), dn.os.urandom(32)
    b = dn.enfermer(kek, "mdp", "Lea", cle)
    assert dn.rouvrir(kek, "mdp", "lea", b) == cle and dn.rouvrir(kek, "secours", "lea", b) is None and dn.rouvrir(kek, "mdp", "tom", b) is None
    code = dn.nouveau_code()
    assert dn.cle_code("Lea", code) == dn.cle_code("lea ", code.lower().replace("-", "  ")) and len(set(dn.nouveau_code() for _ in range(50))) == 50
    p = dn.fermer(cle, "Lea", {"format": 1, "units": {}})
    assert dn.ouvrir(cle, "lea", p)["units"] == {}
    for faux in (p[:-8] + "AAAAAAA=", "xx", ""):
        with pytest.raises(dn.Perimee):
            dn.ouvrir(cle, "lea", faux)
    with pytest.raises(dn.Perimee):
        dn.ouvrir(cle, "tom", p)


def test_fusion_au_hasard():
    """Trois appareils ajoutent, changent et suppriment dans tous les sens, parfois à la même seconde : après échange, ils sont identiques."""
    import random

    from finanza.synchro import _dump, fusion, join
    recu = lambda x: {k: (m[1], [x[0][k]] if m[0] is not None else None) for k, m in x[1].items()}                # noqa: E731
    for graine in range(60):
        r, t, app = random.Random(graine), 1000, [({}, {}) for _ in range(3)]
        for _ in range(12):
            t += r.randint(0, 3)
            un, me = app[r.randrange(3)]
            for _ in range(r.randint(0, 4)):
                k = _dump(["k", "d", str(r.randrange(6))])
                if r.random() < .3:
                    un.pop(k, None)
                else:
                    un[k] = r.randrange(4)
            fusion(un, me, {}, t)
            fusion(un, me, recu(app[r.randrange(3)]), t)
        for _ in range(3):
            for x in app:
                for y in app:
                    fusion(x[0], x[1], recu(y), t + 1)
        assert app[0][0] == app[1][0] == app[2][0], graine
    for u in ({'["x"]': [], '["x","l","id","1"]': {"id": "1"}}, {'["x","l","id","1"]': {"id": "1"}, '["x"]': []}):      # liste vide d'un côté, remplie de l'autre
        assert join(u) == {"x": [{"id": "1"}]}


def test_une_simulation_reste_entiere():
    from finanza.synchro import join, split
    data = {"simulateur": {"debut": 1, "cryptos": {"BTC": 1}, "courbe": [1]}, "achat": {"core": "EWLD.PA", "core_pct": 80}}
    units = split(data)
    assert '["simulateur"]' in units and '["achat","d","core"]' in units and join(units) == data      # deux appareils n'en mélangent pas les morceaux
