"""install, uninstall and the skill, always inside a throwaway HOME."""
import json, os, shutil, stat, subprocess, tempfile, unittest

from flowlib import ROOT


class Installs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)
        cls.bin = os.path.join(ROOT, "barnraise")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "home")
        os.makedirs(self.home)
        self.cwd = tmp.name

    def cli(self, *args, binary=None, path="/usr/bin:/bin"):
        p = subprocess.run([binary or self.bin, *args], capture_output=True, text=True, timeout=30,
                           cwd=self.cwd, env={"HOME": self.home, "PATH": path, "PWD": self.cwd})
        if p.returncode == 0:
            return 0, json.loads(p.stdout)
        return p.returncode, json.loads(p.stderr)["error"]

    def p(self, *parts):
        return os.path.join(self.home, *parts)

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def text(self, path):
        with open(path) as f:
            return f.read()

    def everything(self):
        return sorted(os.path.relpath(os.path.join(d, n), self.home)
                      for d, dirs, files in os.walk(self.home) for n in files + dirs)


class BinaryTest(Installs):
    def test_install_copies_a_working_executable_to_local_bin(self):
        code, out = self.cli("install")
        target = self.p(".local", "bin", "barnraise")
        self.assertEqual((code, out["installed"]), (0, target), out)
        self.assertIn("not on your PATH", out["note"])
        self.assertFalse(os.path.islink(target))
        self.assertEqual(stat.S_IMODE(os.stat(target).st_mode), 0o755)
        with open(target, "rb") as a, open(self.bin, "rb") as b:
            self.assertEqual(a.read(), b.read())
        self.assertEqual(self.cli("version", binary=target)[0], 0)
        # nothing else appears in HOME: no profile, no state, no skill
        self.assertEqual(self.everything(), [".local", ".local/bin", ".local/bin/barnraise"])

    def test_install_twice_and_from_the_installed_copy(self):
        self.cli("install")
        target = self.p(".local", "bin", "barnraise")
        self.assertEqual(self.cli("install")[0], 0)
        self.assertEqual(self.cli("install", binary=target)[0], 0)
        self.assertEqual(self.cli("version", binary=target)[0], 0)
        self.assertEqual(os.listdir(os.path.dirname(target)), ["barnraise"])

    def test_prefix_relative_path_and_path_note(self):
        out = self.cli("install", "--prefix", "tools/bin/")[1]
        self.assertEqual(out["installed"], os.path.join(self.cwd, "tools/bin/barnraise"))
        out = self.cli("install", "--prefix", "tools/bin", path=os.path.join(self.cwd, "tools/bin"))[1]
        self.assertEqual(out["note"], "")

    def test_replacing_a_link_does_not_write_through_it(self):
        other = self.p("other-file")
        self.put(other, "keep me")
        os.makedirs(self.p(".local", "bin"))
        os.symlink(other, self.p(".local", "bin", "barnraise"))
        self.assertEqual(self.cli("install")[0], 0)
        self.assertEqual(self.text(other), "keep me")
        self.assertFalse(os.path.islink(self.p(".local", "bin", "barnraise")))

    @unittest.skipIf(os.geteuid() == 0, "root can write anywhere")
    def test_a_folder_you_cannot_write_is_a_permission_error(self):
        locked = self.p("locked")
        os.makedirs(locked)
        os.chmod(locked, 0o500)
        self.addCleanup(os.chmod, locked, 0o700)
        for prefix in (locked, os.path.join(locked, "deeper")):
            code, err = self.cli("install", "--prefix", prefix)
            self.assertEqual((code, err["type"]), (90, "permission_denied"))
        self.assertEqual(os.listdir(locked), [])

    def test_uninstall_removes_only_the_binary_and_repeats_safely(self):
        self.cli("install")
        self.cli("skill", "install")
        self.put(self.p(".barnraise", "trusted"), "maya\n")
        code, out = self.cli("uninstall")
        self.assertEqual((code, out["removed"]), (0, True))
        self.assertEqual(self.cli("uninstall")[1]["removed"], False)
        self.assertTrue(os.path.exists(self.p(".agents", "skills", "barnraise", "SKILL.md")))
        self.assertEqual(self.text(self.p(".barnraise", "trusted")), "maya\n")
        os.makedirs(self.p(".local", "bin", "barnraise"))
        self.assertEqual(self.cli("uninstall")[0], 94)
        self.assertTrue(os.path.isdir(self.p(".local", "bin", "barnraise")))

    def test_flags(self):
        for args in (("install", "x"), ("install", "--prefix", ""), ("install", "--link", "a"),
                     ("skill",), ("skill", "other"), ("skill", "install", "--prefix", "a"),
                     ("skill", "install", "--link", ""), ("status", "--prefix", "a"), ("install", "--approve", "x")):
            self.assertEqual(self.cli(*args)[0], 80, args)
        self.assertEqual(self.everything(), [])


