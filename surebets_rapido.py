# -*- coding: utf-8 -*-
"""
Refresco rápido: descarga solo surebets y apuestas al medio y escribe docs/surebets.json y docs/middles.json (~1 min).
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
    carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs")
    os.makedirs(carpeta, exist_ok=True)
    hechos = 0
    for producto, archivo in surebets_feed.PRODUCTOS.items():
        web = surebets_feed.para_web(producto, log)
        if web is None:
            log.error("Sin datos de %s: se conserva la última versión publicada", producto)
            continue
        with open(os.path.join(carpeta, archivo), "w", encoding="utf-8") as fh:
            json.dump(web, fh, ensure_ascii=False, separators=(",", ":"))
        print(f"{archivo}: {len(web['r'])} registros")
        hechos += 1
    return 0 if hechos else 1


if __name__ == "__main__":
    sys.exit(main())
