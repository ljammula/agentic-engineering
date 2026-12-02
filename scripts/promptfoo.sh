#!/bin/sh
# promptfoo as an outer runner over one pattern's comparison cases (a viewer; `make compare` makes the gain
# claims). Local only, never CI. Usage: scripts/promptfoo.sh <pattern id> [cases] [jobs] [repeats]
# Environment: PYTHON (default python3), AE_MODEL (the model, read by harness/model.py).
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
pattern=${1:?usage: promptfoo.sh <pattern id> [cases] [jobs] [repeats]}
cases=${2:-0}
jobs=${3:-4}
repeats=${4:-3}
python=${PYTHON:-python3}
# Without a model every case would come back as an error, and promptfoo's exit 100 would hide it.
: "${AE_MODEL:?set AE_MODEL, e.g. AE_MODEL=claude-cli:haiku}"
dir=.promptfoo/$pattern

# promptfoo: no telemetry, no sharing, no update check, no remote generation.
export PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_DISABLE_SHARING=1 PROMPTFOO_DISABLE_UPDATE=1
export PROMPTFOO_DISABLE_REMOTE_GENERATION=true
export PROMPTFOO_CONFIG_DIR="$root/.promptfoo/home"
PROMPTFOO_PYTHON=$(command -v "$python")
export PROMPTFOO_PYTHON
export PYTHONPATH="$root"

"$python" promptfoo_config.py "$pattern" "$cases"
# promptfoo exits 100 when a case fails its assertion: that is a result (the without arm misses on purpose).
rc=0
npx --yes promptfoo@0.126.0 eval -c "$dir/promptfooconfig.yaml" -j "$jobs" --no-cache --no-share \
	--repeat "$repeats" -o "$dir/results.json" || rc=$?
[ "$rc" -eq 0 ] || [ "$rc" -eq 100 ] || exit "$rc"
echo "results: $dir/results.json (browse: PROMPTFOO_CONFIG_DIR=$root/.promptfoo/home npx promptfoo@0.126.0 view)"
