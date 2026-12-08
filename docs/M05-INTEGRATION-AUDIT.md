# M05-T03 production integration audit (R16)

Reviewed immutable commit 69826ac34fba91bf8560a7a697a3542d9c523797.

## Actual runtime path

- desktop.py: monitor() path obtains GitHub.snapshot, Gate.observe and completed_key; drain ready enables manual buttons. continue_chat -> verify -> finish_continue -> Ledger.claim_guarded -> manual clipboard/browser or native handoff. Completed CI is not necessarily successful CI. No repair-specific review is invoked.
- ledger.py: guarded receipt, budget, checkpoint and optional browser handoff are transactional; non-success count is tracked. This is not repair consent.
- native_host.py: hello/take_handoff only, canonical URL scoped, one-shot retrieval; no remote response channel.
- chrome-extension/src/core.ts and popup.ts: explicit focus/open/copy and native handoff retrieval, no submission.
- ai_adapter.py: ManualAdapter and MockAdapter only; capabilities explicitly disallow live adapters.
- ai_ci_repair_flow.py: post-change fixture candidate, not pre-edit permission. No authenticated user consent, content review, or production dispatch. Existing expiry and rollback limitations remain.

## Remaining gates

1. R17: existing desktop guarded manual path: identify failed versus cancelled/neutral/skipped events; offer explicit manual diagnostic handoff for matching failed CI, safe bounded metadata, no raw logs or auto-edit. Preserve manual path and budgets; no dispatch on ambiguous evidence. Test current SHA and attempt, cancellation, stale status and unchanged baseline.
2. R18+: integrate read-only Step receipts with explicit human review and precise scope. Do not treat keyword hints as confirmed root cause. Provide safe manual workflow for cases outside narrow automated scope.
3. Only after supported authorized existing-conversation transport is established, integrate authenticated complete-response evidence and real consent with pre-edit gate. No cookies, undocumented endpoints, arbitrary local commands or separate conversation. Do not claim current native messaging supports this.
4. Review actual patch semantics and all required checks after repair; bind consent to exact change, not just file names. Verify current CI and task acceptance. Preserve manual fallback and stop controls.
5. Real device acceptance of existing Chrome/native/desktop flow and full closed loop remains outstanding under WEB-FIRST.md; fixture CI success cannot replace it.

No architecture change, dependency change, or runtime behavior change in R16. This audit intentionally stops adding isolated repair abstractions until a real integration path is exercised. M05-T03 remains incomplete.
