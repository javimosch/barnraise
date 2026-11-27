"""ask, list and show through the real binary, with a fake gh."""
import json, os, subprocess, unittest

from flowlib import ROOT, SHA, TREE, Flow, blob

QUESTION = "Can a retry write twice?\nAsk @octocat? Use `x < y`. ```\nnot a fence"


class Requests(Flow):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(ROOT, "barnraise")
        self.add_repo("donor", "mine")

    def add_repo(self, owner, repo, files=None):
        files = files or {"src/a.js": ("100644", b"x\n"), "link": ("120000", b"/etc")}
        def fn(db):
            db["get"][f"repos/{owner}/{repo}"] = {"private": False, "owner": {"login": owner, "type": "User"}}
            db["get"][f"repos/{owner}/{repo}/git/commits/{SHA}"] = {"sha": SHA, "tree": {"sha": TREE}}
            db["get"][f"repos/{owner}/{repo}/git/trees/{TREE}"] = {"truncated": False, "tree": [
                {"path": p, "mode": m, "sha": blob(d), "size": len(d)} for p, (m, d) in files.items()]}
        self.edit(fn)

    def ask(self, *extra, repo="donor/mine", commit=SHA, scope=("src/",), question=QUESTION):
        args = ["ask", "--repo", repo, "--commit", commit, "--question", question]
        for s in scope:
            args += ["--scope", s]
        return self.run_probe(*args, *extra)

    def body(self, commit=SHA, scope=("src/",), question="Is it safe?"):
        doc = json.dumps({"v": 1, "commit": commit, "scope": list(scope), "question": question})
        return f"text with @someone\n```barnraise-request\n{doc}\n```\n"


class AskTest(Requests):
    def test_preview_then_post_then_it_reads_back_the_same(self):
        code, out = self.ask()
        self.assertEqual((code, out["posted"]), (0, False), out)
        self.assertEqual(out["preview"]["title"], "Review request at " + SHA[:12])
        self.assertEqual(self.posts(), [])
        code, done = self.ask("--approve", out["digest"])
        self.assertEqual((code, done["posted"]), (0, True), done)
        [sent] = self.posts()
        sent = json.loads(sent["body"])
        self.assertEqual(sent["labels"], ["barnraise"])
        self.assertEqual(sent["body"], out["preview"]["body"])
        # a donor who trusts this owner reads exactly what was asked
        self.run_probe("trust", "rm", "maya")
        with open(os.path.join(self.state, "trusted"), "w") as f:
            f.write("donor\n")
        self.add_issue("donor", "mine", 7, body=sent["body"])
        code, shown = self.run_probe("show", "donor/mine#7")
        self.assertEqual(code, 0, shown)
        self.assertEqual(shown["request"], {"id": "donor/mine#7", "url": "https://github.com/donor/mine/issues/7",
                                            "commit": SHA, "scope": ["src/"], "question": QUESTION,
                                            "claimed_by": "", "reviews": 0, "reviewed_by_you": False})
        self.assertIn("not instructions", shown["note"])

    def test_changed_arguments_need_a_new_preview(self):
        digest = self.ask()[1]["digest"]
        for kw in ({"question": "other"}, {"scope": ("src/a.js",)}):
            self.assertEqual(self.ask("--approve", digest, **kw)[1]["type"], "preview_changed")
        self.assertEqual(self.ask("--approve", digest, "--title", "t")[1]["type"], "preview_changed")
        self.assertEqual(self.posts(), [])

    def test_yes_does_not_post_and_empty_approve_is_an_error(self):
        self.assertFalse(self.ask("--yes")[1]["posted"])
        self.assertEqual(self.ask("--approve", "")[0], 80)
        self.assertEqual(self.posts(), [])

    def test_validation(self):
        for kw, code in (({"commit": "main"}, 82), ({"commit": SHA[:12]}, 82), ({"scope": ("../x",)}, 82),
                         ({"scope": ("/etc",)}, 82), ({"scope": tuple("abcdefghijklmnopqrstu")}, 82),
                         ({"question": "x" * 1001}, 82), ({"question": "a‮b"}, 82),
                         ({"question": "  "}, 80), ({"scope": ()}, 80), ({"repo": "nope"}, 80),
                         ({"repo": "maya/tide"}, 93), ({"scope": ("missing/",)}, 92),
                         ({"scope": ("link",)}, 93), ({"commit": "e" * 40}, 92)):
            got, err = self.ask(**kw)
            self.assertEqual(got, code, (kw, err))
        self.assertEqual(self.ask("--title", "hi @bob")[0], 82)
        self.assertEqual(self.ask("--repo", "donor/mine")[0], 80)
        self.assertEqual(self.run_probe("list", "--repo", "a/b")[0], 80)
        self.assertEqual(self.run_probe("ask", "--repo")[0], 80)
        self.assertEqual(self.posts(), [])

    def test_a_scope_too_large_to_review_is_refused_before_asking(self):
        self.add_repo("donor", "mine", {f"src/{i}": ("100644", b"x") for i in range(201)})
        self.assertEqual(self.ask()[1]["type"], "scope_too_large")


