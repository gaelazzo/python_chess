"""Starts the catalog service.

    python -m catalogo.avvia <configuration file>

from the root of the repository (default configuration: catalogo/dati/config.json).
It serves with waitress, at the host and port of the configuration.
"""
import os
import sys

from waitress import serve

from .servizio import carica_config, crea_app


def main(argv):
    percorso = argv[1] if len(argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                          "dati", "config.json")
    cfg = carica_config(percorso)
    os.makedirs(os.path.dirname(cfg["database"]), exist_ok=True)
    app = crea_app(cfg)
    print(f"Catalog on http://{cfg['host']}:{cfg['porta']}/api/ (database {cfg['database']})")
    serve(app, host=cfg["host"], port=int(cfg["porta"]))


if __name__ == "__main__":
    main(sys.argv)
