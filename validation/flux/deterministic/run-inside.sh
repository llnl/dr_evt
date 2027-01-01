#!/usr/bin/env bash
set -euo pipefail
export PATH=/workspace/install/bin:$PATH
export FLUX_VERSION
FLUX_VERSION=$(cat /workspace/flux-core.version)
export LD_LIBRARY_PATH=/workspace/install/lib:/workspace/install/lib64
export PKG_CONFIG_PATH=/workspace/install/lib/pkgconfig:/workspace/install/lib64/pkgconfig
eval "$(flux env)"
if [ "$1" = native-precision ]; then
    exec timeout 120 flux start python3 /validation/native_precision.py "$3"
fi
if [ "$1" = timing-effects ]; then
    exec timeout 120 flux start python3 /validation/deterministic/test_timing_effects.py "$3"
fi
if [ "$1" = boundary ]; then
    exec timeout 120 flux start python3 /validation/deterministic/test_boundary.py "$3"
fi
if [ "$1" = sync ]; then
    exec timeout 120 flux start python3 /validation/test_quiescent.py
fi
cp -r /workspace/flux-fiction /tmp/ff
cd /tmp/ff
python3 -m pip install --break-system-packages --no-build-isolation --no-deps \
    --config-settings=build-dir=/tmp/fb \
    --config-settings=setup-args=-Dflux_prefix=/workspace/install -e . > /tmp/install.log 2>&1
export FLUX_FICTION_JOBTAP_SO=/tmp/fb/src/emu-jobtap.so
eval "$(flux env)"
cd /tmp
if [ "$1" = smoke ]; then
    exec python3 /validation/test_fiction.py
fi
if [ "$1" = fiction-timing ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3"
fi
if [ "$1" = fiction-timing-short ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" short
fi
if [ "$1" = fiction-timing-whole ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" whole
fi
if [ "$1" = fiction-timing-natural ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" natural
fi
if [ "$1" = fiction-timing-natural-queue ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" natural-queue
fi
if [ "$1" = fiction-timing-natural-queue-check ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" natural-queue-check
fi
if [ "$1" = fiction-timing-releases-check ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" releases-check
fi
if [ "$1" = fiction-timing-fractional-limit ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" fractional-limit
fi
if [ "$1" = fiction-timing-fractional-early ]; then
    exec python3 /validation/deterministic/test_fiction_timing.py "$3" fractional-early
fi
exec python3 /validation/deterministic/replay.py "$@"
