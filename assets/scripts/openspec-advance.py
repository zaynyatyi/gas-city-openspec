#!/usr/bin/env python3
"""Advance OpenSpec section chains. Run by the `openspec-advance` order.

Per rig, at most one section bead runs at a time. Each section has a code bead
(implements on sub-branch openspec/<change>--s<N>) followed by a review bead
(reviews, fixes and squash-merges the sub-branch into openspec/<change>). The
next bead is slung to <rig>/claude (fresh session, mol-do-work) only after the
previous one closed with gc.work_outcome shipped/no-op, and, after a review, only
once the feature branch matches the sub-branch. Anything else halts the chain and
mails `human` once. When every bead of a change has shipped, the change's epic is
closed and `human` is mailed.

Idempotent and safe to run any time.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from openspec_lib import (CHANGE_LABEL, DONE_OUTCOMES, GC, SECTION_LABEL, WORKER,  # noqa: E402
                          list_beads, mail_human, meta, rig_path, rigs, run, set_meta, show)


def branch_exists(path, branch):
    return bool(run(["git", "-C", path, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
                    check=False).strip())


def unmerged_review(rig, bead):
    """Why a shipped review bead's sub-branch is not landed on the feature branch, or None."""
    if meta(bead, "openspec.role") != "review":
        return None
    sub, feature = meta(bead, "openspec.branch"), meta(bead, "openspec.feature_branch")
    path = rig_path(rig)
    if not branch_exists(path, feature):
        return f"feature branch {feature} does not exist"
    if subprocess.run(["git", "-C", path, "diff", "--quiet", feature, sub], capture_output=True).returncode:
        return f"{feature} does not match {sub}; the squash merge is missing or incomplete"
    return None


def checkout_branch(rig, bead):
    """Put the rig's working tree on the bead's branch, creating it if needed.

    A section's sub-branch is created from the change's feature branch, which is
    itself created from the base branch on first use.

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
    if branch_exists(path, branch):
        run(["git", "-C", path, "checkout", "-q", branch])
    else:
        start = meta(bead, "openspec.base", "main")
        feature = meta(bead, "openspec.feature_branch")
        if feature and feature != branch:
            if not branch_exists(path, feature):
                run(["git", "-C", path, "branch", feature, start])
            start = feature
        run(["git", "-C", path, "checkout", "-q", "-b", branch, start])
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
            problem = (f"closed with gc.work_outcome='{outcome or 'unset'}'" if outcome not in DONE_OUTCOMES
                       else unmerged_review(rig, prev))
            if problem:
                if meta(b, "openspec.halt_notified") != "true":
                    change = meta(b, "openspec.change")
                    mail_human(
                        f"OpenSpec {change}: chain halted before §{meta(b, 'openspec.section')} "
                        f"{meta(b, 'openspec.role', 'code')}",
                        f"{prev_id} ({prev.get('title')}) {problem}, so {b['id']} was not dispatched.\n\n"
                        f"Check your mail and openspec/changes/{change}/notes.md for the open question. "
                        f"To resume: answer it, then either reopen {prev_id} "
                        f"(gc bd update {prev_id} --status open --set-metadata openspec.dispatched=false) "
                        f"or, if it is actually done, mark it shipped "
                        f"(gc bd update {prev_id} --set-metadata gc.work_outcome=shipped). "
                        f"If the squash merge is what is missing, merge it yourself; the chain then "
                        f"resumes on its own.")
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
            # Only the chain's last bead can still match the feature branch; earlier
            # reviews were checked when the bead after them was dispatched.
            prevs = {meta(b, "openspec.prev") for b in kids}
            problems = [f"{b['id']}: {p}" for b in kids if b["id"] not in prevs
                        for p in [unmerged_review(rig, b)] if p]
            if problems:
                if meta(epic, "openspec.halt_notified") != "true":
                    mail_human(f"OpenSpec {change}: last review shipped but not merged",
                               "\n".join(problems) + "\n\nSquash-merge it yourself; the epic then "
                               "closes on its own.")
                    set_meta(rig, epic["id"], openspec__halt_notified="true")
                continue
            run([GC, "bd", "--rig", rig, "close", epic["id"], "--reason", "all sections shipped"], check=False)
            set_meta(rig, epic["id"], gc__work_outcome="shipped")
            mail_human(f"OpenSpec {change}: all {len({meta(b, 'openspec.section') for b in kids})} sections shipped",
                       f"Every section of {change} in rig {rig} is reviewed and squash-merged ({epic['id']}). "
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
