# MacBook eGPU Support for Fedora

This branch maintains **Fedora Alpha 6.3**, an experimental pre-release for Fedora Workstation 45 with kernel `7.3.8-300.fc45.x86_64`.

- [Download the Fedora binary RPM](https://github.com/joshuaypdx/macbook-egpu-support/releases/download/v0.1.0-alpha6.3/mbp132-egpu-0.1.0-0.6.alpha6.3.fc45.x86_64.rpm)
- [Release notes, source archive and SHA-256 checksums](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.1.0-alpha6.3)
- [Fedora installation and recovery](docs/fedora.md) · [Physical acceptance](fedora/ACCEPTANCE.md)

## Hardware and recovery

The reference setup is a Late 2016 MacBook Pro, MacBookPro13,2, with a Razer Core X Chroma Thunderbolt 3 enclosure, Radeon RX 6800 XT (`1002:73bf`), and a monitor connected to the Radeon. Alpha 6.3 passed the RPM upgrade, menu refresh and connected cold startup checks. Hotplug, live removal, suspend/resume and other hardware remain unverified.

Keep stock Fedora and Intel-only recovery available in GRUB. Try the one-time boot before keeping the profile. Keep active storage outside the Thunderbolt PCIe path being repaired. Alpha 6.3 uses the documented kernel.

## Source

[Fedora implementation](fedora/) · [Exact source at the Alpha 6.3 tag](https://github.com/joshuaypdx/macbook-egpu-support/tree/v0.1.0-alpha6.3/fedora) · [License and source notices](NOTICE.md) · [Project homepage](https://github.com/joshuaypdx/macbook-egpu-support)

