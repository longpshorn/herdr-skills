# Design: keep waiting MRs current, and land them in order

Status: approved on 2026-12-25 and built. The decisions are at the end; where building it changed a detail, this page says what was built. "MR" means a GitLab merge request or a GitHub pull request.

Claims are marked **[doc]** (read in the linked page), **[ran]** (an experiment on macOS with git 2.56.1, and with Apple git 2.54 where noted), **[code]** (read in this repo) or **Unverified**.

## The problem

Each agent opens its MR and stops. Another agent's merge then moves `main`, and nothing tells the waiting agent, so a person has to notice, ask for a rebase and help with conflicts. If every agent instead rebased and pushed on every merge, K waiting MRs would cost about K²/2 pipelines, reset approvals, and ask reviewers to read diffs that will change again. The missing piece is an order: which MR is next, and a signal to its agent when that turn comes.

## The proposal in brief

- Agents on one repo share a **queue**, a small file under `~/.cache/herdr/queues/`. One MR at a time (configurable) is in review.
- Each waiting agent runs one background **watcher**, `herdr_tools.py queue wait`. It polls git without using tokens and exits, waking the agent, only when the agent has something to do.
- **Nothing is pushed while waiting.** At its turn the agent rebases, resolves conflicts, runs the checks, pushes once, waits for green, then requests review.
- No coordinator process: each watcher works out from the file and the forge whether it is next. After a merge, the next agent wakes by itself.
- Merging stays where it is: `/herdr:retire`, `land` or `watch`, started by the owner.

## Workflow

### One agent

1. Work is done and local checks pass. The agent runs `queue join --name <agent>`.
2. Nobody is ahead, so it answers `turn`. The agent opens the MR with the project's normal `brief.mr_create`, exactly as today, waits for green, and reports "ready to land".
3. It runs `queue wait` in the background. The watcher stays silent unless `main` moves in a way that conflicts, the pipeline fails, a reviewer comments, or the MR is merged or closed.

A lone agent therefore pays nothing for the queue: no draft and no extra pipeline.

### Several agents, A then B then C

| Moment | A | B | C |
| - | - | - | - |
| All have joined | in review | draft MR, report `queued`, watcher running | same |
| `main` moves, no conflict | nothing | nothing | nothing |
| `main` moves and conflicts with B | nothing | next in line, so it wakes: rebases and resolves **locally**, doesn't push, waits again | a conflict with C is only recorded |
| A is merged | wakes once, reports `merged` | wakes with `turn`: rebase, checks, one push, green, then `brief.mr_ready` requests review | becomes next in line |
| B can't resolve a conflict | | `queue hold`, report `waiting-on-owner` | takes the turn instead |

## Research answers

### 1. Watching cheaply

**A subcommand modelled on `health --watch`** [code]: poll, print JSON, exit on the first event that matters.

- **Cost.** `git ls-remote origin refs/heads/main` took 0.25–0.31 s against this repo [ran]. Polling every 60 s with jitter is negligible, and tokens are spent only when the watcher exits.
- **Deciding whether a move matters.** `git merge-tree --write-tree <main> HEAD` predicts conflicts without touching the worktree or index: exit 0 clean, 1 conflict, with the file names [ran, both gits]. It needs git 2.38 or later; on older versions the watcher skips the early warning, and conflicts surface at the turn.
  - It checks the end result, while a rebase replays each commit. I built a branch where merge-tree was clean and the rebase conflicted [ran]. So it is an early warning, never proof.
- **Many watchers on one repo.** Linked worktrees share one `.git`. Four fetching `main` at once failed 24 of 32 times with `cannot lock ref` [ran]. `git fetch --refmap= origin refs/heads/main`, reading `FETCH_HEAD` (one per worktree), succeeded 32 of 32 times [ran]. The watcher uses that form.
  - They share the object store too. On Windows, fetches writing the same new commit at once sometimes failed with `unable to write file .git/objects/...: Permission denied` (2 of 4 CI runs). So `fetch_branch` holds a lock, `herdr-fetch.lock` in the shared `.git`, and one worktree fetches at a time. The first writes the commit and the others find it there [ran].
  - `fetch.unpackLimit=1` was considered instead. Fetches at the same moment then write the same pack name [ran], and git moves packs into place with the same function as loose objects (read in Git for Windows 2.56.1), so it wouldn't remove the race.
  - The lock covers only the helper's fetches, not a `git fetch` run by hand.
