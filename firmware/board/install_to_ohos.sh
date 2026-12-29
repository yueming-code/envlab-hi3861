#!/usr/bin/env bash
# Run inside the WSL/Linux environment that contains the OpenHarmony checkout.
# Usage: bash install_to_ohos.sh [path-to-openharmony-root]
set -euo pipefail

BOARD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_DIR="$(cd "$BOARD_DIR/../core" && pwd)"
OHOS_ROOT="${1:-$HOME/ohos/openharmony}"
APP_ROOT="$OHOS_ROOT/device/board/bearpi/bearpi_hm_nano/app"
APP_DEST="$APP_ROOT/envlab_app"

if [ ! -f "$OHOS_ROOT/vendor/bearpi/bearpi_hm_nano/config.json" ]; then
  echo "OpenHarmony BearPi checkout not found at: $OHOS_ROOT" >&2
  echo "Usage: bash install_to_ohos.sh [path-to-openharmony-root]" >&2
  exit 2
fi

mkdir -p "$APP_DEST"
cp "$BOARD_DIR/envlab_app/BUILD.gn" "$APP_DEST/BUILD.gn"
cp "$BOARD_DIR/envlab_app/envlab_app.c" "$APP_DEST/envlab_app.c"
cp "$BOARD_DIR/envlab_app/envlab_outputs.c" "$APP_DEST/envlab_outputs.c"
cp "$BOARD_DIR/envlab_app/envlab_outputs.h" "$APP_DEST/envlab_outputs.h"
cp "$BOARD_DIR/envlab_app/envlab_sensors.c" "$APP_DEST/envlab_sensors.c"
cp "$BOARD_DIR/envlab_app/envlab_sensors.h" "$APP_DEST/envlab_sensors.h"
cp "$CORE_DIR/envlab_core.c" "$APP_DEST/envlab_core.c"
cp "$CORE_DIR/envlab_core.h" "$APP_DEST/envlab_core.h"
cp "$CORE_DIR/envlab_math.c" "$APP_DEST/envlab_math.c"
cp "$CORE_DIR/envlab_math.h" "$APP_DEST/envlab_math.h"

# Select envlab_app instead of the example apps.  The upstream file remains
# recoverable with: cd "$OHOS_ROOT" && repo forall device/board/bearpi -c \
#   'git checkout -- bearpi_hm_nano/app/BUILD.gn'
cp "$BOARD_DIR/app_BUILD.gn" "$APP_ROOT/BUILD.gn"

echo "Installed envlab_app into $APP_DEST"
