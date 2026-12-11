# MacBook eGPU Support for Linux

Give an older Intel MacBook Pro a second life as a Linux graphics workstation. On the tested MacBook, a Thunderbolt 3 enclosure and a Radeon RX 6800 XT drive a 4K external display and accelerate games and video while Intel graphics handles the built-in display.

## Choose your Linux distribution

| Distribution and tested kernel | Installer download | Guide and release |
| --- | --- | --- |
| **Ubuntu 26.04.1 LTS** · `7.0.0-43-generic` | [Ubuntu 0.9.3 RC1 installer ZIP](https://github.com/joshuaypdx/macbook-egpu-support/releases/download/v0.9.3-rc.1/egpu-lab-v0.9.3-fresh-rc1.zip) | [Ubuntu installation and recovery](docs/ubuntu.md) · [Pre-release and checksums](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.9.3-rc.1) |
| **Fedora Workstation 45** · `7.3.8-300.fc45.x86_64` | [Fedora Alpha 6.3 binary RPM](https://github.com/joshuaypdx/macbook-egpu-support/releases/download/v0.1.0-alpha6.3/mbp132-egpu-0.1.0-0.6.alpha6.3.fc45.x86_64.rpm) | [Fedora installation and recovery](docs/fedora.md) · [Pre-release and checksums](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.1.0-alpha6.3) |

[MacBook T1 Support](https://github.com/joshuaypdx/macbook-t1-support) is a separate project for the Touch Bar, audio and Wi-Fi. eGPU Support has its own installer and recovery steps. Fedora can start from a stock or existing T1 boot entry. The Ubuntu reference machine also had T1 Support installed. The eGPU installer requires a working Intel graphics boot.

## Hardware and safety

Cold boot was tested on a **Late 2016 MacBook Pro 13-inch with Touch Bar (MacBookPro13,2)**, **Razer Core X Chroma** Thunderbolt 3 enclosure, **Radeon RX 6800 XT** (`1002:73bf`) and GNOME Wayland. The monitor connects directly to the Radeon. Other MacBook models, GPU models, enclosures, ports and kernels need validation, even if they share a PCI device ID.

> [!WARNING]
> The installer can change live PCIe memory resources before AMDGPU loads. An unexpected hardware or firmware layout can hang the system or interrupt storage access. Back up important files, keep stock Linux and a recovery USB available, and keep the boot drive and other active storage outside the Thunderbolt PCIe path being repaired. Use the documented one-time boot first. Preserve the model and PCIe safety checks.

This project is for cold boot. Shut the Mac down fully before connecting or disconnecting the enclosure. Hotplug, live removal and suspend/resume remain unverified. Kernel panics were reported on a combined Fedora T1/eGPU setup after suspected suspend. The cause is unconfirmed. Disable automatic suspend for that setup while it is investigated.

## Physical results

- **Fedora Alpha 6.3** passed the RPM upgrade, in-place menu refresh, default selection and connected cold-start checks. Disconnected cold boot, stock Fedora startup and the new recovery submenu were deferred for this revision.
- **Ubuntu** demonstrated one-time and persistent dual-display cold boots on the reference MacBook with the Samsung T9 installation.
- **Fedora Alpha 6.1** ran Unreal Tournament 2004 at **150–250 FPS**, scored **123,552 in Geekbench 7.1 Vulkan**, and played 4K60 video in Brave using Radeon acceleration. The same project reported **110,280** in Geekbench Vulkan on the Ubuntu reference setup. These are observed results from one machine, with no statistical performance claim and no new benchmark attributed to Alpha 6.3.

## Kernel updates

Both published snapshots target their listed kernels. Keep the verified kernel for recovery and use the normal distribution boot entry for newer kernels. Automatic Fedora kernel migration is in development. Public availability depends on a successful physical migration test.

The eGPU code and EFI helper carry separate license notices. [Licensing and source provenance](NOTICE.md) · [Maintainer release guide](docs/MAINTAINERS.md)
