"""doctor reports; it changes nothing, reads no secret and never claims isolation."""
import json, os, shutil, stat, subprocess, tempfile, unittest

from flowlib import ROOT

SECRET = "sup3r-s3cret-value-never-print"


class DoctorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)
        cls.bin = os.path.join(ROOT, "barnraise")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "home")
        self.tools = os.path.join(tmp.name, "tools")
        os.makedirs(self.home)
        os.makedirs(self.tools)
        os.symlink(shutil.which("env"), os.path.join(self.tools, "env"))
        self.log = os.path.join(tmp.name, "gh.log")
        self.gh("ok")

    def tool(self, name, script):
        path = os.path.join(self.tools, name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + script)
        os.chmod(path, 0o755)

    def gh(self, mode):
        api = {"ok": "echo '{\"login\":\"donor\"}'", "auth": "echo 'please log in' >&2; exit 4",
               "down": "echo 'error connecting' >&2; exit 1"}[mode]
        self.tool("gh", f'echo "$*" >> {self.log}\ncase "$1" in\n--version) echo "gh version 9.9.9" ;;\napi) {api} ;;\n*) exit 1 ;;\nesac\n')

    def put(self, rel, text=SECRET):
        path = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def snapshot(self):
        out = []
        for d, dirs, files in os.walk(self.home):
            for n in dirs + files:
                p = os.path.join(d, n)
                out.append((os.path.relpath(p, self.home), os.lstat(p).st_size, os.lstat(p).st_mtime_ns))
        return sorted(out)

    def doctor(self, path=None, **extra):
        env = {"HOME": self.home, "PATH": path or self.tools, **extra}
        before = self.snapshot()
        p = subprocess.run([self.bin, "doctor"], capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual((p.returncode, p.stderr), (0, ""), p.stdout)
        self.assertEqual(self.snapshot(), before, "doctor changes nothing")
        self.assertNotIn(SECRET, p.stdout)
        return json.loads(p.stdout)

    def check(self, report, name):
        found = [c for c in report["checks"] if c["name"] == name]
        self.assertTrue(found, name)
        return found[0]

    def test_ready_and_only_reads_from_github(self):
        out = self.doctor()
        self.assertTrue(out["ready"], out)
        self.assertIn("donor", self.check(out, "gh login")["detail"])
        with open(self.log) as f:
            self.assertEqual(f.read().splitlines(), ["--version", "api --method GET user"])
        self.assertEqual(self.check(out, "trust list")["detail"], "0 trusted owner(s)")
        self.assertEqual(self.check(out, "skill")["status"], "info")
        self.assertFalse(os.path.exists(os.path.join(self.home, ".barnraise")))

    def test_gh_problems_make_it_not_ready_but_still_report(self):
        for mode, needle in (("auth", "not logged in"), ("down", "cannot reach GitHub")):
            self.gh(mode)
            out = self.doctor()
            self.assertFalse(out["ready"])
            self.assertIn(needle, self.check(out, "gh login")["detail"])
            self.assertFalse([r for r in out["isolation"]["reachable"] if "gh" in r.split(":")[0]])
        os.remove(os.path.join(self.tools, "gh"))
        out = self.doctor()
        self.assertFalse(out["ready"])
        self.assertEqual(self.check(out, "gh")["status"], "fail")
        self.assertIn("isolation", out)

    def test_damaged_state_is_reported_not_fatal(self):
        for name, text in (("ledger", ""), ("ledger", "junk\n"), ("job", ""), ("trusted", "")):
            path = self.put(".barnraise/" + name, text)
            out = self.doctor()
            got = self.check(out, "local state")
            self.assertEqual((out["ready"], got["status"]), (False, "fail"), (name, text))
            self.assertIn("do not delete state", got["fix"])
            os.remove(path)

    def test_build_tools_never_decide_readiness(self):
        out = self.doctor()           # no cc, no machin on this PATH
        self.assertTrue(out["ready"])
        self.assertIn("not found", self.check(out, "build: machin")["detail"])
        self.assertIn("cannot check", self.check(out, "build: OpenSSL headers")["detail"])

    def test_openssl_headers_are_tested_by_compiling(self):
        self.tool("cc", 'if [ "$1" = --version ]; then echo "cc 1.0"; else grep -q "openssl/evp.h" && exit 0; exit 1; fi\n')
        grep = shutil.which("grep")
        os.symlink(grep, os.path.join(self.tools, "grep"))
        self.assertEqual(self.check(self.doctor(), "build: OpenSSL headers")["detail"], "found")
        self.tool("cc", 'if [ "$1" = --version ]; then echo "cc 1.0"; else exit 1; fi\n')
        self.assertEqual(self.check(self.doctor(), "build: OpenSSL headers")["detail"], "not found")
        self.tool("machin", 'echo \'{ "version": "0.146.3" }\'\n')
        self.assertIn("0.146.3", self.check(self.doctor(), "build: machin")["detail"])

    def test_exposure_is_listed_by_name_without_reading_anything(self):
        for rel in (".ssh/id_ed25519", ".ssh/id_rsa", ".ssh/id_rsa.pub", ".ssh/config",
                    ".aws/credentials", ".netrc"):
            path = self.put(rel)
            os.chmod(path, 0)         # unreadable: doctor must not need to open it
        out = self.doctor(MY_API_KEY=SECRET, github_token=SECRET, EMPTY_TOKEN="", HARMLESS=SECRET,
                          SSH_AUTH_SOCK="/tmp/agent")
        iso = out["isolation"]
        text = " | ".join(iso["reachable"])
        self.assertEqual(iso["verdict"], "exposed")
        for needle in ("2 file(s) in ~/.ssh", "~/.aws/credentials", "~/.netrc", "MY_API_KEY, github_token",
                       "SSH agent", "logged-in gh"):
            self.assertIn(needle, text)
        for absent in ("EMPTY_TOKEN", "HARMLESS", "~/.npmrc"):
            self.assertNotIn(absent, text)

    def test_it_never_claims_isolation(self):
        self.gh("auth")               # remove the one exposure we control
        iso = self.doctor(container="docker")["isolation"]
        self.assertIn(iso["verdict"], ("unknown", "exposed"))   # the test machine may expose more
        self.assertFalse([r for r in iso["reachable"] if "~/" in r or "variables" in r])
        self.assertIn("container", iso["container"])
        self.assertIn("never proof of isolation", iso["advice"])
        # a container alone must not be presented as enough
        self.assertIn("does not keep the agent from the GitHub login", iso["advice"])
        self.assertTrue(any("allowlist" in c for c in iso["cannot_tell"]))
        with open(os.path.join(ROOT, "src", "doctor.src")) as f:
            code = "\n".join(l for l in f if not l.lstrip().startswith("//"))
        self.assertNotRegex(code, r'verdict\s*(:=|=|:)\s*"isolated"')

    def test_install_and_skill_states(self):
        run = lambda *a: subprocess.run([self.bin, *a], check=True, capture_output=True,
                                        env={"HOME": self.home, "PATH": self.tools})
        os.makedirs(os.path.join(self.home, ".claude"))
        run("install")
        run("skill", "install")
        out = self.doctor()
        self.assertIn("not on PATH", self.check(out, "installed binary")["detail"])
        self.assertEqual(self.check(out, "skill")["status"], "ok")
        self.assertEqual(self.check(out, "skill link")["status"], "ok")
        local = os.path.join(self.home, ".local", "bin")
        self.assertEqual(self.check(self.doctor(path=self.tools + ":" + local), "installed binary")["status"], "ok")
        os.remove(os.path.join(self.home, ".claude", "skills", "barnraise"))
        with open(os.path.join(self.home, ".agents", "skills", "barnraise", "SKILL.md"), "a") as f:
            f.write("changed\n")
        with open(os.path.join(local, "barnraise"), "ab") as f:
            f.write(b"x")
        out = self.doctor()
        for name in ("installed binary", "skill", "skill link"):
            self.assertEqual(self.check(out, name)["status"], "warn", name)
        self.assertTrue(out["ready"], "installation warnings do not block use")


if __name__ == "__main__":
    unittest.main()
