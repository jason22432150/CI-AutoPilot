import hashlib
import io
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from artifact_download import download_artifact, allowed_storage, DownloadCancelled

class TestDownload(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cancel = threading.Event()
        self.storage = "https://test.blob.core.windows.net/a?sig=short-lived"
        name = "CI-AutoPilot-macos-arm64.zip"
        payload = b"test"
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr(name, payload)
            archive.writestr(name + ".sha256", hashlib.sha256(payload).hexdigest() + "  " + name + "\n")
        self.raw = data.getvalue()
        self.candidate = dict(target="macos-arm64", artifact_id=1, commit="a"*40,
                              digest="sha256:"+hashlib.sha256(self.raw).hexdigest(), size=len(self.raw))

    def opener(self, data=None, url=None):
        redirect = HTTPError("https://api.github.com", 302, "Found",
                             {"Location": url or self.storage}, io.BytesIO())
        response = io.BytesIO(self.raw if data is None else data)
        response.status = 200
        response.headers = {}
        return Mock(open=Mock(side_effect=[redirect, response]))

    def test_success_separates_token_and_uses_unique_directory(self):
        opener = self.opener()
        with patch("artifact_download.urllib.request.build_opener", return_value=opener):
            path = download_artifact(self.root, self.candidate, "secret", self.cancel)
        self.assertEqual(path.read_bytes(), self.raw)
        requests = [call.args[0] for call in opener.open.call_args_list]
        self.assertEqual(requests[0].get_header("Authorization"), "Bearer secret")
        self.assertIsNone(requests[1].get_header("Authorization"))
        self.assertEqual(requests[1].full_url, self.storage)
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_invalid_redirect_rejected(self):
        for url in ("http://test.blob.core.windows.net/a", "https://localhost/a",
                    "https://test.blob.core.windows.net.evil.com/a",
                    "https://user@test.blob.core.windows.net/a",
                    "https://@test.blob.core.windows.net/a",
                    "https://test.blob.core.windows.net/a\\b",
                    "https://test.blob.core.windows.net/a\n"):
            self.assertFalse(allowed_storage(url))
        opener = self.opener(url="https://evil.test/a")
        with patch("artifact_download.urllib.request.build_opener", return_value=opener):
            with self.assertRaises(ValueError):
                download_artifact(self.root, self.candidate, "secret", self.cancel)
        self.assertEqual(opener.open.call_count, 1)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_truncated_and_corrupt_cleanup(self):
        for data in (self.raw[:-1], b"x"*len(self.raw), self.raw+b"x"):
            with patch("artifact_download.urllib.request.build_opener", return_value=self.opener(data)):
                with self.assertRaises(ValueError):
                    download_artifact(self.root, self.candidate, "secret", self.cancel)
            self.assertEqual(list(self.root.iterdir()), [])

    def test_cancel_cleanup(self):
        def progress(received, total):
            if received:
                self.cancel.set()
        with patch("artifact_download.urllib.request.build_opener", return_value=self.opener()):
            with self.assertRaises(DownloadCancelled):
                download_artifact(self.root, self.candidate, "secret", self.cancel, progress)
        self.assertEqual(list(self.root.iterdir()), [])
