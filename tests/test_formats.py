"""Validators for text written by strangers."""
import json, os, resource, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHA = "a" * 40
SOURCES = ["src/errors.src", "src/proc.src", "src/formats.src",
           "src/gh.src", "tests/lib_probe.src"]


def request(**over):
    d = {"v": 1, "commit": SHA, "scope": ["src/sync/", "README.md"],
         "question": "Can a retry write twice?"}
    d.update(over)
    return {k: v for k, v in d.items() if v is not None}


def fenced(doc, tag="barnraise-request"):
    text = doc if isinstance(doc, str) else json.dumps(doc, indent=1)
    return f"Please review.\r\n\r\n```{tag}\r\n{text}\r\n```\r\nThanks\r\n"


FINDING = {"file": "src/a.js", "line": 3, "severity": "high", "problem": "p", "evidence": "e"}


def review(**over):
    d = {"v": 1, "commit": SHA, "agent": "some-agent", "model": "some-model", "findings": [FINDING]}
    d.update(over)
    return {k: v for k, v in d.items() if v is not None}


class Probe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        mfl = os.path.join(cls.tmp.name, "lib.mfl")
        cls.bin = os.path.join(cls.tmp.name, "lib")
        with open(mfl, "w") as f:
            subprocess.run(["machin", "encode", *SOURCES], cwd=ROOT, stdout=f, check=True)
        subprocess.run(["machin", "build", mfl, "--safe", "--cflags", "-I" + os.path.join(ROOT, "src"),
                        "-o", cls.bin], cwd=ROOT, check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def probe(self, *args):
        return subprocess.run([self.bin, *args], capture_output=True, text=True,
                              check=True, timeout=30).stdout.rstrip("\n")

    def file(self, text, name="in"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", newline="") as f:
            f.write(text)
        return path

    def req(self, body):
        return json.loads(self.probe("request", self.file(body)))

    def rev(self, doc):
        return json.loads(self.probe("review", self.file(doc if isinstance(doc, str) else json.dumps(doc))))


class RequestTest(Probe):
    def test_valid(self):
        got = self.req(fenced(request(question="Two\nlines é ✓")))
        self.assertEqual(got["err"], "")
        self.assertEqual((got["commit"], got["scope"], got["question"]),
                         (SHA, ["src/sync/", "README.md"], "Two\nlines é ✓"))

    def rejected(self, body, needle):
        got = self.req(body)
        self.assertIn(needle, got["err"], body[:200])
        self.assertEqual(got["commit"], "")

    def test_block_rules(self):
        self.rejected("nothing here", "no barnraise-request block")
        self.rejected(fenced(request()) * 2, "more than one")
        self.rejected("```barnraise-request\n{}", "not closed")
        self.rejected(fenced("x" * 70000), "too large")

    def test_json_rules(self):
        self.rejected(fenced('{"v":1,'), "not valid JSON")
        self.rejected(fenced('{"v":1} trailing'), "not valid JSON")
        self.rejected(fenced("[1]"), "JSON object")
        for v in (2, "1", 1.0, None):
            self.rejected(fenced(request(v=v)), "version")

    def test_commit(self):
        for bad in ("a" * 39, "A" * 40, "g" * 40, "main", "a" * 40 + "\nrm"):
            self.rejected(fenced(request(commit=bad)), "commit")
        self.rejected(fenced(request(commit=int("1" * 40))), "string")

    def test_question(self):
        self.rejected(fenced(request(question="  ")), "empty")
        self.rejected(fenced(request(question="x" * 1001)), "longer")
        self.assertEqual(self.req(fenced(request(question="é" * 1000)))["err"], "")
        for bad in ("a\u0000b", "red \u001b[31m", "abc‮dcb", "x⁦y", "c1\u009b", "cr\rx"):
            self.rejected(fenced(request(question=bad)), "question")
        # the same characters written raw instead of escaped
        self.rejected(fenced(json.dumps(request(question="abc‮dcb"), ensure_ascii=False)), "direction")

    def test_scope(self):
        for bad in ([], "src", [1], ["a"] * 21, [""], ["/etc/passwd"], ["../x"], ["a/../b"],
                    ["./a"], ["a//b"], [".git/config"], ["x/.GIT/y"], ["a\\b"], ["a\nb"], ["/"]):
            self.assertNotEqual(self.req(fenced(request(scope=bad)))["err"], "", bad)


class ReviewTest(Probe):
    def test_valid(self):
        got = self.rev(review())
        self.assertEqual((got["err"], got["count"], got["agent"]), ("", 1, "some-agent"))

    def test_empty_needs_what_was_checked(self):
        self.assertIn(".checked", self.rev(review(findings=[]))["err"])
        got = self.rev(review(findings=[], checked="read src/"))
        self.assertEqual((got["err"], got["checked"]), ("", "read src/"))

    def test_bad_findings(self):
        for over in ({"line": 0}, {"line": -1}, {"line": "3"}, {"line": 1.5}, {"line": 10 ** 12},
                     {"severity": "critical"}, {"file": "../x"}, {"file": "dir/"},
                     {"problem": ""}, {"evidence": "\u001b]0;x\u0007"}):
            got = self.rev(review(findings=[{**FINDING, **over}]))
            self.assertNotEqual(got["err"], "", over)
            self.assertEqual(got["count"], 0)
        self.assertIn("evidence", self.rev(review(findings=[{k: v for k, v in FINDING.items() if k != "evidence"}]))["err"])

    def test_limits(self):
        self.assertEqual(self.rev(review(findings=[FINDING] * 50))["count"], 50)
        self.assertIn("more than 50", self.rev(review(findings=[FINDING] * 51))["err"])
        self.assertIn("array", self.rev(review(findings={}))["err"])
        self.assertIn("model", self.rev(review(model=None))["err"])


class HostileSizeTest(Probe):
    """Text from strangers must not make the CLI eat memory."""

    def test_large_escaped_string_in_bounded_memory(self):
        body = fenced(request(question="\n" * 29000 + "x"))
        p = subprocess.run([self.bin, "request", self.file(body)], capture_output=True, text=True, timeout=30,
                           preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (200 << 20, 200 << 20)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("longer", json.loads(p.stdout)["err"])


class IdTest(Probe):
    def test_ids(self):
        self.assertEqual(self.probe("id", "maya/tide.clock#12"), "maya tide.clock 12")
        for bad in ("a/b", "a/b#0", "a/b#-1", "a/../b#1", "a/..#1", "-a/b#1", "a b/c#1",
                    "a/b#1\n", "a/b#1; ls", "a/b?x=1#1", "a/b%2F#1", "#1", "a/b#1234567890"):
            self.assertEqual(self.probe("id", bad), "invalid", repr(bad))


class EligibilityTest(Probe):
    def check(self, issue=None, repo=None, owner="Maya"):
        i = {"state": "open", "user": {"login": "maya"}, "labels": [{"name": "x"}, {"name": "barnraise"}]}
        r = {"private": False, "owner": {"login": "maya", "type": "User"}}
        i.update(issue or {})
        r.update(repo or {})
        return self.probe("eligible", owner, self.file(json.dumps(i), "i"), self.file(json.dumps(r), "r"))

    def test_rules(self):
        self.assertEqual(self.check(), "")
        self.assertIn("someone else", self.check(owner="eve"))
        self.assertIn("not opened by", self.check(issue={"user": {"login": "eve"}}))
        self.assertIn("organisation", self.check(repo={"owner": {"login": "maya", "type": "Organization"}}))
        self.assertIn("not public", self.check(repo={"private": True}))
        self.assertIn("not open", self.check(issue={"state": "closed"}))
        self.assertIn("pull request", self.check(issue={"pull_request": {"url": "u"}}))
        self.assertIn("label", self.check(issue={"labels": []}))

    def test_missing_fields_fail_closed(self):
        self.assertNotEqual(self.probe("eligible", "maya", self.file("{}", "i"), self.file("{}", "r")), "")


if __name__ == "__main__":
    unittest.main()
