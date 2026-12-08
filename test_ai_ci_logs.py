import io
import unittest
import urllib.error
from unittest.mock import patch
from ai_ci_logs import _read_log, collect_log_receipts, MAX_BYTES

class Response(io.BytesIO):
    status = 200
    def __init__(self, data, headers=None):
        super().__init__(data)
        self.headers = headers or {}

class Opener:
    def __init__(self, url="https://logs.actions.githubusercontent.com/file?sig=secret", data=b"error", headers=None):
        self.url, self.data, self.headers = url, data, headers
        self.requests = []
    def open(self, request, timeout):
        self.requests.append(request)
        if len(self.requests) == 1:
            raise urllib.error.HTTPError(request.full_url,302,"redirect",
                                         {"Location":self.url},io.BytesIO())
        return Response(self.data,self.headers)

class TestLogDownload(unittest.TestCase):
    def test_token_isolated(self):
        opener = Opener()
        self.assertIsNone(_read_log(opener,"/repos/o/r/actions/jobs/1/logs","private-token"))
        self.assertEqual(opener.requests[0].get_header("Authorization"),"Bearer private-token")
        self.assertIsNone(opener.requests[1].get_header("Authorization"))
        self.assertIsNone(opener.requests[1].get_header("Cookie"))
    def test_untrusted_redirect(self):
        for url in ("http://logs.actions.githubusercontent.com/a",
                    "https://evil.example/a",
                    "https://user@logs.actions.githubusercontent.com/a"):
            opener = Opener(url=url)
            with self.assertRaises(ValueError):
                _read_log(opener,"/repos/o/r/actions/jobs/1/logs","token")
            self.assertEqual(len(opener.requests),1)
    def test_large_log(self):
        with self.assertRaises(ValueError):
            _read_log(Opener(data=b"x"*(MAX_BYTES+1)),"/repos/o/r/actions/jobs/1/logs","token")
    def test_empty_log(self):
        with self.assertRaises(ValueError):
            _read_log(Opener(data=b"   "),"/repos/o/r/actions/jobs/1/logs","token")
    def test_incomplete_log(self):
        with self.assertRaises(ValueError):
            _read_log(Opener(headers={"Content-Length":"100"}),"/repos/o/r/actions/jobs/1/logs","token")
    def test_compressed_log_rejected(self):
        with self.assertRaises(ValueError):
            _read_log(Opener(headers={"Content-Encoding":"gzip"}),"/repos/o/r/actions/jobs/1/logs","token")
    @patch("ai_ci_logs.collect_failed_steps",return_value=())
    def test_no_jobs(self, mocked):
        with self.assertRaises(ValueError):
            collect_log_receipts(None,None,None)
