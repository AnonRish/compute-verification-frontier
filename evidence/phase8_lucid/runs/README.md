Run folders of scripts/run_lucid_studio.sh and scripts/run_lucid_lab.sh. None yet: neither kit has run.

Each script runs packages/contracts/cvf_contracts/redact.py on its run folder before it makes the checksums. That takes
out the paths, host name and user name of the rented machine, and the GPU's serial number and IDs. Do not edit a run
folder afterwards, or MANIFEST.sha256 stops matching. Before committing one, check that the redact step in steps.jsonl
has exit 0, and run .github/scripts/leak_scan.py --files on its files.

A run that is cut off has had neither step. Run redact.py on its folder by hand, on the GPU node, before sharing it.
