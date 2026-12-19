#!/usr/bin/env python3
"""Inicia FAENA AI.
   python run.py                 operación: fecha real, la obra sin movimientos de ejemplo (datos/faena.db)
   python run.py --demo          demo del pitch: fecha simulada 14/12/2026 y guion (datos/faena_demo.db)
   python run.py --demo --reset  recarga los datos de la demo
   python run.py --borrar-operacion   borra la base de operación y la vuelve a crear vacía (pide confirmar)"""
import os
import sys

if "--demo" in sys.argv:
    os.environ["FAENA_ENTORNO"] = "demo"

import uvicorn  # noqa: E402

from faena import config  # noqa: E402

if __name__ == "__main__":
    from faena import semilla
    from faena.db import DB
    from faena.monitor import ejecutar_monitor
    if "--reset" in sys.argv:
        if not config.ES_DEMO:
            sys.exit("--reset solo existe en la demo (python run.py --demo --reset). En operación no se borran datos.")
        db = DB(config.DB_PATH)
        semilla.cargar(db, entorno="demo")
        ejecutar_monitor(db)
        print(f"Datos de demo recargados en {config.DB_PATH}")
    if "--borrar-operacion" in sys.argv and not config.ES_DEMO:
        if input(f"Esto borra TODO lo registrado en {config.DB_PATH}. Escribe BORRAR para seguir: ").strip() == "BORRAR":
            db = DB(config.DB_PATH)
            semilla.cargar(db, entorno="operacion")
            ejecutar_monitor(db)
            print("Base de operación creada de nuevo, sin movimientos.")
    entorno = "DEMO (fecha simulada)" if config.ES_DEMO else "OPERACIÓN (fecha real)"
    print(f"FAENA AI · {entorno} · {config.etiqueta_modo()} · http://localhost:{config.PORT}")
    if config.PLATAFORMA_LAN:
        from faena import acceso_movil
        url = acceso_movil.url_camara()
        print(f"Acceso desde el iPhone (misma wifi): {url or 'sin IP de red local'} · código {config.CODIGO_ACCESO}")
    uvicorn.run("faena.app:app", host=config.HOST, port=config.PORT, log_level="warning")
