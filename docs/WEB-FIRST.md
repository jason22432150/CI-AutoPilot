# Web-first roadmap (2026-11-29)

## Current scope

The user's priority is a closed loop in an **existing ChatGPT Web conversation**, with its existing project context and tools. On completion of all selected GitHub Actions for the monitored branch, continue once, wait for the assistant's final response, and act on its final AUTO marker. CONTINUE permits another turn; WAIT_CI waits for new CI; HUMAN_REQUIRED, COMPLETED, CONTEXT_LIMIT, BLOCKED or unrecognized status stop. Retain receipts, duplicate suppression, limits and explicit recovery after uncertainty.

Local Codex CLI / agent work is deferred, including new features and real-device acceptance. Preserve the existing experimental implementation for possible future use; do not require users to install or test Codex for this milestone. Existing GUI manual web handoff remains supported. User-reported macOS acceptance now covers ca1d309 (16 operations), ba6523d (6 operations), and 56e8a45 (9 operations), 31 passing checks across versions, including repeated checks. See ALPHA-ACCEPTANCE.md. In particular, manually confirmed CONTINUE, WAIT_CI, stale WAIT_CI rejection, consumed CI rejection, COMPLETED and restart without automatic continuation passed on 56e8a45. No evidence of unattended Web submission or remote response retrieval.

## Supported integration boundary

As of 2026-11-29, the reviewed public documentation does not establish a supported interface for external applications to submit turns to arbitrary existing ChatGPT Web conversations and obtain their final response programmatically.

- [OpenAI Terms of Use](https://openai.com/policies/terms-of-use/): prohibits automated/programmatic extraction of data or output and bypassing restrictions.
- [Sign in with ChatGPT for open-source apps](https://developers.openai.com/cookbook/articles/sign-in-with-chatgpt): supported identity/eligible plan usage does not grant access to existing ChatGPT conversations.
- [ChatGPT scheduled tasks](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt) and [GitHub connection](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt): supported Work event-triggered tasks include GitHub pull request activity. This is a possible official workflow to evaluate, not evidence of an Actions workflow-completion trigger or of an ability to append turns to arbitrary existing chat IDs.
- [API conversation state](https://developers.openai.com/api/docs/guides/conversation-state): provides separate API-managed conversations, not the specified existing Web conversation.

Do not implement DOM scraping, screenshot/OCR extraction of assistant output, undocumented endpoints, session-cookie collection, simulated UI interactions to evade the restrictions, or an unattended sending loop without reliable supported response/stop semantics. Do not silently substitute a new API conversation or local agent. Do not create a scheduled monitoring task without user authorization.

## Acceptance gate

Full Web continuation is blocked pending a documented supported integration or a user-approved change to the required conversation/trigger model. Keep the already tested manual mode intact. No claim of full automation or stable release based on simulated tests. The next implementation must demonstrably target the selected existing conversation, accept the specified CI completion trigger, receive a supported final status signal and fail closed on unknown/partial response, authorization failure, rate limits or duplicate events.

## Current checkpoint

Manual Web integration is accepted within the reported macOS test scope. Do not repeatedly extend unrelated desktop functionality to give the appearance of progress on full Web automation. The remaining primary blocker is a supported existing-conversation transport and final-response signal. Resume full automation development only when this gate can be satisfied; no new local Agent work is required. Retain known-good 56e8a45 for real-device use. Documentation-only follow-up does not invalidate the reported build's acceptance.

## Browser companion phase 1 (approved direction)

The user approved a Chrome extension companion. Manifest V3 + TypeScript now provides explicitly clicked tab selection, local settings and clipboard handoff without reading page content. This is a browser navigation component, not a ChatGPT response transport. Native Messaging and service worker are deferred to a separate phase; no permissions for them are requested in phase 1. The supported integration acceptance gate above remains unchanged. CI tests use simulated tab actions; real Chrome installation is not yet accepted. See chrome-extension/README.md.

## Browser companion phase 2 (protocol)

Source-mode one-shot Native Messaging handshake and cross-language contract tests implemented. No registered host, browser nativeMessaging permission or task exchange yet. See NATIVE-MESSAGING.md. Existing-conversation remote response transport remains blocked.

## Browser companion phase 3 (macOS registration)

Explicit source-mode user registration and uninstall, single allowed origin, popup ID copy and hello handshake test. No background worker or task transfer; no automatic sending or response retrieval. Actual Chrome acceptance pending. Native host installation is limited to macOS until further work.

## Browser companion phase 4 (task handoff)

Explicit macOS desktop CI handoff is reserved together with the CI receipt, scoped to one canonical conversation URL and expires in three minutes. An explicit extension request consumes it once and populates popup fields; no page content access, sending or response retrieval. This is a local transport, not the missing remote ChatGPT transport. Real Chrome and desktop acceptance pending.

## Optional automatic navigation

The user explicitly requested automatic opening of the existing conversation. A per-session, default-off checkbox permits opening the canonical ChatGPT URL in the default browser on CI readiness, once per monitoring generation/key. No CI receipt, clipboard write, message submission, page content access or automatic response action occurs. A browser error leaves manual handoff available. This is one independently useful step, not the full closed loop. Official Apps SDK widget follow-up messages and model-invoked MCP tools are candidates for further evaluation, but their availability, approvals, existing-conversation binding and final-response semantics must be verified before integrating them. See https://developers.openai.com/plugins/reference and https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt .
