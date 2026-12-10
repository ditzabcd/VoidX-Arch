# voidx-kernel

Custom `linux-zen` kernel tuned for low RAM usage and low latency. Compiled with LLVM/Clang ThinLTO (`-march=x86-64-v3`), ZRAM + LZ4 enabled by default, and debug/tracing overhead stripped.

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

## Void Linux / Generic x86_64

Extract the tarball to `/` and regenerate initramfs:

```sh
sudo tar --zstd -xvf VoidX-kernel-*-universal-x86_64.tar.zst -C /
KVER=$(ls /usr/lib/modules | grep voidx | tail -n1)
sudo dracut --force "/boot/initramfs-${KVER}.img" "$KVER"
sudo update-grub
```

## License

Copyright (c) 2026 ditzz — All Rights Reserved. See [LICENSE](LICENSE).
Modifications and derivative works are not permitted.
