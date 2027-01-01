#!/usr/bin/env bash
set -euo pipefail
export PATH=/workspace/install/bin:$PATH
export FLUX_VERSION
FLUX_VERSION=$(cat /workspace/flux-core.version)
export LD_LIBRARY_PATH=/workspace/install/lib:/workspace/install/lib64
eval "$(flux env)"
exec timeout 120 flux start \
    --setattr=log-filename=/results/broker.log --setattr=log-level=6 \
    python3 /validation/native_precision.py /results
