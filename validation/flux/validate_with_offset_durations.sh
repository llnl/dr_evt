#!/usr/bin/env bash
# Compare DR_EVT and Fiction starts using job-duration offsets, then plot.
# offset_job_durations.py changes durations; this runner only reads its output.
# Fiction uses its normal timing behavior, with the timing controls disabled.
set -euo pipefail
if [ "$#" -ne 2 ]; then
    echo 'Usage: bash validation/flux/validate_with_offset_durations.sh PREPARED_DIRECTORY OUTPUT_DIRECTORY' >&2
    exit 2
fi
root=$(cd "$(dirname "$0")/../.." && pwd)
prepared=$(cd "$1" && pwd)
test -f "$prepared/jobs.csv"
test -f "$prepared/preparation.json"
mkdir -p "$2"
output=$(cd "$2" && pwd)
if [ -e "$output/validation/workload.json" ]; then
    echo 'Choose a new output directory to preserve the earlier run.' >&2
    exit 1
fi
mkdir -p "$output/bin"
docker cp dr_evt_build:/tmp/head_build/simulator "$output/bin/simulator"
docker cp dr_evt_build:/tmp/head_build/libdr_evt.so "$output/bin/libdr_evt.so"
exec docker run --rm --init -i --network none \
    -v dr-evt-flux-validation-build-v4:/workspace:ro \
    -v "$root/validation/flux:/validation:ro" \
    -v "$prepared:/prepared:ro" -v "$output:/results" \
    -e TZ=UTC --entrypoint bash dr-evt-flux-validation -s <<'CONTAINER_SCRIPT'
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
python3 /validation/validate_lassen.py /prepared/jobs.csv /results/bin/simulator \
    --resource-model placement --total-nodes 756 --max-jobs 2000 \
    --queue-depth 64 --reservation-depth 32 --timeout 1800 \
    --output-time-tolerance .001 --skip-reservation-snapshots --outdir /results/validation
for plot_input in /results/validation/*/plot-input.json; do
    python3 /validation/plot_comparison.py --plot-input "$plot_input"
done
python3 - <<'PY'
import json
from pathlib import Path
root = Path('/results/validation')
report = json.loads((root / 'paired-report.json').read_text())
metrics = json.loads((root / 'comparison-metrics.json').read_text())
metrics['per_pass_accounting'] = report['per_pass_accounting']
metrics['resource_model'] = report['dr_evt_resource_model']
(root / 'comparison-metrics.json').write_text(json.dumps(metrics, indent=2) + '\n')
PY
python3 /validation/plot_lassen_starts.py /results/validation/paired-report.json /results/plots \
    --preparation /prepared/preparation.json
CONTAINER_SCRIPT
