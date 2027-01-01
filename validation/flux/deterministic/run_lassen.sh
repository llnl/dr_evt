#!/usr/bin/env bash
# Replay the supplied fractional Lassen durations with optional timing controls.
# Event-time mode uses the audited resource/qmanager modules; normal mode is a
# control with identical inputs and ownership snapshots. The input can be the
# recorded trace or a prepared validation trace; this runner changes no durations.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
source=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
mkdir -p "$2"
output=$(cd "$2" && pwd)
mode=${3:-event-time}
jobs=${4:-2000}
if [ -e "$output/validation/workload.json" ]; then
    echo 'Choose a fresh output directory.' >&2
    exit 1
fi
modules=${DR_EVT_DETERMINISTIC_MODULES:-$root/traces/converted/flux_real/out/deterministic/modules}
mounts=()
if [ "$mode" = event-time ]; then
    python3 - "$modules" <<'PY'
import hashlib, json, sys
from pathlib import Path
root = Path(sys.argv[1])
manifest = json.loads((root / 'build.json').read_text())
for name, expected in manifest['artifacts'].items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == expected, name
print('Verified timing-module hashes.')
PY
    resource=libsched-fluxion-resource-module.so
    manager=sched-fluxion-qmanager.so
    mounts=(-v "$modules/$resource:/workspace/flux-sched-build/resource/modules/$resource:ro"
            -v "$modules/$resource:/workspace/install/lib/$resource:ro"
            -v "$modules/$manager:/workspace/flux-sched-build/qmanager/modules/$manager:ro"
            -v "$modules/$manager:/workspace/install/lib/flux/modules/$manager:ro")
    cp "$modules/build.json" "$modules/source.patch" "$output/"
elif [ "$mode" != normal ]; then
    echo 'Mode must be event-time or normal.' >&2
    exit 1
fi
mkdir -p "$output/bin"
docker cp dr_evt_build:/tmp/head_build/simulator "$output/bin/simulator"
docker cp dr_evt_build:/tmp/head_build/libdr_evt.so "$output/bin/libdr_evt.so"
exec docker run --rm --init --network none \
    -v dr-evt-flux-validation-build-v4:/workspace:ro \
    -v "$root/validation/flux:/validation:ro" -v "$source:/input/$(basename "$source"):ro" \
    -v "$output:/results" ${mounts[@]+"${mounts[@]}"} \
    -e TZ=UTC --entrypoint bash dr-evt-flux-validation \
    /validation/deterministic/run_lassen_inside.sh "$mode" "/input/$(basename "$source")" "$jobs"
