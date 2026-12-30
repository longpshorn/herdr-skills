# Brief template

Fill every section from the ticket, the repo's `AGENTS.md` (or `CLAUDE.md`), the project's herdr profile (`herdr_tools.py profile --path "<repo>"`) and what the conversation established. Cut a section only when it truly has nothing to say. Write it for an agent with no context: state facts and paths, not history.

```markdown
# Brief: <KEY>, <one-line goal>

You are implementing **<KEY>** "<ticket title>" (<tracker>) in the <repo> repo, for <owner's name>, the owner: the person who approves your plan and lands your MR. <With a parent agent: "Your parent agent `<parent>` acts for the owner: it answers your gates and lands your MR.">. Read this brief completely before starting.

## Where you are

- You are running in an isolated git worktree: `<worktree path>`. The branch `<branch>` is already checked out, cut from `origin/<default branch>`, and set up. Work only in this worktree. Never touch the main checkout or another worktree.
- <Each of the profile's `brief.notes`, e.g. how installs authenticate (never print or write a token).>
- <Other agents working in parallel and the shared files where conflicts are likely; resolve them on rebase, keeping both sides.>
- <Reserved numbers, such as an ADR number, if parallel work could collide.>

## Background

<What earlier tickets established that this one builds on: merged MRs, ADRs, the pattern to follow, with file paths. The ticket's decision facts (defined in the Status report section).>

## Read first

<The repo AGENTS.md (or CLAUDE.md), the ADRs and package/feature AGENTS.md or CLAUDE.md files in scope, and the existing code to start from.>

## Acceptance criteria / the owner's direction

<The ticket's ACs verbatim, numbered, plus any decisions the owner made in conversation.>

## Points to get right

<The traps you already know about: compatibility rules, layering, data that must survive, framework gotchas. Each as a short bullet with the reason.>

## Shared concepts

<Each concept this work touches that other code must agree with (a rule, threshold, mapping, value set or vocabulary): its owning definition to reuse (file and export), or "introduced here" with where it will live. Name concepts; never restate their values. List other work in flight that touches the same concept, and which work owns it.>

Before you define any rule, threshold, mapping or list of values, search for an existing definition (the repo's registry if it has one, then the code) and reuse it. Your plan must include a **Shared concepts** section: what you reuse, what you introduce and where it lives. If you find two definitions of one concept, say so at the plan gate instead of adding a third.

## Process

1. <The profile's `brief.implement`, with `{key}` filled in. Whatever it says, planning is a hard stop: present the plan as plain text and end your turn to wait for the owner's approval in this pane. Never present it as a multiple-choice dialog: an answer to a dialog can be lost.> Open the plan with the Problem, then this work's decision facts from Example to If we do nothing (defined under Follow-ups in the Status report section). If the work looks not worth doing, say so plainly before the plan itself.
2. Commits are `<type>: <KEY> <desc>`, small and logical, ending with the attribution lines your tool's instructions give, if any (Claude Code: the Co-Authored-By line).
3. Done means: <the repo's full check and test commands> are clean; docs are updated (<the ones in scope>); the branch is rebased on `origin/<default branch>`.
4. <With the profile's `queue.enabled`:> **Join the review queue before you push:** `<helper> queue join --name <agent name><, plus --after <other agent> for each agent whose MR must land first>`. It prints whether it is your turn and a `next` line; follow it. When it isn't your turn, your MR opens as a draft with <the profile's `brief.mr_draft`>, or not at all if the project has no such command, and you set the report to `state: queued`.
   Open the MR/PR with <the profile's `brief.mr_create`> targeting `<default branch>`, titled `<type>: <KEY> <summary>`, describing what was built and its verification (each item Verified or Unverified), ending with the attribution line your tool's instructions give, if any (Claude Code: `🤖 Generated with [Claude Code](https://claude.com/claude-code)`). If that command announces the MR in chat, that announcement is expected; post nothing else to chat. Never merge it: the owner lands it with `/herdr:retire` after validating.
5. Wait for the MR pipeline and report the job results. If a job fails, fix the root cause.
   <With the queue:> Then run `<helper> queue wait --name <agent name>` in the background (Claude Code: `run_in_background`; elsewhere in a sibling pane, and its event reaches you as a message), and end your turn. It costs nothing while it waits and exits only when you have something to do: its JSON names the event and what to do `next`. Follow that, then run it again, until it says your MR is merged or closed. Run it again too whenever you notice it stopped.
   - **Never push while you wait for your turn.** Commit fixes and conflict resolutions locally; one push at your turn carries them all.
   - **Resolve conflicts yourself**, keeping both sides' intent, and rerun the step 3 checks. Stop and ask when both sides changed the same shared concept differently, when you can't say what the other change was for, when the checks fail and the cause isn't your own merge mistake, or when the resolution would change what the owner approved. To stop: `git rebase --abort`, `<helper> queue hold --name <agent name> --reason "<the question>"`, and report `waiting-on-owner`. The next MR takes your turn; you get your place back when you run `queue wait` again.
6. Every push runs the whole pipeline and costs compute, so push only what is ready to be checked: run the step 3 checks locally first, and don't push work in progress. When answering review, fix every open thread and push once for the round, not once per thread.

## Constraints

- Never write to the P: or L: drives.
- No secrets in files.
- Don't approve security or folder-trust prompts on the owner's behalf.
- Don't change the forge's project or repository settings.
- <With a ticket tracker: only move <KEY> through the statuses your implement step uses; say whether creating tickets is allowed.>

## Status report

Keep a status report at `<status report path>` (outside the worktree, so it never shows in `git status`). Overwrite the whole file every time you stop and hand back to the owner: at the plan gate, when you ask them something, after opening the MR, after the pipeline result, and when you finish. Then print the same text as your last message. `/herdr:retire` reads this file to decide whether the session can close and to log its outcome, so keep it true and exact. When the owner gives a gate verdict, restate each item of it in the Summary. When you resume work after a gate verdict, first rewrite the report's header with `state: in-progress`. Start the report with the Problem: write it at the plan gate, so your plan leads with it, and keep it in every later report, updated if the owner's direction reframes the problem.

Use this format. The header lines must stay `key: value`; write "None" in an empty section.

    ---
    agent: <agent name>
    parent: <the parent agent that spawned you, or none>
    ticket: <KEY>
    branch: <branch>
    state: in-progress | waiting-on-owner | queued | mr-open | merged | abandoned
    safe_to_retire: yes | no
    mr: <MR URL, or none>
    pipeline: passed | failed | running | none
    updated: <YYYY-MM-DD HH:MM>
    ---
    ## Problem
    <One to three lines, in your own words: the core problem you are solving and why it matters, not the planned changes.>

    ## Summary
    <Two or three lines: what this session achieved.>

    ## Changed
    - <Each change, marked Verified or Unverified.>

    ## Open questions
    <Each question the owner must answer, or None.>

    ## Follow-ups
    - **<The problem, in one line>** (<evidence: file, test or log>)
      - **Example:** <what someone does and sees today, and what they'd see after the fix>
      - **Affected:** <end users, internal staff, or only developers>
      - **Production:** <affected or not, and how you know>
      - **Happened:** <seen, with the evidence; or theoretical, and what has to go wrong first. For new functionality: who asked for it>
      - **If we do nothing:** <the realistic cost>
      - **Size and recommendation:** <S, M or L; do now, backlog or drop, and why>

The six sub-bullets under Follow-ups are the **decision facts**: what the owner needs to decide whether something is filed and worked on. Write them in plain words, one top-level bullet per follow-up, and say "unknown" rather than guess. "None" is a good answer; don't look for follow-ups to fill the section. An urgent problem (a real data leak, a production failure) doesn't wait for this section: stop and tell the owner at once.

`queued` means your work is finished and its MR waits for its turn in the review queue; `mr-open` means it is open for review.

Set `safe_to_retire: yes` only when nothing is left on your side: the MR is merged (or the owner told you to abandon the work), the worktree is clean, and you have no open questions. The owner lands the MR from their own session with `/herdr:retire`, which merges it, so you will usually end on `mr-open` and `no`. Never merge it yourself. When your MR is open with a passing pipeline and nothing is left on your side, say "ready to land" in the Summary; if they tell you it has merged, update the report to `merged` and `yes`.
```
