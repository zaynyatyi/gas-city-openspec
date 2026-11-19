"""Shared helpers for the OpenSpec section-chain scripts."""
import json
import subprocess
import sys

GC = "gc"
SECTION_LABEL = "openspec-section"
CHANGE_LABEL = "openspec-change"
WORKER = "claude"  # rig-scoped worker template: <rig>/claude
DONE_OUTCOMES = ("shipped", "no-op")


def run(args, check=True, stdin=None):
    p = subprocess.run(args, capture_output=True, text=True, input=stdin)
    if check and p.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed ({p.returncode}): {p.stderr.strip() or p.stdout.strip()}")
    return p.stdout


def gc_json(args):
    out = run([GC] + args)
    start = min([i for i in (out.find("["), out.find("{")) if i >= 0], default=-1)
    if start < 0:
        return None
    return json.loads(out[start:])


def one(data):
    if isinstance(data, list):
        return data[0] if data else {}
    return data or {}


def rigs():
    data = gc_json(["rig", "list", "--json"])
    return [r for r in data.get("rigs", []) if not r.get("hq")]


def rig_by_name(name):
    for r in rigs():
        if r["name"] == name:
            return r
    sys.exit(f"unknown rig: {name}")


def rig_path(name):
    return rig_by_name(name)["path"]


def list_beads(rig, label, status=None):
    args = ["bd", "--rig", rig, "list", "--json", "--limit", "0", "--label", label]
    args += ["--status", status] if status else ["--all"]
    return gc_json(args) or []


def show(rig, bead_id):
    return one(gc_json(["bd", "--rig", rig, "show", bead_id, "--json"]))


def meta(bead, key, default=""):
    value = (bead.get("metadata") or {}).get(key)
    if value is None or value == "":
        return default
    if isinstance(value, bool):  # bd decodes "true"/"false" metadata into booleans
        return "true" if value else "false"
    return str(value)


def set_meta(rig, bead_id, **kv):
    args = [GC, "bd", "--rig", rig, "update", bead_id]
    for k, v in kv.items():
        args += ["--set-metadata", f"{k.replace('__', '.')}={v}"]
    run(args)


def mail_human(subject, body):
    run([GC, "mail", "send", "human", "-s", subject, "-m", body], check=False)
