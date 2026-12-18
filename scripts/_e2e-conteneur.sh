#!/bin/sh
# Joué dans l'image qgis/qgis par scripts/e2e-docker.sh : vraie session QGIS sous Xvfb, profil
# isolé, extension installée depuis le ZIP, API factice locale. Rapport et captures dans /sortie.
set -eu
PROFILS=/tmp/profils
PROFIL="$PROFILS/profiles/default"
mkdir -p "$PROFIL/python/plugins" "$PROFIL/QGIS" /sortie/captures
python3 -m zipfile -e /src/dist/mutafriches-*.zip "$PROFIL/python/plugins"
# Le fichier de réglages porte le numéro de version majeure : QGIS3.ini ou QGIS4.ini
for INI in QGIS3.ini QGIS4.ini; do
  cat > "$PROFIL/QGIS/$INI" <<REGLAGES
[PythonPlugins]
mutafriches=true

[locale]
overrideFlag=true
userLocale=fr_FR

[qgis]
checkVersion=false
showTips=false
dockAttributeTable=true
REGLAGES
done
# Les étiquettes « ltr », « stable » et « latest » changent de version : noter celle qui est jouée
python3 -c "from qgis.core import Qgis; print(Qgis.QGIS_VERSION)" > /sortie/version-qgis.txt 2> /dev/null || true

Xvfb :99 -screen 0 1920x1200x24 -nolisten tcp > /dev/null 2>&1 &
export DISPLAY=:99
python3 /src/tests/serveur_factice.py 8799 > /sortie/api.log 2>&1 &
sleep 2

export MF_E2E_SORTIE=/sortie MF_E2E_CAPTURES=/sortie/captures MF_E2E_PHASE=prototype
export MF_DONNEES=/src/tests/donnees
MF_E2E_ZIP="$(ls /src/dist/mutafriches-*.zip)"
export MF_E2E_ZIP
export MUTAFRICHES_API_URL=http://127.0.0.1:8799 MUTAFRICHES_INTERVALLE_MS=100
qgis --profiles-path "$PROFILS" --noversioncheck --nologo \
  --code /src/tests/e2e/prototype_qgis.py > /sortie/qgis.log 2>&1 &
QGIS=$!
# Une erreur Python ouvre une fenêtre modale qui fige la session : l'attente est bornée, et
# l'écran photographié pour y lire l'erreur
ATTENTE=0
while kill -0 "$QGIS" 2> /dev/null && [ "$ATTENTE" -lt "${MF_E2E_DELAI_S:-300}" ]; do
  sleep 5
  ATTENTE=$((ATTENTE + 5))
done
if kill -0 "$QGIS" 2> /dev/null; then
  python3 -c "
from qgis.PyQt.QtGui import QGuiApplication
application = QGuiApplication([])
application.primaryScreen().grabWindow(0).save('/sortie/ecran-fige.png')
" > /dev/null 2>&1 || true
  kill "$QGIS" 2> /dev/null || true
fi
# Fichiers créés par root dans le conteneur : les laisser supprimables depuis l'hôte (Linux)
chmod -R a+rwX /sortie
