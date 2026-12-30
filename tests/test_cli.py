"""The CLI contract, with a fake gh on PATH. Nothing here reaches GitHub."""
import json, os, re, shutil, stat, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE_GH = """#!/bin/sh
printf '%s\\n' "$GH_HOST $*" >> "$FAKE_LOG"
case "$FAKE_MODE" in
  user) echo '{"type":"User"}' ;;
  org) echo '{"type":"Organization"}' ;;
  auth) echo 'please log in' >&2; exit 4 ;;
  missing) echo 'gh: Not Found (HTTP 404)' >&2; exit 1 ;;
  down) echo 'error connecting' >&2; exit 1 ;;
  garbage) echo '<html>' ;;
esac
"""


class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)
        cls.bin = os.path.join(ROOT, "barnraise")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        gh = os.path.join(self.tmp.name, "gh")
        with open(gh, "w") as f:
            f.write(FAKE_GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IXUSR)
        self.log = os.path.join(self.tmp.name, "log")
        self.state = os.path.join(self.tmp.name, "state")

    def cli(self, *args, mode="user", path=None):
        env = dict(os.environ, PATH=path or self.tmp.name + os.pathsep + os.environ["PATH"],
                   BARNRAISE_HOME=self.state, FAKE_LOG=self.log, FAKE_MODE=mode, GH_HOST="evil.example")
        p = subprocess.run([self.bin, *args], capture_output=True, text=True, env=env, timeout=30)
        if p.returncode == 0:
            self.assertEqual(p.stderr, "")
            return 0, json.loads(p.stdout)
        self.assertEqual(p.stdout, "", "errors keep stdout empty")
        err = json.loads(p.stderr)
        self.assertEqual(err["error"]["code"], p.returncode)
        self.assertEqual(err["error"]["recoverable"], 100 <= p.returncode < 110)
        return p.returncode, err

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()

    def test_trust_cycle(self):
        self.assertEqual(self.cli("trust", "ls")[1]["trusted"], [])
        self.assertEqual(self.cli("trust", "add", "Maya")[1]["trusted"], ["maya"])
        self.cli("trust", "add", "sam")
        self.assertEqual(self.cli("trust", "add", "MAYA")[1]["trusted"], ["maya", "sam"])
        self.assertEqual(self.cli("trust", "rm", "maya", "--json")[1]["trusted"], ["sam"])
        self.assertEqual(self.cli("trust", "rm", "sam")[1]["trusted"], [])
        # the host cannot be redirected from the environment
        self.assertTrue(all(c.startswith("github.com api --method GET users/") for c in self.calls()))

    def test_bad_names_never_reach_gh(self):
        for bad in ("../x", "a;b", "a b", "a/b", "$(id)", "x" * 40):
            self.assertEqual(self.cli("trust", "add", bad)[0], 82, bad)
        self.assertEqual(self.cli("trust", "add", "-x")[0], 80)
        self.assertEqual(self.calls(), [])

    def test_gh_failures_are_typed_and_add_nothing(self):
        for mode, code in (("org", 93), ("auth", 90), ("missing", 92), ("down", 105), ("garbage", 105)):
            self.assertEqual(self.cli("trust", "add", "maya", mode=mode)[0], code, mode)
        self.assertEqual(self.cli("trust", "ls")[1]["trusted"], [])

    def test_gh_not_installed(self):
        only = os.path.join(self.tmp.name, "onlyenv")
        os.mkdir(only)
        os.symlink(shutil.which("env"), os.path.join(only, "env"))
        code, err = self.cli("trust", "add", "maya", path=only)
        self.assertEqual((code, err["error"]["type"]), (90, "gh_missing"))

    def test_an_emptied_trust_list_is_not_left_as_an_empty_file(self):
        self.cli("trust", "add", "maya")
        self.cli("trust", "rm", "maya")
        self.assertGreater(os.path.getsize(os.path.join(self.state, "trusted")), 0)
        self.assertEqual(self.cli("trust", "ls")[1]["trusted"], [])

    def test_unreadable_list_is_not_treated_as_empty(self):
        os.makedirs(os.path.join(self.state, "trusted"))
        self.assertEqual(self.cli("trust", "ls")[0], 94)

    def test_help_json_lists_only_what_works(self):
        catalog = self.cli("help-json")[1]
        self.assertEqual(sorted(catalog["commands"]),
                         ["ask", "doctor", "give", "guide", "help", "help-json", "install", "list", "release", "show",
                          "skill install", "skill uninstall", "standing add",
                          "standing ls", "standing rm", "status", "submit", "trust add",
                          "trust ls", "trust rm", "uninstall", "version"])
        self.assertEqual(self.cli("--help-json")[1], catalog)
        for name in ("verdict", "update"):
            self.assertEqual(self.cli(name)[0], 80, name)

    def test_version_and_usage(self):
        self.assertRegex(self.cli("version")[1]["build"], r"^[0-9a-f]{12}$")
        for args in ((), ("nope",), ("version", "x"), ("--wat",), ("trust",), ("trust", "add")):
            self.assertEqual(self.cli(*args)[0], 80, args)


class NoShellTest(unittest.TestCase):
    def test_sources_never_use_the_shell_builtins(self):
        src = os.path.join(ROOT, "src")
        for name in os.listdir(src):
            with open(os.path.join(src, name)) as f:
                code = "\n".join(l for l in f.read().splitlines() if not l.lstrip().startswith(("//", "/*", "*")))
            self.assertIsNone(re.search(r"(?<![\w.])(exec|system|popen)\s*\(", code), name)


if __name__ == "__main__":
    unittest.main()
