"""Check the EFI header and that diagnostics survive the data-only patch."""
import importlib.util
from pathlib import Path
import struct
import unittest

efi = Path(__file__).resolve().parents[1] / "efi"
spec = importlib.util.spec_from_file_location("quiet", efi / "quiet.py")
quiet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quiet)


class QuietHelper(unittest.TestCase):
    def test_only_console_messages_and_pe_checksum_change(self):
        original = (efi / "apple_set_os.efi").read_bytes()
        patched = (efi / "apple_set_os_quiet.efi").read_bytes()
        self.assertEqual(patched, quiet.quiet_helper(original))
        self.assertEqual(len(original), len(patched))
        field = struct.unpack_from("<I", original, 0x3c)[0] + 88
        restored = bytearray(patched)
        restored[field:field + 4] = original[field:field + 4]
        for message in quiet.MESSAGES:
            raw = (message + "\0").encode("utf-16le")
            index = original.index(raw)
            self.assertEqual(patched[index:index + len(raw)], bytes(len(raw)))
            restored[index:index + len(raw)] = raw
        self.assertEqual(restored, original)
        for message in ("Could not locate the apple set os protocol.",
                        "Could not set version.", "Could not set vendor."):
            self.assertIn(message.encode("utf-16le"), patched)

    def test_refuses_a_different_helper(self):
        with self.assertRaisesRegex(ValueError, "Unexpected upstream EFI helper"):
            quiet.quiet_helper(b"not the pinned helper")


if __name__ == "__main__":
    unittest.main()
