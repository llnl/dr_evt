#!/usr/bin/env bash
# Five sequential pairs; measure replay processes, excluding install/build time.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
mkdir -p "$1"
output=$(cd "$1" && pwd)
cd "$root"
for repetition in 1 2 3 4 5; do
    for mode in normal deterministic; do
        bash validation/flux/deterministic/run.sh ties "$mode" \
            "$output/$mode-$repetition" > "$output/$mode-$repetition.log" 2>&1
    done
done
python3 - "$output" <<'PY'
import json, sys, statistics
from pathlib import Path
root = Path(sys.argv[1])
report = {}
for mode in ('normal', 'deterministic'):
    timings = [json.loads(path.read_text())['elapsed_seconds']
               for path in sorted(root.glob(mode + '-*/ties/fiction-process-timing.json'))]
    assert len(timings) == 5, timings
    report[mode] = {'repeats_seconds': timings, 'median_seconds': statistics.median(timings)}
report['median_runtime_change_percent'] = 100 * (
    report['deterministic']['median_seconds'] / report['normal']['median_seconds'] - 1)
report['scope'] = 'Four-job ties control, sequential pairs; concurrent trace replays may contend'
(root / 'timing.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
PY
