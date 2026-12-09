// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/pci.h>
#include <linux/ioport.h>
#include <linux/dmi.h>
#include <linux/string.h>
#include <linux/errno.h>
#include "bridge_slots.h"

#define TARGET_START 0xcc000000ULL
#define TARGET_END   0xdfffffffULL
#define MAX_BRIDGES  12
#define MAX_CLAIMS   64
#define PREF (PCI_BRIDGE_RESOURCES + 2)

static char gpu_addr[24] = "";
module_param_string(gpu_addr, gpu_addr, sizeof(gpu_addr), 0444);
MODULE_PARM_DESC(gpu_addr, "Exact GPU PCI address from sysfs, e.g. 0000:44:00.0");

static struct pci_dev *chain[MAX_BRIDGES]; // leaf -> root
static struct resource *old_claims[MAX_CLAIMS]; // postorder, leaves first
static struct pci_dev *expected_gpu; // exactly 1002:73bf, verified unbound
static int nchain, nclaims;

static int match_bridge_pref(struct pci_dev *dev, void *data)
{
    struct resource **candidate = data;

    if ((dev->class >> 8) != PCI_CLASS_BRIDGE_PCI ||
        pci_resource_n(dev, PREF) != *candidate)
        return 0;
    *candidate = NULL;
    return 1;
}

static bool is_bridge_pref(struct resource *res)
{
    struct pci_dev *root = chain[nchain - 1];

    if (res == pci_resource_n(root, PREF))
        return true;
    pci_walk_bus(root->subordinate, match_bridge_pref, &res);
    return !res;
}

static int find_storage_controller(struct pci_dev *dev, void *data)
{
    bool *found = data;

    if ((dev->class >> 16) != PCI_BASE_CLASS_STORAGE)
        return 0;
    *found = true;
    return 1;
}

static int walk_claims(struct resource *root, int depth)
{
    struct resource *child;
    int err;
    if (depth > MAX_CLAIMS)
        return -E2BIG;
    for (child = root->child; child; child = child->sibling) {
        err = walk_claims(child, depth + 1);
        if (err) return err;
    }
    if (nclaims >= MAX_CLAIMS)
        return -E2BIG;
    /* EFI trial can assign only this Radeon BAR2 before our repair.
     * We must release it before its enclosing bridge windows. Refuse to
     * touch ANY other endpoint resource: notably BAR5 and unrelated devices.
     * PCI_COMMAND_MEMORY and MASTER are cleared before the release loop.
     */
    if (expected_gpu && root == &expected_gpu->resource[2]) {
        if (!root->parent || root->child ||
            resource_size(root) != 0x00200000ULL ||
            !(root->flags & IORESOURCE_MEM) ||
            !(root->flags & IORESOURCE_PREFETCH) ||
            !(root->flags & IORESOURCE_MEM_64))
            return -EBUSY;
        pr_info("egpu_hotfix: permitted specific unbound GPU BAR2 leaf %pR\n", root);
        old_claims[nclaims++] = root;
        return 0;
    }
    // Only bridge windows, or the exact validated BAR2, may be moved.
    if (!is_bridge_pref(root)) {
        pr_err("egpu_hotfix: refusing to disrupt active resource %pR (%s)\n",
               root, root->name ? root->name : "unnamed");
        return -EBUSY;
    }
    old_claims[nclaims++] = root;
    return 0;
}

/*
 * On this machine Linux has already tried and failed to assign the Navi 21
 * 256 MiB framebuffer BAR and 2 MiB doorbell BAR before our script starts.
 * Some 7.x kernels drop the *size and flags*, not just the address, on
 * failure.  Restore their known sizes only for the exact GPU model and only
 * after checking that neither has a live parent resource.
 *
 * pci_assign_resource() can then allocate and program the BAR in the newly
 * constructed bridge window. No hand-assigned BAR addresses are needed.
 */
