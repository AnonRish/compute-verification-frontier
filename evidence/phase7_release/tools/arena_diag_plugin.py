"""Scratch pytest plugin: when the honest-answer capacity test runs, log every Verifier.check result that rejects."""
import sys

TARGET = "test_an_honest_answer_has_exactly_the_bytes_of_the_capacity_formula"
_current = {"name": None}


def pytest_collection_finish(session):
    for name, m in list(sys.modules.items()):
        ver = getattr(m, "Verifier", None)
        if name.endswith("protocol") and ver is not None and hasattr(ver, "check") and not getattr(ver.check, "_diag", False):
            orig = ver.check

            def wrap(self, *a, _orig=orig, **k):
                r = _orig(self, *a, **k)
                if _current["name"] == TARGET:
                    sys.stderr.write(f"[diag] accept={r.get('accept')} problems={r.get('problems')} "
                                     f"elapsed_s={r.get('elapsed_s')} deadline_s={r.get('deadline_s')}\n")
                return r

            wrap._diag = True
            ver.check = wrap


def pytest_runtest_setup(item):
    _current["name"] = item.name
