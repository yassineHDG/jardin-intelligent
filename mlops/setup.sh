#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv-ml
source .venv-ml/bin/activate
python -m pip install --upgrade pip
python -m pip install -r mlops/requirements.txt
python -m mlops.generate
dvc add mlops/dataset/moisture.csv
dvc push
