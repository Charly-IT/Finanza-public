"""Lance Finanza : python -m finanza (adresse http://127.0.0.1:8780)."""
import os

import uvicorn


def main() -> None:
    port = int(os.environ.get("FINANZA_PORT", "8780"))
    host = os.environ.get("FINANZA_LISTEN", "127.0.0.1")
    uvicorn.run("finanza.api:app_factory", factory=True, host=host, port=port)


if __name__ == "__main__":
    main()
