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
| Algorithm 4, trace merging (position by position; the *persistence rule* picks the fragment that does not reappear at the next position) | `reconstruction/merge.py:merge_final_traces` |
| Algorithm 5, model extraction (expand fragments top-down through the levels) | `render/resolver.py:Resolver.expand` |
| Table 11, SD → FSM | `export/fsm.py` |

Where the code differs from the paper (check before "fixing" either one):
- **Loop body length:** `detection/loop.py:find_minimal_repeat` uses the paper's τ = 4 (`count >= 4`) but also caps loop bodies at `max_window=6` messages, which the paper does not mention.
- **Fixed repetitions are not loops** (not in the paper): in `detection/loop.py:process_loops`, a candidate pattern that occurs as exactly one run in every trace of the segment group, with run counts differing by at most `MAX_COUNT_SPREAD` (1), is left unmarked. Permanent/alt/opt detection then keeps the exact count (traces13: 6 or 7 calls → 6 calls + `opt(call)` instead of `loop(call)`). Set `MAX_COUNT_SPREAD = -1` to get the paper's behaviour.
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

Reference models: `dataset/blocs_sd_model{8,10,12,13}.txt` belong to `dataset/traces{8,10,12,13}`, and `dataset/program/blocs_sd_model.txt` to `program/Uniform_traces` and `program/StateVector_*`. `dataset/traces0` is a copy of `program/Uniform_traces`. `evaluation/compare.py:parse_blocs` reads the `BlocList`/`Call`/`Alt`/`Opt`/`Loop` format into a `Node` tree.

Run it from the repo root: imports are package-relative to the root (`from core.model import Node`) and the input folder is the relative path `dataset/traces`. To use another dataset, pass its folder: `python main.py dataset/traces8` (other folders: `dataset/traces0`…`traces16`, `dataset/program/...`).

Things to know before running:
- `main.py` calls `os.system('cls')` at import time.
- Output is very verbose debug `print`s, then the PlantUML text.
- Some files (for example `detection/alternatives.py`) are not valid UTF-8 (they contain legacy-encoded emoji in comments). Edit them with shell tools that keep the encoding, or ask before converting them.

## Tests

```
python -m unittest                              # everything, about 2 s
RIMC_SKIP_DATASETS=1 python -m unittest         # unit tests only
python -m unittest tests.test_units.FactoringTests.test_dense_product_generalizes   # one test
```

- `tests/test_units.py`: in-process tests of the FSM export (paper Fig. 5 → Fig. 6), alt/opt factoring (includes a randomized "never drops an operand" check), the matcher, loop rules, the blocs parser and comparison, and the abstraction bookkeeping.
- `tests/test_datasets.py`: runs every folder in `tests/datasets.json` through the whole pipeline. Each folder runs in its own subprocess (`tests/dataset_check.py`) because of the module-level globals, in a temp directory, in parallel. A dataset fails if the pipeline errors, the FSM rejects an input trace, an abstraction level no longer reproduces the traces, the result differs from the reference model, or the FSM has more states than `max_states`. Lower `max_states` when a change shrinks a model; raising it means accepting a regression.
- `python tests/dataset_check.py <folder> [reference]` prints that JSON report for a single folder.

## Trace input format

One message per line in `.txt` files: `C<class>[O<obj>]:C<class>[O<obj>].<method>()`, for example `C0[O1]:C4[O10].M1()`. Parsed by the regex in `main.py:parse_line`. Only `.txt` files in the folder are loaded. The `.trace` files next to them are ignored.

## Pipeline (spread over several modules)

