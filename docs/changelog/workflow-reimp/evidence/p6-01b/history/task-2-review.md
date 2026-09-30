# Task 2 independent review

Reviewed base `bd21c13b957dca76477836ba5bd7a725b0612472` → head `50926785425cd70ed4c37eb4df417131dc509ee1`. Read the supplied diff package once, the task brief/report, CONTRACT-v2 §4.16, spec-p6-01b-sse §2.4, and the approved design. Source/context inspection was read-only; only this review artifact was written.

## Verdicts

- **Spec compliance: ❌** — provider usage preservation is not established for the application's normal custom-base-URL OpenAI-compatible providers, and the new invocation path demonstrably disables usage collection for those clients by default.
- **Task Quality: Changes Required** — one Important issue. No Critical findings.

## Findings

### Important — request usage on the selected streaming path

**Location:** `app/workflow/nodes/llm_node.py:262` (also impacts token projection at line 241).

The new selected path calls `llm.stream(messages, config=config)` without arranging streaming usage collection. The application's `build_chat_model` passes provider `base_url` and does not set `stream_usage` (`app/services/llm/llm_store.py:98–117`). In the installed `langchain_openai`, usage defaults to enabled only when there is no custom base URL/client; `_stream` adds `stream_options.include_usage` only when `_should_stream_usage()` returns true. Therefore an OpenAI-compatible endpoint which supplies usage in normal invoke responses but requires that streaming option will lose its usage counters when this change switches the terminal LLM to stream. `_project_output` then silently records zero tokens; the Langfuse completion callback also receives no usage. This violates spec §2.4's requirement that model usage and audit do not regress.

**Evidence:** an offline construction of `ChatOpenAI(model="offline-test", api_key="offline-test", base_url="https://provider.invalid/v1")` returned `stream_usage=None`, `_should_stream_usage()=False`. No request was sent. Installed SDK source at `langchain_openai/chat_models/base.py:814–833,1180–1193` confirms the outgoing streaming option is omitted. The existing usage test manually injects a usage chunk and therefore cannot catch failure to request one.

**Fix direction:** preserve usage for supported injected/provider clients when selecting streaming, using a capability-aware configuration or host factory setting rather than blindly adding provider-specific kwargs to every arbitrary model. Add an offline test with a real ChatOpenAI client and mocked transport/client to assert `stream_options.include_usage` and nonzero node audit/final usage, plus callback usage where appropriate. Keep one provider invocation and existing tenacity behavior.

## Missing / Extra / Misunderstood

- **Missing:** streaming usage negotiation/preservation for custom-base-URL clients; a test at the actual provider request boundary. The static-policy table also omits explicit parallel/fan-out, conditional edge, multiple marked outlet and positive multi-node serial cases mentioned or implied by the brief. The implementation rejects the unsafe cases by inspection; these are optional follow-up regression cases, not separate blocking findings.
- **Extra:** no unjustified implementation scope expansion found. Registry-level reset after final validation failure is necessary to satisfy final failure clearing.
- **Misunderstood:** retaining/merging a usage chunk, if supplied, is insufficient to preserve usage when the invocation mode itself changes how usage must be requested.

## Verified by inspection

- Conservative root source proof rejects explicit outputs.answer, marked non-LLM/multiple marked nodes, control-flow nodes, conditional edges, branching/merging, disconnected nodes and nonterminal Answer sources.
- First nonempty text is buffered until a second genuine string fragment arrives; empty and metadata fragments cannot create fake deltas. No invoke-result slicing or callback token emission was added.
- Stream iteration failures clear visible fragments before retry; registry failure clears fragments after later Answer/output validation failures.
- Root run ID/node key/parent guards prevent same-key child capture. ContextVar policy is created per execution and restored in finally; overlapping-root tests exercise separate policies/sinks.
- Public execute signatures remain unchanged; engine imports remain inside app.workflow and third-party/stdlib boundaries, with imports at module top.
- The callback invocation config is still used once per model attempt; the fake real LangChain model test checks one start/end pair. Final answer remains extracted through existing RunResult semantics.

## Validation and limits

Accepted the report's focused 65-pass run, 3075-pass unit gate, lint and typecheck evidence without rerunning those suites, as requested. Ran only the named-risk offline ChatOpenAI construction described above. TDD ordering is reported in the implementer artifact; I cannot independently establish historical RED output from the final diff. No real provider/network behavior was tested. Actual Langfuse SDK trace correlation on the streaming path is not directly tested by the new generic callback-count test; its context handoff appears preserved by inspection. Host answer_final projection, feature gating and end-to-end SSE/checkpointer behavior belong to later tasks and are not claimed complete by this review.
