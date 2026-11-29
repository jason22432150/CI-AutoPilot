# Web-first roadmap (2026-11-29)

## Objective

The user requires a closed loop in an **existing ChatGPT Web conversation**, preserving its project context, account and tools. The desktop application monitors all selected GitHub Actions for the configured repository and branch. On completion, the desired integration opens the exact existing conversation, submits the configured continuation prompt once, waits for the complete assistant response, returns a reliable final AUTO status, and applies the next action.

CONTINUE permits another turn without new CI; WAIT_CI waits for a fresh CI event; HUMAN_REQUIRED, COMPLETED, CONTEXT_LIMIT, BLOCKED and unknown or missing status stop. Retain receipts, duplicate suppression, budgets, explicit cancellation and recovery after uncertainty.

Local Codex CLI / Agent work is deferred. Preserve existing experimental code but do not substitute an independent session or require Codex installation. Do not create scheduled tasks without explicit user authorization.

## Implemented and verified baseline

- macOS user-reported acceptance: ca1d309 (16 operations), ba6523d (6 operations), 56e8a45 (9 operations). Total 31 passing checks across versions, including repeated checks, not 31 distinct features. See ALPHA-ACCEPTANCE.md.
- Manual CONTINUE, WAIT_CI, stale WAIT_CI rejection, consumed CI rejection, COMPLETED, and restart without automatic continuation passed on 56e8a45.
- Chrome companion Phase 1: Manifest V3 and TypeScript popup for explicit tab selection, local settings and clipboard handoff.
- Phase 2: bounded one-shot Native Messaging protocol and cross-language Python/TypeScript handshake tests.
- Phase 3: explicit macOS source-mode host registration/uninstall; one allowed extension origin; popup ID copy and hello test.
- Phase 4: desktop CI handoff is reserved atomically with the receipt, scoped to a canonical conversation URL and expires in three minutes. The extension explicitly consumes it once and populates its own fields. Extension version 0.1.2. No browser-to-desktop response status channel exists yet.
- Desktop commit 8a6de28 adds a session-only, default-off option to automatically open the canonical conversation URL with the default browser after all selected CI workflows are ready. No CI receipt, clipboard write, prompt submission or response action occurs during this navigation.
- At 8a6de283bc2400e5363330771260400eeb9b2b32, [Cross-platform CI](https://github.com/jason22432150/CI-AutoPilot/actions/runs/46253407736) passed 3/3 and [Desktop packages](https://github.com/jason22432150/CI-AutoPilot/actions/runs/46253407826) passed 5/5. User screenshot confirmed desktop 037e195d launch, four project tabs and the Chrome handoff button. Actual Chrome/host end-to-end acceptance and auto-open real-device acceptance remain outstanding.

## Remaining requirements

1. Verify the existing Chrome/native host/desktop path on macOS arm64 and document the actual result.
2. Evaluate documented, authorized existing-conversation integration options for submitting the configured prompt and obtaining a reliable final-response signal. A supported remote response transport has not been established. Apps SDK follow-up messages and model-invoked MCP tools are candidates for verification, not confirmed solutions.
3. Define the remaining browser-to-desktop status transport and exact task/turn correlation. Only act on an authenticated, validated, complete response associated with the expected task and conversation. Do not mistake streaming text, an earlier response, a clipboard value, a tab navigation, or a transport acknowledgement for a completed AI turn.
4. Integrate the validated status with the existing state machine and budgets. Unknown, ambiguous, unauthorized, cancelled or timed-out operations stop without automatic replay. Keep manual handoff as fallback.
5. Add regression coverage for duplicates, delayed or stale status, wrong conversation, multiple projects, network/authorization failure, stop/timeout, process restart and interrupted handoff. Test transport separately using controlled fixtures before real-device acceptance.

Do not collect credentials, cookies or session secrets, bypass service controls, introduce an unapproved independent AI session, or send arbitrary local commands. Use explicit user authorization for enabling automation and allow immediate stopping. Do not claim a feature is complete merely because a mock test or packaging CI passes.

## Acceptance

The final milestone requires evidence of the exact configured existing conversation, one continuation per eligible CI event, reliable full-response completion and status return, correct CONTINUE/WAIT_CI/stop transitions, bounded retries and recovery, and preservation of the accepted manual path. At present, automatic prompt submission, complete-response detection, automatic status return and the unattended loop are not implemented. Do not spend the remaining milestone on unrelated desktop features. See NATIVE-MESSAGING.md and ../chrome-extension/README.md for the local transport and installation details.
