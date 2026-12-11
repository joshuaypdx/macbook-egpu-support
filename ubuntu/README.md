# eGPU Lab v0.9.3-rc1: Fresh-install beta

**Status: release candidate for a fresh-install field test, not yet a generally validated release.**

This is the first standalone, staged installer following the successful
v0.9.2 persistent cold boots on a Late 2016 **MacBookPro13,2** with a **Razer
Core X Chroma** and **Radeon RX 6800 XT**. v0.9.2 proved the approach; the
fresh-installer packaging itself still requires a real-machine trial.

The MacBook hardware support package is independent. **Install
`mbp132-support_0.5.0_all.deb` and complete its setup first**, then reboot
*without* the Razer attached to verify Touch Bar, keyboard, trackpad, audio
and Wi-Fi. eGPU Lab does not modify or install any of those drivers.

## Scope

- Ubuntu **26.04.1** (tested environment), x86-64 EFI/GRUB, unencrypted ext4
  `/boot/grub/grubenv`.
- Exact tested kernel: **`7.0.0-43-generic`**. The module C source is identical
  to successful Lab v0.5.1/v0.5.2. It is compiled *on the target* using
  matching headers.
- Exactly MacBookPro13,2, AMD Navi 21 PCI ID `1002:73bf` and the tested PCIe
  upstream path rooted at `0000:00:1c.4`, with 320 MiB free at
  `0xcc000000` through `0xdfffffff`.
- **No DKMS, no other kernels, no hot-plug, no live removal, no sleep support**
  in this first *fresh installer* candidate. Do not unplug a working eGPU
  while Ubuntu is running.

## Requirements

Install a normal Ubuntu desktop system, set up MacBook support, and reboot
without the enclosure connected. Make sure you're booted into the installed
system and that `/boot/efi` points to the intended installation's EFI partition.
Keep the proven thumb-drive system for recovery, but disconnect it during
installation and subsequent tests if it could confuse EFI disk selection.

Install required packages (if not already installed):

```bash
sudo apt update
sudo apt install build-essential pciutils linux-headers-$(uname -r)
```

**Stop if `uname -r` is not `7.0.0-43-generic`.** This beta does not support
another kernel even if it happens to compile. Do not force it past the check.
The normal Ubuntu GRUB installation must support one-time `grub-reboot`.

## Test, then promote

Copy `mbp132-egpu-v0.9.3-fresh-rc1.py` to `~/Downloads`.

**Step 1: preflight.** No modifications:

```bash
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --check
```

**Step 2: prepare one boot only.** This compiles the exact previously tested
module source, obtains the upstream `apple_set_os.efi` **v1** helper, adds a
private GRUB entry and a conditional boot service, then schedules precisely
one use of that entry. The **default Ubuntu boot entry remains unchanged**.

```bash
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --prepare
```

If the EFI helper cannot be downloaded, obtain the file from the official
[0xbb/apple_set_os.efi v1 release](https://github.com/0xbb/apple_set_os.efi/releases/tag/v1)
and specify:

```bash
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --prepare --efi-file ~/Downloads/apple_set_os.efi
```

The helper is MIT-licensed upstream. This beta validates that it is an x86-64
EFI PE image, records its SHA-256 at installation, and checks that same hash
later. **It does not yet pin an independently verified upstream SHA-256**, and
the boot-service check takes place *after* GRUB has executed the helper.
This provenance limitation should be addressed before wider publication.

**Step 3: cold boot.** Leave the enclosure connected, reboot, and look for
**both** Retina and external screens. The kernel repair runs before the
GNOME display manager. No manual repair command is expected.

**Step 4: report and promotion, during the successful test boot:**

```bash
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --status
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --report
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --promote
```

`--promote` **refuses** unless *the current boot* actually initialized both
`i915` and `amdgpu` successfully and the recovery guard is clear. Promotion
makes the eGPU entry the GRUB default, exposes a GRUB menu for recovery, and
marks the installed `7.0.0-43` kernel packages **manual** to protect them
from `apt autoremove` (restoring prior auto marks on uninstall).

**Important:** Because the initial boot uses `grub-reboot`, if you reboot a
second time *without promoting*, Ubuntu returns to its ordinary default.
You can rearm the one-time test with `--retest`.

## Recovery and maintenance

```bash
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --status
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --report
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --disable
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --enable
sudo python3 ~/Downloads/mbp132-egpu-v0.9.3-fresh-rc1.py --uninstall
```

Reports are written to `~/Documents/MBP-eGPU-Diagnostics/egpu-fresh-latest.txt`
when invoked with `sudo` in a user shell.

If the special eGPU entry crashes or freezes, power down and disconnect the
enclosure. Boot the stock **Ubuntu** entry from GRUB. On the eGPU entry itself,
you can press **e** in GRUB and append `egpu=off` to its `linux` line to skip
kernel repair, but the EFI helper is still executed first. **The ordinary
Ubuntu entry is the reliable fallback.**

If the repair service began a potentially destructive PCI resource change
without completing, it leaves a boot guard. Inspect `--report`, reboot, then
run `--reset-guard` before scheduling another attempt. It cannot reliably
detect freezes that occur *before* the service starts.

Uninstall only removes this installer's explicitly owned files, restores
stock Ubuntu as the GRUB default, and restores any kernel packages that it
changed from `auto` to `manual`. It does not unbind running GPUs and does not
touch `mbp132-support`.

## Kernel updates and security

The eGPU entry explicitly boots `7.0.0-43-generic`. **This does not receive
new kernel fixes merely because Ubuntu installs a newer kernel.** Periodically
boot the standard Ubuntu entry for its latest kernel and security updates.
Do not remove the working kernel until the eGPU module is tested on a
replacement. Future DKMS/compatibility checking is a high-priority project.

## Tested/untested status

- **Tested on actual hardware:** previous Lab v0.5.1 repair and v0.5.2/v0.9.2
  automatic dual-GPU cold boots on the user's MacBookPro13,2.
- **Tested offline:** this fresh installer's Python syntax, GRUB clone logic,
  shell hook output and systemd service syntax; exact embedded C source SHA.
- **Not yet tested on actual hardware:** this fresh installer's full sequence,
  including download, compile, one-time boot, promotion, fallback, and cleanup.
  Review the [current guide](../docs/ubuntu.md) for later physical results.

## Planned features, not included in this RC

- Support for later kernels and DKMS with validated fallback.
- A repository/deb package, stable CLI and automated integration tests.
- More compatible AMD GPUs, models, Thunderbolt ports and resource layouts.
- Opt-in first-time hotplug (GNOME may require logout/login).
- Optional graphics-primary selection after benchmarks.
- Suspend and live disconnect are explicitly **out of scope** for now.

## Acknowledgments

The `apple_set_os.efi` EFI helper is supplied by the upstream
[0xbb/apple_set_os.efi](https://github.com/0xbb/apple_set_os.efi) project
(MIT license). The kernel module source in this package is the unchanged
experimental PCI resource-repair source developed and proven during the
MacBookPro13,2 eGPU Lab trials, with a GPL-2.0 SPDX tag. It manipulates live
Linux PCI resources. Use at your own risk and keep reliable backups.
