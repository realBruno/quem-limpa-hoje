#!/usr/bin/env bash
# Gera backend/requirements.txt e requirements-dev.txt (versões exatas + hashes)
# a partir dos .in. O travamento é universal (vale em Linux, Windows e macOS,
# com marcadores como "uvloop só fora do Windows") e parte do Python 3.12 do
# Dockerfile.
#
#   scripts/travar-dependencias.sh            # trava o que está nos .in
#   scripts/travar-dependencias.sh --upgrade  # atualiza tudo para a última versão permitida
set -euo pipefail

cd "$(dirname "$0")/../backend"
dir=$(pwd -W 2>/dev/null || pwd)  # caminho Windows no Git Bash

MSYS_NO_PATHCONV=1 docker run --rm -v "$dir:/w" -w /w python:3.12-slim sh -c "
  pip install -q --root-user-action=ignore uv &&
  uv pip compile -q --universal --python-version 3.12 --generate-hashes $* -o requirements.txt requirements.in &&
  uv pip compile -q --universal --python-version 3.12 --generate-hashes $* -o requirements-dev.txt requirements-dev.in
"
echo "Pronto: backend/requirements.txt e requirements-dev.txt atualizados."
