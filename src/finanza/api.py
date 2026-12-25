"""Serveur local de Finanza : l'interface, le verrou (code, passkey) et l'espace de l'utilisateur (pages, dispositions)."""
from __future__ import annotations

import base64
import html as _html
import json
import urllib.parse
import os
import re
import threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__
from . import donnees
from . import security as sec
from . import support
from .accounts import Accounts, Cards
from .db import Database, default_data_dir
from .onboarding import Onboarding
from .sources import Sources, SourceError
from .backups import Backups
from .budget import Budget, KINDS as BUDGET_KINDS
from .classement import FIND
from .mois import Month
from .goals import Goals, Todo
from .projection import Projection
from .expat import Expat
from .epargne import Savings
from .alerts import Alerts
from .langue import tr
from .watch import Watch
from .bank import Bank
from .vault import Vault, session as on_desktop
from .exchanges import EXCHANGES
from . import updater
from .updater import Updater
from .workspace import Workspace

WEB_DIR = Path(__file__).parent / "web"
COOKIE = "fz_s"


def _hostname(h: str) -> str:
    h = (h or "").strip().lower()
    if h.startswith("["):
        return h[1:h.find("]")] if "]" in h else h
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def host_allowed(h: str, extra: set[str], lan: bool) -> bool:
    """Anti « DNS rebinding » : seules les adresses de ce PC, de Tailscale et, si choisi, du réseau local répondent."""
    n = _hostname(h)
    if n in ("127.0.0.1", "localhost", "::1", "testserver") or n in extra:
        return True
    if n.endswith(".ts.net"):
        return True
    m = re.fullmatch(r"100\.(\d+)\.\d+\.\d+", n)                 # Tailscale : 100.64.0.0/10
    if m and 64 <= int(m.group(1)) <= 127:
        return True
    if lan:
        if re.fullmatch(r"(192\.168|10\.\d+)\.\d+\.\d+", n) or n.endswith(".local"):
            return True
        m = re.fullmatch(r"172\.(\d+)\.\d+\.\d+", n)
        if m and 16 <= int(m.group(1)) <= 31:
            return True
    return False


