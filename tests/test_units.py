"""Unit tests for individual pipeline components (fast, in-process)."""

import contextlib
import io
import itertools
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.model import Node                                       # noqa: E402
from core.fragment import FragmentRef                             # noqa: E402
from core.message import Message                                  # noqa: E402
from core.trace import Trace                                      # noqa: E402
from detection.alternatives import (                              # noqa: E402
    factor_operands, refine_alt_structure,
)
from detection.loop import (                                      # noqa: E402
    find_alt_loops, find_pattern_loops, is_bounded_repetition,
    mark_alt_loop,
    process_loops, repeated_patterns, run_lengths, shared_fixed_run,
    smallest_rotation,
    tokenize,
)
from core.fragment import fragmentRegistry                        # noqa: E402
from export.fsm import build_fsm, to_dot                          # noqa: E402
from evaluation.compare import (                                  # noqa: E402
    accepts_sequence, difference, from_fsm, parse_blocs,
)
from reconstruction.matcher import (                              # noqa: E402
    accepts, match_ends, match_node, split_strict,
)


def m(x):
    return Node("message", value=x)


def S(*xs):
    return Node("strict", list(xs))


def A(*xs):
    return Node("alt", list(xs))


def O(x):
    return Node("opt", [x])


def L(x):
    return Node("loop", [x])


class _Msg:
    def __init__(self, identifier):
        self.identifier = identifier
        self.combinedFragment = None


def quiet():
    return contextlib.redirect_stdout(io.StringIO())


def canonical(node):
    """Node with alt operands sorted (alt order does not matter)."""
    if node is None or node.is_message:
        return node
    ops = [canonical(c) for c in node.operands]
    if node.is_alt:
        ops.sort(key=repr)
    return Node(node.operator, ops, node.value)


def language(node, cap=5000):
    """Finite language of a loop-free node, as a set of tuples."""
    if node is None:
        return {()}
    if node.is_message:
        return {(node.value,)}
    if node.is_strict:
        out = {()}
        for c in node.operands:
            out = {a + b for a in out for b in language(c, cap)}
            assert len(out) <= cap
        return out
    if node.is_alt:
        return set().union(*(language(c, cap) for c in node.operands))
    if node.is_opt:
        return {()} | language(node.operand, cap)
    raise ValueError(node.operator)


# ---------------------------------------------------------------
# SD -> FSM (paper Table 11)
# ---------------------------------------------------------------

class FsmExportTests(unittest.TestCase):

    def test_paper_running_example_gives_figure_6(self):
        # Fig. 5: strict(m1, m2, alt(loop(m4), m3), m5, opt(m4))
        sd = S(m(1), m(2), A(L(m(4)), m(3)), m(5), O(m(4)))
        fsm = build_fsm(sd)
        self.assertEqual(len(fsm.states), 7)
        self.assertEqual(len(fsm.transitions), 8)
        self.assertEqual(len(fsm.finals), 2)
        auto = from_fsm(fsm)
        for seq in (["M1", "M2", "M3", "M5"],
                    ["M1", "M2", "M4", "M4", "M4", "M5", "M4"]):
            self.assertTrue(accepts_sequence(auto, seq), seq)
        for seq in (["M1", "M2", "M5"],                 # alt needs a branch
                    ["M1", "M2", "M3", "M4", "M5"]):    # no mixing
            self.assertFalse(accepts_sequence(auto, seq), seq)

    def test_loop_needs_one_iteration(self):
        auto = from_fsm(build_fsm(S(m(1), L(m(2)), m(3))))
        self.assertFalse(accepts_sequence(auto, ["M1", "M3"]))
        self.assertTrue(accepts_sequence(auto, ["M1", "M2", "M3"]))
        self.assertTrue(accepts_sequence(auto, ["M1", "M2", "M2", "M3"]))

    def test_nested_loop_does_not_leak_into_alt(self):
        # back edge of loop(a) must not allow b after a
        auto = from_fsm(build_fsm(A(L(m(1)), m(2))))
        self.assertTrue(accepts_sequence(auto, ["M1", "M1"]))
        self.assertFalse(accepts_sequence(auto, ["M1", "M2"]))

    def test_text_labels_and_dot_output(self):
        fsm = build_fsm(S(m("C0[O1]:C1[O2].M1()"), O(m("x\"y"))))
        dot = to_dot(fsm)
        self.assertIn('label="C0[O1]:C1[O2].M1()"', dot)
        self.assertIn('label="x\\"y"', dot)
        self.assertIn("doublecircle", dot)


