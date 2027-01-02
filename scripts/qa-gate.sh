#!/usr/bin/env bash
#
# QA gate: unit tests, channels.json, SOURCES.md, logos and repository hygiene.
#
#   ./scripts/qa-gate.sh
#
# Needs python3 and git, but no internet: the tests talk to a server on 127.0.0.1.
# Whether the streams and the EPG are up is the job of check-streams.yml.
set -euo pipefail

readonly TEST_PROCESSES=8 # The tests mostly wait, so more than there are cores.

cd "$(dirname "${BASH_SOURCE[0]}")/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export PYTHONPYCACHEPREFIX="$work/pycache"

failures=0
# check <title> <command...>: shows the output of the command only if it fails.
check() {
    local title="$1"
    shift
    if "$@" >"$work/output.txt" 2>&1; then
        printf 'PASS  %s\n' "$title"
    else
        printf 'FAIL  %s\n' "$title" >&2
        sed 's/^/      /' "$work/output.txt" >&2
        failures=$((failures + 1))
    fi
}

# Same tests as "python3 -m unittest discover tests", each in a process of its own.
unit_tests() {
    python3 - >"$work/tests.txt" <<'PYTHON' || return 1
import sys, unittest

def names(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from names(item)
        else:
            yield item.id()

loader = unittest.TestLoader()
found = list(names(loader.discover("tests")))
if loader.errors or not found:
    sys.exit("\n".join(loader.errors) or "no tests found")
print("\n".join(found))
PYTHON
    PYTHONPATH=tests xargs -P "$TEST_PROCESSES" -n 1 sh -c '
        output="$(python3 -m unittest "$1" 2>&1)" || { printf "%s\n" "$output"; exit 1; }
    ' sh <"$work/tests.txt"
}

check 'Python files compile' python3 -m py_compile scripts/*.py tests/*.py
check 'channels.json' python3 scripts/check_streams.py --schema-only
check 'fields, search names, hosts and https' python3 scripts/check_repo.py catalog
check 'SOURCES.md covers every stream' python3 scripts/check_repo.py provenance
check 'epg-sources.json consistency' python3 -c '
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from build_epg import validate_epg_sources
errors = validate_epg_sources(
    json.loads(Path("channels.json").read_text(encoding="utf-8")),
    json.loads(Path("epg-sources.json").read_text(encoding="utf-8")),
    Path("SOURCES.md").read_text(encoding="utf-8"),
)
if errors:
    sys.exit("\n".join(errors))
'
check 'logos' python3 scripts/check_repo.py logos
check "no trace of the repository's old name" python3 scripts/check_repo.py old-name
check 'unit tests' unit_tests
check 'EPG unit tests' python3 -m unittest discover -s scripts -v

if [ "$failures" -gt 0 ]; then
    printf '\nQA gate failed: %d check(s)\n' "$failures" >&2
    exit 1
fi
printf '\nQA gate passed\n'
