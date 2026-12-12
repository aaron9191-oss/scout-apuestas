# -*- coding: utf-8 -*-
"""
Refresco rápido de las surebets: descarga solo la API de surebets y escribe docs/surebets.json (unos 30 s).
Lo usa el workflow «rapido.yml» cada ~10 min para que la pestaña Surebets no muestre datos de hace una hora.
Sale con código 1 si la fuente no respondió (así no se publica nada vacío encima de la última versión buena).
"""
import json
import os
import sys

from storage_and_logger import get_logger
import surebets_feed


def main():
    log = get_logger("surebets")
    web = surebets_feed.para_web(log)
    if web is None:
        log.error("Sin datos de surebets: no se publica nada")
        return 1
    carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs")
    os.makedirs(carpeta, exist_ok=True)
    with open(os.path.join(carpeta, "surebets.json"), "w", encoding="utf-8") as fh:
        json.dump(web, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"surebets.json: {len(web['r'])} surebets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
