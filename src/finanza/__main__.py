"""Lance Finanza : python -m finanza (adresse http://127.0.0.1:8780).

Réglages lus au démarrage : FINANZA_PORT, FINANZA_LISTEN (adresse d'écoute), FINANZA_DATA (dossier des données), FINANZA_HOSTS (noms admis en plus),
FINANZA_CADRES (sites autorisés à l'afficher dans un cadre), FINANZA_COFFRE=pc (clés lisibles par un serveur lancé avant l'ouverture de session)."""
import os

import uvicorn


def main() -> None:
    port = int(os.environ.get("FINANZA_PORT", "8780"))
    host = os.environ.get("FINANZA_LISTEN", "127.0.0.1")
    uvicorn.run("finanza.api:app_factory", factory=True, host=host, port=port)


if __name__ == "__main__":
    main()
