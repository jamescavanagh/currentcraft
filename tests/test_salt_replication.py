"""Salt and replicate invariance for ingestion and the tensorizer. Synthetic inputs only.

Two pseudonym salts, two independent replicate pipelines each: four runs of the same bytes.

Expected to change with the salt:
    resource pseudonym tokens, and therefore each object's content digest.
Expected NOT to change with the salt:
    object ids (the stable join key), kinds, titles, text, fields, typed relations, raw content hashes,
    which resources share a token, hashed text features, numeric values and masks, edges,
    the frozen projection digest and projected positions.
Expected NOT to change between replicates of one salt:
    anything.

A pass shows these readings do not depend on the salt or on which pipeline instance produced them.
It does not show that they mean anything about a project.
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from app.application.ingest import ConsumerSpec, IngestConfig, JsonMapping, TensorPlan  # noqa: E402
from app.infrastructure.ingest import build_ingest, hash_features, put_raw  # noqa: E402

WHEN = datetime(2026, 11, 12, 8, 0, tzinfo=timezone.utc)
SALT_A = "synthetic-salt-0123456789"
SALT_B = "another-salt-9876543210"
TEXT_DIM = 64
TASKS = JsonMapping(name="tasks", kind="work_item", id_field="id", title_field="name", text_fields=("description",),
                    numeric_fields={"points": "points"}, scalar_fields={"state": "meta.state"},
                    relation_fields={"blocks": "blocks"}, resource_fields={"assignee": "assignee"},
                    occurred_at_field="updated")

EMAIL = b"""From: Alex Example <alex@example.invalid>
To: Sam Sample <sam@example.invalid>, ops@example.invalid
Subject: Rack elevation review
Date: Thu, 12 Nov 2026 08:00:00 +0000
Message-ID: <m2@example.invalid>
In-Reply-To: <m1@example.invalid>
Content-Type: text/plain; charset=utf-8

