#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
dir=$(mktemp -d)
python3 -m pip install --only-binary=:all: --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --python-version 3.12 --target "$dir" --no-compile Pillow==11.3.0 pillow-heif==1.1.1 imageio-ffmpeg==0.6.0
mkdir -p "$dir/apps/vision" "$dir/datos"
mkdir -p "$dir/apps/plataforma/faena"
cp ../../plataforma/faena/obra_corinto.py "$dir/apps/plataforma/faena/"
cp ../corinto.py "$dir/apps/vision/"
cp ../../../datos/{materiales,partidas,material_partida,gantt}.csv "$dir/datos/"
cp ../plataforma.html *.py *.js "$dir/"
(cd "$dir" && zip -qr ../"$(basename "$dir")".zip .)
key="demo-aws/build/$(basename "$dir").zip"
aws s3 cp "$dir.zip" "s3://faena-ai-dev-media-jga-2026/$key" --only-show-errors
echo "$key"
