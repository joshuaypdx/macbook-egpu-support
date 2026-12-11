# Maintainer release guide

- Starting from current `main`, update the affected implementation and preserve the other distribution’s source and user guide. Keep the homepage as the entry point for both.
- Keep user installation and recovery instructions in [Ubuntu](ubuntu.md) and [Fedora](fedora.md). The source directories point to these guides. Release notes should link to the matching distribution guide, versioned source and checksums.
- Preserve tested downloads and their checksums. Correct stale descriptions or links on the existing release page. Record the hardware, kernel and test results separately from boot and PCIe safety requirements.
- Keep release candidates and experimental releases marked as pre-releases. Verify the installer, checksum and recovery links from the public homepage.
- Put development test and rollback instructions on the active branch. Retire a completed branch once its changes are preserved and no open work depends on it. Keep versioned history available through its tag or saved commit.
