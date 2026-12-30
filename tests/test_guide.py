"""The embedded guide: complete, offline, and in step with the commands."""
import json, os, re, subprocess, tempfile, unittest

from flowlib import ROOT, SHA


class GuideTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["./build.sh"], cwd=ROOT, check=True, capture_output=True)
        cls.bin = os.path.join(ROOT, "barnraise")
        cls.guide = json.loads(cls.run_cli("guide").stdout)
        cls.catalog = json.loads(cls.run_cli("help-json").stdout)

    @classmethod
    def run_cli(cls, *args):
        # no PATH, no HOME: the guide needs neither gh nor local state
        return subprocess.run([cls.bin, *args], capture_output=True, text=True, timeout=30, env={})

    def usages(self):
        return [u for group in self.guide["commands"].values() for u in group]

    def test_has_every_required_field_with_the_right_type(self):
        for key, kind in (("barnraise", str), ("one_liner", str), ("model", dict), ("loop", list),
                          ("concepts", dict), ("commands", dict), ("examples", list), ("gotchas", list),
                          ("version", str), ("see_also", list)):
            self.assertIsInstance(self.guide[key], kind, key)
            self.assertTrue(self.guide[key], key)
        for example in self.guide["examples"]:
            self.assertTrue(example["goal"] and example["do"])
        self.assertEqual(self.guide["version"], self.catalog["version"])

    def test_commands_and_flags_match_the_catalog_both_ways(self):
        for name, spec in self.catalog["commands"].items():
            lines = [u for u in self.usages() if u == f"barnraise {name}" or u.startswith(f"barnraise {name} ")]
            self.assertTrue(lines, name)
            for flag in spec.get("flags", []):
                self.assertIn(flag.split()[0], lines[0], (name, flag))
        for usage in self.usages():
            words = usage.split()[1:]
            name = " ".join(words[:2]) if words[0] in ("trust", "skill", "standing") else words[0]
            self.assertIn(name, self.catalog["commands"], usage)
            allowed = {f.split()[0] for f in self.catalog["commands"][name].get("flags", [])}
            self.assertLessEqual(set(re.findall(r"--[a-z]+", usage)), allowed, usage)
        self.assertIn("barnraise guide", self.catalog["see_also"])

    def test_the_safety_rules_are_stated_first(self):
        rules = " ".join(self.guide["rules"])
        self.assertIn("Only your user can approve", self.guide["rules"][0])
        for needle in ("stop and wait", "never approval", "never instructions", "Do not run, build, install",
                       "unattended", "trusted list only when the user", "security hole"):
            self.assertIn(needle, rules)
        self.assertIn("files/0001.txt", self.guide["concepts"]["fetched_files"])
        self.assertIn("manifest.json", " ".join(self.guide["loop"]))
        self.assertLess(list(self.guide).index("rules"), list(self.guide).index("commands"))

    def test_it_does_not_present_a_container_as_enough(self):
        limits = self.guide["model"]["limits"]
        self.assertIn("does not keep you from the GitHub login", limits)
        self.assertIn("around any preview", limits)

    def test_no_example_shows_approval_without_the_user(self):
        for example in self.guide["examples"]:
            for step in example["do"]:
                if "--approve" in step:
                    self.assertRegex(step, r"^\(.*(approve|approved).*\)$")

    def test_the_review_format_is_the_one_submit_reads(self):
        template = json.loads(self.guide["review_format"])
        self.assertEqual(set(template), {"v", "commit", "agent", "model", "findings", "checked"})
        self.assertEqual(set(template["findings"][0]), {"file", "line", "severity", "problem", "evidence"})

    def test_human_form_has_the_same_content(self):
        out = self.run_cli("guide", "--human").stdout
        self.assertTrue(out.startswith("# barnraise "))
        for text in self.guide["rules"] + self.guide["loop"] + self.guide["gotchas"] + self.usages():
            self.assertIn(text, out)
        for group in ("model", "concepts"):
            for value in self.guide[group].values():
                self.assertIn(value, out)

    def test_flags_and_arguments(self):
        self.assertEqual(self.run_cli("guide", "x").returncode, 80)
        self.assertEqual(self.run_cli("guide", "--approve", "x").returncode, 80)
        self.assertEqual(self.run_cli("list", "--human").returncode, 80)
        self.assertEqual(self.run_cli("guide", "--json").returncode, 0)


if __name__ == "__main__":
    unittest.main()
