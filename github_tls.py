"""Verified HTTPS for GitHub API, including frozen Python distributions."""
import os
import ssl
import urllib.error
import urllib.request
from pathlib import Path
import certifi

class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward authenticated requests to any redirect destination."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def bundled_context():
    # Explicit CA file also checks that PyInstaller collected certifi's data.
    return ssl.create_default_context(cafile=certifi.where())

def github_context():
    # Respect explicit administrator/user trust overrides rather than silently
    # extending a deliberately restricted trust policy.
    cafile = os.environ.get("SSL_CERT_FILE") or None
    capath = os.environ.get("SSL_CERT_DIR") or None
    if cafile or capath:
        if cafile and not Path(cafile).is_file():
            raise ValueError("SSL_CERT_FILE 指定的 CA 憑證檔不存在")
        if capath and not Path(capath).is_dir():
            raise ValueError("SSL_CERT_DIR 指定的 CA 憑證目錄不存在")
        return ssl.create_default_context(cafile=cafile, capath=capath)
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context

def tls_self_test():
    # No credentials. An HTTP response, even a rate-limit error, confirms
    # the verified TLS handshake; it does not establish authenticated access.
    request = urllib.request.Request("https://api.github.com/rate_limit",
                                     headers={"User-Agent": "CI-AutoPilot-TLS-Test"})
    try:
        with urllib.request.urlopen(request, context=bundled_context(), timeout=15) as response:
            response.read(1024)
    except urllib.error.HTTPError as exc:
        if exc.code not in (403, 429):
            raise
        exc.close()
    return 0
