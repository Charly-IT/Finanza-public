"""Lanceur de la version installée (Windows) : démarre Finanza en arrière-plan, sans fenêtre, puis ouvre le navigateur.

Si Finanza tourne déjà, ouvre seulement le navigateur. Journal : finanza.log dans le dossier des données."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.request
import webbrowser


def _alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            return bool(json.loads(r.read().decode("utf-8")).get("ok"))
    except Exception:
        return False


def main() -> None:
    os.environ["FINANZA_INSTALLED"] = "1"
    port = int(os.environ.get("FINANZA_PORT", "8780"))
    url = f"http://127.0.0.1:{port}/"
    if _alive(port):
        webbrowser.open(url)
        return
    from .db import default_data_dir
    d = default_data_dir()
    d.mkdir(parents=True, exist_ok=True)
    log = open(d / "finanza.log", "a", encoding="utf-8", buffering=1)     # pas de console : tout va dans le journal
    sys.stdout = sys.stderr = log

    def open_when_ready() -> None:
        for _ in range(60):
            if _alive(port):
                if "--sans-navigateur" not in sys.argv:
                    webbrowser.open(url)
                return
            time.sleep(0.5)
    threading.Thread(target=open_when_ready, daemon=True).start()
    import uvicorn
    uvicorn.run("finanza.api:app_factory", factory=True, host="127.0.0.1", port=port, log_config=None, access_log=False)


if __name__ == "__main__":
    main()
