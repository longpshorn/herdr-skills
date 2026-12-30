#!/usr/bin/env python3
"""Deterministic helpers behind the /herdr:* skills. Talks to the running Herdr session through the `herdr` CLI.

  herdr_tools.py status
      Every agent, the ones needing attention (blocked, done) first, with its workspace and a target to address it by.
  herdr_tools.py parent-workspace --path PATH [--create [--wait-seconds 5]]
      The workspace holding PATH's repo main checkout. Herdr opens worktree workspaces only from it. --create opens
      one when there is none and waits up to --wait-seconds for Herdr to list it (closing it again if it never does).
  herdr_tools.py launch --path WORKTREE --label LABEL --name AGENT [--kind claude] (--prompt TEXT | --prompt-file FILE)
      Open WORKTREE as a background workspace, start a named agent in it, stop if a folder-trust prompt shows,
      otherwise send the prompt and confirm the agent started working. Prints a JSON summary. Herdr finds or creates
      the repo's parent workspace. At a trust prompt the prompt is saved for send-prompt.
  herdr_tools.py launch --path WORKTREE --name CHILD --parent PARENT --key KEY --topic TOPIC [--layout workspace|shared]
                        [--kind claude] (--prompt TEXT | --prompt-file FILE)
      Launch a child of a running, named parent agent: workspace layout (the default) opens it as a tab in the
      parent's workspace labelled "<n> <KEY> <topic>"; shared layout splits the parent's pane. Starts and prompts it as
      launch does, and writes its record (~/.cache/herdr/agents/CHILD.json).
  herdr_tools.py next-child-name --parent PARENT --slug SLUG
      The next child name for a running, named parent: <parent>-<n>-<slug>, n counting up per parent, cut to fit.
  herdr_tools.py open-parent --name AGENT --label LABEL --cwd DIR --shared-label SHARED [--kind claude]
                             (--prompt TEXT | --prompt-file FILE)
      Start a parent agent as a tab labelled LABEL in the shared workspace SHARED (created when missing), for the
      shared layout. In the workspace layout a parent is whatever workspace it already runs in.
  herdr_tools.py children PARENT [--json]
      PARENT's recorded children: where each is (a tab, a pane in the parent's tab, its own workspace, gone), its
      record state, pane state, status report state and age, and worktree.
  herdr_tools.py pop-out CHILD | pop-in CHILD
      Move a child to a workspace of its own, or back beside its parent by its record's layout, keeping its record.
  herdr_tools.py collapse CHILD
      Close a finished child's tab (or only its pane, when it shares a tab), keeping its record marked retired. Only
      when the record is retired, or the child's report says merged with safe_to_retire: yes.
  herdr_tools.py adopt AGENT --parent PARENT [--key KEY] [--topic TOPIC] [--layout workspace|shared]
      Write a record for an agent spawned before records existed, so status groups it and consolidate can move it.
  herdr_tools.py consolidate [--dry-run]
      Move each live child that sits in a workspace other than its parent's back beside its parent, by its record's
      layout. Herdr removes a workspace the move empties; one still holding panes is kept and listed. --dry-run only
      prints the moves.
  herdr_tools.py close-parent PARENT [--rehome]
      Close a parent: its workspace when nothing else alive is in it, else (a shared workspace) only its tab. Refuses
      while it has live children; --rehome first moves them to the "Orphaned agents" workspace and prints a notice for
      the caller to relay to the owner.
  herdr_tools.py repo-launch --path REPO --key KEY [--branch BRANCH] [--timeout-seconds 120]
      Spawn through the repo's own launcher (its profile's spawn.command, with {key} and {branch} filled in) instead
      of launch, then wait for the agent it starts (spawn.agent). The launcher owns the worktree and the workspace;
      its refusal is shown as it said it.
  herdr_tools.py send-prompt --name AGENT [--prompt TEXT | --prompt-file FILE] [--timeout-seconds 600]
      Finish a launch that stopped at the folder-trust prompt: wait until the person running the session answers it
      and the agent is idle or done, then send the prompt launch saved (or the one given) and confirm the agent
      started working. Exits 1 when the prompt was not sent.
  herdr_tools.py deliver --name AGENT (--text TEXT | --file FILE) --topic TOPIC [--from SENDER] [--timeout-seconds 300]
      Send a message as a file plus one pointer line: write it to ~/.cache/herdr/messages/AGENT/ (a pane id becomes a
      file-safe folder name, _pane-...), send "Message from SENDER: read PATH (sha256 ...) and act on it.", then check
      the agent's transcript (Claude agents) that the line arrived intact, the file was read and is unchanged. A
      pointer that never arrived is resent once, only to an idle or done agent. Prints JSON; "verified" is yes,
      no or unverified (other agent kinds). Exits 1 when it is no.
  herdr_tools.py wait --name AGENT --until STATES [--timeout-seconds 600]
      Wait until the agent reaches one of the comma-separated STATES. A blank, missing or unknown status means keep
      waiting. Exits 0 on a match, 2 on timeout, 3 when the agent is gone. A recorded child's state changes go to its
      record's history.
  herdr_tools.py health --parent PARENT [--watch] [--interval-minutes 10] [--blocked-minutes 20] [--forbid REGEX ...]
      Check PARENT's live recorded children and print JSON with each problem, its child and evidence: gone; blocked
      longer than --blocked-minutes; stale (idle or done for over an interval, and its status report not rewritten
      since it was last seen working, or no report); mismatch (report in-progress while stopped, or waiting-on-owner
      while working, for over an interval); forbidden (a shell command in its Claude transcript since the last check
      matches a --forbid pattern). Times are counted from the first observation, saved in the child's record. Exits 0
      with no problems, 4 with problems. --watch checks every interval and exits 4 on the first problem, 0 once
      PARENT has no live child left.
  herdr_tools.py queue join --name AGENT [--after AGENT ...] [--path WORKTREE]
      Give AGENT's branch a place in its repo's MR queue (~/.cache/herdr/queues/), first come first served but after
      each --after agent's MR. Prints whether it has the turn already, who is ahead, and what to do next.
  herdr_tools.py queue wait --name AGENT [--interval-seconds 60]
      Run in the background: watch the target branch and the MR without waking the agent, and exit with one JSON event
      when it has something to do: turn, conflict (next in line or in review), pipeline-failed, review-comments,
      merged, closed, held (by someone else), left, or error (two hours of failed checks; exit 1, run it again). "next" says what. An agent that isn't Claude also gets it as a message.
  herdr_tools.py queue ready --name AGENT | hold --name AGENT --reason TEXT | leave --name AGENT
      Record that review was requested; give up the turn but keep the place until it waits again; leave the queue.
  herdr_tools.py queue move AGENT (--first | --before AGENT)
  herdr_tools.py queue list [--path REPO] [--json]
      Reorder a queue; show every queue, or one repo's.
  herdr_tools.py report-path --name AGENT
      Create the status-report directory and print the file AGENT keeps its status report in.
  herdr_tools.py brief-path --name AGENT
      Create the briefs directory and print the file spawn writes AGENT's brief to.
  herdr_tools.py retire-info AGENT|WORKSPACE_ID|LABEL
      JSON for /herdr:retire: workspace, worktree, main checkout, branch, MR (the worktree branch's, else the one the
      agent's status report names, in any repo), the agent's parsed status report, how retire-close will close it
      and what would block that, and every retire check. A recorded child's worktree comes from its record.
  herdr_tools.py retire-close AGENT|WORKSPACE_ID|LABEL
      The one way retire closes an agent: a recorded child's tab or pane (never the workspace it shares), its record
      marked retired; any other agent's workspace only when no other agent or non-shell process is in it.
  herdr_tools.py land [AGENT|WORKSPACE_ID|LABEL] [--mr URL|GROUP/PROJECT!IID] [--timeout-minutes 30]
      Merge the agent's validated MR (its worktree branch's, else the one its status report names), or the MR --mr
      names in any repo: rebase if behind, wait for the head pipeline, squash-merge pinned to that commit. Stops on a
      draft, conflicts, unresolved threads, a failed pipeline or a missing approval. Refused outright (as are the
      forms below and watch) for a repo whose profile sets retire.land to "repo": its own process merges.
  herdr_tools.py land AGENT AGENT... [--max-hours 3] [--timeout-minutes 30]
      Land several agents' MRs in this order. An agent whose MR conflicts is asked once to rebase and retried after
      the others until --max-hours; any other refusal fails that agent. Prints one line per agent; exits 1 unless
      all merged.
  herdr_tools.py watch AGENT... [--max-hours 4] [--poll-seconds 120]
      Watch the agents' status reports and land the first one that is ready (MR open, pipeline passed, "ready to
      land", no open questions), then exit. An agent whose MR conflicts is asked once to rebase; an MR waiting on an
      approval keeps being watched.
  herdr_tools.py update-main --path REPO
      Fast-forward the main checkout (restoring files that differ only by JSON key order) and list the changed files
      a running dev server needs a restart for.
  herdr_tools.py main-server start|restart|status --path REPO [--command CMD]
      Run the main checkout's dev server (its profile's dev_server.command) in a Herdr pane labelled
      "main dev server", restart it, or report it.
  herdr_tools.py setup-scan --path REPO
      For /herdr:setup (and outside Herdr too): the repo's forge, a tracker guessed from its ticket keys, its package
      manager, which practices from examples/full it has, and a proposed profile when it has none.
  herdr_tools.py profile --path REPO
      The project's resolved profile: the repo's .claude/herdr-profile.json, with a personal overlay from
      ~/.config/herdr/profiles/ (matched by origin URL or path) laid over it, over the defaults.
  herdr_tools.py install-skills [--tool agents|codex|gemini|opencode|omp] [--dest DIR] [--dry-run]
  herdr_tools.py install-skills --update [--no-pull] [--tool T | --dest DIR] | --uninstall [--tool T | --dest DIR]
      For coding agents other than Claude Code (and outside Herdr too): write rendered copies of the skills, named
      herdr-<skill>, with ${CLAUDE_PLUGIN_ROOT} replaced by this clone's plugin folder, into the tool's skills folder
      (default ~/.agents/skills, which Codex, Gemini CLI, OpenCode and omp all read). --update pulls the clone and
      re-renders every copy it wrote; --uninstall removes them. Only folders holding its marker are ever replaced.

Python 3.9 compatible (the macOS Command Line Tools python3). The skills run it through `sh herdr-tools`, which finds
a Python 3.9+ as `python3`, `python` or `py -3`.
"""
import argparse
import contextlib
import fnmatch
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

ATTENTION_ORDER = {"blocked": 0, "done": 1, "working": 2, "idle": 3, "unknown": 4}
# An agent whose turn is over; herdr says done, not idle, until someone looks at it.
STOPPED = ("idle", "done")
TRUST_PROMPT = re.compile(r"trust (the files in )?this folder|Do you trust", re.IGNORECASE)


class HerdrError(Exception):
    pass


# ---- pure logic (tested) ----------------------------------------------------------------------------------------


def find_parent_workspace(workspaces, repo_root, panes=()):
    """The workspace on the repo's main checkout (not a linked worktree), or None.

    Herdr fills in a workspace's `worktree` info only once a worktree is opened from it, so a workspace without that
    info counts when one of its panes sits in the main checkout. Reported worktree info wins.
    """
    root = repo_root.rstrip("/")
    for ws in workspaces:
        wt = ws.get("worktree") or {}
        if wt.get("repo_root", "").rstrip("/") == root and not wt.get("is_linked_worktree", False):
            return ws
    in_root = {p["workspace_id"] for p in panes if (p.get("cwd") or "").rstrip("/") == root}
    for ws in workspaces:
        if "worktree" not in ws and ws["workspace_id"] in in_root:
            return ws
    return None


def status_rows(workspaces, agents, records=()):
    """Every agent, the ones needing attention first. A running child with a live or rehomed record follows its parent
    (with `parent` set); one whose parent is not running stays in place, flagged `orphan`. Agents without records
    keep exactly the rows they always had."""
    labels = {ws["workspace_id"]: ws.get("label", ws["workspace_id"]) for ws in workspaces}
    rows = [
        {
            "status": a.get("agent_status", "unknown"),
            "target": a.get("name") or a["pane_id"],
            "kind": a.get("agent", "?"),
            "workspace": labels.get(a.get("workspace_id"), a.get("workspace_id", "?")),
            "title": a.get("terminal_title_stripped", ""),
        }
        for a in agents
    ]
    rows = sorted(rows, key=lambda r: (ATTENTION_ORDER.get(r["status"], 9), r["workspace"].lower()))
    names = {r["target"] for r in rows}
    parents = {r["child"]: r.get("parent") for r in records
               if r.get("state") in ("live", "rehomed") and r.get("child") in names}
    if not parents:
        return rows
    grouped = []

    def add(row, depth):
        grouped.append(row)
        for child in [r for r in rows if parents.get(r["target"]) == row["target"]]:
            add(dict(child, parent=row["target"], depth=depth + 1), depth + 1)

    for row in rows:
        parent = parents.get(row["target"])
        if parent is None:
            add(row, 0)
        elif parent not in names:
            add(dict(row, parent=parent, orphan=True), 0)
    return grouped


def format_status(rows):
    if not rows:
        return "No agents are running."
    rows = [dict(r, target="  " * r.get("depth", 0) + r["target"],
                 title=("orphan of %s: %s" % (r["parent"], r["title"])) if r.get("orphan") else r["title"])
            for r in rows]
    cols = [("STATUS", "status"), ("AGENT", "target"), ("KIND", "kind"), ("WORKSPACE", "workspace"), ("TITLE", "title")]
    widths = [max(len(head), *(len(r[key]) for r in rows)) for head, key in cols[:-1]]
    def line(values):
        return "  ".join(v.ljust(w) for v, w in zip(values[:-1], widths)) + "  " + values[-1]
    out = [line([head for head, _ in cols])]
    out += [line([r[key] for _, key in cols]) for r in rows]
    return "\n".join(out)


def has_trust_prompt(screen_text):
    return bool(TRUST_PROMPT.search(screen_text))


def repo_root_from_common_dir(common_dir):
    """`git rev-parse --git-common-dir` is <main checkout>/.git for the main checkout and every linked worktree."""
    return os.path.dirname(common_dir.rstrip("/"))


def status_report_path(agent, home=None):
    """Where a spawned agent keeps its status report: outside the worktree, so it survives removal and stays out of git."""
    return os.path.join(home or os.path.expanduser("~"), ".cache", "herdr", "status", agent_file_name(agent) + ".md")


def brief_path(agent, home=None):
    """Where spawn writes an agent's brief: beside its status report, so a restart that clears a scratchpad keeps it."""
    return os.path.join(home or os.path.expanduser("~"), ".cache", "herdr", "briefs", agent_file_name(agent) + ".md")


# ---- Child records: which agent a parent spawned, and where it sits ------------------------------------------------
# One JSON file per child under ~/.cache/herdr/agents/, the only owner of this concept: Herdr keeps no durable per-pane
# metadata and reports worktrees per workspace, never per tab or pane. Every reader goes through these functions.

AGENT_NAME = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
AGENT_NAME_MAX = 32
RECORD_STATES = ("live", "retired", "rehomed")
LAYOUTS = ("workspace", "shared")
ORPHAN_WORKSPACE_LABEL = "Orphaned agents"


def agent_file_name(target):
    """An agent target as a file or folder name valid on macOS, Linux and Windows: a name as itself, anything else (a
    pane id like w6X:p1) as `_pane-w6x-p1-<8 hex>`. No name starts with `_`, and the hash of the exact target keeps
    targets differing only in case apart on case-insensitive disks."""
    if AGENT_NAME.match(target):
        return target
    readable = re.sub(r"[^a-z0-9]+", "-", target.lower()).strip("-")[:40].strip("-")
    return "_pane-%s-%s" % (readable, hashlib.sha256(target.encode("utf-8")).hexdigest()[:8])


def now_stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def agent_record_path(child, home=None):
    if not AGENT_NAME.match(child):
        raise HerdrError("Child records need a named agent, not a pane id or other target: %r." % child)
    return os.path.join(home or os.path.expanduser("~"), ".cache", "herdr", "agents", child + ".json")


def read_record(child):
    if not AGENT_NAME.match(child or ""):
        return None
    record = read_json_or_none(agent_record_path(child))
    return record if isinstance(record, dict) else None


