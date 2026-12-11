# Development roadmap

This roadmap covers open work. The published Ubuntu RC1 and Fedora Alpha 6.3 retain their documented exact hardware and kernel support.

## Fedora

- [ ] Complete the deferred Alpha 6.3 disconnected cold boot, stock Fedora startup and recovery-menu regression checks, including independent and combined T1 installations.
- [ ] Physically validate Beta 1 automatic kernel migration with the enclosure connected, including failed or absent-enclosure trials, safe fallback, and coordinated retention with T1. Keep the known-good configuration available throughout. Publish Beta 1 only after acceptance.
- [ ] Isolate and investigate suspected suspend/resume kernel panics on the combined Fedora T1/eGPU setup. Keep automatic suspend disabled on the affected setup pending investigation.

## Ubuntu

- [ ] In the next Ubuntu software release enforce the trusted upstream EFI helper digest for both download and local-file paths. Keep the current RC1's manual verification guidance available.
- [ ] Validate recovery, update and removal paths when broadening eligibility; preserve compatible native Linux installation layouts.

## Later hardware support

- [ ] Separate common maintenance and discovery from supported GPU profiles. Apply PCIe resource repair only for validated hardware. Hotplug, suspend/resume and additional GPUs need independent engineering and physical evidence.

Coordinate with [MacBook T1 Support](https://github.com/joshuaypdx/macbook-t1-support) without adding a mandatory dependency.
