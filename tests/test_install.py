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

    def test_a_harness_folder_that_is_a_link_to_the_skills_folder_is_not_a_conflict(self):
        os.makedirs(self.p(".agents", "skills"))
        os.makedirs(self.p(".claude"))
        os.symlink(self.p(".agents", "skills"), self.p(".claude", "skills"))
        out = self.cli("skill", "install", "--link", self.p(".claude", "skills"))[1]
        self.assertEqual(out["skipped"], [], out)
        self.assertIn(self.p(".claude", "skills", "barnraise"), out["linked"])
        self.assertFalse(os.path.islink(self.skill()))
        code, gone = self.cli("skill", "uninstall")
        self.assertEqual((code, gone["removed"], gone["not_removed"]), (0, True, []), gone)
        self.assertTrue(os.path.islink(self.p(".claude", "skills")))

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



@unittest.skipIf(os.geteuid() == 0, "root can look anywhere")
class PartialFailureTest(Installs):
    """The six findings of the review on issue #2."""

    def skill(self, *parts):
        return self.p(".agents", "skills", "barnraise", *parts)

    def lock(self, path, mode=0):
        os.chmod(path, mode)
        self.addCleanup(os.chmod, path, 0o700)

    def record(self):
        path = self.p(".barnraise", "skill-links")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return f.read().split()

    def test_1_a_retry_records_a_link_made_before_an_interruption(self):
        custom = self.p("custom")
        self.cli("skill", "install", "--link", custom)
        os.remove(self.p(".barnraise", "skill-links"))      # as if stopped before recording
        self.cli("skill", "install", "--link", custom)
        self.assertEqual(self.record(), [os.path.join(custom, "barnraise")])
        self.cli("skill", "uninstall")
        self.assertFalse(os.path.lexists(os.path.join(custom, "barnraise")))

    def test_2_a_link_that_cannot_be_checked_is_reported_and_remembered(self):
        mnt = self.p("mnt")
        link = os.path.join(mnt, "barnraise")
        self.cli("skill", "install", "--link", mnt)
        self.lock(mnt)
        code, out = self.cli("skill", "uninstall")
        self.assertEqual(code, 0, out)
        self.assertEqual([s["path"] for s in out["not_removed"]], [link])
        self.assertEqual(self.record(), [link])
        os.chmod(mnt, 0o700)
        out = self.cli("skill", "uninstall")[1]
        self.assertEqual((out["unlinked"], out["not_removed"]), ([link], []))
        self.assertEqual(self.record(), [])
        self.assertFalse(os.path.lexists(link))

    def test_2_links_that_are_gone_or_no_longer_ours_are_forgotten(self):
        a, b = self.p("a"), self.p("b")
        self.cli("skill", "install", "--link", a)
        self.cli("skill", "install", "--link", b)
        os.remove(os.path.join(a, "barnraise"))
        os.remove(os.path.join(b, "barnraise"))
        self.put(os.path.join(b, "barnraise"), "theirs")
        out = self.cli("skill", "uninstall")[1]
        self.assertEqual((out["unlinked"], out["not_removed"]), ([], []))
        self.assertEqual(self.record(), [])
        self.assertEqual(self.text(os.path.join(b, "barnraise")), "theirs")

    def test_3_a_failed_copy_leaves_no_temporary_file(self):
        with open(os.path.join(ROOT, "src", "install.src")) as f:
            code = f.read()
        failure = code.split("if write_file_bytes(tmp, data) < 0 {")[1].split("}")[0]
        self.assertIn("remove(tmp)", failure)

    def test_4_uninstall_does_not_say_absent_when_it_cannot_look(self):
        prefix = self.p("locked")
        self.cli("install", "--prefix", prefix)
        self.lock(prefix)
        code, err = self.cli("uninstall", "--prefix", prefix)
        self.assertEqual((code, err["type"]), (90, "permission_denied"))
        os.chmod(prefix, 0o700)
        self.assertTrue(os.path.exists(os.path.join(prefix, "barnraise")))
        self.put(self.p("file"), "x")
        self.assertEqual(self.cli("uninstall", "--prefix", self.p("file"))[1]["removed"], False)

    def test_5_a_folder_that_cannot_be_made_does_not_stop_the_rest(self):
        os.makedirs(self.p(".claude"))
        self.put(self.p("afile"), "x")
        code, out = self.cli("skill", "install", "--link", self.p("afile", "skills"))
        self.assertEqual(code, 0, out)
        claude = self.p(".claude", "skills", "barnraise")
        self.assertEqual(out["linked"], [claude])
        self.assertEqual([s["path"] for s in out["skipped"]], [self.p("afile", "skills", "barnraise")])
        self.assertEqual(self.record(), [claude])

    def test_6_one_link_that_cannot_be_removed_does_not_hide_the_others(self):
        a, b, c = self.p("a"), self.p("b"), self.p("c")
        for folder in (a, b, c):
            self.cli("skill", "install", "--link", folder)
        self.lock(b, 0o500)                                  # readable, not writable
        code, out = self.cli("skill", "uninstall")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["unlinked"], [os.path.join(a, "barnraise"), os.path.join(c, "barnraise")])
        self.assertEqual([s["path"] for s in out["not_removed"]], [os.path.join(b, "barnraise")])
        self.assertEqual(self.record(), [os.path.join(b, "barnraise")])
        self.assertTrue(out["removed"])


if __name__ == "__main__":
    unittest.main()
