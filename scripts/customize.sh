#!/usr/bin/env bash
set -euo pipefail
TOP_DIR="$(pwd)"

# HG5585F CT/CU build preparation. All external inputs are pinned.
echo "=== [PonWrt-HG5585F] Preparing packages ==="
python3 scripts/check-hg5585f.py --feeds
[ -d package/luci-app-airoha-npu ] || { echo 'Missing tracked NPU status package' >&2; exit 1; }
if [ ! -d package/luci-theme-footstrap ]; then
    tmp_theme="$(mktemp -d)"
    trap 'rm -rf "$tmp_theme"' EXIT
    git init -q "$tmp_theme/footstrap"
    git -C "$tmp_theme/footstrap" fetch --depth=1 https://github.com/VizzleTF/luci-theme-footstrap.git fa481c3ef698dad754fff26df00177ccb0795c92
    git -C "$tmp_theme/footstrap" checkout --detach FETCH_HEAD
    if [ -d "$tmp_theme/footstrap/luci-theme-footstrap" ]; then
        cp -a "$tmp_theme/footstrap/luci-theme-footstrap" package/luci-theme-footstrap
    else
        cp -a "$tmp_theme/footstrap" package/luci-theme-footstrap
    fi
fi

python3 scripts/check-hg5585f.py --theme

# 4. 集成 Kahen 精华：自动连接 autocore 温度检测至 LuCI 状态界面
if [ -f "./scripts/integrate-temperature.py" ]; then
    echo "--> Running temperature integration..."
    python3 ./scripts/integrate-temperature.py .
fi

# Required patches must apply, or already be fully applied, to locked feeds.
bash scripts/apply-required-patch.sh feeds/pon_drivers \
    patches/01-pon-drivers-epon-laser-recovery.patch \
    patches/05-pon-drivers-xgpon-o5-ranging-ack-fix.patch
bash scripts/apply-required-patch.sh feeds/pon_userspace \
    patches/02-pon-userspace-loid-padding-wire-view.patch \
    patches/03-pon-userspace-iptv-bridge-mac-fix.patch \
    patches/06-pon-userspace-ctc-onu-sn-default.patch \
    patches/07-pon-userspace-huawei-omci-me.patch
./scripts/feeds install -p pon_drivers -f
./scripts/feeds install -p pon_userspace -f

# Package versions and hashes come from the locked packages feed.

# 7. 修复 ttyd 1.7.7 与 libwebsockets 5.1.0 外部 libuv 事件循环兼容问题（监听即退出）
if [ -d "./feeds/packages/utils/ttyd" ] && [ -f "$TOP_DIR/patches/ttyd-101-run-libuv-loop-directly-for-lws-5.1.patch" ]; then
    echo "--> Installing ttyd libwebsockets 5.1.0 event loop patch..."
    mkdir -p ./feeds/packages/utils/ttyd/patches
    cp -f "$TOP_DIR/patches/ttyd-101-run-libuv-loop-directly-for-lws-5.1.patch" \
        ./feeds/packages/utils/ttyd/patches/101-run-libuv-loop-directly-for-lws-5.1.patch
    ./scripts/feeds install -p packages -f ttyd
fi

# 7.1 修复 LuCI Web 刷写系统在大配置保留压缩超过 5 秒时过早重连刷新页面问题
if [ -d "./feeds/luci" ] && [ -f "$TOP_DIR/patches/04-luci-flash-wait-offline-before-reconnect.patch" ]; then
    if ! grep -q "waitOfflineThenReconnect" "./feeds/luci/modules/luci-mod-system/htdocs/luci-static/resources/view/system/flash.js" 2>/dev/null; then
        echo "--> Applying LuCI flash wait-offline-before-reconnect patch..."
        (cd feeds/luci && git apply --check "$TOP_DIR/patches/04-luci-flash-wait-offline-before-reconnect.patch" && git apply "$TOP_DIR/patches/04-luci-flash-wait-offline-before-reconnect.patch")
    fi
    ./scripts/feeds install -p luci -f luci-mod-system
fi

# 7.2 修复 rtp2httpd init 脚本在未设置可选布尔字段时触发 BusyBox ash "out of range" 警告
RTP2HTTPD_INIT="./feeds/packages/net/rtp2httpd/files/rtp2httpd.init"
if [ -f "$RTP2HTTPD_INIT" ] && grep -q '\[ "\$val" -eq "1" \]' "$RTP2HTTPD_INIT"; then
    echo "--> Patching rtp2httpd init boolean comparisons..."
    sed -i \
        -e 's/\[ "\$val" -eq "1" \]/[ "${val:-0}" = "1" ]/' \
        -e 's/\[ "\$enabled" -eq "1" \]/[ "${enabled:-0}" = "1" ]/' \
        "$RTP2HTTPD_INIT"
    ./scripts/feeds install -p packages -f rtp2httpd
fi

# 7.3 禁用 Rust CI LLVM 预编译包下载（旧版 1.96.1 归档已在 ci-artifacts.rust-lang.org 过期返回 404）
RUST_MAKEFILE="./feeds/packages/lang/rust/Makefile"
if [ -f "$RUST_MAKEFILE" ] && grep -q -- '--set=llvm.download-ci-llvm=true' "$RUST_MAKEFILE"; then
    echo "--> Disabling Rust download-ci-llvm in lang/rust Makefile..."
    sed -i 's/--set=llvm.download-ci-llvm=true/--set=llvm.download-ci-llvm=false/' "$RUST_MAKEFILE"
    ./scripts/feeds install -p packages -f rust
fi

# 8. 规避 Airoha 架构下非必要 feed 循环依赖 (如无用的 squeezelite 音频)
if [ -L "./package/feeds/packages/squeezelite" ]; then
    rm -f "./package/feeds/packages/squeezelite"
fi

echo "=== [PonWrt-HG5585F] Build preparation complete ==="