# ---------------------------------------------------------------
# Alt / opt factoring (paper Algorithm 3)
# ---------------------------------------------------------------

class FactoringTests(unittest.TestCase):

    def assertExact(self, operands, node):
        self.assertEqual(language(node), {tuple(o) for o in operands})

    def test_optional_suffix_stays_a_suffix(self):
        ops = [[0, 1], [0, 1, 2], [11], [11, 2]]
        node = factor_operands(ops)
        self.assertEqual(canonical(node),
                         canonical(S(A(S(m(0), m(1)), m(11)), O(m(2)))))

    def test_empty_operand_as_product_combination(self):
        ops = [[], [8, 15], [14], [14, 8, 15]]
        node = factor_operands(ops)
        self.assertEqual(node, S(O(m(14)), O(S(m(8), m(15)))))

    def test_shared_message_in_both_choices(self):
        # traces6: opt(alt(1, 5, 2)) . alt(2 3, 6)
        ops = [[1, 2, 3], [1, 6], [2, 2, 3], [2, 3],
               [2, 6], [5, 2, 3], [5, 6], [6]]
        node = factor_operands(ops)
        self.assertExact(ops, node)
        self.assertEqual(canonical(node),
                         canonical(S(O(A(m(1), m(5), m(2))),
                                     A(S(m(2), m(3)), m(6)))))

    def test_dense_product_generalizes(self):
        # traces8: 4 heads x 4 optional middles, one combination unseen
        heads = [1, 10, 14, 2]
        mids = [[], [11, 12], [13], [15]]
        ops = [[h] + mid + [2] for h in heads for mid in mids
               if not (h == 1 and mid == [15])]
        node = factor_operands(ops)
        self.assertTrue(all(accepts(node, o) for o in ops))
        self.assertTrue(accepts(node, [1, 15, 2]))
        self.assertEqual(len(language(node)), 16)

    def test_product_never_separates_a_nested_call(self):
        # d/_85: alt(0 opt(2) | 3) opt(1) 1 opt(9), where 2 is sent by the
        # receiver of 0: 8 of the 10 combinations of {0, 3} x {1, 1 1, 1 9,
        # 2 1, 1 1 9} are seen, but 2 cannot follow 3
        ops = [[0, 1], [0, 1, 1], [0, 1, 9], [0, 2, 1], [3, 1], [3, 1, 1],
               [3, 1, 1, 9], [3, 1, 9]]
        self.assertTrue(accepts(factor_operands(ops), [3, 2, 1]))
        node = factor_operands(ops, lambda x, y: (x, y) == (0, 2))
        self.assertTrue(all(accepts(node, o) for o in ops))
        self.assertFalse(accepts(node, [3, 2, 1]))
        # d/_71: (0 1 opt(2)) twice, then opt(0 1 opt(2)), 2 nested in 1
        # (and 1 in 0): cuts right after the caller are fine
        ops = [[0, 1, 0, 1], [0, 1, 0, 1, 0, 1], [0, 1, 0, 1, 2],
               [0, 1, 0, 1, 2, 0, 1, 2], [0, 1, 2, 0, 1], [0, 1, 2, 0, 1, 0, 1],
               [0, 1, 2, 0, 1, 0, 1, 2], [0, 1, 2, 0, 1, 2],
               [0, 1, 2, 0, 1, 2, 0, 1], [0, 1, 2, 0, 1, 2, 0, 1, 2]]
        nested = {(0, 1), (1, 2)}
        self.assertEqual(factor_operands(ops, lambda x, y: (x, y) in nested),
                         factor_operands(ops))

    def test_sparse_product_does_not_generalize(self):
        ops = [[1, 3], [1, 4], [2, 3]]        # 3 of 4 combinations
        node = factor_operands(ops)
        self.assertExact(ops, node)

    def test_single_operand_with_empty_is_opt(self):
        self.assertEqual(factor_operands([[], [5, 6]]), O(S(m(5), m(6))))
        self.assertIsNone(factor_operands([[], []]))

    def test_never_drops_an_operand(self):
        rng = random.Random(7)
        for _ in range(400):
            ops = [
                [rng.randrange(6) for _ in range(rng.randrange(5))]
                for _ in range(rng.randrange(1, 9))
            ]
            node = factor_operands(ops)
            for op in ops:
                self.assertTrue(accepts(node, op), (ops, node, op))

    def test_refine_alt_structure_covers_operands(self):
        ops = [[3, 4], [], [3, 4, 5], [6]]
        with quiet():
            node = refine_alt_structure(ops, 0)
        self.assertEqual(ops, [[3, 4], [], [3, 4, 5], [6]])  # not mutated
        for op in ops:
            self.assertTrue(accepts(node, op))