def write_record(record):
    path = agent_record_path(record["child"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
    return record


def update_record(child, event, now=None, **changes):
    """Change a record's fields and append the event, with what it changed, to its history."""
    record = read_record(child)
    if record is None:
        raise HerdrError("No record for %s in %s." % (child, os.path.dirname(agent_record_path(child))))
    record.update(changes)
    record.setdefault("history", []).append(dict({"at": now or now_stamp(), "event": event}, **changes))
    return write_record(record)


def list_records():
    folder = os.path.dirname(agent_record_path("x"))
    if not os.path.isdir(folder):
        return []
    records = [read_record(name[:-5]) for name in os.listdir(folder) if name.endswith(".json")]
    return sorted((r for r in records if r and r.get("child")), key=lambda r: (r.get("parent", ""), r.get("n", 0)))


def child_label(n, key, topic):
    """A child's tab label (and its workspace label when popped out): `<n> <KEY> <topic>`."""
    return "%d %s %s" % (n, key, topic)


def next_child_n(parent, records):
    return 1 + max([r.get("n", 0) for r in records if r.get("parent") == parent] or [0])


def next_child_name(parent, slug, records):
    """`<parent>-<n>-<slug>`, n counting up per parent, the slug cut so the whole is a Herdr agent name."""
    if not AGENT_NAME.match(parent):
        raise HerdrError("The parent %r must be a named agent (a name like irt-102, not a pane id), so its children's "
                         "records survive pane renumbering." % parent)
    slug = re.sub(r"[^a-z0-9_-]+", "-", slug.lower()).strip("-_")
    if not slug:
        raise HerdrError("The slug %r has no letters or digits to name the child by." % slug)
    prefix = "%s-%d-" % (parent, next_child_n(parent, records))
    room = AGENT_NAME_MAX - len(prefix)
    if room < 1:
        raise HerdrError("The parent name %r is too long to leave room for a child's number and slug (%d characters "
                         "at most in all)." % (parent, AGENT_NAME_MAX))
    return prefix + (slug[:room].rstrip("-_") or slug[0])


# The status report's sections, in order. The format they belong to lives in skills/spawn/references/brief-template.md.
PROBLEM, SUMMARY, CHANGED, OPEN_QUESTIONS, FOLLOW_UPS = "Problem", "Summary", "Changed", "Open questions", "Follow-ups"
REPORT_SECTIONS = (PROBLEM, SUMMARY, CHANGED, OPEN_QUESTIONS, FOLLOW_UPS)


def parse_status_report(text):
    """A report is a `---` header of `key: value` lines, then `## Section` blocks. None if the header is missing."""
    match = re.match(r"\A---\n(.*?)\n---\n?(.*)\Z", text, re.DOTALL)
    if not match:
        return None
    fields = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    sections = {}
    for block in re.split(r"^## ", match.group(2), flags=re.MULTILINE)[1:]:
        heading, _, body = block.partition("\n")
        sections[heading.strip()] = body.strip()
    return {"fields": fields, "sections": sections}


def report_followups(report):
    """The items /herdr:retire must triage: each Follow-ups bullet, and each change the agent marked Unverified.

    A bullet's continuation lines join it, and so do a follow-up's sub-bullets; a change's sub-bullets stay separate,
    because each can carry its own Unverified mark. "None" means nothing.
    """
    if not report:
        return []

    def bullets(text, join_sub_bullets=False):
        items = []
        for line in (text or "").splitlines():
            stripped = line.strip()
            sub_bullet = join_sub_bullets and items and line[:1].isspace()
            if stripped.startswith(("- ", "* ")) and not sub_bullet:
                items.append(stripped[2:].strip())
            elif stripped and items:
                items[-1] += " " + stripped
        return [i for i in items if i.rstrip(".").lower() != "none"]

    sections = report["sections"]
    found = [{"kind": "follow-up", "text": t} for t in bullets(sections.get(FOLLOW_UPS), join_sub_bullets=True)]
    found += [{"kind": "unverified", "text": t} for t in bullets(sections.get(CHANGED)) if "unverified" in t.lower()]
    return found


def no_open_questions(report):
    """The report's Open questions section is empty or says None (a missing report has none either)."""
    questions = report["sections"].get(OPEN_QUESTIONS, "") if report else ""
    return questions.strip().rstrip(".").lower() in ("", "none")


def report_ready(report):
    """The agent says its MR can land: open, pipeline passed, "ready to land" in its Summary, no open questions."""
    if not report:
        return False
    fields, sections = report["fields"], report["sections"]
    return (fields.get("state") == "mr-open" and fields.get("pipeline") == "passed"
            and "ready to land" in sections.get(SUMMARY, "").lower() and no_open_questions(report))


def approval_detail(approval):
    if approval["approved"]:
        return "approved by %s" % ", ".join(approval["by"]) if approval["by"] else "no approval required"
    left = approval.get("left") or 1
    return "needs %d approval%s from someone other than its author" % (left, "" if left == 1 else "s")


def head_landed_how(head, mr_sha, on_default, branch_patch, merged_patch):
    """How the worktree's HEAD landed, or None when it didn't. land rebases an MR that is behind before merging, so
    the merged commit is usually not HEAD; the same patch (`git patch-id --stable`) then shows nothing was lost."""
    if head and head == mr_sha:
        return "same commit"
    if on_default:
        return "on the default branch"
    if branch_patch and branch_patch == merged_patch:
        return "same patch"
    return None


def merged_commit(mr):
    """The commit a merged MR or PR put on its target: GitLab's squash or merge commit, or GitHub's merge commit."""
    return mr.get("squash_commit_sha") or mr.get("merge_commit_sha")


def retire_checks(agent_status, porcelain, mr_state, head_landed, report, worktree_removed=False, approval=None,
                  land_mode="helper", report_expected=True):
    """Every check /herdr:retire reports, in order. The workspace may be retired only when all are ok.

    head_landed: how the worktree's HEAD landed (see head_landed_how), or a falsy value when it did not.
    worktree_removed: the worktree folder is already gone, so nothing local can be lost; the agent's report still gates.
    approval: an open MR's approval state (gitlab_approval's shape); None when there is no open MR to approve.
    land_mode: the profile's retire.land. With "repo" the repository's own process merges and approves, so an open MR
    is waited on, never landed, and its approval is not this helper's check.
    report_expected: false when the agent got no brief (spawn.brief false) and so keeps no status report; a report it
    wrote anyway still gates.
    """
    fields = report["fields"] if report else {}
    questions = report["sections"].get(OPEN_QUESTIONS, "") if report else ""
    open_questions = not no_open_questions(report)

    def check(name, ok, detail):
        return {"check": name, "ok": ok, "detail": detail}

    by_repo = land_mode == "repo"

    if worktree_removed:
        local = [
            check("worktree", True, "already removed"),
            check("merged", True, "worktree already removed; MR is %s" % (mr_state or "not found")),
            check("head", True, "worktree already removed"),
        ]
    else:
        local = [
            check("worktree", not porcelain.strip(), "clean" if not porcelain.strip() else "uncommitted:\n" + porcelain.rstrip()),
            check("merged", mr_state == "merged",
                  "MR is opened; the repository's own process merges it (retire.land: repo), so retire waits for that"
                  if by_repo and mr_state == "opened" else "MR is %s" % (mr_state or "not found")),
            check(
                "head",
                bool(head_landed),
                ("HEAD landed: %s" % head_landed if isinstance(head_landed, str) else
                 "HEAD is the merged commit or on origin/main") if head_landed else
                "HEAD has commits the merge did not take",
            ),
        ]
    if by_repo:
        local.append(check("approved", True, "approval belongs to the repository's own process (retire.land: repo)"))
    elif approval is None:
        local.append(check("approved", True, "no open MR to approve"))
    else:
        local.append(check("approved", approval["approved"], approval_detail(approval)))
    agent = [check("agent", agent_status in STOPPED, "agent is %s" % agent_status)]
    if report is None and not report_expected:
        return agent + local + [
            check("report", True, "no status report expected: the agent got no brief (spawn.brief: false)"),
            check("safe_to_retire", True, "not reported; the worktree, merged and head checks decide"),
            check("open_questions", True, "none reported"),
        ]
    return agent + local + [
        check("report", report is not None, "status report present" if report else "no status report"),
        check(
            "safe_to_retire",
            fields.get("safe_to_retire") == "yes",
            "agent says safe_to_retire: %s" % fields.get("safe_to_retire", "unknown"),
        ),
        check("open_questions", not open_questions, questions if open_questions else "none"),
    ]


WAITING_PIPELINE = {"created", "waiting_for_resource", "preparing", "pending", "running", "scheduled"}
WAITING_MERGE_STATUS = {"checking", "unchecked", "ci_still_running", "preparing", "approvals_syncing"}

# ---- per-project profiles ----------------------------------------------------------------------------------------
# The flow is the same for every project; what differs (forge, tracker, worktree commands, dev server, restart
# triggers, how an agent implements and opens its MR) comes from the repo's own profile file, a personal overlay laid
# over it (for what belongs to one person, such as their planning page), and these defaults.

REPO_PROFILE = os.path.join(".claude", "herdr-profile.json")
OVERLAY_DIR = os.path.expanduser("~/.config/herdr/profiles")
PROFILE_KEYS = {"name", "match", "forge", "tracker", "worktree", "dev_server", "restart_on", "brief", "planning",
                "mirrors", "spawn", "retire", "queue"}
# Who does a step: "helper" is this plugin's own flow (the default); "repo" is the repository's own process.
STEP_OWNERS = ("helper", "repo")
SPAWN_KEYS = {"command", "agent", "brief"}
RETIRE_KEYS = {"land", "branch_cleanup"}
QUEUE_KEYS = {"enabled", "review_slots"}
MIRROR_BACKUPS = os.path.expanduser("~/.cache/herdr/mirror-backups")
DEFAULT_RESTART_ON = [
    "pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lock", "bun.lockb", "**/package.json",
    "go.mod", "go.sum", "requirements*.txt", "pyproject.toml", "uv.lock", "poetry.lock", "Pipfile.lock",
    "Gemfile.lock", "**/*.csproj", "Directory.Packages.props", "Directory.Build.props", "**/packages.lock.json",
    "Cargo.lock", "docker-compose*.yml", "compose*.yml", "**/.env.example", ".nvmrc", ".tool-versions",
    ".python-version",
]
MR_CREATE = {"gitlab": "glab mr create", "github": "gh pr create"}
MR_DRAFT = {"gitlab": "glab mr create --draft", "github": "gh pr create --draft"}
MR_READY = {"gitlab": "glab mr update {iid} --ready", "github": "gh pr ready {iid}"}


def forge_from_remote(url):
    """gitlab or github from the origin URL; None when the host says neither (set `forge` in a profile)."""
    host = re.sub(r"^[a-z+]+://", "", url or "").split("@")[-1].split("/")[0].split(":")[0].lower()
    if "gitlab" in host:
        return "gitlab"
    if host == "github.com" or host.endswith(".github.com"):
        return "github"
    return None


def select_profile(profiles, main_checkout, remote_url):
    """The profile matching this repo by origin URL or main-checkout path, or None."""
    for profile in profiles:
        match = profile.get("match", {})
        if match.get("remote") and match["remote"] in (remote_url or ""):
            return profile
        if match.get("path") and os.path.normpath(match["path"]) == os.path.normpath(main_checkout):
            return profile
    return None


def resolve_profile(profile, remote_url):
    """A profile with every field filled: the profile's own values, else the defaults (listed in `defaulted`)."""
    profile = profile or {}
    unknown = set(profile) - PROFILE_KEYS
    if unknown:
        raise HerdrError("Profile %r has unknown keys: %s" % (profile.get("name"), ", ".join(sorted(unknown))))
    forge = profile.get("forge") or forge_from_remote(remote_url)
    defaults = {
        "name": None,
        "forge": forge,
        "tracker": {"kind": "none", "done_path": []},
        "worktree": {"new": None, "remove": None, "env": {}},
        "dev_server": None,
        "planning": None,
        "mirrors": [],
        "restart_on": DEFAULT_RESTART_ON,
        "brief": {"implement": "Plan first and stop for the approval of the person running the session, then work "
                               "test-first.",
                  "mr_create": MR_CREATE.get(forge), "mr_draft": None, "mr_ready": None, "notes": []},
        # A repository with its own launcher or merge process hands those steps to it (see PROFILES.md).
        "spawn": {"command": None, "agent": None, "brief": True},
        "retire": {"land": "helper", "branch_cleanup": "helper"},
        "queue": {"enabled": None, "review_slots": 1},
    }
    resolved = {"defaulted": [k for k in defaults if k not in profile]}
    for key, default in defaults.items():
        value = profile.get(key, default)
        if isinstance(default, dict) and isinstance(value, dict):
            value = dict(default, **value)
        resolved[key] = value
    check_process_fields(profile, resolved)
    resolve_queue(profile, resolved)
    return resolved


def resolve_queue(profile, resolved):
    """Fill in the MR queue's fields. A project's own mr_create may assign reviewers and announce, so without its own
    draft and ready commands it gets none, and its MR is opened at its turn."""
    name, brief, queue = profile.get("name"), resolved["brief"], resolved["queue"]
    if bool(brief["mr_draft"]) != bool(brief["mr_ready"]):
        raise HerdrError("Profile %r: set brief.mr_draft and brief.mr_ready together, or neither." % name)
    if not brief["mr_draft"] and not (profile.get("brief") or {}).get("mr_create"):
        brief["mr_draft"], brief["mr_ready"] = MR_DRAFT.get(resolved["forge"]), MR_READY.get(resolved["forge"])
    if not isinstance(queue, dict):
        raise HerdrError("Profile %r: queue must be an object." % name)
    unknown = set(queue) - QUEUE_KEYS
    if unknown:
        raise HerdrError("Profile %r has unknown queue keys: %s" % (name, ", ".join(sorted(unknown))))
    if queue["enabled"] is None:
        queue["enabled"] = resolved["spawn"]["brief"] and resolved["retire"]["land"] != "repo"
    if not isinstance(queue["enabled"], bool):
        raise HerdrError("Profile %r: queue.enabled must be true or false." % name)
    if type(queue["review_slots"]) is not int or queue["review_slots"] < 1:
        raise HerdrError("Profile %r: queue.review_slots must be a whole number, 1 or more." % name)


def check_process_fields(profile, resolved):
    """Refuse a spawn or retire field the helper would misread: a typo there could quietly fall back to the default
    flow, and the default retire merges."""
    name = profile.get("name")
    for field, keys in (("spawn", SPAWN_KEYS), ("retire", RETIRE_KEYS)):
        if not isinstance(resolved[field], dict):
            raise HerdrError("Profile %r: %s must be an object." % (name, field))
        unknown = set(resolved[field]) - keys
        if unknown:
            raise HerdrError("Profile %r has unknown %s keys: %s" % (name, field, ", ".join(sorted(unknown))))
    for key in sorted(RETIRE_KEYS):
        if resolved["retire"][key] not in STEP_OWNERS:
            raise HerdrError("Profile %r: retire.%s must be %s, not %r." % (
                name, key, " or ".join('"%s"' % o for o in STEP_OWNERS), resolved["retire"][key]))
    spawn = resolved["spawn"]
    if not isinstance(spawn["brief"], bool):
        raise HerdrError("Profile %r: spawn.brief must be true or false." % name)
    if spawn["command"] and not spawn["agent"]:
        raise HerdrError("Profile %r: spawn.command needs spawn.agent, the name of the agent it starts (it may use "
                         "the same {placeholders})." % name)
    if spawn["agent"] and not spawn["command"]:
        raise HerdrError("Profile %r: spawn.agent only names the agent spawn.command starts; set spawn.command too."
                         % name)


PLACEHOLDER = re.compile(r"\{(\w+)\}")


def fill_command(template, values):
    """The argv for a profile command: split like a shell would, then each {placeholder} filled inside its own
    argument. A value is never split or read as shell, so a ticket title can't become a second command."""
    def fill(match):
        if values.get(match.group(1)) is None:
            raise HerdrError("%r needs a value for {%s}." % (template, match.group(1)))
        return str(values[match.group(1)])
    return [PLACEHOLDER.sub(fill, token) for token in shlex.split(template)]


def read_json(path):
    with open(path) as handle:
        try:
            return json.load(handle)
        except ValueError as error:
            raise HerdrError("%s is not valid JSON: %s" % (path, error))


def merge_profiles(base, overlay):
    """The overlay's fields over the base's; a field that is an object in both is merged one level deep."""
    merged = dict(base)
    for key, value in overlay.items():
        if key == "match":
            continue
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            value = dict(merged[key], **value)
        merged[key] = value
    return merged


def load_profile(main_checkout, remote_url, overlay_dir=OVERLAY_DIR):
    """The repo's profile file with a matching personal overlay laid over it, and where each came from.

    The profile is None when neither exists: the defaults apply."""
    repo_path = os.path.join(main_checkout, REPO_PROFILE)
    profile = read_json(repo_path) if os.path.isfile(repo_path) else None
    sources = {"repo": repo_path if profile is not None else None, "overlay": None}
    if os.path.isdir(overlay_dir):
        for name in sorted(os.listdir(overlay_dir)):
            path = os.path.join(overlay_dir, name)
            if name.endswith(".json") and select_profile([read_json(path)], main_checkout, remote_url):
                repo_retire = (profile or {}).get("retire") or {}
                profile = merge_profiles(profile or {}, read_json(path))
                sources["overlay"] = path
                merged_retire = profile.get("retire") or {}
                for retire, where in ((repo_retire, repo_path), (merged_retire, path)):
                    if not isinstance(retire, dict):
                        raise HerdrError("%s: retire must be an object, not %r." % (where, retire))
                loosened = [k for k in sorted(RETIRE_KEYS) if repo_retire.get(k) == "repo"
                            and (merged_retire.get(k) or "helper") != "repo"]
                if loosened:
                    raise HerdrError(
                        "The overlay %s sets retire.%s back to the helper, but the repo's profile %s hands it to the "
                        "repository's own process. An overlay can add personal fields; it can't loosen the repo's "
                        "process. Remove that field from the overlay." % (path, "/".join(loosened), repo_path))
                break
    return profile, sources


# ---- /herdr:setup: what a repo has, and what it lacks ------------------------------------------------------------
# Each practice the examples/full sample repo shows: why it matters, and the files to copy from it.

PRACTICES = [
    ("worktree", "A worktree command gives each agent its own checkout, bootstrapped, with its own ports, so parallel "
                 "agents never share a dev server or node_modules.",
     ["scripts/worktree.mjs", "scripts/lib/worktree.mjs", "scripts/lib/worktree.test.mjs", "scripts/bootstrap.mjs",
      "scripts/lib/herdr-plugin.mjs", "scripts/lib/herdr-plugin.test.mjs", ".gitignore"]),
    ("agent_lifecycle", "Agents follow the repo's AGENTS.md: test first, never merge, rebase and hand over, run the "
                        "doc check. Without it each agent improvises its own process. One AGENTS.md serves every "
                        "coding agent; CLAUDE.md only imports it (@AGENTS.md), so there is one file to keep true.",
     ["AGENTS.md", "CLAUDE.md"]),
    ("stop_hook", "A Stop hook runs the project's checks before an agent may finish, so it can't hand over red work.",
     [".claude/settings.json", ".claude/hooks/verify-on-stop.mjs", "scripts/lib/stop-hook.test.mjs"]),
    ("shared_concepts", "A registry gives each shared rule or value set one owner, and its check fails when another "
                        "file re-lists the values. Parallel agents otherwise each build their own copy.",
     ["docs/shared-concepts.md", "scripts/lib/shared-concepts.mjs", "scripts/lib/shared-concepts.test.mjs"]),
    ("doc_checks", "A doc-parity check fails the build when docs name commands or files that no longer exist, and "
                   "docs-impact lists the docs a change may have made untrue.",
     ["scripts/lib/doc-parity.mjs", "scripts/lib/doc-parity.test.mjs", "scripts/docs-impact.mjs",
      "scripts/lib/docs-impact.mjs", "scripts/lib/docs-impact.test.mjs", "scripts/lib/shared-concepts.mjs"]),
    ("mr_template", "An MR or PR template with a \"Docs reviewed\" section makes the agent record each doc it reread.",
     None),
    ("personal_install", "Bootstrap installs the herdr plugin into each developer's own settings when it is missing, "
                         "never into the project's committed settings.",
     ["scripts/bootstrap.mjs", "scripts/lib/herdr-plugin.mjs", "scripts/lib/herdr-plugin.test.mjs",
      "scripts/lib/worktree.mjs", "scripts/lib/worktree.test.mjs"]),
]
MR_TEMPLATE = {"github": ".github/pull_request_template.md", "gitlab": ".gitlab/merge_request_templates/Default.md"}
MR_TEMPLATE_GLOBS = [".gitlab/merge_request_templates/*.md", ".github/pull_request_template.md",
                     ".github/PULL_REQUEST_TEMPLATE.md", ".github/PULL_REQUEST_TEMPLATE/*.md",
                     "docs/pull_request_template.md", "pull_request_template.md"]
LOCKFILES = [("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun"), ("bun.lockb", "bun"),
             ("package-lock.json", "npm"), ("package.json", "npm"), ("uv.lock", "uv"), ("poetry.lock", "poetry"),
             ("pyproject.toml", "pip"), ("requirements.txt", "pip"), ("go.mod", "go"), ("Cargo.toml", "cargo")]
RUN_SCRIPT = {"npm": "npm run %s", "pnpm": "pnpm %s", "yarn": "yarn %s", "bun": "bun run %s"}
TICKET_KEY = re.compile(r"\b([A-Z][A-Z0-9]+)-\d+\b")


def setup_scan(path, remote, history):
    """What /herdr:setup proposes for the repo at PATH: its forge (from the origin URL), a tracker guessed from ticket
    keys in HISTORY (branch names and commit subjects), its package manager, each practice from examples/full with
    whether the repo has it, and a profile from the closest example (None when the repo has one)."""
    def read(name):
        try:
            with open(os.path.join(path, name), encoding="utf-8", errors="replace") as handle:
                return handle.read()
        except OSError:
            return None

    def files_under(*folders):
        for folder in folders:
            for root, dirs, names in os.walk(os.path.join(path, folder)):
                dirs[:] = [d for d in dirs if d not in ("node_modules", ".git")]
                for name in names:
                    yield os.path.relpath(os.path.join(root, name), path).replace(os.sep, "/")

    def json_file(name):
        try:
            return json.loads(read(name) or "{}")
        except ValueError:
            return {}

    forge = forge_from_remote(remote)
    keys = {}
    for line in history:
        for key in set(TICKET_KEY.findall(line)):
            keys[key] = keys.get(key, 0) + 1
    project = max(keys, key=lambda k: keys[k]) if keys else None
    tracker = {"kind": "jira", "project": project} if project and keys[project] >= 2 else None
    manager = next((pm for name, pm in LOCKFILES if os.path.isfile(os.path.join(path, name))), None)
    scripts = json_file("package.json").get("scripts") or {}
    settings = json_file(os.path.join(".claude", "settings.json"))
    script_files = list(files_under("scripts", "bin"))
    top_files = [n for n in os.listdir(path) if os.path.isfile(os.path.join(path, n))]
    guide = (read("CLAUDE.md") or "") + (read("AGENTS.md") or "")
    templates = [n for n in list(files_under(".gitlab", ".github", "docs")) + top_files
                 if any(fnmatch.fnmatch(n, g) for g in MR_TEMPLATE_GLOBS)]
    installers = [n for n in script_files + top_files
                  if not n.endswith(".md") and "herdr@herdr-skills" in (read(n) or "")]  # docs only describe it

    present = {
        "worktree": any("worktree" in s for s in scripts) or any("worktree" in n.lower() for n in script_files)
                    or bool(re.search(r"(?m)^worktree[\w-]*:", read("Makefile") or "")),
        "agent_lifecycle": bool(re.search(r"(?im)^#{1,6} .*lifecycle", guide)),
        "stop_hook": bool((settings.get("hooks") or {}).get("Stop")),
        "shared_concepts": os.path.isfile(os.path.join(path, "docs", "shared-concepts.md")),
        "doc_checks": any(s.startswith("docs") for s in scripts)
                      or any(re.search(r"docs?[-_](parity|impact)", n) for n in script_files),
        "mr_template": any("docs reviewed" in (read(n) or "").lower() for n in templates),
        "personal_install": bool(installers),
    }
    evidence = {"mr_template": "templates: %s" % ", ".join(templates) if templates else "no template",
                "personal_install": ", ".join(installers)}
    practices = [{"practice": name, "present": present[name], "why": why,
                  "copy": copy or [MR_TEMPLATE.get(forge or "github", MR_TEMPLATE["github"])],
                  "evidence": evidence.get(name, "")} for name, why, copy in PRACTICES]
    plugins = settings.get("enabledPlugins") or {}
    in_settings = any(k.startswith("herdr@") for k in plugins) or "herdr-skills" in (settings.get(
        "extraKnownMarketplaces") or {})

    profile_path = os.path.join(path, REPO_PROFILE)
    proposed = None
    if not os.path.isfile(profile_path):
        proposed = {"name": os.path.basename(os.path.abspath(path)), "forge": forge}
        if tracker:
            proposed["tracker"] = dict(tracker)
        run = RUN_SCRIPT.get(manager)
        if run and "worktree" in scripts:
            proposed["worktree"] = {"new": run % "worktree new {branch}", "remove": run % "worktree remove {branch}"}
        dev = next((s for s in ("dev", "start") if s in scripts), None)
        if run and dev:
            proposed["dev_server"] = {"command": run % dev}
    return {
        "path": os.path.abspath(path), "remote": remote, "forge": forge, "tracker": tracker,
        "package_manager": manager, "profile": profile_path if proposed is None else None,
        "closest_example": "full" if tracker or forge == "gitlab" else "minimal",
        "proposed_profile": proposed, "plugin_in_committed_settings": in_settings, "practices": practices,
    }


def scan_repo(path):
    """setup_scan for the repo PATH is in, with its origin URL and the ticket keys its branches and commits use."""
    root = repo_root(path)
    history = git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes")[1].splitlines()
    history += git(root, "log", "-200", "--format=%s")[1].splitlines()
    return setup_scan(root, git(root, "remote", "get-url", "origin")[1], history)


def github_pr_to_mr(pr):
    """A `gh pr view --json` result in the shape land_decision reads (GitLab's merge-request fields)."""
    sha = pr.get("headRefOid")
    checks = pr.get("statusCheckRollup") or []
    pipeline = "success"
    for check in checks:
        if check.get("__typename") == "StatusContext":
            state = check.get("state")
            if state in ("FAILURE", "ERROR"):
                pipeline = "failed"
                break
            if state in ("PENDING", "EXPECTED"):
                pipeline = "running"
        elif check.get("status") != "COMPLETED":
            pipeline = "running"
        elif check.get("conclusion") not in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            pipeline = "failed"
            break
    merge_state = {
        "BEHIND": "need_rebase", "CLEAN": "mergeable", "HAS_HOOKS": "mergeable", "UNSTABLE": "mergeable",
        "UNKNOWN": "checking", "BLOCKED": "blocked (reviews or required checks)", "DIRTY": "conflicting",
        "DRAFT": "draft",
    }.get(pr.get("mergeStateStatus"), pr.get("mergeStateStatus"))
    needs_review = pr.get("reviewDecision") in ("REVIEW_REQUIRED", "CHANGES_REQUESTED")
    return {
        "approvals": {"approved": not needs_review, "required": 1 if needs_review else 0,
                      "left": 1 if needs_review else 0, "by": [],
                      "given": pr.get("reviewDecision") == "APPROVED"},
        "author": {"username": (pr.get("author") or {}).get("login")},
        "iid": pr.get("number"), "web_url": pr.get("url"), "sha": sha,
        "state": {"OPEN": "opened", "MERGED": "merged", "CLOSED": "closed"}.get(pr.get("state"), pr.get("state")),
        "draft": pr.get("isDraft", False),
        "has_conflicts": pr.get("mergeable") == "CONFLICTING",
        "blocking_discussions_resolved": True,
        "detailed_merge_status": merge_state,
        "head_pipeline": {"status": pipeline, "sha": sha},
        "merge_commit_sha": (pr.get("mergeCommit") or {}).get("oid"),
        "source_branch": pr.get("headRefName"),
    }


def gitlab_approval(approvals):
    """GitLab's merge-request approvals in the shape retire and land read: approved, required, left, by."""
    return {
        "approved": bool(approvals.get("approved")) and not approvals.get("approvals_left"),
        "required": approvals.get("approvals_required", 0),
        "left": approvals.get("approvals_left", 0),
        "by": [a.get("user", {}).get("username") for a in approvals.get("approved_by") or []],
    }


def approved_by_someone(mr):
    """A person approved this MR, as opposed to it needing no approval."""
    approvals = mr.get("approvals") or {}
    return bool(approvals.get("approved") and (approvals.get("by") or approvals.get("given")))


GITLAB_BOT = re.compile(r"^(project|group)_\d+_bot")  # GitLab's names for project and group access token users


def feedback_item(kind, id, by, body):
    return {"id": "%s:%s" % (kind, id), "by": by, "text": (body or "").strip()[:200]}


MR_URL = re.compile(r"^https?://([^/\s]+)/(.+?)/-/merge_requests/(\d+)(?:[/?#]\S*)?$")
PR_URL = re.compile(r"^https?://(github\.com)/([^/\s]+/[^/\s]+)/pull/(\d+)(?:[/?#]\S*)?$")
MR_SHORT = re.compile(r"^([\w.-]+(?:/[\w.-]+)+)!(\d+)$")


def parse_mr_ref(text):
    """A merge request named by its GitLab URL, its GitHub pull-request URL, or `group/project!iid` (gitlab.com)."""
    text = (text or "").strip()
    match = MR_URL.match(text)
    if match:
        return {"forge": "gitlab", "host": match.group(1), "project": match.group(2), "iid": int(match.group(3))}
    match = PR_URL.match(text)
    if match:
        return {"forge": "github", "host": match.group(1), "project": match.group(2), "iid": int(match.group(3))}
    match = MR_SHORT.match(text)
    if match:
        return {"forge": "gitlab", "host": "gitlab.com", "project": match.group(1), "iid": int(match.group(2))}
    raise HerdrError("%r names no merge request: pass its URL or `group/project!iid`." % text)


def report_mr_ref(report):
    """The first merge request the agent's status report names in its `mr:` line, or None."""
    for word in re.split(r"[\s,;]+", (report or {}).get("fields", {}).get("mr", "") if report else ""):
        try:
            return parse_mr_ref(word)
        except HerdrError:
            continue
    return None


def land_decision(mr):
    """What landing an MR needs next: merge, rebase, wait, done, or stop (with a reason).

    A rebase comes before the pipeline check: on a fast-forward project it starts the pipeline that matters.
    """
    def decide(action, reason=""):
        return {"action": action, "reason": reason}

    if mr.get("state") == "merged":
        return decide("done", "MR is merged")
    if mr.get("state") != "opened":
        return decide("stop", "MR is %s" % mr.get("state"))
    if mr.get("draft") or mr.get("work_in_progress"):
        return decide("stop", "MR is a draft")
    if mr.get("has_conflicts"):
        return decide("stop", "MR has conflicts; the agent must resolve them")
    if not mr.get("blocking_discussions_resolved", True):
        return decide("stop", "MR has unresolved threads")
    status = mr.get("detailed_merge_status")
    # Before a rebase: there is no point waiting for a new pipeline on an MR that can't merge without a reviewer.
    approvals = mr.get("approvals")
    if status == "not_approved" or (approvals and not approvals["approved"]):
        return decide("stop", "MR %s" % approval_detail(approvals or {"approved": False, "left": 1, "by": []}))
    if status == "need_rebase":
        return decide("rebase", "MR is behind the target branch")
    pipeline = mr.get("head_pipeline") or {}
    if pipeline.get("sha") != mr.get("sha"):
        return decide("wait", "no pipeline on the head commit yet")
    if pipeline.get("status") in WAITING_PIPELINE:
        return decide("wait", "head pipeline is %s" % pipeline["status"])
    if pipeline.get("status") != "success":
        return decide("stop", "head pipeline %s" % pipeline.get("status"))
    if status in WAITING_MERGE_STATUS:
        return decide("wait", "GitLab is %s" % status)
    if status != "mergeable":
        return decide("stop", "MR is %s" % status)
    return decide("merge", "pipeline passed on %s" % mr.get("sha", "")[:8])


def json_only_reordered(head_text, work_text):
    """True when a modified JSON file holds exactly HEAD's content (tools rewrite settings files with keys reordered)."""
    try:
        return json.loads(head_text) == json.loads(work_text)
    except ValueError:
        return False


def restart_relevant(paths, globs):
    """Changed paths a running dev server reads only at startup, so it needs a restart to see them.

    A glob without a slash, or one starting with `**/`, matches the file name in any folder; others match the path.
    """
    def matches(path, glob):
        if glob.startswith("**/"):
            glob = glob[3:]
        if "/" not in glob:
            return fnmatch.fnmatch(os.path.basename(path), glob)
        return fnmatch.fnmatch(path, glob)

    return [p for p in paths if any(matches(p, g) for g in globs)]


def facts_changed(paths, planning):
    """Changed paths the planning page summarises (its `facts_on` globs), so its repository facts need a refresh."""
    return restart_relevant(paths, (planning or {}).get("facts_on") or [])


def mirror_text(copy, source, marker):
    """The copy's new text: the source whole, or with a marker, the copy's own lines above the marker line
    followed by the source from its marker line on. The marker must be a whole line in both."""
    if marker is None:
        return source
    copy_lines, source_lines = copy.splitlines(True), source.splitlines(True)
    for name, lines in (("copy", copy_lines), ("source", source_lines)):
        if not any(line.rstrip("\n") == marker for line in lines):
            raise HerdrError("The %s has no line %r." % (name, marker))
    keep = next(i for i, line in enumerate(copy_lines) if line.rstrip("\n") == marker)
    start = next(i for i, line in enumerate(source_lines) if line.rstrip("\n") == marker)
    return "".join(copy_lines[:keep] + source_lines[start:])


def sync_mirrors(main, mirrors, backup_dir=MIRROR_BACKUPS, stamp=None, dry_run=False):
    """Bring each mirrored copy of a repo doc up to date with the main checkout, backing up the old copy first.

    A copy whose marker or file is missing is reported as a problem and left as it is."""
    stamp = stamp or time.strftime("%Y%m%d-%H%M%S")
    result = {"synced": [], "unchanged": [], "problems": []}
    for mirror in mirrors:
        copy = os.path.expanduser(mirror["copy"])
        source = os.path.join(main, mirror["source"])
        try:
            for path in (source, copy):
                if not os.path.isfile(path):
                    raise HerdrError("%s is missing." % path)
            with open(copy) as handle:
                old = handle.read()
            with open(source) as handle:
                new = mirror_text(old, handle.read(), mirror.get("from"))
        except HerdrError as error:
            result["problems"].append({"copy": copy, "problem": str(error)})
            continue
        if new == old:
            result["unchanged"].append(copy)
            continue
        backup = os.path.join(backup_dir, "%s.%s" % (os.path.basename(copy), stamp))
        if not dry_run:
            os.makedirs(backup_dir, exist_ok=True)
            shutil.copyfile(copy, backup)
            with open(copy, "w") as handle:
                handle.write(new)
        result["synced"].append({"copy": copy, "backup": None if dry_run else backup})
    return result


def find_retire_target(workspaces, agents, target, own_workspace):
    """The linked-worktree workspace named by an agent name, workspace id or label. Never a main checkout or our own."""
    by_agent = {a["name"]: a.get("workspace_id") for a in agents if a.get("name")}
    wanted = by_agent.get(target, target)
    ws = next((w for w in workspaces if w["workspace_id"] == wanted or w.get("label") == target), None)
    if ws is None:
        raise HerdrError("No workspace or agent named %r." % target)
    if ws["workspace_id"] == own_workspace:
        raise HerdrError("%s is the workspace this session runs in; retire it from another one." % ws["workspace_id"])
    worktree = ws.get("worktree")
    if not worktree:
        raise HerdrError("Workspace %r has no worktree to retire." % ws.get("label"))
    if not worktree.get("is_linked_worktree", False):
        raise HerdrError("Workspace %r is on the repo's main checkout; only linked worktrees are retired." % ws.get("label"))
    return ws


def close_blockers(panes, agents, process_infos, keep):
    """What `herdr workspace close` (or a tab close) would kill beyond the panes in KEEP: every other pane hosting an
    agent, and every other pane whose foreground process is not its shell. An idle shell is not a blocker."""
    by_pane = {a.get("pane_id"): a for a in agents}
    blockers = []
    for pane in panes:
        pane_id = pane["pane_id"]
        if pane_id in keep:
            continue
        agent = by_pane.get(pane_id)
        if agent:
            blockers.append("agent %s (%s) in %s" % (agent.get("name") or pane_id, agent.get("agent_status") or "unknown",
                                                      pane_id))
            continue
        info = process_infos.get(pane_id) or {}
        busy = [p for p in info.get("foreground_processes") or [] if p.get("pid") != info.get("shell_pid")]
        if busy:
            blockers.append("process `%s` in %s" % (busy[0].get("cmdline") or busy[0].get("name"), pane_id))
    return blockers


def same_path(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def child_retire_target(record, agents, own_pane):
    """A recorded child's retire target: Herdr reports worktrees per workspace, never per tab or pane, so the worktree
    comes from the record, checked with git. Refuses the pane this session runs in, and a main checkout."""
    agent = locate_record(record, agents)
    if agent and agent.get("pane_id") == own_pane:
        raise HerdrError("%s runs in this pane, the one this session runs in; retire it from another one."
                         % record["child"])
    path, main = record.get("worktree"), record.get("main_checkout")
    if same_path(path, main):
        raise HerdrError("%s's record names the repo's main checkout %s; only linked worktrees are retired."
                         % (record["child"], path))
    if path and os.path.isdir(path):
        code, top = git(path, "rev-parse", "--show-toplevel")
        if code != 0 or not same_path(top, path):
            raise HerdrError("%s's record names the worktree %s, but git says %s. Check the record at %s."
                             % (record["child"], path, top if code == 0 else "it is not a git checkout",
                                agent_record_path(record["child"])))
    return {"workspace_id": agent["workspace_id"] if agent else record.get("workspace_id"), "label": record.get("label"),
            "worktree": {"checkout_path": path, "repo_root": main, "is_linked_worktree": True}}


def retire_target(target, agents, workspace_list, own_workspace, own_pane):
    """(workspace-like dict, record): a recorded child by its record; anything else as find_retire_target finds it. A
    retired record whose name runs again (reused for an agent launched without --parent) no longer applies."""
    record = read_record(target)
    if record is not None and record.get("state") == "retired" and find_agent(target, agents) is not None:
        record = None
    if record is None:
        return find_retire_target(workspace_list, agents, target, own_workspace), None
    return child_retire_target(record, agents, own_pane), record


# ---- herdr / git I/O ---------------------------------------------------------------------------------------------


HERDR_TIMEOUT = 30
HERDR_QUICK = {("agent", "list"), ("agent", "get"), ("agent", "prompt")}  # the rest may wait by design
GIT_LOCAL_TIMEOUT = 30
GIT_QUICK = {"rev-parse", "config"}


def run_bounded(name, args, seconds, **options):
    """Run ARGS for at most SECONDS (None: no limit); NAME is what the error calls it."""
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=seconds, **options)
    except subprocess.TimeoutExpired:
        raise HerdrError("%s timed out" % name)


def herdr(*args, parse=True):
    proc = run_bounded("herdr %s" % " ".join(args[:2]), ["herdr", *args],
                       HERDR_TIMEOUT if args[:2] in HERDR_QUICK else None)
    if proc.returncode != 0:
        raise HerdrError((proc.stderr or proc.stdout).strip() or "herdr %s failed" % " ".join(args))
    if not parse:
        return proc.stdout
    try:
        return json.loads(proc.stdout)
    except ValueError:
        raise HerdrError("`herdr %s` output was not JSON: %s" % (" ".join(args[:2]), proc.stdout.strip()[:200] or "(empty)"))


def git_common_dir(path):
    """The .git folder PATH's repo shares between its main checkout and every linked worktree."""
    proc = run_bounded("git rev-parse", ["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       GIT_LOCAL_TIMEOUT)
    if proc.returncode != 0:
        raise HerdrError("%s is not inside a git repository" % path)
    return proc.stdout.strip()


def repo_root(path):
    return repo_root_from_common_dir(git_common_dir(path))


def workspaces():
    return herdr("workspace", "list")["result"]["workspaces"]


def agent_status(target):
    return herdr("agent", "get", target)["result"]["agent"]["agent_status"]


PARENT_WAIT_SECONDS = 5


def parent_workspace(path, create=False, wait_seconds=PARENT_WAIT_SECONDS, sleep=time.sleep):
    """The workspace on PATH's repo main checkout; with create, open one when there is none.

    A created workspace is identified by the id `workspace create` returns: it gets no worktree info until a worktree
    is opened from it. If it is not listed within wait_seconds it is closed again, so a failure leaves nothing behind.
    """
    root = repo_root(path)
    ws = find_parent_workspace(workspaces(), root, herdr("pane", "list")["result"]["panes"])
    if ws is not None:
        return ws
    if not create:
        raise HerdrError("No workspace is open on %s; re-run with --create to open one." % root)
    created = herdr("workspace", "create", "--cwd", root, "--label", os.path.basename(root), "--no-focus")["result"]
    ws_id = (created.get("workspace") or {}).get("workspace_id")
    if not ws_id:
        raise HerdrError("`herdr workspace create --cwd %s` returned no workspace id; check `herdr workspace list` "
                         "for a workspace labelled %r." % (root, os.path.basename(root)))
    interval = 0.25
    for _ in range(int(wait_seconds / interval) + 1):
        listed = [w for w in workspaces() if w["workspace_id"] == ws_id]
        if listed:
            return listed[0]
        sleep(interval)
    try:
        herdr("workspace", "close", ws_id, parse=False)
    except HerdrError:
        pass
    raise HerdrError("Created workspace %s on %s, but it did not appear in `herdr workspace list` within %gs; "
                     "closed it." % (ws_id, root, wait_seconds))


def git(path, *args):
    proc = run_bounded("git %s" % args[0], ["git", "-C", path, *args],
                       GIT_LOCAL_TIMEOUT if args[0] in GIT_QUICK else None)
    return proc.returncode, proc.stdout.strip()


def patch_id(path, diff_args):
    """`git patch-id --stable` of a diff, or None when the diff fails or is empty. Bytes throughout: a patch need not
    be valid text in the locale's encoding."""
    diff = subprocess.run(["git", "-C", path, *diff_args], capture_output=True)
    if diff.returncode != 0 or not diff.stdout.strip():
        return None
    out = subprocess.run(["git", "-C", path, "patch-id", "--stable"], input=diff.stdout, capture_output=True).stdout
    return out.split()[0].decode() if out.split() else None


def branch_patch_id(path, default):
    """The patch of everything the branch at PATH adds since it left DEFAULT."""
    code, base = git(path, "merge-base", "HEAD", default)
    return patch_id(path, ["diff", "--no-color", base, "HEAD"]) if code == 0 else None


def commit_patch_id(path, commit):
    """The patch COMMIT applied to its first parent: a squash commit's whole change, or a merge commit's branch."""
    return patch_id(path, ["diff", "--no-color", commit + "^1", commit])


def project_profile(main_checkout):
    """The resolved profile for the repo whose main checkout this is (see resolve_profile)."""
    remote = git(main_checkout, "remote", "get-url", "origin")[1]
    profile, sources = load_profile(main_checkout, remote)
    resolved = resolve_profile(profile, remote)
    resolved["main_checkout"], resolved["remote"], resolved["sources"] = main_checkout, remote, sources
    return resolved


FORGE_TIMEOUT = 120


def run_json(args, cwd):
    proc = run_bounded(" ".join(args[:3]), args, FORGE_TIMEOUT, cwd=cwd)
    if proc.returncode != 0:
        raise HerdrError("%s failed: %s" % (" ".join(args[:3]), (proc.stderr or proc.stdout).strip()))
    try:
        return json.loads(proc.stdout or "null")
    except ValueError:
        raise HerdrError("%s output was not JSON (%d characters)" % (" ".join(args[:3]), len(proc.stdout)))


class GitLabForge:
    """Merge requests through glab. Without a project it runs in the main checkout, so `:fullpath` resolves to the
    checkout's project; with one (an MR named by URL, maybe in another repo) it names the project and host itself."""

    def __init__(self, main_checkout, project=None, host=None):
        self.main, self.host = main_checkout, host
        self.base = "projects/%s/merge_requests" % (quote(project, safe="") if project else ":fullpath")

    def api(self, path, method="GET", fields=()):
        args = ["glab", "api", "-X", method, path]
        if self.host:
            args += ["--hostname", self.host]
        for key, value in fields:
            args += ["-f", "%s=%s" % (key, value)]
        return run_json(args, self.main) or {}

    def find(self, branch):
        """The branch's merge request (the merged one if several), or None."""
        mrs = run_json(["glab", "mr", "list", "--source-branch", branch, "--all", "-F", "json"], self.main) or []
        mrs.sort(key=lambda m: (m.get("state") != "merged", -m.get("iid", 0)))
        return {"iid": mrs[0]["iid"], "state": mrs[0]["state"], "url": mrs[0]["web_url"], "sha": mrs[0].get("sha")} if mrs else None

    def view(self, iid):
        mr = self.api("%s/%d?include_rebase_in_progress=true" % (self.base, iid))
        mr["approvals"] = gitlab_approval(self.api("%s/%d/approvals" % (self.base, iid)))
        return mr, bool(mr.get("rebase_in_progress"))

    def feedback(self, iid, author):
        """Open comments from anyone but AUTHOR, newest first. A bot's plain comment (a coverage report) is left out; its
        review thread is not."""
        notes = self.api("%s/%d/notes?order_by=created_at&sort=desc&per_page=100" % (self.base, iid))
        return [feedback_item("note", n["id"], n["author"]["username"], n.get("body")) for n in notes
                if not n.get("system") and not n.get("resolved") and n["author"]["username"] != author
                and (n.get("resolvable") or not GITLAB_BOT.match(n["author"]["username"]))]

    def rebase(self, iid):
        self.api("%s/%d/rebase" % (self.base, iid), "PUT")

    def merge(self, iid, sha, branch):
        """Squash-merge pinned to SHA; GitLab deletes the source branch itself, so `branch` is unused."""
        merged = self.api("%s/%d/merge" % (self.base, iid), "PUT",
                          [("sha", sha), ("squash", "true"), ("should_remove_source_branch", "true")])
        return {"state": merged.get("state"), "commit": merged.get("squash_commit_sha") or merged.get("merge_commit_sha"),
                "url": merged.get("web_url")}


GITHUB_RETRY_SECONDS = 3  # the wait before retrying a GitHub call that failed right after a merge


class GitHubForge:
    """Pull requests through gh, normalized to the merge-request shape land_decision reads. With a repo (a PR named by
    URL) every call names it; without one gh resolves it from the main checkout."""

    FIELDS = ("number,state,url,headRefOid,isDraft,mergeable,mergeStateStatus,statusCheckRollup,reviewDecision,"
              "mergeCommit,headRefName,author")

    def __init__(self, main_checkout, repo=None, sleep=time.sleep):
        self.main = main_checkout
        self.repo_args = ["--repo", repo] if repo else []
        self.sleep = sleep

    def find(self, branch):
        prs = run_json(["gh", "pr", "list", "--head", branch, "--state", "all", "--json", "number,state,url,headRefOid"]
                       + self.repo_args, self.main) or []
        prs.sort(key=lambda p: (p.get("state") != "MERGED", -p.get("number", 0)))
        if not prs:
            return None
        mr = github_pr_to_mr(prs[0])
        return {"iid": mr["iid"], "state": mr["state"], "url": mr["web_url"], "sha": mr["sha"]}

    def view(self, iid):
        return github_pr_to_mr(run_json(["gh", "pr", "view", str(iid), "--json", self.FIELDS] + self.repo_args,
                                        self.main)), False

    def pages(self, path):
        items, number = [], 1
        while True:
            page = run_json(["gh", "api", "repos/%s/%s?per_page=100&page=%d" % (self.api_repo(), path, number)],
                            self.main) or []
            items += page
            if len(page) < 100:
                return items
            number += 1

    def feedback(self, iid, author):
        """Reviews and comments from anyone but AUTHOR. A bot counts only when it comments on a line of the diff."""
        found = []
        for kind, path in (("review", "pulls/%d/reviews"), ("comment", "pulls/%d/comments"),
                           ("issue-comment", "issues/%d/comments")):
            for item in self.pages(path % iid):
                user = item.get("user") or {}
                if user.get("login") == author or (user.get("type") == "Bot" and kind != "comment"):
                    continue
                if kind == "review" and (item.get("state") == "PENDING" or not (
                        item.get("body") or item.get("state") == "CHANGES_REQUESTED")):
                    continue
                found.append(feedback_item(kind, item["id"], user.get("login"), item.get("body")
                                           or "Changes requested"))
        return found

    def rebase(self, iid):
        subprocess.run(["gh", "pr", "update-branch", str(iid), "--rebase"] + self.repo_args, capture_output=True,
                       text=True, cwd=self.main)

    def merge(self, iid, sha, branch):
        """Squash-merge pinned to SHA, then delete only the remote BRANCH (the PR's head as read before the merge), as
        GitLab's should_remove_source_branch does. Not gh's --delete-branch: it also deletes the local branch and the
        agent's worktree, which retire removes. Once gh pr merge succeeds nothing raises: the merge happened."""
        proc = subprocess.run(["gh", "pr", "merge", str(iid), "--squash", "--match-head-commit", sha] + self.repo_args,
                              capture_output=True, text=True, cwd=self.main)
        if proc.returncode != 0:
            raise HerdrError("gh pr merge failed: %s" % (proc.stderr or proc.stdout).strip())
        self.delete_remote_branch(branch)
        pr = self.read_merged(iid)
        return {"state": {"MERGED": "merged"}.get(pr.get("state"), pr.get("state")),
                "commit": (pr.get("mergeCommit") or {}).get("oid"), "url": pr.get("url")}

    def read_merged(self, iid):
        """The merged PR's state, url and merge commit, read once more after a short wait if the first read fails. A
        last failure is a warning, and the PR counts as merged with its commit unknown."""
        for attempt in range(2):
            try:
                return run_json(["gh", "pr", "view", str(iid), "--json", "state,url,mergeCommit"] + self.repo_args,
                                self.main) or {}
            except HerdrError as error:
                failure = error
                if attempt == 0:
                    self.sleep(GITHUB_RETRY_SECONDS)
        print("warning: merged, but could not read the merge commit of #%d: %s" % (iid, failure), file=sys.stderr,
              flush=True)
        return {"state": "MERGED"}

    def delete_remote_branch(self, branch):
        """A failed delete is retried once after a short wait, unless the branch is already gone (the repo's auto-delete
        may have removed it). The same 422 can mean either, so the ref is checked. A last failure is a warning: the
        merge happened."""
        ref = "repos/%s/git/refs/heads/%s" % (self.api_repo(), quote(branch))
        for attempt in range(2):
            proc = subprocess.run(["gh", "api", "-X", "DELETE", ref], capture_output=True, text=True, cwd=self.main)
            if proc.returncode == 0 or self.remote_branch_gone(branch):
                return
            if attempt == 0:
                self.sleep(GITHUB_RETRY_SECONDS)
        print("warning: merged, but could not delete the remote branch %s: %s"
              % (branch, (proc.stderr or proc.stdout).strip()), file=sys.stderr, flush=True)

    def remote_branch_gone(self, branch):
        """Only a 404 means gone; a failed check leaves the branch possibly there."""
        proc = subprocess.run(["gh", "api", "repos/%s/git/ref/heads/%s" % (self.api_repo(), quote(branch))],
                              capture_output=True, text=True, cwd=self.main)
        return proc.returncode != 0 and "(HTTP 404)" in proc.stderr

    def api_repo(self):
        return self.repo_args[1] if self.repo_args else "{owner}/{repo}"


def forge_for(profile):
    forges = {"gitlab": GitLabForge, "github": GitHubForge}
    if profile["forge"] not in forges:
        raise HerdrError("No forge for %s (origin %s); set \"forge\" in its profile." % (profile["main_checkout"], profile["remote"]))
    return forges[profile["forge"]](profile["main_checkout"])


def forge_for_ref(ref, cwd):
    """A forge bound to the project a parsed MR reference names (see parse_mr_ref), usable from any directory."""
    if ref["forge"] == "github":
        return GitHubForge(cwd, ref["project"])
    return GitLabForge(cwd, ref["project"], ref["host"])


def resolve_mr(forge, branch, report, cwd, forge_factory=None):
    """The agent's merge request and a forge for it: its worktree branch's, else the first one its status report
    names. The second may live in another repo (an agent working in one checkout can open its MR in another), so it
    gets a forge bound to that project. (None, forge) when neither has one."""
    mr = forge.find(branch) if branch else None
    if mr:
        return mr, forge
    ref = report_mr_ref(report)
    if not ref:
        return None, forge
    other = (forge_factory or forge_for_ref)(ref, cwd)
    viewed = other.view(ref["iid"])[0]
    return {"iid": ref["iid"], "state": viewed.get("state"), "url": viewed.get("web_url"), "sha": viewed.get("sha"),
            "ref": "%s!%d" % (ref["project"], ref["iid"]) if ref["forge"] == "gitlab" else viewed.get("web_url")}, other


def read_report(agent):
    path = status_report_path(agent) if agent else None
    if not path or not os.path.exists(path):
        return path, None
    with open(path) as handle:
        return path, parse_status_report(handle.read())


def read_json_or_none(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def work_tools_path(plugins_dir=None, skill_folders=None):
    """The launcher (scripts/work-tools) of the first installed, enabled `work` plugin that has one, or None.
    A directory marketplace is read in place, so its plugin folder wins over the install cache. Without the Claude
    Code plugin, it is the root recorded by a work skill that install-skills wrote for another agent."""
    plugins_dir = plugins_dir or os.path.expanduser("~/.claude/plugins")

    def mapping(value):
        return value if isinstance(value, dict) else {}

    installed = mapping(mapping(read_json_or_none(os.path.join(plugins_dir, "installed_plugins.json"))).get("plugins"))
    known = mapping(read_json_or_none(os.path.join(plugins_dir, "known_marketplaces.json")))
    enabled = mapping(mapping(read_json_or_none(os.path.join(os.path.dirname(plugins_dir), "settings.json")))
                      .get("enabledPlugins"))
    for key, entries in installed.items():
        if key.split("@")[0] != "work" or enabled.get(key) is False or not isinstance(entries, list):
            continue
        source = mapping(mapping(known.get(key.split("@", 1)[-1])).get("source"))
        roots = []
        if source.get("source") == "directory" and isinstance(source.get("path"), str):
            catalog = mapping(read_json_or_none(os.path.join(source["path"], ".claude-plugin", "marketplace.json")))
            plugins = catalog.get("plugins") if isinstance(catalog.get("plugins"), list) else []
            entry = next((p for p in plugins if isinstance(p, dict) and p.get("name") == "work"), {})
            if isinstance(entry.get("source"), str):
                roots.append(os.path.normpath(os.path.join(source["path"], entry["source"])))
        roots += [e.get("installPath") for e in entries if isinstance(e, dict) and isinstance(e.get("installPath"), str)]
        for root in roots:
            launcher = os.path.join(root, "scripts", "work-tools")
            if os.path.isfile(launcher):
                return launcher
    for root in installed_plugin_roots("work", skill_dirs() if skill_folders is None else skill_folders):
        launcher = os.path.join(root, "scripts", "work-tools")
        if os.path.isfile(launcher):
            return launcher
    return None


def find_target(target, agents):
    """(workspace-like dict, record) for TARGET, refusing this session's own workspace or pane."""
    return retire_target(target, agents, workspaces(), os.environ.get("HERDR_WORKSPACE_ID"),
                         os.environ.get("HERDR_PANE_ID"))


def target_agent(target, ws, record, agents):
    """The agent being retired: the child a record names, the agent TARGET names, else the workspace's first agent."""
    if record is not None:
        return find_agent(record["child"], agents)
    return find_agent(target, agents) or next((a for a in agents if a.get("workspace_id") == ws["workspace_id"]), None)


def process_info(pane):
    return herdr("pane", "process-info", "--pane", pane)["result"]["process_info"]


def close_plan(target, agents=None):
    """How retire closes TARGET, before anything closes: a child's tab or pane, or the agent's whole workspace, with
    whatever else that workspace holds that the close would kill (the blockers)."""
    agents = agent_list() if agents is None else agents
    ws, record = find_target(target, agents)
    if record is not None:
        panes = herdr("pane", "list")["result"]["panes"]
        pane = child_pane(record, agents, panes)
        argv = close_child_command(pane, panes) if pane else None
        return {"action": " ".join(argv[:2]) if argv else None, "target": argv[2] if argv else None, "blockers": [],
                "record": record}
    agent = target_agent(target, ws, None, agents)
    keep = {agent["pane_id"]} if agent else set()
    return {"action": "workspace close", "target": ws["workspace_id"], "label": ws.get("label"),
            "blockers": scope_blockers(panes_in(ws["workspace_id"]), agents, keep), "record": None}


def retire_close(target):
    """The one way retire closes an agent: a recorded child's tab or pane (its record marked retired), never the
    workspace it shares; any other agent's workspace only when nothing else alive is in it."""
    agents = agent_list()
    plan = close_plan(target, agents)
    if plan["record"] is not None:
        return close_child(plan["record"], "retire", agents)
    if plan["blockers"]:
        raise HerdrError("Not closing workspace %r (%s): it holds other live agents or processes, which `herdr "
                         "workspace close` would kill:\n%s" % (plan.get("label"), plan["target"],
                                                                "\n".join("- " + b for b in plan["blockers"])))
    herdr("workspace", "close", plan["target"], parse=False)
    queue_finish(target, "retired")
    return {"agent": target, "closed": "workspace close " + plan["target"]}


def retire_info(target):
    """Everything /herdr:retire needs to decide, as one JSON-ready dict."""
    agents = herdr("agent", "list")["result"]["agents"]
    ws, record = find_target(target, agents)
    path = ws["worktree"]["checkout_path"]
    agent = target_agent(target, ws, record, agents)
    name = agent.get("name") if agent else None
    report_path, report = read_report(name)
    reported_branch = report["fields"].get("branch", "") if report else ""
    removed = not os.path.isdir(path)
    if removed:
        # The folder is gone (the agent may have cleaned up after itself): Herdr still records the main checkout.
        main_checkout = ws["worktree"]["repo_root"]
        branch, head, porcelain, head_landed = reported_branch, None, None, None
    else:
        main_checkout = repo_root(path)
        _, branch = git(path, "branch", "--show-current")
        _, head = git(path, "rev-parse", "HEAD")
        branch = branch or reported_branch  # detached HEAD: trust the branch the agent reported
        _, porcelain = git(path, "status", "--porcelain")
    profile = project_profile(main_checkout)
    looks_like_branch = bool(branch) and " " not in branch
    mr, forge = resolve_mr(forge_for(profile), branch if looks_like_branch else None, report, main_checkout)
    viewed = forge.view(mr["iid"])[0] if mr and mr["state"] in ("opened", "merged") else {}
    by_repo = profile["retire"]["land"] == "repo"
    approval = viewed["approvals"] if mr and mr["state"] == "opened" and not by_repo else None
    if not removed:
        default = git(main_checkout, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")[1] or "origin/main"
        on_default = git(path, "merge-base", "--is-ancestor", "HEAD", default)[0] == 0
        branch_patch = merged_patch = None
        merged = merged_commit(viewed)
        if not on_default and merged and head != (mr or {}).get("sha"):
            if git(path, "cat-file", "-e", merged + "^{commit}")[0] != 0:
                git(main_checkout, "fetch", "-q", "origin", merged)
            branch_patch, merged_patch = branch_patch_id(path, default), commit_patch_id(path, merged)
        head_landed = head_landed_how(head, (mr or {}).get("sha"), on_default, branch_patch, merged_patch)
    close = dict(close_plan(target, agents), record=agent_record_path(record["child"]) if record else None)
    checks = retire_checks(
        agent.get("agent_status", "unknown") if agent else "gone",
        porcelain, mr["state"] if mr else None, head_landed, report, worktree_removed=removed, approval=approval,
        land_mode=profile["retire"]["land"], report_expected=profile["spawn"]["brief"],
    )
    checks.append({"check": "close", "ok": not close["blockers"], "detail": (
        "%s %s" % (close["action"], close["target"]) if close["action"] else "nothing left to close"
    ) if not close["blockers"] else "the workspace holds other live agents or processes:\n" + "\n".join(
        close["blockers"])})
    return {
        "profile": profile["name"] or "(defaults)",
        "forge": profile["forge"],
        "workspace_id": ws["workspace_id"],
        "label": ws.get("label"),
        "agent": name or (agent["pane_id"] if agent else None),
        "agent_status": agent.get("agent_status", "unknown") if agent else "gone",
        "worktree": path,
        "worktree_removed": removed,
        "main_checkout": main_checkout,
        "branch": branch or None,
        "head": head,
        "mr": {"iid": mr["iid"], "state": mr["state"], "url": mr["url"], "ref": mr.get("ref")} if mr else None,
        "report_path": report_path,
        "report": report,
        "followups": report_followups(report),
        "land": profile["retire"]["land"],
        "branch_cleanup": profile["retire"]["branch_cleanup"],
        "worktree_remove": profile["worktree"].get("remove"),
        "work_tools": work_tools_path(),
        "parent": record.get("parent") if record else None,
        "close": close,
        "checks": checks,
    }


def land_loop(forge, iid, timeout_seconds, poll_seconds=20, sleep=time.sleep, max_errors=5):
    """Poll the MR until it can merge; rebase once per head when it is behind; merge pinned to the head commit.

    A forge error while polling (a network blip, a 5xx) is retried up to `max_errors` times in a row.
    """
    deadline = time.time() + timeout_seconds
    rebased_from, errors = None, 0
    while True:
        try:
            mr, rebasing = forge.view(iid)
            errors = 0
        except HerdrError as error:
            errors += 1
            if errors >= max_errors:
                raise
            mr, rebasing = None, False
            decision = {"action": "wait", "reason": "forge error, retrying: %s" % str(error).splitlines()[-1][:120]}
        if mr is not None:
            decision = {"action": "wait", "reason": "rebase in progress"} if rebasing else land_decision(mr)
            if decision["action"] == "done":
                return {"iid": iid, "state": "merged", "url": mr.get("web_url"), "already_merged": True}
            if decision["action"] == "stop":
                raise HerdrError("Not landing !%d: %s." % (iid, decision["reason"]))
            if decision["action"] == "merge":
                merged = forge.merge(iid, mr["sha"], mr.get("source_branch"))
                return dict(merged, iid=iid, url=merged.get("url") or mr.get("web_url"),
                            rebased=rebased_from is not None)
            if decision["action"] == "rebase" and rebased_from != mr["sha"]:
                forge.rebase(iid)
                rebased_from = mr["sha"]
        if time.time() > deadline:
            raise HerdrError("Gave up on !%d after %d minutes: %s." % (iid, timeout_seconds // 60, decision["reason"]))
        print("!%d: %s" % (iid, decision["reason"]), file=sys.stderr, flush=True)
        sleep(poll_seconds)


def agent_profile(target):
    """The resolved profile of the repo an agent's worktree belongs to (the agent named as retire-info takes it)."""
    ws = find_target(target, agent_list())[0]
    path = ws["worktree"]["checkout_path"]
    return project_profile(repo_root(path) if os.path.isdir(path) else ws["worktree"]["repo_root"])


def cwd_profile():
    """The resolved profile of the repo the helper runs in, or None outside a git repository. Only "not a repository"
    means no profile: a profile that can't be read or fails validation raises, so `land --mr` stops rather than
    merging past a repo whose file was meant to forbid it."""
    try:
        main = repo_root(os.getcwd())
    except HerdrError:
        return None
    return project_profile(main)


def refuse_repo_land(profile, what):
    """Refuse to merge for a repo whose profile hands merging to its own process (retire.land: repo). Checked before any
    forge call, so no rebase, merge or branch delete can happen on that repo's MRs from here."""
    if profile and profile["retire"]["land"] == "repo":
        source = (profile.get("sources") or {}).get("overlay") or (profile.get("sources") or {}).get("repo")
        raise HerdrError(
            "Not landing %s: %s merges through its own process (retire.land: repo%s), so this helper never merges, "
            "rebases or deletes branches there. Land it the repository's way, then run /herdr:retire to clean up."
            % (what, profile.get("main_checkout") or "this repo", ", in %s" % source if source else ""))


def land(target, timeout_minutes=30, poll_seconds=20, mr=None):
    """Merge a validated MR or PR: rebase when it is behind, wait for the head pipeline, then squash-merge pinned to that
    commit. The MR is the agent's (its worktree branch's, else the one its status report names) or the one `mr` names
    by URL or `group/project!iid`, which may live in any repo.

    Refused for a repo whose profile sets retire.land to "repo": the agent's repo, or for --mr the repo the helper runs
    in. Two routes can't be traced to a profile: --mr run from outside that repo's checkout, and an agent whose status
    report names an MR in another repo (only the agent's own repo is checked). Name such an MR from its checkout."""
    if mr is not None:
        refuse_repo_land(cwd_profile(), mr)
        ref = parse_mr_ref(mr)
        return land_loop(forge_for_ref(ref, os.getcwd()), ref["iid"], timeout_minutes * 60, poll_seconds)
    if not target:
        raise HerdrError("Name the agent whose MR to land, or the MR itself with --mr <url or group/project!iid>.")
    refuse_repo_land(agent_profile(target), "%s's MR" % target)
    info = retire_info(target)
    if not info["mr"]:
        raise HerdrError("No merge request found for %s, and the agent's status report names none; pass it with "
                         "--mr <url or group/project!iid>." % info["branch"])
    ref = info["mr"]["ref"] and parse_mr_ref(info["mr"]["ref"])
    forge = forge_for_ref(ref, info["main_checkout"]) if ref else forge_for(project_profile(info["main_checkout"]))
    landed = land_loop(forge, info["mr"]["iid"], timeout_minutes * 60, poll_seconds)
    if not ref:
        queue_finish(target, "merged")
    return landed


REBASE_REQUEST = (
    "Your MR now conflicts with its target branch after other merges. Rebase on the target branch, resolve the "
    "conflicts keeping both sides, rerun the checks your brief names, force-push with lease, wait for the pipeline, "
    "and rewrite your status report (state mr-open, pipeline passed, 'ready to land')."
)


def ask_to_rebase(agent, message):
    """The one message land and watch send an agent, as a file plus pointer like any other."""
    return deliver(agent, text=message, topic="rebase request", timeout_seconds=120)


def watch_loop(agents, land_fn, ask_fn, report_fn, max_seconds, poll_seconds=120, sleep=time.sleep, now=time.time):
    """Land the first agent whose report says it is ready, then return. A conflicting MR's agent is asked once to
    rebase; any other refusal (a running pipeline, a missing approval) is retried on the next poll."""
    asked = set()
    deadline = now() + max_seconds
    while now() < deadline:
        for agent in agents:
            if not report_ready(report_fn(agent)):
                continue
            try:
                return {"landed": agent, "result": land_fn(agent)}
            except HerdrError as error:
                print("%s: %s" % (agent, str(error).splitlines()[-1]), file=sys.stderr, flush=True)
                if "conflicts" in str(error) and agent not in asked:
                    ask_fn(agent, REBASE_REQUEST)
                    asked.add(agent)
        sleep(poll_seconds)
    raise HerdrError("Nothing landed in %.1f hours." % (max_seconds / 3600.0))


def refuse_repo_land_all(agents):
    """Refuse a batch before landing any of it when one agent's repo merges through its own process."""
    for agent in agents:
        refuse_repo_land(agent_profile(agent), "%s's MR" % agent)


def watch(agents, max_hours=4.0, poll_seconds=120):
    refuse_repo_land_all(agents)
    return watch_loop(
        agents, land, ask_to_rebase,
        lambda agent: read_report(agent)[1], max_hours * 3600, poll_seconds)


def land_queue(agents, land_fn, ask_fn, max_seconds, poll_seconds=300, sleep=time.sleep, now=time.time,
               queue_state=lambda agent: None):
    """Land each agent's MR in the given order. A conflicting MR's agent is asked once to rebase and retried after the
    others until the deadline, and so is one in the MR queue that is waiting for its turn or its approval; any other
    refusal fails that agent. One result per agent, in the given order."""
    results, pending, asked = {}, list(agents), set()
    deadline = now() + max_seconds
    while pending:
        for agent in list(pending):
            queued = queue_state(agent)
            if queued not in (None, REVIEW):
                results[agent] = {"agent": agent, "result": "queued", "detail": "%s in the MR queue" % queued}
                continue
            try:
                landed = land_fn(agent)
            except HerdrError as error:
                reason = str(error).splitlines()[-1]
                if queued and "approval" in reason:
                    results[agent] = {"agent": agent, "result": "queued", "detail": reason}
                    continue
                if "conflicts" not in reason:
                    results[agent] = {"agent": agent, "result": "failed", "detail": reason}
                    pending.remove(agent)
                    continue
                if agent not in asked:
                    ask_fn(agent, REBASE_REQUEST)
                    asked.add(agent)
                results[agent] = {"agent": agent, "result": "conflict",
                                  "detail": "asked to rebase; still conflicts: %s" % reason}
                continue
            commit = (landed.get("commit") or "")[:8]
            results[agent] = {"agent": agent, "result": "merged", "detail": "!%s %s%s" % (
                landed.get("iid"), "was already merged" if landed.get("already_merged") else "merged",
                " as " + commit if commit else "")}
            pending.remove(agent)
        if not pending or now() >= deadline:
            break
        print("waiting on %s" % ", ".join(pending), file=sys.stderr, flush=True)
        sleep(poll_seconds)
    return [results[agent] for agent in agents]


def format_land_results(results):
    return "\n".join("%s: %s (%s)" % (r["agent"], r["result"], r["detail"]) for r in results)


def land_several(agents, timeout_minutes=30, max_hours=3.0, poll_seconds=300):
    refuse_repo_land_all(agents)
    return land_queue(
        agents, lambda agent: land(agent, timeout_minutes),
        ask_to_rebase, max_hours * 3600, poll_seconds, queue_state=queue_state)


def update_main(path):
    """Fast-forward the main checkout to its remote default branch. Files that differ from HEAD only by JSON key
    order are restored first; any other local change stops the update."""
    main = repo_root(path)
    if git(main, "fetch", "-q", "origin")[0] != 0:
        raise HerdrError("git fetch failed in %s" % main)
    default = git(main, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")[1] or "origin/main"
    branch = git(main, "branch", "--show-current")[1]
    if "origin/" + branch != default:
        raise HerdrError("%s is on %s, not %s; not updating it." % (main, branch or "a detached HEAD", default))
    restored, blocking = [], []
    # Not git(): its strip() would eat the leading space of the first porcelain line's status column.
    porcelain = subprocess.run(["git", "-C", main, "status", "--porcelain"], capture_output=True, text=True).stdout
    for line in porcelain.splitlines():
        status, name = line[:2], line[3:]
        if status.strip() == "M" and name.endswith(".json"):
            head = subprocess.run(["git", "-C", main, "show", "HEAD:" + name], capture_output=True, text=True).stdout
            with open(os.path.join(main, name)) as handle:
                if json_only_reordered(head, handle.read()):
                    restored.append(name)
                    continue
        blocking.append(line)
    if blocking:
        raise HerdrError("Local changes in %s; not updating it:\n%s" % (main, "\n".join(blocking)))
    for name in restored:
        git(main, "restore", name)
    old = git(main, "rev-parse", "HEAD")[1]
    code, out = git(main, "merge", "--ff-only", "-q", default)
    if code != 0:
        raise HerdrError("Can't fast-forward %s to %s: %s" % (main, default, out))
    new = git(main, "rev-parse", "HEAD")[1]
    changed = git(main, "diff", "--name-only", old, new)[1].splitlines() if old != new else []
    profile = project_profile(main)
    return {"main_checkout": main, "from": old, "to": new, "commits": len(git(main, "rev-list", old + ".." + new)[1].split()),
            "restored": restored, "restart_needed": restart_relevant(changed, profile["restart_on"]),
            "facts_changed": facts_changed(changed, profile["planning"])}


# A dev server prints one of these when it is ready to serve; a profile's dev_server.ready overrides it.
GENERIC_SERVER_READY = r"(?i)(listening on|ready (in|on)|started server|running on|local:\s+http|waiting on|now listening)"


def main_server_state_path(main):
    return os.path.join(os.path.expanduser("~"), ".cache", "herdr", "main-server", os.path.basename(main) + ".json")


def main_server_pane(main):
    """The pane recorded as running this repo's main dev server, if it still exists."""
    state_path = main_server_state_path(main)
    if not os.path.exists(state_path):
        return None
    with open(state_path) as handle:
        pane = json.load(handle).get("pane_id")
    try:
        herdr("pane", "get", pane)
    except HerdrError:
        return None
    return pane


def main_server(path, action, command=None, timeout_seconds=180):
    """Run the main checkout's dev server in a Herdr pane labelled "main dev server", so it can be restarted after a
    merge. The command and its ready line come from the project's profile (`dev_server`); --command overrides."""
    main = repo_root(path)
    pane = main_server_pane(main)
    server = project_profile(main)["dev_server"] or {}
    command = command or server.get("command")
    if action == "status":
        return {"main_checkout": main, "pane_id": pane, "running_in_herdr": pane is not None, "command": command}
    if not command:
        raise HerdrError("No dev server is configured for %s: add dev_server to its profile or pass --command." % main)
    ready_pattern = server.get("ready") or GENERIC_SERVER_READY
    if pane is None:
        ws = parent_workspace(main, create=True)
        anchor = herdr("pane", "list", "--workspace", ws["workspace_id"])["result"]["panes"][0]["pane_id"]
        pane = herdr("pane", "split", anchor, "--direction", "down", "--ratio", "0.3", "--cwd", main, "--no-focus")[
            "result"]["pane"]["pane_id"]
        herdr("pane", "rename", pane, "main dev server", parse=False)
        os.makedirs(os.path.dirname(main_server_state_path(main)), exist_ok=True)
        with open(main_server_state_path(main), "w") as handle:
            json.dump({"pane_id": pane, "command": command}, handle)
    elif action == "restart":
        herdr("pane", "send-keys", pane, "ctrl+c", parse=False)
        time.sleep(2)
    herdr("pane", "run", pane, command, parse=False)
    ready = subprocess.run(
        ["herdr", "pane", "wait-output", pane, "--regex", ready_pattern, "--source", "recent",
         "--timeout", str(timeout_seconds * 1000)],
        capture_output=True, text=True,
    ).returncode == 0
    return {"main_checkout": main, "pane_id": pane, "command": command, "ready": ready}


def prompt_and_confirm(name, prompt, sleep=time.sleep, timeout_seconds=30, poll_seconds=2):
    """Send the prompt, then wait (bounded) for the agent to start working or ask something. Returns its status, which
    is `idle` if the agent finished a short prompt before the first read; the caller reports `prompted` to settle that."""
    herdr("agent", "prompt", name, prompt)
    status = agent_status(name)
    for _ in range(int(timeout_seconds / poll_seconds)):
        if status in ("working", "blocked"):
            break
        sleep(poll_seconds)
        status = agent_status(name)
    return status


def pending_prompt_path(agent, home=None):
    """Where launch keeps a prompt it could not send because the agent stopped at the folder-trust prompt."""
    folder = os.path.join(home or os.path.expanduser("~"), ".cache", "herdr", "pending-prompt")
    return os.path.join(folder, agent_file_name(agent) + ".txt")


def send_prompt(name, prompt=None, timeout_seconds=600, poll_seconds=3, sleep=time.sleep):
    """Finish a launch that stopped at the folder-trust prompt: wait (bounded) until the prompt is answered and the
    agent is idle or done, then send the prompt (by default the one launch saved) and confirm the agent started
    working. A working or blocked agent is waited for: a prompt sent to a blocked one would answer its question."""
    saved = pending_prompt_path(name)
    if prompt is None:
        if not os.path.exists(saved):
            raise HerdrError("No saved prompt for %s (%s); pass --prompt or --prompt-file." % (name, saved))
        with open(saved) as handle:
            prompt = handle.read()
    polls = int(timeout_seconds / poll_seconds)
    for attempt in range(polls + 1):
        screen = herdr("agent", "read", name, "--source", "visible", "--lines", "60", parse=False)
        status = agent_status(name)
        if not has_trust_prompt(screen) and status in STOPPED:
            break
        if attempt == polls:
            raise HerdrError(
                "Waited %gs for %s to clear the folder-trust prompt and be idle or done (status: %s, trust prompt %s); "
                "the prompt was not sent%s." % (timeout_seconds, name, status,
                                                 "showing" if has_trust_prompt(screen) else "gone",
                                                 ", it is still saved at " + saved if os.path.exists(saved) else ""))
        sleep(poll_seconds)
    status = prompt_and_confirm(name, prompt, sleep)
    if os.path.exists(saved):
        os.remove(saved)
    return {"agent": name, "status": status, "prompted": True}


# A just-created workspace's pane may not have its shell yet; herdr then refuses `agent start` with agent_pane_busy.
PANE_BUSY_TIMEOUT = 30


def start_agent(name, kind, pane, sleep=time.sleep, busy_timeout_seconds=PANE_BUSY_TIMEOUT):
    """`herdr agent start`, retrying a busy pane with backoff until its shell is available or the timeout passes."""
    delay, waited = 0.5, 0.0
    while True:
        try:
            herdr("agent", "start", name, "--kind", kind, "--pane", pane, "--timeout", "60000")
            return
        except HerdrError as error:
            if "agent_pane_busy" not in str(error):
                raise
            if waited >= busy_timeout_seconds:
                raise HerdrError(
                    "The new pane %s for agent %s was not ready: its shell did not become available within %gs "
                    "(herdr: agent_pane_busy). Start it by hand once it is: `herdr agent start %s --kind %s --pane %s "
                    "--timeout 60000`." % (pane, name, busy_timeout_seconds, name, kind, pane))
            step = min(delay, busy_timeout_seconds - waited)
            sleep(step)
            waited += step
            delay = min(delay * 2, 5)


def launch(path, label, name, kind, prompt, sleep=time.sleep, busy_timeout_seconds=PANE_BUSY_TIMEOUT):
    path = os.path.abspath(os.path.expanduser(path))
    # --cwd on the main checkout: Herdr reuses the repo's parent workspace (even one that has not reported worktree
    # info yet) or creates it, so the helper never re-lists for it.
    opened = herdr(
        "worktree", "open", "--cwd", repo_root(path), "--path", path, "--label", label, "--no-focus"
    )["result"]
    pane = opened["root_pane"]["pane_id"]
    summary = {"workspace_id": opened["workspace"]["workspace_id"], "pane_id": pane, "agent": name, "label": label}
    if opened.get("already_open"):
        summary["note"] = "The worktree already had a workspace; reused it."
    return start_and_prompt(name, kind, pane, prompt, summary, sleep, busy_timeout_seconds)


def start_and_prompt(name, kind, pane, prompt, summary, sleep=time.sleep, busy_timeout_seconds=PANE_BUSY_TIMEOUT):
    """Start the agent in PANE; at a folder-trust prompt save the prompt for send-prompt, otherwise send it and confirm
    the agent started working. Returns SUMMARY with the outcome added."""
    start_error = None
    try:
        start_agent(name, kind, pane, sleep, busy_timeout_seconds)
    except HerdrError as error:
        # Herdr refuses an agent that blocks during startup, as it does at the folder-trust prompt.
        if "agent_not_ready" not in str(error):
            raise
        start_error = error
    screen = herdr("agent", "read", name, "--source", "visible", "--lines", "60", parse=False)
    if start_error is not None and not has_trust_prompt(screen):
        raise start_error
    if has_trust_prompt(screen):
        saved = pending_prompt_path(name)
        os.makedirs(os.path.dirname(saved), exist_ok=True)
        with open(saved, "w") as handle:
            handle.write(prompt)
        summary.update(status="blocked", trust_prompt=True, prompted=False, next=(
            "The person running the session must answer the folder-trust prompt in that pane. Run "
            "`herdr_tools.py send-prompt --name %s` in the background now: it sends the saved prompt as soon as "
            "they have." % name))
        return summary
    summary.update(status=prompt_and_confirm(name, prompt, sleep), trust_prompt=False, prompted=True)
    return summary


def agent_list():
    return herdr("agent", "list")["result"]["agents"]


def find_agent(name, agents):
    return next((a for a in agents if a.get("name") == name), None)


def locate_record(record, agents=None):
    """The agent a record names, found by name (pane ids change when a pane moves to another workspace); its new ids
    are saved to the record. None when no agent has that name: nothing acts on a recorded id that may be stale."""
    agent = find_agent(record["child"], agent_list() if agents is None else agents)
    if agent is None:
        return None
    where = {key: agent.get(key) for key in ("workspace_id", "tab_id", "pane_id")}
    if any(record.get(key) != value for key, value in where.items()):
        record.update(update_record(record["child"], "located", **where))
    return agent


def child_pane_command(layout, parent_agent, path, label):
    """The herdr call that opens a child's pane: a labelled tab in the parent's workspace, or a split of its pane."""
    if layout == "workspace":
        return ("tab", "create", "--workspace", parent_agent["workspace_id"], "--cwd", path, "--label", label,
                "--no-focus")
    if layout == "shared":
        return ("pane", "split", parent_agent["pane_id"], "--direction", "right", "--cwd", path, "--no-focus")
    raise HerdrError("The layout must be workspace or shared, not %r." % layout)


def child_number(name, parent, records):
    match = re.match(re.escape(parent) + r"-(\d+)-", name)
    return int(match.group(1)) if match else next_child_n(parent, records)


def launch_child(path, name, kind, prompt, parent, key, topic, layout="workspace", sleep=time.sleep,
                 busy_timeout_seconds=PANE_BUSY_TIMEOUT):
    """launch for a child of a running, named parent: open its pane by LAYOUT next to the parent, start the agent as
    launch does, and write its record."""
    if layout not in LAYOUTS:
        raise HerdrError("The layout must be workspace or shared, not %r." % layout)
    if not AGENT_NAME.match(name):
        raise HerdrError("%r is not a Herdr agent name." % name)
    existing = read_record(name)
    if existing and existing.get("state") == "live":
        raise HerdrError("%s already has a live record (%s); pick another name, or retire it first."
                         % (name, agent_record_path(name)))
    parent_agent = find_agent(parent, agent_list())
    if parent_agent is None:
        raise HerdrError("No agent named %r: --parent must be a running, named agent." % parent)
    path = os.path.abspath(os.path.expanduser(path))
    main = repo_root(path)
    n = child_number(name, parent, list_records())
    label = child_label(n, key, topic)
    opened = herdr(*child_pane_command(layout, parent_agent, path, label))["result"]
    pane = opened.get("root_pane") or opened["pane"]
    record = {"child": name, "parent": parent, "n": n, "key": key, "label": label, "layout": layout,
              "workspace_id": pane["workspace_id"], "tab_id": pane["tab_id"], "pane_id": pane["pane_id"],
              "worktree": path, "branch": git(path, "branch", "--show-current")[1] or None, "main_checkout": main,
              "spawned_at": now_stamp(), "state": "live", "history": []}
    summary = {"workspace_id": pane["workspace_id"], "tab_id": pane["tab_id"], "pane_id": pane["pane_id"],
               "agent": name, "label": label, "parent": parent, "layout": layout}
    summary = start_and_prompt(name, kind, pane["pane_id"], prompt, summary, sleep, busy_timeout_seconds)
    record["history"].append({"at": record["spawned_at"], "event": "spawned"})
    write_record(record)
    summary["record"] = agent_record_path(name)
    return summary


def need_record(child):
    record = read_record(child)
    if record is None:
        raise HerdrError("No record for %s in %s; only children launched with --parent, or adopted, have one."
                         % (child, os.path.dirname(agent_record_path(child))))
    return record


def child_where(record, agent, parent_agent):
    """Where a child sits: as a tab or pane beside its parent, in its own workspace, or gone."""
    if agent is None:
        return "gone"
    if parent_agent is None or agent.get("workspace_id") != parent_agent.get("workspace_id"):
        return "own workspace"
    if agent.get("tab_id") == parent_agent.get("tab_id"):
        return "pane in the parent's tab"
    return "tab " + record.get("label", "")


def report_age_minutes(agent, now=None):
    path = status_report_path(agent)
    if not os.path.exists(path):
        return None
    return int(((now or time.time()) - os.path.getmtime(path)) // 60)


def children(parent, now=None):
    """Each recorded child of PARENT: where it is, its worktree, its pane state, and its status report's state and
    age."""
    agents = agent_list()
    parent_agent = find_agent(parent, agents)
    rows = []
    for record in [r for r in list_records() if r.get("parent") == parent]:
        agent = locate_record(record, agents)
        report = read_report(record["child"])[1]
        rows.append({"child": record["child"], "state": record.get("state"),
                     "where": child_where(record, agent, parent_agent),
                     "pane": agent.get("agent_status", "unknown") if agent else "gone",
                     "report": report["fields"].get("state") if report else None,
                     "report_age_minutes": report_age_minutes(record["child"], now),
                     "worktree": record.get("worktree")})
    return rows


def format_children(rows):
    if not rows:
        return "No recorded children."
    cols = [("CHILD", "child"), ("RECORD", "state"), ("WHERE", "where"), ("PANE", "pane"), ("REPORT", "report"),
            ("AGE", "report_age_minutes"), ("WORKTREE", "worktree")]
    def cell(row, key):
        value = row[key]
        return "-" if value is None else "%dm" % value if key == "report_age_minutes" else str(value)
    table = [[head for head, _ in cols]] + [[cell(r, key) for _, key in cols] for r in rows]
    widths = [max(len(line[i]) for line in table) for i in range(len(cols) - 1)]
    return "\n".join("  ".join(v.ljust(w) for v, w in zip(line[:-1], widths)) + "  " + line[-1] for line in table)


def located_child(child, agents=None):
    """A child's record and its running agent; refuses one with no record or no running agent."""
    record = need_record(child)
    agent = locate_record(record, agents)
    if agent is None:
        raise HerdrError("%s is not running (no agent by that name in `herdr agent list`)." % child)
    return record, agent


def pop_in_command(record, agent, parent_agent):
    """The move that puts a child back beside its parent: a new tab in the parent's workspace, or a split of the
    parent's pane in its tab (Herdr needs both --tab and --target-pane for that)."""
    if record.get("layout") == "shared":
        return ("pane", "move", agent["pane_id"], "--tab", parent_agent["tab_id"], "--split", "right",
                "--target-pane", parent_agent["pane_id"], "--no-focus")
    return ("pane", "move", agent["pane_id"], "--new-tab", "--workspace", parent_agent["workspace_id"], "--label",
            record.get("label", record["child"]), "--no-focus")


def record_move(child, event, moved):
    pane = moved["move_result"]["pane"]
    return update_record(child, event, workspace_id=pane["workspace_id"], tab_id=pane["tab_id"],
                         pane_id=pane["pane_id"])


def pop_out(child):
    """Move a child to a workspace of its own, labelled like its tab, keeping its record."""
    agents = agent_list()
    record, agent = located_child(child, agents)
    parent_agent = find_agent(record.get("parent"), agents)
    if parent_agent is None or agent["workspace_id"] != parent_agent["workspace_id"]:
        raise HerdrError("%s is already in its own workspace; pop-in puts it back." % child)
    moved = herdr("pane", "move", agent["pane_id"], "--new-workspace", "--label", record.get("label", child),
                  "--no-focus")["result"]
    return record_move(child, "pop-out", moved)


def pop_in(child):
    """Put a popped-out child back beside its parent, by its record's layout. Herdr removes the workspace it leaves
    when nothing else is in it."""
    agents = agent_list()
    record, agent = located_child(child, agents)
    parent_agent = find_agent(record.get("parent"), agents)
    if parent_agent is None:
        raise HerdrError("%s's parent %s is not running; there is nothing to pop in beside." % (child, record.get("parent")))
    if agent["workspace_id"] == parent_agent["workspace_id"]:
        raise HerdrError("%s is already beside its parent." % child)
    return record_move(child, "pop-in", herdr(*pop_in_command(record, agent, parent_agent))["result"])


def child_finished(record, report):
    """A child may be collapsed once it is retired, or its report says merged with safe_to_retire: yes."""
    fields = report["fields"] if report else {}
    return record.get("state") == "retired" or (fields.get("state") == "merged" and fields.get("safe_to_retire") == "yes")


def path_within(path, folder):
    path, folder = os.path.normcase(os.path.normpath(path or "")), os.path.normcase(os.path.normpath(folder or ""))
    try:
        return bool(path) and bool(folder) and os.path.commonpath([path, folder]) == folder
    except ValueError:  # different drives on Windows
        return False


def close_child_command(pane_id, panes):
    """Close a child's tab when its pane is the only one in it, else just its pane: never anything wider."""
    tab = next(p["tab_id"] for p in panes if p["pane_id"] == pane_id)
    alone = [p["pane_id"] for p in panes if p["tab_id"] == tab] == [pane_id]
    return ("tab", "close", tab) if alone else ("pane", "close", pane_id)


def child_pane(record, agents, panes):
    """The pane a child occupies: its agent's, found by name; else, for an agent that exited, its recorded pane only
    while that pane still sits in the child's worktree and hosts no other agent. None when there is none."""
    agent = locate_record(record, agents)
    if agent is not None:
        return agent["pane_id"]
    pane = next((p for p in panes if p["pane_id"] == record.get("pane_id")), None)
    hosted = {a.get("pane_id") for a in agents}
    if pane and pane["pane_id"] not in hosted and path_within(pane.get("cwd"), record.get("worktree")):
        return pane["pane_id"]
    return None


def close_child(record, event, agents=None):
    """Close a child's tab or pane and mark its record retired. Refuses the pane this session runs in."""
    agents = agent_list() if agents is None else agents
    panes = herdr("pane", "list")["result"]["panes"]
    pane = child_pane(record, agents, panes)
    if pane is not None and pane == os.environ.get("HERDR_PANE_ID"):
        raise HerdrError("%s runs in this pane; close it from another one." % record["child"])
    argv = close_child_command(pane, panes) if pane is not None else None
    if argv:
        herdr(*argv, parse=False)
    update_record(record["child"], event, state="retired")
    queue_finish(record["child"], "retired")
    return {"child": record["child"], "closed": " ".join(argv[:2]) + " " + argv[2] if argv else None}


def collapse(child):
    """Close a finished child's tab or pane, keeping its record (marked retired)."""
    record = need_record(child)
    report = read_report(child)[1]
    if not child_finished(record, report):
        fields = report["fields"] if report else {}
        raise HerdrError("%s is not finished: its record is %s and its report says state %s, safe_to_retire %s. "
                         "Collapse waits for a retired record, or a merged report with safe_to_retire: yes."
                         % (child, record.get("state"), fields.get("state", "(none)"),
                            fields.get("safe_to_retire", "(none)")))
    return close_child(record, "collapse")


def panes_in(workspace_id):
    return herdr("pane", "list", "--workspace", workspace_id)["result"]["panes"]


def scope_blockers(panes, agents, keep):
    hosted = {a.get("pane_id") for a in agents}
    infos = {p["pane_id"]: process_info(p["pane_id"]) for p in panes
             if p["pane_id"] not in keep and p["pane_id"] not in hosted}
    return close_blockers(panes, agents, infos, keep)


def parent_close_command(parent_agent, panes, agents):
    """Close a parent's workspace when nothing else alive is in it; in a shared workspace, only its tab; refuse when its
    own tab holds anything else alive. Returns (argv, blockers)."""
    keep = {parent_agent["pane_id"]}
    if not scope_blockers(panes, agents, keep):
        return ("workspace", "close", parent_agent["workspace_id"]), []
    tab_blockers = scope_blockers([p for p in panes if p["tab_id"] == parent_agent["tab_id"]], agents, keep)
    if tab_blockers:
        return None, tab_blockers
    return ("tab", "close", parent_agent["tab_id"]), []


def rehome_children(records, agents):
    """Move each child to the "Orphaned agents" workspace, a tab each (the first move creates the workspace), mark its
    record rehomed, and return the notice for the caller to relay to the owner."""
    orphans = next((w["workspace_id"] for w in workspaces() if w.get("label") == ORPHAN_WORKSPACE_LABEL), None)
    for record in records:
        agent = find_agent(record["child"], agents)
        label = record.get("label", record["child"])
        if orphans is None:
            moved = herdr("pane", "move", agent["pane_id"], "--new-workspace", "--label", ORPHAN_WORKSPACE_LABEL,
                          "--tab-label", label, "--no-focus")["result"]
            orphans = moved["move_result"]["pane"]["workspace_id"]
        else:
            moved = herdr("pane", "move", agent["pane_id"], "--new-tab", "--workspace", orphans, "--label", label,
                          "--no-focus")["result"]
        pane = moved["move_result"]["pane"]
        update_record(record["child"], "rehome", state="rehomed", workspace_id=pane["workspace_id"],
                      tab_id=pane["tab_id"], pane_id=pane["pane_id"])
    names = ", ".join(r["child"] for r in records)
    return ("%s was closed with %d live child%s: %s. They now run in the %r workspace with no parent; each still needs "
            "someone to answer its gates and retire it (/herdr:status flags them as orphans)."
            % (records[0]["parent"], len(records), "" if len(records) == 1 else "ren", names, ORPHAN_WORKSPACE_LABEL))


def close_parent(parent, rehome=False):
    """Close a parent agent. Refuses while it has live children, unless REHOME moves them to the "Orphaned
    agents" workspace first; never closes the pane this session runs in or anything else alive."""
    agents = agent_list()
    parent_agent = find_agent(parent, agents)
    if parent_agent is None:
        raise HerdrError("No agent named %r." % parent)
    if parent_agent["pane_id"] == os.environ.get("HERDR_PANE_ID"):
        raise HerdrError("%s runs in this pane, the one this session runs in; close it from another one." % parent)
    live = [r for r in list_records() if r.get("parent") == parent and r.get("state") == "live"
            and locate_record(r, agents) is not None]
    notice = None
    if live and not rehome:
        raise HerdrError("%s has live children: %s. Retire or collapse them first, or pass --rehome to move them to the "
                         "%r workspace." % (parent, ", ".join(r["child"] for r in live), ORPHAN_WORKSPACE_LABEL))
    if live:
        notice = rehome_children(live, agents)
        agents = agent_list()
        parent_agent = find_agent(parent, agents)
    argv, blockers = parent_close_command(parent_agent, panes_in(parent_agent["workspace_id"]), agents)
    if argv is None:
        raise HerdrError("Not closing %s: its tab holds other live agents or processes:\n%s"
                         % (parent, "\n".join("- " + b for b in blockers)))
    herdr(*argv, parse=False)
    return {"parent": parent, "closed": " ".join(argv), "rehomed": [r["child"] for r in live], "notice": notice}


def adopt(parent, name, key=None, topic=None, layout="workspace"):
    """Write a record for an agent spawned before records existed, so status groups it and consolidate can move it."""
    if layout not in LAYOUTS:
        raise HerdrError("The layout must be workspace or shared, not %r." % layout)
    agents = agent_list()
    agent = find_agent(name, agents)
    if agent is None:
        raise HerdrError("No agent named %r." % name)
    if not AGENT_NAME.match(parent) or find_agent(parent, agents) is None:
        raise HerdrError("No agent named %r: --parent must be a running, named agent." % parent)
    existing = read_record(name)
    if existing and existing.get("state") == "live":
        raise HerdrError("%s already has a live record (%s)." % (name, agent_record_path(name)))
    ws = next((w for w in workspaces() if w["workspace_id"] == agent.get("workspace_id")), {})
    tree = ws.get("worktree") or {}
    if tree.get("is_linked_worktree"):
        worktree, main = tree["checkout_path"], tree["repo_root"]
    else:
        code, worktree = git(agent.get("cwd") or ".", "rev-parse", "--show-toplevel")
        if code != 0:
            raise HerdrError("%s's folder %s is not in a git checkout; nothing to record." % (name, agent.get("cwd")))
        main = repo_root(worktree)
    n = next_child_n(parent, list_records())
    label = child_label(n, key, topic or ws.get("label", name)) if key else "%d %s" % (n, topic or ws.get("label", name))
    stamp = now_stamp()
    return write_record({
        "child": name, "parent": parent, "n": n, "key": key, "label": label, "layout": layout,
        "workspace_id": agent.get("workspace_id"), "tab_id": agent.get("tab_id"), "pane_id": agent.get("pane_id"),
        "worktree": worktree, "branch": git(worktree, "branch", "--show-current")[1] or None, "main_checkout": main,
        "spawned_at": stamp, "state": "live", "history": [{"at": stamp, "event": "adopted"}]})


def consolidate(dry_run=False):
    """Move each live child that sits outside its parent's workspace back beside it, by its record's layout. A
    workspace a move empties is removed by Herdr; one still holding panes is kept and listed."""
    agents = agent_list()
    labels = {w["workspace_id"]: w.get("label", w["workspace_id"]) for w in workspaces()}
    moves, skipped = [], []
    for record in [r for r in list_records() if r.get("state") == "live"]:
        agent = locate_record(record, agents)
        parent_agent = find_agent(record.get("parent"), agents)
        if agent is None or parent_agent is None:
            skipped.append({"child": record["child"], "reason": "not running" if agent is None else
                            "its parent %s is not running" % record.get("parent")})
            continue
        if agent["workspace_id"] == parent_agent["workspace_id"]:
            continue
        moves.append({"child": record["child"], "parent": record["parent"], "from": labels.get(agent["workspace_id"]),
                      "from_id": agent["workspace_id"], "command": list(pop_in_command(record, agent, parent_agent))})
    if dry_run:
        return {"dry_run": True, "moves": [{k: v for k, v in m.items() if k != "from_id"} for m in moves],
                "skipped": skipped}
    for move in moves:
        record_move(move["child"], "consolidate", herdr(*move["command"])["result"])
    listed = {w["workspace_id"]: w for w in workspaces()}
    results = []
    for move in moves:
        ws = listed.get(move["from_id"])
        if ws is None:
            result = "removed by Herdr (empty)"
        elif not ws.get("pane_count"):
            herdr("workspace", "close", move["from_id"], parse=False)
            result = "closed (no panes left)"
        else:
            result = "kept: it still holds %d pane%s" % (ws["pane_count"], "" if ws["pane_count"] == 1 else "s")
        results.append({"workspace": move["from"], "result": result})
    return {"dry_run": False, "moves": [{k: v for k, v in m.items() if k != "from_id"} for m in moves],
            "skipped": skipped, "workspaces": results}


def open_parent(name, label, cwd, shared_label, kind, prompt, sleep=time.sleep,
                busy_timeout_seconds=PANE_BUSY_TIMEOUT):
    """Start a parent agent as a tab labelled LABEL in the shared workspace SHARED_LABEL, creating the workspace (and
    using its first tab) when there is none."""
    cwd = os.path.abspath(os.path.expanduser(cwd))
    ws = next((w for w in workspaces() if w.get("label") == shared_label), None)
    if ws is None:
        opened = herdr("workspace", "create", "--cwd", cwd, "--label", shared_label, "--no-focus")["result"]
        herdr("tab", "rename", opened["tab"]["tab_id"], label, parse=False)
    else:
        opened = herdr("tab", "create", "--workspace", ws["workspace_id"], "--cwd", cwd, "--label", label,
                       "--no-focus")["result"]
    pane = opened["root_pane"]
    summary = {"workspace_id": pane["workspace_id"], "tab_id": pane["tab_id"], "pane_id": pane["pane_id"],
               "agent": name, "label": label, "shared_label": shared_label}
    return start_and_prompt(name, kind, pane["pane_id"], prompt, summary, sleep, busy_timeout_seconds)


REPO_LAUNCH_TIMEOUT = 120
REPO_LAUNCH_KEY = re.compile(r"^[A-Za-z0-9#][A-Za-z0-9._/#-]*$")


def repo_launch(main_checkout, profile, values, runner=subprocess.run, sleep=time.sleep,
                timeout_seconds=REPO_LAUNCH_TIMEOUT, poll_seconds=2, launcher_timeout_seconds=300):
    """Spawn through the repository's own launcher (spawn.command) instead of `launch`: run it from the main checkout
    with VALUES filled in ({key}, {branch}, ...), then wait for the agent it names (spawn.agent) to appear. The launcher
    owns the worktree, the workspace and starting the agent; this never creates or starts either. A refusal (non-zero
    exit) is raised as the launcher said it, and nothing is retried."""
    spawn = profile["spawn"]
    if not spawn["command"]:
        raise HerdrError("This repo's profile has no spawn.command; use `launch` (the default spawn flow).")
    key = values.get("key")
    if not isinstance(key, str) or not REPO_LAUNCH_KEY.match(key):
        raise HerdrError("The key %r can't be passed to the repo's launcher: use letters, digits, '.', '_', '/', '-' "
                         "or '#', starting with a letter, digit or '#' (so it can't read as an option)." % key)
    argv = fill_command(spawn["command"], values)
    name = PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), spawn["agent"])
    if not AGENT_NAME.match(name):
        raise HerdrError("spawn.agent resolved to %r, which is not a Herdr agent name." % name)
    try:
        proc = runner(argv, capture_output=True, text=True, cwd=main_checkout, timeout=launcher_timeout_seconds)
    except subprocess.TimeoutExpired:
        raise HerdrError("The repo's launcher did not finish within %gs: %s. Check the workspace it may have opened "
                         "before running it again." % (launcher_timeout_seconds, " ".join(argv)))
    except OSError as error:
        raise HerdrError("Could not run the repo's launcher %s: %s. On Windows, write spawn.command with forward "
                         "slashes or quote a path with backslashes." % (argv[0], error))
    output = "\n".join(part.strip() for part in (proc.stdout, proc.stderr) if part and part.strip())
    if proc.returncode != 0:
        raise HerdrError("The repo's launcher refused (exit %d): %s\n%s" % (proc.returncode, " ".join(argv),
                                                                          output or "(no output)"))
    waited = 0.0
    while True:
        agent = next((a for a in herdr("agent", "list")["result"]["agents"] if a.get("name") == name), None)
        if agent:
            break
        if waited >= timeout_seconds:
            raise HerdrError("Ran %s, but no agent named %s appeared within %gs. Check the workspace it opened."
                             % (" ".join(argv), name, timeout_seconds))
        sleep(poll_seconds)
        waited += poll_seconds
    screen = herdr("agent", "read", name, "--source", "visible", "--lines", "60", parse=False)
    return {"agent": name, "workspace_id": agent.get("workspace_id"), "pane_id": agent.get("pane_id"),
            "status": agent.get("agent_status"), "command": argv, "output": output[-2000:],
            "brief": spawn["brief"], "trust_prompt": has_trust_prompt(screen)}


# ---- Messages between agents: a file plus one pointer line, verified in the receiver's transcript ----------------
# A long prompt typed into a pane can arrive cut short, so every substantive message is written to a file and the
# receiver gets one fixed line naming it. For Claude agents the transcript then shows whether that line arrived intact
# and whether the file was read; other kinds can't be checked.


def message_path(agent, topic, now, home=None):
    """A new file for a message to AGENT: ~/.cache/herdr/messages/<agent>/<YYYYMMDD-HHMMSS>-<topic>.md, never one that
    already exists, <agent> as agent_file_name gives it. Creates the folder."""
    folder = os.path.join(home or os.path.expanduser("~"), ".cache", "herdr", "messages", agent_file_name(agent))
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:40].strip("-") or "message"
    base = "%s-%s" % (now.strftime("%Y%m%d-%H%M%S"), slug)
    path, n = os.path.join(folder, base + ".md"), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, "%s-%d.md" % (base, n))
    return path


def pointer_line(sender, path, sha256):
    return "Message from %s: read %s (sha256 %s) and act on it." % (sender, path, sha256[:12])


def find_transcript(session_id, home=None):
    """The Claude Code transcript for SESSION_ID, in whichever project folder Claude filed it."""
    import glob
    pattern = os.path.join(home or os.path.expanduser("~"), ".claude", "projects", "*", glob.escape(session_id) + ".jsonl")
    found = glob.glob(pattern)
    return found[0] if found else None


def transcript_entries(path):
    return read_transcript(path)[0]


def read_transcript(path, offset=0):
    """The entries on the complete lines after byte OFFSET, and the offset after the last of them. A half-written last
    line is left for the next read; an offset past the end (a rewritten file) reads from the start."""
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        if offset > handle.tell():
            offset = 0
        handle.seek(offset)
        data = handle.read()
    complete = data[:data.rfind(b"\n") + 1]
    entries = []
    for line in complete.splitlines():
        try:
            entry = json.loads(line.decode("utf-8", errors="replace"))
        except ValueError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries, offset + len(complete)


def prompt_text(entry):
    """The text of a prompt the agent received, or None for anything else (tool results, metadata)."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return None
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list) and content and all(isinstance(b, dict) and b.get("type") == "text" for b in content):
        return "".join(b.get("text", "") for b in content)
    return None


def reads_path(entry, path):
    if entry.get("type") != "assistant":
        return False
    for block in (entry.get("message") or {}).get("content") or []:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            if any(path in str(value) for value in (block.get("input") or {}).values()):
                return True
    return False


def delivery_state(entries, pointer, path):
    """Whether POINTER arrived intact as a prompt, and whether a later tool call read PATH."""
    delivered_at, newest = None, None
    for index, entry in enumerate(entries):
        text = prompt_text(entry)
        if text is None:
            continue
        newest = text
        if text.strip() == pointer:
            delivered_at = index
    read = delivered_at is not None and any(reads_path(e, path) for e in entries[delivered_at + 1:])
    return {"delivered": delivered_at is not None, "read": read, "newest_prompt": newest}


def file_sha256(path):
    import hashlib
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def current_sender():
    """This pane's agent name, else its pane id, for the pointer's 'Message from' part."""
    pane = herdr("pane", "current")["result"]["pane"]["pane_id"]
    agent = next((a for a in herdr("agent", "list")["result"]["agents"] if a.get("pane_id") == pane), {})
    return agent.get("name") or pane


def agent_info(target):
    return herdr("agent", "get", target)["result"]["agent"]


def deliver(name, text=None, file=None, topic="message", sender=None, now=None, timeout_seconds=300, poll_seconds=3,
            resend_after_seconds=30, sleep=time.sleep):
    """Write the message to a file, send the agent one pointer line naming it, and verify (Claude agents) that the line
    arrived intact, that the file was read, and that it is unchanged. A pointer that never arrived is resent once, and
    only to a stopped agent: a working agent queues it, and a second copy would make it act twice."""
    import datetime
    if (text is None) == (file is None):
        raise HerdrError("deliver needs exactly one of --text or --file.")
    if file is not None:
        with open(file, encoding="utf-8") as handle:
            text = handle.read()
    path = message_path(name, topic, now or datetime.datetime.now())
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    digest = file_sha256(path)
    pointer = pointer_line(sender or current_sender(), path, digest)
    info = agent_info(name)
    herdr("agent", "prompt", name, pointer)
    result = {"agent": name, "path": path, "sha256": digest, "pointer": pointer, "attempts": 1,
              "delivered": None, "read": None}
    session = (info.get("agent_session") or {}).get("value")
    if info.get("agent") != "claude" or not session:
        result.update(verified="unverified", detail="Only Claude agents' transcripts can be checked; sent unverified.")
        return result
    state, waited = {"delivered": False, "read": False, "newest_prompt": None}, 0
    while True:
        transcript = find_transcript(session)
        if transcript:
            state = delivery_state(transcript_entries(transcript), pointer, path)
        if state["delivered"] and state["read"]:
            break
        if waited >= timeout_seconds:
            break
        status = agent_info(name).get("agent_status")
        if not state["delivered"] and result["attempts"] == 1 and waited >= resend_after_seconds and status in STOPPED:
            herdr("agent", "prompt", name, pointer)
            result["attempts"] = 2
        sleep(poll_seconds)
        waited += poll_seconds
    result.update(delivered=state["delivered"], read=state["read"])
    if file_sha256(path) != digest:
        result.update(verified="no", detail="The message file changed after it was sent: %s." % path)
    elif not state["delivered"]:
        result.update(verified="no", detail="The pointer never arrived intact within %gs (newest prompt: %r)."
                      % (timeout_seconds, (state["newest_prompt"] or "")[:200]))
    elif not state["read"]:
        result.update(verified="no", detail="The pointer arrived but the file was not read within %gs; not resent."
                      % timeout_seconds)
    else:
        result.update(verified="yes", detail="Delivered intact and read.")
    return result


def wait_for(name, until, timeout_seconds=600, poll_seconds=3, gone_seconds=30, sleep=time.sleep):
    """Wait until the agent reaches one of UNTIL. A blank, missing or unknown status means "keep waiting", never a
    change; an agent missing for longer than GONE_SECONDS is reported gone."""
    waited, missing, last = 0, 0, None
    while True:
        try:
            info = agent_info(name)
            status = observed_state(info.get("agent_status"))
            missing = 0
            note_observation(name, info)
        except HerdrError as error:
            if "agent_not_found" not in str(error):
                raise
            status, missing = None, missing + poll_seconds
            if missing > gone_seconds:
                return {"agent": name, "state": "gone", "last": last, "waited": waited}
        if status:
            last = status
            if status in until:
                return {"agent": name, "state": status, "waited": waited}
        if waited >= timeout_seconds:
            return {"agent": name, "state": "timeout", "last": last, "waited": waited}
        sleep(poll_seconds)
        waited += poll_seconds


# ---- Health: a parent's check on its children ---------------------------------------------------------------------
# Herdr keeps a state_change_seq per agent but no timestamp, so each child's record carries what health (and wait) last
# observed: the state, since when (its first observation), and the last time it was seen working. A history entry is
# added only when the state changes. A per-child cursor into the Claude transcript lets --forbid read only new lines.

STAMP_FORMAT = "%Y-%m-%dT%H:%M:%S"
HEALTH_INTERVAL_MINUTES = 10
HEALTH_BLOCKED_MINUTES = 20


def stamp(t):
    return time.strftime(STAMP_FORMAT, time.localtime(t))


def stamp_time(text):
    return time.mktime(time.strptime(text, STAMP_FORMAT))


def observed_state(status):
    """A pane status, or None for a blank, missing or unknown one: no observation, never a change."""
    status = (status or "").strip()
    return status if status and status != "unknown" else None


def observe(record, agent, now):
    """RECORD with AGENT's pane state observed at NOW, and whether the state changed. A new state, or the same state
    under a new state_change_seq (left and re-entered between checks), restarts `since`. A change into any state but
    working means the child may have worked since the previous check, so `last_working_at` becomes that check."""
    state = observed_state(agent.get("agent_status"))
    if state is None:
        return record, False
    seq = agent.get("state_change_seq")
    old = record.get("observed") or {}
    at = stamp(now)
    changed = state != old.get("state") or (seq is not None and old.get("seq") is not None and seq != old.get("seq"))
    observed = dict(old, state=state, seq=seq, checked_at=at)
    if changed:
        observed["since"] = at
        if old.get("checked_at") and state != "working":
            observed["last_working_at"] = old["checked_at"]
    if state == "working":
        observed["last_working_at"] = at
    record = dict(record, observed=observed)
    if changed:
        record["history"] = list(record.get("history") or []) + [
            {"at": at, "event": "observed", "state": state, "seq": seq}]
    return record, changed


def shell_commands(entries):
    """Every command the agent ran through a shell tool (any tool call whose input has a `command`), in order."""
    commands = []
    for entry in entries:
        if entry.get("type") != "assistant":
            continue
        for block in (entry.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                command = (block.get("input") or {}).get("command")
                if isinstance(command, str):
                    commands.append(command)
    return commands


def forbidden_commands(entries, patterns):
    return [c for c in shell_commands(entries) if any(p.search(c) for p in patterns)]


def child_problems(record, agent, report, report_age, forbidden, now, interval_minutes, blocked_minutes):
    """What is wrong with one child: gone, blocked too long, stopped without rewriting its report (stale), a report
    state its pane contradicts for more than one interval (mismatch), and each forbidden command it ran."""
    child = record["child"]

    def problem(kind, evidence):
        return {"child": child, "kind": kind, "evidence": evidence}

    if agent is None:
        return [problem("gone", "No running agent is named %s, but its record is live." % child)]
    problems = []
    observed = record.get("observed") or {}
    if observed.get("since") and observed.get("state") == observed_state(agent.get("agent_status")):
        state = observed["state"]
        held = (now - stamp_time(observed["since"])) / 60
        report_state = report["fields"].get("state") if report else None
        if state == "blocked" and held > blocked_minutes:
            problems.append(problem("blocked", "Blocked since %s (%d min, first observed then; limit %g)."
                                    % (observed["since"], held, blocked_minutes)))
        if state in STOPPED and held > interval_minutes:
            last_working = observed.get("last_working_at")
            if report_age is None:
                problems.append(problem("stale", "%s since %s with no status report." % (state, observed["since"])))
            elif last_working and now - report_age * 60 < stamp_time(last_working):
                problems.append(problem("stale", "%s since %s; its report (%d min old) was not rewritten after it "
                                        "was last seen working at %s." % (state, observed["since"], report_age,
                                                                          last_working)))
            if report_state == "in-progress":
                problems.append(problem("mismatch", "Report says in-progress, pane %s since %s."
                                        % (state, observed["since"])))
        if state == "working" and held > interval_minutes and report_state == "waiting-on-owner":
            problems.append(problem("mismatch", "Report says waiting-on-owner, pane working since %s."
                                    % observed["since"]))
    problems += [problem("forbidden", "Shell command since the last check: %s" % command[:300])
                 for command in forbidden]
    return problems


def scan_transcript(record, agent, patterns):
    """RECORD with its transcript cursor moved past what was read, the commands that matched PATTERNS since the last
    check, and whether the check ran: "checked", "unchecked" (no Claude transcript) or "off" (no patterns)."""
    if not patterns:
        return record, [], "off"
    session = (agent.get("agent_session") or {}).get("value") if agent.get("agent") == "claude" else None
    path = find_transcript(session) if session else None
    if not path:
        return record, [], "unchecked"
    cursor = record.get("transcript_cursor") or {}
    entries, end = read_transcript(path, cursor.get("offset", 0) if cursor.get("session") == session else 0)
    record = dict(record, transcript_cursor={"session": session, "offset": end})
    return record, forbidden_commands(entries, patterns), "checked"


def health_check(parent, patterns, interval_minutes=HEALTH_INTERVAL_MINUTES, blocked_minutes=HEALTH_BLOCKED_MINUTES,
                 now=None, repeat=True):
    """One check of PARENT's live children: each one's state, and every problem found, with its evidence. Each
    child's observation and transcript cursor are saved to its record. Without REPEAT, a problem in the MR queue is
    reported once: a hold can last days, and a parent's watch would otherwise end on it every time."""
    now = now or time.time()
    agents = agent_list()
    rows, problems = [], []
    for record in [r for r in list_records() if r.get("parent") == parent and r.get("state") == "live"]:
        child = record["child"]
        agent = locate_record(record, agents)
        forbidden, forbid = [], "unchecked"
        if agent is not None:
            record, _ = observe(record, agent, now)
            record, forbidden, forbid = scan_transcript(record, agent, patterns)
            in_queue = queue_problems(child, agent, now)
            told = [[p["kind"], p["since"]] for p in in_queue]
            if repeat or told != record.get("queue_told"):
                problems += in_queue
            if not repeat:
                record["queue_told"] = told
            write_record(record)
        report = read_report(child)[1]
        age = report_age_minutes(child, now)
        problems += child_problems(record, agent, report, age, forbidden, now, interval_minutes, blocked_minutes)
        observed = record.get("observed") or {}
        rows.append({"child": child, "pane": agent.get("agent_status", "unknown") if agent else "gone",
                     "since": observed.get("since"), "report": report["fields"].get("state") if report else None,
                     "report_age_minutes": age, "forbid": forbid})
    return {"parent": parent, "checked_at": stamp(now), "children": rows, "problems": problems}


def health_watch(parent, patterns, interval_minutes=HEALTH_INTERVAL_MINUTES, blocked_minutes=HEALTH_BLOCKED_MINUTES,
                 sleep=time.sleep, now=time.time):
    """Check every interval until a check finds a problem, or PARENT has no live child left; return that check."""
    while True:
        result = health_check(parent, patterns, interval_minutes, blocked_minutes, now(), repeat=False)
        if result["problems"] or not result["children"]:
            return result
        sleep(interval_minutes * 60)


def note_observation(name, agent, now=None):
    """Record a live child's pane state when it changed; anything else is left alone."""
    record = read_record(name)
    if not record or record.get("state") != "live":
        return
    record, changed = observe(record, agent, now or time.time())
    if changed:
        write_record(record)


# ---- The MR queue ------------------------------------------------------------------------------------------------
# Which of a repo's open MRs is reviewed next. One JSON file per repo and target branch under ~/.cache/herdr/queues/,
# its entries in order. No process owns it: each agent's watcher (queue_wait) works out from it, and from the forge,
# whether that agent is next. An agent's lease says until when it counts as looking after its MR.

WAITING, TURN, REVIEW, HELD, DONE = "waiting", "turn", "review", "held", "done"
QUEUE_BUSY_SECONDS = 2 * 3600  # the lease of an agent that was woken, or has just run a queue command
QUEUE_KEEP_DONE_SECONDS = 30 * 24 * 3600
QUEUE_INTERVAL_SECONDS = 60
QUEUE_FORGE_POLLS = 5  # ask the forge every this many polls, and whenever the target branch moves
QUEUE_LEASE_POLLS = 10  # a watcher's lease in polls: longer than its longest back-off plus a poll whose calls time out
QUEUE_MAX_BACKOFF = 3
QUEUE_GIVE_UP_SECONDS = 2 * 3600  # of unbroken failure, not counting time the machine slept
GIT_NETWORK_TIMEOUT = 60
LOCK_TIMEOUT = 60


def queue_entry(agent, branch, worktree, opens, after=(), now=None):
    """A new place in the queue. `opens` is when its MR is opened: "draft" (now, as a draft) or "at-turn"."""
    now = now or time.time()
    return {"agent": agent, "branch": branch, "worktree": worktree, "opens": opens, "after": list(after), "mr": None,
            "url": None, "state": WAITING, "since": now, "lease_until": now + QUEUE_BUSY_SECONDS, "watcher": None,
            "approved": False, "conflict": None, "reason": None, "reminded": False,
            "seen": {"conflict": None, "pipeline": None, "feedback": []}}


def set_queue_state(entry, state, now, reason=None):
    entry.update(state=state, since=now, reason=reason)


def queue_lapsed(entry, now, working):
    """Nobody is looking after this MR: its lease ran out and its agent isn't working."""
    return now > entry["lease_until"] and entry["agent"] not in working


def unfinished_afters(entry, entries, running):
    """The agents ENTRY must wait for: queued ones that aren't done, and running ones that haven't joined yet."""
    states = {e["agent"]: e["state"] for e in entries}
    return [a for a in entry["after"] if (states[a] != DONE if a in states else a in running)]


def waiting_entries(entries, now, working):
    """Waiting MRs with someone looking after them, in review order: ones already approved first."""
    alive = [e for e in entries if e["state"] == WAITING and not queue_lapsed(e, now, working)]
    return sorted(alive, key=lambda e: not e["approved"])


def review_order(entries, now, working, running):
    """The waiting MRs that could be reviewed now, in the order they would be."""
    return [e for e in waiting_entries(entries, now, working) if not unfinished_afters(e, entries, running)]


def holds_slot(entry, now, working):
    """An MR in review keeps its slot even unwatched, since it can still merge; a turn is given away once it lapses."""
    return entry["state"] == REVIEW or (entry["state"] == TURN and not queue_lapsed(entry, now, working))


def claim_turn(entries, agent, slots, now, working, running):
    """Give AGENT a turn if a review slot is free and it is next. Call it with the queue locked."""
    free = slots - sum(holds_slot(e, now, working) for e in entries)
    if free <= 0 or agent not in [e["agent"] for e in review_order(entries, now, working, running)[:free]]:
        return False
    for entry in entries:
        if entry["state"] == TURN and queue_lapsed(entry, now, working):
            set_queue_state(entry, WAITING, now)
        if entry["agent"] == agent:
            set_queue_state(entry, TURN, now)
    return True


def next_up(entries, now, working, running):
    """The waiting MR whose turn comes next, once the ones holding a slot are done; None when nothing waits."""
    holding = {e["agent"] for e in entries if holds_slot(e, now, working)}
    return next((e for e in waiting_entries(entries, now, working)
                 if set(unfinished_afters(e, entries, running)) <= holding), None)


def refuse_after_cycle(entries, agent, after):
    if agent in after:
        raise HerdrError("%s can't wait for itself." % agent)
    afters = {e["agent"]: e["after"] for e in entries}
    afters[agent] = after

    def walk(name, path):
        for following in afters.get(name, []):
            if following == agent:
                raise HerdrError("These agents would wait for each other: %s." % " -> ".join(path + [agent]))
            if following not in path:
                walk(following, path + [following])

    walk(agent, [agent])


def find_entry(entries, agent):
    return next((e for e in entries if e["agent"] == agent), None)


def move_entry(entries, agent, before):
    """Move AGENT's place to just before BEFORE's, or to the front when BEFORE is None."""
    for name in [agent] + ([before] if before else []):
        if find_entry(entries, name) is None:
            raise HerdrError("%s is not in this queue." % name)
    if before == agent:
        return
    entry = find_entry(entries, agent)
    entries.remove(entry)
    entries.insert(entries.index(find_entry(entries, before)) if before else 0, entry)


def queue_folder():
    return os.path.join(os.path.expanduser("~"), ".cache", "herdr", "queues")


def queue_path(remote, target):
    """The queue file of the repo at REMOTE for MRs into TARGET. SSH and HTTPS forms of one origin share a file, and
    credentials in the URL never reach its name."""
    address = re.sub(r"^[a-z+]+://", "", remote or "")
    address = re.sub(r"^[^/@]*@", "", address).replace(":", "/", 1).rstrip("/")
    address = re.sub(r"\.git$", "", address)
    name = re.sub(r"[^a-z0-9._-]+", "-", re.split(r"[/\\]", address)[-1].lower()).strip("-.") or "repo"
    digest = hashlib.sha256(("%s %s" % (address, target)).encode("utf-8")).hexdigest()[:8]
    return os.path.join(queue_folder(), "%s-%s.json" % (name, digest))


@contextlib.contextmanager
def file_lock(path):
    """Hold an exclusive lock on PATH, waiting up to LOCK_TIMEOUT for it. The OS drops it if the process dies."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a+b") as handle:
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                if fcntl:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                else:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise HerdrError("Another process has held the lock %s for %gs." % (path, LOCK_TIMEOUT))
                time.sleep(0.05)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(handle, fcntl.LOCK_UN)
            else:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def load_queue(path):
    if not os.path.exists(path):
        return {"entries": []}
    with open(path, encoding="utf-8") as handle:
        try:
            queue = json.load(handle)
        except ValueError:
            queue = None
    if not isinstance(queue, dict) or not isinstance(queue.get("entries"), list):
        raise HerdrError("The MR queue file %s can't be read. Fix it, or delete it and have each agent join again." % path)
    return queue


def read_queue(path):
    with file_lock(path + ".lock"):
        return load_queue(path)


@contextlib.contextmanager
def edit_queue(path):
    """The queue at PATH, locked; what the block changes is saved, unless it raises. Never call the network in it."""
    with file_lock(path + ".lock"):
        queue = load_queue(path)
        yield queue
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(queue, handle, indent=2)
        os.replace(path + ".tmp", path)


def unattended_git_env(path):
    """The environment for git to reach a remote with nobody there to answer a prompt."""
    ssh = os.environ.get("GIT_SSH_COMMAND") or git(path, "config", "core.sshCommand")[1] or "ssh"
    return dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND=ssh + " -o BatchMode=yes")


def git_network(path, *args):
    proc = run_bounded("git %s" % args[0], ["git", "-C", path, *args], GIT_NETWORK_TIMEOUT,
                       env=unattended_git_env(path))
    if proc.returncode != 0:
        raise HerdrError("git %s failed: %s" % (args[0], proc.stderr.strip()))
    return proc.stdout.strip()


def remote_head(path, target):
    """The commit TARGET is at on origin. git reports a missing branch as success with no output."""
    out = git_network(path, "ls-remote", "origin", "refs/heads/" + target)
    if not out:
        raise HerdrError("origin has no branch %s" % target)
    return out.split()[0]


def fetch_branch(path, target):
    """Fetch TARGET's commits without moving origin/TARGET: worktrees share that ref, and fetching at the same moment
    fails for all but one with "cannot lock ref". They share the object store too, and on Windows two fetches writing
    the same object can fail with "Permission denied", so one fetches at a time; the rest then find it already there."""
    with file_lock(os.path.join(git_common_dir(path), "herdr-fetch.lock")):
        git_network(path, "fetch", "-q", "--refmap=", "origin", "refs/heads/" + target)


def conflict_files(path, commit):
    """The files that would conflict if HEAD at PATH met COMMIT, without touching the worktree; None when git can't
    say (before 2.38). A rebase replays each commit, so it can still conflict where this finds nothing."""
    proc = run_bounded("git merge-tree", ["git", "-C", path, "merge-tree", "--write-tree", "--name-only",
                                          "--no-messages", commit, "HEAD"], GIT_LOCAL_TIMEOUT)
    if proc.returncode == 0:
        return []
    return proc.stdout.splitlines()[1:] or None if proc.returncode == 1 else None


def remind_agent(agent):
    """Tell an agent whose watcher died to start it again. Sent once per lapse, only to an idle agent."""
    try:
        deliver(agent, text="Your MR is in the review queue, but its watcher is no longer running, so other MRs are "
                "passing it. Start it again in the background: %s" % queue_command("wait", agent),
                topic="queue watcher", timeout_seconds=0)
    except HerdrError as error:
        print("could not remind %s: %s" % (agent, error), file=sys.stderr, flush=True)


def queue_command(action, agent):
    return 'sh "%s" queue %s --name %s' % (
        os.path.join(PLUGIN_ROOT, "scripts", "herdr-tools").replace("\\", "/"), action, agent)


class QueueWatcher:
    """One agent's wait in the queue. Each tick looks at git, the forge and Herdr, then, with the queue locked, saves
    what it saw and decides whether there is something for the agent to do. No agent runs while it waits."""

    def __init__(self, agent, path, target, slots, forge, interval=QUEUE_INTERVAL_SECONDS, now=time.time,
                 awake=time.monotonic):
        self.agent, self.path, self.target, self.slots, self.forge = agent, path, target, slots, forge
        self.interval, self.now, self.awake = interval, now, awake
        self.lease = QUEUE_LEASE_POLLS * interval
        self.id = "%d-%08x" % (os.getpid(), random.getrandbits(32))
        self.main = self.checked = self.conflicts = None
        self.forge_at = self.last_look = self.resumed_at = None
        self.pending_feedback = None
        self.errors, self.last_error = {"git": 0, "forge": 0}, None
        self.failing_since = {}

    def start(self):
        """Take over as the agent's watcher; waiting again ends a hold."""
        with edit_queue(self.path) as queue:
            entry = find_entry(queue["entries"], self.agent)
            entry.update(watcher=self.id, lease_until=self.now() + self.lease, reminded=False)
            if entry["state"] == HELD:
                set_queue_state(entry, WAITING, self.now())

    def run(self, sleep=time.sleep, jitter=lambda: random.uniform(0.9, 1.1)):
        while True:
            event = self.tick()
            if event:
                return event
            sleep(self.interval * min(1 + max(self.errors.values()), QUEUE_MAX_BACKOFF) * jitter())

    def tick(self):
        now = self.look_at_clock()
        entries = read_queue(self.path)["entries"]
        entry = find_entry(entries, self.agent)
        if entry is None or entry["state"] == DONE or entry["watcher"] != self.id:
            return self.ended(entry)
        statuses = self.agent_statuses()
        working = self.unjudged(entries, statuses, now)
        self.attempt("git", lambda: self.look_at_git(entry))
        seen = self.attempt("forge", lambda: self.look_at_forge(entries, entry, working, now)) or {}
        with edit_queue(self.path) as queue:
            entry = find_entry(queue["entries"], self.agent)
            if entry is None or entry["state"] == DONE or entry["watcher"] != self.id:
                return self.ended(entry)
            now = self.look_at_clock()
            working = self.unjudged(queue["entries"], statuses, now)
            event = self.decide(queue["entries"], entry, seen, working, set(statuses or {}), now)
            lapsed = [e["agent"] for e in queue["entries"] if e["state"] in (WAITING, TURN, REVIEW)
                      and not e["reminded"] and queue_lapsed(e, now, working)
                      and (statuses or {}).get(e["agent"]) in STOPPED]
            for name in lapsed:
                find_entry(queue["entries"], name)["reminded"] = True
        for name in lapsed:
            remind_agent(name)
        return event

    def look_at_clock(self):
        """The time now, noting whether the machine slept since the last look: every other lease then looks lapsed too.
        The awake clock runs through a sleep on Windows, where only a gap longer than a lease shows it."""
        now, awake = self.now(), self.awake()
        if self.last_look is not None:
            gap, awake_gap = now - self.last_look[0], awake - self.last_look[1]
            if gap > self.lease or gap - awake_gap > self.interval:
                self.resumed_at = now
        self.last_look = now, awake
        return now

    def ended(self, entry):
        if entry is not None and entry["state"] == HELD:
            return {"event": "held", "agent": self.agent, "detail": entry["reason"]}
        if entry is not None and entry["state"] != DONE:
            return {"event": "replaced", "agent": self.agent}
        reason = entry["reason"] if entry else "left"
        return {"event": reason if reason in ("merged", "closed") else "left", "agent": self.agent}

    def agent_statuses(self):
        """Pane state by agent name; None when Herdr can't be asked."""
        try:
            return {a.get("name"): a.get("agent_status") for a in agent_list()}
        except HerdrError:
            return None

    def unjudged(self, entries, statuses, now):
        """The agents whose lapsed lease doesn't count: ones at work, or everyone until a lease's length after a sleep."""
        if statuses is None or (self.resumed_at is not None and now - self.resumed_at < self.lease):
            return {e["agent"] for e in entries}
        return {name for name, status in statuses.items() if status == "working"}

    def attempt(self, kind, look):
        try:
            result = look()
            self.errors[kind] = 0
            self.failing_since.pop(kind, None)
            return result
        except HerdrError as error:
            self.errors[kind] += 1
            self.failing_since.setdefault(kind, self.awake())
            self.last_error = str(error).splitlines()[-1] if str(error) else "unknown error"
            if self.errors[kind] == 1:
                print("%s, retrying: %s" % (kind, self.last_error), file=sys.stderr, flush=True)
            return None

    def look_at_git(self, entry):
        main = remote_head(entry["worktree"], self.target)
        if main != self.main:
            fetch_branch(entry["worktree"], self.target)
            self.main, self.forge_at = main, None
        head = git(entry["worktree"], "rev-parse", "HEAD")[1]
        if (main, head) != self.checked:
            self.conflicts, self.checked = conflict_files(entry["worktree"], main), (main, head)

    def look_at_forge(self, entries, entry, working, now):
        """What the forge says of this agent's MR, and which MRs ahead have ended."""
        if self.forge_at is not None and now - self.forge_at < QUEUE_FORGE_POLLS * self.interval \
                and self.pending_feedback is None:
            return {}
        finished = {}
        for other in entries:
            if other is not entry and other["state"] != DONE and (
                    other["state"] != WAITING or queue_lapsed(other, now, working)):
                mr = self.mr_of(other)
                if mr and mr["state"] in ("merged", "closed"):
                    finished[other["agent"]] = mr["state"]
        mr = self.mr_of(entry)
        feedback = self.forge.feedback(mr["iid"], (mr.get("author") or {}).get("username")) if mr else []
        self.forge_at = now
        return {"mr": mr, "feedback": feedback, "finished": finished}

    def mr_of(self, entry):
        """ENTRY's MR as the forge has it now, or None before it is opened. One that ended before it was ever seen
        counts only when it holds the branch's commit: a branch name can be used again."""
        if entry["mr"] is None:
            if entry["state"] == WAITING and entry["opens"] == "at-turn":
                return None
            found = self.forge.find(entry["branch"])
            if not found or (found["state"] != "opened"
                             and found["sha"] != git(entry["worktree"], "rev-parse", "refs/heads/" + entry["branch"])[1]):
                return None
            return self.forge.view(found["iid"])[0]
        return self.forge.view(entry["mr"])[0]

    def decide(self, entries, entry, seen, working, running, now):
        """Save what was seen and return the event to wake the agent with, or None. Runs with the queue locked."""
        for name, outcome in (seen.get("finished") or {}).items():
            other = find_entry(entries, name)
            if other is not None and other["state"] != DONE:
                set_queue_state(other, DONE, now, outcome)
        entry.update(conflict=self.conflicts, reminded=False,
                     lease_until=now + self.lease)
        mr, events, details = seen.get("mr"), [], {}
        if mr:
            entry.update(mr=mr["iid"], url=mr.get("web_url"), approved=approved_by_someone(mr))
        marks = entry["seen"]
        if mr and mr["state"] in ("merged", "closed"):
            set_queue_state(entry, DONE, now, mr["state"])
            events.append(mr["state"])
        else:
            if entry["state"] == TURN or claim_turn(entries, self.agent, self.slots, now, working, running):
                events.append("turn")
            conflict = list(self.checked) if self.conflicts else None
            if conflict and ("turn" in events or entry["state"] == REVIEW
                             or next_up(entries, now, working, running) is entry):
                details["conflicts"] = self.conflicts
                if conflict != marks["conflict"] and "turn" not in events:
                    events.append("conflict")
                marks["conflict"] = conflict
            pipeline = (mr or {}).get("head_pipeline") or {}
            if pipeline.get("status") == "failed":
                failed = "%s %s" % (mr.get("sha"), pipeline.get("id"))
                if failed != marks["pipeline"]:
                    events.append("pipeline-failed")
                    marks["pipeline"] = failed
            if "feedback" in seen:
                fresh = [f for f in seen["feedback"] if f["id"] not in marks["feedback"]]
                ids = [f["id"] for f in fresh]
                if fresh and (events or ids == self.pending_feedback):
                    events.append("review-comments")
                    details["feedback"] = fresh
                    marks["feedback"] += ids
                self.pending_feedback = ids or None  # a reviewer still writing gets until the next poll
        gave_up = not events and any(self.awake() - since >= QUEUE_GIVE_UP_SECONDS
                                     for since in self.failing_since.values())
        if gave_up:
            events.append("error")
            details["detail"] = self.last_error
        if not events:
            return None
        entry.update(watcher=None, lease_until=now + (0 if gave_up else QUEUE_BUSY_SECONDS))
        return dict({"event": events[0], "also": events[1:], "agent": self.agent, "mr": entry["mr"],
                     "url": entry["url"], "state": entry["state"]}, **details)


def queue_context(path):
    """The queue that a checkout's MRs belong to, with what a new entry needs."""
    main = repo_root(path)
    default = git(main, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")[1] or "origin/main"
    target = default.split("/", 1)[1]
    profile = project_profile(main)
    return {"main": main, "path": queue_path(profile["remote"], target), "target": target, "profile": profile,
            "worktree": git(path, "rev-parse", "--show-toplevel")[1], "branch": git(path, "branch", "--show-current")[1]}


def queue_files():
    folder = queue_folder()
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    return [os.path.join(folder, n) for n in names if n.endswith(".json")]


def agent_entry(agent):
    """(queue file, entry) of AGENT's place, an unfinished one before a finished one; (None, None) without any."""
    found = [(path, entry) for path in queue_files() for entry in read_queue(path)["entries"]
             if entry["agent"] == agent]
    return min(found, key=lambda f: f[1]["state"] == DONE) if found else (None, None)


def need_queue(agent):
    path, entry = agent_entry(agent)
    if entry is None or entry["state"] == DONE:
        raise HerdrError("%s is in no MR queue; run `queue join --name %s` from its worktree first." % (agent, agent))
    return path


def queue_state(agent):
    """AGENT's state in the queue while it is in one, else None."""
    entry = agent_entry(agent)[1]
    return entry["state"] if entry and entry["state"] != DONE else None


def queue_finish(agent, outcome):
    """Record that AGENT's MR is done with, when it is in a queue at all."""
    path, entry = agent_entry(agent)
    if entry is not None and entry["state"] != DONE:
        change_entry(path, agent, DONE, outcome)


def change_entry(path, agent, state, reason=None):
    with edit_queue(path) as queue:
        entry = find_entry(queue["entries"], agent)
        set_queue_state(entry, state, time.time(), reason)
        entry.update(watcher=None, lease_until=time.time() + QUEUE_BUSY_SECONDS)
        return entry


def queue_join(agent, after, path):
    """Give AGENT a place in its repo's queue (keeping the one it has), and its turn when it is already next."""
    context = queue_context(path)
    profile, now = context["profile"], time.time()
    if not profile["queue"]["enabled"]:
        raise HerdrError("This project doesn't use the MR queue (queue.enabled is false): open the MR with its own "
                         "command.")
    if not context["branch"] or context["branch"] == context["target"]:
        raise HerdrError("%s is on %s; join from the worktree whose branch the MR is for."
                         % (context["worktree"], context["branch"] or "a detached HEAD"))
    agents = agent_list()
    running = {a.get("name") for a in agents}
    working = {a.get("name") for a in agents if a.get("agent_status") == "working"}
    with edit_queue(context["path"]) as queue:
        entries = queue["entries"]
        queue.update(repo=context["main"], target=context["target"], review_slots=profile["queue"]["review_slots"])
        entries[:] = [e for e in entries if e["state"] != DONE
                      or (e["agent"] != agent and now - e["since"] < QUEUE_KEEP_DONE_SECONDS)]
        known = running | {e["agent"] for e in entries}
        unknown = [a for a in after if a not in known]
        after = [a for a in after if a in known]
        refuse_after_cycle(entries, agent, after)
        entry = find_entry(entries, agent)
        if entry is None:
            entry = queue_entry(agent, context["branch"], context["worktree"],
                                "draft" if profile["brief"]["mr_draft"] else "at-turn", after, now)
            entries.append(entry)
        else:
            entry.update(after=after or entry["after"], lease_until=now + QUEUE_BUSY_SECONDS, reminded=False)
            if entry["state"] == HELD:
                set_queue_state(entry, WAITING, now)
        turn = entry["state"] in (TURN, REVIEW) or claim_turn(entries, agent, profile["queue"]["review_slots"], now,
                                                              working, running)
        ahead = [e["agent"] for e in entries[:entries.index(entry)] if e["state"] != DONE]
    return {"agent": agent, "turn": turn, "state": entry["state"], "ahead": ahead, "after": entry["after"],
            "unknown_after": unknown, "next": joined_step(entry, turn, profile["brief"], context["target"])}


REBASE_STEP = ("Rebase on origin/{target} and resolve any conflict keeping both sides' intent. Check with `git range-diff` "
               "that your own change survived, and run your brief's checks. If you can't resolve it with confidence, "
               "run `git rebase --abort`, then `{hold} --reason \"<the question>\"`, and ask in your status report.")
PUSH_STEP = "Push once (--force-with-lease after a rebase) and wait for a green pipeline."
WAIT_STEP = "Then run `{wait}` in the background."


def joined_step(entry, turn, brief, target):
    if turn:
        return next_step({"event": "turn", "also": [], "agent": entry["agent"], "mr": entry["mr"],
                          "state": entry["state"]}, brief, target)
    opening = ("Open the MR as a draft with `%s`, once, and get its pipeline green." % brief["mr_draft"]
               if entry["opens"] == "draft" else
               "Don't push or open the MR yet: this project's command requests review, so it runs at your turn.")
    return "%s Set your status report to `state: queued`. %s" % (
        opening, WAIT_STEP.format(wait=queue_command("wait", entry["agent"])))


def watcher_stopped(agent):
    return "The watcher has stopped, so your MR is unwatched until you run `%s` again in the background." \
        % queue_command("wait", agent)


def next_step(event, brief, target):
    """What the woken agent does now. Only an MR with the turn, or already in review, is pushed."""
    agent, names = event["agent"], [event["event"]] + event.get("also", [])
    if names[0] in ("merged", "closed", "left"):
        return "Your MR is %s. Update your status report; there is nothing left to wait for." % (
            names[0] if names[0] != "left" else "no longer in the queue")
    if names[0] == "held":
        return "Your MR was put on hold: %s. Keep `state: queued` in your status report, push nothing, and don't wait " \
            "again until you are told to." % event["detail"]
    if names[0] == "error":
        return "Its checks kept failing (see detail). Fix what you can, or report it. " + watcher_stopped(agent)
    steps = []
    if "turn" in names or "conflict" in names:
        steps.append(REBASE_STEP)
    if "pipeline-failed" in names:
        steps.append("Your MR's pipeline failed: find and fix the root cause.")
    if "review-comments" in names:
        steps.append("Read every open review comment on your MR, fix or answer each one.")
    if "turn" in names:
        opened = brief["mr_ready"].replace("{iid}", str(event["mr"])) if event["mr"] and brief["mr_ready"] else None
        if opened:
            steps.append("%s Then run `%s` to request review." % (PUSH_STEP, opened))
        elif event["mr"]:
            steps.append(PUSH_STEP)
        else:
            steps.append("Push once, open the MR with `%s` and wait for a green pipeline." % brief["mr_create"])
        steps.append("Run `{ready}` and set your status report to `state: mr-open`.")
    elif event["state"] in (TURN, REVIEW):
        steps.append(PUSH_STEP)
    else:
        steps.append("Don't push: it isn't your turn, and a push would only run the pipeline again.")
    text = " ".join(steps + [WAIT_STEP])
    for name, value in (("target", target), ("hold", queue_command("hold", agent)),
                        ("wait", queue_command("wait", agent)), ("ready", queue_command("ready", agent))):
        text = text.replace("{%s}" % name, value)
    return text


def queue_ready(agent):
    path = need_queue(agent)
    if queue_state(agent) not in (TURN, REVIEW):
        raise HerdrError("It is not %s's turn (it is %s); `queue wait` says when it is." % (agent, queue_state(agent)))
    return change_entry(path, agent, REVIEW)


def queue_move(agent, before):
    path = need_queue(agent)
    with edit_queue(path) as queue:
        move_entry(queue["entries"], agent, before)
        return {"order": [e["agent"] for e in queue["entries"] if e["state"] != DONE]}


def queue_wait(agent, interval=QUEUE_INTERVAL_SECONDS):
    """Wait, spending no tokens, until AGENT has something to do about its MR. A Claude agent wakes when this exits;
    any other kind is sent the event as a message."""
    path = need_queue(agent)
    context = queue_context(agent_entry(agent)[1]["worktree"])
    profile = context["profile"]
    watcher = QueueWatcher(agent, path, context["target"], profile["queue"]["review_slots"], forge_for(profile),
                           interval)
    kind = agent_info(agent).get("agent")
    try:
        watcher.start()
        event = watcher.run()
    except HerdrError as error:
        raise HerdrError("%s\n%s" % (error, watcher_stopped(agent)))
    if event["event"] == "replaced":
        return event
    event["next"] = next_step(event, profile["brief"], context["target"])
    if kind != "claude":
        deliver(agent, text="MR queue: %s\n\n%s\n" % (event["next"], json.dumps(event, indent=2)), topic="mr queue",
                timeout_seconds=0)
    return event


def list_queues(path=None):
    """Every queue with an unfinished MR, or only the one PATH's repo uses."""
    files = [queue_context(path)["path"]] if path else queue_files()
    queues = []
    for name in files:
        queue = read_queue(name)
        queue["entries"] = [e for e in queue["entries"] if e["state"] != DONE]
        if queue["entries"]:
            queues.append(queue)
    return queues


def format_queues(queues, working, now=None):
    now, lines = now or time.time(), []
    for queue in queues:
        lines.append("%s -> %s (%d in review at a time)" % (queue.get("repo"), queue.get("target"),
                                                            queue.get("review_slots", 1)))
        for n, e in enumerate(queue["entries"], 1):
            notes = ["%dh%02dm" % divmod(max(0, int(now - e["since"])) // 60, 60)]
            notes += ["after %s" % ", ".join(e["after"])] if e["after"] else []
            notes += ["approved"] if e["approved"] else []
            notes += ["conflicts: %s" % ", ".join(e["conflict"])] if e["conflict"] else []
            notes += ["unwatched"] if e["state"] != HELD and queue_lapsed(e, now, working) else []
            notes += [e["reason"]] if e["reason"] else []
            lines.append("  %d  %-24s %-8s %-6s %s" % (n, e["agent"], e["state"], "#%d" % e["mr"] if e["mr"] else "-",
                                                      "; ".join(notes)))
    return "\n".join(lines) or "No MRs are queued."


def queue_problems(child, agent, now):
    """What is wrong with a child's place in the queue: a hold waiting for an answer, or a watcher that died."""
    entry = agent_entry(child)[1]
    if entry is None or entry["state"] == DONE:
        return []
    if entry["state"] == HELD:
        return [{"child": child, "kind": "held", "since": entry["since"],
                 "evidence": "Gave up its turn in the MR queue: %s" % (entry["reason"] or "no reason given")}]
    working = {child} if agent and agent.get("agent_status") == "working" else set()
    if queue_lapsed(entry, now, working):
        return [{"child": child, "kind": "unwatched", "since": entry["lease_until"],
                 "evidence": "Its MR is %s in the queue, but its watcher stopped; it must run `queue wait` again."
                             % entry["state"]}]
    return []


# ---- Skills for other coding agents ---------------------------------------------------------------------------------
# Claude Code installs the plugin and substitutes ${CLAUDE_PLUGIN_ROOT} in skill text. Other agents (Codex, Gemini CLI,
# OpenCode, omp) read plain skill folders and set no such variable, so install-skills writes rendered copies: the
# placeholder becomes the clone's absolute plugin root, and each skill is named <plugin>-<skill> so generic names
# (status, run) can't collide. A marker file in each copy records what wrote it, so only those copies are ever
# replaced or removed, and --update finds them again. work-skills and adlc-skills use the same names and marker.
# Hardening (#33): symlinked entries are refused with a clear error, each copy is rendered into a temporary folder and
# renamed into place, only folders both marked for the plugin and named <plugin>-* are ever removed, --update looks for
# installed copies before it pulls, and the plugin root must be tracked by its clone.

PLUGIN_NAME = "herdr"
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_PLACEHOLDER = "${CLAUDE_PLUGIN_ROOT}"
SKILLS_MARKER = ".skills-install.json"
DEFAULT_SKILLS_TOOL = "agents"
# Each tool's user-scope skills folder, relative to home (opencode's to XDG_CONFIG_HOME, default ~/.config).
# ~/.agents/skills is read by Codex (its documented user folder; ~/.codex/skills is deprecated), Gemini CLI (an alias
# of ~/.gemini/skills), OpenCode and omp, so the default covers all four.
SKILL_DIRS = {
    "agents": (".agents", "skills"),
    "codex": (".agents", "skills"),
    "gemini": (".gemini", "skills"),
    "opencode": ("<config>", "opencode", "skills"),
    "omp": (".omp", "agent", "skills"),
}
SKILLS_NOTES = {
    "gemini": "Gemini CLI reads GEMINI.md, not AGENTS.md, unless told to. To have it read a repo's AGENTS.md, add "
              '"context": {"fileName": ["AGENTS.md", "GEMINI.md"]} to ~/.gemini/settings.json yourself; '
              "install-skills never edits another tool's settings.",
}
# A copy is written to a temporary folder named like this beside its target, then renamed into place.
TEMP_INFIX = ".tmp-"


def skill_dirs(env=None):
    """{tool: its user-scope skills folder}, from SKILL_DIRS, resolved against this machine's home folder."""
    env = os.environ if env is None else env
    home = os.path.expanduser("~")
    config = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return {tool: os.path.join(config, *parts[1:]) if parts[0] == "<config>" else os.path.join(home, *parts)
            for tool, parts in SKILL_DIRS.items()}


def render_file(text, root):
    """A skill file's text with ${CLAUDE_PLUGIN_ROOT} replaced by root, in forward slashes as Claude Code writes it."""
    return text.replace(ROOT_PLACEHOLDER, root.replace("\\", "/"))


def render_skill(text, plugin, skill, root):
    """A SKILL.md for an agent other than Claude Code: the root filled in, the name <plugin>-<skill>, and a note
    under the first heading on how the Claude Code names map and how to update the copy."""
    text = render_file(text, root)
    text = re.sub(r"(?m)\A(---\n(?:.*\n)*?)name: *%s *\n" % re.escape(skill),
                  lambda m: "%sname: %s-%s\n" % (m.group(1), plugin, skill), text, count=1)
    note = ("> Installed by install-skills for agents other than Claude Code. `/%s:<name>` in this text means the "
            "`%s-<name>` skill. Don't edit this copy; to update it, run "
            '`sh "%s/scripts/%s-tools" install-skills --update`.' % (plugin, plugin, root.replace("\\", "/"), plugin))
    return re.sub(r"(?m)^(# .*\n)", lambda m: "%s\n%s\n" % (m.group(1), note), text, count=1)


def skill_marker(folder):
    marker = read_json_or_none(os.path.join(folder, SKILLS_MARKER))
    return marker if isinstance(marker, dict) else None


def _is_link(path):
    """A symlink, or on Windows a junction (which os.path.islink doesn't report before Python 3.12)."""
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    return bool(isjunction and isjunction(path))


def _is_temp(name, plugin):
    return name.startswith("." + plugin + "-") and TEMP_INFIX in name


def _refuse_links(dest, plugin):
    """Stop, before anything is written, at a symlinked entry that is or claims to be one of plugin's copies."""
    if not os.path.isdir(dest):
        return
    linked = []
    for name in sorted(os.listdir(dest)):
        path = os.path.join(dest, name)
        if not _is_link(path):
            continue
        marker = skill_marker(path) if os.path.isdir(path) else None
        if name.startswith(plugin + "-") or _is_temp(name, plugin) or (marker and marker.get("plugin") == plugin):
            linked.append(name)
    if linked:
        raise HerdrError("%s holds %s as a symlink; install-skills never writes or removes through a symlink. Replace "
                         "it with a real folder, or remove the link, and run it again." % (dest, ", ".join(linked)))


def plugin_copies(dest, plugin):
    """{folder name: marker} of the copies of plugin's skills in dest: real folders named <plugin>-* whose marker
    names the plugin."""
    if not os.path.isdir(dest):
        return {}
    found = {}
    for name in sorted(os.listdir(dest)):
        path = os.path.join(dest, name)
        if not name.startswith(plugin + "-") or _is_link(path):
            continue
        marker = skill_marker(path)
        if marker and marker.get("plugin") == plugin:
            found[name] = marker
    return found


def _leftovers(dest, plugin):
    """Temporary folders an interrupted run left behind: real folders named .<plugin>-*.tmp-* holding its marker."""
    if not os.path.isdir(dest):
        return []
    return [name for name in sorted(os.listdir(dest))
            if _is_temp(name, plugin) and not _is_link(os.path.join(dest, name))
            and (skill_marker(os.path.join(dest, name)) or {}).get("plugin") == plugin]


def _refuse_source_links(source):
    for folder, dirs, files in os.walk(source):
        for name in dirs + files:
            if _is_link(os.path.join(folder, name)):
                raise HerdrError("%s is a symlink; install-skills copies only real files from the plugin." %
                                 os.path.join(folder, name))


def _render_copy(source, out, plugin, skill, plugin_root, tool, commit):
    for folder, _, files in os.walk(source):
        here = os.path.join(out, os.path.relpath(folder, source))
        os.makedirs(here, exist_ok=True)
        for name in files:
            path = os.path.join(folder, name)
            if name.endswith(".md"):
                with open(path, encoding="utf-8") as handle:
                    text = handle.read()
                if folder == source and name == "SKILL.md":
                    text = render_skill(text, plugin, skill, plugin_root)
                else:
                    text = render_file(text, plugin_root)
                with open(os.path.join(here, name), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
            else:
                shutil.copy2(path, os.path.join(here, name))
    with open(os.path.join(out, SKILLS_MARKER), "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"plugin": plugin, "skill": skill, "root": plugin_root, "tool": tool, "commit": commit},
                  handle, indent=2)


def _place(dest, plugin, skill, write):
    """Write a copy into a temporary folder beside its target, then rename it into place. On failure the old copy, if
    any, stays where it was, and the temporary folder is removed."""
    target = os.path.join(dest, plugin + "-" + skill)
    prefix = ".%s-%s%s" % (plugin, skill, TEMP_INFIX)
    fresh = tempfile.mkdtemp(dir=dest, prefix=prefix)
    try:
        write(fresh)
        if not os.path.exists(target):
            os.rename(fresh, target)
            return
        old = tempfile.mkdtemp(dir=dest, prefix=prefix)
        os.rmdir(old)
        os.rename(target, old)
        try:
            os.rename(fresh, target)
        except BaseException:
            os.rename(old, target)
            raise
        shutil.rmtree(old)
    finally:
        if os.path.isdir(fresh):
            shutil.rmtree(fresh)


def install_skills(plugin_root, dest, tool, commit, plugin=PLUGIN_NAME, dry_run=False):
    """Write a rendered copy of each of plugin_root's skills into dest. Refuses, writing nothing, when a target folder
    exists that this command didn't write or a copy is a symlink; removes its own copies of skills the plugin no
    longer has, and the temporary folders of an interrupted run."""
    skills_root = os.path.join(plugin_root, "skills")
    skills = sorted(n for n in os.listdir(skills_root) if os.path.isfile(os.path.join(skills_root, n, "SKILL.md")))
    _refuse_links(dest, plugin)
    for skill in skills:
        _refuse_source_links(os.path.join(skills_root, skill))
    ours = plugin_copies(dest, plugin)
    foreign = [plugin + "-" + s for s in skills
               if os.path.exists(os.path.join(dest, plugin + "-" + s)) and plugin + "-" + s not in ours]
    if foreign:
        raise HerdrError("%s already holds %s, which install-skills did not write (no %s). Move or remove it, or "
                         "install somewhere else with --dest." % (dest, ", ".join(foreign), SKILLS_MARKER))
    stale = [name for name, marker in ours.items() if marker.get("skill") not in skills] + _leftovers(dest, plugin)
    result = {"dest": dest, "tool": tool, "installed": [plugin + "-" + s for s in skills], "removed": stale,
              "notes": [SKILLS_NOTES[tool]] if tool in SKILLS_NOTES else [], "dry_run": dry_run}
    if dry_run:
        return result
    os.makedirs(dest, exist_ok=True)
    for name in stale:
        shutil.rmtree(os.path.join(dest, name))
    for skill in skills:
        source = os.path.join(skills_root, skill)
        _place(dest, plugin, skill,
               lambda out, source=source, skill=skill: _render_copy(source, out, plugin, skill, plugin_root, tool,
                                                                    commit))
    return result


def uninstall_skills(dest, plugin=PLUGIN_NAME, dry_run=False):
    """Remove plugin's copies from dest, and nothing else."""
    _refuse_links(dest, plugin)
    removed = list(plugin_copies(dest, plugin)) + _leftovers(dest, plugin)
    if not dry_run:
        for name in removed:
            shutil.rmtree(os.path.join(dest, name))
    return {"dest": dest, "removed": removed, "dry_run": dry_run}


def installed_skill_dirs(plugin, folders):
    """[(folder, tool)] for each distinct skills folder that holds copies of plugin, in table order."""
    seen, found = set(), []
    for tool, folder in folders.items():
        if folder in seen:
            continue
        seen.add(folder)
        copies = plugin_copies(folder, plugin)
        if copies:
            found.append((folder, next(iter(copies.values())).get("tool") or tool))
    return found


def installed_plugin_roots(plugin, folders):
    """The plugin roots recorded by plugin's copies in the given skills folders, first seen first."""
    roots = []
    for folder in dict.fromkeys(folders.values()):
        for marker in plugin_copies(folder, plugin).values():
            if isinstance(marker.get("root"), str) and marker["root"] not in roots:
                roots.append(marker["root"])
    return roots


def refresh_skills(plugin_root, folders, commit, plugin=PLUGIN_NAME, dry_run=False):
    """Re-render plugin's copies in every folder that holds some."""
    return [install_skills(plugin_root, folder, tool, commit, plugin, dry_run)
            for folder, tool in installed_skill_dirs(plugin, folders)]


def plugin_commit(plugin_root):
    """The commit of the git clone holding plugin_root. Copies must point at a clone that tracks the plugin: a plugin
    cache folder moves on every update, even when it sits inside some other repository."""
    code, out = git(plugin_root, "rev-parse", "HEAD")
    tracked_code, tracked = git(plugin_root, "ls-files", "--", "skills")
    if code != 0 or not out or tracked_code != 0 or not tracked:
        raise HerdrError("%s is not in a git clone of the plugin. Install from a clone of the repository (git clone "
                         "...), not from a plugin cache, so the copies keep pointing at a folder that stays put."
                         % plugin_root)
    return out


def pull_plugin(plugin_root):
    """Fast-forward the clone holding plugin_root; refuses on local changes."""
    code, porcelain = git(plugin_root, "status", "--porcelain")
    if code != 0:
        raise HerdrError("%s is not in a git clone; nothing to pull." % plugin_root)
    if porcelain:
        raise HerdrError("The clone at %s has local changes; commit or remove them, or re-render without pulling "
                         "(install-skills --update --no-pull).\n%s" % (plugin_root, porcelain))
    proc = subprocess.run(["git", "-C", plugin_root, "pull", "--ff-only"], capture_output=True, text=True)
    if proc.returncode != 0:
        raise HerdrError("git pull --ff-only failed in %s:\n%s" % (plugin_root, (proc.stderr or proc.stdout).strip()))
    return proc.stdout.strip()


def install_skills_command(args):
    """install-skills: install, update or uninstall the rendered copies, printing JSON."""
    folders = skill_dirs()
    if args.uninstall:
        dest = args.dest or folders[args.tool or DEFAULT_SKILLS_TOOL]
        return uninstall_skills(dest, dry_run=args.dry_run)
    if args.update:
        if args.dest:
            folders = {"dest": args.dest}
        elif args.tool:
            folders = {args.tool: folders[args.tool]}
        # Look for copies before pulling, so a mistyped --dest never moves the clone.
        if not installed_skill_dirs(PLUGIN_NAME, folders):
            raise HerdrError("No installed %s skills found in %s; install them first." % (
                PLUGIN_NAME, ", ".join(dict.fromkeys(folders.values()))))
        pulled = None
        if not args.no_pull and not args.dry_run:
            pulled = pull_plugin(PLUGIN_ROOT)
            # Render with the code just pulled, not the code already loaded.
            argv = [sys.executable, os.path.abspath(__file__), "install-skills", "--update", "--no-pull"]
            argv += ["--dest", args.dest] if args.dest else ["--tool", args.tool] if args.tool else []
            proc = subprocess.run(argv, capture_output=True, text=True)
            if proc.returncode != 0:
                raise HerdrError(proc.stderr.strip() or proc.stdout.strip())
            return {"pulled": pulled, "refreshed": json.loads(proc.stdout)["refreshed"]}
        refreshed = refresh_skills(PLUGIN_ROOT, folders, plugin_commit(PLUGIN_ROOT), dry_run=args.dry_run)
        return {"pulled": pulled, "refreshed": refreshed}
    tool = args.tool or DEFAULT_SKILLS_TOOL
    return install_skills(PLUGIN_ROOT, args.dest or folders[tool], tool, plugin_commit(PLUGIN_ROOT),
                          dry_run=args.dry_run)


def read_prompt(args):
    if args.prompt is not None:
        return args.prompt
    with open(args.prompt_file) as handle:
        return handle.read().strip()


# ---- CLI -----------------------------------------------------------------------------------------------------------


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    pw = sub.add_parser("parent-workspace")
    pw.add_argument("--path", required=True)
    pw.add_argument("--create", action="store_true")
    pw.add_argument("--wait-seconds", type=float, default=PARENT_WAIT_SECONDS)
    ln = sub.add_parser("launch")
    ln.add_argument("--path", required=True)
    ln.add_argument("--label", help="the workspace label; not with --parent, whose child's tab label is built")
    ln.add_argument("--name", required=True)
    ln.add_argument("--kind", default="claude")
    ln.add_argument("--parent", help="a running, named agent; the child opens next to it and gets a record")
    ln.add_argument("--layout", choices=LAYOUTS, default="workspace")
    ln.add_argument("--key")
    ln.add_argument("--topic")
    group = ln.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt")
    group.add_argument("--prompt-file")
    nc = sub.add_parser("next-child-name")
    nc.add_argument("--parent", required=True)
    nc.add_argument("--slug", required=True)
    ch = sub.add_parser("children")
    ch.add_argument("parent")
    ch.add_argument("--json", action="store_true")
    for name in ("pop-out", "pop-in", "collapse"):
        sub.add_parser(name).add_argument("child")
    sub.add_parser("retire-close").add_argument("child", metavar="AGENT|WORKSPACE_ID|LABEL")
    cp = sub.add_parser("close-parent")
    cp.add_argument("parent")
    cp.add_argument("--rehome", action="store_true", help="move live children to the %r workspace first"
                    % ORPHAN_WORKSPACE_LABEL)
    ad = sub.add_parser("adopt")
    ad.add_argument("child", metavar="AGENT")
    ad.add_argument("--parent", required=True)
    ad.add_argument("--key")
    ad.add_argument("--topic")
    ad.add_argument("--layout", choices=LAYOUTS, default="workspace")
    co = sub.add_parser("consolidate")
    co.add_argument("--dry-run", action="store_true")
    op = sub.add_parser("open-parent")
    op.add_argument("--name", required=True)
    op.add_argument("--label", required=True)
    op.add_argument("--cwd", required=True)
    op.add_argument("--shared-label", required=True)
    op.add_argument("--kind", default="claude")
    op_group = op.add_mutually_exclusive_group(required=True)
    op_group.add_argument("--prompt")
    op_group.add_argument("--prompt-file")
    rl = sub.add_parser("repo-launch")
    rl.add_argument("--path", required=True)
    rl.add_argument("--key", required=True)
    rl.add_argument("--branch")
    rl.add_argument("--timeout-seconds", type=float, default=REPO_LAUNCH_TIMEOUT)
    sp = sub.add_parser("send-prompt")
    sp.add_argument("--name", required=True)
    sp.add_argument("--timeout-seconds", type=float, default=600)
    sp_group = sp.add_mutually_exclusive_group()
    sp_group.add_argument("--prompt")
    sp_group.add_argument("--prompt-file")
    dv = sub.add_parser("deliver")
    dv.add_argument("--name", required=True)
    dv_group = dv.add_mutually_exclusive_group(required=True)
    dv_group.add_argument("--text")
    dv_group.add_argument("--file")
    dv.add_argument("--topic", required=True)
    dv.add_argument("--from", dest="sender")
    dv.add_argument("--timeout-seconds", type=float, default=300)
    he = sub.add_parser("health")
    he.add_argument("--parent", required=True)
    he.add_argument("--watch", action="store_true")
    he.add_argument("--interval-minutes", type=float, default=HEALTH_INTERVAL_MINUTES)
    he.add_argument("--blocked-minutes", type=float, default=HEALTH_BLOCKED_MINUTES)
    he.add_argument("--forbid", action="append", default=[], metavar="REGEX")
    qu = sub.add_parser("queue").add_subparsers(dest="action", required=True)
    actions = {name: qu.add_parser(name) for name in ("join", "wait", "ready", "hold", "leave", "move", "list")}
    for name in ("join", "wait", "ready", "hold", "leave"):
        actions[name].add_argument("--name", required=True)
    actions["join"].add_argument("--after", action="append", default=[], metavar="AGENT")
    actions["join"].add_argument("--path", default=None, help="the agent's worktree (default: the current folder)")
    actions["wait"].add_argument("--interval-seconds", type=float, default=QUEUE_INTERVAL_SECONDS)
    actions["hold"].add_argument("--reason", required=True)
    actions["move"].add_argument("name", metavar="AGENT")
    place = actions["move"].add_mutually_exclusive_group(required=True)
    place.add_argument("--first", action="store_true")
    place.add_argument("--before", metavar="AGENT")
    actions["list"].add_argument("--path", default=None, help="only this repo's queue")
    actions["list"].add_argument("--json", action="store_true")
    wt = sub.add_parser("wait")
    wt.add_argument("--name", required=True)
    wt.add_argument("--until", required=True, help="comma-separated states: idle, working, blocked, done")
    wt.add_argument("--timeout-seconds", type=float, default=600)
    rp = sub.add_parser("report-path")
    rp.add_argument("--name", required=True)
    bp = sub.add_parser("brief-path")
    bp.add_argument("--name", required=True)
    ri = sub.add_parser("retire-info")
    ri.add_argument("target")
    la = sub.add_parser("land")
    la.add_argument("targets", nargs="*", metavar="target", help="one agent, or several to land in this order")
    la.add_argument("--mr", help="the MR to land, by URL or group/project!iid, when it isn't the agent's branch's")
    la.add_argument("--timeout-minutes", type=int, default=30)
    la.add_argument("--max-hours", type=float, default=3.0, help="with several agents: how long to wait for rebases")
    wa = sub.add_parser("watch")
    wa.add_argument("agents", nargs="+")
    wa.add_argument("--max-hours", type=float, default=4.0)
    wa.add_argument("--poll-seconds", type=float, default=120)
    um = sub.add_parser("update-main")
    um.add_argument("--path", required=True)
    ms = sub.add_parser("main-server")
    ms.add_argument("action", choices=["start", "restart", "status"])
    ms.add_argument("--path", required=True)
    ms.add_argument("--command", dest="server_command", default=None)
    pf = sub.add_parser("profile")
    pf.add_argument("--path", required=True)
    ss = sub.add_parser("setup-scan")
    ss.add_argument("--path", required=True)
    sm = sub.add_parser("sync-mirrors")
    sm.add_argument("--path", required=True)
    sm.add_argument("--dry-run", action="store_true")
    ik = sub.add_parser("install-skills")
    ik.add_argument("--tool", choices=sorted(SKILL_DIRS), help="install into this tool's own skills folder")
    ik.add_argument("--dest", help="install into this skills folder instead")
    ik.add_argument("--dry-run", action="store_true")
    ik_mode = ik.add_mutually_exclusive_group()
    ik_mode.add_argument("--update", action="store_true", help="pull the clone, then re-render every installed copy")
    ik_mode.add_argument("--uninstall", action="store_true")
    ik.add_argument("--no-pull", action="store_true", help="with --update: re-render without pulling")
    args = parser.parse_args(argv)

    if args.command == "install-skills":  # installs skill copies for other agents; works outside Herdr
        try:
            print(json.dumps(install_skills_command(args), indent=2))
        except HerdrError as error:
            print(str(error), file=sys.stderr)
            return 1
        return 0
    if args.command == "setup-scan":  # reads a repo only, so it also works outside Herdr
        try:
            print(json.dumps(scan_repo(args.path), indent=2))
        except HerdrError as error:
            print(str(error), file=sys.stderr)
            return 1
        return 0
    if os.environ.get("HERDR_ENV") != "1":
        print("Not running inside a Herdr-managed pane (HERDR_ENV != 1); refusing to control Herdr.", file=sys.stderr)
        return 2
    try:
        if args.command == "status":
            print(format_status(status_rows(workspaces(), agent_list(), list_records())))
        elif args.command == "parent-workspace":
            ws = parent_workspace(args.path, args.create, args.wait_seconds)
            print(json.dumps({"workspace_id": ws["workspace_id"], "label": ws.get("label")}))
        elif args.command == "launch" and args.parent:
            if not (args.key and args.topic):
                raise HerdrError("launch --parent needs --key and --topic for the child's tab label.")
            print(json.dumps(launch_child(args.path, args.name, args.kind, read_prompt(args), args.parent, args.key,
                                          args.topic, args.layout), indent=2))
        elif args.command == "launch":
            if not args.label:
                raise HerdrError("launch needs --label (the workspace label) unless it has --parent.")
            print(json.dumps(launch(args.path, args.label, args.name, args.kind, read_prompt(args)), indent=2))
        elif args.command == "next-child-name":
            if find_agent(args.parent, agent_list()) is None:
                raise HerdrError("No agent named %r: --parent must be a running, named agent." % args.parent)
            print(next_child_name(args.parent, args.slug, list_records()))
        elif args.command == "children":
            rows = children(args.parent)
            print(json.dumps(rows, indent=2) if args.json else format_children(rows))
        elif args.command in ("pop-out", "pop-in", "collapse", "retire-close"):
            action = {"pop-out": pop_out, "pop-in": pop_in, "collapse": collapse,
                      "retire-close": retire_close}[args.command]
            print(json.dumps(action(args.child), indent=2))
        elif args.command == "close-parent":
            print(json.dumps(close_parent(args.parent, args.rehome), indent=2))
        elif args.command == "adopt":
            print(json.dumps(adopt(args.parent, args.child, args.key, args.topic, args.layout), indent=2))
        elif args.command == "consolidate":
            print(json.dumps(consolidate(args.dry_run), indent=2))
        elif args.command == "open-parent":
            print(json.dumps(open_parent(args.name, args.label, args.cwd, args.shared_label, args.kind,
                                         read_prompt(args)), indent=2))
        elif args.command == "repo-launch":
            main = repo_root(args.path)
            print(json.dumps(repo_launch(main, project_profile(main), {"key": args.key, "branch": args.branch},
                                         timeout_seconds=args.timeout_seconds), indent=2))
        elif args.command == "send-prompt":
            prompt = open(args.prompt_file).read().strip() if args.prompt_file else args.prompt
            print(json.dumps(send_prompt(args.name, prompt, args.timeout_seconds), indent=2))
        elif args.command == "deliver":
            result = deliver(args.name, text=args.text, file=args.file, topic=args.topic, sender=args.sender,
                             timeout_seconds=args.timeout_seconds)
            print(json.dumps(result, indent=2))
            return 0 if result["verified"] in ("yes", "unverified") else 1
        elif args.command == "wait":
            until = [s.strip() for s in args.until.split(",") if s.strip()]
            result = wait_for(args.name, until, timeout_seconds=args.timeout_seconds)
            print(json.dumps(result, indent=2))
            return {"timeout": 2, "gone": 3}.get(result["state"], 0)
        elif args.command == "health":
            patterns = []
            for pattern in args.forbid:
                try:
                    patterns.append(re.compile(pattern))
                except re.error as error:
                    raise HerdrError("--forbid %r is not a regular expression: %s." % (pattern, error))
            limits = {"interval_minutes": args.interval_minutes, "blocked_minutes": args.blocked_minutes}
            result = (health_watch if args.watch else health_check)(args.parent, patterns, **limits)
            print(json.dumps(result, indent=2))
            return 4 if result["problems"] else 0
        elif args.command == "queue" and args.action == "list":
            queues = list_queues(args.path)
            working = {a.get("name") for a in agent_list() if a.get("agent_status") == "working"}
            print(json.dumps(queues, indent=2) if args.json else format_queues(queues, working))
        elif args.command == "queue":
            result = {"join": lambda: queue_join(args.name, args.after, args.path or os.getcwd()),
                      "wait": lambda: queue_wait(args.name, args.interval_seconds),
                      "ready": lambda: queue_ready(args.name),
                      "hold": lambda: change_entry(need_queue(args.name), args.name, HELD, args.reason),
                      "leave": lambda: change_entry(need_queue(args.name), args.name, DONE, "left"),
                      "move": lambda: queue_move(args.name, args.before)}[args.action]()
            print(json.dumps(result, indent=2))
            return 1 if result.get("event") == "error" else 0
        elif args.command == "report-path":
            path = status_report_path(args.name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            print(path)
        elif args.command == "brief-path":
            path = brief_path(args.name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            print(path)
        elif args.command == "retire-info":
            print(json.dumps(retire_info(args.target), indent=2))
        elif args.command == "land" and len(args.targets) > 1:
            if args.mr:
                raise HerdrError("--mr lands one MR; name several agents without it.")
            results = land_several(args.targets, args.timeout_minutes, args.max_hours)
            print(format_land_results(results))
            return 0 if all(r["result"] == "merged" for r in results) else 1
        elif args.command == "land":
            target = args.targets[0] if args.targets else None
            print(json.dumps(land(target, args.timeout_minutes, mr=args.mr), indent=2))
        elif args.command == "watch":
            print(json.dumps(watch(args.agents, args.max_hours, args.poll_seconds), indent=2))
        elif args.command == "update-main":
            print(json.dumps(update_main(args.path), indent=2))
        elif args.command == "main-server":
            print(json.dumps(main_server(args.path, args.action, args.server_command), indent=2))
        elif args.command == "profile":
            print(json.dumps(project_profile(repo_root(args.path)), indent=2))
        elif args.command == "sync-mirrors":
            main = repo_root(args.path)
            print(json.dumps(sync_mirrors(main, project_profile(main)["mirrors"], dry_run=args.dry_run), indent=2))
    except HerdrError as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
