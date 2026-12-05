#!/bin/sh
# Shared by backup/restore. Never print authentication values.
umask 077
PON_CONF=/etc/config/pon
BACKUP_FILE=/etc/fiberhome_pon_backup.uci
HASH_FILE=/etc/fiberhome_pon_backup.sha256
SYSUPGRADE_CONF=/etc/sysupgrade.conf

pon_config_valid() (
    [ -s "$1" ] || exit 1
    validation_dir="$(mktemp -d)" || exit 1
    trap 'rm -rf "$validation_dir"' EXIT
    cp "$1" "$validation_dir/pon" || exit 1
    # Empty LOID/SN can be legitimate. Require parsed UCI and a PON line.
    uci -c "$validation_dir" -q show pon > "$validation_dir/parsed" || exit 1
    grep -q '=xpon$' "$validation_dir/parsed"
)

pon_transaction_begin() {
    mkdir /var/lock/fiberhome-pon-backup.lock 2>/dev/null || {
        echo 'Another PON backup/restore is running.' >&2
        return 1
    }
    PON_TMP=
    trap 'rm -rf "$PON_TMP"; rmdir /var/lock/fiberhome-pon-backup.lock' EXIT
    trap 'exit 1' HUP INT TERM
    PON_TMP="$(mktemp -d /etc/.pon-backup.XXXXXX)" || return 1
}

pon_atomic_copy() {
    cp "$1" "$PON_TMP/install" && chmod 600 "$PON_TMP/install" &&
        mv -f "$PON_TMP/install" "$2"
}

pon_backup_valid() {
    local expected actual
    pon_config_valid "$BACKUP_FILE" || return 1
    [ -s "$HASH_FILE" ] || return 1
    expected="$(cat "$HASH_FILE")" || return 1
    actual="$(sha256sum "$BACKUP_FILE")" || return 1
    [ "$expected" = "${actual%% *}" ]
}

# Older releases stored the checksum in a credential-bearing text file.
# Import only an exact digest match; never infer integrity from syntax alone.
pon_migrate_legacy_backup() (
    pon_transaction_begin || exit 1
    [ ! -e "$HASH_FILE" ] || exit 0
    pon_config_valid "$BACKUP_FILE" || exit 1
    expected="$(sed -n 's/^BACKUP_SHA256=\([0-9a-f]\{64\}\)$/\1/p' /etc/fiberhome_pon_info.txt)" || exit 1
    actual="$(sha256sum "$BACKUP_FILE")" || exit 1
    [ "$expected" = "${actual%% *}" ] || exit 1
    printf '%s\n' "$expected" > "$PON_TMP/hash" || exit 1
    pon_atomic_copy "$PON_TMP/hash" "$HASH_FILE" || exit 1
    chmod 600 "$BACKUP_FILE" /etc/fiberhome_pon_info.txt
)
