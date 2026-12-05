#!/bin/sh
set -eu
. /usr/libexec/fiberhome-pon-backup.sh
case "${1:-}" in ''|--no-restart) ;; *) echo 'Usage: restore-fiberhome-pon.sh [--no-restart]' >&2; exit 2 ;; esac
pon_transaction_begin
pon_backup_valid || { echo 'Backup invalid or checksum missing/mismatched; current configuration retained.' >&2; exit 1; }
if [ -f "$PON_CONF" ]; then
    pon_atomic_copy "$PON_CONF" /etc/fiberhome_pon_before_restore.uci
fi
pon_atomic_copy "$BACKUP_FILE" "$PON_CONF"
if [ "${1:-}" != --no-restart ]; then
    /usr/libexec/airoha-pon-debug restart || {
        echo 'Configuration restored, but PON restart failed; inspect the restart log.' >&2
        exit 1
    }
fi
echo 'PON configuration restored. OLT registration must be checked separately.'
