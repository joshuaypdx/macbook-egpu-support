/* SPDX-License-Identifier: GPL-2.0 */
#include <assert.h>
#include <string.h>
#include "../src/bridge_slots.h"

int main(void)
{
    /* Device/function bytes for the physical bridge path, leaf to root. */
    static const unsigned char observed[] = { 0, 0, 8, 0, 8, 0, 0xe4 };

    assert(sizeof(mbp132_bridge_devfns) == sizeof(observed));
    assert(memcmp(mbp132_bridge_devfns, observed, sizeof(observed)) == 0);
    return 0;
}
