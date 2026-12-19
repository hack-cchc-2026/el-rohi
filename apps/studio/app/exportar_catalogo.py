"""python -m app.exportar_catalogo → regenera catalogo/catalogo_materiales.{json,csv,xlsx}."""
from . import catalogo, config

if __name__ == "__main__":
    for k, p in catalogo.exportar(config.CATALOGO).items():
        print(k, p)
