# What the functions without a test of their own do (31 December 2026)

The Phase 19 audit listed rows of the two coverage pages that cite a function while the tests in the row cover something else
([`AUDIT_REPORT.md`](../AUDIT_REPORT.md), P19.3). The auditor may not read code, so it left them `Unverified`. **The builder read them instead. This is not
an independent check.** What can be run is in [`script_rows_check.py`](script_rows_check.py), with its output in
[`script_rows.run1.log`](script_rows.run1.log): toy inputs, one CPU, at `d8a9dc4`.
Since Phase 20 `packages/pilot/tests/test_script_rows.py` runs the same checks with the suites. Lines are of that commit; the folders are under `packages/pilot/`.

| Rows | Function | Does it do what the row says? |
|---|---|---|
| VP-IO.4, VP-3.6 | `src/closure/claims.py:32` `rogue_work_bound` | **Yes, it is a bound**, if each packet is drawn independently with probability c: hidden work of that size escapes with probability at most 1%. The audit thought it had no test. It has: `tests/test_claims.py:11`, in the test that VP-IO.4 cites. VP-3.6 now cites it too |
| GI-OP.2, VP-2.12 | `src/closure/traffic.py:227` `token_choice_ceiling_bits` | **Yes.** It equals the exact optimum in 300 random cases with one position. It covers only the tokens listed in `costs`, and only a sender that stays within the average cost |
| GI-T4, GI-OP.3, Canary P088 | `external/ai-2040-verification/proof_of_learning.py:106` `verify_segment` | **Yes, on the same machine.** It replays the steps and compares the SHA-256 of the weights, so any difference in rounding fails an honest prover. It takes the starting weights as already checked. The script's own demonstration does not run here: `shakespeare.txt` is not in the archive, and its Makefile downloads it |
| VP-2.12 | `external/ai-2040-verification/workload_approval.py:58` `check_against_policy` | **Less than the row said.** It compares declared names with a blacklist and a list of required names. A name on neither list is accepted, and so is a blacklisted name in other letters. Whether the workload uses the operations it declares is not looked at |
| VP-2.12 | the same file, `:102` `compile_and_certify_v2` | **No longer described by the row, and weak:** it compiles a C program that prints the declared list. The digest is of that program, not of the workload. `closure.approval.approved_machine_code` compiles the operations |
| GI-OP.4 | `external/ai-2040-verification/trust_root_composition.py:32` `attempt_forge_approval` | **Yes.** With one shared key the forged approval is accepted, with separate keys it is refused |
| GI-WS-05 | `external/ai-2040-verification/reduction_order.py:47` `fixed_tree_sum` | **Yes, for the same values in the same order.** Shuffled input gives other bits. The script's "12 contexts" are 12 calls with the same input |
| GI-WS-08 | `external/ai-2040-verification/difr.py:30` `verify` | **Yes.** It replays seeded Gumbel-max sampling: 0 for honest tokens, above 1 for a wrong seed or random tokens. It returns a score and sets no threshold |
| VP-3.8, HP-3.3.4e | `external/ai-2040-verification/undeclared_compute.py:44` `covert_facility_mw` | **Not an estimate of a facility:** GPUs times watts times the cooling overhead. It finds nothing. The row of HP-3.3.4e says so now |
| GI-T3 | `external/compute-ledger/src/compute_ledger/reconcile.py:86` `Posterior` | **Yes, and tested** in its own repository: `tests/test_distributions_reconcile.py:186`. The row now cites that test |

**A second reader (31 December 2026).** In Phase 20 an agent that knew nothing of this work read the same functions at `53d7609`
([its message, unedited](../phase20_runs/SECOND_READER.md)). It agrees on most of them. Where it differs:

| Rows | Second reader | Outcome |
|---|---|---|
| VP-IO.4 | The row promises a recomputation of sampled packets. Both functions it cited only compute the odds if somebody does one | **Right, and missed above**, where only the formula was judged. The recomputation is `closure.gateway.Recomputer`, on a toy model. The row cites it now, with its test and a note |
| VP-3.8 | The row's note didn't mention `covert_facility_mw`, which only converts units | Both readings say so. Above, only the row of HP-3.3.4e was corrected; VP-3.8 is now too |
| GI-OP.4 | "Audit" is generous: the function tests one signature against one registry, and the script's main part shows the collapse | Agreed: it demonstrates key reuse and does not search for it. The row now says "a demonstration". The docstring's remark on `weight_transport.py` is out of date in the vendored copy and stays |
| VP-0.3, GI-T3 | `Posterior` is computed on a grid of 40,001 points, so "exact" is loose. It agrees with the closed form to five digits | The row of VP-0.3 now says "numerical" |
| GI-T4, GI-OP.3 | A wrong starting model with a matching end passes, because the start is trusted | As above ("takes the starting weights as already checked") |
| VP-2.12 | `check_against_policy` reads only `allowed_ops`; a blacklisted name under `collective_ops` passes | New, and not in the table above. The row calls it a check of declared names, which stays true |

The other files here: [`approved_ops.run1.log`](approved_ops.run1.log) (row VP-2.12, code of `8bf42a0`; the header gives the SHA-256 of both files),
[`new_tests.run1.log`](new_tests.run1.log) (the tests that Phase 19 added, by name, at `d8a9dc4`; the one that shows the old script is no ceiling is
`test_the_old_script_is_not_a_ceiling`) and [`ci_d8a9dc4.log`](ci_d8a9dc4.log) (GitHub's totals at `d8a9dc4`, with the arena's 139 tests).
