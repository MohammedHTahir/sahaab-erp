#!/bin/sh
set -eu

APPDIR="${FREECAD_APPDIR:-/opt/freecad/appdir}"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
export QTWEBENGINE_DISABLE_SANDBOX=1

# Use AppRun rather than invoking the ELF binary directly: AppRun configures
# the AppImage's bundled library paths and runtime environment.
if [ -x "$APPDIR/AppRun" ]; then
  exec "$APPDIR/AppRun" --console "$@"
fi

echo "FreeCAD AppRun was not found in $APPDIR" >&2
exit 127
