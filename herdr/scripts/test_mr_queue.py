"""Tests for the MR queue in herdr_tools: its order, its file, its watcher, and what land, health and retire make of it.
Fixtures shared with the other suite come from test_herdr_tools."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import shutil
import unittest
import time
from unittest import mock

import herdr_tools as ht
import test_herdr_tools as base


def setUpModule():
    base.setUpModule()


def tearDownModule():
    base.tearDownModule()


class QueueProfile(unittest.TestCase):
    GITHUB = "git@github.com:acme/app.git"
    GITLAB = "git@gitlab.com:acme/app.git"

    def test_on_by_default_with_one_mr_in_review(self):
        self.assertEqual(ht.resolve_profile(None, self.GITHUB)["queue"], {"enabled": True, "review_slots": 1})

    def test_the_default_mr_command_gets_default_draft_and_ready_commands(self):
        github, gitlab = (ht.resolve_profile(None, r)["brief"] for r in (self.GITHUB, self.GITLAB))
        self.assertEqual((github["mr_draft"], github["mr_ready"]), ("gh pr create --draft", "gh pr ready {iid}"))
        self.assertEqual((gitlab["mr_draft"], gitlab["mr_ready"]),
                         ("glab mr create --draft", "glab mr update {iid} --ready"))

    def test_a_projects_own_mr_command_gets_neither_so_its_mr_opens_at_its_turn(self):
        brief = ht.resolve_profile({"brief": {"mr_create": "npm run mr"}}, self.GITHUB)["brief"]
        self.assertEqual((brief["mr_draft"], brief["mr_ready"]), (None, None))

    def test_a_project_can_name_its_own_draft_and_ready_commands(self):
        brief = ht.resolve_profile({"brief": {"mr_create": "npm run mr", "mr_draft": "npm run mr -- --draft",
                                              "mr_ready": "npm run mr:ready {iid}"}}, self.GITHUB)["brief"]
        self.assertEqual((brief["mr_draft"], brief["mr_ready"]), ("npm run mr -- --draft", "npm run mr:ready {iid}"))

    def test_one_of_the_two_alone_is_refused(self):
        for brief in ({"mr_draft": "x"}, {"mr_ready": "x"}):
            with self.assertRaisesRegex(ht.HerdrError, "mr_draft and brief.mr_ready"):
                ht.resolve_profile({"brief": brief}, self.GITHUB)

    def test_off_when_the_repo_briefs_or_merges_its_own_way_unless_it_says_otherwise(self):
        launcher = {"command": "start {key}", "agent": "s-{key}", "brief": False}
        self.assertFalse(ht.resolve_profile({"spawn": launcher}, "")["queue"]["enabled"])
        self.assertFalse(ht.resolve_profile({"retire": {"land": "repo"}}, "")["queue"]["enabled"])
        self.assertTrue(ht.resolve_profile({"retire": {"land": "repo"}, "queue": {"enabled": True}}, "")
                        ["queue"]["enabled"])

    def test_bad_values_are_refused(self):
        for queue in ({"slots": 2}, {"enabled": "yes"}, {"review_slots": 0}, {"review_slots": True}, []):
            with self.assertRaisesRegex(ht.HerdrError, "queue"):
                ht.resolve_profile({"queue": queue}, "")

    def test_the_full_example_opens_drafts_with_its_own_commands(self):
        with open(os.path.join(base.EXAMPLES, "full", ".claude", "herdr-profile.json")) as handle:
            brief = ht.resolve_profile(json.load(handle), "")["brief"]
        self.assertIn("--draft", brief["mr_draft"])
        self.assertIn("{iid}", brief["mr_ready"])


class ReviewFeedback(unittest.TestCase):
    """What a reviewer left on an MR that its agent should act on, in one shape for both forges."""

    def test_gitlab_notes_from_others_that_are_not_resolved(self):
        def note(id, username="rev", **fields):
            return dict({"id": id, "body": "Fix %d" % id, "author": {"username": username}, "system": False,
                         "resolvable": True, "resolved": False}, **fields)
        forge, paths = ht.GitLabForge("/main"), []
        forge.api = lambda path, *a: paths.append(path) or [
            note(1), note(2, resolved=True), note(3, system=True), note(4, "author"), note(5, resolvable=False),
            note(6, "project_12_bot_ab", resolvable=False), note(7, "project_12_bot_ab")]
        found = forge.feedback(9, "author")
        self.assertEqual([f["id"] for f in found], ["note:1", "note:5", "note:7"])
        self.assertEqual((found[0]["by"], found[0]["text"]), ("rev", "Fix 1"))
        self.assertIn("merge_requests/9/notes", paths[0])

    def test_github_reviews_and_comments_from_others(self):
        def item(id, login="rev", kind="User", **fields):
            return dict({"id": id, "body": "Fix %d" % id, "user": {"login": login, "type": kind}}, **fields)
        answers = {
            "pulls/9/reviews": [item(1, state="COMMENTED"), item(2, state="CHANGES_REQUESTED", body=""),
                                item(3, state="APPROVED", body=""), item(4, state="PENDING"),
                                item(5, kind="Bot", state="COMMENTED")],
            "pulls/9/comments": [item(1), item(6, "author"), item(7, kind="Bot")],
            "issues/9/comments": [item(8), item(9, kind="Bot")],
        }
        calls, saved = [], ht.run_json
        ht.run_json = lambda args, cwd: calls.append(args) or next(v for k, v in answers.items() if k in args[-1])
        try:
            found = ht.GitHubForge("/main", "acme/app").feedback(9, "author")
        finally:
            ht.run_json = saved
        self.assertEqual([f["id"] for f in found],
                         ["review:1", "review:2", "comment:1", "comment:7", "issue-comment:8"])
        self.assertTrue(all("repos/acme/app/" in c[-1] for c in calls))

    def test_github_reads_every_page(self):
        def page(args, cwd):
            if "pulls/9/comments" not in args[-1]:
                return []
            number = int(args[-1].rsplit("&page=", 1)[1])
            return [{"id": number * 1000 + n, "body": "x", "user": {"login": "rev"}}
                    for n in range(100 if number == 1 else 3)]
        saved, ht.run_json = ht.run_json, page
        try:
            self.assertEqual(len(ht.GitHubForge("/main").feedback(9, "author")), 103)
        finally:
            ht.run_json = saved

    def test_a_forge_cli_that_hangs_is_an_error_not_a_stuck_watcher(self):
        with mock.patch.object(ht, "FORGE_TIMEOUT", 0.2):
            with self.assertRaisesRegex(ht.HerdrError, "timed out"):
                ht.run_json([sys.executable, "-c", "import time; time.sleep(20)"], ".")

    def test_both_forges_say_who_the_author_is_and_whether_someone_approved(self):
        self.assertEqual(ht.github_pr_to_mr(base.pr(author={"login": "me"}))["author"]["username"], "me")
        self.assertIn("author", ht.GitHubForge.FIELDS.split(","))
        self.assertTrue(ht.approved_by_someone(ht.github_pr_to_mr(base.pr(reviewDecision="APPROVED"))))
        self.assertFalse(ht.approved_by_someone(ht.github_pr_to_mr(base.pr(reviewDecision=""))))
        self.assertTrue(ht.approved_by_someone({"approvals": {"approved": True, "by": ["alice"]}}))
        self.assertFalse(ht.approved_by_someone({"approvals": {"approved": True, "by": []}}))


NOW = 1_800_000_000
HOUR = 3600


def entry(agent, state="waiting", **fields):
    made = ht.queue_entry(agent, "feat/" + agent, "/code/repo-" + agent, "draft", now=NOW)
    made.update(state=state, **fields)
    return made


def order(entries, now=NOW, working=(), running=()):
    return [e["agent"] for e in ht.review_order(entries, now, working, running)]


class QueueOrder(unittest.TestCase):
    def claim(self, entries, agent, slots=1, now=NOW, working=(), running=()):
        return ht.claim_turn(entries, agent, slots, now, working, running)

    def test_first_to_join_goes_first(self):
        entries = [entry("a"), entry("b")]
        self.assertFalse(self.claim(entries, "b"))
        self.assertTrue(self.claim(entries, "a"))
        self.assertEqual(entries[0]["state"], "turn")

    def test_a_turn_or_a_review_holds_its_slot_until_it_is_done(self):
        for state, expected in (("turn", False), ("review", False), ("held", True), ("done", True)):
            self.assertEqual(self.claim([entry("a", state), entry("b")], "b"), expected, state)

    def test_more_slots_let_more_mrs_be_reviewed_at_once(self):
        entries = [entry("a", "review"), entry("b"), entry("c")]
        self.assertFalse(self.claim(entries, "c", slots=2))
        self.assertTrue(self.claim(entries, "b", slots=2))
        self.assertTrue(self.claim(entries, "c", slots=3))

    def test_after_waits_for_the_named_agent_to_finish_even_before_it_joins(self):
        self.assertEqual(order([entry("a", after=["b"]), entry("b")]), ["b"])
        self.assertEqual(order([entry("a", after=["b"]), entry("b", "done")]), ["a"])
        self.assertEqual(order([entry("a", after=["b"])], running=("b",)), [])

    def test_after_an_agent_that_never_joined_and_is_gone_does_not_wait_forever(self):
        self.assertEqual(order([entry("a", after=["b"])]), ["a"])

    def test_an_mr_approved_while_waiting_goes_first_but_still_after_what_it_names(self):
        self.assertEqual(order([entry("a"), entry("b", approved=True)]), ["b", "a"])
        self.assertEqual(order([entry("a"), entry("b", approved=True, after=["a"])]), ["a"])

    def test_an_agent_whose_lease_ran_out_is_passed_over_unless_it_is_working(self):
        entries = [entry("a", lease_until=NOW - 1), entry("b", lease_until=NOW + HOUR)]
        self.assertEqual(order(entries), ["b"])
        self.assertEqual(order(entries, working=("a",)), ["a", "b"])

    def test_a_lapsed_turn_is_given_away_and_its_agent_waits_again_in_its_place(self):
        entries = [entry("a", "turn", lease_until=NOW - 1), entry("b", lease_until=NOW + HOUR)]
        self.assertTrue(self.claim(entries, "b"))
        self.assertEqual([e["state"] for e in entries], ["waiting", "turn"])

    def test_an_unwatched_review_keeps_its_slot(self):
        self.assertFalse(self.claim([entry("a", "review", lease_until=NOW - 1),
                                     entry("b", lease_until=NOW + HOUR)], "b"))

    def test_next_up_is_the_first_waiting_mr_that_only_waits_on_ones_in_review(self):
        entries = [entry("a", "review"), entry("x", after=["c"]), entry("b", after=["a"]), entry("c")]
        self.assertEqual(ht.next_up(entries, NOW, (), ())["agent"], "b")
        self.assertIsNone(ht.next_up([entry("a", "review")], NOW, (), ()))

    def test_a_cycle_of_afters_is_refused(self):
        entries = [entry("a", after=["b"]), entry("b", after=["c"])]
        with self.assertRaisesRegex(ht.HerdrError, "c -> a -> b -> c"):
            ht.refuse_after_cycle(entries, "c", ["a"])
        ht.refuse_after_cycle(entries, "c", ["d"])
        with self.assertRaisesRegex(ht.HerdrError, "itself"):
            ht.refuse_after_cycle(entries, "c", ["c"])

    def test_moves(self):
        entries = [entry("a"), entry("b"), entry("c")]
        ht.move_entry(entries, "c", None)
        self.assertEqual([e["agent"] for e in entries], ["c", "a", "b"])
        ht.move_entry(entries, "c", "b")
        self.assertEqual([e["agent"] for e in entries], ["a", "c", "b"])
        ht.move_entry(entries, "b", "b")
        self.assertEqual([e["agent"] for e in entries], ["a", "c", "b"])
        with self.assertRaisesRegex(ht.HerdrError, "nobody"):
            ht.move_entry(entries, "a", "nobody")


WRITER = """
import sys
sys.path.insert(0, sys.argv[1])
import herdr_tools as ht
for n in range(20):
    with ht.edit_queue(sys.argv[2]) as queue:
        queue["entries"].append({"agent": "%s-%d" % (sys.argv[3], n)})
