/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MBP132_EGPU_BRIDGE_SLOTS_H
#define MBP132_EGPU_BRIDGE_SLOTS_H

#include <linux/pci.h>

/*
 * Validated cold-boot bridge path, leaf to root. Bus numbers can change.
 * Observed BDFs: 0a:00.0, 09:00.0, 08:01.0, 07:00.0, 04:01.0, 03:00.0, 00:1c.4.
 */
static const unsigned char mbp132_bridge_devfns[] = {
    PCI_DEVFN(0, 0), PCI_DEVFN(0, 0), PCI_DEVFN(1, 0), PCI_DEVFN(0, 0),
    PCI_DEVFN(1, 0), PCI_DEVFN(0, 0), PCI_DEVFN(28, 4),
};

#endif
