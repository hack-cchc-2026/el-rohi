#!/usr/bin/env python3
"""Inicia ROHI en http://localhost:8000 (puerto en ROHI_PORT).
   /agente   el agente del recorrido: sube el video y ve el plan y los pasos en vivo
   /camara   sube el video del recorrido desde el celular
   /inventario  los recorridos analizados y su comparación"""
import uvicorn

from rohi import config

if __name__ == "__main__":
    print(f"ROHI · {config.etiqueta_vision()} · http://localhost:{config.PORT}/agente")
    if config.PLATAFORMA_LAN:
        from rohi import acceso_movil
        url = acceso_movil.url_camara()
        print(f"Acceso desde el celular (misma wifi): {url or 'sin IP de red local'} · código {config.CODIGO_ACCESO}")
    uvicorn.run("rohi.app:app", host=config.HOST, port=config.PORT, log_level="warning")
