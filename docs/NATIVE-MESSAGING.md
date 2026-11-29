# Native Messaging — Phase 2 protocol prototype

Official Chrome protocol: https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging

The source-mode Python host and TypeScript contract implement a one-shot hello handshake, not task transfer. Each frame is UTF-8 JSON prefixed by a native-endian unsigned 32-bit byte length. Local limit 16 KiB in both directions. Reject malformed/truncated/oversize frames, duplicate JSON keys, non-finite JSON, unsupported schema/version/command and mismatched caller origin. stdout contains only framed replies. On Windows set binary I/O.

Request: {"version":1,"type":"hello","id":"0123456789abcdef0123456789abcdef"}.
Reply: same version and id, type hello_ack, host io.github.jason22432150.ciautopilot, capabilities ["hello"].

The prototype accepts a locally fixed 32-character extension ID and checks Chrome's caller origin exactly. The command-line origin is not independent authentication against another local process. The next phase must implement an explicit per-user host registration restricted to a single allowed_origins entry, a trusted absolute launcher path, safe install/uninstall, and actual Chrome handshake. No wildcard origins; no shell command from the browser. No installed host or nativeMessaging permission yet, no desktop task access or remote response extraction.

Tests run binary subprocess pipes on macOS, Windows and Linux; Linux Chrome extension CI also sends a real framed request from Node to Python. Tests do not launch Chrome or register the host.

The user-confirmed extension is unchanged. Do not enable unattended sending or output extraction; the supported existing-conversation transport gate in WEB-FIRST.md remains unchanged.

## Phase 3: source-mode macOS registration

native_install.py creates the per-user Chrome manifest under ~/Library/Application Support/Google/Chrome/NativeMessagingHosts and a private CI-AutoPilot-NativeHost directory containing a copied host and shell launcher with fixed absolute interpreter path and fixed extension ID. The launcher forwards Chrome's arguments to isolated Python (-I), never interprets a message as a shell command. Refuse existing registration or directory, symlink directory components, unknown files on removal, and nonmatching manifests. Uninstall removes the matching manifest first, then only the two expected files and private directory. This is not protection against a malicious process with the same user privileges; interrupted operations may need manual inspection. macOS source-mode only; no sudo, no automatic registration, no desktop process integration. The popup's explicit test uses one-shot sendNativeMessage and validates the request ID and response, with a five-second UI timeout (not a process cancellation guarantee). Real Chrome acceptance pending. See chrome-extension/README.md for installation and uninstall.

## Phase 4: one-shot desktop handoff

Explicit desktop action on a ready CI event uses the existing revalidation and an atomic receipt/budget/checkpoint transaction to create a browser_handoffs row, scoped to the canonical conversation URL. The source native host accesses only the standard local ledger, not a browser-supplied path; take_handoff requests require the exact URL and matching pending checkpoint. A three-minute expiration and atomic deletion prevent repeated retrieval. Stop/WAIT_CI/direct continuation revoke pending handoffs; normal desktop shutdown revokes active handoffs. After an abnormal exit an unclaimed handoff may remain until expiry. A lost reply is not retried. SQLite deletion is not secure erasure. No arbitrary file access, browser response extraction, remote submission or desktop commands. The popup only fills its own fields for explicit subsequent copying. Host 0.1.1 source copy must be unregistered and reinstalled from the matching source before using extension 0.1.2. Hello remains backward compatible and alone does not verify task support. Real Chrome and frozen desktop end-to-end testing pending.
