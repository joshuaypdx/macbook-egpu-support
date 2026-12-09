# Licensing and source provenance

The Fedora and Ubuntu eGPU utilities and the Linux PCIe repair module use GPL version 2 as marked in the sources. Each distribution source directory includes the GPL license.

The `apple_set_os.efi` helper is from Bruno Bierbaumer's [upstream project](https://github.com/0xbb/apple_set_os.efi) under the MIT license. Andreas Heider originally documented the Apple EFI technique. The Fedora source includes the upstream source and license, the original helper, and the quieting script used to produce the RPM's helper. The Ubuntu installer accepts a local upstream v1 copy.

- **Fedora Alpha 6.3** derives from validated development commit `36f85e983ae53574d804ca5570cf9f9aa67149dd`. The published RPM bytes are unchanged. A development disk identifier in a test fixture is replaced with a placeholder in this public source snapshot. The original archive, development history and Fedora Beta 1 remain in the private repository.
- **Ubuntu 0.9.3 RC1** contains the original eGPU Lab archive. Its bundled checksum manifest and the embedded module source match the preserved files. The separate compositor add-on and development diagnostics are excluded.
