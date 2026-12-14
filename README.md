# VoidX-Zen

VoidX builds the Arch Linux `linux-zen` kernel for one Lenovo IdeaPad 330-14AST
(81D5) with an AMD A4-9125. GitHub Actions publishes the `linux-voidx` package
and its resolved configuration in [Releases](https://github.com/ditzabcd/VoidX-Arch/releases).

## Install on Arch Linux

**Installing Zen replaces the previous VoidX kernel.** Keep a working boot entry
for a separately installed kernel and save the previous package for rollback.
The default VoidX initramfs preset alone cannot boot the previous kernel.

Keep AMD microcode and the AMDGPU and Realtek firmware installed. Download one
Zen package into an empty directory and run

```sh
sudo pacman -U ./linux-voidx-*.zen*-x86_64.pkg.tar.zst
```

Check the mkinitcpio output before rebooting. Existing VoidX systemd-boot entries
use the same paths. For a new `/boot/loader/entries/arch-voidx.conf`, copy the
root options and any separate microcode `initrd` line from the working entry.
Place that microcode line before the main initramfs.

```ini
title   Arch Linux (VoidX-Zen)
linux   /vmlinuz-linux-voidx
initrd  /initramfs-linux-voidx.img
options root=PARTUUID=<YOUR-PARTUUID> rw
```

## Laptop profile

| Component | Kernel support |
| --- | --- |
| AMD A4-9125, two cores | LLVM/Clang `-O2`, Zen ISA level 3 (`x86-64-v3`), `-mtune=bdver4` for Excavator, no LTO or runner-native tuning |
| Scheduling | EEVDF, fixed preemption, 250 Hz active tick, tickless idle, high-resolution timers, tick accounting |
| CPU and platform power | `acpi-cpufreq` with `schedutil`, `menu` idle governor, power-efficient workqueues, ACPI suspend, thermal control, `k10temp`, `fam15h_power`, SP5100 watchdog |
| Radeon Stoney `1002:98e4` | AMDGPU with DC/DCE and ACP, SimpleDRM during boot, native AMD IOMMU |
| Audio | Realtek ALC236 via the ALC269 family, ATI HDMI, HDA power-save timeout of 5 seconds |
| Network | RTL8821CE `10ec:c821` via `rtw88_8821ce`, RTL810xE `10ec:8136` via `r8169` and Realtek PHY |
| Storage | AHCI SATA SSD and optical drive, ext4, VFAT, FUSE, USB storage and UAS |
| Input and camera | i8042 keyboard, Lenovo hotkeys, ELAN0622 via `elan_i2c` on AMD0010 DesignWare I²C, generic USB keyboard and mouse, UVC webcam, xHCI and EHCI |

The profile disables Zen Interactive to prioritize power use. PCIe defaults to
`powersave` subject to firmware and link capabilities. SATA uses policy `3`
(`med_power_with_dipm`). Wi-Fi power saving defaults on and the USB autosuspend
delay is two seconds for eligible devices. Userspace and drivers can override
these defaults. The laptop's existing power settings use `schedutil` and AMDGPU
`auto`. Battery life and responsiveness still need measurement on this laptop.

`SMP=y`, `MAXSMP=n` and `NR_CPUS=2` prevent Arch's maximum-SMP setting from
overriding the CPU limit. MGLRU, PSI, transparent huge pages on `madvise`,
32-bit application support, security auditing and systemd BPF support remain.

The build excludes Bluetooth, KVM, guest and virtual devices, VFIO, `ntsync`,
NVMe, USB audio, serial adapters, generic I²C HID, joystick support, KFD compute
and hibernation. Rebuild the profile before using unsupported hardware.

`EXPERT` selects `DEBUG_KERNEL` for the hardware switches. The profile disables
debugfs, BTF, ftrace, profiling, dynamic debug, KFENCE, lockup and hung-task
detectors, delay accounting, scheduler statistics, DAMON and crash dumps.
Kernel errors, a 128 KiB printk buffer, ORC backtraces and the boot-time W+X
check remain available. Debugfs-based GPU tools cannot run with this profile.

## Configure ZRAM

ZRAM supports only LZ4. The kernel disables zswap, ZRAM writeback and secondary
compression. Kernel image compression uses LZ4 and module files use Zstandard.
Install `zram-generator` and match the laptop's 2 GiB swap configuration in
`/etc/systemd/zram-generator.conf` if it isn't already configured.

```ini
[zram0]
zram-size = 2048
compression-algorithm = lz4
swap-priority = 100
```

The size limits uncompressed swap data. Physical memory usage grows on demand.

## Verify after reboot

```sh
uname -r
zcat /proc/config.gz > /tmp/voidx-running.config
python3 scripts/check-config.py /tmp/voidx-running.config config/voidx.fragment
cat /sys/devices/system/cpu/cpufreq/policy*/scaling_driver
cat /sys/devices/system/cpu/cpufreq/policy*/scaling_governor
cat /sys/module/pcie_aspm/parameters/policy
cat /sys/block/zram0/comp_algorithm
swapon --show
```

Look for `-zen` and `-voidx` in the release, `acpi-cpufreq` and `schedutil` on
both policies, and `[lz4]` as the sole ZRAM compressor. Test Wi-Fi, Ethernet,
audio, webcam, touchpad, USB hotplug and suspend/resume before relying on the
new kernel. To roll back, boot the independent kernel and reinstall the saved
VoidX package with `pacman -U`.

## Build and validate

Run [Build VoidX-Zen Kernel](https://github.com/ditzabcd/VoidX-Arch/actions/workflows/build-voidx.yml)
manually or push code changes to `main` or `master`. CI fetches Arch's
`linux-zen` recipe, applies its Zen patch and builds the kernel package without
headers or documentation. The workflow checks source checksums and skips PGP
signature verification.

1. `localmodconfig` reads module names from [voidx.lsmod](config/voidx.lsmod),
   including previously used USB storage. The list has one name per line.
2. CI merges [voidx.fragment](config/voidx.fragment), runs `olddefconfig` and
   checks each request. Kconfig may promote a module to built-in. The checker
   also rejects new ZRAM backends.
3. CI checks the packaged image, kernel release, package name and loadable
   modules. [check-modules.py](scripts/check-modules.py) allows shared HDA,
   networking, V4L2 and crypto helpers alongside the inventory. Built-in drivers
   are controlled by Kconfig. Shared drivers can support additional devices.
4. Each `voidx-zen-*` release includes the package and `config-<kernel-version>`.
   Failed builds retain available logs and resolved configuration for seven days.

### Build cache

Actions saves the completed package and resolved configuration before checking
the package contents. A matching recipe, Arch config, toolchain, compiler flags,
fragment and module list let a retry skip compilation. CI still checks the
configuration and installed modules before publishing.

On a package cache miss, Clang uses up to 4 GB of `ccache` storage. CI reports
hits and misses and saves populated compiler caches even if compilation fails.
A first build or an evicted cache can still require a full compile.

Run the local tests with `python3 -m unittest discover -s tests`. The tests
mock Telegram transport. Setting `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
in GitHub Actions enables one message with five build stages, elapsed time,
build progress and a release link or failure summary.

## License

Copyright (c) 2026 ditzz — All Rights Reserved. See [LICENSE](LICENSE).
Modifications and derivative works are not permitted.
