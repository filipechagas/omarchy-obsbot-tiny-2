#!/usr/bin/env bash
# Full local check suite: Omarchy manifest validator, Qt 6 QML syntax/lint
# check, and CI-portable contract & Python unit tests.
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
omarchy_path=${OMARCHY_PATH:-/usr/share/omarchy}
cd "$root"

echo "== omarchy plugin validate"
if [[ -x $omarchy_path/bin/omarchy-plugin-validate ]]; then
  "$omarchy_path/bin/omarchy-plugin-validate" .
  echo "valid"
else
  echo "SKIP (omarchy-plugin-validate not found)"
fi

echo "== Qt 6 QML lint"
if command -v qmllint >/dev/null 2>&1; then
  qmllint -I "$omarchy_path/shell" Service.qml BarWidget.qml Panel.qml
  echo "ok"
else
  echo "SKIP (qmllint not found)"
fi

tests/ci.sh
echo "== all local checks passed"
