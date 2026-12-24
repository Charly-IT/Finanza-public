"""Lanceur de la version installée (Windows) : Finanza s'ouvre dans sa propre fenêtre, comme une application.

- La fenêtre s'ouvre tout de suite, le serveur la rejoint quand il est prêt. Ce sont deux processus : une mise à jour remplace le
  serveur sans toucher à la fenêtre.
- Le serveur lancé avec la fenêtre s'arrête avec elle. Celui du démarrage de Windows (--arriere-plan) reste, et la fenêtre s'y connecte.
- Relancer Finanza quand sa fenêtre est ouverte la ramène devant.
- Sans le moteur WebView2 de Windows, repli sur une fenêtre Edge sans barre d'adresse, puis sur le navigateur.
Journal : finanza.log dans le dossier des données."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from . import donnees, fenetres, updater

APP_ID = "Finanza.Finanza"
SANS = "sans-fenetre"                             # déposé dans le dossier des fenêtres : pas de WebView2, le serveur reste en marche
PAGE = """<!doctype html><meta charset="utf-8"><title>Finanza</title><style>
html, body { height: 100%; margin: 0; background: #0e0d11; color: #a9a4b3; font: 15px/1.55 "Segoe UI", sans-serif; }
body { display: grid; place-content: center; justify-items: center; gap: 22px; text-align: center; }
b { width: 60px; height: 60px; border-radius: 18px; background: #cfa6df; display: grid; place-items: center; }
svg { width: 36px; height: 36px; fill: none; stroke: #1b1320; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
i { width: 96px; height: 2px; border-radius: 2px; overflow: hidden; background: #26232d; opacity: 0; animation: voir .4s 1.2s forwards; }
i::after { content: ""; display: block; width: 40%; height: 100%; border-radius: 2px; background: #cfa6df; animation: va 1.3s infinite ease-in-out; }
p { margin: 0; max-width: 460px; padding: 0 24px; user-select: text; overflow-wrap: anywhere; }
@keyframes voir { to { opacity: 1 } } @keyframes va { from { transform: translateX(-100%) } to { transform: translateX(250%) } }
</style><b><svg viewBox="0 0 24 24"><polyline points="3 16 9 10 13 14 21 6"/><polyline points="15 6 21 6 21 12"/></svg></b>"""


def _ecoute(port: int) -> bool:
    """Un serveur tient ce port. Windows met deux secondes à répondre qu'un port est fermé : on n'attend pas."""
    try:
        socket.create_connection(("127.0.0.1", port), 0.2).close()
        return True
    except OSError:
        return False


def _version(port: int) -> str:
    """Version du serveur qui répond sur ce port ; vide s'il n'y en a pas."""
    if not _ecoute(port):
        return ""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as r:
            h = json.loads(r.read().decode("utf-8"))
            return str(h.get("version") or "?") if h.get("ok") else ""
    except Exception:                                                # noqa: BLE001
        return ""


def _icon() -> str | None:
    p = updater.MOTEUR / "finanza.ico"
    return str(p) if p.exists() else None


def _lance(*args: str) -> subprocess.Popen:
    """Un autre processus Finanza, sans console, qui ne dépend pas de celui-ci."""
    return subprocess.Popen([sys.executable, "-m", "finanza.lanceur", *args], cwd=Path(sys.executable).parent,
                            creationflags=0x00000008 | 0x00000200, close_fds=True)


# --- le serveur ------------------------------------------------------------------------------------------
def _fond(port: int, data: Path, args: list[str]) -> None:
    import uvicorn
    if "--releve" in args:                                            # la nouvelle version, chargée d'avance, attend que l'ancienne rende la place
        args.remove("--releve")
        from . import api                                             # noqa: F401
        (data / "maj" / "prete").touch()
        fin = time.time() + 30
        while not (data / "maj" / "libre").exists() and time.time() < fin:
            time.sleep(0.02)
        (data / "maj" / "libre").unlink(missing_ok=True)
    elif _version(port):                                              # déjà en marche
        return
    srv = uvicorn.Server(uvicorn.Config("finanza.api:app_factory", factory=True, host="127.0.0.1", port=port, log_config=None,
                                        access_log=False, timeout_graceful_shutdown=5))
    suite: list = []

    def arret(quoi: str) -> bool:                                     # « relais », « arret » ou « fermé »
        suivant = _releve(data, args) if quoi == "relais" else None
        if quoi == "relais" and not suivant:                          # la nouvelle version ne se charge pas : celle-ci continue, sans coupure
            _remet(data)
            return False
        suite.append((quoi, suivant))
        srv.should_exit = True
        return True

    def suit() -> None:                                               # le serveur d'une fenêtre s'arrête quand il n'y en a plus
        while True:
            time.sleep(1)
            if (data / fenetres.DIR / SANS).exists():
                (data / fenetres.DIR / SANS).unlink(missing_ok=True)
                args.remove("--avec-fenetre")
                return
            if not fenetres.ouvertes(data):
                arret("fermé")
                return
    updater.RELAIS = arret
    if "--avec-fenetre" in args:
        threading.Thread(target=suit, daemon=True).start()
    srv.run()
    quoi, suivant = suite[0] if suite else ("", None)
    if quoi == "relais":
        _verifie(port, data, args, suivant)
    elif quoi == "fermé" and updater.COURANT:
        if donnees.COURANT and not fenetres.session_finit():
            with contextlib.suppress(Exception):                      # une panne ici ne retient pas la fermeture
                donnees.COURANT.en_partant()
        updater.COURANT.at_close()
    os._exit(0)


def _releve(data: Path, args: list[str]) -> subprocess.Popen | None:
    """Lance la nouvelle version à côté de celle-ci et attend qu'elle soit chargée : la coupure dure moins d'une seconde.
    Rien si elle ne se charge pas."""
    prete = data / "maj" / "prete"
    prete.parent.mkdir(exist_ok=True)
    prete.unlink(missing_ok=True)
    (data / "maj" / "libre").unlink(missing_ok=True)
    p, fin = _lance(*args, "--releve"), time.time() + 60
    while not prete.exists() and p.poll() is None and time.time() < fin:
        time.sleep(0.05)
    if prete.exists():
        prete.unlink(missing_ok=True)
        return p
    p.kill()
    p.wait(10)
    return None


def _verifie(port: int, data: Path, args: list[str], suivant: subprocess.Popen) -> None:
    """La place est libre : la nouvelle version doit répondre. Sinon l'ancienne revient."""
    v, fin = updater.on_disk(), time.time() + 120
    (data / "maj" / "libre").touch()
    while time.time() < fin:
        if _version(port) == v or suivant.poll() == 0:                # 0 : la fenêtre a été fermée entre-temps, il s'est arrêté avec elle
            return
        if suivant.poll() is not None:
            break
        time.sleep(0.1)
    suivant.kill()
    suivant.wait(10)
    _remet(data)
    _lance(*args)


def _remet(data: Path) -> None:
    """La nouvelle version ne démarre pas : l'ancienne, gardée à côté, reprend sa place, et cette version-là n'est plus proposée."""
    v, app = updater.on_disk(), Path(__file__).resolve().parents[1]
    print("La version", v, "ne démarre pas : retour à la précédente.")
    (data / "maj" / "refusee.txt").write_text(v, encoding="utf-8")
    avant, ko = app.parent / "app-avant", app.parent / "app-ko"
    for _ in range(40):                                               # un antivirus peut encore lire ces fichiers
        try:
            if avant.exists():
                shutil.rmtree(ko, ignore_errors=True)
                if app.exists():
                    app.rename(ko)
                avant.rename(app)
            break
        except OSError:
            time.sleep(0.5)


# --- la fenêtre ------------------------------------------------------------------------------------------
def _fenetre(url: str, port: int, data: Path, serveur: subprocess.Popen | None, reduite: bool = False) -> bool:
    """Ouvre la fenêtre de l'app et attend qu'elle soit fermée. serveur : celui qui vient d'être lancé, pas encore prêt.
    Faux si WebView2 n'est pas disponible."""
    try:
        import webview
        from webview.platforms import winforms
        if winforms.renderer != "edgechromium":                       # sinon ce serait l'ancien moteur d'Internet Explorer
            raise RuntimeError("WebView2 n'est pas installé")
    except Exception as e:                                           # noqa: BLE001
        print("Fenêtre indisponible :", e)
        return False
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)   # icône à part dans la barre des tâches
    except Exception:                                                # noqa: BLE001
        pass
    w, h = 1280, 840
    try:                                                              # pas plus grand que l'écran (portables)
        s = webview.screens[0]
        w, h = min(w, int(s.width * 0.9)), min(h, int(s.height * 0.85))
    except Exception:                                                # noqa: BLE001
        pass
    webview.settings["ALLOW_DOWNLOADS"] = True                         # export des données (Réglages › Sauvegarde)
    win = webview.create_window("Finanza", None if serveur else url, html=PAGE + "<i></i>" if serveur else None, width=w, height=h,
                                min_size=(380, 560), background_color="#0e0d11", minimized=reduite)

    def barre_sombre() -> None:                                       # barre de titre sombre, comme l'app
        try:
            import ctypes
            hwnd = int(win.native.Handle.ToInt64())
            v = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v), ctypes.sizeof(v))
        except Exception as e:                                       # noqa: BLE001
            print("Barre de titre :", e)
    win.events.shown += barre_sombre

    def entre() -> None:                                              # l'app prend la place de la page d'ouverture dès que le serveur répond
        if not serveur:
            return
        if _attend(port, serveur):
            win.run_js(f"location.replace('{url}')")
        else:
            win.load_html(PAGE + f"<p>{_panne(data)}</p>")
    try:
        # private_mode=False : la session reste ouverte d'une fois sur l'autre (le verrou s'applique toujours)
        webview.start(entre, private_mode=False, storage_path=str(data / "fenetre"), icon=_icon())
    except Exception as e:                                           # noqa: BLE001
        print("Fenêtre indisponible :", e)
        return False
    return True


def _attend(port: int, serveur: subprocess.Popen, delai: float = 90) -> bool:
    """Attend que le serveur réponde. Faux s'il s'arrête ou n'arrive pas (le premier lancement est long : l'antivirus lit tout)."""
    fin = time.time() + delai
    while time.time() < fin:
        if _version(port):
            return True
        if serveur.poll() is not None:
            return bool(_version(port))
        time.sleep(0.1)
    return False


def _panne(data: Path) -> str:
    from .langue import tr
    langue = "fr"
    try:
        from .db import Database
        langue = (Database(data / "finanza.db").kv_get("profile", None) or {}).get("lang") or "fr"
    except Exception:                                                # noqa: BLE001  la base est peut-être ce qui ne va pas
        pass
    t = [tr("Finanza ne démarre pas. Redémarre ton PC, puis réessaie.", langue), tr("Si ça continue, ce journal dit pourquoi :", langue)]
    return "<br>".join(t) + f"<br><br>{data / 'finanza.log'}"


def _repli(url: str) -> None:
    edge = shutil.which("msedge") or next((p for p in (
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")) if os.path.exists(p)), None)
    if edge:
        subprocess.Popen([edge, f"--app={url}"])
    else:
        webbrowser.open(url)


def main() -> None:
    os.environ["FINANZA_INSTALLED"] = "1"
    port, args = int(os.environ.get("FINANZA_PORT", "8780")), sys.argv[1:]
    from .db import default_data_dir
    data = default_data_dir()
    data.mkdir(parents=True, exist_ok=True)
    log = open(data / "finanza.log", "a", encoding="utf-8", buffering=1)   # pas de console : tout va dans le journal
    sys.stdout = sys.stderr = log
    if "--arriere-plan" in args or "--sans-navigateur" in args:
        return _fond(port, data, args)

    reduite = "--reduite" in args                                     # après une mise à jour : la fenêtre n'était pas devant, elle n'y passe pas
    for p in fenetres.ouvertes(data):                                 # déjà ouverte, ou en train de s'ouvrir : une seule suffit
        for _ in range(40):
            if reduite or fenetres.devant(p):
                return
            time.sleep(0.25)
    url = f"http://127.0.0.1:{port}/"
    fenetres.ouvre(data)
    try:
        serveur = None
        if not _version(port):
            (data / fenetres.DIR / SANS).unlink(missing_ok=True)
            serveur = _lance("--arriere-plan", "--avec-fenetre")
        if not _fenetre(url, port, data, serveur, reduite):
            (data / fenetres.DIR / SANS).touch()
            if serveur:
                _attend(port, serveur)
            _repli(url)
            time.sleep(3)                                             # le temps que le serveur sache qu'il reste seul
    finally:
        fenetres.ferme(data)


if __name__ == "__main__":
    main()
