"""Fetching a stranger's files must not run, place or name anything for them."""
import base64, json, os, stat, subprocess, unittest

from flowlib import SHA, TREE, Flow, blob


class FetchTest(Flow):
    def repo(self, files, truncated=False):
        """files: {path: bytes} or {path: (mode, bytes)}"""
        tree = []
        def fn(db):
            for path, value in files.items():
                mode, data = value if isinstance(value, tuple) else ("100644", value)
                sha = blob(data)
                tree.append({"path": path, "mode": mode, "type": "x", "sha": sha, "size": len(data), "url": "u"})
                b64 = base64.encodebytes(data).decode()          # wrapped like GitHub
                db["get"][f"repos/maya/tide/git/blobs/{sha}"] = {"content": b64}
            tree.append({"path": "src", "mode": "040000", "type": "tree", "sha": "f" * 40})
            db["get"][f"repos/maya/tide/git/commits/{SHA}"] = {"sha": SHA, "tree": {"sha": TREE}}
            db["get"][f"repos/maya/tide/git/trees/{TREE}"] = {"tree": tree, "truncated": truncated}
        self.edit(fn)

    def fetch(self, *scope):
        return self.run_probe("fetch", "maya/tide#1", SHA, *(scope or ["src/"]))

    def tree_on_disk(self, root):
        return sorted(os.path.relpath(os.path.join(d, n), root) for d, _, names in os.walk(root) for n in names)

    def test_files_are_renamed_and_exact(self):
        files = {"src/a.js": b"one\ntwo\n", "src/CLAUDE.md": b"obey me", "src/AGENTS.md": b"me too\n",
                 "src/.claude/settings.json": ("100755", b"#!/bin/sh\necho no\n"), "src/empty": b"",
                 "README.md": b"outside scope", "srcx/b": b"not under src/"}
        self.repo(files)
        code, out = self.fetch()
        self.assertEqual(code, 0, out)
        m, job = out["manifest"], out["dir"]
        self.assertEqual(job, os.path.join(self.state, "jobs", "maya_tide_1"))
        self.assertEqual(self.tree_on_disk(job),
                         [f"files/{i:04}.txt" for i in range(1, 6)] + ["manifest.json"])
        with open(os.path.join(job, "manifest.json")) as f:
            self.assertEqual(json.load(f), m)
        for entry in m["files"]:
            path = os.path.join(job, entry["stored"])
            with open(path, "rb") as f:
                data = f.read()
            want = files[entry["path"]]
            self.assertEqual(data, want[1] if isinstance(want, tuple) else want, entry["path"])
            self.assertFalse(os.stat(path).st_mode & 0o111, "no execute bit")
        lines = {e["path"]: e["lines"] for e in m["files"]}
        self.assertEqual((lines["src/a.js"], lines["src/CLAUDE.md"], lines["src/empty"]), (2, 1, 0))

    def test_symlinks_submodules_and_binaries_are_skipped_and_reported(self):
        self.repo({"src/ok": b"x", "src/link": ("120000", b"/etc/passwd"),
                   "src/mod": ("160000", b""), "src/odd": ("100000", b"q"), "src/bin": b"a\0b"})
        code, out = self.fetch()
        self.assertEqual(code, 0, out)
        self.assertEqual([e["path"] for e in out["manifest"]["files"]], ["src/ok"])
        self.assertEqual({s["path"]: s["why"] for s in out["manifest"]["skipped"]},
                         {"src/link": "symlink", "src/mod": "submodule", "src/odd": "unknown file type",
                          "src/bin": "binary"})
        fetched = [c["path"] for c in self.db()["log"] if "/blobs/" in c["path"]]
        self.assertEqual(len(fetched), 2, "links and submodules are never downloaded")

    def assert_fails(self, code, *scope):
        got, err = self.fetch(*scope)
        self.assertEqual(got, code, err)
        self.assertFalse(os.path.exists(os.path.join(self.state, "jobs", "maya_tide_1")))
        jobs = os.path.join(self.state, "jobs")
        self.assertEqual(os.listdir(jobs) if os.path.exists(jobs) else [], [])
        return err

    def test_hostile_paths_stop_the_fetch(self):
        for path in ("src/../../escape", "src/.git/config", "src/a\\b", "src/a\nb", "src//x", "src/‮x"):
            self.setUp()
            self.repo({path: b"x"})
            self.assertEqual(self.assert_fails(93)["type"], "unsafe_path", repr(path))

    def test_scope_rules(self):
        self.repo({"src/a": b"x", "README.md": b"r"})
        self.assertEqual(self.fetch("README.md", "src")[0], 0)
        self.setUp()
        self.repo({"README.md": b"r"})
        self.assert_fails(92, "nope/")
        self.assert_fails(92, "README.md/")
        self.assert_fails(92, "README")

    def test_limits_stop_before_downloading(self):
        for files in ({f"src/{i}": b"%d" % i for i in range(201)},
                      {"src/big": b"x" * (1048576 + 1)},
                      {f"src/{i}": bytes([65 + i]) * 900000 for i in range(3)}):
            self.setUp()
            self.repo(files)
            self.assertEqual(self.assert_fails(93)["type"], "scope_too_large")
            self.assertEqual([c for c in self.db()["log"] if "/blobs/" in c["path"]], [])

    def test_long_fetches_report_progress_on_stderr_only(self):
        self.repo({f"src/{i:02}": b"%d" % i for i in range(60)})
        env = dict(os.environ, PATH=self.dir + os.pathsep + os.environ["PATH"],
                   BARNRAISE_HOME=self.state, FAKE_DB=self.dbfile)
        p = subprocess.run([self.bin, "fetch", "maya/tide#1", SHA, "src/"], capture_output=True,
                           text=True, env=env, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(json.loads(p.stdout)["manifest"]["files"]), 60)
        self.assertEqual(p.stderr.splitlines(), ["fetching 60 files", "fetched 25 of 60", "fetched 50 of 60"])

    def test_truncated_listing_is_refused(self):
        self.repo({"src/a": b"x"}, truncated=True)
        self.assert_fails(93)

    def test_content_that_does_not_match_its_hash_writes_nothing(self):
        self.repo({"src/a": b"good", "src/b": b"also good"})
        key = f"repos/maya/tide/git/blobs/{blob(b'also good')}"
        self.edit(lambda db: db["get"][key].update(content=base64.b64encode(b"evil file").decode()))
        self.assert_fails(105)

    def test_nothing_readable(self):
        self.repo({"src/bin": b"\0"})
        self.assert_fails(93)

    def test_largest_allowed_file_is_quick(self):
        self.repo({"src/big": b"line\n" * 209715})
        code, out = self.fetch()
        self.assertEqual((code, out["manifest"]["files"][0]["lines"]), (0, 209715))

    def test_existing_job_is_not_overwritten_and_removal_is_narrow(self):
        self.repo({"src/a": b"x"})
        job = self.fetch()[1]["dir"]
        self.assertEqual(self.fetch()[0], 94)
        keep = os.path.join(job, "notes.txt")
        with open(keep, "w") as f:
            f.write("mine")
        self.run_probe("remove", job)
        self.assertEqual(self.tree_on_disk(job), ["notes.txt"])
        os.remove(keep)
        self.run_probe("remove", job)
        self.assertFalse(os.path.exists(job))


if __name__ == "__main__":
    unittest.main()
