# PonWrt-HG5585F 变更记录

## 2026-12-25 · 上游基线同步、PON 互通与 mt76/NPU 三重防护升级（待编译/真机验收）

### 核心基线与系统安全/网络同步

- OpenWrt / Airoha 基础同步至 `pbs05/ponwrt` `22ef18f9`（Linux `6.18.67`），纳入 BBRv3/switchdev 适配、5 项 Airoha 核心修复（`999`/`999-01..04`）、PPE/QDMA 修复（`998-03`/`998-04`/`998-13`），并纳入 4 项 AN7581 硬件/NAND 修复：`998-05`（PCS 错误上报）、`998-06`（HSGMII 2500Base-X RX lock 恢复）、`998-15`（PPE0/PPE1 同步 MTU 与 UPDMEM）及 `902`（SkyHigh SPI-NAND ready bit 规避）。
- 同步 OpenWrt `2026-12-23`（`69400810`）核心安全与网络组件：`ustream-ssl`（保留 `libustream-openssl` 为默认变体）、`procd`、`netifd`（保留 `100-system-linux` 补丁）、`dnsmasq`（同步配套 `network.sh`）及 `iw`；核对保留 `openssl 3.5.10`、`dropbear 2026.95`、`odhcp6c`、`ucode` 及 `cli` EOF 修复。
- `firewall4` 维持 `2026-10-29`（`e6f600c4` 及现有 `001..004` 补丁）以保持 fullcone 补丁兼容；`packages`/`luci`/`routing`/`telephony`/`video` 与 `footstrap` 维持原锁定提交。
- 保留全部本地加固：只保留标准 HG5585F CT/CU 目标、CT USB 2.0 PHY 锁定、MAC NVMEM `#nvmem-cell-cells = <1>` 声明、`platform.sh` UBI 卷与 variant 校验、`997` NPU mailbox 故障隔离及只读版 `998-14` IPv6 WED / 桥接 SMAC 修复；未引入激进中断亲和性、调优热插拔与无锁 UPDMEM 写入。

### 方案 A：PON 驱动与用户态守护进程升级

- `pon_drivers` 升级至 `bea1486fc63c4ad4c381fb179848b64b1a64e04b`，重基于当前基线适配 `01-pon-drivers-epon-laser-recovery.patch`（保留上游 `airoha_xpon_epon_arm_tx` 与 `AIROHA_XPON_RESTART_MBI_OVERRUN`），新增 `05-pon-drivers-xgpon-o5-ranging-ack-fix.patch`（XG-PON O5 `CUR_PIK_INDEX` 刷新与 `TX_SYNC_READY` 等待）。
- `pon_userspace` 升级至 `c5c145a5dd551d78ae6384627b3257d3809ffdff`，重基于当前基线适配 `02-pon-userspace-loid-padding-wire-view.patch`，保留 `03`，新增 `06-pon-userspace-ctc-onu-sn-default.patch`（默认恢复标准 CTC 2.1/3.0 38/54 字节 `LEAF_ONU_SN` 并提供 `onu_sn_format` 选择）与 `07-pon-userspace-huawei-omci-me.patch`（华为 MA5800 扩展 OMCI `CREATE`、G.988 PM ME、非通告 ME 350/373 及 `omcc_version` 控制）。

### 方案 B：mt76 与 MT7916 NPU 三重防护固件流水线

- `package/kernel/mt76` 切换为 `pbs05/mt76`（`5971819bec208570ae56cb391b5a9ee3a2d89101`），引入 `138`（上游 SER/PS/MT7916 CCA/mutex 修复）并重新锚定 `136-mt7915-quarantine-hg5585f-npu-rx.patch`（维持 HG5585F CT/CU 的 NPU RX 隔离，同时默认关闭 `npu_intra_bss_offload` 与 `npu_fast_flag`）。
- `package/firmware/airoha-en7581-mt7916-npu-firmware` 升级为 `pbs05 #140` 原厂 98K 固件、构建期三重防护脚本（`tdma_length_guard.py`、`pipeline_order.py`、`tdma_enqueue_lock.py`）与无 `assert` 校验脚本 `verify_npu_firmware.py`（固定校验原厂固件、`data.bin` 与三重防护输出 SHA256），并在 `configs/release.config` 中启用全部三项 `CONFIG_AIROHA_MT7916_*` 构建开关。

