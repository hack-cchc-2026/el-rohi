#!/usr/bin/env bash
# Deja los pesos de FAENA Vision en apps/vision/modelo/ y verifica el SHA-256 de cada uno (lista en scripts/modelos.json).
#   scripts/descargar_modelos.sh --desde /ruta/a/Vision/modelo   copia desde una carpeta local (en macOS, clon APFS: no duplica espacio)
#   scripts/descargar_modelos.sh                                 descarga desde las URL de modelos.json (las marcadas TODO aún no están confirmadas)
#   scripts/descargar_modelos.sh --verificar                     solo comprueba lo que ya está
# No descarga datasets ni el modelo piloto (piloto.pt se ajustó con una foto privada y no se distribuye).
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$RAIZ/apps/vision/modelo"
LISTA="$RAIZ/scripts/modelos.json"
modo="descargar"; origen=""
case "${1:-}" in
  --desde) modo="copiar"; origen="${2:?Falta la carpeta de origen}";;
  --verificar) modo="verificar";;
  "") ;;
  *) echo "Opción desconocida: $1"; exit 2;;
esac
filas() { python3 - "$LISTA" <<'PY'
import json, sys
for m in json.load(open(sys.argv[1]))["modelos"]:
    print("\t".join([m["archivo"], m["sha256"], m["url"], " ".join(m["acompanantes"])]))
PY
}
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
copiar() { mkdir -p "$(dirname "$DEST/$1")"; cp -c "$origen/$1" "$DEST/$1" 2>/dev/null || cp "$origen/$1" "$DEST/$1"; }
fallos=0
while IFS=$'\t' read -r archivo esperado url acompanantes; do
  if [ "$modo" = "copiar" ]; then
    copiar "$archivo"; for a in $acompanantes; do copiar "$a"; done
  elif [ "$modo" = "descargar" ] && [ ! -f "$DEST/$archivo" ]; then
    case "$url" in TODO*) echo "PENDIENTE  $archivo: URL sin confirmar ($url). Usa --desde con una copia local."; fallos=1; continue;; esac
    mkdir -p "$(dirname "$DEST/$archivo")"; curl -fL --retry 3 -o "$DEST/$archivo.part" "$url" && mv "$DEST/$archivo.part" "$DEST/$archivo"
  fi
  if [ -f "$DEST/$archivo" ] && [ "$(sha "$DEST/$archivo")" = "$esperado" ]; then echo "OK         $archivo"
  else echo "ERROR      $archivo: falta o el SHA-256 no coincide"; fallos=1; fi
done < <(filas)
if [ "$modo" = "copiar" ] && [ -d "$origen/referencias" ]; then
  mkdir -p "$DEST/referencias"; cp -c "$origen"/referencias/* "$DEST/referencias/" 2>/dev/null || cp "$origen"/referencias/* "$DEST/referencias/"
  echo "OK         referencias/ (texturas CC0 de Poly Haven; también se regeneran con: cd apps/vision && python referencias.py)"
fi
exit $fallos
