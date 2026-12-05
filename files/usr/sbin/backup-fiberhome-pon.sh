#!/bin/sh
set -eu
. /usr/libexec/fiberhome-pon-backup.sh
pon_transaction_begin
pon_config_valid "$PON_CONF" || { echo 'Invalid or empty PON configuration; backup retained.' >&2; exit 1; }
cp "$PON_CONF" "$PON_TMP/pon"
pon_config_valid "$PON_TMP/pon" || exit 1
sha256sum "$PON_TMP/pon" > "$PON_TMP/digest"
read -r digest ignored < "$PON_TMP/digest"
printf '%s\n' "$digest" > "$PON_TMP/hash"
# Keep a previous verified generation. Interrupted replacement fails checksum
# verification rather than restoring uncertain data.
if pon_backup_valid; then
    pon_atomic_copy "$BACKUP_FILE" "$BACKUP_FILE.previous"
    pon_atomic_copy "$HASH_FILE" "$HASH_FILE.previous"
fi
pon_atomic_copy "$PON_TMP/pon" "$BACKUP_FILE"
pon_atomic_copy "$PON_TMP/hash" "$HASH_FILE"
: > "$PON_TMP/sysupgrade"
[ ! -f "$SYSUPGRADE_CONF" ] || cat "$SYSUPGRADE_CONF" > "$PON_TMP/sysupgrade"
for path in "$PON_CONF" "$BACKUP_FILE" "$HASH_FILE" "$BACKUP_FILE.previous" "$HASH_FILE.previous"; do
    if ! grep -qxF "$path" "$PON_TMP/sysupgrade"; then
        printf '%s\n' "$path" >> "$PON_TMP/sysupgrade"
    fi
done
pon_atomic_copy "$PON_TMP/sysupgrade" "$SYSUPGRADE_CONF"
[ ! -e /etc/fiberhome_pon_info.txt ] || chmod 600 /etc/fiberhome_pon_info.txt
echo 'PON configuration backed up and verified.'
