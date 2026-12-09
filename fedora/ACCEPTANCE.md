# Alpha 6.1 physical acceptance

## Alpha 6.3 physical acceptance · December 8, 2026

The owner verified the RPM checksum and upgraded successfully. The in-place menu refresh passed, the intended GRUB labels appeared, and GRUB selected the configured default automatically. Connected eGPU startup passed. Quiet EFI initialization was established on Alpha 6.2. Dedicated Intel-only recovery and the previous T1 kernel were tested on earlier baselines.

Disconnected startup, stock Fedora startup and recovery through the new submenu were deferred by the owner. Alpha 6.3 is the experimental public Fedora pre-release.

See [Fedora boot menu design and operation](BOOT-MENU-GUIDE.md) for the testing visibility policy, Left Shift behavior and rollback steps.

On December 7–8, 2026, the Technical Architect and Independent Reviewer reported the results below for RPM revision `0.6.alpha6.1` on Fedora 45, kernel `7.3.8-300.fc45.x86_64`, a MacBookPro13,2 and a Radeon RX 6800 XT. This build is the known-good Fedora development baseline for automatic cold startup with the enclosure connected or disconnected.

| Physical check | Result |
| --- | --- |
| PCIe initialization and AMDGPU binding | Passed |
| Automatic Radeon primary GPU selection in Mutter | Passed |
| Gaming performance without manual GPU selection | Passed |
| Permanent installation | Passed |
| Automatic cold boot with the enclosure connected after permanent installation | Passed |
| Automatic cold boot with the enclosure disconnected after permanent installation | Passed |
| Brave hardware-accelerated Radeon graphics and satisfactory 4K60 playback | Passed |
| Dedicated Intel-only recovery entry | Outstanding |
| Complete T1 coexistence across all boot modes | Outstanding |

UT2004 ran at **150–250 FPS** without manual intervention. Geekbench 7.1 Vulkan scored **123,552** after a permanent connected cold boot, compared with **121,396** under Alpha 5 and **110,280** under Ubuntu 26.04.1. These are preliminary observations from the same hardware. Superposition's Fedora driver identification remains unverified.

The exact tested source archive and unsigned RPM had the following SHA-256 digests.

- `mbp132-egpu-0.1.0-0.6.alpha6.1.fc45.x86_64.rpm` · 3bd2c00904c252fc72fdc28eedb19460411fc0948ea2dbf6c873f7e722e07e1b
- `mbp132-egpu-0.1.0-alpha6.1-source.tar.gz` · 9633abd81be9255cbe7460eea01182aba49d12478f33b0f5f072023fa40930f4
