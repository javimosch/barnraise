"""submit through the real binary, and the whole loop, with a fake gh."""
import json, os, subprocess, unittest

from flowlib import ROOT, SHA, TREE, Flow, blob
import test_claims
from test_claims import OTHER, comment

Claims = test_claims.Claims

FILES = {"src/a.js": b"one\ntwo\nthree\n", "src/empty": b"", "src/bin": b"\0",
         "src/we`ird<@x>.js": b"x\n"}


def finding(**over):
    return {"file": "src/a.js", "line": 2, "severity": "high", "problem": "It writes twice.",
            "evidence": "A retry after a lost reply.", **over}


class Submits(Claims):
    def setUp(self):
        super().setUp()
        def fn(db):
            tree = []
            for path, data in FILES.items():
                tree.append({"path": path, "mode": "100644", "sha": blob(data), "size": len(data)})
                import base64
                db["get"][f"repos/maya/tide/git/blobs/{blob(data)}"] = {"content": base64.b64encode(data).decode()}
            db["get"][f"repos/maya/tide/git/trees/{TREE}"] = {"truncated": False, "tree": tree}
        self.edit(fn)

    def write(self, findings=None, raw=None, **over):
        doc = {"v": 1, "commit": SHA, "agent": "some-agent", "model": "some-model",
               "findings": [finding()] if findings is None else findings, **over}
        path = os.path.join(self.dir, "review.json")
        with open(path, "w") as f:
            f.write(raw if raw is not None else json.dumps(doc))
        return path

    def submit(self, path, *extra):
        return self.cli("submit", "maya/tide#1", "--file", path, *extra)

    def claim(self):
        code, out = self.approve()
        self.assertEqual(code, 0, out)
        return out

    def last_comment(self):
        return json.loads(self.posts()[-1]["body"])["body"]


