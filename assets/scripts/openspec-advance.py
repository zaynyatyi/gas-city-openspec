#!/usr/bin/env python3
"""Advance OpenSpec section chains. Run by the `openspec-advance` order.

Per rig, at most one section bead runs at a time. The next section is slung to
<rig>/claude (fresh session, mol-do-work) only after the previous section's
bead closed with gc.work_outcome shipped/no-op. A section that closed any other
way halts its chain and mails `human` once. When every section of a change has
shipped, the change's epic is closed and `human` is mailed.

Idempotent and safe to run any time.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from openspec_lib import (CHANGE_LABEL, DONE_OUTCOMES, GC, SECTION_LABEL, WORKER,  # noqa: E402
                          list_beads, mail_human, meta, rig_path, rigs, run, set_meta, show)


def checkout_branch(rig, bead):
    """Put the rig's working tree on the change's branch, creating it from the base branch.

    Safe because no other section is running in this rig. Refuses (and mails human
    once) if tracked files are dirty, so no one's uncommitted work is carried over.
    """
    branch = meta(bead, "openspec.branch")
    if not branch:
        return True  # chain queued before per-change branches existed
    path = rig_path(rig)
    if run(["git", "-C", path, "branch", "--show-current"]).strip() == branch:
        return True
    dirty = run(["git", "-C", path, "status", "--porcelain", "--untracked-files=no"]).strip()
    if dirty:
        if meta(bead, "openspec.dirty_notified") != "true":
            mail_human(f"OpenSpec {meta(bead, 'openspec.change')}: waiting for a clean tree in {rig}",
                       f"{bead['id']} needs {path} switched to branch {branch}, but tracked files have "
                       f"uncommitted changes:\n\n{dirty}\n\nCommit or stash them; the section is "
                       f"dispatched automatically on the next run.")
            set_meta(rig, bead["id"], openspec__dirty_notified="true")
        return False
    exists = run(["git", "-C", path, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
                 check=False).strip()
    if exists:
        run(["git", "-C", path, "checkout", "-q", branch])
    else:
        run(["git", "-C", path, "checkout", "-q", "-b", branch, meta(bead, "openspec.base", "main")])
    print(f"{rig}: checked out {branch}")
    return True


def advance_rig(rig):
    beads = list_beads(rig, SECTION_LABEL)
    by_id = {b["id"]: b for b in beads}

    if any(meta(b, "openspec.dispatched") == "true" and b["status"] != "closed" for b in beads):
        return  # a section is running in this rig's working tree; wait for it

    pending = [b for b in beads if b["status"] == "open" and meta(b, "openspec.dispatched") != "true"]
    pending.sort(key=lambda b: (b.get("created_at", ""), int(meta(b, "openspec.section", "0") or 0)))
    for b in pending:
        prev_id = meta(b, "openspec.prev")
        if prev_id:
            prev = by_id.get(prev_id) or show(rig, prev_id)
            if prev.get("status") != "closed":
                continue
            outcome = meta(prev, "gc.work_outcome")
            if outcome not in DONE_OUTCOMES:
                if meta(b, "openspec.halt_notified") != "true":
                    change = meta(b, "openspec.change")
                    mail_human(
                        f"OpenSpec {change}: chain halted before §{meta(b, 'openspec.section')}",
                        f"{prev_id} ({prev.get('title')}) closed with gc.work_outcome="
                        f"'{outcome or 'unset'}', so {b['id']} was not dispatched.\n\n"
                        f"Check your mail and openspec/changes/{change}/notes.md for the open question. "
                        f"To resume: answer it, then either reopen {prev_id} "
                        f"(gc bd update {prev_id} --status open --set-metadata openspec.dispatched=false) "
                        f"or, if it is actually done, mark it shipped "
                        f"(gc bd update {prev_id} --set-metadata gc.work_outcome=shipped).")
                    set_meta(rig, b["id"], openspec__halt_notified="true")
                continue
        if not checkout_branch(rig, b):
            return
        run([GC, "sling", f"{rig}/{WORKER}", b["id"]])
        set_meta(rig, b["id"], openspec__dispatched="true")
        print(f"{rig}: dispatched {b['id']} ({b.get('title')})")
        return  # one running section per rig


def close_finished_epics(rig):
    sections = list_beads(rig, SECTION_LABEL)
    for epic in list_beads(rig, CHANGE_LABEL, status="open,in_progress"):
        if epic.get("issue_type") != "epic":
            continue
        kids = [b for b in sections if meta(b, "openspec.epic") == epic["id"]]
        if kids and all(b["status"] == "closed" and meta(b, "gc.work_outcome") in DONE_OUTCOMES for b in kids):
            if show(rig, epic["id"]).get("status") == "closed":
                continue  # closed by a concurrent run since the listing
            change = meta(epic, "openspec.change")
            run([GC, "bd", "--rig", rig, "close", epic["id"], "--reason", "all sections shipped"], check=False)
            set_meta(rig, epic["id"], gc__work_outcome="shipped")
            mail_human(f"OpenSpec {change}: all {len(kids)} sections shipped",
                       f"Every section of {change} in rig {rig} is committed ({epic['id']}). "
                       f"Review branch {meta(epic, 'openspec.branch') or '(current)'}, archive the change "
                       f"with openspec-archive-change, then merge the branch.")
            print(f"{rig}: closed epic {epic['id']} ({change})")


def main():
    for r in rigs():
        if r.get("suspended"):
            continue
        try:
            advance_rig(r["name"])
            close_finished_epics(r["name"])
        except Exception as e:  # keep other rigs going
            print(f"{r['name']}: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
