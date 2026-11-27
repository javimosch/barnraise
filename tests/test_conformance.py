"""Clauses of the CLI specs that the black-box checker does not cover."""
import glob, json, os, re, subprocess, tempfile, unittest

from flowlib import ROOT


class SpecTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)
        cls.bin = os.path.join(ROOT, "barnraise")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name

    def run_cli(self, *args):
        argv = [self.bin.encode()] + [a if isinstance(a, bytes) else a.encode() for a in args]
        return subprocess.run(argv, capture_output=True, timeout=30,
                              env={"HOME": self.home, "PATH": "/usr/bin:/bin"})

    def ok(self, *args):
        p = self.run_cli(*args)
        self.assertEqual((p.returncode, p.stderr), (0, b""), args)
        return json.loads(p.stdout)

    def sources(self):
        for path in glob.glob(os.path.join(ROOT, "src", "*.src")):
            with open(path) as f:
                yield f.read()

    def test_help_is_the_catalog_and_points_at_the_guide(self):
        catalog = self.ok("help-json")
        for args in (("help",), ("--help",), ("-h",), ("help", "--json"), ("--help-json",)):
            self.assertEqual(self.ok(*args), catalog, args)
        self.assertIn("guide", catalog["commands"])
        self.assertIn("help", catalog["commands"])
        self.assertEqual(self.run_cli("help", "x").returncode, 80)
        # asking for help must never run the command it is asked about
        self.assertEqual(self.ok("trust", "add", "maya", "--help"), catalog)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".barnraise")))

    def test_one_version_everywhere(self):
        version = self.ok("version")
        self.assertEqual(version["version"], self.ok("guide")["version"])
        self.assertEqual(version["version"], self.ok("help-json")["version"])
        self.assertEqual((version["barnraise"], version["format"]), (version["version"], "1.0"))

    def test_catalog_lists_every_exit_code_and_variable_the_code_uses(self):
        catalog = self.ok("help-json")
        codes, names = set(), set()
        for text in self.sources():
            codes |= set(re.findall(r"\bdie\((\d+),", text))
            names |= set(re.findall(r'\benv\("([A-Za-z_]+)"\)', text))
        self.assertLessEqual(codes, set(catalog["exit_codes"]))
        self.assertLessEqual(names, set(catalog["env"]))
        self.assertTrue(all(80 <= int(c) <= 119 for c in codes))

    def test_errors_are_always_valid_utf8_json(self):
        cases = [(b"\xff\xfe",), (b"--\xc3",), ("show", b"\xff/x#1"), ("trust", "add", b"\xff"),
                 ("install", "--prefix", b"/tmp/\xff"), ("ask", "--question", b"\xc3\x28"),
                 ('a"b\\c',), ("x\x1b[31m",), ("line\nbreak",), ("--" + "x" * 5000,)]
        for args in cases:
            p = self.run_cli(*args)
            err = json.loads(p.stderr.decode("utf-8"))
            self.assertEqual((err["ok"], err["error"]["code"], p.stdout), (False, p.returncode, b""), args)
            self.assertEqual(err["error"]["code"], 80 if p.returncode == 80 else p.returncode)
            self.assertNotIn(b"\x1b", p.stderr)
            self.assertLessEqual(set(err["error"]), {"code", "type", "message", "recoverable", "suggestions"})
        self.assertFalse(os.path.exists(os.path.join(self.home, ".barnraise")))

    def test_built_with_bounds_checks(self):
        with open(os.path.join(ROOT, "build.sh")) as f:
            build = f.read()
        for line in build.splitlines():
            if '"$MACHIN" build' in line:
                self.assertIn("--safe", line)


if __name__ == "__main__":
    unittest.main()
