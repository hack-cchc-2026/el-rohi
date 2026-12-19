#!/usr/bin/env python3
"""Inicia FAENA Dataset Studio en http://127.0.0.1:9100 (solo este Mac)."""
import uvicorn

from app import config

if __name__ == "__main__":
    print(f"FAENA Dataset Studio {config.VERSION} · http://{config.HOST}:{config.PORT}")
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, log_level="warning")