# ---------------------------------------------------------------
# Matching
# ---------------------------------------------------------------

class MatcherTests(unittest.TestCase):

    def test_alt_explores_every_branch(self):
        node = A(m(28), S(m(28), m(30), m(31)))
        self.assertEqual(match_ends([28, 30, 31], node, 0), {1, 3})
        trace = [_Msg(x) for x in (28, 30, 31)]
        self.assertEqual(match_node(trace, node, 0).end, 3)

    def test_split_strict_chooses_spans_jointly(self):
        node = S(O(A(m(1), m(2))), A(S(m(2), m(3)), m(6)))
        self.assertEqual(split_strict([2, 3], node, 0), [(0, 0), (0, 2)])
        self.assertEqual(split_strict([2, 6], node, 0), [(0, 1), (1, 2)])
        self.assertIsNone(split_strict([3], node, 0))

    def test_accepts_whole_sequence_only(self):
        node = S(m(1), O(m(2)))
        self.assertTrue(accepts(node, [1]))
        self.assertTrue(accepts(node, [1, 2]))
        self.assertFalse(accepts(node, [1, 2, 2]))
        self.assertTrue(accepts(None, []))


# ---------------------------------------------------------------
# Loops
# ---------------------------------------------------------------

class LoopTests(unittest.TestCase):

    def seg(self, ids):
        return [_Msg(x) for x in ids]

    def test_run_lengths(self):
        self.assertEqual(run_lengths([9, 9, 9, 1, 9, 9], [9]), [3, 2])
        self.assertEqual(run_lengths([1, 2, 1, 2, 3], [1, 2]), [2])

    def test_fixed_repetition_is_not_a_loop(self):
        group = [self.seg([9] * 6 + [0]), self.seg([9] * 7 + [0])]
        self.assertTrue(is_bounded_repetition(group, [9]))

    def test_varying_repetition_is_a_loop(self):
        group = [self.seg([9] * 4), self.seg([9] * 9)]
        self.assertFalse(is_bounded_repetition(group, [9]))

    def test_split_runs_are_a_loop(self):
        group = [self.seg([9] * 4 + [1] + [9] * 4)]
        self.assertFalse(is_bounded_repetition(group, [9]))

    def looped(self, group):
        """Per trace, which messages process_loops put in a loop."""
        with quiet():
            process_loops(group, 0)
        return [[msg.combinedFragment is not None for msg in seg]
                for seg in group]

    def test_short_runs_of_a_loop_are_marked_too(self):
        # inner loop of loop(1 loop(2)): runs of 1-3 iterations as well
        group = [self.seg([1, 2, 1, 2, 2, 2, 2, 1, 2, 2]),
                 self.seg([1, 2, 2, 1, 2])]
        marks = self.looped(group)
        for seg, mk in zip(group, marks):
            self.assertEqual(mk, [msg.identifier == 2 for msg in seg])

    def test_outer_pattern_overlapping_inner_loop_is_left(self):
        group = [self.seg([1, 2] * 5), self.seg([1, 2, 2, 2, 2, 2])]
        marks = self.looped(group)
        self.assertEqual(marks[0], [False, True] * 5)

    def test_mandatory_repetitions_stay_outside_the_loop(self):
        # every trace repeats 9 at least 3 times: 9 9 loop(9)
        group = [self.seg([9] * n) for n in (3, 3, 3, 8, 5, 3)]
        for seg, mk in zip(group, self.looped(group)):
            self.assertEqual(mk, [False, False] + [True] * (len(seg) - 2))

    def test_loop_over_alt(self):
        group = [self.seg([0, 4, 6, 6, 5, 4, 5, 5, 4, 1]),
                 self.seg([0, 5, 5, 6, 4, 4, 6, 1]),
                 self.seg([0, 6, 5, 1])]
        self.assertEqual(find_alt_loops(group), [{(4,), (5,), (6,)}])
        for seg, mk in zip(group, self.looped(group)):
            self.assertEqual(mk, [x in (4, 5, 6) for x in
                                  (msg.identifier for msg in seg)])

    def test_loop_over_alt_with_a_sequence_branch(self):
        # loop(alt(1, 3 4, 2)): 3 is always followed by 4
        group = [self.seg([0, 1, 3, 4, 3, 4, 2, 1, 2, 2, 1, 3, 4]),
                 self.seg([0, 3, 4, 2, 2, 1, 1, 3, 4, 2]),
                 self.seg([0, 2, 3, 4, 1])]
        self.assertEqual(find_alt_loops(group), [{(1,), (2,), (3, 4)}])
        for seg, mk in zip(group, self.looped(group)):
            self.assertEqual(mk, [False] + [True] * (len(seg) - 1))

    def test_rare_unit_need_not_open_a_run(self):
        # 7 belongs to the loop but is too rare to be seen opening a run
        base = [1, 2, 3, 1, 3, 2, 2, 1, 1, 3, 3, 2] * 4
        group = [self.seg([0] + base[:20] + [7, 7, 1] + base[20:] + [6]),
                 self.seg([0, 3] + base[10:] + [2, 7, 3, 7, 2] + base[:10]
                          + [3, 6]),
                 self.seg([0, 2] + base + [1, 6])]
        self.assertEqual(find_alt_loops(group), [{(1,), (2,), (3,), (7,)}])

    @staticmethod
    def all_pairs(units):
        return [x for a in units for b in units for x in (a, b)]

    def test_loop_core_behind_two_reused_calls(self):
        # 8 and 9 are reused around loop(alt(1..5)) and tie them together
        pairs = self.all_pairs([1, 2, 3, 4, 5])
        group = [self.seg([0, 8, 9, 8, 9] + pairs[k:] + pairs[:k] + [9, 8, 6])
                 for k in range(0, 50, 12)]
        self.assertEqual(find_alt_loops(group),
                         [{(1,), (2,), (3,), (4,), (5,)}])

    def test_small_core_after_two_drops_is_not_a_loop(self):
        pairs = self.all_pairs([1, 2, 3, 4])
        group = [self.seg([0, 8, 9, 8, 9] + pairs[k:] + pairs[:k] + [9, 8, 6])
                 for k in range(0, 32, 8)]
        self.assertEqual(find_alt_loops(group), [])

    def test_reused_call_after_the_loop(self):
        # 3 is a choice of loop(alt(1, 2, 3)) and also the call after it,
        # so nearly every run ends with 3; the loop stops before that 3
        pairs = self.all_pairs([1, 2, 3])
        group = [self.seg([0] + pairs[k:] + pairs[:k] + [3, 6])
                 for k in range(12)]
        self.assertEqual(find_alt_loops(group), [{(1,), (2,), (3,)}])
        mark_alt_loop(group, {(1,), (2,), (3,)}, 0)
        for seg in group:
            marked = [m.combinedFragment is not None for m in seg]
            self.assertEqual(marked, [False] + [True] * 18 + [False, False])

    def test_nested_call_after_its_caller(self):
        # loop(alt(1, 1 7, 2, 3)): 7 only ever follows 1, so 1 7 is a unit
        units = self.all_pairs([(1,), (1, 7), (2,), (3,)])
        objects = {0: 'F', 1: 'B', 2: 'D', 3: 'E', 6: 'G'}
        group = [self.seg([0] + [x for u in units[k:] + units[:k] for x in u]
                          + [6])
                 for k in range(0, len(units), 3)]
        for seg in group:
            for m in seg:          # 7 is sent by B, the receiver of 1
                m.senderObject = 'B' if m.identifier == 7 else 'A'
                m.receiverObject = 'C' if m.identifier == 7 else \
                    objects[m.identifier]
        self.assertEqual(find_alt_loops(group),
                         [{(1,), (1, 7), (2,), (3,)}])

    def test_fixed_sequence_of_choices_is_not_a_loop(self):
        # G/_63: 2 B (X|13) Y B Z (B|10 9) 9, B = 2 3 4 5 (nested calls),
        # X, Y, Z free in {6, 7, 8}. Nearly every pair of {6, 7, 8, B}
        # occurs, but B never follows B although it is a third of the runs
        objects = {2: ('A', 'B'), 3: ('B', 'C'), 4: ('C', 'D'), 5: ('D', 'E')}
        block = [2, 3, 4, 5]
        group = []
        for x, y, z, last in itertools.product([6, 7, 8, 13], [6, 7, 8],
                                               [6, 7, 8], [block, [10, 9]]):
            seg = self.seg([2] + block + [x, y] + block + [z] + last + [9])
            for m in seg:
                m.senderObject, m.receiverObject = objects.get(
                    m.identifier, ('A', 'X%d' % m.identifier))
            group.append(seg)
        self.assertEqual(find_alt_loops(group), [])

    def test_collapsed_loop_never_follows_itself(self):
        from detection.loop import independent_choices

        # 1, 2 and 3 are loops collapsed at the level below: each holds
        # its whole run, so no self pair, yet they form loop(alt(1, 2, 3))
        units = [1, 2, 3, 1, 3, 2] * 10
        run = [((u,), k, k + 1) for k, u in enumerate(units)]
        comp = {(1,), (2,), (3,)}
        self.assertFalse(independent_choices(comp, [run]))
        self.assertTrue(independent_choices(comp, [run], loops={1, 2, 3}))

    def test_nested_loop_is_not_loop_over_alt(self):
        # loop(8 loop(9)): every pair occurs, but runs always start with 8
        group = [self.seg([8, 9, 9, 8, 8, 9]), self.seg([8, 8, 9, 8])]
        self.assertEqual(find_alt_loops(group), [])

    def test_fixed_body_is_not_loop_over_alt(self):
        group = [self.seg([1, 2] * 4), self.seg([2, 1] * 3)]
        self.assertEqual(find_alt_loops(group), [])

    def test_rare_minimum_is_chance(self):
        # minimum 3 reached by one trace out of six: plain loop(9)
        group = [self.seg([9] * n) for n in (3, 4, 6, 8, 5, 7)]
        for mk in self.looped(group):
            self.assertTrue(all(mk))


