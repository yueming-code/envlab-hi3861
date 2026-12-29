#!/usr/bin/env bash
# Build the envlab app in the WSL OpenHarmony 4.0.4 checkout.
# Run inside WSL: bash /path/to/envlab/firmware/board/build_envlab.sh
set -euo pipefail

BOARD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OHOS_ROOT="${1:-$HOME/ohos/openharmony}"
export PATH="$HOME/.local/bin:$HOME/bin:$HOME/gcc_riscv32/bin:$PATH"

bash "$BOARD_DIR/install_to_ohos.sh" "$OHOS_ROOT"
cd "$OHOS_ROOT"
if [ ! -f ohos_config.json ]; then
  hb set -p bearpi_hm_nano
fi
hb build

IMAGE="$OHOS_ROOT/out/bearpi_hm_nano/bearpi_hm_nano/OHOS_Image.bin"
if [ -f "$IMAGE" ]; then
  ls -lh "$IMAGE"
  sha256sum "$IMAGE"
fi
