import unittest
from unittest.mock import patch
from io import BytesIO
import hashlib
from pathlib import Path
import tempfile

from valkey_versions import HASHES, UPSTREAM, latest, main, source_checksum, update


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

    def test_source_checksum_verifies_exact_archive_url(self):
        archive = b"Valkey archive"
        digest = hashlib.sha256(archive).hexdigest()
        url = f"{UPSTREAM}/archive/refs/tags/7.2.17.tar.gz"
        for published, matches in [(digest, True), ("a" * 64, False)]:
            manifest = f"hash valkey-7.2.17.tar.gz sha256 {published} {url}\n"
            manifest += f"hash valkey-7.2.17.tar.gz sha256 {'b' * 64} https://example.com/other.tar.gz\n"
            with self.subTest(matches=matches), patch(
                "valkey_versions.urlopen",
                side_effect=lambda location, timeout: BytesIO(manifest.encode() if location == HASHES else archive),
            ):
                if matches:
                    self.assertEqual(source_checksum("7.2.17"), digest)
                else:
                    with self.assertRaisesRegex(ValueError, "does not match"):
                        source_checksum("7.2.17")

    def test_source_checksum_warns_when_hash_is_unpublished(self):
        archive = b"Valkey archive"
        with patch("valkey_versions.urlopen", side_effect=[BytesIO(b""), BytesIO(archive)]), patch(
            "builtins.print"
        ) as output:
            self.assertEqual(source_checksum("10.0.0"), hashlib.sha256(archive).hexdigest())
        output.assert_called_once_with("::warning::No Valkey-published source checksum for 10.0.0")

    def test_update_outputs_only_new_versions_without_published_hashes(self):
        archive = b"Valkey archive"
        digest = hashlib.sha256(archive).hexdigest()
        manifest = f"hash valkey-8.1.1.tar.gz sha256 {digest} {UPSTREAM}/archive/refs/tags/8.1.1.tar.gz\n"
        tags = "ref refs/tags/7.2.9\nref refs/tags/8.1.1\nref refs/tags/9.0.0\nref refs/tags/10.0.0\n"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "versions.sha256")
            output = Path(temp, "output")
            path.write_text(pin("7.2.9") + "\n")
            with patch("sys.argv", ["valkey_versions.py", "update", str(path)]), patch.dict(
                "os.environ", {"GITHUB_OUTPUT": str(output)}
            ), patch("valkey_versions.subprocess.check_output", return_value=tags), patch(
                "valkey_versions.urlopen",
                side_effect=lambda url, timeout: BytesIO(manifest.encode() if url == HASHES else archive),
            ):
                main()
            self.assertEqual(output.read_text(), "unpublished-versions=9.0.0, 10.0.0\n")
            self.assertEqual(path.read_text().splitlines(), [
                pin("7.2.9"), *(f"{digest}  valkey-{version}.tar.gz" for version in ["8.1.1", "9.0.0", "10.0.0"]),
            ])
