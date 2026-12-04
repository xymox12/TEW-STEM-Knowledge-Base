"""P0 self-checks. No game writes: temp directories and injected values."""
import json
import sys
import tempfile
from pathlib import Path

from .core import paths
from .apply import scripts as runner
from .core import hashes, ledger, preflight, pristine


class Failure(AssertionError):
    pass


def _check(cond, message):
    if not cond:
        raise Failure(message)


def test_hashes(tmp):
    path = Path(tmp) / "sample.bin"
    payload = b"sebastian" * 1000
    path.write_bytes(payload)
    _check(hashes.sha256_file(path) == hashes.sha256_bytes(payload),
           "file and bytes hashing disagree")
    _check(hashes.size_of(path) == len(payload), "size mismatch")


def test_ledger(tmp):
    path = Path(tmp) / "state.json"
    state = ledger.empty()
    ledger.set_element(state, "hair", route="payload", state="built")
    ledger.add_history(state, "build", "ok", ["x", "install"])
    ledger.save(state, path)
    loaded = ledger.load(path)
    _check(loaded["elements"]["hair"]["state"] == "built",
           "element did not round-trip")
    _check(len(loaded["history"]) == 1, "history did not round-trip")
    _check(loaded["updated"], "timestamp missing")

    bad = json.loads(json.dumps(loaded))
    bad["schema"] = 99
    try:
        ledger.save(bad, Path(tmp) / "bad.json")
    except ledger.LedgerError:
        pass
    else:
        raise Failure("unknown schema was accepted")


def test_pristine(tmp):
    rows = [{"package": "a", "real_sha256": "aa"},
            {"package": "b", "real_sha256": "bb"}]
    path = Path(tmp) / "pkg.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    p = pristine.load(path, atlas_sha="cc")
    _check(p.packages == {"a": "aa", "b": "bb"}, "package map wrong")
    _check(pristine.classify("aa", "aa") == pristine.PRISTINE, "pristine")
    _check(pristine.classify("zz", "aa", ["zz"]) == pristine.OURS, "ours")
    _check(pristine.classify("zz", "aa", ["yy"]) == pristine.FOREIGN,
           "foreign")
    _check(pristine.classify(None, "aa") == pristine.ABSENT, "absent")


def test_preflight():
    good = paths.EXPECTED_EXE_SHA256

    clean = preflight.check_apply(peak_bytes=0, free=1 << 40, running=False,
                                  exe_sha_observed=good)
    _check(clean.ok, "clean preflight failed: %s" % clean.errors)

    running = preflight.check_apply(peak_bytes=0, free=1 << 40, running=True,
                                    exe_sha_observed=good)
    _check(not running.ok, "running game was accepted")

    short = preflight.check_apply(peak_bytes=1 << 40, free=1 << 30,
                                  running=False, exe_sha_observed=good)
    _check(not short.ok and "free space" in short.errors[-1],
           "disk shortage was accepted")

    wrong = preflight.check_apply(peak_bytes=0, free=1 << 40, running=False,
                                  exe_sha_observed="deadbeef")
    _check(not wrong.ok and "EvilWithin.exe build" in wrong.errors[-1],
           "wrong exe build was accepted")

    _check(not preflight.game_running(
        tasklist_output="INFO: No tasks are running which match the criteria"),
        "empty tasklist parsed as running")
    _check(preflight.game_running(
        tasklist_output="EvilWithin.exe          1234 Console  1  1,000 K"),
        "running tasklist parsed as idle")


def test_read_only():
    def runner_must_not_run(argv, **kwargs):
        raise AssertionError("runner was called: %r" % (argv,))

    try:
        runner.run(["x", "install"], read_only=True,
                   runner=runner_must_not_run)
    except runner.ReadOnlyError:
        pass
    else:
        raise Failure("read-only accepted a mutating command")

    _check(runner.mutating(["y", "install"]), "install not mutating")
    _check(runner.mutating(["y", "uninstall"]), "uninstall not mutating")
    _check(not runner.mutating(["y", "install", "--dry-run"]),
           "dry-run flagged as mutating")
    _check(not runner.mutating(["y", "status"]), "status flagged as mutating")

    class Proc:
        returncode = 0
        stdout = "ok"
        stderr = ""

    result = runner.run(["y", "status"], read_only=True,
                        runner=lambda argv, **kw: Proc())
    _check(result.ok and result.stdout == "ok", "read-only run failed")


def test_headless():
    _check("tkinter" not in sys.modules, "a core module imported tkinter")
    for name in ("skinstudio", "skinstudio.core.ledger",
                 "skinstudio.core.preflight", "skinstudio.apply.scripts"):
        _check(name in sys.modules, "%s was not importable headless" % name)


def run_all(verbose=True):
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for func in (test_hashes, test_ledger, test_pristine):
            try:
                func(tmp)
                results.append((func.__name__, "ok", ""))
            except Exception as exc:                     # noqa: BLE001
                results.append((func.__name__, "FAIL", str(exc)))
        for func in (test_preflight, test_read_only, test_headless):
            try:
                func()
                results.append((func.__name__, "ok", ""))
            except Exception as exc:                     # noqa: BLE001
                results.append((func.__name__, "FAIL", str(exc)))
    failures = [r for r in results if r[1] != "ok"]
    if verbose:
        for name, status, detail in results:
            print("%-18s %-5s %s" % (name, status, detail))
        print("%d/%d passed" % (len(results) - len(failures), len(results)))
    return 0 if not failures else 1
