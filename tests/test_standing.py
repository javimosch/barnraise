"""Standing approval: opt-in, terminal-only to turn on, same checks as before.
Everything uses a temporary state folder and a fake gh."""
import json, os, pty, shutil, stat, subprocess, tempfile, time, unittest

from flowlib import ROOT, SHA, TREE, Flow


class StandingTest(Flow):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(ROOT, "barnraise")
        with open(os.path.join(self.state, "trusted"), "w") as f:
            f.write("donor\nmaya\n")
        self.add_issue("donor", "own", 1)
        self.edit(lambda db: db["get"].update({
            f"repos/donor/own/git/commits/{SHA}": {"sha": SHA, "tree": {"sha": TREE}},
            f"repos/donor/own/git/trees/{TREE}": {"truncated": False, "tree": [
                {"path": "a.py", "mode": "100644", "type": "blob", "sha": "a" * 40, "size": 2}]}}))

    def environment(self):
        return dict(os.environ, PATH=self.dir + os.pathsep + os.environ["PATH"],
                    BARNRAISE_HOME=self.state, FAKE_DB=self.dbfile)

    def terminal(self, *args):
        """Run with a pseudo-terminal as input and output."""
        master, slave = pty.openpty()
        try:
            p = subprocess.run([self.bin, *args], stdin=slave, stdout=slave, stderr=subprocess.PIPE,
                               env=self.environment(), timeout=30)
        finally:
            os.close(slave)
            os.close(master)
        return p.returncode, p.stderr.decode()

    def entries(self):
        path = os.path.join(self.state, "standing")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(l) for l in f if l.strip()]

    def allow(self, repo="donor/own", expires=None):
        with open(os.path.join(self.state, "standing"), "w") as f:
            f.write(json.dumps({"repo": repo, "expires": expires or int(time.time()) + 3600}) + "\n")

    def ask(self, *extra, question="Is it right?"):
        return self.run_probe("ask", "--repo", "donor/own", "--commit", SHA, "--scope", "a.py",
                              "--question", question, *extra)

    def ledger(self):
        with open(os.path.join(self.state, "ledger")) as f:
            return [json.loads(l) for l in f if l.strip()]

    def test_off_by_default(self):
        self.assertEqual(self.run_probe("standing", "ls")[1]["standing"], [])
        code, out = self.ask("--standing")
        self.assertEqual((code, out["posted"]), (0, False), out)
        self.assertIn("Standing approval does not apply", out["next"])
        self.assertEqual(self.posts(), [])

    def test_turning_it_on_needs_a_terminal(self):
        code, err = self.run_probe("standing", "add", "donor/own")
        self.assertEqual((code, err["type"]), (93, "no_terminal"))
        self.assertEqual(self.entries(), [])

    def test_add_list_remove(self):
        start = int(time.time())
        self.assertEqual(self.terminal("standing", "add", "Donor/Own")[0], 0)
        [e] = self.entries()
        self.assertEqual(e["repo"], "donor/own")
        self.assertAlmostEqual(e["expires"] - start, 86400, delta=30)
        self.assertEqual(self.terminal("standing", "add", "donor/own", "--for", "7d")[0], 0)
        [e] = self.entries()
        self.assertAlmostEqual(e["expires"] - start, 7 * 86400, delta=30)
        self.assertEqual(self.run_probe("standing", "ls")[1]["standing"][0]["repo"], "donor/own")
        # turning it off never needs a terminal
        self.assertEqual(self.run_probe("standing", "rm", "donor/own")[1]["standing"], [])

    def test_bad_durations_and_untrusted_owners_are_refused(self):
        for bad in ("8d", "169h", "0h", "1w", "24"):
            code, err = self.terminal("standing", "add", "donor/own", "--for", bad)
            self.assertEqual(code, 82, (bad, err))
        self.assertEqual(self.terminal("standing", "add", "eve/x")[0], 91)
        self.assertEqual(self.entries(), [])

    def test_a_listed_repository_posts_only_with_the_flag_and_is_recorded(self):
        self.allow()
        self.assertFalse(self.ask()[1]["posted"])
        self.assertEqual(self.posts(), [])
        code, out = self.ask("--standing")
        self.assertEqual((code, out["posted"]), (0, True), out)
        self.assertEqual(len(self.posts()), 1)
        self.assertEqual([(e["state"], e["standing"]) for e in self.ledger()], [("posted", True)])
        status = self.run_probe("status")[1]
        self.assertEqual([p["kind"] for p in status["standing_posts"]], ["request"])
        self.assertEqual(status["standing"][0]["repo"], "donor/own")

    def test_an_approved_post_is_not_marked(self):
        digest = self.ask()[1]["digest"]
        self.assertTrue(self.ask("--approve", digest)[1]["posted"])
        self.assertEqual(self.run_probe("status")[1]["standing_posts"], [])

    def test_expired_other_repo_too_far_ahead_or_untrusted_only_previews(self):
        now = int(time.time())
        for repo, expires in (("donor/own", now - 1), ("donor/other", now + 3600), ("donor/own", now + 30 * 86400)):
            self.allow(repo, expires)
            self.assertFalse(self.ask("--standing")[1]["posted"], (repo, expires))
        self.allow()
        self.run_probe("trust", "rm", "donor")
        self.assertFalse(self.ask("--standing")[1]["posted"])
        self.assertEqual(self.posts(), [])

    def test_text_refusals_and_the_daily_cap_still_apply(self):
        self.allow()
        for extra, kind in ((("--title", "ask @someone"), "unsafe_text"),
                            (("--title", "key AKIA" + "A" * 16), "possible_leak")):
            code, err = self.ask("--standing", *extra)
            self.assertEqual((code, err["type"]), (82, kind))
        self.assertEqual(self.posts(), [])
        entry = {"ts": int(time.time()), "kind": "request", "digest": "d", "state": "posted", "url": "u"}
        with open(os.path.join(self.state, "ledger"), "w") as f:
            for n in range(3):
                f.write(json.dumps(dict(entry, target=f"donor/r{n}", commit=SHA)) + "\n")
        self.assertEqual(self.ask("--standing")[0], 96)
        self.assertEqual(self.posts(), [])

    def test_give_and_submit_post_and_one_job_still_holds(self):
        self.allow("maya/tide")
        self.add_issue("maya", "tide", 1, body="```barnraise-request\n" + json.dumps(
            {"v": 1, "commit": SHA, "scope": ["a.py"], "question": "ok?"}) + "\n```")
        import base64, hashlib
        data = b"x\n"
        sha = hashlib.sha1(b"blob 2\0" + data).hexdigest()
        self.edit(lambda db: db["get"].update({
            f"repos/maya/tide/git/commits/{SHA}": {"sha": SHA, "tree": {"sha": TREE}},
            f"repos/maya/tide/git/trees/{TREE}": {"truncated": False, "tree": [
                {"path": "a.py", "mode": "100644", "type": "blob", "sha": sha, "size": 2}]},
            f"repos/maya/tide/git/blobs/{sha}": {"encoding": "base64", "size": 2,
                                                  "content": base64.b64encode(data).decode()}}))
        code, out = self.run_probe("give", "maya/tide#1", "--standing")
        self.assertEqual((code, out["claimed"]), (0, True), out)
        review = os.path.join(self.dir, "review.json")
        with open(review, "w") as f:
            json.dump({"v": 1, "commit": SHA, "agent": "a", "model": "m", "findings": [], "checked": "a.py"}, f)
        code, out = self.run_probe("submit", "maya/tide#1", "--file", review, "--standing")
        self.assertEqual((code, out["posted"]), (0, True), out)
        self.assertEqual([p["kind"] for p in self.run_probe("status")[1]["standing_posts"]], ["claim", "review"])

    def test_flag_rules(self):
        self.allow()
        self.assertEqual(self.ask("--standing", "--approve", "x")[0], 80)
        for args in (("release", "maya/tide#1", "--standing"), ("list", "--standing"),
                     ("standing", "rm", "donor/own", "--for", "1h"), ("standing",)):
            self.assertEqual(self.run_probe(*args)[0], 80, args)
        self.assertEqual(self.posts(), [])


if __name__ == "__main__":
    unittest.main()