static int validate_gpu_bars(struct pci_dev *gpu)
{
    const int indices[] = { 0, 2 };
    const resource_size_t sizes[] = { 0x10000000ULL, 0x00200000ULL };
    int n;
    for (n = 0; n < 2; n++) {
        struct resource *r = &gpu->resource[indices[n]];
        if (r->parent) {
            /* BAR2 may already be allocated by EFI; nothing else may be. */
            if (indices[n] != 2 || r->child ||
                resource_size(r) != sizes[n] ||
                r->start != 0xb0000000ULL ||
                !(r->flags & IORESOURCE_MEM) ||
                !(r->flags & IORESOURCE_PREFETCH) ||
                !(r->flags & IORESOURCE_MEM_64) ||
                (r->flags & (IORESOURCE_UNSET | IORESOURCE_PCI_FIXED))) {
                pr_err("egpu_hotfix: BAR%d unexpected claimed resource %pR; stop\n",
                       indices[n], r);
                return -EBUSY;
            }
            pr_info("egpu_hotfix: BAR2 allocated by firmware/kernel: %pR (allow relocation after tree preflight)\n", r);
            continue;
        }
        if (r->flags & (IORESOURCE_IO | IORESOURCE_PCI_FIXED)) {
            pr_err("egpu_hotfix: unexpected BAR%d flags: %lx\n",
                   indices[n], r->flags);
            return -EINVAL;
        }
        if (indices[n] == 0 && r->start)
            return -EINVAL;
        if (r->flags && r->start && resource_size(r) != sizes[n]) {
            pr_err("egpu_hotfix: unexpected BAR%d resource: %pR\n",
                   indices[n], r);
            return -EINVAL;
        }
        pr_info("egpu_hotfix: BAR%d initial resource %pR, expected size %pa\n",
                indices[n], r, &sizes[n]);
    }
    return 0;
}

static void restore_gpu_bar_sizes(struct pci_dev *gpu)
{
    const int indices[] = { 0, 2 };
    const resource_size_t sizes[] = { 0x10000000ULL, 0x00200000ULL };
    int n;
    for (n = 0; n < 2; n++) {
        struct resource *r = &gpu->resource[indices[n]];
        r->start = 0;
        r->end = sizes[n] - 1;
        r->flags = IORESOURCE_MEM | IORESOURCE_PREFETCH | IORESOURCE_MEM_64 |
                   IORESOURCE_SIZEALIGN | IORESOURCE_UNSET;
        if (!r->name) r->name = pci_name(gpu);
        pr_info("egpu_hotfix: restored GPU BAR%d size %pa for allocator\n",
                indices[n], &sizes[n]);
    }
}

static bool on_path(struct resource *r)
{
    int i;
    for (i = 0; i < nchain; ++i)
        if (r == &chain[i]->resource[PREF]) return true;
    return false;
}

static int set_bridge_pref(struct pci_dev *dev)
{
    u16 base_old, cmd;
    u32 x;
    u32 kind;
    int ret;
    struct resource *r = &dev->resource[PREF];

    pci_read_config_word(dev, PCI_PREF_MEMORY_BASE, &base_old);
    // A PCI-to-PCI bridge may advertise 32-bit or 64-bit prefetchable windows.
    kind = base_old & PCI_PREF_RANGE_TYPE_MASK;
    x = ((TARGET_START >> 16) & 0xfff0) | (TARGET_END & 0xfff00000);
    x |= kind | (kind << 16);
    pci_write_config_dword(dev, PCI_PREF_LIMIT_UPPER32, 0);
    pci_write_config_dword(dev, PCI_PREF_MEMORY_BASE, x);
    pci_write_config_dword(dev, PCI_PREF_BASE_UPPER32, 0);
    pci_write_config_dword(dev, PCI_PREF_LIMIT_UPPER32, 0);

    // Claim the window in Linux's hierarchical resource tree.
    r->start = TARGET_START;
    r->end = TARGET_END;
    r->flags &= ~(IORESOURCE_UNSET | IORESOURCE_DISABLED | IORESOURCE_MEM_64);
    r->flags |= IORESOURCE_MEM | IORESOURCE_PREFETCH;
    if (kind == PCI_PREF_RANGE_TYPE_64)
        r->flags |= IORESOURCE_MEM_64;
    pci_read_config_word(dev, PCI_COMMAND, &cmd);
    if (!(cmd & PCI_COMMAND_MEMORY))
        pci_write_config_word(dev, PCI_COMMAND, cmd | PCI_COMMAND_MEMORY);
    pr_info("egpu_hotfix: bridge %s now pref %pR\n", pci_name(dev), r);
    ret = 0;
    return ret;
}