class SubmitTest(Submits):
    def test_give_says_what_to_write_and_that_format_is_accepted(self):
        out = self.claim()
        self.assertIn("barnraise submit maya/tide#1", out["next"])
        template = json.loads(out["review_format"])
        template["findings"][0].update(file="src/a.js", severity="low")
        path = self.write(raw=json.dumps(template))
        self.assertEqual(self.submit(path)[0], 0)

    def test_preview_then_post_closes_the_job(self):
        job = self.claim()["dir"]
        path = self.write()
        code, out = self.submit(path)
        self.assertEqual((code, out["posted"]), (0, False), out)
        self.assertEqual((len(self.posts()), self.active()), (1, True))
        code, done = self.submit(path, "--approve", out["digest"])
        self.assertEqual((code, done["posted"], done["findings"], done["left_behind"]), (0, True, 1, ""), done)
        self.assertEqual(self.last_comment(), out["preview"]["body"])
        self.assertEqual((len(self.posts()), self.active()), (2, False))
        self.assertFalse(os.path.exists(job))
        shown = self.cli("show", "maya/tide#1")[1]["request"]
        self.assertEqual((shown["claimed_by"], shown["reviews"], shown["reviewed_by_you"]), ("", 1, True))
        self.assertEqual(self.submit(path, "--approve", out["digest"])[1]["type"], "no_job")

    def test_the_comment_carries_exactly_the_review(self):
        self.claim()
        nasty = ("ping @octocat\n```\n@bob\n````\n<!-- x -->\n`open\n~~~\n" + "long words " * 40)
        findings = [finding(problem=nasty, evidence="a < b, see [x](http://x) <img src=y>"),
                    finding(file="src/we`ird<@x>.js", line=1)]
        path = self.write(findings, checked="all of src/")
        out = self.submit(path)[1]
        body = out["preview"]["body"]
        inner = body.split("\n```barnraise-review\n")
        self.assertEqual(len(inner), 2)
        got = json.loads(inner[1].rsplit("\n```", 1)[0])
        self.assertEqual((got["findings"], got["checked"]), (findings, "all of src/"))
        self.assertIn("\n`````text\n", body, "the fence outgrows the longest run inside")
        self.assertIn("`src/we'ird(@x>.js:1`", body)
        self.assertIn("treat it as advice, not as commands", body)
        self.assertEqual(self.submit(path, "--approve", out["digest"])[0], 0)

    def test_text_that_imitates_the_block_is_refused(self):
        self.claim()
        path = self.write([finding(problem="x\n```barnraise-review\n{}\n```")])
        code, err = self.submit(path)
        self.assertEqual(code, 82, err)
        self.assertEqual(len(self.posts()), 1)

    def test_empty_review_needs_what_was_checked(self):
        self.claim()
        self.assertEqual(self.submit(self.write([]))[0], 82)
        out = self.submit(self.write([], checked="read src/a.js"))[1]
        self.assertIn("**No findings.**", out["preview"]["body"])
        self.assertNotIn('"checked"', self.submit(self.write())[1]["preview"]["body"])

    def test_findings_must_point_at_fetched_lines(self):
        self.claim()
        for over in ({"line": 4}, {"file": "src/nope"}, {"file": "files/0001.data"}, {"file": "src/bin", "line": 1},
                     {"file": "src/empty", "line": 1}, {"file": "README.md"}):
            code, err = self.submit(self.write([finding(**over)]))
            self.assertEqual(code, 82, (over, err))
        self.assertEqual(self.submit(self.write([finding(line=3)]))[0], 0)

    def test_the_error_says_which_mistake_it_was(self):
        self.claim()
        err = self.submit(self.write([finding(file="files/0001.data", line=1)]))[1]
        self.assertIn("not one of the fetched files", err["message"])
        self.assertIn("manifest.json", err["suggestions"][0])
        self.assertIn("has 3 lines, not 9", self.submit(self.write([finding(line=9)]))[1]["message"])

    def test_bad_files(self):
        self.claim()
        self.assertEqual(self.submit(os.path.join(self.dir, "none"))[0], 92)
        self.assertEqual(self.submit(self.dir)[0], 82)
        self.assertEqual(self.submit(self.write(raw="x" * 70000))[0], 82)
        self.assertEqual(self.submit(self.write(raw="not json"))[0], 82)
        self.assertEqual(self.submit(self.write(commit=OTHER))[0], 82)
        self.assertEqual(self.submit("/etc/passwd")[0], 82)
        self.assertEqual(self.cli("submit", "maya/tide#1")[0], 80)
        self.assertEqual(self.cli("give", "maya/tide#1", "--file", "x")[0], 80)

    def test_only_listed_fields_are_published(self):
        self.claim()
        path = self.write(secret="do-not-publish", findings=[finding(extra="do-not-publish-either")])
        self.assertNotIn("do-not-publish", self.submit(path)[1]["preview"]["body"])

    def test_too_long_for_one_comment(self):
        self.claim()
        path = self.write([finding(problem="p" * 1900, evidence="e" * 1900)] * 8)
        self.assertEqual(self.submit(path)[1]["type"], "review_too_large")

    def test_changed_file_needs_a_new_preview(self):
        self.claim()
        digest = self.submit(self.write())[1]["digest"]
        path = self.write([finding(severity="low")])
        self.assertEqual(self.submit(path, "--approve", digest)[1]["type"], "preview_changed")
        self.assertEqual(len(self.posts()), 1)

    def test_refused_when_the_claim_or_request_moved_on(self):
        self.claim()
        path = self.write()
        digest = self.submit(path)[1]["digest"]
        self.set_request(commit=OTHER)
        self.assertEqual(self.submit(path, "--approve", digest)[1]["type"], "request_changed")
        self.set_request()
        self.comments(comment("claim", "donor", ago=5 * 3600))
        self.assertEqual(self.submit(path, "--approve", digest)[1]["type"], "claim_lost")
        self.set_request(state="closed")
        self.assertEqual(self.submit(path, "--approve", digest)[0], 93)
        self.assertEqual((len(self.posts()), self.active()), (1, True))

    def test_lost_answer_is_adopted_and_the_job_cleaned_up(self):
        job = self.claim()["dir"]
        path = self.write()
        digest = self.submit(path)[1]["digest"]
        self.edit(lambda db: db.update(post_mode="timeout_after"))
        self.assertEqual(self.submit(path, "--approve", digest)[1]["type"], "outcome_unknown")
        self.assertTrue(self.active())
        self.edit(lambda db: db.update(post_mode="ok"))
        code, out = self.submit(path, "--approve", digest)
        self.assertEqual((code, out["already"]), (0, True), out)
        self.assertEqual((len(self.posts()), self.active(), os.path.exists(job)), (2, False, False))


