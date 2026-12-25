# PonWrt-HG5585F · 电信 CT / 联通 CU

[English](README_en.md) · [变更记录](CHANGELOG.md) · [验证与限制](docs/validation.md)

这是从 [wuziwei/ponwrt-ZN504-HG5585F](https://github.com/wuziwei/ponwrt-ZN504-HG5585F)
派生的 HG5585F 专用分支，基线为 a8429213eedf3557a43f0a17fea3b60e31058bc5。
继承 PonWrt / ImmortalWrt 的开源基础与许可证。

**只提供标准 HG5585F CT、CU 两个设备目标。GitHub Actions 采用手动触发，固件发布为未经真机验收的预发布版本。**
源码修复和自动回归不代表完成刷机、OLT 互通或性能验收；具体编译结果以对应 Actions 运行和 Release 为准。

| 目标 | 型号 | 板级差异 |
| --- | --- | --- |
| fiberhome_hg5585f-ct | 烽火 HG5585F 电信版 | 外置 GPY211 / GDM4 网口路径 |
| fiberhome_hg5585f-cu | 烽火 HG5585F 联通版 | 内部交换机 PHY 映射 |

不构建 ZN504、ZN515、Nokia 等其他设备，也不支持 USB/SFP 改装版。
继承的通用 OpenWrt 源码、共享驱动和历史记录仍保留；本项目注册的 AN7581 镜像 profile 只有 CT/CU。
标准板载 USB 功能保留，不能与 USB/SFP 改装设备混用。

## 当前行为

- Wi-Fi 使用普通主机接收路径，保留原有 WED 发送配置。**CT/CU 禁止启用 98K NPU Wi-Fi RX**，即使手动设置 `npu_enable=1`、`npu_intra_bss_offload=1` 或 `npu_fast_flag=1`，在 136 隔离补丁下也会被阻断在发布 DMA 地址之前。
- 98K NPU 固件包采用原厂基础固件加构建期三重防护流水线（TDMA 长度防护、双核管线顺序与 fence、TDMA 入队串行锁）并强校验原厂/数据/输出 SHA256；该隔离与构建防护**仍待真机验收，不保证闭源 NPU 的全部运行语义**。
- NPU mailbox 未确认完成后锁存故障，禁止复用同一缓冲区。故障需要重启检查，不能将迟到响应当成下一次请求完成。
- PON 配置备份检查 UCI 语法、PON section 和 SHA256；空/无效配置不能覆盖备份。恢复失败返回错误，保存配置不等于 OLT 已上线。
- IPTV 补丁仅控制组播/IGMP 端口学习，不将 FDB 第一项猜作业务网关，不保证解决所有运营商的 1302 错误。
- 基础诊断包不包含配置、认证状态、日志或 pcap；仍包含网络地址。敏感原始诊断须单独授权并明确确认，不能公开分享。

## 构建与产物

Actions 已获授权启用；唯一 workflow 只有 workflow_dispatch，没有 push、schedule 触发器。
选择 publish=true 后，两版四个镜像检查和校验和复核通过才生成 prerelease。

工具链采用 Actions cache 和本仓库 toolchain-cache Release 双层缓存。缓存键覆盖工具链、主机工具、内核头文件相关源码、构建脚本、最终配置、系统/编译器信息和构建路径，仅精确匹配时恢复。
Release 缓存分卷并校验 SHA256，保存安装目录及构建状态，恢复后仍执行 make 依赖检查。首次需完整生成；不直接复用其他仓库的预编译工具链。
工具链成功后即保存缓存，后续软件包编译失败也不丢失该阶段成果；源码下载另有 dl 缓存。

在准备好 OpenWrt 构建依赖的 Linux 主机上：

~~~sh
git clone https://github.com/rainsmen/ponwrt-HG5585F.git
cd ponwrt-HG5585F
./scripts/feeds update -a
python3 scripts/check-hg5585f.py --feeds
./scripts/feeds install -a
bash scripts/customize.sh
./scripts/kconfig.pl + configs/an7581.config configs/release.config > .config
make defconfig
python3 scripts/check-hg5585f.py --config .config --feeds
bash scripts/test-hg5585f.sh
make download -j"$(nproc)"
make -j"$(nproc)"
python3 scripts/check-hg5585f.py --collect bin/targets/airoha/an7581
~~~

目标产物为 CT、CU 各一个 recovery.itb 与 sysupgrade.itb，共四个镜像。
收集脚本拒绝缺失、空文件及其他硬件的 ITB，并生成 sha256sums、build.config 和 source-manifest.json。
校验值证明文件一致性，不证明适合你的设备或已经实机验证。

所有 feeds 和额外主题来源均固定提交。PON 两个 feed 与 mt76 已同步至验证后的较新锁定基线，具体取舍见 [CHANGELOG.md](CHANGELOG.md)；
更新锁定版本时必须重新检查补丁，冲突会中止构建。其他包版本沿用锁定 feed，不再用脚本任意替换版本及源码哈希。

## 配置保护与升级

~~~sh
backup-fiberhome-pon.sh
restore-fiberhome-pon.sh
~~~

备份文件和校验文件分别为 /etc/fiberhome_pon_backup.uci、/etc/fiberhome_pon_backup.sha256，权限 0600。
有效的上一代备份保留为 .previous；两文件更新被断电打断时，恢复会拒绝校验不匹配的数据。
初始化遇到有效配置与已有备份时不会自动覆盖备份；主动改好认证后应手动备份。
旧版本备忘录中存在且与备份匹配的 SHA256 会自动迁移；缺失或不匹配时拒绝自动恢复。

不要沿用旧版本 sysupgrade.conf 中保存备份/恢复脚本本身的条目，否则可能覆盖本分支的修复脚本。
本分支初始化会清理这些历史条目，并从 /rom 恢复新版脚本。跨分支升级前请另外离机保存配置与原厂校准数据。
本分支未提供通用首次刷机教程；必须确认 CT/CU 板型和现有 UBI/引导链，不能把固件名当作刷写兼容性证明。

## 验证边界

不继承“100% 直转”“彻底根治”“零丢配置”“零冲突调度”等保证。
优先验证冷启动、WAN 重拨、Wi-Fi 异常恢复、双频并发、IPv4/IPv6 PPPoE、IPTV 和升级保留，
再比较吞吐、丢包、延迟与 CPU 占用。CT 与 CU 的结果应分别记录。
