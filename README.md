# VoidX Kernel

Custom low-RAM, low-latency Linux kernel based on `linux-zen`, built via LLVM/Clang ThinLTO (`-march=x86-64-v3`) with ZRAM + LZ4 enabled out of the box and debug/tracing overhead stripped.

## Install on Arch Linux

```sh
sudo pacman -U linux-voidx-*.pkg.tar.zst
```

Add a `systemd-boot` entry at `/boot/loader/entries/arch-voidx.conf` (copy `options` from your existing `arch.conf`):

```ini
title   Arch Linux (VoidX)
linux   /vmlinuz-linux-voidx
initrd  /initramfs-linux-voidx.img
options root=PARTUUID=<YOUR-PARTUUID> zswap.enabled=0 rw
```

## Install on Void Linux (or Generic x86_64)

```sh
sudo tar --zstd -xvf VoidX-kernel-*-universal-x86_64.tar.zst -C /
KVER=$(ls /usr/lib/modules | grep voidx | tail -n1)
sudo dracut --force "/boot/initramfs-${KVER}.img" "$KVER"
sudo update-grub
```
