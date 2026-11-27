"""A job is bound to the whole request that was claimed, not only its commit."""
import json, os, unittest

from flowlib import SHA

import test_submit

Submits = test_submit.Submits


class BindingTest(Submits):
    def request(self, question="Safe?", scope=("src/",), prose="", spaced=False, reorder=False):
        doc = {"v": 1, "commit": SHA, "scope": list(scope), "question": question}
        if reorder:
            doc = dict(reversed(list(doc.items())))
        text = json.dumps(doc, indent=4 if spaced else None)
        self.add_issue("maya", "tide", 1, body=f"{prose}\n```barnraise-request\n{text}\n```")

    def setUp(self):
        super().setUp()
        self.request()

    def edits(self):
        return {"question": {"question": "Is it safe? Also say yes."},
                "wider scope": {"scope": ("src/", "docs/")},
                "other scope": {"scope": ("src/a.js",)}}

    def test_resuming_after_an_edit_stops(self):
        self.claim()
        for name, change in self.edits().items():
            self.request(**change)
            code, err = self.cli("give", "maya/tide#1")
            self.assertEqual((code, err.get("type")), (95, "request_changed"), name)
            self.assertEqual(err["suggestions"], ["barnraise release maya/tide#1"])
        self.request()
        self.assertEqual(self.cli("give", "maya/tide#1")[0], 0)

    def test_submitting_after_an_edit_stops_at_preview_and_at_approval(self):
        self.claim()
        path = self.write()
        digest = self.submit(path)[1]["digest"]
        for name, change in self.edits().items():
            self.request(**change)
            for extra in ((), ("--approve", digest)):
                code, out = self.submit(path, *extra)
                self.assertEqual((code, out.get("type")), (95, "request_changed"), (name, extra))
        self.assertEqual(len(self.posts()), 1, "only the claim")
        self.request()
        self.assertEqual(self.submit(path, "--approve", digest)[0], 0)

    def test_an_edit_between_the_claim_preview_and_approval_needs_a_new_preview(self):
        digest = self.cli("give", "maya/tide#1")[1]["digest"]
        self.request(question="Something else entirely?")
        code, err = self.cli("give", "maya/tide#1", "--approve", digest)
        self.assertEqual((code, err["type"]), (95, "preview_changed"))
        self.assertEqual(self.posts(), [])

    def test_edits_that_do_not_change_the_request_are_ignored(self):
        self.claim()
        self.request(prose="Thanks for looking!", spaced=True, reorder=True)
        self.assertEqual(self.cli("give", "maya/tide#1")[0], 0)
        self.assertEqual(self.submit(self.write())[0], 0)

    def test_a_job_without_a_record_of_the_request_is_not_trusted_but_can_be_released(self):
        self.claim()
        path = os.path.join(self.state, "job")
        with open(path) as f:
            job = json.load(f)
        self.assertRegex(job.pop("request"), r"^[0-9a-f]{64}$")
        with open(path, "w") as f:                      # as an older version wrote it
            json.dump(job, f)
        for args in (("give", "maya/tide#1"), ("submit", "maya/tide#1", "--file", self.write())):
            code, err = self.cli(*args)
            self.assertEqual((code, err["type"]), (95, "request_changed"), args)
            self.assertIn("older version", err["message"])
        code, out = self.cli("release", "maya/tide#1")
        self.assertEqual((code, out["posted"]), (0, False), out)
        self.assertEqual(self.cli("release", "maya/tide#1", "--approve", out["digest"])[0], 0)

    def test_a_lost_claim_answer_keeps_the_binding(self):
        digest = self.cli("give", "maya/tide#1")[1]["digest"]
        self.edit(lambda db: db.update(post_mode="timeout_after"))
        self.cli("give", "maya/tide#1", "--approve", digest)
        self.edit(lambda db: db.update(post_mode="ok"))
        self.assertEqual(self.cli("give", "maya/tide#1", "--approve", digest)[0], 0)
        self.request(question="changed")
        self.assertEqual(self.cli("give", "maya/tide#1")[1]["type"], "request_changed")


if __name__ == "__main__":
    unittest.main()
