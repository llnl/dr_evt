#!/usr/bin/env bash
set -euo pipefail
export PATH=/workspace/install/bin:$PATH
export FLUX_VERSION
FLUX_VERSION=$(cat /workspace/flux-core.version)
export LD_LIBRARY_PATH=/results/bin:/workspace/install/lib:/workspace/install/lib64
export PKG_CONFIG_PATH=/workspace/install/lib/pkgconfig:/workspace/install/lib64/pkgconfig
export MPLCONFIGDIR=/tmp/lassen-matplotlib
eval "$(flux env)"
cp -r /workspace/flux-fiction /tmp/ff
cd /tmp/ff
python3 -m pip install --break-system-packages --no-build-isolation --no-deps \
    --config-settings=build-dir=/tmp/fb \
    --config-settings=setup-args=-Dflux_prefix=/workspace/install -e . > /results/install.log 2>&1
export FLUX_FICTION_JOBTAP_SO=/tmp/fb/src/emu-jobtap.so
eval "$(flux env)"
cd /tmp
options=()
if [ "$1" = event-time ]; then
    options=(--event-time-validation)
fi
python3 /validation/validate_lassen.py "$2" /results/bin/simulator \
    --resource-model placement --total-nodes 756 --max-jobs "$3" \
    --queue-depth 64 --reservation-depth 32 --timeout 1800 \
    --output-time-tolerance .001 --skip-reservation-snapshots \
    ${options[@]+"${options[@]}"} --outdir /results/validation
