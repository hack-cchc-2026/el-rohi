#!/usr/bin/env bash
# Corre las 3 suites, cada una con su intérprete. Por defecto usa apps/<app>/.venv/bin/python;
# se puede indicar otro con FAENA_PY_PLATAFORMA, FAENA_PY_STUDIO y FAENA_PY_VISION.
set -uo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"; export PYTHONDONTWRITEBYTECODE=1
py() { local v="FAENA_PY_$1"; echo "${!v:-$RAIZ/apps/$2/.venv/bin/python}"; }
estado=0
echo "== Plataforma"; (cd "$RAIZ/apps/plataforma" && "$(py PLATAFORMA plataforma)" -m pytest -q -p no:cacheprovider) || estado=1
echo "== Studio";     (cd "$RAIZ/apps/studio" && "$(py STUDIO studio)" -m pytest -q -p no:cacheprovider) || estado=1
echo "== Vision";     (cd "$RAIZ/apps/vision" && "$(py VISION vision)" -m unittest discover -p "test_*.py") || estado=1
exit $estado
