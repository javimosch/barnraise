"""Preview, approval, duplicates and donor limits. Nothing reaches GitHub."""
import fcntl, json, os, time, unittest

from flowlib import SHA, Flow


class PostTest(Flow):
    def post(self, kind="claim", target="maya/tide#1", body="I am reviewing this.", approve="",
             commit=SHA, title=""):
        path = os.path.join(self.dir, "body")
        with open(path, "w") as f:
            f.write(body)
        return self.run_probe("post", kind, target, commit, title, path, approve)

    def preview(self, **kw):
        code, out = self.post(**kw)
        self.assertEqual(code, 0, out)
        self.assertFalse(out["posted"])
        return out["digest"]

    def send(self, **kw):
        digest = self.preview(**kw)
        return self.post(approve=digest, **kw)

    def ledger(self):
        path = os.path.join(self.state, "ledger")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(l) for l in f if l.strip()]

    def job(self):
        path = os.path.join(self.state, "job")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            text = f.read().strip()
        return json.loads(text)["target"] if text else None

    def mode(self, value):
        self.edit(lambda db: db.update(post_mode=value))

    def test_preview_posts_nothing_and_shows_exact_text(self):
        code, out = self.post()
        self.assertEqual((code, out["posted"]), (0, False))
        self.assertEqual(out["preview"]["body"],
                         f"<!-- barnraise kind=claim commit={SHA} -->\nI am reviewing this.")
        self.assertIn("--approve " + out["digest"], out["next"])
        self.assertEqual((self.posts(), self.ledger(), self.job()), ([], [], None))
        # the same input gives the same digest
        self.assertEqual(self.preview(), out["digest"])

    def test_approved_post_sends_the_previewed_text_to_github_dot_com(self):
        text = self.post()[1]["preview"]["body"]
        code, out = self.send()
        self.assertEqual((code, out["posted"], out["already"]), (0, True, False))
        [sent] = self.posts()
        self.assertEqual(sent["path"], "repos/maya/tide/issues/1/comments")
        self.assertEqual(json.loads(sent["body"]), {"body": text})
        self.assertEqual(sent["host"], "github.com")
        self.assertEqual([e["state"] for e in self.ledger()], ["posted"])
        self.assertEqual(self.job(), "maya/tide#1")

    def test_digest_binds_text_target_and_action(self):
        digest = self.preview()
        for kw in ({"body": "I am reviewing this!"}, {"target": "maya/other#1"},
                   {"kind": "release"}, {"commit": "e" * 40}):
            code, err = self.post(approve=digest, **kw)
            self.assertEqual((code, err["type"]), (95, "preview_changed"), kw)
        self.assertEqual(self.post(approve="yes")[0], 95)
        self.assertEqual(self.posts(), [])

    def test_one_active_job(self):
        self.send()
        code, err = self.post(target="maya/other#1")
        self.assertEqual((code, err["type"]), (95, "job_active"))
        for kind in ("review", "release"):
            self.assertEqual(self.post(kind=kind, target="maya/other#1")[1]["type"], "no_job")

    def test_claim_review_then_no_second_review_or_claim(self):
        self.send()
        self.assertEqual(self.send(kind="review", body="No findings.")[0], 0)
        self.assertIsNone(self.job())
        self.assertEqual(self.post()[1]["type"], "duplicate")
        self.assertEqual(self.post(kind="review", body="Again.")[1]["type"], "duplicate")
        self.assertEqual(len(self.posts()), 2)

    def test_released_request_cannot_be_claimed_again_even_at_a_new_commit(self):
        self.send()
        self.send(kind="release", body="Releasing.")
        self.assertEqual(self.post(commit="e" * 40)[1]["type"], "duplicate")

    def test_duplicate_found_on_github_without_local_state(self):
        self.send()
        os.remove(os.path.join(self.state, "ledger"))
        os.remove(os.path.join(self.state, "job"))
        self.assertEqual(self.post()[1]["type"], "duplicate")

    def test_duplicate_is_found_beyond_the_first_page(self):
        mine = {"body": f"<!-- barnraise kind=claim commit={SHA} -->\nx", "html_url": "u", "user": {"login": "Donor"}}
        other = {"body": "hi", "html_url": "u", "user": {"login": "someone"}}
        route = "repos/maya/tide/issues/1/comments"
        self.edit(lambda db: db["comments"].update({route: [other] * 150 + [mine]}))
        self.assertEqual(self.post()[1]["type"], "duplicate")
        self.edit(lambda db: db["comments"].update({route: [other] * 1000}))
        self.assertEqual(self.post()[0], 93)

    def test_other_peoples_markers_do_not_block(self):
        theirs = {"body": f"<!-- barnraise kind=claim commit={SHA} -->", "html_url": "u", "user": {"login": "eve"}}
        self.edit(lambda db: db["comments"].update({"repos/maya/tide/issues/1/comments": [theirs]}))
        self.preview()

    def test_daily_cap_counts_a_rolling_day(self):
        def write(ts):
            with open(os.path.join(self.state, "ledger"), "w") as f:
                for i in range(3):
                    f.write(json.dumps({"ts": ts, "kind": "claim", "target": f"maya/x{i}#1", "commit": SHA,
                                        "digest": "d", "state": "posted", "url": "u"}) + "\n")
        write(int(time.time()) - 3600)
        self.assertEqual(self.post()[1]["type"], "daily_cap")
        write(int(time.time()) - 90000)
        self.preview()

    def test_cap_applies_between_preview_and_approval(self):
        digest = self.preview()
        with open(os.path.join(self.state, "ledger"), "w") as f:
            for i in range(3):
                f.write(json.dumps({"ts": int(time.time()), "kind": "claim", "target": f"maya/x{i}#1",
                                    "commit": SHA, "digest": "d", "state": "unknown", "url": ""}) + "\n")
        self.assertEqual(self.post(approve=digest)[0], 96)
        self.assertEqual(self.posts(), [])

    def test_damaged_state_stops_posting(self):
        for name in ("ledger", "job"):
            path = os.path.join(self.state, name)
            # an empty file is a fault (an unsynced write), not "nothing posted"
            for junk in ("not json\n", "{}\n", ""):
                with open(path, "w") as f:
                    f.write(junk)
                self.assertEqual(self.post()[0], 94, (name, junk))
            os.remove(path)
        self.assertEqual(self.posts(), [])

    def test_state_files_are_never_left_empty(self):
        digest = self.preview()
        self.mode("refused")
        self.post(approve=digest)                     # removes the only ledger entry
        self.mode("ok")
        self.send()
        self.send(kind="release", body="Releasing.")  # ends the job
        self.assertFalse(os.path.exists(os.path.join(self.state, "job")), "no job means no file")
        for name in os.listdir(self.state):
            path = os.path.join(self.state, name)
            if os.path.isfile(path) and name != "lock":
                self.assertGreater(os.path.getsize(path), 0, name)

    def test_refused_post_leaves_no_trace(self):
        digest = self.preview()
        self.mode("refused")
        self.assertEqual(self.post(approve=digest)[0], 105)
        self.assertEqual((self.ledger(), self.job()), ([], None))

    def test_lost_answer_is_adopted_not_repeated(self):
        digest = self.preview()
        self.mode("timeout_after")
        code, err = self.post(approve=digest)
        self.assertEqual((code, err["type"]), (105, "outcome_unknown"))
        self.assertEqual([e["state"] for e in self.ledger()], ["unknown"])
        self.mode("ok")
        code, out = self.post(approve=digest)
        self.assertEqual((code, out["already"]), (0, True))
        self.assertEqual((len(self.posts()), self.job()), (1, "maya/tide#1"))
        self.assertEqual([e["state"] for e in self.ledger()], ["posted"])

    def test_adopting_an_old_claim_keeps_the_newer_job(self):
        old = self.preview()
        self.mode("timeout_after")
        self.post(approve=old)
        self.mode("ok")
        self.send(target="maya/other#1")
        self.assertEqual(self.post(approve=old)[0], 0)
        self.assertEqual(self.job(), "maya/other#1")

    def test_post_that_really_failed_can_be_retried_and_counts_once(self):
        digest = self.preview()
        self.mode("lost")
        self.assertEqual(self.post(approve=digest)[0], 105)
        self.mode("ok")
        self.assertEqual(self.post(approve=digest)[0], 0)
        self.assertEqual([e["state"] for e in self.ledger()], ["posted"])

    def test_only_one_poster_at_a_time(self):
        digest = self.preview()
        with open(os.path.join(self.state, "lock"), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertEqual(self.post(approve=digest)[1]["type"], "busy")
        self.assertEqual(self.posts(), [])

    def test_untrusted_and_ineligible_targets(self):
        self.add_issue("eve", "x", 1)
        self.assertEqual(self.post(target="eve/x#1")[0], 91)
        self.add_issue("maya", "tide", 2, state="closed")
        self.assertEqual(self.post(target="maya/tide#2")[0], 93)
        digest = self.preview()
        self.add_issue("maya", "tide", 1, user={"login": "eve"})
        self.assertEqual(self.post(approve=digest)[0], 93)
        self.assertEqual(self.posts(), [])

    def test_request_only_in_your_own_repository(self):
        kw = dict(kind="request", title="Review: retry logic", body="Please review.")
        self.assertEqual(self.post(target="maya/tide", **kw)[0], 93)
        self.add_issue("donor", "mine", 1)
        code, out = self.send(target="donor/mine", **kw)
        self.assertEqual(code, 0, out)
        sent = json.loads(self.posts()[0]["body"])
        self.assertEqual((sent["title"], sent["labels"]), ("Review: retry logic", ["barnraise"]))
        self.assertIsNone(self.job())
        self.assertEqual(self.post(target="donor/mine", **kw)[1]["type"], "duplicate")

    def test_missing_label_is_reported(self):
        self.add_issue("donor", "mine", 1)
        kw = dict(kind="request", target="donor/mine", title="t", body="b")
        digest = self.preview(**kw)
        self.mode("nolabel")
        self.assertEqual(self.post(approve=digest, **kw)[1]["type"], "label_missing")
        self.assertEqual([e["state"] for e in self.ledger()], ["posted"])


class UnsafeTextTest(PostTest.__bases__[0]):
    post = PostTest.post

    def test_mentions_are_refused(self):
        bad = ["ping @octocat", "@octocat", "(@org/team)", "a\n- @x", "see `a` @bob `b`",
               "\\`@bob\\`", "~~~\n```\n~~~\n@bob", "<!--\n```\n-->\n@bob", "<pre>\n```\n</pre>\n@bob",
               "``` a`b\n@bob", "    ```\n@bob", "```\ncode\n```\n@bob", "````\n```\n````\n@bob",
               "`open\n@bob`"]
        for body in bad:
            code, err = self.post(body=body)
            self.assertEqual((code, err.get("type")), (82, "unsafe_text"), repr(body))
        self.assertEqual(self.posts(), [])

    def test_backtick_html_and_list_tricks_are_refused(self):
        bad = ["` @bob ``",                      # runs of different length are not code
               "x `\n y `@bob`",                 # a span that starts on the line above
               "a <b c=\"`\"> @bob `",          # HTML binds before the code span
               "- item\n\n  ```\n@bob",          # the fence ends with its list item
               "> ```\n@bob",
               "```\ncode\n   ```\n@bob"]        # an indented closing fence still closes
        for body in bad:
            code, err = self.post(body=body)
            self.assertEqual((code, err.get("type")), (82, "unsafe_text"), repr(body))

    def test_code_and_addresses_are_allowed(self):
        good = ["use `@types/node` here", "```json\n{\"q\": \"@bob\"}\n```\ndone",
                "````\n```\n@bob\n````", "mail a@b.com", "```\n@bob", "a @ b"]
        for body in good:
            code, out = self.post(body=body)
            self.assertEqual(code, 0, (body, out))

    def test_title_hidden_characters_and_forged_markers(self):
        self.assertEqual(self.post(kind="request", target="donor/m", title="hi @bob")[0], 82)
        for body in ("a‮b", "a\u001b[0m", "<!-- barnraise kind=review -->", "  ", "x" * 60001):
            self.assertEqual(self.post(body=body)[0], 82, repr(body[:20]))


if __name__ == "__main__":
    unittest.main()