Please review the rack elevation before the bench test.
"""

# (name, blocks, points, assignee): two people share the five tasks, so token sharing is observable.
ROWS = (("pull wire list rack", ("t2",), 1, "sam@example.invalid"),
        ("bench test rack power", (), None, "alex@example.invalid"),
        ("issue construction release", ("t1",), 3, "sam@example.invalid"),
        ("punch list closeout", (), 2, "alex@example.invalid"),
        ("rack elevation drawing", ("t0", "t9"), None, "sam@example.invalid"))


def run(salt):
    """One independent pipeline: ingest the same bytes, fit a projection, build one tensor batch."""
    pipe = build_ingest(IngestConfig(pseudonym_salt=salt), mappings=(TASKS,), capacity=100, subscriptions=("raw/#",))
    for i, (name, blocks, points, assignee) in enumerate(ROWS):
        body = {"id": f"t{i}", "name": name, "description": "rack wire bench", "blocks": list(blocks),
                "assignee": assignee, "updated": "2026-11-12T08:00:00Z", "meta": {"state": "open"}}
        if points is not None:
            body["points"] = points
        pipe.receive(put_raw(pipe, platform="tracker", fmt="json", source_id=f"t{i}", received_at=WHEN,
                             json_body=body, mapping="tasks"))
    pipe.receive(put_raw(pipe, platform="outlook", fmt="email", source_id="m2", received_at=WHEN, data=EMAIL))
    pipe.ring.register("_peek")
    objs = tuple(e.object for e in pipe.ring.poll("_peek", 100))
    proj = pipe.tensorizer.fit_projection("p", TEXT_DIM, tuple(o for o in objs if o.kind == "work_item"))
    plan = TensorPlan(name="gnn", text_dim=TEXT_DIM, numeric_fields=("points",), relation_types=("blocks",),
                      projection=proj)
    batch = pipe.tensors(ConsumerSpec(name="gnn", plan=plan)).next_batch("gnn")
    arrays = {k: pipe.store.get(getattr(batch, k))
              for k in ("text", "numeric", "numeric_mask", "edge_index", "edge_type", "positions")}
    return {"salt": salt, "objs": objs, "proj": proj, "batch": batch, "arrays": arrays,
            "features": hash_features(objs, TEXT_DIM)}


def stable(o):
    """Everything about an object that must survive a salt change."""
    return (o.object_id, o.kind, o.title, o.text, dict(o.fields), tuple((r.type, r.target_id) for r in o.relations),
            o.provenance.content_sha256, tuple(r.role for r in o.resources))


def tokens(objs):
    return [r.token for o in objs for r in o.resources]


def sharing(objs):
    """Which resource slots share a token, with the token values themselves removed."""
    seen = {}
    return [seen.setdefault(t, len(seen)) for t in tokens(objs)]


class SaltAndReplicate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a1, cls.a2, cls.b1, cls.b2 = run(SALT_A), run(SALT_A), run(SALT_B), run(SALT_B)

    def assertSameArrays(self, x, y):
        for name in x["arrays"]:
            with self.subTest(tensor=name):
                self.assertTrue(np.array_equal(x["arrays"][name], y["arrays"][name]), name)
        self.assertTrue(np.array_equal(x["features"], y["features"]))

    def test_fixture_is_not_trivial(self):
        r = self.a1
        self.assertEqual(len(r["objs"]), 6)
        self.assertGreater(len(set(tokens(r["objs"]))), 1)                # more than one person
        self.assertLess(len(set(tokens(r["objs"]))), len(tokens(r["objs"])))  # and some person repeats
        self.assertGreater(r["arrays"]["edge_index"].shape[1], 0)
        self.assertTrue(r["arrays"]["numeric_mask"].any())
        self.assertFalse(r["arrays"]["numeric_mask"].all())
        self.assertEqual(r["arrays"]["positions"].shape, (6, 3))

    def test_replicates_of_one_salt_are_identical(self):
        for x, y in ((self.a1, self.a2), (self.b1, self.b2)):
            with self.subTest(salt=x["salt"][:9]):
                self.assertEqual([o.digest() for o in x["objs"]], [o.digest() for o in y["objs"]])
                self.assertEqual(tokens(x["objs"]), tokens(y["objs"]))
                self.assertEqual(x["proj"].digest, y["proj"].digest)
                self.assertEqual(x["batch"].object_ids, y["batch"].object_ids)
                self.assertSameArrays(x, y)

    def test_salt_changes_tokens_and_object_digests_only(self):
        a, b = self.a1, self.b1
        ta, tb = tokens(a["objs"]), tokens(b["objs"])
        self.assertEqual(len(ta), len(tb))
        for x, y in zip(ta, tb):
            self.assertNotEqual(x, y)
        self.assertFalse(set(ta) & set(tb))
        for oa, ob in zip(a["objs"], b["objs"]):
            self.assertTrue(oa.resources, oa.object_id)
            self.assertNotEqual(oa.digest(), ob.digest(), oa.object_id)

    def test_join_keys_and_content_survive_a_salt_change(self):
        a, b = self.a1, self.b1
        self.assertEqual([stable(o) for o in a["objs"]], [stable(o) for o in b["objs"]])
        self.assertEqual(sharing(a["objs"]), sharing(b["objs"]))

    def test_tensors_and_projection_survive_a_salt_change(self):
        a, b = self.a1, self.b1
        self.assertEqual(a["batch"].object_ids, b["batch"].object_ids)
        self.assertEqual(a["batch"].content_sha256, b["batch"].content_sha256)
        self.assertEqual(a["batch"].offsets, b["batch"].offsets)
        self.assertEqual(a["proj"].digest, b["proj"].digest)
        self.assertEqual(a["batch"].projection_digest, b["batch"].projection_digest)
        self.assertSameArrays(a, b)

    def test_salt_and_raw_identities_never_reach_an_object(self):
        for r in (self.a1, self.b1):
            for o in r["objs"]:
                dumped = o.model_dump_json()
                for leak in (r["salt"], "alex@", "sam@", "ops@", "Alex Example", "Sam Sample"):
                    self.assertNotIn(leak, dumped, o.object_id)


if __name__ == "__main__":
    unittest.main()
