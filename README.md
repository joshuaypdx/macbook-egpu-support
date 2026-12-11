# MacBook eGPU Support for Ubuntu

This branch maintains **Ubuntu eGPU Lab 0.9.3 RC1**, an experimental pre-release for Ubuntu 26.04.1 LTS with kernel `7.0.0-43-generic`.

- [Download the Ubuntu installer ZIP](https://github.com/joshuaypdx/macbook-egpu-support/releases/download/v0.9.3-rc.1/egpu-lab-v0.9.3-fresh-rc1.zip)
- [Release notes and SHA-256 checksum](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.9.3-rc.1)
- [Ubuntu installation and recovery](docs/ubuntu.md)

## Hardware and recovery

The reference setup is a Late 2016 MacBook Pro, MacBookPro13,2, with a Razer Core X Chroma Thunderbolt 3 enclosure, Radeon RX 6800 XT (`1002:73bf`), and a monitor connected to the Radeon. The project recorded dual-display cold starts on this setup. Hotplug, live removal, suspend/resume and other hardware remain unverified.

Keep the standard Ubuntu entry available. Verify the EFI helper using the checksum in the guide and follow the one-time trial before promoting the setup. Keep active storage outside the Thunderbolt PCIe path being repaired.

## Source

[Ubuntu implementation](ubuntu/) · [Exact source at the RC1 tag](https://github.com/joshuaypdx/macbook-egpu-support/tree/v0.9.3-rc.1/ubuntu) · [License and source notices](NOTICE.md) · [Project homepage](https://github.com/joshuaypdx/macbook-egpu-support)

