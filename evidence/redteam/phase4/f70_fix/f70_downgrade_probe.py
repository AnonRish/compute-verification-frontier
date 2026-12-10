import json, sys, tempfile
from dataclasses import asdict
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from closure import cli
for label, val in (("missing", "DROP"), ("null", None), ("raised", 0.2)):
    d = Path(tempfile.mkdtemp())
    cfg = asdict(cli._cfg("smoke", 1, "test"))
    if val == "DROP": cfg.pop("busy_idle_floor", None)
    else: cfg["busy_idle_floor"] = val
    (d / "prereg.json").write_text(json.dumps({"cfg": cfg}))
    try:
        c = cli._load_cfg(d); print(label, "LOADED busy_idle_floor =", c.busy_idle_floor)
    except SystemExit as e:
        print(label, "REFUSED:", e)