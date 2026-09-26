# P4 owned database handoff

Controller already fulfilled the container provision and initial migration part of Task 2. Do not create a second database or reuse another project's service.

- Read `database-resource.json` in this workspace for exact container identity/label/endpoint.
- Source `environment.sh` and `database-environment.sh` before test commands. Do not cat/print/archive the database environment file; it holds a random disposable password.
- Initial migration to `u7c3a9e4b2d1` completed with exit 0. See `database-initial-migration.log`.
- Before each destructive test setup or migration, verify endpoint/database/user against the fixture guard and live `current_database(), current_user`; verify Docker container identity/label when provisioning or cleanup. Never connect to project defaults.
- User allowed only isolated tests; no reset, migrations or cleanup on development/production services. 15432 and 15439 belong to other services.
- All mirrors use tmp_path/monkeypatch; never run baseline against repository config/user writes.
- Database network/socket access may require sandbox escalation; this exact temporary environment is approved in the implementation plan. Capture any denial faithfully and use normal tool escalation rather than silently targeting another endpoint.
- Parent owns final cleanup only after evidence archival; implementers must not remove the container.
- Integration baseline has not yet run; record its exact Task 1 reviewed source commit when running before Task 2 production changes.

## Failure-log handling learned during Task3

Use pytest `--tb=short` for PostgreSQL checks where practical: long library connection tracebacks can echo connection keyword arguments, including the disposable password, even when the command does not print credentials. Before archiving any report/log, mechanically scan for the configured password and URL-encoded variants, redact matches in archival copies, preserve line boundaries and record a redaction manifest. Never print matched content. The original Task3 denied-connection log was caught before commit, restricted to owner-only permissions and excluded from archived raw form; see Task3 archived manifest. This changes traceback verbosity only, not assertions, identity guards or test execution.