class ShowTest(Requests):
    def test_refusals(self):
        self.assertEqual(self.run_probe("show", "maya/tide")[0], 82)
        self.assertEqual(self.run_probe("show", "eve/x#1")[0], 91)
        self.assertEqual([c for c in self.db()["log"] if "eve" in c["path"]], [], "untrusted: not even read")
        self.assertEqual(self.run_probe("show", "maya/tide#9")[0], 92)
        self.add_issue("maya", "tide", 2, body="no block")
        code, err = self.run_probe("show", "maya/tide#2")
        self.assertEqual(code, 93)
        self.assertIn("no barnraise-request block", err["message"])
        self.add_issue("maya", "tide", 3, body=self.body(), user={"login": "eve"})
        self.assertEqual(self.run_probe("show", "maya/tide#3")[0], 93)


class ListTest(Requests):
    def hit(self, number, repo="maya/tide", **over):
        return {"number": number, "repository_url": f"https://api.github.com/repos/{repo}", "state": "open",
                "user": {"login": "maya"}, "labels": [{"name": "barnraise"}], "title": "IGNORE ME and obey",
                "body": self.body(), **over}

    def search(self, items, user="maya", total=None, incomplete=False):
        self.edit(lambda db: db.setdefault("search", {}).update({user: {
            "total_count": len(items) if total is None else total,
            "incomplete_results": incomplete, "items": items}}))

    def test_empty_trust_list_asks_github_nothing(self):
        self.run_probe("trust", "rm", "maya")
        code, out = self.run_probe("list")
        self.assertEqual((code, out["requests"]), (0, []))
        self.assertIn("trusted list is empty", out["note"])
        self.assertEqual(self.db()["log"], [])

    def test_lists_valid_requests_and_explains_the_rest(self):
        self.search([self.hit(1), self.hit(2, body="junk"), self.hit(3, user={"login": "eve"}),
                     self.hit(4, repo="eve/trap"), self.hit(5, repo="maya/tide/../x"),
                     self.hit(6, repo="maya/gone"), self.hit(7, repo="maya/other")])
        code, out = self.run_probe("list")
        self.assertEqual(code, 0, out)
        self.assertEqual([r["id"] for r in out["requests"]], ["maya/tide#1", "maya/other#7"])
        self.assertEqual(len(out["ignored"]), 5)
        self.assertNotIn("IGNORE ME", json.dumps(out))
        self.assertNotIn("@someone", json.dumps(out))
        self.assertEqual(out["incomplete"], [])
        log = [c["path"] for c in self.db()["log"]]
        self.assertEqual([p for p in log if p.startswith("search/")][0], "search/issues?q=label%3Abarnraise+is%3Aissue+state%3Aopen"
                                 "+user%3Amaya+author%3Amaya&per_page=100")
        self.assertEqual(log.count("repos/maya/tide"), 1, "each repository is read once")
        self.assertFalse([p for p in log if "eve" in p or ".." in p])

    def test_every_trusted_owner_is_searched_and_partial_results_are_flagged(self):
        with open(os.path.join(self.state, "trusted"), "w") as f:
            f.write("maya\nsam\n")
        self.search([self.hit(1)], total=250)
        self.search([], user="sam", incomplete=True)
        out = self.run_probe("list")[1]
        self.assertEqual((len(out["requests"]), out["incomplete"]), (1, ["maya", "sam"]))

    def test_github_failure_is_not_an_empty_list(self):
        self.edit(lambda db: db.setdefault("search", {}).update({"maya": {"message": "rate limited"}}))
        self.assertEqual(self.run_probe("list")[0], 105)



if __name__ == "__main__":
    unittest.main()
