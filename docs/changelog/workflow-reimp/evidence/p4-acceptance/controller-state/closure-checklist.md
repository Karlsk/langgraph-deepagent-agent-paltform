# P4 closure checklist — pending formal verification

Final source: cf6032d (current ed1fb4c is evidence/docs only). Whole review 3f22711..744e222 + scoped9c645d2..cf6032d; no open findings.

- Verify formal report with exact TC-P4-01..06 / eight DoD statuses; unit, PG, new executable-line coverage and each new file >=80, static/signature/redlines, offline performance and disclosed limits.
- Archive final ledger (including six Rulings and all scope dispositions), dependency/resource inventory and final report logs before any cleanup. Preserve source SHA and test filenames; scripts as .py.txt. Literal/encoded credential scan, retained failure facts.
- Create p4-acceptance.md with conclusion, final source and review ranges, TC/DoD evidence map, known limits, six engineering decisions/costs and followup phase boundaries.
- Update original spec top/status/DoD and add acceptance link, preserving approved contract semantics and historical approval dates.
- Update p4-progress: label preflight table as historical, current task table complete, dated finalsource and report links. Preserve previous test counts with source boundaries.
- Update README top/status/P4 row; P5-P8 remain future. Prior P1-P3 records preserved, their pointers not implied invalid.
- Update CONTRACT delivery log only, no signatures/semantics/version change; mark historical status as historical where needed.
- Update approved plan checkbox status and append evidence-based completion table, original request/approval preserved.
- Verify all new/changed local links, gitdiff whitespace, exact production source equivalence to accepted SHA, archive scan.
- Verify owned container full ID and label/name before removal, only that ID; preserve other databases/containers. No worktree or branch deletion. Remove only this task-owned scratch/cache/baseline after evidence durable, keep repository and branch.
- Record cleanup facts and finalcommit; preserve no push/merge/deploy. Final summary includes six Rulings in order and their costs.
