#!/usr/bin/env bash
# Build and install the bundled Linuwu-Sense kernel module.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DRIVER_DIR="${SCRIPT_DIR}/Linuwu-Sense"
REAL_USER="${SUDO_USER:-${USER:-$(id -un)}}"

usage() { echo "Usage: $0 [--uninstall]"; }
if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then usage; exit 0; fi
if [[ "${1:-}" != "" && "${1:-}" != "--uninstall" ]]; then usage >&2; exit 2; fi
if [[ $EUID -ne 0 ]]; then
    command -v sudo >/dev/null || { echo "sudo is required; run as root." >&2; exit 1; }
    exec sudo -E bash "$0" "$@"
fi
[[ -d "$DRIVER_DIR" ]] || { echo "Bundled driver source is missing: $DRIVER_DIR" >&2; exit 1; }

if [[ "${1:-}" == "--uninstall" ]]; then
    make -C "$DRIVER_DIR" uninstall REAL_USER="$REAL_USER"
    exit
fi

kernel="$(uname -r)"
build_args=()
if [[ ! -d "/lib/modules/${kernel}/build" ]]; then
    echo "Kernel headers are missing for ${kernel}. Install the matching headers, then retry." >&2
    exit 1
fi

if grep -q '^CONFIG_CC_IS_CLANG=y' "/lib/modules/${kernel}/build/.config" 2>/dev/null ||
   grep -qsiE 'clang|llvm' /proc/version 2>/dev/null; then
    command -v clang >/dev/null || { echo "clang is required to build for this LLVM kernel." >&2; exit 1; }
    build_args=(LLVM=1 CC=clang)
fi

if { grep -q '^CONFIG_MODULE_SIG_FORCE=y' "/lib/modules/${kernel}/build/.config" 2>/dev/null ||
     grep -q '^CONFIG_MODULE_SIG_FORCE=y' "/boot/config-${kernel}" 2>/dev/null; }; then
    echo "Kernel ${kernel} enforces module signatures; this unsigned out-of-tree module cannot be loaded." >&2
    echo "Boot a kernel that permits unsigned modules, then run this installer again." >&2
    exit 1
fi

make -C "$DRIVER_DIR" clean "${build_args[@]}"
make -C "$DRIVER_DIR" "${build_args[@]}"
make -C "$DRIVER_DIR" install REAL_USER="$REAL_USER" "${build_args[@]}"
echo "Linuwu-Sense installed for kernel ${kernel}. A logout/login may be needed for group access."
