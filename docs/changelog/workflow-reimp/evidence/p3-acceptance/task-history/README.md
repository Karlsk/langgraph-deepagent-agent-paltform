# P3 task evidence archive

Historical task evidence through final source `963faa4`, including all RED/GREEN reports, independent reviews, two user-authorized final snapshot-fix rounds and the formal-acceptance signature repair. Final current-snapshot verification lives one directory above. Failed logs retain failure results and are not passing acceptance evidence. Review diff packages can be reconstructed from the commit ranges in progress.md and are omitted.

Manifest hashes describe archived readable files. Credentials are redacted; test-env.sh is intentionally absent. Logs normalized for trailing whitespace have exact redacted original bytes beside them as .raw.gz and a record in ../archive-packaging.json. Helpers use .py.txt to distinguish evidence tooling from product source; copy to a temporary .py path to reproduce. Command metadata retains actual executed names/HEAD; source changes before local commits are distinguished by task reports and their reviewed committed diff.

Environment recipe and resource cleanup are recorded in ../README.md. The authoritative seven engineering rulings and user-approved final-wave exception remain in progress.md. P8/live-platform exclusions and M2 are explicit; no scratch-only evidence is required to assess acceptance.
