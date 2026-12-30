"""Shared setup for the posting and fetch tests."""
import base64, hashlib, json, os, shutil, stat, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHA = "c" * 40
TREE = "d" * 40
SOURCES = ["src/errors.src", "src/proc.src", "src/formats.src", "src/gh.src", "src/state.src",
           "src/trust.src", "src/markdown.src", "src/leaks.src", "src/standing.src", "src/claimstate.src", "src/history.src", "src/post.src", "src/fetch.src", "tests/flow_probe.src"]
_built = {}


def probe_binary():
    if "bin" not in _built:
        tmp = _built["tmp"] = tempfile.TemporaryDirectory()
        mfl = os.path.join(tmp.name, "flow.mfl")
        with open(mfl, "w") as f:
            subprocess.run(["machin", "encode", *SOURCES], cwd=ROOT, stdout=f, check=True)
        _built["bin"] = os.path.join(tmp.name, "flow")
        subprocess.run(["machin", "build", mfl, "--safe", "--cflags", "-I" + os.path.join(ROOT, "src"),
                        "-o", _built["bin"]], cwd=ROOT, check=True, capture_output=True)
    return _built["bin"]


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class Flow(unittest.TestCase):
    def setUp(self):
        self.bin = probe_binary()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.state = os.path.join(self.dir, "state")
        os.makedirs(self.state)
        with open(os.path.join(self.state, "trusted"), "w") as f:
            f.write("maya\n")
        gh = os.path.join(self.dir, "gh")
        shutil.copy(os.path.join(ROOT, "tests", "fake_gh.py"), gh)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IXUSR)
        self.dbfile = os.path.join(self.dir, "db.json")
        self.save({"me": "donor", "log": [], "comments": {}, "get": {}})
        for name in ("tide", "other"):
            self.add_issue("maya", name, 1)

    def db(self):
        with open(self.dbfile) as f:
            return json.load(f)

    def save(self, db):
        with open(self.dbfile, "w") as f:
            json.dump(db, f)

    def edit(self, fn):
        db = self.db()
        fn(db)
        self.save(db)

    def add_issue(self, owner, repo, number, **issue):
        def fn(db):
            db["get"][f"repos/{owner}/{repo}"] = {"private": False, "owner": {"login": owner, "type": "User"}}
            db["get"][f"repos/{owner}/{repo}/issues/{number}"] = {
                "state": "open", "user": {"login": owner}, "labels": [{"name": "barnraise"}], **issue}
        self.edit(fn)

    def run_probe(self, *args):
        env = dict(os.environ, PATH=self.dir + os.pathsep + os.environ["PATH"],
                   BARNRAISE_HOME=self.state, FAKE_DB=self.dbfile, GH_HOST="evil.example")
        p = subprocess.run([self.bin, *args], capture_output=True, text=True, env=env, timeout=60)
        if p.returncode == 0:
            return 0, json.loads(p.stdout) if p.stdout else None
        self.assertEqual(p.stdout, "", p.stderr)
        return p.returncode, json.loads(p.stderr)["error"]

    def posts(self):
        return [c for c in self.db()["log"] if c["method"] == "POST"]
