"""L-system sibling and production order (docs/domain/LSYS_DOMAIN_VOCABULARY.md).

Pins what does and does not depend on listing order when a grammar profile is grown:

* Order is content. Reordering the production list, or the symbols inside one successor, changes the
  profile digest, so the derivation id and every node id change with it.
* The grown tree does not depend on the production list order: keyed by growth path, the same nodes,
  parents, productions, depths, link statuses and unexpanded rewrites come out.
* Breadth-first numbering follows listing order where two productions share a predecessor, and follows
  successor order among siblings. Sibling position is part of the growth path.

Synthetic profiles only. Structure, never process validity or approval of a production.
"""
import copy, json, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))

from app.application.lsys import GrowthCount, grow, load_profile, profile_digest  # noqa: E402

FIX = json.loads((ROOT / 'tests/fixtures/lsys/synthetic_profiles.json').read_text())
PROJECT, NEED = FIX['project_profile'], FIX['need_profile']


def repin(profile):
    p = copy.deepcopy(profile)
    p['source_digest'] = profile_digest(p)
    return p


def count(pid, n, *evidence):
    return GrowthCount(production_id=pid, count=n, evidence_ids=evidence or ('ev-synthetic-1',))


def tree(d):
    """The grown tree keyed by growth path, free of node ids and of breadth-first order."""
    by_id = {n.node_id: n for n in d.nodes}
    return {n.path: (n.symbol, by_id[n.parent_id].path if n.parent_id else None, n.production_id, n.depth, n.link_status)
            for n in d.nodes}


def unexpanded(d):
    by_id = {n.node_id: n for n in d.nodes}
    return sorted((by_id[u.node_id].path, u.production_id, u.reason) for u in d.unexpanded)


def shape(d):
    """The grown tree with sibling position dropped: what was grown from what, by which production."""
    by_id = {n.node_id: n for n in d.nodes}
    return sorted((n.depth, n.symbol, by_id[n.parent_id].symbol if n.parent_id else '', n.production_id or '', n.link_status or '')
                  for n in d.nodes)


class ProductionListOrder(unittest.TestCase):
    """Reordering productions that rewrite different symbols."""

    def setUp(self):
        self.listed = PROJECT
        self.reversed = repin(dict(PROJECT, productions=list(reversed(PROJECT['productions']))))
        self.counts = (count('p1', 2), count('p2', 2))  # p3 has no evidenced count, so Subsystems stay unexpanded
        self.a = grow(load_profile(self.listed), self.counts)
        self.b = grow(load_profile(self.reversed), self.counts)

    def test_listing_order_is_content(self):
        self.assertNotEqual(self.reversed['source_digest'], self.listed['source_digest'])
        self.assertNotEqual(self.a.derivation_id, self.b.derivation_id)
        self.assertFalse({n.node_id for n in self.a.nodes} & {n.node_id for n in self.b.nodes})

    def test_grown_tree_does_not_depend_on_listing_order(self):
        self.assertEqual(len(self.a.nodes), 7)
        self.assertEqual(tree(self.a), tree(self.b))
        self.assertEqual(unexpanded(self.a), unexpanded(self.b))
        self.assertEqual(len(unexpanded(self.a)), 4)

    def test_breadth_first_order_is_unchanged_when_no_predecessor_is_shared(self):
        self.assertEqual([n.path for n in self.a.nodes], [n.path for n in self.b.nodes])


class SharedPredecessorOrder(unittest.TestCase):
    """Two productions rewriting the same symbol: listing order decides numbering, not the tree."""

    def setUp(self):
        pa = {'id': 'pa', 'predecessor': 'Project', 'successor': ['Location']}
        pb = {'id': 'pb', 'predecessor': 'Project', 'successor': ['Document']}
        base = {'profile_version': '0.1.0', 'axiom': 'Project', 'expectations': []}
        self.counts = (count('pa', 1), count('pb', 1))
        self.a = grow(load_profile(repin(dict(base, productions=[pa, pb]))), self.counts)
        self.b = grow(load_profile(repin(dict(base, productions=[pb, pa]))), self.counts)

    def test_grown_tree_is_the_same(self):
        self.assertEqual(tree(self.a), tree(self.b))
        self.assertEqual(sorted(tree(self.a)), ['0', '0.pa.0.0', '0.pb.0.0'])

    def test_numbering_follows_listing_order(self):
        self.assertEqual([n.symbol for n in self.a.nodes], ['Project', 'Location', 'Document'])
        self.assertEqual([n.symbol for n in self.b.nodes], ['Project', 'Document', 'Location'])
        self.assertNotEqual(self.a.derivation_id, self.b.derivation_id)


class SiblingOrder(unittest.TestCase):
    """Reordering the symbols inside one successor."""

    def setUp(self):
        swapped = copy.deepcopy(NEED)
        swapped['productions'][1]['successor'] = ['Scope', 'BOM']
        self.listed, self.swapped = NEED, repin(swapped)
        self.counts = (count('p4', 1), count('p5', 2))
        self.a = grow(load_profile(self.listed), self.counts)
        self.b = grow(load_profile(self.swapped), self.counts)

    def test_sibling_order_is_content(self):
        self.assertNotEqual(self.swapped['source_digest'], self.listed['source_digest'])
        self.assertNotEqual(self.a.derivation_id, self.b.derivation_id)

    def test_same_things_are_grown(self):
        self.assertEqual(shape(self.a), shape(self.b))
        self.assertEqual(len(self.a.nodes), 6)

    def test_position_is_part_of_the_path(self):
        self.assertEqual([(n.symbol, n.path) for n in self.a.nodes[2:]],
                         [('BOM', '0.p4.0.0.p5.0.0'), ('Scope', '0.p4.0.0.p5.0.1'), ('BOM', '0.p4.0.0.p5.1.0'), ('Scope', '0.p4.0.0.p5.1.1')])
        self.assertEqual([(n.symbol, n.path) for n in self.b.nodes[2:]],
                         [('Scope', '0.p4.0.0.p5.0.0'), ('BOM', '0.p4.0.0.p5.0.1'), ('Scope', '0.p4.0.0.p5.1.0'), ('BOM', '0.p4.0.0.p5.1.1')])
        self.assertNotEqual(tree(self.a), tree(self.b))


class EvidenceOrder(unittest.TestCase):
    def test_evidence_listing_order_does_not_change_the_derivation_id_or_nodes(self):
        profile = load_profile(PROJECT)
        a = grow(profile, (count('p1', 2, 'ev-a', 'ev-b'),))
        b = grow(profile, (count('p1', 2, 'ev-b', 'ev-a'),))
        self.assertEqual(a.derivation_id, b.derivation_id)
        self.assertEqual(a.nodes, b.nodes)
        self.assertEqual(a.unexpanded, b.unexpanded)


if __name__ == '__main__':
    unittest.main()
