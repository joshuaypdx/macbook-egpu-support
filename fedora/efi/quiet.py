"""Silence the three routine messages in the pinned Apple EFI helper."""
import hashlib
from pathlib import Path
import struct
import sys

UPSTREAM = "3ee1eb684e9fd5901dadeb5f693b374604b0ec0bce6047eeb0953dae6d7fd5d6"
MESSAGES = (
    "apple_set_os started\r\n",
    "Set os version to Mac OS X 10.9.\r\n",
    "Set os vendor to Apple Inc..\r\n",
)


def checksum(image, field):
    total = 0
    for offset in range(0, len(image), 2):
        if offset not in (field, field + 2):
            total += int.from_bytes(image[offset:offset + 2], "little")
            total = (total & 0xffff) + (total >> 16)
    return total + len(image)


def quiet_helper(original):
    if hashlib.sha256(original).hexdigest() != UPSTREAM:
        raise ValueError("Unexpected upstream EFI helper")
    result = bytearray(original)
    pe = struct.unpack_from("<I", original, 0x3c)[0]
    field = pe + 24 + 64
    if original[pe:pe + 4] != b"PE\0\0" or struct.unpack_from("<I", original, field)[0] != checksum(original, field):
        raise ValueError("Unexpected EFI executable header")
    for message in MESSAGES:
        encoded = (message + "\0").encode("utf-16le")
        if original.count(encoded) != 1:
            raise ValueError(f"Missing or ambiguous EFI message {message!r}")
        start = original.index(encoded)
        # UEFI OutputString returns immediately for an empty string. Keep all
        # call sites, code and other data identical to the validated helper.
        result[start:start + len(encoded)] = bytes(len(encoded))
    struct.pack_into("<I", result, field, checksum(result, field))
    return bytes(result)


if __name__ == "__main__":
    source, destination = map(Path, sys.argv[1:])
    destination.write_bytes(quiet_helper(source.read_bytes()))
