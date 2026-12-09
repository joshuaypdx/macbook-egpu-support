# Beta 1 requirements

Implementation starts after Alpha 6.1 passes Intel-only recovery and complete T1 coexistence testing. Alpha 6.1 remains the known-good connected-eGPU baseline.

- Automatically migrate to a new Fedora kernel and validate its eGPU boot before promoting it. Apply lessons from T1 Support's staged kernel validation and recovery.
- Automatically retain the current and previous known-good configurations, including the boot files each needs.
- Clean up superseded eGPU-owned GRUB entries safely and use clear, consumer-friendly labels in the boot menu.
- Coordinate kernel retention with T1 Support so each product can protect the kernels it still needs and can be installed, used and removed independently.
- Preserve Fedora's native boot management and recovery mechanisms, including BLS entries, saved and one-time boot selections, and access to Fedora recovery.
