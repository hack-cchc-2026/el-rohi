#!/usr/bin/env bash
# Ejecutar únicamente en Ubuntu 24.04 x86_64, dentro del directorio de FAENA.
set -eu
sudo apt-get update
sudo apt-get install -y python3-venv libgomp1
python3 -m venv .venv
.venv/bin/pip install torch==2.2.2 torchvision==0.17.2 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install numpy==1.26.4 transformers==4.46.3 pillow==11.3.0 opencv-python-headless==4.10.0.84
exec .venv/bin/python app.py
