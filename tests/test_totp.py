"""Tests for the two-factor codes (totp.py) and the QR codes (qr.py).
Run with:  python3 -m unittest discover tests
"""
import base64
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import qr  # noqa: E402
import totp  # noqa: E402

# The RFC 6238 test key (ASCII "12345678901234567890"), in base32 like an authenticator app gets it.
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()


class TestTotp(unittest.TestCase):
    def test_rfc_6238_codes(self):
        """The examples from the standard (SHA-1), the last 6 of their 8 digits."""
        for when, code in ((59, "287082"), (1111111109, "081804"), (1111111111, "050471"),
                           (1234567890, "005924"), (2000000000, "279037")):
            self.assertEqual(totp.code_at(RFC_SECRET, when // 30), code, when)

    def test_window_and_replay(self):
        when = 1234567890
        step = when // 30
        for offset in (-1, 0, 1):   # a phone clock 30 s off still works
            self.assertEqual(totp.matching_step(RFC_SECRET, totp.code_at(RFC_SECRET, step + offset), when), step + offset)
        self.assertIsNone(totp.matching_step(RFC_SECRET, totp.code_at(RFC_SECRET, step + 2), when))
        # A used step (and every one before it) never works again.
        self.assertIsNone(totp.matching_step(RFC_SECRET, totp.code_at(RFC_SECRET, step), when, used_step=step))
        self.assertIsNone(totp.matching_step(RFC_SECRET, totp.code_at(RFC_SECRET, step - 1), when, used_step=step))

    def test_input_and_recovery_codes(self):
        self.assertEqual(totp.normalize(" 123 456 "), "123456")
        self.assertEqual(totp.normalize("ABCDE-FGHJK"), "abcdefghjk")
        self.assertEqual(totp.normalize("x" * 100), "")   # too long: never a code
        self.assertEqual(totp.normalize(None), "")
        self.assertTrue(totp.is_code("012345"))
        self.assertFalse(totp.is_code("12345a"))
        codes = totp.new_recovery_codes()
        self.assertEqual(len(set(codes)), totp.RECOVERY_COUNT)
        for code in codes:
            self.assertRegex(code, r"^[a-z2-9]{5}-[a-z2-9]{5}$")
            self.assertEqual(totp.recovery_hash(code), totp.recovery_hash(code.upper().replace("-", " ")))
        self.assertEqual(len(base64.b32decode(totp.new_secret())), totp.SECRET_BYTES)

    def test_uri(self):
        uri = totp.uri("ABC", "anna", "kwesto.example")
        self.assertEqual(uri, "otpauth://totp/Kwesto%3Aanna%40kwesto.example?secret=ABC&issuer=Kwesto"
                              "&algorithm=SHA1&digits=6&period=30")


class TestQr(unittest.TestCase):
    def test_reed_solomon(self):
        """The example from the QR standard's annex: "01234567" in version 1-M."""
        data = [0x10, 0x20, 0x0C, 0x56, 0x61, 0x80, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11]
        self.assertEqual(qr.rs_remainder(data, qr.rs_divisor(10)),
                         [0xA5, 0x24, 0xD4, 0xC1, 0xED, 0x36, 0xC7, 0x87, 0x2C, 0x55])

    def test_sizes_and_patterns(self):
        for length, version in ((1, 1), (14, 1), (15, 2), (120, 7), (122, 7), (123, 8), (666, 20)):
            rows = qr.encode("x" * length)
            size = 17 + 4 * version
            self.assertEqual((len(rows), {len(r) for r in rows}), (size, {size}), length)
            finder = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
            self.assertEqual([r[:7] for r in rows[:7]], finder)            # top left
            self.assertEqual([r[-7:] for r in rows[:7]], finder)           # top right
            self.assertEqual([r[:7] for r in rows[-7:]], finder)           # bottom left
            self.assertEqual(rows[6][8:size - 8], ("10" * size)[:size - 16])   # timing line
            self.assertEqual(rows[size - 8][8], "1")                       # the always dark module
        with self.assertRaises(ValueError):
            qr.encode("x" * 667)

    def test_otpauth_link_fits(self):
        """The longest link the setup can make (30-character name, long host name) still fits."""
        link = totp.uri(totp.new_secret(), "n" * 30, "h" * 100)
        self.assertLessEqual(len(qr.encode(link)), 17 + 4 * 20)


if __name__ == "__main__":
    unittest.main()
