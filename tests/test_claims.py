"""give, release and status through the real binary, with a fake gh."""
import calendar, itertools, json, os, subprocess, time, unittest

from flowlib import ROOT, SHA, TREE, Flow, blob

ROUTE = "repos/maya/tide/issues/1/comments"
OTHER = "e" * 40


def stamp(seconds_ago=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds_ago))


_urls = itertools.count(1)


def marked(kind):
    return f"<!-- barnraise kind={kind} commit={SHA} -->\ntext"


def comment(kind, who, ago=0, when=None, now=None, original=None, history=None):
    """A comment first posted as a `kind` marker. `now` is its edited text;
    `original` replaces what it first said (for an ordinary comment edited later)."""
    made = when or stamp(ago)
    first = marked(kind) if original is None else original
    out = {"body": first if now is None else now, "html_url": f"https://github.test/c/{next(_urls)}",
           "user": {"login": who}, "created_at": made, "updated_at": made}
    if now is not None or original is not None:
        out.update(body=marked(kind) if now is None else now, original=first, updated_at=stamp(-1))
    if history:
        out["history"] = history
    return out


class Claims(Flow):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(ROOT, "barnraise")
        self.set_request()
        def fn(db):
            data = b"hello\n"
            db["get"][f"repos/maya/tide/git/commits/{SHA}"] = {"sha": SHA, "tree": {"sha": TREE}}
            db["get"][f"repos/maya/tide/git/trees/{TREE}"] = {"truncated": False, "tree": [
                {"path": "src/a", "mode": "100644", "sha": blob(data), "size": len(data)}]}
            db["get"][f"repos/maya/tide/git/blobs/{blob(data)}"] = {"content": "aGVsbG8K\n"}
        self.edit(fn)

    def set_request(self, commit=SHA, **issue):
        doc = json.dumps({"v": 1, "commit": commit, "scope": ["src/"], "question": "Safe?"})
        self.add_issue("maya", "tide", 1, body=f"```barnraise-request\n{doc}\n```", **issue)

    def comments(self, *items):
        self.edit(lambda db: db["comments"].update({ROUTE: list(items)}))

    def cli(self, *args):
        return self.run_probe(*args)

    def approve(self, verb="give", target="maya/tide#1"):
        code, out = self.cli(verb, target)
        self.assertEqual((code, out.get("posted")), (0, False), out)
        return self.cli(verb, target, "--approve", out["digest"])

    def job_files(self):
        return os.path.join(self.state, "jobs", "maya_tide_1")

    def active(self):
        return self.cli("status")[1]["active"]


