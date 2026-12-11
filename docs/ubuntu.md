# Ubuntu 26.04.1 LTS · eGPU Lab 0.9.3 RC1

Use the [Ubuntu pre-release](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.9.3-rc.1) on the exact hardware in the [project README](../README.md). Use kernel `7.0.0-43-generic`, x86-64 UEFI, a mounted FAT EFI partition and an ext2, ext3 or ext4 filesystem containing GRUB's environment. Start from a working Intel graphics boot. An older eGPU Lab installation must be removed using its own rollback procedures before starting.

Use the same boot and recovery checks on internal SSDs, external SSDs and USB flash drives. Keep the boot drive and any active storage outside the Thunderbolt PCIe path being repaired.

## Prepare a one-time boot

1. Verify the original ZIP using the release checksum and extract it. Install the matching prerequisites with `sudo apt install build-essential pciutils linux-headers-$(uname -r)` while running the exact supported kernel.
2. Obtain the [upstream Apple EFI helper v1](https://github.com/0xbb/apple_set_os.efi/releases/tag/v1) and verify it before preparing the trial. The reference EFI file has SHA256 `3ee1eb684e9fd5901dadeb5f693b374604b0ec0bce6047eeb0953dae6d7fd5d6`. Compare with `sha256sum apple_set_os.efi`. Use the verified local file with `--efi-file` because the original RC1 download path checks the PE format and records a hash without independently pinning the downloaded bytes.
3. From the extracted directory, run `sudo python3 mbp132-egpu-v0.9.3-fresh-rc1.py --check`, then `sudo python3 mbp132-egpu-v0.9.3-fresh-rc1.py --prepare --efi-file /absolute/path/to/apple_set_os.efi`.
4. Shut down fully, connect the powered enclosure and start the Mac. Verify both screens and use `sudo python3 mbp132-egpu-v0.9.3-fresh-rc1.py --status`. To keep the working boot, run the same command with `--promote` from that session.

RC1 builds the existing module against the installed headers. The optional compositor add-on is separate from the tested installer archive and is not bundled in this release.

## Recover or remove

After a failed trial, shut down completely, disconnect the enclosure and boot the normal **Ubuntu** entry. The fallback skips the eGPU startup workflow. From stock Ubuntu, use `sudo python3 mbp132-egpu-v0.9.3-fresh-rc1.py --uninstall` to remove the setup. Keep the working kernel and use stock Ubuntu for later kernel security updates.

The [tagged RC1 notes](https://github.com/joshuaypdx/macbook-egpu-support/blob/v0.9.3-rc.1/ubuntu/README.md) record the state at packaging time. The [T1 project’s record](https://github.com/joshuaypdx/macbook-t1-support/blob/v0.9.0-rc.4/docs/EGPU.md) describes the subsequent physical cold-boot result. The original archive passed its bundled SHA256 and five offline smoke tests before publication.