class PatternLoopTests(unittest.TestCase):
    """Loops inferred from repeated patterns (detection/loop.py:
    find_pattern_loops)."""

    def seg(self, ids):
        return [_Msg(x) for x in ids]

    def found(self, group):
        """Messages put in a loop, per-trace masks, and the loop node."""
        with quiet():
            taken = find_pattern_loops(group, 0)
        refs = {m.combinedFragment for s in group for m in s
                if m.combinedFragment is not None}
        node = (fragmentRegistry.get_structure(refs.pop().id)
                if len(refs) == 1 else None)
        masks = [[m.combinedFragment is not None for m in s] for s in group]
        return taken, masks, node

    def test_repeated_patterns(self):
        self.assertEqual(repeated_patterns([1, 1, 2, 3, 2, 3, 4]),
                         {(1,), (2, 3)})
        self.assertEqual(smallest_rotation((3, 1, 2)), (1, 2, 3))

    def test_loop_over_alt(self):
        group = [self.seg([0, 1, 1, 2, 2, 1, 2, 1, 2, 6]),
                 self.seg([0, 2, 2, 1, 1, 2, 1, 6]),
                 self.seg([0, 1, 2, 1, 2, 2, 1, 1, 6])]
        taken, masks, node = self.found(group)
        self.assertEqual(taken, {1, 2})
        self.assertEqual(node, Node("loop", operands=[Node("alt", operands=[
            Node("message", value=1), Node("message", value=2)])]))
        for mask in masks:
            self.assertEqual(mask, [False] + [True] * (len(mask) - 2)
                             + [False])

    def test_loop_over_columns(self):
        # loop(3 alt(4, 5) 8): no fixed body repeats 4 times
        group = [self.seg([0, 3, 4, 8, 3, 4, 8, 3, 5, 8, 3, 5, 8, 6]),
                 self.seg([0, 3, 5, 8, 3, 5, 8, 3, 4, 8, 3, 4, 8, 3, 4, 8,
                           6]),
                 self.seg([0, 3, 4, 8, 3, 5, 8, 6])]
        taken, masks, node = self.found(group)
        self.assertEqual(taken, {3, 4, 5, 8})
        self.assertEqual(node, Node("loop", operands=[Node("strict", operands=[
            Node("message", value=3),
            Node("alt", operands=[Node("message", value=4),
                                  Node("message", value=5)]),
            Node("message", value=8)])]))
        self.assertEqual(masks[2], [False] + [True] * 6 + [False])

    def test_loop_over_anchor_and_tails(self):
        # loop(0 alt(1, 2 1)): bodies of different lengths
        group = [self.seg([9, 0, 1, 0, 1, 0, 2, 1, 0, 2, 1, 6]),
                 self.seg([9, 0, 2, 1, 0, 2, 1, 0, 1, 0, 1, 0, 1, 6]),
                 self.seg([9, 0, 1, 6])]
        taken, masks, node = self.found(group)
        self.assertEqual(taken, {0, 1, 2})
        self.assertEqual(node, Node("loop", operands=[Node("strict", operands=[
            Node("message", value=0),
            Node("alt", operands=[
                Node("message", value=1),
                Node("strict", operands=[Node("message", value=2),
                                         Node("message", value=1)])])])]))
        # a single iteration in the loop's context is marked too
        self.assertEqual(masks[2], [False, True, True, False])

    def test_fewer_than_four_iterations_is_not_a_loop(self):
        group = [self.seg([0, 3, 4, 3, 4, 3, 5, 6]),
                 self.seg([0, 3, 5, 3, 5, 3, 4, 6])]
        self.assertEqual(self.found(group)[0], set())

    def test_block_reused_a_fixed_number_of_times_is_not_a_loop(self):
        group = [self.seg([0, 3, 4, 3, 4, 3, 5, 3, 5, 6]),
                 self.seg([0, 3, 5, 3, 5, 3, 4, 3, 4, 6])]
        self.assertEqual(self.found(group)[0], set())

    def test_run_every_trace_starts_alike_is_fixed(self):
        tokens = [tokenize(ids, {}) for ids in (
            [0, 1, 1, 2, 2, 1, 6], [0, 1, 1, 2, 2, 2, 1, 6],
            [0, 1, 1, 2, 2, 1, 2, 2, 6])]
        self.assertTrue(shared_fixed_run(tokens, {(1,), (2,)}))
        tokens[2] = tokenize([0, 2, 1, 1, 2, 2, 6], {})
        self.assertFalse(shared_fixed_run(tokens, {(1,), (2,)}))


