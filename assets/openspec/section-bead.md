OpenSpec change `{{CHANGE}}`, section {{SECTION}}: {{SECTION_TITLE}}
Tasks in this bead: {{TASK_IDS}}
Repo: {{RIG_PATH}}
Branch: {{BRANCH}} (already checked out for you)

You are one link in a chain of fresh sessions that implement this change one
section at a time. You have no memory of earlier sections: the repo is the
memory. Earlier sections left their learnings in
`openspec/changes/{{CHANGE}}/notes.md`.

1. Load context before touching code:
   - Read `openspec/changes/{{CHANGE}}/notes.md` (if it exists) in full.
   - Run `openspec instructions apply --change {{CHANGE}} --json`, read every
     file in its `contextFiles`, and follow its `operationGuidance`. Use the
     `openspec-apply-change` skill's workflow.
   - Confirm `git branch --show-current` prints `{{BRANCH}}`. If it does not,
     stop and mail `human`; do not switch, create or merge branches yourself.
   - Check `git log --oneline -15` to see what earlier sections committed.

2. Implement ONLY the unchecked tasks of section {{SECTION}} ({{TASK_IDS}}), in
   order. Do not start tasks from any other section, even if they look easy.

3. After EACH task, before starting the next one:
   - Verify it as the task describes.
   - Tick its checkbox in tasks.md.
   - Append to `openspec/changes/{{CHANGE}}/notes.md` an entry headed
     `## <task-id> <short title>` with: gotchas hit, decisions made that the
     spec does not state, and anything a later section must know. Write
     `- nothing notable` if there is nothing. Keep it short and factual.
   - Make ONE commit with that task's changes plus tasks.md and notes.md.
     Message: `<type>(<change>): <task-id> <summary>` with a conventional
     type (feat, fix, chore, test, docs, build). Stage files by path. Never
     commit .gc/, .beads/, .agents/ or .claude/. Never use `--no-verify`:
     a pre-commit hook rejects task commits that do not include notes.md.

4. Run `gc bd heartbeat <this bead id>` before any command that may take
   several minutes, and run long builds/tests with a timeout.

5. Do not guess. If a task is unclear, contradicts the design or specs, or
   needs work beyond the spec: commit what is done, add the open question to
   notes.md, mail `human` with the question, and close this bead with
   `gc.work_outcome=blocked`. The next section is only dispatched after this
   one closes as `shipped`.

6. When every task of section {{SECTION}} is ticked and committed, close this
   bead as `shipped` with the last commit SHA.