- **Network errors.** `ls-remote` exits 128 when it can't connect, but **0 with empty output when the branch doesn't exist** [ran], so empty output is treated as an error, not as a move. Errors, including a reply cut off by a dropped connection, are retried with backoff; after 2 hours of unbroken failure, not counting sleep, the watcher exits with `error` and its lease ends, so it shows as `unwatched` at once. Git and forge failures are counted apart, so an expired forge login is noticed while git still works. Every call and lock wait has a timeout, and network calls run with prompts disabled (`GIT_TERMINAL_PROMPT=0`, ssh `BatchMode=yes`), so an expired credential can't hang it.
- **Sleep.** The process should pause and resume with the machine (Unverified over a long sleep). Leases run on wall time, so others look expired after it. The watcher notices sleep by comparing the wall clock with one that stops during sleep, which also catches many short sleeps in a row (Windows has no such clock in Python, so only a gap longer than a lease counts there). It compares the current `main` with the last one it saw, so moves made during sleep aren't missed.
- **A watcher can die.** In a local interactive session a Claude Code background command has no time limit. But all of them stop when Claude Code exits, and on macOS and Linux it stops them under critical memory pressure once the session has been idle for 30 minutes [[doc](https://code.claude.com/docs/en/interactive-mode.md)]. Waiting agents are exactly those sessions. So each watcher renews a **lease** in the queue file at the end of each poll. It lasts 10 polls, longer than the slowest poll whose calls time out plus the longest back-off (528 s); an expired one shows as `unwatched`, and others pass over it (see Ordering).
- **Other agent kinds.** Claude Code wakes the agent when a background command exits. I found no equivalent I could rely on for other kinds (Unverified), so for them the watcher runs in a sibling pane (`/herdr:run`) and sends its event through the existing `deliver` before it exits. It picks this from the agent kind Herdr reports.

### 2. Rebasing without burning CI

**Don't push until the turn.** It is the only option that works on every project whatever its CI configuration.

| Option | What it does | Depends on the project's CI or settings? |
| - | - | - |
| **Don't push** | No pipeline, no approval reset | No |
| GitLab `git push -o ci.skip` | Skips **branch** pipelines only, **not merge request pipelines** [[doc](https://docs.gitlab.com/topics/git/commit/#push-options-for-gitlab-cicd)] | Yes: useless where MR pipelines are used |
| `[skip ci]` in a commit | GitHub: required checks stay Pending and block the merge [[doc](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)] | Yes |
| `[skip ci]` in a GitLab MR title | Skips MR pipelines, GitLab 19.5 or later [[doc](https://docs.gitlab.com/ci/pipelines/#skip-a-pipeline)] | GitLab version, and policies can disable it |
| GitLab rebase API with `skip_ci` | Server-side rebase, no pipeline [[doc](https://docs.gitlab.com/api/merge_requests/#rebase-a-merge-request)] | Clean rebases only |
| Draft status | GitLab drafts run the **same** pipelines as ready MRs [[doc](https://docs.gitlab.com/user/project/merge_requests/drafts/#pipelines-for-drafts)]. GitHub runs on `opened`, `synchronize` and `reopened`, with no draft exception listed [[doc](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)] | Yes: skipping drafts needs a workflow rule, which an agent may not add |

**Why `[skip ci]` is fragile with squash merges.** GitLab's default squash message is the MR title [[doc](https://docs.gitlab.com/user/project/merge_requests/commit_templates/)]. GitHub's default can include the branch's commit messages [[doc](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/configuring-commit-squashing-for-pull-requests)]. A leftover directive can reach `main` and skip its pipeline, possibly a deploy (inferred from those defaults, not tried).

**Approvals.** Both forges say they compare the diff, not the commit: GitLab by `git patch-id` [[doc](https://docs.gitlab.com/user/project/merge_requests/approvals/settings/#remove-all-approvals-when-commits-are-added-to-the-source-branch)], GitHub by the diff's recorded state [[doc](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)]. A clean rebase kept the same patch-id [ran]. In practice, though, a rebase has been seen to reset approvals on a GitLab project, so the design assumes **any push can**. That is why an MR in review isn't touched when `main` moves cleanly.

**Pipelines for K queued MRs, one in review at a time:** at most 2 each (one when the draft opens, one at its turn), plus review fixes. `land` adds a rebase and pipeline only if `main` moved again during the review.

### 3. Ordering

**The queue is a file; the orchestrator supplies constraints; the owner can override.**

- **File:** `~/.cache/herdr/queues/<repo>-<hash>.json`, keyed by the `origin` URL and target branch. Writes hold an operating-system file lock (`fcntl`, or `msvcrt` on Windows), which a crashed process releases by itself, and replace the file atomically. A test has several processes write at once and loses nothing.
- **Default order:** first to join, first served.
- **Constraints:** the spawn skill already decides which ticket owns a shared concept and who lands after it. That becomes `--after <agent>` in the brief. Cycles are refused.
- **Override:** `queue move <agent> --first | --before <other>`, by the owner or a parent agent.

How the order reacts:

| Event | Result |
| - | - |
| Approved while waiting | Goes to the front of the waiting MRs, still respecting `--after` |
| Blocked (`queue hold`) | Gives up its turn and keeps its place; rejoining clears the hold |
| MR closed, or `queue leave` | Removed; anything `--after` it is freed |
| Watcher's lease expired | Passed over and flagged; a live watcher reminds that agent once through `deliver` |
| Already in review | Never displaced, except by a hold |

**Prior art**

| Tool | What transfers | What doesn't |
| - | - | - |
| [GitLab merge trains](https://docs.gitlab.com/ci/pipelines/merge_trains/) | Strict order; a failure drops out and the rest carry on | Premium tier, a Maintainer setting and MR pipelines. Orders **merging**, after review |
| [GitHub merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue) | First in, first out, with a jump to the top | Admin setting plus a `merge_group` CI trigger. Same: it orders merging |
| [bors](https://github.com/bors-ng/bors-ng), [Mergify](https://docs.mergify.com/merge-queue/) | One owner of the order; a failing change goes back to its author | Speculative builds of combined changes: more CI, to save time |
| [Graphite](https://graphite.com/docs/graphite-merge-queue), [ghstack](https://github.com/ezyang/ghstack) | Declared dependencies, here `--after` | Stacked branches: our tickets are independent, and squash merges would force restacking |

None of them decides when to *ask for review*, which is the core of this request. A project that uses one can keep it: this queue ends where theirs starts.

**The cost of this order.** With one MR in review at a time, review waits add up: five MRs at a day each take five days. `queue.review_slots` (default 1) allows more. With 2, a later MR may need one extra rebase.

### 4. Ready for review as a step

Two new profile fields, set **together or not at all**:

| Field | Meaning | Default |
| - | - | - |
| `brief.mr_draft` | Opens the MR as a draft: no reviewers, no announcement | `glab mr create --draft` / `gh pr create --draft`, only when `mr_create` is also the default |
| `brief.mr_ready` | At the turn, once green: marks it ready, requests review, announces. `{iid}` is filled in | `glab mr update {iid} --ready` / `gh pr ready {iid}`, on the same condition |
| `queue.enabled` | Whether agents use the queue | `true`; `false` when `spawn.brief` is `false` or `retire.land` is `repo` |
| `queue.review_slots` | How many MRs may be in review at once | `1` |

**A project with its own `mr_create` and neither new field opens its MR only at its turn.** That command may assign reviewers, announce and move the ticket, and running it at the turn puts all of that at the right moment with no profile change. The cost: no MR to look at, and no CI result, while it waits. Setting only one of the two fields is a profile error.

- GitHub requests code owners when a PR is marked ready, not while it is a draft [[doc](https://docs.github.com/en/pull-requests/reference/pull-requests)], so the default needs no reviewer list there. On GitLab the default assigns nobody; a project names them in `mr_ready`, such as `glab mr update {iid} --ready --reviewer alice`.
- `gh` says drafts need a plan that supports them. If the draft command fails, the agent opens the MR at its turn instead.
- If a project's CI skips drafts, no pipeline starts at the turn. The agent then runs `mr_ready` first and waits for green after it.

### 5. Automatic conflict resolution

**The agent does this alone:** fetch, rebase, resolve keeping both sides' intent, compare old and new with `git range-diff`, rerun the brief's checks. It pushes (`--force-with-lease`) only when it holds the turn or is in review.

**It stops and asks when:**
- both sides changed the same rule, value set or other shared concept in different ways;
- it can't say what the other change was for, or keeping both isn't possible;
- the checks fail afterwards and the cause isn't its own merge mistake;
- the resolution would change behaviour the owner approved at the plan gate, or add work to the ticket.

To stop: `git rebase --abort` (restores the branch [ran]), `queue hold --reason "..."`, then report `waiting-on-owner` with the question. The next MR takes the turn.

**Status report:** one new state, `queued`: work finished, waiting for a turn. `mr-open` keeps its meaning, so `report_ready` and `watch` never pick up a queued MR.

**Review comments and failed pipelines** also wake the agent (the owner's decision 5). Each comment and each failed pipeline wakes it once. Comments wait until two forge checks in a row find the same set, so a reviewer still writing isn't answered comment by comment. Comments by the MR's author are ignored, because the agent usually posts from that account.

**`health`:** `queued` while idle is normal. Two new problems wake a parent: `unwatched` (lease expired) and `held`.

### 6. `land` and `watch`

**The queue sits beside them.** They answer "may this merge?"; the queue answers "whose turn is it?".

- After a merge nobody has to notify anyone. The next watcher sees `main` move, checks that the MR ahead is merged, and takes the turn.
- A draft is already refused by `land` [code], so a queued MR can't be merged by accident.
- One change: `land a b c` treats an agent without a turn or an approval yet as "not yet" and keeps waiting. `watch` needed none: it lands only reports that say `mr-open`.
- `watch` still exits after one landing.

## Commands

| Command | What it does |
| - | - |
| `queue join --name A [--after B ...]` | Adds the agent; prints its position, and `turn` or `wait` |
| `queue wait --name A` | The watcher. Exits with one event (below) |
| `queue ready --name A` | Needs the turn. Records that review was requested |
| `queue hold --name A --reason TEXT` / `queue leave --name A` | Give up the turn, or the place |
| `queue move A --first \| --before B` | Reorder |
| `queue list [--path REPO] [--json]` | Order, state, MR, conflict files, lease |

| Event | When | What the agent does |
| - | - | - |
| `turn` | A review slot is free and it is next | Rebase, check, push, wait for green, `mr_ready`, `queue ready`, wait again |
| `conflict` | `main` conflicts with it, and it is next in line or in review | Rebase and resolve. Push only if in review |
| `pipeline-failed` | Its pipeline failed on a commit not seen before | Fix the cause. Push only with the turn or in review |
| `review-comments` | New comments from someone else | Fix or answer each. Push only with the turn or in review |
| `merged` / `closed` | Its MR ended | Update the report and stop |
| `held` | Someone else put it on hold while it waited | Push nothing until told |
| `error` | Two hours of failures | Report it |

**Entry states:** `waiting`, `turn`, `review`, `held`, `done`. They are defined once, in `herdr_tools.py`.

**Docs and skills:** a new `/herdr:queue` skill (show and reorder); the brief template's Process and Status report; spawn (`--after`, the watcher); retire (queued agents); status (queue position); README and PROFILES.md.

## What stays manual

- **Merging, approving and plan gates.** Unchanged: people decide these.
- **Conflicts that need a decision**, as listed above.
- **Changing the order.** Software can't judge urgency.
- **Project CI and forge settings.** herdr may recommend, never change.
- **MRs from people outside herdr.** They move `main` and are handled as moves, but aren't queued.

## Failure modes

| Failure | Handling |
| - | - |
| Watcher or agent dies while waiting | Lease expires; passed over, flagged, reminded once |
| Agent dies holding the turn | The turn has a longer lease (2 h); then passed over, unless Herdr shows the agent working |
| Agent dies while in review | Keeps its slot, since the MR can still merge; flagged `unwatched` |
| Machine sleeps, so every lease looks expired | A watcher that notices the machine slept waits a full lease before judging others |
| Forge, git or Herdr hangs | The call times out and is retried; after 2 hours the watcher exits 1 and shows as `unwatched` |
| Two watchers claim one slot | Claims are made under the lock |
| Crash while holding the lock | The operating system releases it |
| Queue file unreadable | Commands stop with the path; never silently reset |
| Conflict appears between turn and merge | `conflict` event; `land` also still asks for a rebase, as today |
| Review drags on and blocks everyone | `queue list` shows the time in review; the owner moves it, or raises `review_slots` |
| The same conflict every time `main` moves | Only the next in line and MRs in review wake, so each MR is woken for few of them |

## Test plan

Test-first, in `test_mr_queue.py`, with the existing fakes and an injected clock and sleep:

1. **Order (pure functions):** FIFO, `--after`, cycles, slots, holds, early approval, moves, expired leases, the gap after sleep.
2. **File:** concurrent writes from real processes lose nothing; corrupt file; odd remote URLs give valid names on every OS.
3. **Watcher:** silent on a clean move; each event; empty `ls-remote`; retry and backoff; conflict ignored when far back; `deliver` for non-Claude kinds.
4. **Git, in temporary repos:** conflict prediction, an old git, and the four-worktree fetch that failed above.
5. **Profile:** defaults per forge, custom `mr_create`, one field without the other, overlay.
6. **`land`, `watch`, `health`, `retire`:** queued agents wait; new problems reported; old reports still parse.
7. **Docs:** the existing checks for neutral skill text and quoted paths; the README skill table.

**Not covered by unit tests**, so the PR will list them as Unverified unless I run them: a real Claude session woken after a long idle, a real sleep, and a draft-to-ready run on each forge.

## Decisions

The owner decided on 2026-12-25:

1. **One MR in review at a time** to start with; `queue.review_slots` raises it per project.
2. **On by default.** A lone agent sees no change.
3. **A custom `mr_create` without the new fields opens its MR only at its turn.**
4. **Conflicts are resolved as `main` moves**, by the next in line and any MR in review. Further back they are only recorded.
5. **The watcher also wakes an agent for review comments and a failed pipeline.** The proposal had left this for later.