static int __init hotfix_init(void)
{
    struct pci_dev *gpu, *p, *root;
    struct resource *topr, *parent, *res;
    struct resource probe = {
       .name = "MacBook eGPU collision preflight",
       .start = TARGET_START,
       .end = TARGET_END,
       .flags = IORESOURCE_MEM | IORESOURCE_PREFETCH,
    };
    int i, ret;
    u16 cmd;
    bool storage_found = false;

    if (!dmi_match(DMI_PRODUCT_NAME, "MacBookPro13,2")) {
        pr_err("egpu_hotfix: only MacBookPro13,2 supported\n");
        return -ENODEV;
    }
    if (!*gpu_addr) return -EINVAL;
    pci_lock_rescan_remove();
    gpu = pci_get_device(0x1002, 0x73bf, NULL);
    if (!gpu) {
        pci_unlock_rescan_remove();
        return -ENODEV;
    }
    device_lock(&gpu->dev);
    if (strcmp(gpu_addr, pci_name(gpu))) {
        pr_err("egpu_hotfix: GPU BDF mismatch %s vs %s\n", gpu_addr, pci_name(gpu));
        ret = -ENODEV;
        goto out_gpu;
    }
    expected_gpu = gpu;
    if (gpu->driver) {
        pr_err("egpu_hotfix: GPU already bound to a driver, abort\n");
        ret = -EBUSY;
        goto out_gpu;
    }
    ret = validate_gpu_bars(gpu);
    if (ret) goto out_gpu;
    p = gpu->bus->self;
    while (p && nchain < MAX_BRIDGES) {
        if ((p->class >> 8) != PCI_CLASS_BRIDGE_PCI) {
            ret = -EINVAL;
            goto out_gpu;
        }
        chain[nchain++] = p;
        if (pci_is_root_bus(p->bus)) break;
        p = p->bus->self;
    }
    if (!p || !pci_is_root_bus(p->bus) || nchain != ARRAY_SIZE(mbp132_bridge_devfns) ||
        strcmp(pci_name(p), "0000:00:1c.4") || gpu->devfn != 0) {
        pr_err("egpu_hotfix: no validated root bridge\n");
        ret = -EINVAL;
        goto out_gpu;
    }
    for (i = 0; i < nchain; i++) {
        unsigned int expected = mbp132_bridge_devfns[i];

        if (chain[i]->devfn != expected) {
            pr_err("egpu_hotfix: bridge[%d] %s has unexpected slot/function, expected %02x.%x\n",
                   i, pci_name(chain[i]), PCI_SLOT(expected), PCI_FUNC(expected));
            ret = -EXDEV;
            goto out_gpu;
        }
    }
    root = chain[nchain - 1];
    pci_walk_bus(root->subordinate, find_storage_controller, &storage_found);
    if (storage_found) {
        pr_err("egpu_hotfix: storage controller behind target bridge\n");
        ret = -EBUSY;
        goto out_gpu;
    }
    topr = &root->resource[PREF];
    parent = topr->parent;
    if (!parent || parent->start > TARGET_START || parent->end < TARGET_END) {
        pr_err("egpu_hotfix: root has no suitable parent PCI memory window\n");
        ret = -ENOSPC;
        goto out_gpu;
    }
    if (TARGET_START & 0xfffff || (TARGET_END & 0xfffff) != 0xfffff) {
        ret = -EINVAL; goto out_gpu;
    }
    /* A claimed BAR2 must be an actual descendant of the prefetchable
     * root window we intend to move. Refuse surprising parentage.
     */
    if (gpu->resource[2].parent) {
        struct resource *q = &gpu->resource[2];
        bool found = false;
        while (q) {
            if (q == topr) { found = true; break; }
            q = q->parent;
        }
        if (!found) {
            pr_err("egpu_hotfix: BAR2 outside target PCI bridge tree, stop\n");
            ret = -EXDEV;
            goto out_gpu;
        }
    }
    // Reserve-and-release candidate to ensure the region is actually free.
    if (request_resource(parent, &probe)) {
        pr_err("egpu_hotfix: target range %pR is already allocated\n", &probe);
        ret = -EBUSY;
        goto out_gpu;
    }
    release_resource(&probe);
    for (i = 0; i < nchain; i++) {
        p = chain[i];
        pr_info("egpu_hotfix: chain[%d] = %s pref=%pR\n",
                i, pci_name(p), &p->resource[PREF]);
    }
    ret = walk_claims(topr, 0);
    if (ret) goto out_gpu;
    // No other mapped endpoint may occupy any existing PREF resource to be moved.
    // At this point our preflight is over. Reboot restores original firmware windows.
    pci_read_config_word(gpu, PCI_COMMAND, &cmd);
    pci_write_config_word(gpu, PCI_COMMAND,
                          cmd & ~(PCI_COMMAND_MEMORY | PCI_COMMAND_IO | PCI_COMMAND_MASTER));
    for (i = 0; i < nclaims; ++i) {
        res = old_claims[i];
        if (res->parent && release_resource(res)) {
            pr_err("egpu_hotfix: release_resource failed at %pR, reboot required\n", res);
            ret = -EIO; goto out_gpu;
        }
    }
    // Old empty sibling hotplug reservations cannot remain registered at b0..bd.
    for (i = 0; i < nclaims; ++i) {
        res = old_claims[i];
        if (!on_path(res)) {
            res->start = 0;
            res->end = 0;
            res->flags |= IORESOURCE_UNSET | IORESOURCE_DISABLED;
        }
    }
    // root -> leaf: reprogram every bridge, then claim it beneath its parent.
    for (i = nchain - 1; i >= 0; --i) {
        p = chain[i];
        res = &p->resource[PREF];
        ret = set_bridge_pref(p);
        if (ret) goto out_gpu;
        if (request_resource(parent, res)) {
            pr_err("egpu_hotfix: request_resource failed for %s, reboot required\n",
                    pci_name(p));
            ret = -EBUSY; goto out_gpu;
        }
        parent = res;
    }
    restore_gpu_bar_sizes(gpu);
    ret = pci_assign_resource(gpu, 0);
    if (ret) { pr_err("egpu_hotfix: BAR0 allocation failed (%d)\n", ret); goto out_gpu; }
    ret = pci_assign_resource(gpu, 2);
    if (ret) { pr_err("egpu_hotfix: BAR2 allocation failed (%d)\n", ret); goto out_gpu; }
    pr_info("egpu_hotfix: BAR0 %pR; BAR2 %pR; repairs applied\n",
            &gpu->resource[0], &gpu->resource[2]);
    // No unload handler: the repaired resource tree must remain until reboot.
out_gpu:
    device_unlock(&gpu->dev);
    pci_dev_put(gpu);
    pci_unlock_rescan_remove();
    return ret;
}

module_init(hotfix_init);
MODULE_LICENSE("GPL");
MODULE_AUTHOR("Experimental MacBookPro13,2 eGPU Lab");
MODULE_DESCRIPTION("Runtime 32-bit Thunderbolt PCIe aperture repair for MacBookPro13,2");
