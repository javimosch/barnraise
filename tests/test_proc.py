"""The process runner: arguments stay literal, and bad runs return no output."""
import os, subprocess, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ProcTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        mfl = os.path.join(cls.tmp.name, "probe.mfl")
        cls.bin = os.path.join(cls.tmp.name, "probe")
        with open(mfl, "w") as f:
            subprocess.run(["machin", "encode", "src/proc.src", "tests/proc_probe.src"],
                           cwd=ROOT, stdout=f, check=True)
        subprocess.run(["machin", "build", mfl, "--safe", "--cflags", "-I" + os.path.join(ROOT, "src"),
                        "-o", cls.bin], cwd=ROOT, check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def probe(self, *argv, stdin="", timeout_ms=10000, env=None):
        p = subprocess.run([self.bin, str(timeout_ms), stdin, *argv], capture_output=True,
                           text=True, timeout=60, cwd=self.tmp.name, env=env)
        code, _, out = p.stdout.partition("\n")
        return int(code), out, p.stderr

    def test_hostile_arguments_stay_literal(self):
        hostile = ["$(touch pwned)", "`touch pwned`", "; touch pwned", "a && touch pwned",
                   "| touch pwned", "> pwned", "*", "~", "$HOME", "'\"\\", "two words",
                   "line\nbreak", "", "--flag=$(id)", "é ✓"]
        code, out, _ = self.probe("printf", "[%s]\\n", *hostile)
        self.assertEqual(code, 0)
        self.assertEqual(out, "".join(f"[{a}]\n" for a in hostile))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "pwned")))

    def test_program_name_is_not_a_command_line(self):
        code, out, _ = self.probe("true; touch pwned")
        self.assertEqual((code, out), (-4, ""))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "pwned")))

    def test_exit_code_stdout_stderr_and_stdin(self):
        code, out, err = self.probe("sh", "-c", "cat; echo oops >&2; exit 7", stdin="body $(x)")
        self.assertEqual((code, out, err), (7, "body $(x)", "oops\n"))

    def test_large_stdin_and_output_do_not_deadlock(self):
        body = "x" * 100000
        code, out, _ = self.probe("cat", stdin=body)
        self.assertEqual((code, len(out)), (0, len(body)))

    def test_child_that_ignores_stdin(self):
        code, _, _ = self.probe("true", stdin="y" * 100000)
        self.assertEqual(code, 0)

    def test_timeout_kills_and_drops_output(self):
        start = time.time()
        code, out, _ = self.probe("sh", "-c", "echo partial; exec sleep 30", timeout_ms=300)
        self.assertEqual((code, out), (-2, ""))
        self.assertLess(time.time() - start, 10)

    def test_timeout_after_outputs_close(self):
        code, _, _ = self.probe("sh", "-c", "exec >&- 2>&-; exec sleep 30", timeout_ms=300)
        self.assertEqual(code, -2)

    def test_nul_byte_is_refused_not_truncated(self):
        code, out, _ = self.probe("printf", "a\\0b")
        self.assertEqual((code, out), (-5, ""))

    def test_output_cap(self):
        code, out, _ = self.probe("head", "-c", str(33 * 1024 * 1024), "/dev/urandom")
        self.assertIn(code, (-3, -5))
        code, out, _ = self.probe("sh", "-c", "yes | head -c 34000000")
        self.assertEqual((code, out), (-3, ""))


if __name__ == "__main__":
    unittest.main()
