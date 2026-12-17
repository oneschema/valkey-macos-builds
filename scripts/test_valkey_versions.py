import unittest

from valkey_versions import latest, update


def pin(version, digit="a"):
    return f"{digit * 64}  valkey-{version}.tar.gz"


class VersionTests(unittest.TestCase):
    def test_latest_stable_per_major(self):
        self.assertEqual(
            latest(["6.9.9", "7.2.9", "7.2.10", "7.10.0", "7.10.1-rc1",
                    "8.1.0", "v9.1.0", "10.0.0"]),
            {7: "7.10.0", 8: "8.1.0", 10: "10.0.0"},
        )

    def test_update_preserves_newer_pins_and_openssl(self):
        openssl = f"{'b' * 64}  openssl-3.5.10.tar.gz"
        old = [pin("7.2.9"), pin("8.1.2"), openssl]
        calls = []

        def checksum(version):
            calls.append(version)
            return "c" * 64

        new = update(old, ["7.2.10", "8.1.1", "10.0.0"], checksum)
        self.assertEqual(new, [pin("7.2.10", "c"), pin("8.1.2"), pin("10.0.0", "c"), openssl])
        self.assertEqual(calls, ["7.2.10", "10.0.0"])
        self.assertEqual(update(new, ["7.2.10", "10.0.0"], checksum), new)
        self.assertEqual(calls, ["7.2.10", "10.0.0"])

    def test_duplicate_major_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "major 7"):
            update([pin("7.2.9"), pin("7.2.10")], [], None)
