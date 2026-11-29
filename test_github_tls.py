import io
import os
import ssl
import unittest
from unittest.mock import patch
from urllib.error import URLError, HTTPError
from github_tls import bundled_context, github_context, tls_self_test
from autopilot import GitHub, retry_delay

class TestGitHubTLS(unittest.TestCase):
    def test_bundled_trust_is_strict_and_nonempty(self):
        context = bundled_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreater(len(context.get_ca_certs()), 0)

    def test_default_context_adds_public_roots(self):
        with patch.dict(os.environ, {"SSL_CERT_FILE": "", "SSL_CERT_DIR": ""}):
            context = github_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreater(len(context.get_ca_certs()), 0)

    def test_explicit_missing_ca_fails_closed(self):
        with patch.dict(os.environ, {"SSL_CERT_FILE": "/nonexistent-ca-file.pem", "SSL_CERT_DIR": ""}):
            with self.assertRaisesRegex(ValueError, "SSL_CERT_FILE"):
                github_context()

    def test_github_request_passes_verified_context(self):
        github = GitHub("test-token")
        with patch.dict(os.environ, {"SSL_CERT_FILE": "", "SSL_CERT_DIR": ""}), patch(
                "autopilot.urllib.request.urlopen", return_value=io.BytesIO(b'{"ok":true}')) as request:
            self.assertEqual(github.get("/test"), {"ok": True})
            ctx = request.call_args.kwargs["context"]
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)

    def test_certificate_error_stops_without_retry(self):
        with patch.dict(os.environ, {"SSL_CERT_FILE": "", "SSL_CERT_DIR": ""}), patch(
                "autopilot.urllib.request.urlopen",
                side_effect=URLError(ssl.SSLCertVerificationError("untrusted"))):
            with self.assertRaisesRegex(RuntimeError, "HTTPS") as exc:
                GitHub("test-token").get("/test")
            self.assertIsNone(retry_delay(exc.exception, 1))
            self.assertNotIn("test-token", str(exc.exception))

    def test_network_smoke_uses_no_token_and_verified_tls(self):
        with patch("github_tls.urllib.request.urlopen", return_value=io.BytesIO(b"{}")) as request:
            self.assertEqual(tls_self_test(), 0)
            self.assertIsNone(request.call_args.args[0].get_header("Authorization"))
            self.assertTrue(request.call_args.kwargs["context"].check_hostname)

    def test_rate_limit_is_tls_success_not_authentication(self):
        error = HTTPError("https://api.github.com/rate_limit", 429, "limit", {}, io.BytesIO(b""))
        with patch("github_tls.urllib.request.urlopen", side_effect=error):
            self.assertEqual(tls_self_test(), 0)
