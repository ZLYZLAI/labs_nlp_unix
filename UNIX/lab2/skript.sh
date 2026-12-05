#!/bin/sh

DATA_DIR="/data"
LOCK_FILE="$DATA_DIR/.lockfile"
SEQ=1

CONTAINER_ID=$(mktemp -u XXXXXX) || exit 1
echo "Starting Container $CONTAINER_ID"

while true; do
    {
        flock -x 9 || exit 1
        i=1
        while true; do
            case "$i" in
                ?) NAME="00$i" ;;
                ??) NAME="0$i" ;;
                *) NAME="$i" ;;
            esac
            TARGET_FILE="$DATA_DIR/$NAME"

            if [ ! -e "$TARGET_FILE" ] && [ ! -L "$TARGET_FILE" ]; then
                printf 'CID: %s | SEQ: %d\n' "$CONTAINER_ID" "$SEQ" > "$TARGET_FILE" || exit 1
                break
            fi
            i=$((i + 1))
        done
    } 9>>"$LOCK_FILE" || exit 1

    echo "[Created] $TARGET_FILE (ID: $CONTAINER_ID, SEQ: $SEQ)"
    sleep 1

    {
        flock -x 9 || exit 1
        rm "$TARGET_FILE"
    } 9>>"$LOCK_FILE" || exit 1

    echo "[Deleted] $TARGET_FILE"
    SEQ=$((SEQ + 1))
    sleep 1
done