1. **Parse** (`main.py`): lines → `core.message.Message` → `core.trace.Trace`.
2. **Normalize** (`Normalization/normalize.py`): each message becomes a `NormalMessage` with sender/receiver `C+O` strings. Each distinct `(sender, method, receiver)` gets one integer `identifier` across all traces. From here on, the algorithms work on these identifiers. `messageRepository` maps identifier → message so the renderer can recover the labels.
3. **Iterative abstraction** (`detection/permanent.py:build_sd`, recursive by level):
   - `detectPerm`: finds *permanent* messages (present in every trace, in a consistent order via LCS), assigns `permanentOrder` and GSD combined-fragment labels, and recurses into the gaps between permanents.
   - `handle_non_permanent_level`: splits the traces into aligned segment groups between permanents (`build_groups`), runs loop detection (`detection/loop.py:process_loops`), and runs alt/opt detection (`detection/alternatives.py:refine_alt_structure`, then `reconstruction/abstract.py:assign_structure`) only if no loop was found.
   - `reconstruction/abstract.py:lift_to_combined_traces` collapses the detected fragments into `CombinedMessage`s, giving a shorter trace set for the next level. Every level is appended to the module-global `globaltraceslevels`.
   - The recursion continues while the total trace length shrinks. When it stops shrinking, `reconstruction/merge.py:merge_final_traces` merges the traces into a root `strict` `Node`.
4. **Resolve** (`render/resolver.py:Resolver`): expands the root, from the top level down through `globaltraceslevels`, back into a tree of concrete messages.
5. **Simplify** (`detection/alternatives.py:normalize_node`): flattens nested `strict` nodes and removes empty or single-child wrappers.
6. **Render** (`render/plantuml.py:PlantUMLRenderer`): writes `alt`/`loop`/`opt` blocks and `A -> B : M` lines to `diagram.puml`. `render/printer.py:ASTPrinter` (a `NodeVisitor`) prints the debug tree.
7. **FSM export** (`export/fsm.py`, paper Table 11): builds an ε-NFA from the same normalized tree, with fresh start/end states per fragment so nested fragments can't leak into each other. A loop means one or more iterations. It then removes ε transitions, merges states with identical futures, renumbers states `S1…` in BFS order, and writes `diagram.dot`. Transition labels use the trace input format (`C0[O1]:C4[O10].M1()`). The paper's running example `strict(1,2,alt(loop(4),3),5,opt(4))` must give its Fig. 6: 7 states, 8 transitions.

## Core data model

- `core/model.py:Node`: the single AST type. `operator` is one of `message|strict|loop|opt|alt`. `value` holds the message identifier for leaves. Equality is structural.
- `core/fragment.py:fragmentRegistry`: a global singleton that interns structurally equal `Node`s (via `make_key`) to integer fragment ids. `CombinedMessage.identifier` comes from it, so a collapsed fragment behaves like a single "message" at the next level.
- **Identifiers are level-relative.** A `message` node's `value` at level L is an identifier from level L−1. At level 0 that is the normal-message id; above it, it is a `fragmentRegistry` id. The two id spaces overlap as integers. `Resolver.expand_message` looks the value up in level L−1, so a node must never carry a value from another level (see `reconstruction/abstract.py:extract_fragment`).
- **Matching explores every option.** `reconstruction/matcher.py:match_ends` returns every possible end position without greedy choice. `match_node` takes the longest one, so `assign_structure` marks the whole segment. `accepts(node, ids)` checks a full-sequence match.
- **Alt/opt factoring** (`detection/alternatives.py`, paper Algorithm 3). It runs these steps in order: remove duplicates; factor out a prefix or suffix shared by all operands; try a product split `A · B`; otherwise make an `alt` grouped by first message. An empty operand makes the result `opt`, or becomes one combination of a product (`{ε, a, b, ab}` → `opt(a)·opt(b)`). Generalization comes only from the product split, and only when the observed operands fill at least `MIN_PRODUCT_DENSITY` (0.8) of `A × B`; traces8 relies on it (15 observed → 16). `refine_alt_structure` still checks that every operand is accepted and falls back to `exact_alt_structure` otherwise.
- **Strict structures are cut jointly:** `reconstruction/abstract.py:assign_strict` uses `matcher.split_strict` to pick operand spans that all match together, not one operand at a time.
- Message objects (`NormalMessage`, `CombinedMessage`) are annotated in place during detection (`permanentOrder`, `combinedFragment`, `operand`), so detection passes mutate their input traces.
- State lives in module-level globals (`fragmentRegistry`, `messageRepository`, `globaltraceslevels`). One process handles one run; nothing resets them.

Empty placeholder modules: `core/operators.py`, `export/plantuml_exporter.py` (PlantUML lives in `render/`), `reconstruction/aligner.py`, `reconstruction/builder.py`, `utils/helpers.py`.
