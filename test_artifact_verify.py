import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from artifact_verify import verify_artifact, can_verify

class TestArtifactVerification(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "artifact.zip"

    def fixture(self, target="macos-arm64", bad_inner=False, extra=False):
        name = "CI-AutoPilot-" + target + (".tar.gz" if target.startswith("linux") else ".zip")
        payload = b"sample package"
        checksum = "0"*64 if bad_inner else hashlib.sha256(payload).hexdigest()
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr(name, payload)
            archive.writestr(name+".sha256", checksum+"  "+name+"\n")
            if extra:
                archive.writestr("../extra", b"no")
        raw = self.path.read_bytes()
        return dict(target=target, size=len(raw), digest="sha256:"+hashlib.sha256(raw).hexdigest())

    def test_valid_all_platforms(self):
        for target in ("macos-arm64", "macos-x64", "windows-x64", "linux-x64", "linux-arm64"):
            candidate = self.fixture(target)
            self.assertIn(target, verify_artifact(self.path, candidate))

    def test_wrong_outer_hash_and_size(self):
        candidate = self.fixture()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            verify_artifact(self.path, {**candidate, "digest": "sha256:"+"0"*64})
        with self.assertRaisesRegex(ValueError, "大小"):
            verify_artifact(self.path, {**candidate, "size": 1})

    def test_wrong_inner_hash(self):
        candidate = self.fixture(bad_inner=True)
        with self.assertRaisesRegex(ValueError, "內層"):
            verify_artifact(self.path, candidate)

    def test_reject_extra_entries_without_extraction(self):
        candidate = self.fixture(extra=True)
        with self.assertRaisesRegex(ValueError, "封裝內容"):
            verify_artifact(self.path, candidate)
        self.assertFalse((Path(self.tmp.name).parent / "extra").exists())

    def test_no_trusted_digest(self):
        candidate = self.fixture()
        candidate["digest"] = None
        self.assertFalse(can_verify(candidate))
        with self.assertRaises(ValueError):
            verify_artifact(self.path, candidate)