"""


def stand_in(code):
    """Run CODE in place of whatever command the helper starts, keeping its timeout: a CLI that hangs or drops."""
    real = subprocess.run
    return mock.patch.object(ht.subprocess, "run",
                             lambda args, **options: real([sys.executable, "-c", code], **options))


HANG = "import time; time.sleep(20)"


class BoundedCalls(base.HomeTest):
    """Nothing the watcher starts, or waits for, can hold it for ever."""

    def test_a_herdr_that_hangs_is_an_error(self):
        with stand_in(HANG), mock.patch.object(ht, "HERDR_TIMEOUT", 0.2):
            for call in (ht.agent_list, lambda: ht.agent_info("a"), lambda: ht.herdr("agent", "prompt", "a", "hi")):
                with self.assertRaisesRegex(ht.HerdrError, "herdr agent .*timed out"):
                    call()

    def test_a_herdr_command_that_waits_by_design_is_not_cut_short(self):
        with stand_in("import time; time.sleep(0.5); print('{}')"), mock.patch.object(ht, "HERDR_TIMEOUT", 0.1):
            self.assertEqual(ht.herdr("agent", "start", "a", "--timeout", "60000"), {})

    def test_a_local_git_that_hangs_is_an_error(self):
        with stand_in(HANG), mock.patch.object(ht, "GIT_LOCAL_TIMEOUT", 0.2):
            for call in (lambda: ht.git(".", "rev-parse", "HEAD"), lambda: ht.git(".", "config", "core.sshCommand"),
                         lambda: ht.git_common_dir("."), lambda: ht.conflict_files(".", "abc")):
                with self.assertRaisesRegex(ht.HerdrError, "git .*timed out"):
                    call()

    def test_a_network_git_that_hangs_is_an_error(self):
        with mock.patch.object(ht, "unattended_git_env", lambda path: None), stand_in(HANG), \
                mock.patch.object(ht, "GIT_NETWORK_TIMEOUT", 0.2):
            with self.assertRaisesRegex(ht.HerdrError, "git .*timed out"):
                ht.remote_head(".", "main")

    def test_a_forge_reply_cut_off_by_a_dropped_connection_is_an_error(self):
        with stand_in("print('[{\"iid\": 1,')"):
            for forge in (ht.GitLabForge("."), ht.GitHubForge(".")):
                with self.assertRaisesRegex(ht.HerdrError, "not JSON"):
                    forge.find("feat/a")

    def test_a_lock_that_is_never_released_is_an_error(self):
        path = ht.queue_path("x/app", "main")
        with ht.edit_queue(path), mock.patch.object(ht, "LOCK_TIMEOUT", 0.2):
            with self.assertRaisesRegex(ht.HerdrError, "lock"):
                ht.read_queue(path)
        self.assertEqual(ht.read_queue(path)["entries"], [])


class QueueFile(base.HomeTest):
    def test_one_file_per_repo_and_target_however_origin_is_written(self):
        paths = {ht.queue_path(remote, "main") for remote in (
            "git@github.com:acme/app.git", "https://github.com/acme/app", "ssh://git@github.com/acme/app.git",
            "https://user:token@github.com/acme/app.git/")}
        self.assertEqual(len(paths), 1)
        path = paths.pop()
        self.assertEqual(os.path.dirname(path), os.path.join(self.home, ".cache", "herdr", "queues"))
        self.assertRegex(os.path.basename(path), r"^app-[0-9a-f]{8}\.json$")
        self.assertNotEqual(path, ht.queue_path("git@github.com:acme/app.git", "release"))
        self.assertNotEqual(path, ht.queue_path("git@github.com:other/app.git", "main"))

    def test_odd_remotes_still_give_a_file_name_every_os_takes(self):
        for remote in ("", "C:\\repos\\my app", "/srv/git/a:b?.git"):
            self.assertRegex(os.path.basename(ht.queue_path(remote, "main")), r"^[a-z0-9._-]+\.json$")

    def test_an_edit_is_saved_and_one_that_fails_is_not(self):
        path = ht.queue_path("x/app", "main")
        with ht.edit_queue(path) as queue:
            queue["entries"].append({"agent": "a"})
        with self.assertRaises(ValueError):
            with ht.edit_queue(path) as queue:
                queue["entries"].clear()
                raise ValueError
        self.assertEqual(ht.read_queue(path)["entries"], [{"agent": "a"}])

    def test_a_missing_file_is_an_empty_queue_and_a_broken_one_stops(self):
        path = ht.queue_path("x/app", "main")
        self.assertEqual(ht.read_queue(path)["entries"], [])
        with ht.edit_queue(path):
            pass
        for text in ("{", "[]", '{"entries": 3}'):
            with open(path, "w") as handle:
                handle.write(text)
            with self.assertRaisesRegex(ht.HerdrError, "app-"):
                with ht.edit_queue(path):
                    self.fail("a broken queue file must not be edited")
            with open(path) as handle:
                self.assertEqual(handle.read(), text)

    def test_processes_writing_at_once_lose_nothing(self):
        path = ht.queue_path("x/app", "main")
        scripts = os.path.dirname(os.path.abspath(ht.__file__))
        writers = [subprocess.Popen([sys.executable, "-c", WRITER, scripts, path, "w%d" % n]) for n in range(4)]
        self.assertEqual([w.wait() for w in writers], [0] * 4)
        self.assertEqual(len({e["agent"] for e in ht.read_queue(path)["entries"]}), 80)


class QueueForge:
    """MRs by number; each view gives what the test last set."""

    def __init__(self, **branches):
        self.mrs, self.notes, self.error, self.views = {}, {}, None, 0
        for iid, agent in enumerate(sorted(branches), 1):
            self.mrs[iid] = dict({"iid": iid, "state": "opened", "source_branch": "feat/" + agent, "sha": "s1",
                                  "web_url": "https://forge/%d" % iid, "author": {"username": "me"},
                                  "head_pipeline": {"id": 1, "status": "success"}}, **branches[agent])

    def of(self, agent):
        return next(m for m in self.mrs.values() if m["source_branch"] == "feat/" + agent)

    def find(self, branch):
        found = [m for m in self.mrs.values() if m["source_branch"] == branch]
        return {"iid": found[0]["iid"], "state": found[0]["state"], "url": found[0]["web_url"],
                "sha": found[0]["sha"]} if found else None

    def view(self, iid):
        self.views += 1
        if self.error:
            raise ht.HerdrError(self.error)
        return self.mrs[iid], False

    def feedback(self, iid, author):
        return list(self.notes.get(iid, []))


def note(id, text="Rename this"):
    return {"id": id, "by": "rev", "text": text}


class WatcherTest(base.HomeTest):
    """Watchers over one queue file with a fake clock: each `tick` is one poll of the named agent's watcher."""

    INTERVAL = 60

    def setUp(self):
        super().setUp()
        self.path = ht.queue_path("x/app", "main")
        self.clock, self.main, self.conflicts, self.statuses = NOW, "m1", {}, {}
        self.forge, self.reminded, self.head = QueueForge(), [], "h1"
        for name, fake in {
            "remote_head": self.fake_remote_head, "fetch_branch": lambda *a: None,
            "conflict_files": lambda path, commit: self.conflicts.get(os.path.basename(path)[5:], []),
            "agent_list": lambda: [{"name": n, "agent": "claude", "agent_status": s} for n, s in self.statuses.items()],
            "git": lambda path, *args: (0, "s1" if "feat/" in args[-1] else self.head),
            "remind_agent": self.reminded.append,
        }.items():
            patcher = mock.patch.object(ht, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.watchers, self.asleep = {}, 0

    def fake_remote_head(self, path, target):
        if isinstance(self.main, Exception):
            raise self.main
        return self.main

    def queue(self, *entries):
        with ht.edit_queue(self.path) as queue:
            queue["entries"] = list(entries)
        for e in entries:
            self.statuses.setdefault(e["agent"], "idle")

    def entry(self, agent):
        return ht.find_entry(ht.read_queue(self.path)["entries"], agent)

    def watcher(self, agent, slots=1):
        self.watchers[agent] = ht.QueueWatcher(agent, self.path, "main", slots, self.forge, self.INTERVAL,
                                               now=lambda: self.clock, awake=lambda: self.clock - self.asleep)
        self.watchers[agent].start()
        return self.watchers[agent]

    def tick(self, agent, advance=INTERVAL):
        self.clock += advance
        return self.watchers[agent].tick()

    def ticks(self, agent, count=12):
        """The first event within COUNT polls, or None."""
        return next((e for e in (self.tick(agent) for _ in range(count)) if e), None)


class Watcher(WatcherTest):
    def two(self, **b):
        self.forge = QueueForge(a={}, b=b)
        self.queue(entry("a", "review", mr=1), entry("b", mr=2))
        self.watcher("a"), self.watcher("b")

    def test_a_clean_move_of_main_wakes_no_one(self):
        self.two()
        self.main = "m2"
        self.assertIsNone(self.ticks("a"))
        self.assertIsNone(self.ticks("b"))

    def test_the_next_agent_gets_its_turn_when_the_one_ahead_is_merged(self):
        self.two()
        self.assertIsNone(self.tick("b"))
        self.forge.of("a")["state"], self.main = "merged", "m2"
        event = self.tick("b")
        self.assertEqual((event["event"], event["mr"]), ("turn", 2))
        self.assertEqual((self.entry("a")["state"], self.entry("b")["state"]), ("done", "turn"))

    def test_a_closed_mr_ahead_frees_the_turn_without_main_moving(self):
        self.two()
        self.tick("b")
        self.forge.of("a")["state"] = "closed"
        self.assertEqual(self.ticks("b")["event"], "turn")

    def test_only_one_of_two_watchers_gets_a_free_slot(self):
        self.forge = QueueForge(b={}, c={})
        self.queue(entry("b", mr=1), entry("c", mr=2))
        self.watcher("b"), self.watcher("c")
        self.assertIsNone(self.tick("c"))
        self.assertEqual(self.tick("b")["event"], "turn")
        self.assertIsNone(self.tick("c"))

    def test_an_mr_that_opens_at_its_turn_is_not_looked_for_before(self):
        self.forge.find = lambda branch: self.fail("there is no MR to find yet") if branch == "feat/b" else None
        self.queue(entry("a", "review"), entry("b", opens="at-turn"))
        self.watcher("b")
        self.assertIsNone(self.ticks("b"))

    def test_the_agents_mr_is_found_by_its_branch(self):
        self.forge = QueueForge(a={}, b={})
        self.queue(entry("a", "review"), entry("b"))
        self.watcher("b")
        self.tick("b")
        self.assertEqual((self.entry("b")["mr"], self.entry("b")["url"]), (2, "https://forge/2"))

    def test_an_older_mr_from_the_same_branch_name_is_not_taken_for_this_one(self):
        self.forge = QueueForge(a={"state": "merged", "sha": "old"})
        self.queue(entry("a", "review"))
        self.watcher("a")
        self.assertIsNone(self.ticks("a"))
        self.forge.of("a")["sha"] = "s1"
        self.assertEqual(self.ticks("a")["event"], "merged")

    def test_a_conflict_wakes_the_next_in_line_once_per_move(self):
        self.two()
        self.conflicts["b"] = ["src/x.ts"]
        event = self.tick("b")
        self.assertEqual((event["event"], event["conflicts"]), ("conflict", ["src/x.ts"]))
        self.watcher("b")
        self.assertIsNone(self.tick("b"))
        self.main = "m2"
        self.assertEqual(self.tick("b")["event"], "conflict")

    def test_a_conflict_further_back_is_recorded_but_wakes_no_one(self):
        self.forge = QueueForge(a={}, b={}, c={})
        self.queue(entry("a", "review", mr=1), entry("b", mr=2), entry("c", mr=3))
        self.watcher("c")
        self.conflicts["c"] = ["src/x.ts"]
        self.assertIsNone(self.ticks("c"))
        self.assertEqual(self.entry("c")["conflict"], ["src/x.ts"])

    def test_a_conflict_wakes_an_mr_in_review(self):
        self.two()
        self.conflicts["a"] = ["src/x.ts"]
        self.assertEqual(self.tick("a")["event"], "conflict")

    def test_a_merged_or_closed_mr_ends_its_own_watch(self):
        for state in ("merged", "closed"):
            self.two()
            self.forge.of("a")["state"] = state
            self.assertEqual(self.tick("a")["event"], state)
            self.assertEqual(self.entry("a")["state"], "done")

    def test_a_failed_pipeline_wakes_the_agent_once_per_commit(self):
        self.two()
        self.forge.of("a")["head_pipeline"] = {"id": 5, "status": "failed"}
        self.assertEqual(self.tick("a")["event"], "pipeline-failed")
        self.watcher("a")
        self.assertIsNone(self.ticks("a"))
        self.forge.of("a").update(sha="s2", head_pipeline={"id": 6, "status": "failed"})
        self.assertEqual(self.ticks("a")["event"], "pipeline-failed")

    def test_review_comments_wake_the_agent_once_the_reviewer_pauses(self):
        self.two()
        self.forge.notes[1] = [note("n1")]
        self.assertIsNone(self.tick("a"))
        self.forge.notes[1] = [note("n2"), note("n1")]
        self.assertIsNone(self.tick("a"))
        event = self.tick("a")
        self.assertEqual((event["event"], [f["id"] for f in event["feedback"]]), ("review-comments", ["n2", "n1"]))
        self.watcher("a")
        self.assertIsNone(self.ticks("a"))
        self.forge.notes[1].insert(0, note("n3"))
        self.assertEqual([f["id"] for f in self.ticks("a")["feedback"]], ["n3"])

    def test_things_that_happen_together_arrive_as_one_wake_up(self):
        self.two()
        self.conflicts["a"] = ["f"]
        self.forge.of("a")["head_pipeline"] = {"id": 5, "status": "failed"}
        event = self.tick("a")
        self.assertEqual((event["event"], event["also"]), ("conflict", ["pipeline-failed"]))
        self.watcher("a")
        self.assertIsNone(self.ticks("a"))

    def test_an_mr_approved_while_waiting_moves_ahead(self):
        self.forge = QueueForge(a={}, b={}, c={"approvals": {"approved": True, "by": ["alice"]}})
        self.queue(entry("a", "review", mr=1), entry("b", mr=2), entry("c", mr=3))
        self.watcher("b"), self.watcher("c")
        self.tick("c"), self.tick("b", 0)
        self.forge.of("a")["state"], self.main = "merged", "m2"
        self.assertIsNone(self.tick("b"))
        self.assertEqual(self.tick("c", 0)["event"], "turn")

    def test_a_dead_watcher_is_passed_over_and_its_agent_reminded_once(self):
        self.queue(entry("a", lease_until=NOW + 10), entry("b"))
        self.watcher("b")
        self.assertEqual(self.tick("b")["event"], "turn")
        self.assertEqual(self.reminded, ["a"])
        self.watcher("b")
        self.tick("b")
        self.assertEqual(self.reminded, ["a"])

    def test_an_agent_at_a_prompt_or_gone_is_not_sent_a_reminder(self):
        self.queue(entry("a", lease_until=NOW + 10), entry("b", "review"))
        self.watcher("b")
        self.statuses["a"] = "blocked"
        self.tick("b")
        del self.statuses["a"]
        self.tick("b")
        self.assertEqual(self.reminded, [])

    def test_after_a_sleep_no_one_is_judged_until_the_others_had_time_to_poll(self):
        self.queue(entry("a"), entry("b"))
        self.watcher("a"), self.watcher("b")
        with ht.edit_queue(self.path) as queue:
            queue["entries"][0]["state"] = "turn"
        self.assertIsNone(self.tick("b"))
        self.assertIsNone(self.tick("b", advance=8 * HOUR))
        self.assertEqual((self.reminded, self.entry("a")["state"]), ([], "turn"))
        self.assertIsNone(self.tick("b"))
        self.assertEqual(self.ticks("b")["event"], "turn")

    def test_many_short_sleeps_count_as_sleep(self):
        self.queue(entry("a", "turn"), entry("b"))
        self.watcher("a"), self.watcher("b")
        with ht.edit_queue(self.path) as queue:
            queue["entries"][0]["state"] = "turn"
        self.tick("b")
        for _ in range(12):
            self.asleep += 4 * self.INTERVAL
            self.assertIsNone(self.tick("b", advance=5 * self.INTERVAL))
        self.assertEqual((self.reminded, self.entry("a")["state"]), ([], "turn"))
        self.assertEqual(self.ticks("b", ht.QUEUE_LEASE_POLLS + 1)["event"], "turn")

    def test_a_sleep_during_a_poll_judges_no_one_either(self):
        self.queue(entry("a", "turn"), entry("b"))
        self.watcher("b")
        self.assertIsNone(self.tick("b"))

        def sleeps(path, target):
            self.clock += 8 * HOUR
            return "m1"

        with mock.patch.object(ht, "remote_head", sleeps):
            self.assertIsNone(self.tick("b"))
        self.assertIsNone(self.tick("b"))
        self.assertEqual((self.reminded, self.entry("a")["state"]), ([], "turn"))

    def test_after_a_sleep_a_watcher_whose_calls_time_out_still_has_time_to_poll(self):
        self.queue(entry("a", "review"), entry("b", "review"))
        self.watcher("a"), self.watcher("b")
        self.tick("b"), self.tick("b", advance=8 * HOUR)
        for _ in range(ht.QUEUE_LEASE_POLLS - 1):
            self.tick("b")
        self.assertEqual(self.reminded, [])
        self.ticks("b", 3)
        self.assertEqual(self.reminded, ["a"])

    def test_the_lease_outlasts_the_slowest_poll_that_still_works(self):
        slowest = ht.HERDR_TIMEOUT + 2 * ht.GIT_NETWORK_TIMEOUT + ht.LOCK_TIMEOUT + ht.FORGE_TIMEOUT
        backoff = 1.1 * ht.QUEUE_MAX_BACKOFF * ht.QUEUE_INTERVAL_SECONDS
        self.assertGreater(ht.QUEUE_LEASE_POLLS * ht.QUEUE_INTERVAL_SECONDS, slowest + backoff)

    def test_the_lease_runs_from_the_end_of_a_poll(self):
        self.two()

        def slow(path, target):
            self.clock += 300
            return "m1"

        with mock.patch.object(ht, "remote_head", slow):
            self.tick("b")
        self.assertEqual(self.entry("b")["lease_until"], self.clock + ht.QUEUE_LEASE_POLLS * self.INTERVAL)

    def test_each_poll_renews_the_lease_and_a_wake_up_gives_time_to_work(self):
        self.two()
        self.tick("b")
        self.assertGreater(self.entry("b")["lease_until"], self.clock + 3 * self.INTERVAL)
        self.conflicts["b"] = ["f"]
        self.main = "m2"
        self.tick("b")
        self.assertEqual(self.entry("b")["lease_until"], self.clock + ht.QUEUE_BUSY_SECONDS)

    def test_a_second_watcher_for_one_agent_replaces_the_first(self):
        self.two()
        first = self.watchers["a"]
        self.watcher("a")
        self.assertEqual(first.tick()["event"], "replaced")
        self.assertIsNone(self.tick("a"))

    def test_an_agent_the_owner_holds_while_it_waits_is_told_so(self):
        self.two()
        ht.change_entry(self.path, "b", "held", "PROJ-9 goes first")
        event = self.tick("b")
        self.assertEqual((event["event"], event["detail"]), ("held", "PROJ-9 goes first"))
        text = ht.next_step(event, {}, "main")
        self.assertIn("PROJ-9 goes first", text)
        self.assertIn("until you are told", text)

    def test_starting_to_wait_clears_a_hold(self):
        self.queue(entry("a", "review"), entry("b", "held", reason="which rule wins?"))
        self.watcher("b")
        self.assertEqual((self.entry("b")["state"], self.entry("b")["reason"]), ("waiting", None))

    def failing_for(self, agent, seconds):
        """Poll for SECONDS and return the event that ended it, if any."""
        end = self.clock + seconds
        while self.clock + self.INTERVAL <= end:
            event = self.tick(agent)
            if event:
                return event

    def test_errors_are_ridden_out_and_only_a_long_run_of_them_wakes_the_agent(self):
        self.two()
        self.main = ht.HerdrError("Could not resolve host")
        self.assertIsNone(self.failing_for("b", ht.QUEUE_GIVE_UP_SECONDS))
        self.assertGreater(self.entry("b")["lease_until"], self.clock)
        event = self.tick("b")
        self.assertEqual(event["event"], "error")
        self.assertIn("resolve host", event["detail"])

    def test_one_good_poll_starts_the_count_again(self):
        self.two()
        for _ in range(2):
            self.main = ht.HerdrError("offline")
            self.assertIsNone(self.failing_for("b", ht.QUEUE_GIVE_UP_SECONDS))
            self.main = "m1"
            self.assertIsNone(self.tick("b"))

    def test_slow_failures_end_the_wait_as_soon_as_quick_ones(self):
        self.two()
        began = self.clock

        def hang(path, target):
            self.clock += ht.GIT_NETWORK_TIMEOUT
            raise ht.HerdrError("git ls-remote timed out")

        with mock.patch.object(ht, "remote_head", hang):
            event = self.watchers["b"].run(sleep=lambda s: setattr(self, "clock", self.clock + s))
        self.assertEqual(event["event"], "error")
        self.assertLess(self.clock - began, ht.QUEUE_GIVE_UP_SECONDS + 10 * self.INTERVAL)

    def test_a_night_asleep_is_not_a_long_run_of_errors(self):
        self.two()
        self.main = ht.HerdrError("offline")
        self.tick("b")
        self.asleep += 8 * HOUR
        self.assertIsNone(self.tick("b", advance=8 * HOUR + self.INTERVAL))

    def test_a_watcher_that_gave_up_shows_as_unwatched_at_once(self):
        self.two()
        self.main = ht.HerdrError("offline")
        self.assertEqual(self.failing_for("b", 2 * ht.QUEUE_GIVE_UP_SECONDS)["event"], "error")
        queue = dict(ht.read_queue(self.path), repo="r", target="main")
        self.assertRegex(ht.format_queues([queue], set(), self.clock + 1), r"b +waiting .*unwatched")

    def test_a_forge_that_keeps_failing_is_noticed_although_git_works(self):
        self.two()
        self.forge.error = "401 Unauthorized"
        self.assertIn("401", self.failing_for("b", 2 * ht.QUEUE_GIVE_UP_SECONDS)["detail"])

    def wait_on_a_forge_cli(self, code, timeout=ht.FORGE_TIMEOUT):
        self.queue(entry("b", "review", mr=1))
        self.forge = ht.GitLabForge(".")
        watcher = self.watcher("b")
        with stand_in(code), mock.patch.object(ht, "FORGE_TIMEOUT", timeout), \
                mock.patch.object(ht, "QUEUE_GIVE_UP_SECONDS", 5 * self.INTERVAL):
            return watcher.run(sleep=lambda s: setattr(self, "clock", self.clock + s))

    def test_a_forge_cli_that_hangs_every_time_ends_the_wait(self):
        event = self.wait_on_a_forge_cli(HANG, timeout=0.2)
        self.assertEqual((event["event"], "timed out" in event["detail"]), ("error", True))

    def test_a_forge_cli_that_drops_every_time_ends_the_wait(self):
        event = self.wait_on_a_forge_cli("print('{\"iid\": 1,')")
        self.assertEqual((event["event"], "not JSON" in event["detail"]), ("error", True))

    def test_a_dropped_forge_connection_is_retried_until_it_answers(self):
        self.two()
        self.forge.error = "connection reset by peer"

        def sleep(seconds):
            self.clock += seconds
            if self.watchers["b"].errors["forge"] == 3:
                self.forge.error = None
                self.forge.of("a")["state"] = "merged"

        self.assertEqual(self.watchers["b"].run(sleep=sleep)["event"], "turn")

    def test_a_healthy_wait_has_no_time_limit(self):
        self.two()
        for _ in range(3 * ht.QUEUE_GIVE_UP_SECONDS // self.INTERVAL):
            self.assertIsNone(self.tick("b"))

    def test_the_forge_is_asked_less_often_than_git(self):
        self.forge = QueueForge(a={})
        self.queue(entry("a", "review", mr=1))
        self.watcher("a")
        self.ticks("a", 11)
        self.assertLessEqual(self.forge.views, 3)

    def test_run_sleeps_between_polls_and_backs_off_on_errors(self):
        self.two()
        sleeps, watcher = [], self.watchers["b"]
        self.main = ht.HerdrError("offline")

        def sleep(seconds):
            sleeps.append(seconds)
            self.clock += seconds
            if len(sleeps) == 4:
                self.main = "m2"
                self.forge.of("a")["state"] = "merged"

        self.assertEqual(watcher.run(sleep=sleep, jitter=lambda: 1.0)["event"], "turn")
        self.assertEqual(sleeps, [120, 180, 180, 180])
        self.assertLess(max(sleeps), ht.QUEUE_LEASE_POLLS * self.INTERVAL)


def run_git(path, *args):
    subprocess.run(["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True,
                   capture_output=True)


class QueueGit(unittest.TestCase):
    """The git commands the watcher relies on, in real repositories."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.origin, self.work = os.path.join(self.root, "o.git"), os.path.join(self.root, "work")
        subprocess.run(["git", "init", "-q", "--bare", self.origin], check=True)
        subprocess.run(["git", "clone", "-q", self.origin, self.work], check=True, capture_output=True)
        run_git(self.work, "checkout", "-q", "-b", "main")
        self.commit("f", "1\n2\n3\n")
        self.push()

    def commit(self, name, text):
        with open(os.path.join(self.work, name), "w") as handle:
            handle.write(text)
        run_git(self.work, "add", ".")
        run_git(self.work, "commit", "-q", "-m", name)
        return ht.git(self.work, "rev-parse", "HEAD")[1]

    def push(self):
        run_git(self.work, "push", "-q", "origin", "main")

    def test_conflicts_are_predicted_without_touching_the_worktree(self):
        run_git(self.work, "checkout", "-q", "-b", "feat")
        self.commit("f", "1\ntwo\n3\n")
        run_git(self.work, "checkout", "-q", "main")
        clean = self.commit("g", "x\n")
        clash = self.commit("f", "1\ndeux\n3\n")
        run_git(self.work, "checkout", "-q", "feat")
        self.assertEqual(ht.conflict_files(self.work, clean), [])
        self.assertEqual(ht.conflict_files(self.work, clash), ["f"])
        self.assertEqual(ht.git(self.work, "status", "--porcelain")[1], "")

    def test_a_git_that_cannot_predict_says_unknown(self):
        self.assertIsNone(ht.conflict_files(self.work, "0" * 40))

    def test_the_remote_head_and_a_missing_branch(self):
        self.assertEqual(ht.remote_head(self.work, "main"), ht.git(self.work, "rev-parse", "HEAD")[1])
        with self.assertRaisesRegex(ht.HerdrError, "no branch nope"):
            ht.remote_head(self.work, "nope")

    def test_an_unreachable_remote_is_a_helper_error(self):
        run_git(self.work, "remote", "set-url", "origin", os.path.join(self.root, "gone.git"))
        with self.assertRaises(ht.HerdrError):
            ht.remote_head(self.work, "main")

    def worktrees(self):
        trees = [os.path.join(self.root, "w%d" % n) for n in range(4)]
        for n, tree in enumerate(trees):
            run_git(self.work, "worktree", "add", "-q", "-b", "b%d" % n, tree, "main")
        return trees

    def test_worktrees_of_one_repo_fetch_one_at_a_time(self):
        trees, inside, seen = self.worktrees(), [], []

        def fetch(path, *args):
            inside.append(path)
            time.sleep(0.2)
            seen.append(len(inside))
            inside.remove(path)

        with mock.patch.object(ht, "git_network", fetch):
            threads = [threading.Thread(target=ht.fetch_branch, args=(tree, "main")) for tree in trees]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(seen, [1] * 4)

    def test_worktrees_of_one_repo_can_all_fetch_at_once(self):
        trees = self.worktrees()
        pusher = os.path.join(self.root, "pusher")
        subprocess.run(["git", "clone", "-q", "-b", "main", self.origin, pusher], check=True, capture_output=True)
        scripts = os.path.dirname(os.path.abspath(ht.__file__))
        code = "import sys; sys.path.insert(0, sys.argv[1]); import herdr_tools as ht; ht.fetch_branch(sys.argv[2], 'main')"
        for turn in range(20):
            run_git(pusher, "commit", "-q", "--allow-empty", "-m", "c%d" % turn)
            run_git(pusher, "push", "-q", "origin", "main")
            head = ht.git(pusher, "rev-parse", "HEAD")[1]
            fetches = [subprocess.Popen([sys.executable, "-c", code, scripts, tree]) for tree in trees]
            self.assertEqual([f.wait() for f in fetches], [0] * 4)
            self.assertEqual(ht.git(trees[0], "cat-file", "-t", head), (0, "commit"))

    def test_network_git_never_prompts_and_keeps_the_repos_ssh_command(self):
        run_git(self.work, "config", "core.sshCommand", "ssh -i key")
        with mock.patch.dict(os.environ):
            os.environ.pop("GIT_SSH_COMMAND", None)
            env = ht.unattended_git_env(self.work)
        self.assertEqual((env["GIT_TERMINAL_PROMPT"], env["GIT_SSH_COMMAND"]), ("0", "ssh -i key -o BatchMode=yes"))


class QueueCli(base.CliTest):
    """The queue commands through main(), for agents whose worktrees share one repo."""

    def setUp(self):
        super().setUp()
        self.profile = ht.resolve_profile(None, "git@github.com:acme/app.git")
        self.branch = "feat/a"
        for name, fake in {
            "queue_context": lambda path: {"main": base.REPO, "path": ht.queue_path("acme/app", "main"),
                                           "target": "main", "worktree": path, "branch": self.branch,
                                           "profile": self.profile},
        }.items():
            patcher = mock.patch.object(ht, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in ("a", "b", "c"):
            _, _, pane = self.fake.add_workspace(name, worktree=base.linked("/code/repo-" + name))
            self.fake.add_agent(name, pane)

    def run_ok(self, *argv):
        code, out, err = self.run_main("queue", *argv)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def join(self, name, *extra):
        self.branch = "feat/" + name
        return self.run_ok("join", "--name", name, "--path", "/code/repo-" + name, *extra)

    def entries(self):
        return ht.read_queue(ht.queue_path("acme/app", "main"))["entries"]

    def states(self):
        return {e["agent"]: e["state"] for e in self.entries()}

    def test_the_first_to_join_has_the_turn_and_uses_the_projects_normal_mr_command(self):
        joined = self.join("a")
        self.assertEqual((joined["turn"], joined["ahead"]), (True, []))
        self.assertIn("`gh pr create`", joined["next"])
        self.assertIn("queue ready --name a", joined["next"])

    def test_the_next_one_opens_a_draft_and_waits(self):
        self.join("a")
        joined = self.join("b")
        self.assertEqual((joined["turn"], joined["ahead"]), (False, ["a"]))
        self.assertIn("`gh pr create --draft`", joined["next"])
        self.assertIn("queue wait --name b", joined["next"])

    def test_without_draft_commands_it_opens_nothing_until_its_turn(self):
        self.profile = ht.resolve_profile({"brief": {"mr_create": "npm run mr"}}, "git@github.com:acme/app.git")
        self.join("a")
        joined = self.join("b")
        self.assertIn("Don't push", joined["next"])
        self.assertNotIn("npm run mr", joined["next"])
        self.assertEqual(self.entries()[1]["opens"], "at-turn")

    def test_joining_again_keeps_the_place(self):
        self.join("a"), self.join("b"), self.join("c")
        self.assertEqual(self.join("b")["ahead"], ["a"])
        self.assertEqual([e["agent"] for e in self.entries()], ["a", "b", "c"])

    def test_joining_after_being_done_is_a_new_place(self):
        self.join("a"), self.join("b")
        self.run_ok("leave", "--name", "a")
        self.assertEqual(self.join("a")["ahead"], ["b"])

    def test_after_an_agent_nobody_knows_is_dropped_and_said_so(self):
        joined = self.join("a", "--after", "b", "--after", "ghost")
        self.assertEqual((joined["turn"], joined["after"], joined["unknown_after"]), (False, ["b"], ["ghost"]))

    def test_a_project_with_the_queue_off_refuses(self):
        self.profile = ht.resolve_profile({"queue": {"enabled": False}}, "")
        code, _, err = self.run_main("queue", "join", "--name", "a")
        self.assertEqual(code, 1)
        self.assertIn("queue.enabled", err)

    def test_joining_from_the_target_branch_is_refused(self):
        for self.branch in ("main", ""):
            self.assertEqual(self.run_main("queue", "join", "--name", "a")[0], 1)

    def test_ready_needs_the_turn(self):
        self.join("a"), self.join("b")
        self.assertEqual(self.run_ok("ready", "--name", "a")["state"], "review")
        code, _, err = self.run_main("queue", "ready", "--name", "b")
        self.assertEqual(code, 1)
        self.assertIn("not b's turn", err)

    def test_a_hold_gives_the_turn_away_and_keeps_the_place(self):
        self.join("a"), self.join("b")
        self.run_ok("hold", "--name", "a", "--reason", "which rule wins?")
        self.assertEqual(self.entries()[0]["reason"], "which rule wins?")
        self.assertTrue(self.join("b")["turn"])
        self.assertEqual(self.states(), {"a": "held", "b": "turn"})

    def test_an_agent_in_no_queue_is_an_error(self):
        for argv in (("ready", "--name", "x"), ("hold", "--name", "x", "--reason", "r"), ("leave", "--name", "x"),
                     ("wait", "--name", "x"), ("move", "x", "--first")):
            code, _, err = self.run_main("queue", *argv)
            self.assertEqual((code, "x is in no MR queue" in err), (1, True), argv)

    def test_move_reorders(self):
        self.join("a"), self.join("b"), self.join("c")
        self.run_ok("move", "c", "--before", "b")
        self.assertEqual([e["agent"] for e in self.entries()], ["a", "c", "b"])
        self.run_ok("move", "b", "--first")
        self.assertEqual([e["agent"] for e in self.entries()], ["b", "a", "c"])

    def test_list_shows_the_order_and_what_each_waits_for(self):
        self.join("a"), self.join("b", "--after", "a"), self.join("c")
        self.run_ok("hold", "--name", "c", "--reason", "which rule wins?")
        with ht.edit_queue(ht.queue_path("acme/app", "main")) as queue:
            queue["entries"][1].update(mr=7, conflict=["src/x.ts"], lease_until=0)
        code, out, _ = self.run_main("queue", "list")
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertIn(base.REPO, lines[0])
        self.assertRegex(lines[1], r"1 +a +turn")
        self.assertRegex(lines[2], r"2 +b +waiting +#7 .*after a.*conflicts: src/x.ts.*unwatched")
        self.assertRegex(lines[3], r"3 +c +held .*which rule wins\?")
        self.assertEqual(len(json.loads(self.run_main("queue", "list", "--json")[1])[0]["entries"]), 3)

    def test_an_empty_list_says_so(self):
        self.assertIn("No MRs", self.run_main("queue", "list")[1])

    def wait(self, event, kind="claude"):
        self.join("a"), self.join("b")
        self.fake.agents["b"]["agent"] = kind
        sent = []
        with mock.patch.object(ht.QueueWatcher, "run", lambda watcher: event), \
                mock.patch.object(ht, "forge_for", lambda profile: None), \
                mock.patch.object(ht, "deliver", lambda name, **kw: sent.append((name, kw["text"]))):
            code, out, _ = self.run_main("queue", "wait", "--name", "b")
        return code, json.loads(out), sent

    EVENT = {"event": "turn", "also": [], "agent": "b", "mr": 7, "state": "turn"}

    def test_wait_prints_the_event_and_what_to_do_next(self):
        code, event, sent = self.wait(self.EVENT)
        self.assertEqual((code, event["event"], sent), (0, "turn", []))
        self.assertIn("`gh pr ready 7`", event["next"])

    def test_an_agent_that_background_commands_do_not_wake_gets_the_event_as_a_message(self):
        _, _, sent = self.wait(self.EVENT, kind="codex")
        self.assertEqual(sent[0][0], "b")
        self.assertIn("gh pr ready 7", sent[0][1])

    def test_a_replaced_watcher_messages_no_one(self):
        self.assertEqual(self.wait({"event": "replaced", "agent": "b"}, kind="codex")[2], [])

    def test_a_long_run_of_errors_exits_1_and_says_to_wait_again(self):
        code, event, _ = self.wait(dict(self.EVENT, event="error", detail="401"))
        self.assertEqual(code, 1)
        self.assertRegex(event["next"], r"stopped.*queue wait --name b` again")

    def test_a_queue_that_stays_locked_exits_1_and_says_to_wait_again(self):
        self.join("a")
        with mock.patch.object(ht.QueueWatcher, "run", side_effect=ht.HerdrError("Another process has held the lock")), \
                mock.patch.object(ht, "forge_for", lambda profile: None):
            code, out, err = self.run_main("queue", "wait", "--name", "a")
        self.assertEqual((code, out), (1, ""))
        self.assertRegex(err, r"(?s)held the lock.*stopped.*queue wait --name a` again")

    def test_only_an_mr_with_the_turn_or_in_review_is_told_to_push(self):
        for event in ("conflict", "pipeline-failed", "review-comments"):
            for state, pushes in (("review", True), ("waiting", False)):
                text = ht.next_step({"event": event, "also": [], "agent": "b", "mr": 7, "state": state},
                                    self.profile["brief"], "main")
                self.assertEqual("Push once" in text, pushes, (event, state))
                self.assertEqual("Don't push" in text, not pushes, (event, state))

    def test_events_that_come_together_each_get_their_step(self):
        text = ht.next_step({"event": "conflict", "also": ["review-comments"], "agent": "b", "mr": 7,
                             "state": "review"}, self.profile["brief"], "main")
        self.assertIn("Rebase on origin/main", text)
        self.assertIn("comment", text)

    def test_braces_in_a_projects_commands_are_left_alone(self):
        brief = {"mr_create": "mr --body '{x}'", "mr_draft": None, "mr_ready": None}
        self.assertIn("{x}", ht.next_step(dict(self.EVENT, mr=None), brief, "main"))

    def test_an_agent_herdr_does_not_know_is_refused_before_the_wait_not_after(self):
        self.join("a")
        del self.fake.agents["a"]
        with mock.patch.object(ht.QueueWatcher, "run", lambda watcher: self.fail("must not start")), \
                mock.patch.object(ht, "forge_for", lambda profile: None):
            self.assertEqual(self.run_main("queue", "wait", "--name", "a")[0], 1)

    def test_retiring_an_agent_takes_it_out_of_the_queue(self):
        self.join("a"), self.join("b")
        ht.retire_close("a")
        self.assertEqual(self.states(), {"a": "done", "b": "waiting"})


class QueueContext(base.HomeTest):
    def test_it_reads_the_repo_from_a_linked_worktree(self):
        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        origin, work, tree = (os.path.join(root, n) for n in ("o.git", "work", "tree"))
        subprocess.run(["git", "init", "-q", "--bare", "-b", "trunk", origin], check=True)
        subprocess.run(["git", "clone", "-q", origin, work], check=True, capture_output=True)
        run_git(work, "checkout", "-q", "-B", "trunk")
        run_git(work, "commit", "-q", "--allow-empty", "-m", "x")
        run_git(work, "push", "-q", "origin", "trunk")
        run_git(work, "remote", "set-head", "origin", "trunk")
        run_git(work, "worktree", "add", "-q", "-b", "feat/a", tree)
        os.makedirs(os.path.join(tree, "sub"))
        context = ht.queue_context(os.path.join(tree, "sub"))
        self.assertEqual((context["target"], context["branch"]), ("trunk", "feat/a"))
        self.assertTrue(ht.same_path(context["worktree"], tree))
        self.assertTrue(ht.same_path(context["main"], work))
        self.assertEqual(context["path"], ht.queue_context(work)["path"])


class LandWithAQueue(unittest.TestCase):
    """`land a b c` keeps waiting for agents whose turn has not come, instead of failing them."""

    def run_queue(self, outcomes, states):
        clock = {"t": 0}

        def land(agent):
            item = outcomes[agent].pop(0) if len(outcomes[agent]) > 1 else outcomes[agent][0]
            if isinstance(item, Exception):
                raise item
            return item

        def sleep(seconds):
            clock["t"] += seconds
        return ht.land_queue(list(outcomes), land, lambda *a: self.fail("nobody conflicts"), 10, 1, sleep=sleep,
                             now=lambda: clock["t"], queue_state=lambda agent: states[agent].pop(0)
                             if len(states[agent]) > 1 else states[agent][0])

    MERGED = {"state": "merged", "iid": 3}

    def test_a_waiting_agent_is_landed_once_it_is_reviewed(self):
        results = self.run_queue(
            {"a": [self.MERGED], "b": [ht.HerdrError("MR needs 1 approval from someone other than its author."),
                                       self.MERGED]},
            {"a": ["review"], "b": ["waiting", "turn", "review", "review"]})
        self.assertEqual([r["result"] for r in results], ["merged", "merged"])

    def test_one_still_waiting_at_the_deadline_is_reported(self):
        results = self.run_queue({"a": [self.MERGED]}, {"a": ["held"]})
        self.assertEqual((results[0]["result"], "held" in results[0]["detail"]), ("queued", True))

    def test_another_refusal_in_review_still_fails(self):
        results = self.run_queue({"a": [ht.HerdrError("head pipeline failed.")]}, {"a": ["review"]})
        self.assertEqual(results[0]["result"], "failed")

    def test_an_agent_outside_the_queue_behaves_as_before(self):
        results = self.run_queue({"a": [ht.HerdrError("MR needs 1 approval from someone other than its author.")]},
                                 {"a": [None]})
        self.assertEqual(results[0]["result"], "failed")

    def test_a_queued_report_is_never_ready_to_land(self):
        report = base.READY_REPORT.replace("state: mr-open", "state: queued")
        self.assertFalse(ht.report_ready(ht.parse_status_report(report)))


class HealthWithAQueue(base.HealthTest):
    def enqueue(self, state, **fields):
        self.write_report("queued", base.minutes(0))
        self.set_pane("idle", 2)
        with ht.edit_queue(ht.queue_path("x/app", "main")) as queue:
            queue["entries"] = [dict(entry(self.CHILD, state), lease_until=base.minutes(60), **fields)]

    def kinds(self, at):
        return [p["kind"] for p in self.check(at)["problems"]]

    def test_waiting_in_the_queue_is_not_a_problem(self):
        self.enqueue("waiting")
        self.assertEqual(self.kinds(0) + self.kinds(30), [])

    def test_a_dead_watcher_and_a_hold_are(self):
        self.enqueue("waiting")
        self.assertEqual(self.kinds(61), ["unwatched"])
        self.enqueue("held", reason="which rule wins?")
        result = self.check(0)
        self.assertEqual([p["kind"] for p in result["problems"]], ["held"])
        self.assertIn("which rule wins?", result["problems"][0]["evidence"])

    def test_a_watch_reports_each_only_once(self):
        self.enqueue("held")
        clock = [base.minutes(0)]

        def sleep(seconds):
            clock[0] += seconds
            ht.update_record(self.CHILD, "retired", state="retired")
        watch = lambda: ht.health_watch("irt-102", [], sleep=sleep, now=lambda: clock[0])
        self.assertEqual([p["kind"] for p in watch()["problems"]], ["held"])
        self.assertEqual(watch()["problems"], [])


class QueueDocs(unittest.TestCase):
    ROOT = os.path.dirname(base.PLUGIN_ROOT)

    def read(self, *parts):
        with open(os.path.join(self.ROOT, *parts), encoding="utf-8") as handle:
            return handle.read()

    def test_the_readme_names_every_skill(self):
        readme = self.read("README.md")
        for skill in os.listdir(os.path.join(base.PLUGIN_ROOT, "skills")):
            self.assertRegex(readme, r"\| `/herdr:%s[ `]" % skill)

    def test_the_profile_fields_are_documented(self):
        profiles = self.read("herdr", "PROFILES.md")
        for field in ("brief.mr_draft", "brief.mr_ready", "queue.enabled", "queue.review_slots"):
            self.assertIn("`%s`" % field, profiles)

    def test_the_brief_template_knows_the_queued_state(self):
        self.assertIn("| queued |", self.read("herdr", "skills", "spawn", "references", "brief-template.md"))