# ---------------------------------------------------------------
# Reference models and comparison
# ---------------------------------------------------------------

BLOCS = """
C0[O1]
C1[O2]

BlocList id=1
\tCall id=2 call=C0[O1]:C1[O2].M1()
\t\tCall id=3 call=C1[O2]:C0[O1].M2()
\t\tClosing Call id=3
\tClosing Call id=2
\tAlt id=4
\tCond 1 p=0.5:
\t\tCall id=5 call=C0[O1]:C1[O2].M3()
\t\tClosing Call id=5
\tElse p=0.5:
\t\tOpt id=6 p=0.3
\t\t\tCall id=7 ref=5 call=C0[O1]:C1[O2].M4()
\t\t\tClosing Call id=7 ref=5
\t\tEnd Opt
\tEnd Alt
End BlocList
"""


class ReferenceTests(unittest.TestCase):

    def test_parse_blocs(self):
        a = "C0[O1]:C1[O2].M1()"
        b = "C1[O2]:C0[O1].M2()"
        c = "C0[O1]:C1[O2].M3()"
        d = "C0[O1]:C1[O2].M4()"
        tree = parse_blocs(BLOCS)
        self.assertEqual(
            language(tree),
            {(a, b, c), (a, b, d), (a, b)},
        )

    def test_loop_means_zero_or_more(self):
        tree = parse_blocs("\n".join([
            "BlocList id=1",
            "Call id=2 call=A", "Closing Call id=2",
            "Loop id=3",
            "Call id=4 call=B", "Closing Call id=4",
            "End Loop",
            "End BlocList",
        ]))
        auto = from_fsm(build_fsm(tree))
        for word in (["A"], ["A", "B"], ["A", "B", "B"]):
            self.assertTrue(accepts_sequence(auto, word), word)

    def test_parse_errors(self):
        with self.assertRaises(ValueError):
            parse_blocs("BlocList id=1\nAlt id=2\nEnd Alt\nEnd BlocList")
        with self.assertRaises(ValueError):
            parse_blocs("BlocList id=1\nCall id=2 call=X\n")

    def test_difference(self):
        ref = from_fsm(build_fsm(S(m("a"), O(m("b")))))
        same = from_fsm(build_fsm(A(m("a"), S(m("a"), m("b")))))
        more = from_fsm(build_fsm(S(m("a"), O(L(m("b"))))))
        self.assertIsNone(difference(ref, same))
        self.assertEqual(difference(ref, more), (["a", "b", "b"], False))