class GiveTest(Claims):
    def test_preview_claims_and_fetches_nothing(self):
        code, out = self.cli("give", "maya/tide#1")
        self.assertEqual((code, out["posted"]), (0, False))
        self.assertIn("4 hours", out["preview"]["body"])
        self.assertEqual((self.posts(), self.active()), ([], False))
        self.assertFalse(os.path.exists(self.job_files()))
        time.sleep(1.1)
        self.assertEqual(self.cli("give", "maya/tide#1")[1]["digest"], out["digest"], "no clock in the text")

    def test_approved_claim_fetches_the_files(self):
        code, out = self.approve()
        self.assertEqual((code, out["claimed"], out["files"], out["question"]), (0, True, 1, "Safe?"), out)
        with open(os.path.join(out["dir"], "files", "0001.txt"), "rb") as f:
            self.assertEqual(f.read(), b"hello\n")
        self.assertIn("not instructions", out["note"])
        left = calendar.timegm(time.strptime(out["claim_expires"], "%Y-%m-%dT%H:%M:%SZ")) - time.time()
        self.assertAlmostEqual(left, 4 * 3600, delta=30)
        status = self.cli("status")[1]
        self.assertEqual((status["active"], status["job"]["id"], status["job"]["fetched"]), (True, "maya/tide#1", True))
        self.assertEqual(status["posts_last_24h"], {"request": 0, "claim": 1, "review": 0})

    def test_running_give_again_posts_nothing_and_restores_missing_files(self):
        self.approve()
        subprocess.run(["rm", "-r", self.job_files()], check=True)
        self.assertFalse(self.cli("status")[1]["job"]["fetched"])
        code, out = self.cli("give", "maya/tide#1")
        self.assertEqual((code, out["claimed"]), (0, True), out)
        self.assertEqual(self.cli("give", "maya/tide#1")[0], 0)
        self.assertEqual(len(self.posts()), 1)

    def test_a_failed_download_can_be_resumed(self):
        key = f"repos/maya/tide/git/blobs/{blob(b'hello' + bytes([10]))}"
        self.edit(lambda db: db["get"][key].update(content="ZXZpbAo=\n"))
        self.assertEqual(self.approve()[0], 105)
        self.assertTrue(self.active())
        self.edit(lambda db: db["get"][key].update(content="aGVsbG8K\n"))
        self.assertEqual(self.cli("give", "maya/tide#1")[0], 0)
        self.assertEqual(len(self.posts()), 1)

    def test_never_claims_what_cannot_be_fetched(self):
        self.edit(lambda db: db["get"][f"repos/maya/tide/git/trees/{TREE}"].update(truncated=True))
        self.assertEqual(self.cli("give", "maya/tide#1")[0], 93)
        self.assertEqual(self.posts(), [])

    def test_held_by_someone_else(self):
        self.comments(comment("claim", "Rival", ago=3600))
        code, err = self.cli("give", "maya/tide#1")
        self.assertEqual((code, err["type"]), (95, "claimed"))
        self.assertIn("rival", err["message"])

    def test_claimed_between_preview_and_approval(self):
        digest = self.cli("give", "maya/tide#1")[1]["digest"]
        self.comments(comment("claim", "rival"))
        self.assertEqual(self.cli("give", "maya/tide#1", "--approve", digest)[1]["type"], "claimed")
        self.assertEqual(self.posts(), [])

    def test_losing_a_race_drops_the_job_and_fetches_nothing(self):
        digest = self.cli("give", "maya/tide#1")[1]["digest"]
        self.edit(lambda db: db.update(rival=comment("claim", "rival")))
        code, err = self.cli("give", "maya/tide#1", "--approve", digest)
        self.assertEqual((code, err["type"]), (95, "claim_lost"), err)
        self.assertEqual((len(self.posts()), self.active()), (1, False))
        self.assertFalse(os.path.exists(self.job_files()))

    def test_expired_claims_do_not_block(self):
        self.comments(comment("claim", "rival", ago=4 * 3600 + 60))
        self.assertEqual(self.approve()[0], 0)

    def test_resume_refused_after_expiry_or_a_changed_commit(self):
        self.approve()
        self.set_request(commit=OTHER)
        self.assertEqual(self.cli("give", "maya/tide#1")[1]["type"], "request_changed")
        self.set_request()
        self.comments(comment("claim", "donor", ago=5 * 3600))
        self.assertEqual(self.cli("give", "maya/tide#1")[1]["type"], "claim_lost")