验证结果与待验证项见 `docs/validation.md`。本次尚未执行完整固件编译与真机刷写验证。

## 2026-12-05 · 启用手动云编译与工具链缓存

- 经授权启用 Actions，同时编译 CT/CU，产物检查成功后按输入选项发布预发布 Release。
- 增加精确键 Actions 工具链缓存及 toolchain-cache Release 备份，校验分卷 SHA256，恢复后检查构建依赖。
- 工具链完成后立即缓存，固件包构建失败不影响已保存的工具链；不自动导入第三方工具链。
- 固件 Release 包含四镜像、校验和、构建配置、源码清单与对应运行链接；未进行硬件验收。

以下为最初源码修复阶段的历史记录。

## 2026-12-05 · CT/CU 源码修复基线（未发布固件）

本次从 a8429213 派生，只保留标准 HG5585F CT/CU 的构建与发布入口。
仓库 Actions 关闭；只保留手动 workflow，发布默认关闭且仅允许 prerelease。

### 修复

- 修正空 PON 配置覆盖备份；增加真实 UCI 校验、SHA256 核验、0600 权限、互斥、原子替换、上一代备份及明确失败状态。
- 初始化不覆盖已有备份；恢复使用完整 PON 重启流程，明确区分落盘、重启与 OLT 注册。
- 校验后迁移旧备忘录中的备份 SHA256；初始化从 /rom 恢复新版备份/恢复脚本，清理旧脚本的升级保留条目。
- 升级前检查 UBI 卷名及实际目录，不再错误依赖查找函数退出码。
- 补全 MAC NVMEM 参数声明，并同步共享消费者；移除改装 USB/SFP 镜像兼容身份，加入运行中 variant 检查。
- 补充标准 USB LED trigger 模块。
- 移除猜测 IPv6 网关、热插拔强制关闭 Tailscale 接收路由的逻辑。
- IPTV 不再将任意 FDB/邻居表首项固定为 BNG；保留组播端口关闭学习的处理。
- 分离基础与敏感诊断包，限制原始包/日志权限；私有临时文件、并发互斥和原子发布；抓包等待超时会报告失败。
- NPU 固件校验固定输入和输出 SHA256，检查完整补丁区域，在包构建中强制执行；包括 python -O 下的损坏检测。
- 同时校验 NPU data 固件；修正内核 994 补丁与固定源码不匹配的上下文。
- mailbox 等待失败后禁止复用共享 DMA 缓冲区，避免把迟到完成交给新请求。
- feeds / 主题固定提交，必需补丁冲突停止构建；产物检查必须具有 CT/CU 四个镜像，拒绝额外硬件 ITB。

### 隔离措施与未解决边界

HG5585F 的 Wi-Fi NPU RX 在驱动中被隔离，普通 RX 和 WED 配置保留。
此措施阻止进入未证实的 DMA 恢复/回收与 PN 校验路径，**不声称实现了闭源 NPU 安全重启或证明其防重放行为**。
重新启用必须先证明 DMA drain、故障恢复和 replay/duplicate 语义，并完成真机测试。

NPU 二进制哈希以继承仓库中的文件为基准，原始输入哈希由撤销两个跳转补丁并截取原长度还原。
这是可重复性与完整性约束，不是厂商签名或固件安全认证。

PON drivers 固定 2789b970a6bfcc5ee56cee699622201b8061b67c，userspace 固定
cce9d756742487b378749c606b30e13ee9b0f093；均是原补丁可完整应用的最近上游基线。
相较审查时上游 HEAD，分别落后第一父链两步。后续上游 EPON arm_tx retry 和 active_serial_number
变更未在此轮合并；不将固定旧基线描述为包含这些更新。未来升级须重新协调补丁并测试。

验证结果与待验证项见 docs/validation.md。此次不创建固件 Release，不触发云编译。
