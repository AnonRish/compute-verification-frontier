Run folders of scripts/run_lucid_studio.sh and scripts/run_lucid_lab.sh. None yet: neither kit has run.

A run folder records the host name and the paths of the rented machine (run.txt, plan.txt, the logs). Pass every
text file through packages/contracts/cvf_contracts/redact.py, and run .github/scripts/leak_scan.py --files on it,
before committing it here.
