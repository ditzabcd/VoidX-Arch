# voidx-kernel

Custom Arch Linux stable kernel for the Lenovo IdeaPad with AMD A4-9125
(Stoney Ridge), two CPU threads, SATA storage, RTL8821CE Wi-Fi and RTL810xE
Ethernet. Built with LLVM/Clang (`-O2 -march=x86-64-v3`) without LTO.

The build applies `localmodconfig`, then an explicit hardware fragment. It
retains AMDGPU, Realtek ALC236 audio (ALC269 driver), AMD HDMI audio,
the USB webcam, keyboard, touchpad, USB HID/storage, optical drive,
ext4/VFAT, FUSE, suspend, thermal control and ACPI CPU frequency scaling.
Other CPU vendors, selected unrelated chipset drivers, unused audio codecs,
Bluetooth (including the onboard Realtek adapter), virtual-machine device
drivers and debug instrumentation are disabled. Wi-Fi remains supported.

The profile excludes KVM host acceleration, hypervisor guest support,
Xen/Hyper-V/VMware/VirtualBox integration, Virtio/vhost/vDPA, VFIO device
passthrough, VM sockets, QEMU panic reporting, VM generation ID, virtual GPUs,
simulated USB/audio drivers and NT synchronization emulation (`ntsync`).
Userspace emulators can still run in software; this removes kernel support
and does not uninstall applications. Ordinary 32-bit application support is
retained.

ZRAM uses LZ4 as its only backend; zswap is disabled. ZRAM swap still needs
userspace setup, for example `zram-generator`. This profile does not support
hibernation, Bluetooth peripherals, kernel VM acceleration/integration, USB
audio, NVMe or filesystems excluded by the fragment.
Rebuild with the relevant options before adding unsupported hardware.

Removing unloaded modules mainly saves disk space and build time. Runtime
memory and responsiveness must be measured on the target laptop; this profile
does not claim a measured speedup or an absolute minimum kernel size.

Optional debugfs interfaces, printk indexing/caller metadata, early USB debug
consoles, SCSI/GPU debug logging, scheduler/page-pool statistics, DAMON monitoring,
runtime tests and kexec/crash-dump/live-update support are disabled. Debugfs-based
GPU tuning tools are unavailable with this profile. Normal kernel error logging,
panic backtraces, a 128 KiB log buffer and security auditing remain available.
`quiet` still permits urgent errors on the console. The one-time boot check for
writable/executable mappings remains enabled; it has no ongoing memory cost.

Fixed desktop preemption and idle tick suppression are retained. The profile
supports two CPUs with `SMP=y`, `MAXSMP=n` and `NR_CPUS=2`; disabling Arch's
maximum-SMP setting prevents it from forcing 8192 CPUs during `olddefconfig`.
CPU time accounting uses ticks instead of full-dynticks boundary tracking.
MGLRU, PSI, power-efficient
workqueues, CPU frequency scaling and normal security/systemd BPF support remain
enabled. Compilation stays at `-O2`; no measured speedup is implied.

## Arch Linux

Install the package:

```sh
sudo pacman -U linux-voidx-*.pkg.tar.zst
```

Create `/boot/loader/entries/arch-voidx.conf` for `systemd-boot` (copy `options` from your existing entry):

```ini
title   Arch Linux (VoidX)
linux   /vmlinuz-linux-voidx
initrd  /initramfs-linux-voidx.img
options root=PARTUUID=<YOUR-PARTUUID> zswap.enabled=0 rw
```

## ZRAM setup

Install `zram-generator` and create `/etc/systemd/zram-generator.conf`:

```ini
[zram0]
zram-size = ram / 2
compression-algorithm = lz4
swap-priority = 100
```

The size is a limit on uncompressed swap data, not RAM reserved at boot.
Choose a size based on memory pressure and compression statistics.

## Configuration checks

CI checks every fragment request after `olddefconfig` and publishes the resolved
`config-<kernel-version>` alongside the Arch package. A dependency may promote
a requested module to built-in; other enabled-value mismatches fail the build.
`EXPERT` enables per-vendor and per-codec switches and necessarily selects
`DEBUG_KERNEL`; tracing and individual debug instrumentation remain disabled
explicitly. Shared helpers such as `snd_hda_intel` and `aesni_intel` remain where
required by the AMD/Realtek hardware or Kconfig. The historical `voidx.lsmod`
snapshot includes Bluetooth and KVM modules; the fragment deliberately
overrides those entries after `localmodconfig`.

Run the check against a resolved kernel configuration:

```sh
python3 scripts/check-config.py /path/to/linux/.config config/voidx.fragment
python3 -m unittest discover -s tests
```

Before relying on a new build, test boot, CPU frequency scaling, suspend/resume,
Wi-Fi, internal/HDMI audio, webcam, touchpad and USB hotplug. Keep a
working fallback kernel entry while validating the new build. The workflow
publishes Arch packages; it does not produce a generic cross-distro tarball.

## Telegram build status

Set the repository secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to enable
notifications. The workflow updates one message with five stages, elapsed time,
the current compile task, and a button to the Actions log. A successful build
shows the kernel version, package size, brief changelog and release button.
Failures show a bounded error excerpt; cancellation has its own final status.
Failed compilation logs are also uploaded as an Actions artifact for seven days.

The helper in `scripts/telegram-status.py` escapes HTML, strips terminal control
codes, redacts configured tokens, handles Telegram rate limits and reports API
failures without failing the kernel build. Missing secrets disable notifications.
The test suite mocks HTTP calls and never sends Telegram messages.

## License

Copyright (c) 2026 ditzz — All Rights Reserved. See [LICENSE](LICENSE).
Modifications and derivative works are not permitted.
