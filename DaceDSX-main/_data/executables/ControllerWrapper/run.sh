#!/bin/bash
# $1: scenario id
# $2: simulator instance id

set -euo pipefail

SCENARIOID="$1"
SIMID="$2"

SOURCE="${BASH_SOURCE[0]}"

while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done

DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"

DACEDSX_ROOT="$(cd "$DIR/../../.." && pwd)"
WRAPPER_DIR="$DACEDSX_ROOT/ControllerWrapper"

cd "$WRAPPER_DIR"

mkdir -p logs

python3 ControllerWrapper.py \
  "$SCENARIOID" \
  "$SIMID" \
  2>&1 | tee \
  "logs/${SCENARIOID}_${SIMID}.runlog"
