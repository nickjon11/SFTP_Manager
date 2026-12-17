#!/bin/sh
# Archive completed uploads without writing into the SFTP volume.
set -eu
umask 077
export LC_ALL=C
source_dir=${UPLOADS_DIR:-/uploads}
archive_dir=${BACKUPS_DIR:-/backups}

snapshot() (
    # Manual and scheduled runs may overlap. Publish only a complete archive.
    exec 9>"$archive_dir/.lock"
    flock -x 9
    tmp=$(mktemp "$archive_dir/.partial.XXXXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    tar -czf "$tmp" -C "$source_dir" .
    tar -tzf "$tmp" > /dev/null
    name="uploads-$(date -u +%Y%m%dT%H%M%S%NZ).tar.gz"
    mv -- "$tmp" "$archive_dir/$name"
    set -- "$archive_dir"/uploads-*.tar.gz
    while [ "$#" -gt 24 ]; do
        rm -- "$1"
        shift
    done
    printf '%s\n' "$name"
)

case "${1:-once}" in
    once) snapshot ;;
    schedule)
        trap 'exit 0' INT TERM
        while :; do
            sleep 3600 &
            wait "$!"
            if ! "$0" once; then
                echo "Backup failed. Retrying at the next scheduled run." >&2
            fi
        done ;;
    *) echo "Usage: snapshot [once|schedule]" >&2; exit 2 ;;
esac
