# Fedora boot menu baseline

T1 RC3.2 (RPM release 0.3.rc3.3) and eGPU Alpha 6.3 (RPM release 0.6.alpha6.3) are December 8, 2026 development baselines for Fedora 45 on MacBookPro13,2.

## Physical acceptance

| Check | Status |
| --- | --- |
| RPM upgrades and checksum verification for both products | Passed |
| In-place eGPU menu refresh | Passed |
| GRUB labels and automatic default selection | Passed |
| Connected eGPU startup | Passed |
| Quiet EFI initialization | Established on Alpha 6.2 |
| Previous T1 kernel and dedicated Intel-only recovery | Passed on earlier baselines |
| Disconnected startup, stock Fedora and recovery via the new submenu | Deferred for these revisions |

## Boot design

During alpha and beta testing, keep GRUB visible so test and recovery entries are easy to reach. This is a test configuration choice. The packages preserve native Fedora kernel entries, including older kernels and rescue. Quiet EFI initialization is independent of menu visibility. The five-entry hierarchy remains deferred.

Left Shift was unreliable on the tested MacBookPro13,2. While Fedora is running, use sudo grub2-set-bootflag menu_show_once to request its native menu on the next boot. For a persistent test menu, sudo grub2-editenv - unset menu_auto_hide disables Fedora's automatic hiding. Record the starting value first. Production GRUB visibility should be configurable.

## Upgrade and rollback

Verify the SHA-256 manifest in the corresponding release. From the known-good Fedora or T1 entry, upgrade the relevant RPM with sudo dnf upgrade ./RPM_FILENAME. Run mbp132-support tidy-menu to refresh T1 labels. After upgrading an active Alpha 6.2 setup, run sudo mbp132-egpu --refresh-menu from its saved Fedora or T1 entry to refresh the existing eGPU profile.

For eGPU rollback, run sudo mbp132-egpu --restore-flat-menu before downgrading to the validated Alpha 6.2 RPM. For T1 rollback, use the verified RC3.1 RPM with sudo rpm -U --oldpackage --nopre ./mbp132-support-0.9.0-0.3.rc3.2.fc45.noarch.rpm. The earlier package's pre-install allowlist predates RC3.2. Keep the retained boot and recovery entries.

The RPMs and source archives are the original test builds. Their bundled documentation records the state at build time. This guide records the later test results and the operating decision on menu visibility.
