"""The studio ledger: what we built, what we applied, where the backups are.

Advisory only. Disk hashes win; the ledger explains intent. It never replaces
the scripts' own manifests, and it never records a backup the scripts did not
create.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import paths


class LedgerError(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def empty(game_root=None):
    return {
        "tool": paths.TOOL_NAME,
        "schema": paths.SCHEMA,
        "tool_version": None,
        "game_root": str(game_root or paths.GAME),
        "exe_sha256": None,
        "updated": None,
        "elements": {},
        "history": [],
    }


def _check_schema(ledger):
    schema = ledger.get("schema")
    if schema != paths.SCHEMA:
        raise LedgerError(
            "ledger schema %r is not %r; this build cannot use it"
            % (schema, paths.SCHEMA))


def load(path=None):
    path = Path(path or paths.STATE)
    if not path.is_file():
        return empty()
    with open(path, encoding="utf-8") as f:
        ledger = json.load(f)
    _check_schema(ledger)
    ledger.setdefault("elements", {})
    ledger.setdefault("history", [])
    return ledger


def save(ledger, path=None):
    path = Path(path or paths.STATE)
    _check_schema(ledger)
    ledger["updated"] = now()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ledger, f, indent=1, sort_keys=True)
    os.replace(tmp, path)
    return path


def set_element(ledger, key, **fields):
    entry = ledger["elements"].setdefault(key, {})
    entry.update(fields)
    entry["when"] = now()
    return entry


def add_history(ledger, action, result, argv=None, element=None):
    ledger["history"].append({
        "when": now(),
        "action": action,
        "element": element,
        "result": result,
        "argv": list(argv or []),
    })
    # Keep the ledger small; the full log lives in the session report.
    ledger["history"] = ledger["history"][-200:]
    return ledger["history"][-1]
