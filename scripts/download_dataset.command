#!/bin/sh
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
sh "$SCRIPT_DIR/download_dataset.sh" "$@"
RESULT=$?
if [ -t 0 ] && [ "${REBOT_NO_PAUSE:-0}" != 1 ]; then
    printf '\nPress Enter to close... '
    read -r answer
fi
exit "$RESULT"
