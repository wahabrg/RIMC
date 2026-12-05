# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

This is the Python implementation of **RIMC** (Reverse Engineering of Behavioral Models), from the manuscript *"A Structure-Preserving Multi-Trace Fusion Approach for UML Sequence Diagram Reverse Engineering"* (Rouagat, Ziadi, Chaoui). Thesis chapters are in `thesis/`.

**Goal:** take several execution traces of the same program and fuse them into one *structured* UML sequence diagram. Nested combined fragments (`strict`, `loop`, `alt`, `opt`) must be preserved, not flattened. The paper's benchmark is state-merging methods such as k-tail and Temporal k-tail. Its claim is higher precision, because RIMC only generalizes from structure the traces show, and fewer states, which means more readable models. Constraints the paper states:
- Only synchronous method calls.
- No source code or static analysis is used.
- Traces are assumed to come from a well-structured SD with properly nested fragments whose boundaries align across traces.

Pure Python 3 standard library: no requirements file, no build step, no linter config.

## Paper concepts → code

| Paper | Code |
|---|---|
| Normal-message (8-tuple: Order, Identifier, sender, method, receiver, operand, combinedFragment, permanentOrder) | `core/normalMessage.py:NormalMessage` |
| Combined-message (level ≥ 1: Order, Identifier, fragment, operand, combinedFragment, permanentOrder) | `core/combinedMessage.py:CombinedMessage` |
| Algorithm 1, permanent fragment detection (present in all traces, same occurrence count, consistent relative order → `GSD`; the rest → `opt`) | `detection/permanent.py` (`detect_permanents`, `assign_permanent_order`, `assign_permanent_CF`) |
| Fragment groups SF1…SFn (aligned segments between permanents, one per trace, empty if absent) | `detection/permanent.py:build_groups` / `split_with_labels` / `align_trace` |
| Algorithm 2, loop detection (repeated contiguous subsequence, propagated across similar fragments) | `detection/loop.py` |
| Algorithm 3, alt/opt detection (remove duplicate operands, filter optional prefix/suffix subsequences, factor left/right stems recursively) | `detection/alternatives.py:refine_alt_structure` |
| Hierarchical abstraction (collapse each level's fragments into combined-traces, then repeat) | `reconstruction/abstract.py:lift_to_combined_traces`, recursion in `build_sd` |
| Algorithm 4, trace merging | replaced by `detection/permanent.py:assemble_final_structure` (slot by slot: permanent blocks as-is, alt/opt factoring of each gap). The paper's position-by-position merge was dropped: it duplicated and misordered elements when several optional parts were absent |
| Algorithm 5, model extraction (expand fragments top-down through the levels) | `render/resolver.py:Resolver.expand` |
| Table 11, SD → FSM | `export/fsm.py` |

Where the code differs from the paper (check before "fixing" either one):
- **Loop body length:** `detection/loop.py:find_minimal_repeat` uses the paper's τ = 4 (`count >= 4`) but also caps loop bodies at `max_window=6` messages, which the paper does not mention.
- **Loops over a choice** (not in the paper, which only finds fixed repeated bodies): `detection/loop.py:find_alt_loops` runs first. A set S of 2 or more messages becomes `loop(alt(S))` when:
  - S is strongly connected in the graph of consecutive pairs;
  - at least `MIN_ALT_LOOP_DENSITY` (0.8) of the S×S pairs are observed, self pairs included;
  - some trace has a run of 4 or more messages from S;
  - no pair of S that never occurs consecutively inside the runs was expected `MAX_MISSING_EXPECTED` (5) or more times from the units' frequencies (`independent_choices`): a loop chooses each iteration independently, while units at fixed positions leave frequent pairs unseen. G/_63 (a fixed sequence of choices read as a loop) went from 0% to 100% precision. The self pair of a loop collapsed at the level below (`collapsed_loops`) is not counted: it holds its whole run, so it never follows itself (j/_73);
  - every message of S opens some run and closes some run. This rejects `loop(a b)` and `loop(a loop(b))`. A unit that never opens (or closes) a run is excused when it is too rare for that to mean anything: expected at fewer than one run end, and under half the average share of a unit of S (`explained_ends`).

  Three refinements:
  - Messages that always occur together (x always followed by y, y always preceded by x) are first merged into one unit (`chain_units`), so `loop(alt(a, b c))` is found. Here (not in pattern loops), y always preceded by x is enough when y is a call nested in x, i.e. sent by x's receiver (`nested_calls`). x may then also occur alone, giving `loop(alt(a, a b, ...))`. Without the nesting check, a choice that only ever follows one block was joined to it (G/_4 lost its precision).
  - A set that fails these tests has its least connected member dropped, repeatedly (`loop_cores`), for calls reused around the loop that tie it to its surroundings. After one drop the usual tests apply. After two or more, the set needs at least `PEELED_SIZE` (5) units and every pair observed (`PEELED_DENSITY` = 1.0). With the usual tests category i precision fell from 96.6% to 91.6%, with size 3 to 95.0%.
  - A choice of the loop that is also the call right after it closes nearly every run, which hides the loop's own ends (k/_32: 3,384 states). When one unit closes more than half of at least `MIN_TRIM_RUNS` (10) runs, the ends test is repeated without it (`reused_after`, `ends_explained`). That unit must still occur inside the trimmed runs, and some trimmed run must still be 4 or more long. `mark_alt_loop` then leaves it out of the loop, and does not mark a run made of that call alone (the loop skipped). Only the closing side is trimmed: a unit opening nearly every run is the caller in `loop(a loop(b))`. Effect: k 63.3 to 45.5 average states, precision 92.0% to 92.6%; other categories within 0.1 points.
- **Loops inferred from repeated patterns** (not in the paper): `detection/loop.py:find_pattern_loops` runs after `find_alt_loops`. A loop over a choice rarely repeats one body 4 times, but its runs contain short exact repeats, and different traces repeat different patterns over the same messages. Bodies repeated at least twice (up to 6 units, rotations treated as one) are grouped by shared units. A group of 2 or more patterns is read as one of three shapes:
  - `loop(alt(units))`, with the `find_alt_loops` tests;
  - `loop(strict(alt(column), ...))`: same-length patterns, rotated so no unit sits at two positions, with an anchor position;
  - `loop(strict(anchor, alt(tails)))`: one anchor, tails of different lengths.

  A call reused next to the loop doesn't repeat, so it never enters a pattern. Guards against false loops (each from a case in categories i or d): some run of at least 4 units or iterations; not exactly one run per trace with counts within `MAX_COUNT_SPREAD`; for the alt shape, not when every trace's long run starts (or ends) with the same 4 units (`shared_fixed_run`). Effect on k: 135 to 63 average states, precision 94.0% to 92.0%; i precision 96.6% to 95.9%.
- **Loop propagation and nesting:** once a pattern is accepted, every run of it (even 1 iteration) that sits in the context of a detected run (same message just before or after, `mark_runs_in_context`) is marked in every trace of the group. Short runs elsewhere are the call reused in another place. Candidates are taken shortest first; one sharing a message with an accepted pattern is dropped, so in `loop(a loop(b))` the inner loop is found first and the outer one at the next level.
- **Mandatory repetitions** (not in the paper): if every trace has one run of the pattern and at least `MIN_SUPPORT` (0.25) of them show the minimum count m ≥ 2, the first m−1 repetitions stay plain messages: `x x loop*(x)` → `x loop(x)`, not `loop(x)` (`detection/loop.py:mark_loop_with_minimum`).
- **Fixed repetitions are not loops** (not in the paper): in `detection/loop.py:process_loops`, a candidate pattern that occurs as exactly one run in every trace of the segment group, with run counts differing by at most `MAX_COUNT_SPREAD` (1), is left unmarked. Permanent/alt/opt detection then keeps the exact count (traces13: 6 or 7 calls → 6 calls + `opt(call)` instead of `loop(call)`). Set `MAX_COUNT_SPREAD = -1` to get the paper's behaviour.
- **Recurring blocks** (not in the paper): `detection/blocks.py:find_recurring_block` runs when no loop was found, before alt/opt. A block of calls reused in several places (category i) has no fixed count, so permanent detection can't anchor it, and its copies vary inside. An exact `K`-gram (3) occurring at least `MIN_OCC` (4) times is extended column by column both ways (occurrences counted over distinct traces: identical traces repeat the same occurrence, which is not reuse; d/_67 and d/_75 had 3 or 4 distinct traces and a false block, precision about 50%); a column with one message is fixed, one with several is a choice. Extension stops after `MAX_VAR_RUN` (2) choice columns in a row, or at a shift: some occurrences have one message more there, so the choice column holds the message of the fixed column next to it. On the seed side that alone stops the block (d/_35, where the false block led to a false loop and 2% precision). On the outer side the column must hold exactly that message and one other (c/_69: `7 (7|17) 8`; d/_94: `X (X|M7) Y`, an optional M7, 67% to 100% precision); a column with two messages besides it is a choice that includes it (i/_99: `4 (5|6|17) 6`, 169 states rather than 304). Checking one more message further out failed on d/_94, where that context varies; the block ends on fixed columns. It is rejected if it has no choice column, occurrences overlap, or the choice columns show under `MIN_DENSITY` (0.8) of their combinations. The block covering the most messages is marked as GSD `strict(column, ...)` (alt for choice columns), each occurrence with its own `permanentBlock`. Effect: i/_94 Uniform 1,863 to 368 states, i/_25 Uniform 215 to 103 states (both precision 100%).
- **Evaluation:** the paper scores the Dot FSM with precision, recall, F1 and state count on the CARE platform. That evaluation is not part of this repo.
- **Paper example datasets:** the real systems are ATM and CVS. The synthetic traces come from CARE configurations A–H, generated with the Uniform, State-Vector, biased and unbiased strategies. `dataset/program/StateVector_traces_*` and `Uniform_traces` appear to be such sets.

## Running

```
python main.py
```

Each run writes `diagram.puml` (PlantUML) and `diagram.dot` (FSM) to the repo root.

To check a result against the generator's reference model (exact language equality; on a mismatch it prints a shortest sequence only one side accepts):

```
python main.py dataset/traces8
python -m evaluation.compare dataset/blocs_sd_model8.txt diagram.dot
```

In blocs reference models, `Loop` means zero or more iterations, so `parse_blocs` reads it as `opt(loop(...))` (RIMC's `loop` is one or more). The CARE Biased, Unbiased and StateVector traces do skip loops; Uniform traces never do.

Reference models: `dataset/blocs_sd_model{8,10,12,13}.txt` belong to `dataset/traces{8,10,12,13}`, and `dataset/program/blocs_sd_model.txt` to `program/Uniform_traces` and `program/StateVector_*`. `dataset/traces0` is a copy of `program/Uniform_traces`. `evaluation/compare.py:parse_blocs` reads the `BlocList`/`Call`/`Alt`/`Opt`/`Loop` format into a `Node` tree.

Run it from the repo root: imports are package-relative to the root (`from core.model import Node`) and the input folder is the relative path `dataset/traces`. To use another dataset, pass its folder: `python main.py dataset/traces8` (other folders: `dataset/traces0`…`traces16`, `dataset/program/...`).

Things to know before running:
- `main.py` calls `os.system('cls')` at import time.
- Output is very verbose debug `print`s, then the PlantUML text.

## Tests

```
python -m unittest                              # everything, about 2 s
RIMC_SKIP_DATASETS=1 python -m unittest         # unit tests only
python -m unittest tests.test_units.FactoringTests.test_dense_product_generalizes   # one test
```

- `tests/test_units.py`: in-process tests of the FSM export (paper Fig. 5 → Fig. 6), alt/opt factoring (includes a randomized "never drops an operand" check), the matcher, loop rules, the blocs parser and comparison, and the abstraction bookkeeping.
- `tests/test_datasets.py`: runs every folder in `tests/datasets.json` through the whole pipeline. Each folder runs in its own subprocess (`tests/dataset_check.py`) because of the module-level globals, in a temp directory, in parallel. A dataset fails if the pipeline errors, the FSM rejects an input trace, an abstraction level no longer reproduces the traces, the result differs from the reference model, or the FSM has more states than `max_states`. Lower `max_states` when a change shrinks a model; raising it means accepting a regression.
- `python tests/dataset_check.py <folder> [reference]` prints that JSON report for a single folder.

## CARE benchmark

The full evaluation sets live outside the repo, in `C:/Users/Public/Documents/AISDRE_care`: one folder per category (`evalaa`, `evalb`, `evalc`, `evald`, `evale`, `evalf`, `evalG`, `evalhh`, `evalii`, `evalj`, `evalkk`; each has a `config.txt` with the generator settings). Each holds programs `_1`…`_100`, each with `blocs_sd_model.txt` and 7 trace folders (Biased, Unbiased, Uniform, StateVector prandom 0/0.2/0.5/1).

```
python -m evaluation.benchmark C:/Users/Public/Documents/AISDRE_care/evalc [--programs N | --sample N [--seed S]] [--strategies a,b] [--out results.jsonl]
```

`--sample 10` scores 10 programs drawn with a fixed seed, the same ones on every run; use it while a change is in progress, and run all programs once it has stabilized.

Each run gets its own process. It reports: the model accepts its own traces, the reference accepts them, language equality, precision and recall (500 seeded random walks each way), F1 and state counts, per strategy. A category takes about 1.5 minutes.

## Trace input format

One message per line in `.txt` files: `C<class>[O<obj>]:C<class>[O<obj>].<method>()`, for example `C0[O1]:C4[O10].M1()`. Parsed by the regex in `main.py:parse_line`. Only `.txt` files in the folder are loaded. The `.trace` files next to them are ignored.

## Pipeline (spread over several modules)

1. **Parse** (`main.py`): lines → `core.message.Message` → `core.trace.Trace`.
2. **Normalize** (`Normalization/normalize.py`): each message becomes a `NormalMessage` with sender/receiver `C+O` strings. Each distinct `(sender, method, receiver)` gets one integer `identifier` across all traces. From here on, the algorithms work on these identifiers. `messageRepository` maps identifier → message so the renderer can recover the labels.
3. **Iterative abstraction** (`detection/permanent.py:build_sd`, recursive by level):
   - `detectPerm`: finds *permanent* messages (present in every trace, same count, in a consistent order via LCS), matches them as the leftmost subsequence of each trace (`permanentOrder`). When no message has the same count in every trace (calls reused by optional parts, category i), it falls back to `forced_occurrences` (not in the paper): the elements of a longest common subsequence of all traces whose leftmost and rightmost matches agree in every trace, assigned by position (`assign_permanent_positions`). It then groups the permanents into GSD blocks: consecutive permanents adjacent in every trace. Each block gets a unique `permanentBlock` id, so two equal blocks (the same reused call) that happen to be adjacent in one trace are not merged by `split_with_labels` or `lift_to_combined_traces`. It then recurses into the gaps between permanents.
   - `handle_non_permanent_level`: splits the traces into aligned segment groups between permanents (`build_groups`), runs loop detection (`detection/loop.py:process_loops`), then recurring blocks (`detection/blocks.py`) if no loop was found, and runs alt/opt detection (`detection/alternatives.py:refine_alt_structure`, then `reconstruction/abstract.py:assign_structure`) only if neither was found.
   - `reconstruction/abstract.py:lift_to_combined_traces` collapses the detected fragments into `CombinedMessage`s, giving a shorter trace set for the next level. Every level is appended to the module-global `globaltraceslevels`.
   - The recursion continues while the total trace length shrinks. When it stops shrinking, `assemble_final_structure` builds the root `strict` `Node` from the aligned slots.
4. **Resolve** (`render/resolver.py:Resolver`): expands the root, from the top level down through `globaltraceslevels`, back into a tree of concrete messages.
5. **Simplify** (`detection/alternatives.py:normalize_node`): flattens nested `strict` nodes and removes empty or single-child wrappers.
6. **Render** (`render/plantuml.py:PlantUMLRenderer`): writes `alt`/`loop`/`opt` blocks and `A -> B : M` lines to `diagram.puml`. `render/printer.py:ASTPrinter` (a `NodeVisitor`) prints the debug tree.
7. **FSM export** (`export/fsm.py`, paper Table 11): builds an ε-NFA from the same normalized tree, with fresh start/end states per fragment so nested fragments can't leak into each other. A loop means one or more iterations. It then removes ε transitions, merges states with identical futures, renumbers states `S1…` in BFS order, and writes `diagram.dot`. The numbering can differ between runs of the same input (set order follows Python's hash randomization); the automaton does not. Set `PYTHONHASHSEED=0` to compare outputs byte for byte. Transition labels use the trace input format (`C0[O1]:C4[O10].M1()`). The paper's running example `strict(1,2,alt(loop(4),3),5,opt(4))` must give its Fig. 6: 7 states, 8 transitions.

## Core data model

- `core/model.py:Node`: the single AST type. `operator` is one of `message|strict|loop|opt|alt`. `value` holds the message identifier for leaves. Equality is structural.
- `core/fragment.py:fragmentRegistry`: a global singleton that interns structurally equal `Node`s (via `make_key`) to integer fragment ids. `CombinedMessage.identifier` comes from it, so a collapsed fragment behaves like a single "message" at the next level.
- **Identifiers are level-relative.** A `message` node's `value` at level L is an identifier from level L−1. At level 0 that is the normal-message id; above it, it is a `fragmentRegistry` id. The two id spaces overlap as integers. `Resolver.expand_message` looks the value up in level L−1, so a node must never carry a value from another level (see `reconstruction/abstract.py:extract_fragment`).
- **Matching explores every option.** `reconstruction/matcher.py:match_ends` returns every possible end position without greedy choice. `match_node` takes the longest one, so `assign_structure` marks the whole segment. `accepts(node, ids)` checks a full-sequence match.
- **Alt/opt factoring** (`detection/alternatives.py`, paper Algorithm 3). It runs these steps in order: remove duplicates; factor out a prefix or suffix shared by all operands; try a product split `A · B`; otherwise make an `alt` grouped by first message. An empty operand makes the result `opt`, or becomes one combination of a product (`{ε, a, b, ab}` → `opt(a)·opt(b)`). Generalization comes only from the product split, and only when the observed operands fill at least `MIN_PRODUCT_DENSITY` (0.8) of `A × B`; traces8 relies on it (15 observed → 16). A split is rejected when an unseen combination `a + b` starts `b` with a call nested in the last call of some other `a` but not of this `a` (`_keeps_nesting`; nested = sent by the receiver, `loop.py:nested_calls`, level 0 only): d/_85 had `alt(0 opt(2) | 3)` split into `alt(0, 3) · (2 1 | ...)`, admitting `3 2 1`. Cuts right after the caller stay allowed (d/_71: `0 1 opt(2)`, 2 nested in 1). `refine_alt_structure` still checks that every operand is accepted and falls back to `exact_alt_structure` otherwise.
- **Strict structures are cut jointly:** `reconstruction/abstract.py:assign_strict` uses `matcher.split_strict` to pick operand spans that all match together, not one operand at a time.
- Message objects (`NormalMessage`, `CombinedMessage`) are annotated in place during detection (`permanentOrder`, `combinedFragment`, `operand`), so detection passes mutate their input traces.
- State lives in module-level globals (`fragmentRegistry`, `messageRepository`, `globaltraceslevels`). One process handles one run; nothing resets them.

