# PonWrt-HG5585F · CT / CU

[中文](README.md) · [Changes](CHANGELOG.md) · [Validation](docs/validation.md)

Fork of wuziwei/ponwrt-ZN504-HG5585F at a8429213eedf3557a43f0a17fea3b60e31058bc5,
based on PonWrt / ImmortalWrt. Only standard FiberHome HG5585F CT and CU image
profiles are registered. Other devices and USB/SFP modifications are unsupported.
Inherited generic OpenWrt sources, shared drivers and history are retained.

GitHub Actions are disabled. The sole workflow is manual-only, with publishing
disabled by default. No firmware from this branch has passed hardware validation.

## Behavior

- CT/CU use host Wi-Fi RX and retain WED TX configuration. NPU Wi-Fi RX is blocked
  before publishing DMA addresses, even if npu_enable=1 is requested. This isolates
  the unverified recovery/replay path; it does not repair or certify vendor firmware.
- A mailbox transport failure quarantines its shared buffer until reboot.
- PON backups validate UCI structure and SHA256, reject empty input, preserve the
  previous verified generation, and report copy/restart errors.
- IPTV no longer guesses the BNG from the first FDB/neighbour entry.
- Basic diagnostics exclude credentials, logs and packet captures. Sensitive raw
  exports require a separate ACL and explicit confirmation. Network addresses still
  appear in basic bundles.
- Feeds and external theme commits are locked; required patch conflicts stop builds.

See the Chinese README for exact build commands. The collector requires exactly
four nonempty images: CT/CU recovery and sysupgrade, plus checksums, configuration
and a source manifest. Do not infer hardware compatibility from a filename.

Legacy checksums are migrated only when they match the backup. Missing or mismatched checksums require manual review. Back up a working
configuration again to migrate. Remove legacy sysupgrade entries preserving the
backup/restore executables before upgrading, so old scripts cannot replace fixes.

Full firmware compilation, flashing, OLT interoperability and performance testing
remain pending. Previous upstream throughput and “complete fix” claims are not
claims made by this fork.