def create_app(db_path: str, lock: bool = True, background: bool = False, defaults: bool = True) -> FastAPI:
    db = Database(db_path)
    defaults_on = defaults
    from . import defaults
    fresh = defaults_on and defaults.is_fresh(db)
    ws = Workspace(db)
    from .fond import Backdrop
    backdrop = Backdrop(db)
    guard_ = sec.Guard(db)
    upd = Updater(db, busy=lambda: ai.job["state"] in ("download", "verify", "setup", "model"))      # jamais pendant l'installation de l'IA
    acc = Accounts(db)
    src = Sources(db)
    cards = Cards(db)
    onb = Onboarding(db, ws, guard_.configured, acc, cards, src, lambda: None if not serveur_comptes() else bool(compte.compte()))
    bk = Backups(db)
    bud = Budget(db)
    goals = Goals(db, acc)
    proj = Projection(db, acc, src)
    alerts = Alerts(db, acc, src, bud, goals, ws)
    watch = Watch(db, bud, acc)
    if fresh:                                            # première ouverture : tout est réglé d'office
        defaults.seed(db, alerts)
        ws.pages()
    elif defaults_on:
        defaults.upgrade(db)
    bud.convert = src.convert
    bank = Bank(db, acc, bud)
    from .analyse.achat import BuyPlan, pea_ok
    from .analyse.idees import Ideas
    from .analyse.ligne import PEA
    from .analyse.service import Analyse
    from .direct import Direct
    ana, direct = Analyse(db, src), Direct(src)
    ideas = Ideas(db, ana, acc)
    from .compte import Compte, serveur as serveur_comptes
    from .crypto import Crypto
    from .dca import Dca
    from .donnees import Donnees
    from .finary import Finary
    from .ia import LocalAI
    from .ibkr import Ibkr
    from .aides import Aids
    from .impots import Taxes
    from .marches import Markets
    from .mobile import Mobile
    from .paie import Payroll
    from .plan import Plan
    from .simulateur import Simulateur
    from .synchro import Sync
    from .veille import News
    finary, ibkr = Finary(db, acc, src), Ibkr(db, acc, src)
    finary.taken = ibkr.linked                              # lu directement chez le courtier : la copie de Finary ne sert plus
    crypto, simu = Crypto(db, acc, src, ana), Simulateur(db, src)
    crypto.tell = alerts.tell
    acc.after.append(crypto.record)                         # chaque lecture des soldes met à jour les entrées et le prix moyen
    paie, taxes, dca, mobile, ai = Payroll(db), Taxes(db, ws, acc, src, ibkr), Dca(db, acc, ana), Mobile(db), LocalAI(db)
    plan = Plan(db, acc, bud, goals, proj, paie)
    planned = plan.planned
    proj.plan, proj.goals, proj.ages, proj.due = plan, goals, taxes.ages, taxes.due
    expat, savings, todo = Expat(db, src, proj), Savings(db, acc, bud, proj), Todo(db)
    acc.after.append(plan.note)                             # ce que l'on détient avant la paye : de quoi repérer ensuite les achats faits
    news = News(db, src, ws, acc, ana, ai)
    markets = Markets(db, src, ana, acc, ws)
    buys = BuyPlan(db, acc, ana, ideas, plan, ws, fear=lambda: markets.fear()["value"], news=news.mood)
    plan.buys = buys
    sync = Sync(db, Vault(db), bk, ws.bump_rev)
    compte = Compte(db, ws)
    donnees = Donnees(db, Vault(db), bk, compte, sync, ws.bump_rev, neuf=lambda: (defaults.seed(db, alerts), ws.pages()), vu=lambda: upd.last_use)
    finary.fresh = lambda: donnees.run(True)
    aids = Aids(db, ws, paie)
    alerts.taxes, alerts.dca, alerts.ana, alerts.mobile, alerts.bank, alerts.plan = taxes, dca, ana, mobile, bank, plan
    alerts.links = (("Finary", finary.state), ("Interactive Brokers", ibkr.state))
    paie.lang = lambda: ws.profile()["lang"]
    bud.nets, bud.planned = paie.nets, lambda: [o["name"] for o in plan.planned.rows()]
    if defaults_on:
        defaults.upgrade_alerts(db, alerts)
        defaults.upgrade_categories(db, bud, bk.create)
    tasks: list = []                                      # tâches de fond : (fonction, toutes les n secondes), lancées aussi au démarrage
    app = FastAPI(title="Finanza", version=__version__)
    app.state.compte, app.state.donnees, app.state.updater = compte, donnees, upd
    app.state.finary, app.state.ibkr, app.state.simulateur = finary, ibkr, simu
    app.state.sources, app.state.backups, app.state.tasks, app.state.alerts = src, bk, tasks, alerts
    app.state.direct, app.state.crypto = direct, crypto
    tasks.append((bk.auto, 900))
    tasks.append((alerts.check, 900))
    tasks.append((watch.scan, 120))
    tasks.append((bank.sync, 900))
    tasks.append((finary.sync, 300))                       # se limite à une lecture par heure
    tasks.append((ibkr.sync, 1800))                        # et à un relevé par jour
    from . import pays as _pays

    def regles_pays():                                   # lois et taux du pays : dernière version publiée, une fois par jour
        _pays.refresh(db)

    def fiches_paye():
        new, missed = paie.scan(), paie.missed
        if len(new) > 2:
            alerts.tell("Fiches de paye ajoutées", f"{len(new)} fiches lues dans ton dossier.", "#/paie")
        else:
            for f in new:
                alerts.tell("Fiche de paye ajoutée", f"{f['month'][5:]}/{f['month'][:4]} : lue dans ton dossier.", "#/paie")
        if missed:
            alerts.tell("Fiche de paye à vérifier", "Un fichier de ton dossier n'a pas pu être lu.", "#/paie")
        return len(new)

    def soldes_auto():                                   # positions, portefeuilles et plateformes : à jour même sans ouvrir l'app
        acc.refresh(src, ws.profile()["currency"])

    def classement_ia():
        ai.categorize(bud)

    tasks.append((sync.run, 120))
    tasks.append((compte.tick, 3600))                      # ne fait rien sans compte
    tasks.append((donnees.run, 30))                         # donne elle-même le rythme : 90 secondes après un changement, 5 minutes sinon
    tasks.append((simu.tick, 20))                          # ne fait rien sans simulation
    tasks.append((fiches_paye, 60))
    tasks.append((soldes_auto, 300))                       # se limite elle-même à une lecture par demi-heure
    tasks.append((dca.record, 3600))
    tasks.append((classement_ia, 900))
    tasks.append((news.daily, 1800))
    tasks.append((upd.tick, 300))
    acc.after.append(lambda: ana.lines_seen(acc.list(), ibkr.bought()))          # d'où part le seuil de sortie de chaque ligne

    def avis_suivis():                                   # avis des titres suivis ou détenus tenus à jour, 3 par tour
        ana.watch_refresh(held=tuple(h["ticker"] for h in ana.held(acc.list())))

    tasks.append((avis_suivis, 1800))
    tasks.append((ideas.tick, 60))                         # une recherche par jour, à part, pour qui s'en sert
    tasks.append((markets.warm, 3600))                     # relu toutes les six heures au plus
    tasks.append((db.cache_purge, 86400))
    tasks.append((regles_pays, 3600))                       # se limite elle-même à une lecture toutes les 6 heures

    if background:
        ai.autostart()

        def loop():
            import time as _t
            last: dict = {}
            while True:
                for t, every in list(tasks):
                    if _t.time() - last.get(t, 0) < every:
                        continue
                    last[t] = _t.time()
                    try:
                        with upd.calm:
                            t()
                    except Exception as e:                # noqa: BLE001  une tâche en panne n'arrête pas les autres
                        print("Tâche de fond :", t.__name__, e)
                        support.note(f"tâche {t.__name__}", e)
                _t.sleep(30)
        threading.Thread(target=loop, name="finanza-fond", daemon=True).start()
    app.state.workspace, app.state.guard = ws, guard_
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    extra_hosts = {h.strip().lower() for h in os.environ.get("FINANZA_HOSTS", "").split(",") if h.strip()}
    lan = os.environ.get("FINANZA_LAN") == "1"

    def is_local(request: Request) -> bool:
        ip = request.client.host if request.client else ""
        h = request.headers
        return (ip in ("127.0.0.1", "::1", "testclient") and not h.get("x-forwarded-for")
                and _hostname(h.get("host", "")) in ("127.0.0.1", "localhost", "::1", "testserver"))

    def client_ip(request: Request) -> str:
        f = request.headers.get("x-forwarded-for", "")
        return (f.split(",")[0].strip() if f else (request.client.host if request.client else ""))[:60]

    def scheme_of(request: Request) -> str:
        p = request.headers.get("x-forwarded-proto", "")
        if p in ("http", "https"):
            return p
        return "https" if _hostname(request.headers.get("host", "")).endswith(".ts.net") else request.url.scheme

    def rp_of(request: Request) -> tuple[str, str]:
        host = request.headers.get("host", "")
        return _hostname(host), f"{scheme_of(request)}://{host}"

    # Pages autorisées à afficher Finanza dans un cadre (un lanceur d'applications, par exemple). Vide par défaut : personne.
    frames = [o.strip() for o in os.environ.get("FINANZA_CADRES", "").split(",")]
    NOBODY = "'none'"
    frames = " ".join(o for o in frames if re.fullmatch(r"https?://[A-Za-z0-9.-]+(:\d+)?", o)) or NOBODY
    SEC_HEADERS = {
        "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Content-Security-Policy": ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                                    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
                                    f"frame-ancestors {frames}; base-uri 'none'; form-action 'self'; object-src 'none'"),
    }
    if frames != NOBODY:
        del SEC_HEADERS["X-Frame-Options"]                  # ne sait pas nommer une page précise ; frame-ancestors s'en charge
    OPEN = ("/api/health", "/api/auth/", "/api/bank/callback", "/api/eb/callback", "/api/finary/callback")

    @app.middleware("http")
    async def gate(request: Request, call_next):
        path = request.url.path
        if not host_allowed(request.headers.get("host", ""), extra_hosts, lan):
            return Response("Adresse non autorisée.", status_code=421)
        if request.method not in ("GET", "HEAD", "OPTIONS") and path.startswith("/api/"):
            o = request.headers.get("origin")
            if o and _hostname(o.split("://", 1)[-1]) != _hostname(request.headers.get("host", "")):
                return JSONResponse({"detail": "Requête venue d'un autre site : refusée."}, status_code=403)
        if lock and path.startswith("/api/") and not path.startswith(OPEN):
            st = guard_.check(request.cookies.get(COOKIE), request.headers.get("x-fz-bg") == "1") \
                if guard_.configured() else "setup"
            if st != "ok":
                msg = {"setup": "Crée ton code pour protéger Finanza.", "locked": "Finanza est verrouillée."}.get(st, "Déverrouille Finanza.")
                return JSONResponse({"detail": msg, "lock": st}, status_code=401, headers={"Cache-Control": "no-store", "X-Fz-V": __version__})
        if path.startswith("/api/") and path != "/api/health" and request.headers.get("x-fz-bg") != "1":
            import time as _t
            upd.last_use = _t.time()
        try:
            resp = await call_next(request)
        except Exception as exc:                          # noqa: BLE001  gardée pour « Signaler un problème », puis traitée comme avant
            route = request.scope.get("route")
            support.note(f"{request.method} {getattr(route, 'path', '?')}", exc)
            raise
        if path.startswith("/api/"):
            if request.method != "GET" and resp.status_code < 400 and not path.startswith(("/api/auth", "/api/sec")):
                ws.bump_rev()
            resp.headers["X-Fz-Rev"], resp.headers["X-Fz-V"] = str(ws.data_rev()), __version__
            if path != "/api/fond" or resp.status_code != 200:       # la photo de fond change d'adresse à chaque fois : elle peut rester dans le navigateur
                resp.headers["Cache-Control"] = "no-store"
        elif "cache-control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-cache"
        for k, v in SEC_HEADERS.items():
            resp.headers.setdefault(k, v)
        return resp

    def guard(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except KeyError:
            raise HTTPException(404, "Introuvable.")
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except SourceError as exc:
            raise HTTPException(502, str(exc))
        except (TypeError, AttributeError, OverflowError) as exc:      # valeur du mauvais type : refusée, et notée dans le journal
            print("Demande refusée :", getattr(fn, "__qualname__", fn), repr(exc)[:200])
            support.note("demande refusée", exc)
            raise HTTPException(422, "Demande invalide.")

    # --- verrou ------------------------------------------------------------------------------
    def _session(request: Request, method: str) -> JSONResponse:
        guard_.end(request.cookies.get(COOKIE))
        ua = request.headers.get("user-agent", "")
        tok = guard_.new_session(ua, client_ip(request), method)
        guard_.log(method, True, ua, client_ip(request))
        r = JSONResponse({"ok": True})
        r.set_cookie(COOKIE, tok, max_age=sec.MAX_AGE_S, httponly=True, samesite="lax",
                     secure=scheme_of(request) == "https", path="/")
        return r

    def _deny(request: Request, method: str, exc: Exception) -> None:
        guard_.log(method, False, request.headers.get("user-agent", ""), client_ip(request), str(exc)[:80])
        raise HTTPException(401, str(exc))

    @app.get("/api/health")
    def health():
        p = ws.profile()
        return {"ok": True, "version": __version__, "comptes": bool(serveur_comptes()), "lang": p["lang"], "theme": p["theme"],
                "fond": backdrop.info()}

    @app.get("/api/auth/status")
    def auth_status(request: Request):
        rp_id, _ = rp_of(request)
        st = guard_.check(request.cookies.get(COOKIE), True) if guard_.configured() else "setup"
        ip_like = bool(re.fullmatch(r"[\d.]+|[0-9a-f:]+", rp_id))
        return {"enabled": lock, "state": st if lock else "ok", "configured": guard_.configured(), "local": is_local(request),
                "passkey_ok": not ip_like, "passkeys": len(guard_.passkeys(rp_id)), "devices": len(guard_.devices()),
                "blocked_until": guard_.blocked_until(), "idle_s": sec.IDLE_S}

    @app.post("/api/auth/setup")
    def auth_setup(body: dict, request: Request):
        renew = guard_.configured()
        if renew and not (body.get("token") and is_local(request)):
            raise HTTPException(409, "Un code existe déjà.")
        try:
            if renew:
                guard_.renew_pin(str(body.get("pin", "")), str(body["token"]))
            else:
                guard_.set_pin(str(body.get("pin", "")), local=is_local(request))
        except sec.AuthError as exc:
            raise HTTPException(422, str(exc))
        if renew:                                          # prévenu aussi sur le téléphone : si ce n'est pas toi, tu le sais tout de suite
            alerts.tell("Nouveau code", "Le code de Finanza vient d'être remplacé depuis ton PC.", "#/reglages/securite")
        return _session(request, "nouveau code" if renew else "création du code")

    def _forgot(request: Request) -> None:
        if not is_local(request):
            raise HTTPException(403, "Ouvre Finanza sur ton PC pour choisir un nouveau code.")
        if not guard_.configured():
            raise HTTPException(409, "Aucun code créé.")

    @app.post("/api/auth/forgot/options")
    def auth_forgot_options(request: Request):
        _forgot(request)
        return guard_.forgot_options(rp_of(request)[0])

    @app.post("/api/auth/forgot")
    def auth_forgot(body: dict, request: Request):
        _forgot(request)
        try:
            return {"token": guard_.forgot(body, *rp_of(request))}
        except (sec.AuthError, ValueError, KeyError, IndexError, AttributeError) as exc:
            _deny(request, "code oublié", exc if isinstance(exc, sec.AuthError) else sec.AuthError("Passkey refusée."))

    @app.post("/api/auth/pin")
    def auth_pin(body: dict, request: Request):
        try:
            guard_.login_pin(str(body.get("pin", "")))
        except sec.AuthError as exc:
            _deny(request, "code", exc)
        return _session(request, "code")

    @app.post("/api/auth/passkey/options")
    def auth_pk_options(request: Request):
        rp_id, _ = rp_of(request)
        if not guard_.passkeys(rp_id):
            raise HTTPException(404, "Aucun Face ID / Windows Hello enregistré sur cette adresse.")
        return guard_.auth_options(rp_id)

    @app.post("/api/auth/passkey")
    def auth_pk(body: dict, request: Request):
        rp_id, origin = rp_of(request)
        try:
            name = guard_.login_passkey(body, rp_id, origin)
        except (sec.AuthError, ValueError, KeyError, IndexError) as exc:
            _deny(request, "passkey", exc if isinstance(exc, sec.AuthError) else sec.AuthError("Passkey refusée."))
        return _session(request, f"passkey · {name}")

    # App iPhone : Face ID garde sa clé dans le téléphone, Finanza n'en connaît que la partie publique.
    @app.post("/api/auth/device/options")
    def auth_dev_options():
        if not guard_.devices():
            raise HTTPException(404, "Aucun appareil enregistré.")
        return {"challenge": guard_.challenge("dev")}

    @app.post("/api/auth/device")
    def auth_dev(body: dict, request: Request):
        try:
            name = guard_.login_device(body)
        except (sec.AuthError, ValueError, KeyError, IndexError) as exc:
            _deny(request, "Face ID", exc if isinstance(exc, sec.AuthError) else sec.AuthError("Appareil refusé."))
        return _session(request, f"Face ID · {name}")

    @app.post("/api/auth/lock")
    def auth_lock(request: Request):
        guard_.lock(request.cookies.get(COOKIE))
        return {"ok": True}

    @app.post("/api/auth/logout")
    def auth_logout(request: Request):
        guard_.end(request.cookies.get(COOKIE))
        r = JSONResponse({"ok": True})
        r.delete_cookie(COOKIE, path="/")
        return r

    @app.get("/api/sec")
    def sec_info(request: Request):
        rp_id, _ = rp_of(request)
        pks = [{"id": k["id"], "name": k["name"], "rp_id": k["rp_id"], "created": k["created"], "used": k.get("used"),
                "here": k["rp_id"] == rp_id} for k in guard_.passkeys()]
        ip_like = bool(re.fullmatch(r"[\d.]+|[0-9a-f:]+", rp_id))
        devs = [{"id": d["id"], "name": d["name"], "created": d["created"], "used": d.get("used")} for d in guard_.devices()]
        return {"enabled": lock, "rp_id": rp_id, "passkey_ok": not ip_like, "passkeys": pks, "devices": devs,
                "sessions": guard_.list_sessions(request.cookies.get(COOKIE)),
                "log": (db.kv_get("sec_log", []) or [])[:25], "idle_s": sec.IDLE_S}

    @app.put("/api/sec/pin")
    def sec_pin(body: dict, request: Request):
        try:
            guard_.set_pin(str(body.get("pin", "")), str(body.get("current", "")), local=is_local(request))
        except sec.AuthError as exc:
            raise HTTPException(422, str(exc))
        guard_.log("changement du code", True, request.headers.get("user-agent", ""), client_ip(request))
        return {"ok": True}

    @app.post("/api/sec/passkey/options")
    def sec_pk_options(request: Request):
        rp_id, _ = rp_of(request)
        return guard_.reg_options(rp_id)

    @app.post("/api/sec/passkey")
    def sec_pk_add(body: dict, request: Request):
        rp_id, origin = rp_of(request)
        try:
            r = guard_.register(body, rp_id, origin, request.headers.get("user-agent", ""))
        except (sec.AuthError, ValueError, KeyError, IndexError, AttributeError) as exc:
            raise HTTPException(422, str(exc) if isinstance(exc, sec.AuthError) else "Passkey refusée.")
        guard_.log(f"ajout passkey · {r['name']}", True, request.headers.get("user-agent", ""), client_ip(request))
        return r

    @app.delete("/api/sec/passkey/{cid}")
    def sec_pk_del(cid: str):
        guard_.delete_passkey(cid)
        return {"ok": True}

    @app.post("/api/sec/device")
    def sec_dev_add(body: dict, request: Request):
        try:
            r = guard_.add_device(str(body.get("pub", "")), str(body.get("name", "")))
        except (sec.AuthError, ValueError) as exc:
            raise HTTPException(422, str(exc) if isinstance(exc, sec.AuthError) else "Clé d'appareil invalide.")
        guard_.log(f"ajout Face ID · {r['name']}", True, request.headers.get("user-agent", ""), client_ip(request))
        return r

    @app.delete("/api/sec/device/{did}")
    def sec_dev_del(did: str):
        guard_.delete_device(did)
        return {"ok": True}

    @app.delete("/api/sec/session/{sid}")
    def sec_session_del(sid: str, request: Request):
        return {"revoked": guard_.revoke(sid, keep=request.cookies.get(COOKIE))}

    # --- espace de l'utilisateur ---------------------------------------------------------------
    @app.get("/api/rev")
    def rev():
        return {"rev": ws.data_rev()}

    @app.get("/api/pages")
    def pages():
        return ws.pages()

    @app.post("/api/pages")
    def page_add(body: dict):
        return guard(ws.page_add, body)

    @app.get("/api/pages/defaults")
    def pages_defaults_state():
        return {"missing": ws.missing_defaults()}

    @app.post("/api/pages/defaults")
    def pages_defaults():
        return ws.add_defaults()

    @app.put("/api/pages/order")
    def page_order(body: dict):
        return guard(ws.page_order, body.get("ids") or [])

    @app.put("/api/pages/{pid}")
    def page_update(pid: str, body: dict):
        return guard(ws.page_update, pid, body)

    @app.delete("/api/pages/{pid}")
    def page_delete(pid: str):
        r = guard(ws.page_delete, pid)
        cards.drop_page(pid)
        return r

    # --- comptes et soldes ----------------------------------------------------------------------
    def _auto(force: bool = False, only: Optional[str] = None) -> int:
        try:
            return acc.refresh(src, ws.profile()["currency"], force, only)
        except Exception:                                    # noqa: BLE001  une source en panne ne bloque jamais l'affichage
            return 0
    reading: dict = {"lock": threading.Lock(), "run": None}

    def _auto_soon() -> None:
        """Cours du jour, si les derniers datent. La page n'attend pas un service lent : au bout d'une seconde et demie, elle montre
        les derniers soldes connus, puis se met à jour toute seule quand les nouveaux arrivent."""
        with reading["lock"]:
            t = reading["run"]
            if t is None or not t.is_alive():
                if not acc.due():
                    return
                t = reading["run"] = threading.Thread(target=_auto, name="finanza-cours", daemon=True)
                t.start()
        t.join(1.5)

    @app.get("/api/accounts")
    def accounts(archived: bool = False):
        _auto_soon()
        return acc.list(archived)

    @app.post("/api/accounts/refresh")
    def accounts_refresh(body: dict):
        n = _auto(True, body.get("id"))
        return {"updated": n, "accounts": acc.list(True)}

    @app.get("/api/accounts/types")
    def account_types():
        return acc.types()

    @app.post("/api/accounts")
    def account_add(body: dict):
        return guard(acc.add, body)

    @app.get("/api/accounts/{aid}")
    def account_get(aid: str):
        return guard(acc.history, aid)

    @app.put("/api/accounts/{aid}")
    def account_update(aid: str, body: dict):
        return guard(acc.update, aid, body)

    @app.delete("/api/accounts/{aid}")
    def account_delete(aid: str):
        out = guard(acc.delete, aid)
        Vault(db).drop("ex_" + aid)
        return out

    @app.get("/api/exchanges")
    def exchanges_list():
        return EXCHANGES

    @app.post("/api/accounts/{aid}/exchange")
    def account_exchange(aid: str, body: dict):
        """Relie un compte à une plateforme crypto, en lecture seule. La clé est essayée avant d'être gardée."""
        ex = body.get("exchange")
        if not isinstance(ex, str) or ex not in EXCHANGES:
            raise HTTPException(422, "Choisis la plateforme.")
        guard(acc.history, aid)
        creds = {f: str(body.get(f) or "").strip() for f in EXCHANGES[ex]["fields"]}
        if any(not v or len(v) > 2000 for v in creds.values()):
            raise HTTPException(422, "Colle la clé" + (" et le secret." if "secret" in creds else "."))
        if not EXCHANGES[ex]["check"] and not body.get("readonly"):
            raise HTTPException(422, "Confirme que la clé n'a que le droit de consulter.")
        if not src.installed("coingecko"):
            raise HTTPException(422, "Active d'abord la source CoinGecko (cours des cryptos).")
        try:
            src.exchanges.balances(ex, creds)
        except SourceError as e:
            raise HTTPException(422, str(e))
        except ValueError as e:
            raise HTTPException(422, str(e))
        Vault(db).put("ex_" + aid, creds)
        acc.set_exchange(aid, ex)
        _auto(True, aid)
        return acc.history(aid)

    @app.delete("/api/accounts/{aid}/exchange")
    def account_exchange_drop(aid: str):
        guard(acc.set_exchange, aid, None)
        Vault(db).drop("ex_" + aid)
        return acc.history(aid)

    @app.post("/api/accounts/{aid}/balance")
    def account_balance(aid: str, body: dict):
        return guard(acc.set_balance, aid, body)

    @app.delete("/api/accounts/{aid}/balance/{date}")
    def account_balance_delete(aid: str, date: str):
        return guard(acc.delete_balance, aid, date)

    @app.get("/api/performance")
    def performance():
        _auto_soon()
        return acc.performance()

    @app.get("/api/wealth")
    def wealth():
        _auto_soon()
        return acc.wealth()

    # --- sources de données ----------------------------------------------------------------------
    def src_guard(fn, *a):
        try:
            return guard(fn, *a)
        except SourceError as exc:
            raise HTTPException(502, str(exc))

    @app.get("/api/sources")
    def sources():
        return src.list()

    @app.post("/api/sources/{sid}")
    def source_install(sid: str):
        return src_guard(src.install, sid)

    @app.delete("/api/sources/{sid}")
    def source_uninstall(sid: str):
        return guard(src.uninstall, sid)

    @app.post("/api/positions/preview")
    def positions_preview(body: dict):
        """Lit l'export d'un courtier et propose les lignes, avec leur symbole Yahoo."""
        import base64 as _b64
        from .brokers import read_positions, resolve
        try:
            raw = _b64.b64decode(body.get("data") or "", validate=True)
        except Exception:                                 # noqa: BLE001
            raise HTTPException(422, "Fichier illisible.")
        st = guard(read_positions, raw)
        return {**st, "rows": resolve(src, st["rows"]) if src.installed("yahoo") else st["rows"]}

    @app.get("/api/sources/search")
    def source_search(q: str = "", kind: str = "bourse"):
        return src_guard(src.coin_search if kind == "crypto" else src.search, q)

    @app.get("/api/data/{what}")
    def source_data(what: str):
        cur = ws.profile()["currency"]
        fn = {"marches": src.markets, "cryptos": lambda: src.crypto_board(cur), "devises": lambda: src.rates(cur),
              "inflation": src.inflation, "bce": src.ecb_rate, "sentiment": src.fear_greed,
              "crypto-marche": lambda: src.crypto_market(cur)}.get(what)
        if not fn:
            raise HTTPException(404, "Introuvable.")
        return src_guard(fn)

    # --- logos (actions, ETF, cryptos), gardés sur ce PC ------------------------------------------
    from .logos import Logos
    logos = Logos(db, enabled=lambda: src.installed("logos"))

    # --- analyse d'actions, liste de suivi, comparaison à un ETF Monde ------------------------------------
    @app.get("/api/avis/{ticker}")
    def avis_get(ticker: str, refresh: bool = False):
        a = src_guard(ana.avis, ticker, refresh)
        no_pea = ws.profile()["country"] == "FR" and a.get("quote_type") == "EQUITY" and not pea_ok(a["ticker"], a.get("country"))
        return {**a, "off": [x["id"] for x in acc.list() if x["type"] == "bourse" and PEA.search(x["name"])] if no_pea else []}      # comptes où ce titre ne s'achète pas

    @app.get("/api/cours/{ticker}")
    def cours_get(ticker: str, range: str = "1a"):
        return src_guard(ana.chart, ticker, range)

    @app.get("/api/suivi")
    def suivi_list(cours: bool = True):
        return src_guard(ana.watch_list, cours)

    @app.put("/api/suivi/{ticker}")
    def suivi_add(ticker: str, body: dict):
        return src_guard(ana.watch_add, ticker, (body or {}).get("name", ""))

    @app.delete("/api/suivi/{ticker}")
    def suivi_del(ticker: str):
        return src_guard(ana.watch_remove, ticker)

    @app.get("/api/titres")
    def titres_list(cours: bool = True):
        _auto_soon()
        return src_guard(ana.mine, acc.list(), cours)

    @app.get("/api/titres/{ticker}")
    def titre_get(ticker: str):
        """Une ligne détenue : position, seuil de sortie et conseil. Vide si le titre n'est pas détenu."""
        accs, code = acc.list(), ws.profile()["country"]
        name = next((r["name"] for r in ana.held(accs) if r["ticker"] == ticker.upper()), None)
        if name is None:
            return {}
        rate = lambda a: 0.0 if code == "FR" and PEA.search(a["name"]) else pays_.tax_rate(code, "bourse")          # noqa: E731  rien à payer pour vendre dans un PEA
        return src_guard(ana.line, ticker, accs, rate, news.mood(ticker.upper(), name).get("bad"))

    @app.put("/api/titres/{ticker}")
    def titre_save(ticker: str, body: dict):
        guard(ana.line_set, ticker, body or {})
        return titre_get(ticker)

    @app.get("/api/direct")
    def direct_get(s: str = ""):
        return direct.ask(s.split(",")[:80])

    @app.get("/api/idees")
    def ideas_get():
        s = ideas.state(opened=True)
        return ideas.start() if not s["at"] and not s["job"] and not s["error"] and src.installed("yahoo") else s

    @app.post("/api/idees")
    def ideas_start():
        if not src.installed("yahoo"):
            raise HTTPException(422, "La source Yahoo Finance est désactivée.")
        return ideas.start()

    @app.get("/api/plan-achat")
    def buys_get(montant: str = ""):
        _auto_soon()
        if not ideas.state()["at"] and not ideas.error and src.installed("yahoo"):
            ideas.start()                                  # premier plan : la recherche part toute seule
        return src_guard(buys.state, montant)

    @app.put("/api/plan-achat")
    def buys_save(body: dict):
        return guard(buys.save, body)

    # --- marchés : humeur, taux, zone euro, agenda ------------------------------------------------------------
    @app.get("/api/marches/{what}")
    def markets_get(what: str, semaine: str = ""):
        fn = {"peur": markets.fear, "taux": markets.rates, "zone": markets.zone, "epargne": markets.savings, "agenda": lambda: markets.agenda(semaine)}.get(what)
        if not fn:
            raise HTTPException(404, "Introuvable.")
        return src_guard(fn)

    # --- crypto : portefeuille, marché, simulateur (argent fictif) -----------------------------------------
    @app.get("/api/crypto")
    def crypto_wallet():
        _auto_soon()
        return crypto.wallet()

    @app.get("/api/crypto/marche")
    def crypto_market():
        return src_guard(crypto.market)

    @app.get("/api/crypto/fiche/{cid}")
    def crypto_coin(cid: str):
        return src_guard(crypto.coin, cid)

    @app.get("/api/crypto/cours/{cid}")
    def crypto_chart(cid: str, range: str = "1a"):
        return src_guard(crypto.chart, cid, range)

    @app.put("/api/crypto/suivi/{cid}")
    def crypto_watch(cid: str, body: dict):
        return guard(crypto.watch, cid, bool(body.get("on")))

    @app.get("/api/crypto/entrees/{key}")
    def crypto_lots(key: str):
        return guard(crypto.lots, key)

    @app.put("/api/crypto/entrees/{key}")
    def crypto_lot_save(key: str, body: dict):
        return guard(crypto.lot_save, key, body)

    @app.post("/api/crypto/entrees/{key}/simuler")
    def crypto_lot_simulate(key: str, body: dict):
        return src_guard(crypto.lot_simulate, key, body.get("amount"), body.get("fee"), body.get("target"))

    @app.get("/api/simulateur")
    def simu_get():
        return simu.state()

    @app.post("/api/simulateur")
    def simu_start(body: dict):
        return src_guard(simu.start, body)

    @app.put("/api/simulateur")
    def simu_pause(body: dict):
        return guard(simu.pause, bool(body.get("marche")))

    @app.delete("/api/simulateur")
    def simu_drop():
        return simu.drop()

    @app.get("/api/comparaison")
    def comparaison():
        _auto_soon()
        return {**src_guard(ana.compare, acc.list()), "core": buys.share()}

    @app.post("/api/versements/{aid}")
    def versement_add(aid: str, body: dict):
        guard(acc._find, aid)
        guard(ana.flows_set, aid, body)
        return src_guard(ana.compare, acc.list())

    @app.delete("/api/versements/{aid}/{index}")
    def versement_del(aid: str, index: int):
        guard(ana.flows_delete, aid, index)
        return src_guard(ana.compare, acc.list())

    @app.get("/api/logo/{kind}/{ident}")
    def logo(kind: str, ident: str):
        r = logos.get(kind, ident.upper() if kind in ("stock", "isin") else ident.lower())
        if not r:
            raise HTTPException(404, "Pas de logo.")
        return Response(content=r[0], media_type=r[1], headers={"Cache-Control": "private, max-age=604800"})

    # --- cartes des pages ---------------------------------------------------------------------
    @app.get("/api/cards/{pid}")
    def page_cards(pid: str):
        return cards.list(pid)

    @app.post("/api/cards/{pid}")
    def page_card_add(pid: str, body: dict):
        return guard(cards.add, pid, str(body.get("type", "")), ws.pages())

    @app.delete("/api/cards/{pid}/{cid}")
    def page_card_remove(pid: str, cid: str):
        return guard(cards.remove, pid, cid)

    @app.get("/api/layouts")
    def layouts():
        return ws.layouts()

    @app.put("/api/layouts/{page}")
    def layout_save(page: str, body: dict):
        return guard(ws.layout_save, page, body)

    @app.delete("/api/layouts/{page}")
    def layout_reset(page: str):
        return guard(ws.layout_save, page, None)

    @app.get("/api/profile")
    def profile():
        return ws.profile()

    @app.put("/api/profile")
    def profile_save(body: dict):
        return guard(ws.profile_save, body)

    # --- photo de fond du thème Verre ------------------------------------------------------------
    @app.get("/api/fond")
    def backdrop_get():
        raw, kind = guard(backdrop.get)
        return Response(content=raw, media_type=kind, headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @app.put("/api/fond")
    def backdrop_save(body: dict):
        return guard(backdrop.save, body)

    @app.delete("/api/fond")
    def backdrop_delete():
        backdrop.delete()
        return {"ok": True}

    # --- accueil des Réglages ------------------------------------------------------------------
    @app.get("/api/reglages")
    def settings_home():
        """Où en est chaque réglage, en une seule lecture et sans rien demander à Internet."""
        b, sy, copies, steps, cf = bank.state(), sync.state(), bk.list()["items"], onb.status(), compte.state()
        feeds = {n: ("check" if x["lost"] or x["error"] or x["same"] else "on" if x["on"] or x["accounts"] else "") for n, x in (("finary", finary.state()), ("ibkr", ibkr.state()))}
        suit = cf["donnees"]["etat"]
        return {"accounts": len(acc.list()), "banks": [s["bank"] for s in b["sessions"]], "feeds": feeds,
                "bank_check": bool(b["lost"] or b["error"] or b["same"] or any(s["ended"] for s in b["sessions"])),
                "imports": bool(watch.state()["rules"]) or paie.box()["ready"] or paie.state()["watch"]["on"],
                "alerts": any(r["on"] for r in alerts.state()["rules"]), "sources": sum(1 for s in src.list() if s["installed"]),
                "passkeys": len(guard_.passkeys()) + len(guard_.devices()), "backup": copies[0]["at"] if copies else None,
                "sync": sy["on"] or suit == "on", "sync_check": bool(sy.get("error")), "account": (cf["account"] or {}).get("pseudo"),
                "account_check": bool(cf["account"]) and (suit != "on" or bool(cf["donnees"]["error"]) or not cf["donnees"]["note"]),
                "update": upd.known(), "guide": {k: steps[k] for k in ("done", "total", "finished")}}

    # --- mise en route -------------------------------------------------------------------------
    @app.get("/api/onboarding")
    def onboarding():
        return onb.status()

    @app.post("/api/onboarding/start")
    def onboarding_start():
        return onb.start()

    @app.put("/api/onboarding/hidden")
    def onboarding_hidden(body: dict):
        return onb.hide(bool(body.get("hidden")))

    @app.post("/api/onboarding/{sid}")
    def onboarding_act(sid: str, body: dict):
        return guard(onb.act, sid, str(body.get("action", "")))

    # --- mises à jour (GitHub Releases) -------------------------------------------------------
    @app.get("/api/update")
    def update_status(force: bool = False):
        return upd.status(force)

    @app.put("/api/update")
    def update_auto(body: dict):
        return {"auto": upd.auto(bool(body.get("auto")))}

    @app.get("/api/nouveautes")
    def nouveautes():
        """Dernière version dont les nouveautés ont été montrées ; vide si Finanza vient d'une version qui ne les montrait pas."""
        return {"seen": db.kv_get("seen_version", None) or ""}

    @app.post("/api/nouveautes/vu")
    def nouveautes_vu():
        with db.lock:
            db.kv_set("seen_version", __version__)
        return {"ok": True}

    @app.post("/api/update/install")
    def update_install():
        return guard(upd.install)

    # --- budget ----------------------------------------------------------------------------------
    @app.get("/api/budget/abonnements")
    def subs_list():
        return plan.subs.list()

    @app.put("/api/budget/abonnements")
    def subs_edit(body: dict):
        return guard(plan.subs.hide, str(body["hide"])) if body.get("hide") else plan.subs.restore()

    @app.get("/api/budget/analyse")
    def budget_month(month: str = ""):
        return guard(Month(bud, plan.subs).facts, month)

    @app.get("/api/budget/summary")
    def budget_summary(month: str = ""):
        return guard(bud.summary, month)

    @app.get("/api/budget/tx")
    def budget_tx(month: str = "", cat: str = "", q: str = ""):
        return {**bud.list(month, cat, q), "months": bud.months()}

    @app.post("/api/budget/tx")
    def budget_tx_add(body: dict):
        return guard(bud.add, body)

    @app.put("/api/budget/tx/{tid}")
    def budget_tx_update(tid: str, body: dict):
        return guard(bud.update, tid, body)

    @app.delete("/api/budget/tx/{tid}")
    def budget_tx_delete(tid: str):
        guard(bud.delete, tid)
        return {"ok": True}

    @app.post("/api/budget/preview")
    def budget_preview(body: dict):
        r = guard(bud.preview, body)
        if "choose" not in r and not acc.statement_due(str(body.get("account") or ""), r["balance"]):
            r["balance"] = None                              # le relevé ne donne pas de solde, ou le compte en a un plus récent
        return r

    @app.post("/api/budget/import")
    def budget_import(body: dict):
        r = guard(bud.import_, body)
        now = guard(acc.from_statement, str(body.get("account") or ""), r.pop("balance"))
        return r if now is None else {**r, "balance": now}

    @app.get("/api/budget/imports")
    def budget_imports():
        names = {a["id"]: a["name"] for a in acc.list(archived=True)}
        return {"items": [{**i, "account_name": names.get(i["account"], "")} for i in bud.imports()]}

    @app.delete("/api/budget/imports/{iid}")
    def budget_undo(iid: str):
        return {"removed": guard(bud.undo, iid)}

    @app.get("/api/budget/categories")
    def budget_cats():
        return {"items": bud.categories(), "more": bud.more(), "find": FIND, "suggested": bud.suggested(), "kinds": BUDGET_KINDS}

    @app.post("/api/budget/categories")
    def budget_cat_add(body: dict):
        if isinstance(body.get("names"), list):
            return guard(bud.cat_add_many, [str(x) for x in body["names"]])
        return guard(bud.cat_add, body)

    @app.put("/api/budget/categories/{cid}")
    def budget_cat_update(cid: str, body: dict):
        return guard(bud.cat_update, cid, body)

    @app.delete("/api/budget/categories/{cid}")
    def budget_cat_delete(cid: str):
        return guard(bud.cat_delete, cid)

    @app.get("/api/budget/rules")
    def budget_rules():
        return bud.rules()

    @app.post("/api/budget/rules")
    def budget_rule_add(body: dict):
        return guard(bud.rule_add, body)

    @app.delete("/api/budget/rules/{rid}")
    def budget_rule_delete(rid: str):
        return guard(bud.rule_delete, rid)

    @app.post("/api/budget/rules/apply")
    def budget_rules_apply(body: dict):
        return {"applied": bud.apply_rules(fresh=body.get("all") is True)}

    # --- objectifs --------------------------------------------------------------------------------
    @app.get("/api/goals")
    def goals_list():
        return goals.list()

    @app.post("/api/goals")
    def goals_add(body: dict):
        return guard(goals.add, body)

    @app.put("/api/goals/order")
    def goals_order(body: dict):
        return guard(goals.order, body.get("ids") or [])

    @app.put("/api/goals/{gid}")
    def goals_update(gid: str, body: dict):
        return guard(goals.update, gid, body)

    @app.delete("/api/goals/{gid}")
    def goals_delete(gid: str):
        return guard(goals.delete, gid)

    # --- pays : épargne réglementée, fiscalité ------------------------------------------------------
    from . import pays as pays_

    @app.get("/api/pays")
    def pays_list():
        return pays_.countries()

    @app.get("/api/pays/courant")
    def pays_current():
        return pays_.country(ws.profile()["country"])

    # --- plan du mois --------------------------------------------------------------------------------
    @app.get("/api/plan")
    def plan_get():
        return plan.compute()

    @app.put("/api/plan")
    def plan_save(body: dict):
        return guard(plan.save, body)

    @app.get("/api/plan/achats")
    def plan_orders():
        return src_guard(plan.orders)

    @app.put("/api/plan/{sid}")
    def plan_tick(sid: str, body: dict):
        return guard(plan.tick, sid, bool(body.get("done")))

    # --- dépenses planifiées ---------------------------------------------------------------------------
    @app.get("/api/prevues")
    def planned_list():
        return planned.list()

    @app.post("/api/prevues")
    def planned_add(body: dict):
        return guard(planned.add, body)

    @app.put("/api/prevues/{pid}")
    def planned_update(pid: str, body: dict):
        return guard(planned.update, pid, body)

    @app.post("/api/prevues/{pid}/payee")
    def planned_paid(pid: str, body: dict):
        return guard(planned.paid, pid, body)

    @app.delete("/api/prevues/{pid}")
    def planned_delete(pid: str):
        return guard(planned.delete, pid)

    # --- épargne : mouvements et rendement ; liste à faire ------------------------------------------------
    @app.get("/api/epargne/mouvements")
    def savings_moves():
        return savings.moves()

    @app.post("/api/epargne/mouvements")
    def savings_note(body: dict):
        return guard(savings.note, body)

    @app.get("/api/epargne/rendement")
    def savings_yields():
        return savings.yields()

    @app.get("/api/afaire")
    def todo_list():
        return todo.list()

    @app.post("/api/afaire")
    def todo_add(body: dict):
        return guard(todo.add, body)

    @app.put("/api/afaire/{tid}")
    def todo_update(tid: str, body: dict):
        return guard(todo.update, tid, body)

    @app.delete("/api/afaire/{tid}")
    def todo_delete(tid: str):
        return guard(todo.delete, tid)

    @app.get("/api/expatriation")
    def expat_state():
        return guard(expat.state)

    @app.put("/api/expatriation")
    def expat_leave(body: dict):
        guard(expat.leave, body)
        return guard(expat.state)

    @app.post("/api/expatriation")
    def expat_add(body: dict):
        return guard(expat.add, body)

    @app.put("/api/expatriation/{did}")
    def expat_update(did: str, body: dict):
        return guard(expat.update, did, body)

    @app.delete("/api/expatriation/{did}")
    def expat_delete(did: str):
        guard(expat.delete, did)
        return guard(expat.state)

    @app.get("/api/achat/{ticker}")
    def achat(ticker: str, montant: str, compte: str = ""):
        p = ws.profile()
        a = next((x for x in acc.list() if x["id"] == compte), None)
        t = pays_.account_rate(p["country"], a)
        import datetime as _dt
        spent = plan.averages(_dt.date.today().strftime("%Y-%m"))["spent"]
        return src_guard(ana.simulate, ticker, montant, acc.list(), p["currency"], t, compte, spent)

    # --- impôts ------------------------------------------------------------------------------------
    @app.get("/api/impots")
    def impots_get():
        return taxes.calendar()

    @app.put("/api/impots")
    def impots_save(body: dict):
        return guard(taxes.save, body)

    @app.get("/api/impots/enveloppes")
    def impots_compare(depart: str = "5000", mois: str = "200", ans: int = 10, taux: str = ""):
        return guard(taxes.compare, depart, mois, ans, taux)

    @app.get("/api/impots/declaration")
    def impots_report(annee: Optional[int] = None):
        return guard(taxes.report, annee)

    @app.post("/api/impots/lignes")
    def impots_line_add(body: dict):
        return guard(taxes.line_add, body)

    @app.delete("/api/impots/lignes/{rid}")
    def impots_line_delete(rid: str, annee: Optional[int] = None):
        return guard(taxes.line_delete, rid, annee)

    # --- fiches de paye --------------------------------------------------------------------------------
    @app.get("/api/paie")
    def paie_get(request: Request):
        s = paie.state()
        s["box"]["open"] = is_local(request) and on_desktop()      # le bouton « Ouvrir » n'a de sens que devant ce PC
        return s

    @app.get("/api/paie/aide")
    def paie_aid():
        return aids.state()

    @app.put("/api/paie/aide")
    def paie_aid_save(body: dict):
        return aids.save(body)

    @app.post("/api/paie/lire")
    def paie_read(body: dict):
        return guard(paie.read, body or {})

    @app.post("/api/paie")
    def paie_add(body: dict):
        return guard(paie.add, body)

    @app.post("/api/paie/dossier")
    def paie_box():
        """Crée le dossier où déposer ses fiches de paye."""
        return guard(paie.open_box)

    @app.post("/api/paie/dossier/lire")
    def paie_scan():
        return {"added": fiches_paye()}

    @app.post("/api/paie/dossier/ouvrir")
    def paie_show(request: Request):
        box = paie.box()
        if not is_local(request) or not on_desktop() or not box["ready"]:
            raise HTTPException(403, "Ouvre ce dossier depuis le PC où tourne Finanza.")
        os.startfile(box["path"])                               # noqa: S606  un dossier créé par Finanza, jamais un chemin reçu
        return {"ok": True}

    @app.put("/api/paie/dossier")
    def paie_watch(body: dict):
        return guard(paie.watch, body)

    @app.get("/api/paie/{fid}/pdf")
    def paie_pdf(fid: str):
        """La fiche d'origine, affichée dans une page de Finanza et nulle part ailleurs."""
        h = {"Content-Disposition": "inline", "Content-Security-Policy": f"default-src 'none'; frame-ancestors 'self'{'' if frames == NOBODY else ' ' + frames}"}
        if "X-Frame-Options" in SEC_HEADERS:
            h["X-Frame-Options"] = "SAMEORIGIN"
        return Response(guard(paie.pdf, fid), media_type="application/pdf", headers=h)

    @app.put("/api/paie/{fid}")
    def paie_update(fid: str, body: dict):
        return guard(paie.update, fid, body)

    @app.delete("/api/paie/{fid}")
    def paie_delete(fid: str):
        return guard(paie.delete, fid)

    # --- veille et IA locale ---------------------------------------------------------------------------
    @app.get("/api/veille")
    def veille(ticker: str = ""):
        return src_guard(news.company, ticker[:20]) if ticker else src_guard(news.list)

    @app.post("/api/veille/resume")
    def veille_brief():
        return src_guard(news.brief)

    @app.get("/api/ia")
    def ia_status():
        return ai.status()

    @app.put("/api/ia")
    def ia_save(body: dict):
        return guard(ai.save, body)

    @app.post("/api/ia/installer")
    def ia_install(request: Request, body: Optional[dict] = None):
        if not is_local(request):
            raise HTTPException(403, "L'installation se lance depuis le PC où tourne Finanza.")
        return guard(ai.install, str((body or {}).get("model") or ""))

    @app.post("/api/ia/classer")
    def ia_sort():
        return {"done": guard(ai.categorize, bud)}

    # --- achats réguliers -------------------------------------------------------------------------------
    @app.get("/api/dca")
    def dca_list():
        return src_guard(dca.list)

    @app.get("/api/dca/simuler")
    def dca_sim(ticker: str, montant: str, tous: str = "mois", ans: int = 5):
        return src_guard(dca.simulate, ticker, montant, tous, ans)

    @app.post("/api/dca")
    def dca_add(body: dict):
        return src_guard(dca.add, body)

    @app.put("/api/dca/{pid}")
    def dca_update(pid: str, body: dict):
        return src_guard(dca.update, pid, body)

    @app.delete("/api/dca/{pid}")
    def dca_delete(pid: str):
        return src_guard(dca.delete, pid)

    # --- signaler un problème : prépare le rapport, n'envoie rien ---------------------------------------
    @app.get("/api/support")
    def support_report():
        return support.report(ws, src)

    # --- compte Finanza, facultatif ----------------------------------------------------------------------
    @app.get("/api/compte")
    def compte_get():
        return compte.state()

    @app.post("/api/compte/{action}")
    def compte_do(action: str, body: dict):
        f = {"inscription": compte.signup, "connexion": compte.login, "code": compte.reset, "email": compte.email, "mot-de-passe": compte.password,
             "relier": donnees.relier, "choix": donnees.choisir, "secours": donnees.secours, "code-secours": donnees.code, "code-note": donnees.note}.get(action)
        if f is None:
            raise HTTPException(404, "Introuvable.")
        return guard(f, body)

    @app.post("/api/compte/donnees/maintenant")
    def donnees_now():
        n = donnees.run(force=True)
        return {**compte.state(), "repris": n}

    @app.delete("/api/compte/donnees")
    def donnees_off():
        return guard(donnees.retirer)

    @app.get("/api/compte/utilisateurs")
    def compte_users(q: str = "", page: int = 0):
        return guard(compte.utilisateurs, q, max(0, page))

    @app.delete("/api/compte/session")
    def compte_logout():
        return guard(compte.logout)

    @app.delete("/api/compte")
    def compte_delete():
        return guard(compte.delete)

    # --- outils affichés dans le menu --------------------------------------------------------------------
    @app.get("/api/outils")
    def tools_get():
        t = db.kv_get("outils", None) or {}
        if "crypto" not in t and any(a["type"] == "crypto" for a in acc.list()):
            t = {**t, "crypto": True}                       # un compte crypto existe : l'outil se montre tout seul
        return t

    @app.put("/api/outils")
    def tools_save(body: dict):
        with db.lock:
            cur = db.kv_get("outils", None) or {}
            cur.update({str(k)[:20]: bool(v) for k, v in list((body or {}).items())[:30]})
            db.kv_set("outils", cur)
        return tools_get()

    # --- téléphone et synchronisation ----------------------------------------------------------------------
    @app.get("/api/mobile")
    def mobile_get():
        return mobile.state()

    @app.put("/api/mobile")
    def mobile_save(body: dict):
        return guard(mobile.settings, body)

    @app.post("/api/mobile")
    def mobile_add(request: Request, body: dict):
        return guard(mobile.subscribe, body, sec.device_label(request.headers.get("user-agent", "")))

    @app.post("/api/mobile/essai")
    def mobile_test():
        return {"sent": mobile.send("Finanza", tr("Les notifications fonctionnent.", ws.profile()["lang"]), "#/reglages/alertes")}

    @app.delete("/api/mobile/{did}")
    def mobile_del(did: str):
        return mobile.forget(did)

    @app.get("/api/synchro")
    def sync_get():
        return {**sync.state(), "compte": donnees.state()["etat"] == "on"}

    @app.post("/api/synchro/dossier")
    def sync_look(body: dict):
        return guard(sync.look, str((body or {}).get("folder") or ""))

    @app.post("/api/synchro")
    def sync_on(body: dict):
        return guard(sync.enable, body)

    @app.post("/api/synchro/maintenant")
    def sync_now():
        return {"taken": sync.run(), **sync.state()}

    @app.delete("/api/synchro")
    def sync_off():
        return sync.disable()

    # --- projection et règles de calcul ------------------------------------------------------------
    @app.get("/api/projection")
    def projection(years: int = 0, until: str = ""):
        return guard(proj.compute, years if 1 <= years <= 50 else None, until or None)

    @app.post("/api/projection/et-si")
    def projection_try(body: dict):
        return guard(proj.attempt, body)

    @app.put("/api/projection")
    def projection_save(body: dict):
        return guard(proj.save, body)

    # --- banque (Enable Banking) -----------------------------------------------------------------
    @app.get("/api/bank")
    def bank_state():
        return bank.state()

    @app.post("/api/bank/config")
    def bank_config(body: dict):
        return guard(bank.config, body)

    @app.delete("/api/bank/config")
    def bank_forget():
        return bank.forget()

    @app.post("/api/bank/resume")
    def bank_resume():
        """Reprend la liaison déjà faite sur ce PC par une autre installation, à la demande de l'utilisateur."""
        return guard(bank.resume)

    @app.get("/api/bank/banks")
    def bank_banks(country: str = "FR"):
        return guard(bank.banks, country)

    @app.post("/api/bank/start")
    def bank_start(body: dict):
        return guard(bank.start, body)

    @app.post("/api/bank/finish")
    def bank_finish(body: dict):
        """Adresse de la page de retour collée par l'utilisateur."""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(str(body.get("url") or "")).query)
        if q.get("error"):
            raise HTTPException(422, "La banque n'a pas donné son accord : recommence la connexion.")
        return guard(bank.finish, (q.get("code") or [""])[0], (q.get("state") or [""])[0])

    @app.get("/api/eb/callback")                           # adresse des premières versions, encore enregistrée dans des applications Enable Banking
    @app.get("/api/bank/callback")
    def bank_callback(code: str = "", state: str = "", error: str = ""):
        """Retour automatique depuis la banque (via la page du projet). Protégé par l'état à usage unique."""
        to = bank.origin()
        try:
            if error:
                raise ValueError("La banque n'a pas donné son accord.")
            bank.finish(code, state)
            msg, ok = "Banque reliée. Tu peux fermer cet onglet et revenir dans Finanza.", True
        except ValueError as e:
            msg, ok = str(e), False
        return _back(msg, ok, to + "/#/reglages/banque")

    def _back(msg: str, ok: bool, to: str) -> Response:
        """Page de retour d'un service, ouverte dans le navigateur. Dans la fenêtre de l'app Windows, on revient tout de suite à Finanza."""
        lang = ws.profile()["lang"]
        html = (f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Finanza</title>"
                f"<body style='font:16px system-ui;background:#111;color:#eee;display:grid;place-items:center;height:90vh;text-align:center'>"
                f"<div><p style='font-size:20px'>{'✓' if ok else '✕'}</p><p>{_html.escape(tr(msg, lang))}</p><p><a style='color:#c9a0e0' href='{_html.escape(to, True)}'>{tr('Ouvrir Finanza', lang)}</a></p></div>"
                + ("<script>if(window.__TAURI_INTERNALS__||window.__TAURI__)location.replace(document.querySelector('a').href)</script>" if ok else ""))
        return Response(html, media_type="text/html")

    @app.post("/api/bank/same")
    def bank_same(body: dict):
        return guard(bank.same, body)

    @app.post("/api/bank/sync")
    def bank_sync():
        return {**guard(bank.sync, True), **bank.state()}

    @app.delete("/api/bank/sessions/{sid}")
    def bank_remove(sid: str):
        return guard(bank.remove, sid)

    # --- Finary et Interactive Brokers, en lecture seule ------------------------------------------
    @app.get("/api/finary")
    def finary_state():
        return finary.state()

    @app.post("/api/finary/start")
    def finary_start(body: dict):
        return guard(finary.start, body)

    @app.get("/api/finary/callback")
    def finary_callback(code: str = "", state: str = "", error: str = ""):
        """Retour de Finary dans le navigateur. Protégé par l'état à usage unique."""
        to = finary.origin() + "/#/reglages/finary"
        try:
            if error or not code:
                raise ValueError("Finary n'a pas donné son accord.")
            finary.finish(code, state)
            return _back("Finary est relié. Tu peux fermer cet onglet et revenir dans Finanza.", True, to)
        except (ValueError, SourceError) as e:
            return _back(str(e), False, to)

    @app.post("/api/finary/sync")
    def finary_sync():
        return guard(finary.sync, True)

    @app.post("/api/finary/again")
    def finary_again(body: dict):
        """Un compte supprimé ici revient."""
        guard(finary.again, str(body.get("key") or ""))
        return guard(finary.sync, True)

    @app.delete("/api/finary")
    def finary_forget():
        return finary.forget()

    @app.get("/api/ibkr")
    def ibkr_state():
        return ibkr.state()

    @app.put("/api/ibkr")
    def ibkr_config(body: dict):
        return guard(ibkr.config, body)

    @app.post("/api/ibkr/file")
    def ibkr_file(body: dict):
        try:
            raw = base64.b64decode(str(body.get("data") or ""), validate=True)
        except ValueError:
            raise HTTPException(422, "Fichier illisible.")
        return guard(ibkr.upload, raw)

    @app.post("/api/ibkr/sync")
    def ibkr_sync():
        return guard(ibkr.sync, True)

    @app.delete("/api/ibkr")
    def ibkr_forget():
        return ibkr.forget()

    @app.post("/api/feeds/same")
    def feed_same(body: dict):
        """Réponse à « est-ce le même compte ? »."""
        return {"gone": guard(_feed_same, str(body.get("id") or ""), str(body.get("old") or ""))}

    def _feed_same(new: str, old: str):
        gone = acc.same(new, old)
        if gone:
            bud.move(new, old)
        return gone

    # --- dossier surveillé ----------------------------------------------------------------------
    @app.get("/api/watch")
    def watch_state():
        return watch.state()

    @app.post("/api/watch/preview")
    def watch_preview(body: dict):
        return guard(watch.preview, body)

    @app.post("/api/watch")
    def watch_add(body: dict):
        return guard(watch.add, body)

    @app.post("/api/watch/scan")
    def watch_scan():
        return {"added": watch.scan(), **watch.state()}

    @app.delete("/api/watch/{rid}")
    def watch_delete(rid: str):
        return guard(watch.delete, rid)

    # --- alertes ----------------------------------------------------------------------------------
    @app.get("/api/alerts")
    def alerts_state():
        return alerts.state()

    @app.put("/api/alerts")
    def alerts_settings(body: dict):
        return alerts.settings(body)

    @app.post("/api/alerts")
    def alerts_add(body: dict):
        return guard(alerts.add, body)

    @app.post("/api/alerts/test")
    def alerts_test():
        return alerts.test()

    @app.post("/api/alerts/check")
    def alerts_check():
        return {"fired": alerts.check(), **alerts.state()}

    @app.put("/api/alerts/{rid}")
    def alerts_update(rid: str, body: dict):
        return guard(alerts.update, rid, body)

    @app.delete("/api/alerts/{rid}")
    def alerts_delete(rid: str):
        return guard(alerts.delete, rid)

    # --- sauvegardes -------------------------------------------------------------------------------
    @app.get("/api/backups")
    def backups():
        return bk.list()

    @app.post("/api/backups")
    def backup_now():
        guard(bk.create)
        return bk.list()

    @app.post("/api/backups/{name}/restore")
    def backup_restore(name: str):
        return guard(bk.restore, name)

    @app.delete("/api/backups/{name}")
    def backup_delete(name: str):
        return guard(bk.delete, name)

    @app.get("/api/export")
    def export():
        import datetime as _dt
        body = json.dumps(bk.export(), ensure_ascii=False, indent=1)
        fn = f"finanza-export-{_dt.date.today().isoformat()}.json"
        return Response(body, media_type="application/json; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{fn}"'})

    @app.post("/api/import")
    def import_(body: dict):
        return guard(bk.import_, body)

    # --- fichiers de l'interface ---------------------------------------------------------------
    @app.get("/", include_in_schema=False)
    def index():
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        html = re.sub(r'(src|href)="([\w.-]+\.(?:js|css))(?:\?v=[^"]*)?"', lambda m: f'{m.group(1)}="{m.group(2)}?v={__version__}"', html)
        return Response(html, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})

    @app.get("/sw.js", include_in_schema=False)
    def service_worker():
        js = (WEB_DIR / "sw.js").read_text(encoding="utf-8").replace("__VERSION__", __version__)
        return Response(js, media_type="application/javascript", headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=WEB_DIR), name="web")
    return app


def app_factory() -> FastAPI:  # uvicorn --factory
    d = default_data_dir()
    d.mkdir(parents=True, exist_ok=True)
    app = create_app(str(d / "finanza.db"), lock=os.environ.get("FINANZA_LOCK", "on") != "off", background=True)
    updater.COURANT = app.state.updater
    donnees.COURANT = app.state.donnees
    return app
