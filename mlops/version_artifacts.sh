#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -s mlops/artifacts/candidate.joblib
dvc add mlops/artifacts/candidate.joblib mlops/artifacts/evaluation.json mlops/artifacts/reference.csv
dvc push
echo 'Commit only the three generated .dvc pointers, not model binaries or predictions.db.'
