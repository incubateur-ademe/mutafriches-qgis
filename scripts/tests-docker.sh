#!/usr/bin/env bash
# Tests unitaires avec le Python de l'image officielle qgis/qgis, pour une version de QGIS qui
# n'est pas installée sur le poste :
#   ./scripts/tests-docker.sh 3.40      (ou 3.44, 4.4, ltr, stable, latest)
# Les arguments suivants passent à unittest (-v, un nom de test). C'est ce que joue la CI.
set -euo pipefail
RACINE="$(cd "$(dirname "$0")/.." && pwd)"
VERSION_QGIS="${1:?Version de QGIS attendue : 3.40, 3.44, 4.4, ltr, stable ou latest}"
shift

# Constantes recopiées de Mutafriches : comparées à leur source si le dépôt voisin est présent
DEPOT="${MUTAFRICHES_DEPOT:-$RACINE/../mutafriches}"
MONTAGE_DEPOT=()
if [ -d "$DEPOT/packages/shared-types/src" ]; then
  MONTAGE_DEPOT=(-v "$DEPOT/packages/shared-types/src:/depot/packages/shared-types/src:ro" -e MUTAFRICHES_DEPOT=/depot)
fi

# Dépôt en lecture seule : les tests n'écrivent que dans dist/, monté en mémoire
mkdir -p "$RACINE/dist"
# Image publiée pour amd64 seulement : émulée sur un Mac Apple Silicon
docker run --rm --platform linux/amd64 -e LANG=C.UTF-8 \
  -e QT_QPA_PLATFORM=offscreen -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$RACINE:/src:ro" --tmpfs /src/dist ${MONTAGE_DEPOT[@]+"${MONTAGE_DEPOT[@]}"} -w /src \
  "qgis/qgis:$VERSION_QGIS" python3 -m unittest discover -s tests -p "test_*.py" "$@"
