# Fedora Workstation 45 · Alpha 6.3

Use the [Alpha 6.3 pre-release](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.1.0-alpha6.3) on the exact hardware in the [project README](../README.md). Use kernel `7.3.8-300.fc45.x86_64`, EFI/GRUB with BLS, ext4 mounted at `/boot` and a mounted FAT EFI system partition. The module is unsigned. Setup requires Secure Boot to be unavailable or already disabled. Finish any pending offline update first.

Use the same boot and recovery checks on internal SSDs, external SSDs and USB flash drives. Keep the boot drive and any active storage outside the Thunderbolt PCIe path being repaired.

## Install and try one boot

1. Start the working stock Fedora or permanent T1 entry with the enclosure disconnected. Verify the RPM against the release SHA256 file, then install it with `sudo dnf install ./mbp132-egpu-0.1.0-0.6.alpha6.3.fc45.x86_64.rpm`.
2. Run `sudo mbp132-egpu` to schedule one test boot. Shut down fully, connect the enclosure and power it on. Connect the external monitor to the Radeon.
3. Verify that the Intel display and Radeon output work. Use `sudo mbp132-egpu --status` and `vulkaninfo --summary` to check the boot profile and GPU. GNOME Wayland can use the Radeon as the preferred compositor GPU when the test profile is active.
4. Run `sudo mbp132-egpu` again from the successful test. Choose **1** to keep eGPU startup as the default or **2** to keep it as a manual menu option.

For an existing Alpha 6.2 setup, boot the saved stock or T1 entry after installing the new RPM and run `sudo mbp132-egpu --refresh-menu`. This refreshes menu presentation without scheduling a test boot.

## Recover or remove

If the test hangs, shut down, disconnect the enclosure, and select stock Fedora in GRUB. The dedicated **Fedora recovery (Intel only)** entry is under **Advanced Recovery Options**. GRUB's stock and rescue entries are also retained. Keep the menu visible during testing. Left Shift was unreliable on the reference MacBook. From a working Fedora session, `sudo grub2-set-bootflag menu_show_once` requests the menu for the next boot.

Start stock Fedora or Intel-only recovery before running `sudo mbp132-egpu --rollback`. Once rollback is complete, `sudo dnf remove mbp132-egpu` uninstalls the utility. If you use a T1-based startup profile and choose to remove T1 later, restage eGPU from stock Fedora. Keep the original working kernel and initramfs.

See [the acceptance record](../fedora/ACCEPTANCE.md) and the [menu guide](../fedora/BOOT-MENU-GUIDE.md) for the distinction between Alpha 6.3 and earlier baselines.
