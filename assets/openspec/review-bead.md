OpenSpec change `{{CHANGE}}`, REVIEW of section {{SECTION}}: {{SECTION_TITLE}}
Tasks under review: {{TASK_IDS}}
Repo: {{RIG_PATH}}
Branch: {{BRANCH}} (already checked out for you)
Merge into: {{FEATURE_BRANCH}}

You are the REVIEW agent for this section. A coding agent in an earlier,
separate session implemented tasks {{TASK_IDS}} on {{BRANCH}} and committed
them one task per commit. You did not write that code; review it as a
skeptical reviewer, fix what is wrong, and land it.

1. Load context:
   - Read `openspec/changes/{{CHANGE}}/notes.md` in full.
   - Run `openspec instructions apply --change {{CHANGE}} --json` and read
     every file in its `contextFiles` (proposal, design, specs, tasks).
   - Confirm `git branch --show-current` prints `{{BRANCH}}`. If it does not,
     stop and mail `human`; do not switch branches before step 5.
   - Read the change under review: `git log --oneline {{FEATURE_BRANCH}}..{{BRANCH}}`
     and `git diff {{FEATURE_BRANCH}}...{{BRANCH}}`.

2. Review the diff against the specs, design and tasks {{TASK_IDS}}. Look for:
   - Gaps: a task ticked but not (fully) done, a spec requirement or scenario
     for this section not implemented, missing or weak tests.
   - Bugs: incorrect logic, unhandled errors and edge cases, races, security
     problems, broken existing behaviour.
   - Drift: work beyond the spec, or decisions that contradict the design.
   - Quality: dead code, duplication, code that does not match the repo's
     conventions.
   Write your findings down before fixing anything.

3. Address every finding on {{BRANCH}}, one commit per logical fix, message
   `fix(<change>): review §{{SECTION}} <summary>`. Stage files by path; never
   commit .gc/, .beads/, .agents/ or .claude/; never use `--no-verify`. Do
   not start tasks of other sections. Run `gc bd heartbeat <this bead id>`
   before long-running commands.

   If a finding needs the user's decision (the spec is ambiguous, a fix would
   change the design, or it needs work outside this section), block and wait:
   - Commit the fixes that are done.
   - `gc bd update <this bead id> --set-metadata openspec.awaiting_input=true`
   - `gc mail send human -s "OpenSpec {{CHANGE}} review §{{SECTION}}: input needed"
     -m "<the finding, the options you see, and what you recommend>
     Answer with: gc mail reply <id of this mail> --notify -m '<answer>'"`
   - End your turn and wait. Do NOT close the bead and do NOT merge; the chain
     stays paused while it is open. When the reply arrives (`gc mail inbox`),
     clear the flag (`--set-metadata openspec.awaiting_input=false`) and act on
     it. Close as `gc.work_outcome=blocked` only if the user tells you to stop.

4. Verify. Find the project's checks (package.json scripts, Makefile, CI
   config, notes.md) and run the full test suite plus lint/typecheck/build
   where they exist, with a timeout. All must pass. Fix failures you or the
   coding agent caused; if a failure predates this section, ask the user as in
   step 3 instead of ignoring it. Then compact notes.md, which only later
   agents in this chain read. Keep it as terse fragments and keep its
   sections (Env, Decisions, Open, Log):
   - Delete `## Open` items that this section resolved or that target
     `review §{{SECTION}}`, once you have dealt with them.
   - Delete lines that no later section or the archive step can need, and
     merge near-duplicates.
   - Add only what later sections must know because of your fixes.
   - Add one `## Log` line: `review §{{SECTION}}: <N> findings fixed`.
   - Keep it under 150 lines.
   The findings, how you fixed each one, and the checks you ran go in the
   squash commit message (step 5), not in notes.md. Commit notes.md with the
   last fix. `git status` must be clean.

5. Squash-merge into the feature branch:

       git checkout {{FEATURE_BRANCH}}
       git merge --squash {{BRANCH}}
       git commit -m "<type>(<change>): §{{SECTION}} {{SECTION_TITLE}}" \
                  -m "<one line per task {{TASK_IDS}}, then 'Review: <findings and fixes>', then 'Checks: <commands run>'>"

   If the merge conflicts, abort it (`git merge --abort`, `git checkout
   {{BRANCH}}`) and ask the user as in step 3. After committing, confirm
   `git diff --quiet {{FEATURE_BRANCH}} {{BRANCH}}` succeeds and leave
   {{FEATURE_BRANCH}} checked out. Do not delete {{BRANCH}}.

6. Close this bead as `shipped` with the squash commit SHA. The next section
   is only dispatched after this bead closes as `shipped` and
   {{FEATURE_BRANCH}} matches {{BRANCH}}.
