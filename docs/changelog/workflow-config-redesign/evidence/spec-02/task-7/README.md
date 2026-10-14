# Task 7 — structured LLM generation

O08/O09/O10 implementation; final whole-unit/coverage gate PASS.

- Frozen StructuredResult / prepare_structured_invocation / decode_structured_result signatures; SDK raw identity and consumed usage are retained independently from parsed business values.
- Resource structured_output_method defaults json; validated metadata populates model.profile and never enters generation kwargs. Workflow overrides cannot change resource capabilities; unknown env endpoints cannot inherit SDK model-name native profiles. No capability probe/network request.
- Verified OpenAI json_schema/include_raw/strict=False and Anthropic json_schema/include_raw paths. JSON fallback adds a fixed quoted schema instruction, strictly parses actual JSON with duplicate-key/finite/type/extra/required checks. No fences/trailing salvage, defaults, corrective request or native→JSON fallback.
- Parsing is outside tenacity; 429/5xx remain model-only retry. Fixed raw token counters ignore usage details. Callbacks/span/model identity remain per invocation.
- Anthropic env respects explicit endpoint; temperature protocol range and explicit false capability are enforced. Node/provider parameter precedence remains the Task5 rule.
- Console exceptions retain frame locations and IDs while excluding Rich locals/generated content. Invocation errors retain safe status/type summaries and actual attempt count; recorder/trace/current public contracts unchanged.
- Structured depth includes result in the shared FieldDef three-level limit; text preserves otherwise legal inactive schema and rechecks on activation. Engineering rulings and scope costs are in progress.md.
- Initial two collection REDs recorded. Subsequent capability/depth, parameter, generated-content trace, parsed-source/opaque-value/text-draft REDs retained. Registry trace fixture initially misused logs; corrected execution_logs produced actual RED. Unknown privacy-test pathname diagnostic was not a test pass.
- Genuine installed-SDK Node runtime matrix8 + prior experiments and new regressions50 PASS; final structured/capability47 PASS. Logs preserve original failures/successes. Final whole-unit4370 PASS /472 deselected /324 coverage-run warnings（195.49s）; workflow coverage94.35%; make check0 errors/0 warnings. Native core coverage details remain in coverage.json.gz. Final snapshot includes the logger caching fix; prior failed gate is explicitly retained.

Task8/9 UI/independent review/fresh PG+browser remain open; this is not complete Spec02 acceptance.
