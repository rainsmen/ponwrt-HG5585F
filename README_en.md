# PonWrt-HG5585F · CT / CU

[中文](README.md) · [Changes](CHANGELOG.md) · [Validation](docs/validation.md)

Fork of wuziwei/ponwrt-ZN504-HG5585F at a8429213eedf3557a43f0a17fea3b60e31058bc5,
based on PonWrt / ImmortalWrt. Only standard FiberHome HG5585F CT and CU image
profiles are registered. Other devices and USB/SFP modifications are unsupported.
Inherited generic OpenWrt sources, shared drivers and history are retained.

GitHub Actions are enabled for manual builds. Publishing remains opt-in and creates
a prerelease after CT/CU image and checksum checks. No firmware from this branch
has passed hardware validation.

## Behavior

- CT/CU use host Wi-Fi RX and retain WED TX configuration. NPU Wi-Fi RX is blocked
  before publishing DMA addresses, and `npu_intra_bss_offload` / `npu_fast_flag`
  remain quarantined off for HG5585F CT/CU. This isolates the unverified recovery/replay
  path; the 98K NPU firmware package uses `pbs05` #140 stock firmware with a
  verified three-guard build pipeline (`tdma_length_guard`, `pipeline_order`,
  `tdma_enqueue_lock`), which still awaits on-device validation.
- A mailbox transport failure quarantines its shared buffer until reboot.
- PON backups validate UCI structure and SHA256, reject empty input, preserve the
  previous verified generation, and report copy/restart errors.
- IPTV no longer guesses the BNG from the first FDB/neighbour entry.
- Basic diagnostics exclude credentials, logs and packet captures. Sensitive raw
  exports require a separate ACL and explicit confirmation. Network addresses still
  appear in basic bundles.
- Feeds and external theme commits are locked (including updated PON feeds and
  `pbs05/mt76` on a Linux 6.18.67 / `pbs05` + OpenWrt 2026-12-23 core base; see
  [CHANGELOG.md](CHANGELOG.md)); required patch conflicts stop builds.

See the Chinese README for exact build commands. The collector requires exactly
four nonempty images: CT/CU recovery and sysupgrade, plus checksums, configuration
and a source manifest. Do not infer hardware compatibility from a filename.

Legacy checksums are migrated only when they match the backup. Missing or mismatched checksums require manual review. Back up a working
configuration again to migrate. Remove legacy sysupgrade entries preserving the
backup/restore executables before upgrading, so old scripts cannot replace fixes.

Compilation results are recorded in the corresponding Actions run and Release.
Flashing, OLT interoperability and performance testing remain pending. Previous upstream throughput and “complete fix” claims are not
claims made by this fork.

Toolchains are cached in Actions cache and this repository's toolchain-cache Release.
Exact keys cover source inputs, configuration, host compiler/OS and build path.
Release parts use SHA256 verification; restored build state still passes make
dependency checks. The first build creates its own cache, without importing another
repository's executable toolchain. Cache publication occurs before firmware compilation.