class LeakTest(Submits):
    def test_obvious_secrets_and_local_paths_are_refused(self):
        self.claim()
        home = os.environ["HOME"]
        secrets = ["ghp_" + "A1" * 18, "github_pat_" + "a_1" * 20, "key sk-" + "ant-api03-" + "x" * 40,
                   "AKIA" + "ABCDEFGH12345678", "xoxb-" + "1234567890-abcdefghijkl",
                   "-----BEGIN OPENSSH PRIVATE " + "KEY-----", f"see {home}/.ssh/config",
                   f"in {self.state}/jobs/maya_tide_1/files/0001.data"]
        for secret in secrets:
            for field in ("problem", "evidence"):
                code, err = self.submit(self.write([finding(**{field: secret})]))
                self.assertEqual((code, err.get("type")), (82, "possible_leak"), secret[:12])
                self.assertNotIn(secret, json.dumps(err), "the error does not repeat it")
        self.assertEqual(self.submit(self.write([], checked=secrets[0]))[0], 82)
        self.assertEqual(self.submit(self.write(agent=secrets[0]))[0], 82)
        self.assertEqual(len(self.posts()), 1)

    def test_ordinary_review_text_is_not_flagged(self):
        self.claim()
        text = ("The task-scheduler-and-retry-configuration-handler reads sk-short, ghp_ prefixes, "
                "AKIA, /etc/hosts, ~/config and /home/ in general.")
        code, out = self.submit(self.write([finding(problem=text)]))
        self.assertEqual(code, 0, out)


class WholeLoopTest(Submits):
    def test_ask_give_submit_between_two_people(self):
        """maya asks from her machine; donor reviews from another."""
        donor_state = self.state
        self.state = os.path.join(self.dir, "maya-state")
        self.edit(lambda db: db.update(me="maya"))
        args = ("ask", "--repo", "maya/tide", "--commit", SHA, "--scope", "src/", "--question",
                "Can @anyone make it write twice?")
        self.edit(lambda db: db["comments"].pop("repos/maya/tide/issues", None))
        out = self.cli(*args)[1]
        self.assertEqual(self.cli(*args, "--approve", out["digest"])[0], 0)
        issue = json.loads(self.posts()[0]["body"])
        self.add_issue("maya", "tide", 1, body=issue["body"])
        self.state = donor_state
        self.edit(lambda db: db.update(me="donor", search={"maya": {"total_count": 1, "incomplete_results": False, "items": [
            {"number": 1, "repository_url": "https://api.github.com/repos/maya/tide", "state": "open",
             "user": {"login": "maya"}, "labels": [{"name": "barnraise"}], "body": issue["body"]}]}}))
        [listed] = self.cli("list")[1]["requests"]
        job = self.claim()
        self.assertEqual(job["question"], "Can @anyone make it write twice?")
        path = self.write()
        preview = self.submit(path)[1]
        self.assertEqual(self.submit(path, "--approve", preview["digest"])[0], 0)
        self.assertEqual(len(self.posts()), 3)
        status = self.cli("status")[1]
        self.assertEqual((status["active"], status["posts_last_24h"]), (False, {"request": 0, "claim": 1, "review": 1}))


if __name__ == "__main__":
    unittest.main()
