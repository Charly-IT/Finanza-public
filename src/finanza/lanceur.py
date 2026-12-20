"""Lanceur de la version installée (Windows) : Finanza s'ouvre dans sa propre fenêtre, comme une application.

- Le serveur tourne dans ce même programme ; fermer la fenêtre l'arrête.
- Si Finanza tourne déjà (lancé au démarrage de Windows), la fenêtre s'y connecte simplement.
- --arriere-plan : serveur seul, sans fenêtre (démarrage avec Windows).
- Sans le moteur WebView2 de Windows, repli sur une fenêtre Edge sans barre d'adresse, puis sur le navigateur.
Journal : finanza.log dans le dossier des données."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_ID = "Finanza.Finanza"


def _alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            return bool(json.loads(r.read().decode("utf-8")).get("ok"))
    except Exception:
        return False


def _icon() -> str | None:
    p = Path(sys.executable).resolve().parent / "finanza.ico"
    return str(p) if p.exists() else None


def _serveur(port: int):
    import uvicorn
    cfg = uvicorn.Config("finanza.api:app_factory", factory=True, host="127.0.0.1", port=port,
                         log_config=None, access_log=False)
    return uvicorn.Server(cfg)


def _fenetre(url: str, data: Path) -> bool:
    """Ouvre la fenêtre de l'app et attend qu'elle soit fermée. Faux si WebView2 n'est pas disponible."""
    try:
        import webview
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
    win = webview.create_window("Finanza", url, width=w, height=h, min_size=(380, 560), background_color="#0e0d11")

    def barre_sombre() -> None:                                       # barre de titre sombre, comme l'app
        try:
            import ctypes
            hwnd = int(win.native.Handle.ToInt64())
            v = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(v), ctypes.sizeof(v))
        except Exception as e:                                       # noqa: BLE001
            print("Barre de titre :", e)
    win.events.shown += barre_sombre
    try:
        # private_mode=False : la session reste ouverte d'une fois sur l'autre (le verrou s'applique toujours)
        webview.start(private_mode=False, storage_path=str(data / "fenetre"), icon=_icon())
    except Exception as e:                                           # noqa: BLE001
        print("Fenêtre indisponible :", e)
        return False
    return True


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
    port = int(os.environ.get("FINANZA_PORT", "8780"))
    url = f"http://127.0.0.1:{port}/"
    fond = "--arriere-plan" in sys.argv or "--sans-navigateur" in sys.argv
    from .db import default_data_dir
    data = default_data_dir()
    data.mkdir(parents=True, exist_ok=True)
    log = open(data / "finanza.log", "a", encoding="utf-8", buffering=1)   # pas de console : tout va dans le journal
    sys.stdout = sys.stderr = log

    if _alive(port):                                                  # le serveur tourne déjà : on ouvre juste la fenêtre
        if not fond and not _fenetre(url, data):
            _repli(url)
        return

    srv = _serveur(port)
    if fond:
        srv.run()
        return
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(80):
        if _alive(port):
            break
        time.sleep(0.25)
    if _fenetre(url, data):
        srv.should_exit = True                                        # fenêtre fermée : Finanza s'arrête
        t.join(timeout=5)
    else:
        _repli(url)
        t.join()                                                      # sans fenêtre à nous, le serveur reste en marche


if __name__ == "__main__":
    main()
