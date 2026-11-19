#!/usr/bin/env python3
"""Queue an OpenSpec change for implementation as a chain of section beads.

    openspec-dispatch.py <rig> <change> [--dry-run]

Creates one epic bead for the change and, per `## N.` section of tasks.md that
still has unchecked tasks, two child beads: a code bead and a review bead.
The change lives on feature branch openspec/<change>; each section is coded on
sub-branch openspec/<change>--s<N> in a fresh session, then reviewed, fixed and
squash-merged into the feature branch by a second fresh session.
openspec-advance.py (the `openspec-advance` order) dispatches each bead only
after the previous one closes as shipped, one bead per rig at a time. Also
installs the notes.md pre-commit hook in the rig.
"""
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from openspec_lib import (CHANGE_LABEL, GC, SECTION_LABEL, list_beads, meta,  # noqa: E402
                          rig_by_name, run)

CITY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATE = os.path.join(CITY, "assets", "openspec", "section-bead.md")
REVIEW_TEMPLATE = os.path.join(CITY, "assets", "openspec", "review-bead.md")
HOOK = os.path.join(CITY, "assets", "openspec", "pre-commit")
HOOK_MARKER = "gc-openspec pre-commit hook"


def parse_sections(tasks_md):
    sections, current = [], None
    for line in open(tasks_md, encoding="utf-8"):
        m = re.match(r"^##\s+(\d+)\.\s*(.+?)\s*$", line)
        if m:
            current = {"num": m.group(1), "title": m.group(2), "pending": [], "done": []}
            sections.append(current)
            continue
        m = re.match(r"^- \[( |x|X)\] (\d+\.\d+)\b", line)
        if m and current is not None:
            (current["done"] if m.group(1).lower() == "x" else current["pending"]).append(m.group(2))
    return sections


def install_hook(rig_path, dry_run):
    git_dir = run(["git", "-C", rig_path, "rev-parse", "--git-common-dir"]).strip()
    if not os.path.isabs(git_dir):
        git_dir = os.path.join(rig_path, git_dir)
    target = os.path.join(git_dir, "hooks", "pre-commit")
    if os.path.exists(target) and HOOK_MARKER not in open(target, encoding="utf-8", errors="ignore").read():
        print(f"WARNING: {target} exists and is not ours; notes.md enforcement NOT installed")
        return
    if dry_run:
        print(f"would install pre-commit hook at {target}")
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(HOOK, encoding="utf-8") as src, open(target, "w", encoding="utf-8") as dst:
        dst.write(src.read())
    os.chmod(target, 0o755)
    print(f"installed pre-commit hook at {target}")


def create_bead(rig, title, body, labels, metadata, parent=None, issue_type="task"):
    import json
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
        f.write(body)
        body_path = f.name
    args = [GC, "bd", "--rig", rig, "create", title, "--silent", "--type", issue_type,
            "--labels", labels, "--body-file", body_path, "--metadata", json.dumps(metadata)]
    if parent:
        args += ["--parent", parent]
    try:
        return run(args).strip().splitlines()[-1].strip()
    finally:
        os.unlink(body_path)


def main():
    argv = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry_run = "--dry-run" in sys.argv
    if len(argv) != 2:
        sys.exit(__doc__)
    rig_name, change = argv
    rig = rig_by_name(rig_name)
    rig_path = rig["path"]
    tasks_md = os.path.join(rig_path, "openspec", "changes", change, "tasks.md")
    if not os.path.isfile(tasks_md):
        sys.exit(f"no tasks.md for change '{change}' at {tasks_md}")

    for b in list_beads(rig_name, CHANGE_LABEL, status="open,in_progress"):
        if b.get("issue_type") == "epic" and meta(b, "openspec.change") == change:
            sys.exit(f"change '{change}' is already queued as {b['id']}; close it first to re-dispatch")

    branch = f"openspec/{change}"
    base = rig.get("default_branch") or "main"
    rel_tasks = f"openspec/changes/{change}/tasks.md"
    if subprocess.run(["git", "-C", rig_path, "cat-file", "-e", f"{base}:{rel_tasks}"],
                      capture_output=True).returncode != 0:
        sys.exit(f"{rel_tasks} is not committed on '{base}'. The change branch {branch} is created from "
                 f"'{base}', so commit the change's proposal/design/specs/tasks there first.")
    sections = [s for s in parse_sections(tasks_md) if s["pending"]]
    if not sections:
        sys.exit(f"change '{change}': every task in tasks.md is already ticked")

    dirty = run(["git", "-C", rig_path, "status", "--porcelain", "--untracked-files=no"]).strip()
    if dirty:
        print("WARNING: rig has uncommitted changes to tracked files; workers commit by path, but review them:")
        print(dirty)

    install_hook(rig_path, dry_run)
    template = open(TEMPLATE, encoding="utf-8").read()
    review_template = open(REVIEW_TEMPLATE, encoding="utf-8").read()

    print(f"change '{change}': {len(sections)} section(s) to implement on branch {branch}")
    for s in sections:
        print(f"  §{s['num']} {s['title']}: {', '.join(s['pending'])} (code + review on {branch}--s{s['num']})")
    if dry_run:
        return

    epic = create_bead(
        rig_name, f"OpenSpec: {change}",
        f"Implement OpenSpec change `{change}` in {rig_path}, one section per session.\n"
        f"Sections are child beads labelled `{SECTION_LABEL}`; the `openspec-advance` order runs them in order.\n",
        CHANGE_LABEL, {"openspec.change": change, "openspec.branch": branch}, issue_type="epic")
    prev = ""
    for s in sections:
        sub = f"{branch}--s{s['num']}"
        for role, tmpl, title in (("code", template, f"{change} §{s['num']}: {s['title']}"),
                                  ("review", review_template, f"{change} §{s['num']} review: {s['title']}")):
            body = (tmpl.replace("{{CHANGE}}", change).replace("{{SECTION}}", s["num"])
                    .replace("{{SECTION_TITLE}}", s["title"]).replace("{{TASK_IDS}}", ", ".join(s["pending"]))
                    .replace("{{RIG_PATH}}", rig_path).replace("{{BRANCH}}", sub)
                    .replace("{{FEATURE_BRANCH}}", branch))
            bead = create_bead(
                rig_name, title, body, SECTION_LABEL,
                {"openspec.change": change, "openspec.section": s["num"], "openspec.epic": epic,
                 "openspec.prev": prev, "openspec.role": role, "openspec.branch": sub,
                 "openspec.feature_branch": branch, "openspec.base": base},
                parent=epic)
            print(f"  created {bead} for §{s['num']} {role}")
            prev = bead
    print(f"queued as epic {epic}; dispatching the first section")
    run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "openspec-advance.py")],
        check=False)


if __name__ == "__main__":
    main()
