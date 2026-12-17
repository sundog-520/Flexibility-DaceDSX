#!/usr/bin/env bash
set -euo pipefail

# $1: scenario id
# $2: simulator id

SCENARIOID="$1"
SIMID="$2"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DACEDSX_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
WRAPPER_DIR="$DACEDSX_ROOT/pandapowerWrapper"

mkdir -p "$WRAPPER_DIR/logs"

cd "$WRAPPER_DIR"

echo "Starting pandapowerWrapper"
echo "Scenario: $SCENARIOID"
echo "Instance: $SIMID"
echo "Working directory: $PWD"

python3 pandapowerWrapper.py "$SCENARIOID" "$SIMID" \
  2>&1 | tee "logs/${SCENARIOID}_${SIMID}.runlog"