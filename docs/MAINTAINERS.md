# Maintainer release guide

Keep the [shared homepage](https://github.com/joshuaypdx/macbook-egpu-support) current. User instructions live in the [Ubuntu guide](ubuntu.md) and [Fedora guide](fedora.md). Keep both installers independent of T1 Support.

- Preserve the accepted Ubuntu ZIP, included source and checksum. Preserve the Fedora RPM, public source archive (or SRPM), checksums and guides.
- Record hardware, kernel, cold boot and recovery tests separately from PCIe safety requirements. Hotplug, suspend/resume and additional GPU compatibility require separate evidence.
- CI checks both distributions, including the real GRUB checker, quiet EFI fixture and udev rule. Physical acceptance is a separate owner test.
- Use the manual draft process below for external builds. Add build attestations when a controlled CI build produces the accepted ZIP or RPM. Keep historical installers intact.
- The Ubuntu RC1 guide's manual EFI hash verification remains in force. Enforcing the trusted digest in the installer belongs to the next Ubuntu software release.

## Release provenance and publication

Start with the reviewed commit and passing distribution CI checks. Keep the original build and hardware-tested bytes. Record the public tag commit and the exact build source commit or tree, if different, including documentation-only differences.

Prepare RELEASE-PROVENANCE.md alongside the assets. Include the tag, source commit, build distribution and tool versions, pinned upstream revisions or hashes, acceptance record (tested model, kernel, passed/deferred checks), and SHA-256 of the installer and other assets. Identify unknown historical details plainly. Keep the independent checksum manifest.

1. Create the protected version tag on the approved commit. Verify the remote tag resolves to that commit.
2. Create a draft from the existing tag using the release UI or CLI:
   
   ```sh
   gh release create "$tag" --verify-tag --draft --prerelease --notes-file release-notes.md PACKAGE SOURCE SHA256SUMS RELEASE-PROVENANCE.md
   ```
   
   Substitute the actual filenames and include the installation/recovery guides where supplied.
3. Inspect the draft: download and verify the checksum manifest, the tag, filenames and package/source correspondence. Confirm release notes, acceptance evidence and links agree before publishing.
4. Publish the validated draft. Future immutable releases generate a signed release attestation binding the tag, commit and assets. Verify using `gh release verify "$tag"` and `gh release verify-asset "$tag" FILE`. Keep all existing historical assets unchanged.
5. For actual builds produced in GitHub Actions, use the official attestation action pinned to a full commit SHA, with job-scoped `contents: read`, `id-token: write` and `attestations: write`. Verify with `gh attestation verify FILE --repo OWNER/REPO`. Attest the actual build output. A release attestation establishes release integrity; a downloaded historical artifact does not establish CI build provenance.

Keep the homepage downloads, version-specific guides and compatibility table consistent. Preserve historical version branches and tags. Use pull requests and the required CI gates for active branches.

[GitHub immutable release guidance](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases) · [Artifact attestation guide](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations)

## Published release provenance

Find RELEASE-PROVENANCE.md in the assets of each public pre-release.

- [v0.9.3-rc.1](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.9.3-rc.1)
- [v0.1.0-alpha6.3](https://github.com/joshuaypdx/macbook-egpu-support/releases/tag/v0.1.0-alpha6.3)

[Contributing](../CONTRIBUTING.md) · [Security](../SECURITY.md) · [Development roadmap](../ROADMAP.md)