# ---------------------------------------------------------------
# Abstraction bookkeeping
# ---------------------------------------------------------------

class AbstractionTests(unittest.TestCase):

    def test_pass_through_message_refers_to_lower_level_id(self):
        from core.combinedMessage import CombinedMessage
        from reconstruction.abstract import extract_fragment

        cm = CombinedMessage(0, m(8), 0)       # level-0 wrapper of message 8
        self.assertNotEqual(cm.identifier, 8)
        self.assertEqual(extract_fragment(cm), m(cm.identifier))

    def test_last_permanent_block_shortened_for_other_traces(self):
        import Normalization.normalize as normalize
        from detection.permanent import (
            assign_permanent_CF, assign_permanent_order, detect_permanents,
        )

        def trace(methods):
            return Trace([Message("C0", "O1", "C1", "O2", x)
                          for x in methods])

        traces = normalize.normalize_traces([
            trace(["M1", "M2", "M3"]),          # trace 0 ends in a block
            trace(["M1", "M2", "M9", "M3"]),    # the block is split here
        ])
        with quiet():
            ordered = detect_permanents(traces)
            assign_permanent_order(traces, ordered, 0)
            assign_permanent_CF(traces, 0)

        for tr in traces:
            for msg in tr:
                if msg.permanentOrder is not None:
                    self.assertIsInstance(msg.combinedFragment, FragmentRef)

    def permanent_traces(self, *method_lists):
        import Normalization.normalize as normalize
        from detection.permanent import (
            assign_permanent_CF, assign_permanent_order, detect_permanents,
        )
        traces = normalize.normalize_traces([
            Trace([Message("C0", "O1", "C1", "O2", x) for x in methods])
            for methods in method_lists
        ])
        with quiet():
            ordered = detect_permanents(traces)
            assign_permanent_order(traces, ordered, 0)
            assign_permanent_CF(traces, 0)
        return traces

    def test_adjacent_equal_permanent_blocks_stay_apart(self):
        from detection.permanent import build_groups
        from reconstruction.abstract import lift_to_combined_traces

        # M1 twice in both traces: two blocks, adjacent only in trace 0
        traces = self.permanent_traces(["M1", "M1"], ["M1", "M2", "M1"])
        groups = build_groups(traces, 2)
        self.assertEqual(len(groups), 5)            # F P F P F
        combined = lift_to_combined_traces(traces, 0)
        self.assertEqual([len(tr) for tr in combined], [2, 3])

    def test_no_permanent_messages(self):
        from detection.permanent import detectPerm
        traces = self.permanent_traces(["M1"], ["M1", "M1"])
        with quiet():
            ordered, found = detectPerm(traces, [], 0)
        self.assertEqual((ordered, found), ([], []))


