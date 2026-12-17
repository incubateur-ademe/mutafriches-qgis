#!/usr/bin/env bash
# Parcours du prototype dans une vraie session QGIS de l'image officielle qgis/qgis (Linux, Xvfb,
# API factice), pour une version qui n'est pas installée sur le poste :
#   ./scripts/e2e-docker.sh 3.40        (ou 3.44, 4.4, ltr, stable, latest)
# Rapport, journal et captures dans dist/e2e-docker/<version>/. C'est ce que joue la CI.
set -euo pipefail
RACINE="$(cd "$(dirname "$0")/.." && pwd)"
VERSION_QGIS="${1:?Version de QGIS attendue : 3.40, 3.44, 4.4, ltr, stable ou latest}"
SORTIE="$RACINE/dist/e2e-docker/$VERSION_QGIS"

"$RACINE/scripts/package.sh" > /dev/null
rm -rf "$SORTIE"
mkdir -p "$SORTIE"
# Image publiée pour amd64 seulement : émulée sur un Mac Apple Silicon
docker run --rm --platform linux/amd64 -e LANG=C.UTF-8 -e MF_E2E_DELAI_S \
  -v "$RACINE:/src:ro" -v "$SORTIE:/sortie" \
  "qgis/qgis:$VERSION_QGIS" sh /src/scripts/_e2e-conteneur.sh

python3 - "$SORTIE" <<'PY'
import json, sys
from pathlib import Path
dossier = Path(sys.argv[1])
version = dossier / "version-qgis.txt"
print("QGIS " + (version.read_text(encoding="utf-8").strip() if version.is_file() else "de version inconnue"))
fichier = dossier / "rapport-prototype.json"
if not fichier.is_file():
    # Sans rapport, la session s'est figée sur une erreur Python ou s'est arrêtée avant la fin
    fige = dossier / "ecran-fige.png"
    print(f"[ERREUR] Pas de rapport : voir {fige if fige.is_file() else dossier / 'qgis.log'}")
    sys.exit(1)
rapport = json.loads(fichier.read_text(encoding="utf-8"))
echecs = 0
for c in rapport["controles"]:
    print(f"[{'OK' if c['ok'] else 'ÉCHEC'}] {c['nom']}" + ("" if c["ok"] else f" ({c['detail']})"))
    echecs += not c["ok"]
for e in rapport["erreurs"]:
    print(f"[ERREUR] {e['etape']}\n{e['trace']}")
    echecs += 1
print(f"Captures : {dossier / 'captures'}")
sys.exit(1 if echecs else 0)
PY