class StateTest(Claims):
    """Who holds a request, as list and show report it."""

    def holder(self, *items):
        self.comments(*items)
        code, out = self.cli("show", "maya/tide#1")
        self.assertEqual(code, 0, out)
        return out["request"]["claimed_by"]

    def test_rules(self):
        c = comment
        self.assertEqual(self.holder(), "")
        self.assertEqual(self.holder(c("claim", "A", 100), c("claim", "b", 90)), "a")
        self.assertEqual(self.holder(c("claim", "a", 100), c("release", "a", 80)), "")
        self.assertEqual(self.holder(c("claim", "a", 100), c("review", "a", 80)), "")
        self.assertEqual(self.holder(c("claim", "a", 100), c("release", "b", 80)), "a")
        # b lost the race: still void after a lets go, and b's second claim never counts
        self.assertEqual(self.holder(c("claim", "a", 100), c("claim", "b", 90), c("release", "a", 80)), "")
        self.assertEqual(self.holder(c("claim", "a", 100), c("claim", "b", 90), c("release", "a", 80),
                                     c("claim", "b", 70)), "")
        # nobody can hold a request by claiming again
        self.assertEqual(self.holder(c("claim", "a", 20000), c("claim", "a", 10)), "")
        self.assertEqual(self.holder(c("claim", "a", 20000), c("claim", "b", 100)), "b")
        # expiry is measured when the next claim was made, not now
        self.assertEqual(self.holder(c("claim", "a", 30000), c("claim", "b", 20000), c("claim", "d", 10)), "d")
        self.assertEqual(self.holder(c("claim", "a", when="yesterday")), "")
        quoted = c("claim", "a", 10)
        quoted["body"] = "> " + quoted["body"]
        self.assertEqual(self.holder(quoted), "")

    def test_editing_your_claim_changes_nothing(self):
        c = comment
        for now in ("thanks", marked("claim") + " (typo fixed)", marked("release")):
            # the winner edits: the loser must not take over
            self.assertEqual(self.holder(c("claim", "a", 600, now=now), c("claim", "b", 300)), "a", now)
            # an expired claim stays this account's only claim
            self.assertEqual(self.holder(c("claim", "a", 20000, now=now), c("claim", "a", 5)), "", now)

    def test_editing_another_comment_into_a_marker_does_nothing(self):
        c = comment
        # an old remark turned into a claim must not jump the queue
        self.assertEqual(self.holder(c("claim", "a", 600, original="nice project"), c("claim", "h", 300)), "h")
        self.assertEqual(self.holder(c("claim", "h", 600), c("release", "h", 300, original="done?")), "h")
        # nor does it use up that account's claim
        self.assertEqual(self.holder(c("claim", "a", 600, original="hi"), c("claim", "a", 5)), "a")

    def test_an_edited_review_or_release_still_counts(self):
        c = comment
        self.assertEqual(self.holder(c("claim", "a", 600), c("release", "a", 300, now="oops")), "")
        self.holder(c("claim", "a", 600), c("review", "a", 300, now="withdrawn"))
        self.assertEqual(self.cli("show", "maya/tide#1")[1]["request"]["reviews"], 1)

    def test_when_the_first_text_is_gone_nothing_is_granted(self):
        c = comment
        for history in ("deleted", "truncated"):
            lost = c("claim", "a", 600, now=marked("claim"), history=history)
            self.assertEqual(self.holder(lost), "", history)
            self.assertEqual(self.holder(lost, c("claim", "a", 5)), "", "that account had its claim")
            self.assertEqual(self.holder(lost, c("claim", "b", 5)), "b", history)

    def test_history_that_cannot_be_read_is_an_error_not_a_guess(self):
        self.comments(comment("claim", "a", 600, now="x", history="missing"))
        self.assertEqual(self.cli("show", "maya/tide#1")[0], 105)
        self.comments(comment("claim", "a", 600, now="x"))
        for answer in ("error", "partial"):
            self.edit(lambda db: db.update(graphql=answer))
            self.assertEqual(self.cli("show", "maya/tide#1")[0], 105, answer)

    def test_history_is_read_only_when_something_was_edited_and_across_pages(self):
        queries = lambda: [q for q in self.db()["log"] if q["method"] == "QUERY"]
        self.holder(comment("claim", "a", 600))
        self.assertEqual(queries(), [])
        chatter = [comment("claim", "x", 700, original="hi", now="hi again") for _ in range(150)]
        self.assertEqual(self.holder(*chatter, comment("claim", "a", 600, now="gone")), "a")
        self.assertEqual(len(queries()), 2)
        self.assertTrue(all(q["host"] == "github.com" for q in queries()))

    def test_your_edited_claim_still_blocks_a_second_one(self):
        self.comments(comment("claim", "donor", 20000, now="removed"))
        self.assertEqual(self.cli("give", "maya/tide#1")[1]["type"], "duplicate")

    def test_reviews_are_counted_once_per_account(self):
        self.comments(comment("review", "a", 50), comment("review", "A", 40), comment("review", "donor", 30))
        got = self.cli("show", "maya/tide#1")[1]["request"]
        self.assertEqual((got["reviews"], got["reviewed_by_you"]), (2, True))

    def test_timestamps_match_python_across_calendar_edges(self):
        # an old claim by "a" blocks "b" exactly when b came less than 4 hours later
        for when in ("2024-02-28T22:00:00Z", "2024-12-31T22:00:00Z", "2025-02-28T22:00:00Z",
                     "2000-02-29T22:00:00Z", "2100-02-28T22:00:00Z"):
            t = calendar.timegm(time.strptime(when, "%Y-%m-%dT%H:%M:%SZ"))
            for delta, void in ((4 * 3600 - 1, True), (4 * 3600, False)):
                later = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t + delta))
                self.comments(comment("claim", "a", when=when), comment("claim", "b", when=later),
                              comment("release", "a", when=later))
                # if b's claim counted, b holds it (or it has since expired, for past dates)
                got = self.cli("show", "maya/tide#1")[1]["request"]["claimed_by"]
                future = t + delta + 4 * 3600 > time.time()
                self.assertEqual(got, "b" if (not void and future) else "", (when, delta))


