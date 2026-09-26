# Task5 controller engineering decision

Ruling: permit a minimal Task5 file-scope extension into nodes/loop_node.py's existing _audited_step so deadline checks precede successful loop audit completion, contingent on a reproducing regression — required by approved TC-P4-03 true failure audit, since an outer compiler wrapper runs after the inner success write — cost if wrong: an extra deadline dependency in the loop audit template; preserve cursor/budget/public signatures and prove serial/parallel/P3 audit regressions on final source. No new user-facing behavior or frozen contract changes.
