import hashlib
import json
import tempfile
import unittest
import zipfile
import shutil
from pathlib import Path
from update_prepare import prepare_update, installed_app

class TestUpdatePrepare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "CI-AutoPilot"
        self.source.mkdir()
        (self.source / "old.exe").write_bytes(b"old app")
        self.dest = self.root / "backup"
        self.dest.mkdir()
        self.artifact = self.root / "artifact.zip"
        self.name = "CI-AutoPilot-windows-x64.zip"
        self.payload = b"new archive"
        with zipfile.ZipFile(self.artifact, "w") as archive:
            archive.writestr(self.name, self.payload)
            archive.writestr(self.name + ".sha256",
                             hashlib.sha256(self.payload).hexdigest()+"  "+self.name+"\n")
        raw = self.artifact.read_bytes()
        self.candidate = dict(target="windows-x64", commit="a"*40, artifact_id=123,
                              digest="sha256:"+hashlib.sha256(raw).hexdigest(), size=len(raw))
        self.info = dict(target="windows-x64", commit="b"*40)

    def test_separate_backup_and_verified_package(self):
        work = prepare_update(self.artifact, self.dest, self.candidate, self.source, self.info)
        self.assertEqual((work/"new-package"/self.name).read_bytes(), self.payload)
        self.assertEqual((work/"old-application"/"CI-AutoPilot"/"old.exe").read_bytes(), b"old app")
        self.assertEqual((self.source/"old.exe").read_bytes(), b"old app")
        self.assertFalse(json.loads((work/"PREPARED.json").read_text())["installed"])
        self.assertFalse((work/"artifact.part").exists())

    def test_bad_checksum_and_copy_failure_cleanup(self):
        with self.assertRaises(ValueError):
            prepare_update(self.artifact, self.dest,
                           {**self.candidate, "digest":"sha256:"+"0"*64}, self.source, self.info)
        def fail(source, dest, target):
            dest.mkdir()
            raise OSError("copy failed")
        with self.assertRaises(OSError):
            prepare_update(self.artifact, self.dest, self.candidate, self.source, self.info, fail)
        self.assertEqual(list(self.dest.iterdir()), [])
        self.assertTrue((self.source/"old.exe").exists())

    def test_refuse_nested_destination_or_same_version(self):
        with self.assertRaises(ValueError):
            prepare_update(self.artifact, self.source, self.candidate, self.source, self.info)
        with self.assertRaises(ValueError):
            prepare_update(self.artifact, self.dest, self.candidate, self.source,
                           {**self.info, "commit":self.candidate["commit"]})
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_source_execution_not_installable(self):
        self.assertIsNone(installed_app())