class SkillTest(Installs):
    def skill(self, *parts):
        return self.p(".agents", "skills", "barnraise", *parts)

    def test_installs_a_short_skill_that_points_at_the_guide(self):
        code, out = self.cli("skill", "install")
        self.assertEqual((code, out["skill"], out["linked"]), (0, self.skill("SKILL.md"), []), out)
        text = self.text(self.skill("SKILL.md"))
        _, front, body = text.split("---\n", 2)
        fields = dict(line.split(": ", 1) for line in front.strip().splitlines())
        self.assertEqual(sorted(fields), ["description", "name"])
        self.assertEqual(fields["name"], "barnraise")
        self.assertNotIn(": ", fields["description"], "would break the YAML")
        self.assertIn("Use only when the user asks", fields["description"])
        for needle in ("`barnraise guide`", "Only your user can", "Do not install anything unasked"):
            self.assertIn(needle, body)
        self.assertLess(len(text), 1200)
        self.assertFalse(os.path.exists(self.p(".claude")), "no folder is made for an absent harness")

    def test_links_for_claude_and_named_folders_then_removes_them_all(self):
        os.makedirs(self.p(".claude"))
        extra = self.p("harness", "skills")
        out = self.cli("skill", "install", "--link", extra)[1]
        links = [self.p(".claude", "skills", "barnraise"), os.path.join(extra, "barnraise")]
        self.assertEqual(out["linked"], links)
        for link in links:
            self.assertEqual(os.readlink(link), self.skill())
        self.assertEqual(self.cli("skill", "install")[1]["linked"], links[:1], "repeating is fine")
        # --link is remembered: uninstall needs no flag
        out = self.cli("skill", "uninstall")[1]
        self.assertEqual((out["removed"], sorted(out["unlinked"]), out["left_behind"]), (True, sorted(links), ""))
        self.assertFalse(any(os.path.lexists(l) for l in links))
        self.assertFalse(os.path.exists(self.skill()))
        self.assertEqual(self.cli("skill", "uninstall")[1]["removed"], False)

    def test_never_touches_what_it_did_not_make(self):
        os.makedirs(self.p(".claude", "skills", "barnraise"))
        self.put(self.p(".claude", "skills", "barnraise", "SKILL.md"), "theirs")
        elsewhere = self.p("elsewhere")
        os.makedirs(elsewhere)
        os.makedirs(self.p("h"))
        os.symlink(elsewhere, self.p("h", "barnraise"))
        out = self.cli("skill", "install", "--link", self.p("h"))[1]
        self.assertEqual((out["linked"], len(out["skipped"])), ([], 2))
        self.cli("skill", "uninstall", "--link", self.p("h"))
        self.assertEqual(self.text(self.p(".claude", "skills", "barnraise", "SKILL.md")), "theirs")
        self.assertEqual(os.readlink(self.p("h", "barnraise")), elsewhere)

    def test_someone_elses_skill_is_left_alone(self):
        self.put(self.skill("SKILL.md"), "my own barnraise skill")
        for verb in ("install", "uninstall"):
            code, err = self.cli("skill", verb)
            self.assertEqual((code, err["type"]), (95, "skill_exists"), verb)
        self.assertEqual(self.text(self.skill("SKILL.md")), "my own barnraise skill")

    def test_a_linked_skill_folder_or_file_is_not_followed(self):
        real = self.p("dotfiles")
        os.makedirs(real)
        os.makedirs(self.p(".agents", "skills"))
        os.symlink(real, self.skill())
        self.assertEqual(self.cli("skill", "install")[0], 95)
        self.assertEqual(os.listdir(real), [])

    def test_update_overwrites_our_own_file_and_keeps_other_files(self):
        self.cli("skill", "install")
        original = self.text(self.skill("SKILL.md"))
        self.put(self.skill("SKILL.md"), original + "\nedited\n")
        self.cli("skill", "install")
        self.assertEqual(self.text(self.skill("SKILL.md")), original)
        self.put(self.skill("notes.md"), "mine")
        out = self.cli("skill", "uninstall")[1]
        self.assertEqual(out["left_behind"], self.skill())
        self.assertEqual(self.text(self.skill("notes.md")), "mine")



if __name__ == "__main__":
    unittest.main()