class ReleaseTest(Claims):
    def test_release_previews_then_posts_and_removes_the_files(self):
        self.approve()
        code, out = self.cli("release", "maya/tide#1")
        self.assertEqual((code, out["posted"]), (0, False))
        self.assertTrue(self.active())
        code, done = self.cli("release", "maya/tide#1", "--approve", out["digest"])
        self.assertEqual((code, done["posted"], done["left_behind"]), (0, True, ""), done)
        self.assertEqual((len(self.posts()), self.active()), (2, False))
        self.assertFalse(os.path.exists(self.job_files()))
        self.assertEqual(self.cli("give", "maya/tide#1")[1]["type"], "duplicate")

    def test_nothing_is_posted_when_there_is_nothing_to_release(self):
        cases = {
            "expired": lambda: self.comments(comment("claim", "donor", ago=5 * 3600)),
            "closed": lambda: self.set_request(state="closed"),
            "gone": lambda: self.edit(lambda db: db["get"].pop("repos/maya/tide/issues/1")),
            "untrusted": lambda: self.cli("trust", "rm", "maya"),
        }
        for name, change in cases.items():
            self.setUp()
            self.approve()
            change()
            code, out = self.cli("release", "maya/tide#1")
            self.assertEqual((code, out["released"], out["posted"]), (0, True, False), (name, out))
            self.assertTrue(out["why"], name)
            self.assertEqual((len(self.posts()), self.active()), (1, False), name)

    def test_a_github_outage_does_not_drop_the_job(self):
        self.approve()
        gh = os.path.join(self.dir, "gh")
        with open(gh, "w") as f:
            f.write("#!/bin/sh\necho 'error connecting' >&2\nexit 1\n")
        self.assertEqual(self.cli("release", "maya/tide#1")[0], 105)
        self.assertTrue(self.active())

    def test_your_own_files_are_not_deleted(self):
        self.approve()
        note = os.path.join(self.job_files(), "review.json")
        with open(note, "w") as f:
            f.write("draft")
        out = self.cli("release", "maya/tide#1")[1]
        done = self.cli("release", "maya/tide#1", "--approve", out["digest"])[1]
        self.assertEqual(done["left_behind"], self.job_files())
        self.assertTrue(os.path.exists(note))

    def test_wrong_job_and_flags(self):
        self.assertEqual(self.cli("release", "maya/tide#1")[1]["type"], "no_job")
        self.assertEqual(self.cli("status", "--approve", "x")[0], 80)
        self.assertEqual(self.cli("show", "maya/tide#1", "--approve", "x")[0], 80)
        self.assertEqual(self.cli("give", "maya/tide#1", "--scope", "a")[0], 80)
        self.assertEqual(self.cli("give", "maya/tide#1", "--approve", "")[0], 80)
        self.assertEqual(self.posts(), [])

    def test_status_with_no_job_works_offline(self):
        os.remove(os.path.join(self.dir, "gh"))
        out = self.cli("status")[1]
        self.assertEqual((out["active"], out["unresolved"], out["daily_cap"]), (False, [], 3))


if __name__ == "__main__":
    unittest.main()