class RecurringBlockTests(unittest.TestCase):

    def test_block_reused_with_a_choice_inside(self):
        from itertools import count
        from detection.blocks import find_recurring_block

        # 1 2 (3|4) 5 6 7, used twice per trace between unrelated calls
        segs = [[_Msg(x) for x in tr] for tr in (
            [9, 1, 2, 3, 5, 6, 7, 8, 1, 2, 4, 5, 6, 7],
            [1, 2, 4, 5, 6, 7, 9, 1, 2, 3, 5, 6, 7, 8],
        )]
        self.assertTrue(find_recurring_block(segs, count()))

        expected = S(m(1), m(2), A(m(3), m(4)), m(5), m(6), m(7))
        blocks = set()
        for seg, marked in zip(segs, ([1, 6, 8, 13], [0, 5, 7, 12])):
            first, last, first2, last2 = marked
            for i, msg in enumerate(seg):
                inside = first <= i <= last or first2 <= i <= last2
                cf = getattr(msg, "combinedFragment", None)
                self.assertEqual(cf is not None, inside, (seg, i))
                if inside:
                    self.assertEqual(
                        fragmentRegistry.get_structure(cf.id), expected)
                    blocks.add(msg.permanentBlock)
        self.assertEqual(len(blocks), 4)    # one id per occurrence

    def test_fixed_repetition_is_not_a_block(self):
        from itertools import count
        from detection.blocks import find_recurring_block

        segs = [[_Msg(x) for x in tr] for tr in (
            [9, 1, 2, 3, 8, 1, 2, 3],
            [1, 2, 3, 9, 1, 2, 3, 8],
        )]
        self.assertFalse(find_recurring_block(segs, count()))

    def test_identical_traces_are_not_reuse(self):
        from itertools import count
        from detection.blocks import find_recurring_block

        # one occurrence per trace, each trace seen twice (d/_67)
        segs = [[_Msg(x) for x in tr] for tr in (
            [9, 1, 2, 3, 5, 6, 7], [8, 1, 2, 4, 5, 6, 7],
        ) * 2]
        self.assertFalse(find_recurring_block(segs, count()))

    def test_shift_is_not_a_choice(self):
        from detection.blocks import extend

        # 1 2 3 then 3 or 4: one occurrence repeats 3 once more (d/_35),
        # so the column after the fixed 3 is a shift, not alt(3, 4)
        seqs = [[1, 2, 3, 3, 4, 5], [1, 2, 3, 4, 4, 5]] * 2
        occ = [(t, 0) for t in range(4)]
        self.assertEqual(extend(seqs, occ, 1, 3), [])
        seqs = [[1, 2, 3, 7, 4, 5], [1, 2, 3, 8, 4, 5]] * 2
        self.assertEqual(extend(seqs, occ, 1, 3), [{7, 8}, {4}, {5}])
        # 3, then 4 4 or 5 4 4: the 5 is one message more (c/_69)
        seqs = [[1, 2, 3, 4, 4, 6], [1, 2, 3, 5, 4, 4]] * 2
        self.assertEqual(extend(seqs, occ, 1, 3), [])
        # 3, then 4 4 or 5 4 and something else: still one message more,
        # whatever follows (d/_94: X (X|M7) Y)
        seqs = [[1, 2, 3, 4, 4, 6], [1, 2, 3, 5, 4, 8]] * 2
        self.assertEqual(extend(seqs, occ, 1, 3), [])
        # 3, then 4, 5 or 7, then 4: a choice that includes 4 (i/_99)
        seqs = [[1, 2, 3, 4, 4, 6], [1, 2, 3, 5, 4, 6], [1, 2, 3, 7, 4, 6],
                [1, 2, 3, 4, 4, 6]]
        self.assertEqual(extend(seqs, occ, 1, 3), [{4, 5, 7}, {4}, {6}])



if __name__ == "__main__":
    unittest.main()
