#!/usr/bin/env bash
# Reproduce Fluxion's integer-second allocation spans using real Flux execution.
# This uses the unpatched validation volume and needs no Fiction or private trace.
set -euo pipefail
if [ "$#" -ne 1 ]; then
    echo 'Usage: bash validation/flux/run_native_precision.sh OUTPUT_DIRECTORY' >&2
    exit 2
fi
root=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$1"
output=$(cd "$1" && pwd)
if [ -e "$output/native-precision.json" ] || [ -e "$output/run.log" ]; then
    echo 'Choose a fresh output directory.' >&2
    exit 1
fi
docker run --rm --init --network none \
    -v dr-evt-flux-validation-build-v4:/workspace:ro \
    -v "$root/validation/flux:/validation:ro" \
    -v "$output:/results" \
    -e TZ=UTC --entrypoint bash dr-evt-flux-validation \
    /validation/run_native_precision_inside.sh 2>&1 | tee "$output/run.log"
