#!/usr/bin/env bash
# Host-side replay using the existing native build volume and test-only mounts.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
case_name=$1
mode=$2
mkdir -p "$3"
output=$(cd "$3" && pwd)
modules=${DR_EVT_DETERMINISTIC_MODULES:-$root/traces/converted/flux_real/out/deterministic/modules}
mounts=()
if [ "$mode" = deterministic ]; then
    resource=libsched-fluxion-resource-module.so
    manager=sched-fluxion-qmanager.so
    test -f "$modules/$resource"
    test -f "$modules/$manager"
    mounts=(-v "$modules/$resource:/workspace/flux-sched-build/resource/modules/$resource:ro"
            -v "$modules/$resource:/workspace/install/lib/$resource:ro"
            -v "$modules/$manager:/workspace/flux-sched-build/qmanager/modules/$manager:ro"
            -v "$modules/$manager:/workspace/install/lib/flux/modules/$manager:ro")
elif [ "$mode" != normal ]; then
    echo "mode must be normal or deterministic" >&2
    exit 1
fi
exec docker run --rm --init --network none \
    -v dr-evt-flux-validation-build-v4:/workspace:ro \
    -v "$root/validation/flux:/validation:ro" \
    -v "$root/traces/converted/flux_real:/b:ro" \
    -v "$output:/results" ${mounts[@]+"${mounts[@]}"} \
    -e TZ=UTC --entrypoint bash dr-evt-flux-validation \
    /validation/deterministic/run-inside.sh "$case_name" "$mode" /results
