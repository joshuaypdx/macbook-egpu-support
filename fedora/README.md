# MacBook Radeon eGPU for Fedora 45 · Alpha 6.3

Private test build revision `0.6.alpha6.3` for the MacBookPro13,2, Radeon RX 6800 XT (`1002:73bf`), GNOME Wayland and kernel `7.3.8-300.fc45.x86_64`. It uses Fedora's GRUB/BLS layout with a directly mounted ext4 `/boot` and a mounted FAT EFI system partition. The unsigned repair module requires Secure Boot to be disabled or unavailable. Finish any pending Fedora offline update before starting.

## Fresh installation and one-time trial

1. Disconnect the enclosure and start your normal Fedora or permanent T1 entry on kernel 7.3.8. The eGPU installer can use either entry and reuses its kernel, initramfs and boot options. If you previously added a manual Mutter preference rule under `/etc/udev/rules.d/`, move it out of the rules directory for this test. That lets you verify the rule shipped in this RPM.
2. Download the RPM and install it.

   ```bash
   cd ~/Downloads
   sudo dnf install ./mbp132-egpu-0.1.0-0.6.alpha6.3.fc45.x86_64.rpm
   ```

   For an existing Alpha 6.2 setup, skip the fresh installation steps and use the menu update below. For setups older than Alpha 6.2, run `sudo mbp132-egpu --rollback` once from the normal Fedora or T1 entry before continuing. Then run `sudo mbp132-egpu` to schedule the trial. If the installer reports that T1 Support is changing boot settings, let it finish and rerun the command.
3. When the trial is ready, shut down fully. Keep the boot drive outside the Thunderbolt PCIe path being repaired. Connect and power the enclosure on the Thunderbolt port used for the successful Alpha 5 boot. Plug the monitor directly into the Radeon, then power on the Mac. Fedora selects the trial for this boot.
4. Verify that GNOME is on Wayland, the external display offers **3840 × 2160**, and Vulkan identifies the Radeon with RADV. Match the card in any Mutter selection message to its PCI device. A preferred-primary tag confirms the rule ran. Use Mutter's log or an application renderer check to confirm the Radeon was actually selected.

   ```bash
   echo "$XDG_SESSION_TYPE"
   sudo mbp132-egpu --status
   sudo journalctl -b -u mbp132-egpu.service -u gdm.service -o short-monotonic --no-pager
   journalctl --user -b --grep='selected primary' --no-pager
   ls -l /dev/dri/by-path/
   vulkaninfo --summary
   ```

## Verify permanent startup and recovery

While still in the successful trial, run `sudo mbp132-egpu` and choose **1** to make eGPU startup automatic. Choice **2** keeps a manual startup-menu entry and leaves Fedora's normal entry as the default.

| Cold-boot check | Expected result |
| --- | --- |
| Enclosure connected, let the countdown finish | Normal login, external monitor at 4K, Radeon on `amdgpu`, Radeon selected by GNOME |
| Enclosure disconnected, let the countdown finish | Normal login on the built-in display, Intel on `i915`, service reports the Radeon is absent |
| Select **Fedora recovery (Intel only)** under **Advanced Recovery Options** | Built-in display on Intel, `sudo mbp132-egpu --status` shows Intel-only recovery, and `lsmod \| grep '^amdgpu '` returns no match |
| On a machine with T1 Support, verify after both normal cold boots and recovery | Existing T1 functions, including audio, Wi-Fi and Touch Bar, still work |

For the recovery check, begin with the enclosure disconnected. If the startup menu and built-in display are accessible with the enclosure connected, repeat the recovery check connected. Record the result separately. The dedicated entry skips the Apple EFI helper and blocks AMDGPU for that boot. The Mac's **Option** startup picker selects the Fedora drive. If Fedora's menu is hidden, hold **left Shift** during Fedora startup. If a test hangs, shut down fully and disconnect the enclosure before retrying. The normal Fedora and T1 entries remain directly selectable.

To remove the setup, start the normal Fedora or Intel-only recovery entry and run `sudo mbp132-egpu --rollback`. Then run `sudo dnf remove mbp132-egpu` if you also want to remove the utility.

## Scope and verification

Alpha 6 retains the validated Alpha 5 PCIe repair. Its two-line udev rule selects the RX 6800 XT DRM card for Mutter in the eGPU profile. If Fedora already assigned the required BARs, the service skips the repair. Fedora and T1 retain control of their saved and one-time boot selections. If an update changes the saved default or removes a source boot file, the eGPU startup preference falls back to Fedora's selection. T1 Support is optional.

Run system and kernel updates from your normal Fedora or T1 entry. Fedora can inherit arguments from the running kernel when it lacks a static command line. After a kernel, TuneD boot profile or source initramfs change, use the normal entry. Roll back and stage again from the supported kernel if you want to resume Alpha 6 testing. Automatic kernel migration, hotplug and suspend/resume are outside this build.

The preliminary physical comparison used the same MacBookPro13,2 and RX 6800 XT.

| Benchmark | Fedora 45, kernel 7.3.8 | Ubuntu 26.04.1, kernel 7.0.0-43 |
| --- | ---: | ---: |
| Geekbench 7.1 Vulkan | 121,396 | 110,280 |
| Superposition 1.1 4K Optimized OpenGL | 6,923 | 6,968 |
| Superposition average FPS | 51.78 | 52.12 |
| Maximum GPU temperature | 51 °C | 53 °C |

Unreal Tournament 2004 went from 28 FPS to approximately 150 FPS after the Mutter preference was corrected. The measurements are preliminary. Superposition's Fedora driver identification still needs verification. Alpha 6.1 passed physical acceptance for automatic cold startup with the enclosure connected and disconnected. It is the known-good Fedora eGPU development baseline. See [physical acceptance](ACCEPTANCE.md) for the remaining checks and [Beta 1 requirements](BETA-1-REQUIREMENTS.md) for the implementation gate.

## Quiet startup

Fedora controls menu visibility, failed-startup handling and the graphical splash. Keep Fedora's native menu_auto_hide=1 setting for a quiet successful boot. While running Fedora, sudo grub2-set-bootflag menu_show_once shows the menu on the next boot. Left Shift also requests the native menu. The Apple EFI helper suppresses routine messages and keeps its error diagnostics. The boot entries retain rhgb quiet where the selected Fedora entry supplies it.

Intel-only recovery and eGPU startup require the original kernel, BLS entry and initramfs. If you remove T1 Support from a system that used its image for eGPU startup, restage eGPU startup from stock Fedora.

## Alpha 6.3 menu update

Upgrade from Alpha 6.2, then boot the saved Fedora or T1 entry and run sudo mbp132-egpu --refresh-menu. This changes only the existing eGPU menu file. With a T1 boot source the entry is Fedora with MacBook Pro T1 + eGPU Support. With stock Fedora it is Fedora with eGPU Support. Intel-only recovery is under Advanced Recovery Options. Fedora still lists native BLS recovery kernels separately.

To return to Alpha 6.2, run sudo mbp132-egpu --restore-flat-menu from the saved Fedora or T1 entry and downgrade using the verified Alpha 6.2 RPM. The command preserves the validated startup profile and does not schedule another trial.
