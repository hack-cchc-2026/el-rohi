# Reglas de colaboración

Valen para todas las personas del equipo y para las IAs que las ayudan.

1. **Antes de empezar**, haz `git pull` en `main`.
2. **Nunca hagas commit ni push directo a `main`.** Trabaja en una rama `<tu-nombre>/<tema>`.
3. **Para juntar cambios**, abre un Pull Request a `main` y espera la revisión de otra persona del equipo antes del merge.
4. **Antes de cada push**, haz `git pull --rebase origin main` y resuelve los conflictos en tu rama.
5. **Nunca subas** `.env`, claves ni contactos reales. Los datos de la obra son sintéticos.

Reglas del producto: el LLM planifica y explica, Python calcula, nada se inventa y cada paso queda registrado
(detalle en [`docs/especificacion_demo.md`](docs/especificacion_demo.md)).
