# HG5585F CT/CU 验证记录

日期：2026-12-25。以下为基线同步至 Linux `6.18.67` / `pbs05/ponwrt 22ef18f9` / OpenWrt `2026-12-23`、PON feeds 升级与 `mt76`/NPU 三重防护更新后的主机侧源码验证基线，不是完整固件编译或真机硬件认证。

## 已执行

- `bash scripts/test-hg5585f.sh`：20 项回归测试全部通过，无跳过。
  - 备份测试（6 项）：空配置、畸形配置、复制失败、校验失败、0600 权限、上一代备份、重启失败、初始化恢复，以及旧脚本和旧校验记录迁移（使用由固定源码构建的实际 UCI 解析器）。
  - 升级与诊断测试（3 项）：UBI 卷名/空目录校验、基础诊断包排除敏感哨兵内容、0600 权限、锁清理及 ACL 分离。
  - 构建与工具链缓存测试（8 项）：CT/CU profile 限制、四镜像完整收集与缺失/额外产物拒绝、必选补丁幂等与冲突中止、toolchain-cache 哈希/密钥与完整性拒绝。
  - NPU 固件测试（3 项）：校验 `pbs05 #140` 原厂固件与 `data.bin` 固定 SHA256，现场运行 `tdma_length_guard.py -> pipeline_order.py -> tdma_enqueue_lock.py` 验证三重防护输出大小与 SHA256 一致性，测试原厂/数据/输出多区域单比特损坏拒绝以及 `python3 -O` 下仍拒绝异常。
- feeds 与补丁链验证：
  - `python3 scripts/check-hg5585f.py --feeds` 核对 `pon_drivers`（`bea1486f`）与 `pon_userspace`（`c5c145a5`）锁定提交；`./scripts/feeds install -a` 与连续两次 `bash scripts/customize.sh` 均幂等成功，包括 `01`/`05`（`pon_drivers`）、`02`/`03`/`06`/`07`（`pon_userspace`）、主题固定校验、温度集成、`ttyd`、`LuCI` 与 `rtp2httpd` 修改。
  - `pon_userspace` Rust 单元测试（`cargo test`）：59 项单元测试全部通过（涵盖 `02`/`03`/`06`/`07` 补丁的 LOID 对齐、CTC 38/54B ONU SN 默认值与华为 MA5800 OMCI ME 能力/扩展 CREATE）。
  - 内核与驱动补丁：Linux `6.18.67` 完整通用补丁与 `target/linux/airoha/patches-6.18/` 全部补丁应用通过（零错误），`997` 与 `998-14` 通过反向应用检查；`package/kernel/mt76/patches/`（`100`、`110`、`136`、`138`）全部零模糊通过 `git apply --check`，`136` 通过反向检查。
  - 配置整合：`./scripts/kconfig.pl + configs/an7581.config configs/release.config > .config && make defconfig` 生成最终配置并确认启用三项 `CONFIG_AIROHA_MT7916_*` 防护开关，且 `python3 scripts/check-hg5585f.py --config .config --feeds --theme` 返回 0。

## 限制与待验证

- 本次尚未执行完整工具链、内核、模块或固件镜像编译（`make -j$(nproc)`），未生成可刷写的升级产物；主机侧补丁与配置验证不能替代实机编译。
- 尚未进行 HG5585F CT / CU 真机刷写、EPON/GPON/XG-PON OLT 互通、2.5G PCS/HSGMII 链路稳定性、MT7916 双频 Wi-Fi 并发、IPv4/IPv6 PPPoE、IPTV、断电恢复及长期稳定性测试；CT 与 CU 两种硬件须分别验收。
- `make defconfig` / feeds 索引仍提示预存的非目标组件警告（`luci-app-honk` 依赖名称、`video` feed 的 `qt6quick`/`qt6svg` 与 `qt5base`/`fwknopd` Kconfig 递归提示），不属于本次改动范围且未影响 HG5585F 所需包配置。
- Wi-Fi NPU RX 在 `136` 补丁下维持隔离（同时阻断 `npu_intra_bss_offload` 与 `npu_fast_flag`），即使 NPU 固件已包含构建期三重防护。闭源固件运行语义与稳定性仍须真机验证后才能评估是否放开。

## 后续验收

建议通过 GitHub Actions 手动编译生成 CT/CU 四镜像并核对 `sha256sums` 与 `source-manifest.json`，再分别在 CT 与 CU 真机上验证冷启动、升级配置保留、XG-PON/EPON 注册、CTC ONU SN / 华为 OMCI 互通、WAN 重拨、IPv4/IPv6 PPPoE、IPTV 组播及双频 Wi-Fi 稳定性。

---

历史基线（2026-12-05）：首次从 `a8429213` 派生的 16 项回归基线验证已包含并扩展于上述 2026-12-25 验证项中。
