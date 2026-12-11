# Contributing to MacBook eGPU Support

Use the [hardware test and bug report form](https://github.com/joshuaypdx/macbook-egpu-support/issues/new/choose) to report a successful, partial or failed cold boot. Include the exact Mac model, Linux distribution, kernel, enclosure, PCI GPU identity, eGPU release and recovery result. Keep private identifiers out of logs. See [security reporting](SECURITY.md).

Use the documented test boot and working recovery entry. Keep active storage outside the Thunderbolt path under repair. Power down before changing the enclosure connection. Do not bypass the supported-device guards or try an unverified PCIe repair.

For code changes, open a pull request to the appropriate distribution branch, describe the change, run the existing offline tests and preserve stock boot and independent T1 operation. Physical acceptance and automated tests are separate. [Maintainer release guide](docs/MAINTAINERS.md) · [Roadmap](ROADMAP.md).
