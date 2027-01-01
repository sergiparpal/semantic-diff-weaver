# Evaluation

The MVP evaluation corpus is repository-local, deterministic, and derived from the supported
taxonomy. Fixtures cover boundary/default/error/retry/authorization/output/state/dependency/
side-effect/ordering changes, a return-annotation signature change, a changed module constant that
is not state, stable refactors, ambiguous syntax, a function move between files that both remain,
no-Python changes, parse failure, and bounded oversized input.

Metrics are calculated from machine-readable expected categories and evidence anchors:

- material finding precision;
- supported-pattern recall;
- evidence correctness and fabricated evidence count;
- required obligation-concept match;
- candidate-coverage wording;
- deterministic preprocessing latency;
- structured call count and input size.

Each case also has a complete canonical JSON golden with analysis IDs and repository refs/commits
normalized. Contract changes must update these goldens intentionally and record the reason in
`docs/decisions.md`.

Release thresholds are at least 80% material precision, at least 70% supported-pattern recall, zero
fabricated evidence references, an obligation for every high/critical behavior, and no candidate
described as verified coverage. The corpus is intentionally small and synthetic; it does not validate
dynamic behavior or external business contracts.

## Local result (corpus 2026-10-19, re-measured with the suite 2026-11-02)

On CPython 3.12.3 / Linux with Git 2.43.0, the 18-case corpus (eleven material signature/taxonomy
patterns plus refactor, ambiguity, module-constant, cross-file move, no-Python, mixed-parse, and
critical-prioritization cases) produced 100.00% material precision (16 of 16 predicted categories),
100% supported-pattern recall (16 of 16), 100% evidence-anchor correctness (16 of 16), 100% required
obligation-concept match (16 of 16), and zero fabricated evidence references. Every high/critical
finding had a linked obligation, and every candidate test remained explicitly unverified. The corpus
now emits no prediction outside its reviewed expected labels. The 2026-10-31 re-measurements for
0.4.0, 0.4.1, 0.5.0, 0.6.0, and 0.6.1, and the 2026-11-01 ones for 0.6.2, 0.7.0, 0.8.0, 0.8.1,
0.8.2, 0.9.0, 0.10.0, 0.11.0, 0.11.1, 0.12.0, and 0.13.0, and the 2026-11-02 ones for 0.14.0,
0.15.0, and 0.16.0, the 2026-11-04 one for 0.17.0, the 2026-11-06 one for 0.18.0, the 2026-11-07
one for 0.19.0, the 2026-11-08 ones for 0.19.1, 0.19.2, and 0.19.3, the 2026-11-09 one for 0.19.4,
the 2026-11-10 one for 0.20.0, the 2026-11-11 one for 0.20.1, the 2026-11-12 one for 0.21.0, the
2026-11-13 ones for 0.22.0 and 0.22.1, the 2026-11-14 one for 0.23.0, the 2026-11-15 one for
0.24.0, the 2026-11-16 one for 0.25.0, the 2026-11-17 one for 0.25.1, the 2026-11-19 ones for
0.26.0, 0.26.1, 0.26.2, and 0.26.3, the 2026-11-26 one for 0.27.0, the 2026-11-29 one for 0.28.0,
the 2026-11-30 one for 0.28.1, the 2026-12-02 ones for 0.29.0 and 0.29.1, the 2026-12-03 one for
0.30.0, the 2026-12-04 one for 0.30.1, the 2026-12-05 ones for 0.30.2 and 0.31.0, the 2026-12-06
ones for 0.32.0, 0.32.1, and 0.33.0, the 2026-12-07 ones for 0.34.0 and 0.35.0, the 2026-12-10
ones for 0.35.1 and 0.35.2, the 2026-12-18 one for 0.36.0, the 2026-12-23 one for 0.36.1, the
2026-12-28 one for 0.36.2, the 2026-12-30 ones for 0.36.3 and 0.37.0, and the 2027-01-01 one for
0.37.1, found the same figures. Of 0.4.1's corrections only the output-contract one reaches the
corpus: the `return annotation signature` case
is now worded as a change to typing alone, at 0.80 confidence instead of 0.879, and keeps its
category, risk, and obligations. 0.5.0 gives every case a
verdict, 3 `pass`, 12 `warn`, and 3 `review_required`, and a `null` baseline, without changing a
finding, risk, confidence, or obligation. 0.6.0 changes no golden: its baseline lives in the GitHub
Action's comment. Nor do 0.6.1 and 0.6.2. The corpus's one dependency case changes a call on a
client passed in as a parameter, which stays a dependency interaction; no case changes a `print`;
and the `state assignment` case changes the value it writes to `state`, so its state word comes from
the assignment that changed. 0.7.0 adds test skeletons beside the analysis and changes none, nor do
0.8.0, which serves them as a tool, 0.8.1, which changes how the package is built, and 0.8.2, which
changes where a new test file goes. 0.9.0 compares API schemas, which no case contains, and changes
one golden line: the `no changed Python source` case's limitation now says the diff held no included
changed Python source or API schema. 0.10.0 compares the configuration files a repository names,
which no case does, and changes none. 0.11.0 groups the findings calls connect, and calls connect
the findings of no case: every golden changes in its `schema_version`, now 1.3, and an empty
`change_groups` alone. 0.11.1 changes only how the brief writes a code span, and no golden. 0.12.0
reads the commits up to the base for tests that changed with the code; each corpus repository has a
single commit there, too few to make any a candidate, and no golden changes. 0.13.0 groups a changed
module variable with the changed code that reads it; in the `module constant` case the function
reading `ROOTS` did not change, so no case gains a group, and every golden changes in its
`schema_version`, now 1.4, alone. 0.14.0 names the tests a coverage run saw execute the changed
lines, and no case supplies a coverage run, so no golden changes. 0.15.0 names the test files a
change can affect, and no case's repository has one: every golden changes in its `schema_version`,
now 1.5, and gains a `test_selection` that selects no test file, but for the `no changed Python
source` case, whose changed README runs the whole suite. 0.16.0 reads code only a type checker
reads, imports in step with the code using them, and a reworded exception message as changing
nothing, and a call into the package's own code as internal, and no golden changes. 0.17.0 reads
a callable's parameter annotations alone, a module's or a plain class's annotations and type
variables, and a module's version string as changing nothing, and no golden changes: the `return
annotation signature` case changes a return annotation, which stays an output contract change.
0.18.0 changes no golden: its new warning reads a coverage run's test contexts, which no case
supplies, and nothing else it changes runs in a deterministic analysis. 0.19.0 writes a Python
finding's obligations from what its evidence changed, and 15 of the 18 goldens change in them alone:
their text, number, and priority, 37 obligations becoming 21, and the summary's count of them and
the overall confidence it weighs by them. No finding, risk, evidence item, or verdict moves. Two
required obligation concepts that named scenarios no longer fitting their change were revised, as
`docs/decisions.md` records, and all 16 match. The `ambiguous metaprogrammed syntax` case, a change
no structural rule names, now quotes the lines that changed instead of a fallback scenario. 0.19.1
changes no golden: what it ships differs from 0.19.0 only in the Action's job summary and the
skills' descriptions, outside the analysis. Nor does 0.19.2, which discards a model's prose that
copies what the repository showed it, since no case runs with a model. Nor does 0.19.3: no case
runs with a model, so no model's claim merges into a finding, and parsing without the analyzed
code's warnings changes only what reached stderr. Nor does 0.19.4, whose two corrections act on a
model's claims and on the retry of a model's call, for the same reason. Nor does 0.20.0, whose
three rules name changes no case makes: no case changes `__all__` or only adds constants, the
`module constant` case changes a constant's value, and the change no rule names in the
`ambiguous metaprogrammed syntax` case lies in a function without a `return`, so it feeds no
returned value. Nor does 0.20.1, which discards a model's obligations of type `review`, since no
case runs with a model. Nor do 0.21.0's five rules: no case removes a symbol, sets a class's
attribute or one a method keeps on its instance, or assigns a value longer than 250 characters, and
the two cases that change an assignment write names that mean no retry, `ROOTS` and the
`state assignment` case's `state`, which keeps its category. Nor do 0.22.0's two: the
`retry predicate` case's own words, `retry` and `attempts`, name its retry without a `limit`, and
no case changes a function only through one nested in it. Nor does 0.22.1, which changes the
obligations of such a function alone. Nor does 0.23.0, which changes obligations alone: no
case adds a callable with something to return or raise, or changes nothing but a schema's
descriptions, and the `state assignment` case's transition obligation asks for the state a
repeated call leaves, a change of its wording alone. Nor does 0.24.0, which defines the local
variables an added callable's outcomes read, since no case adds such a callable. Nor does
0.25.0, which joins an unknown finding to a named one of its symbol, since no case has both. Nor
does 0.25.1, which words a changed call to Python's builtins as built into Python and drops a return
change whose value did not change, since no case's obligations quote such a call or ask for such a
return. Nor does 0.26.0. No case raises again what it caught or has alike quotes in two files. No
case changes a module's top-level names in a way that judging each on its own tells apart. And no
case declares a method in a `Protocol` or as abstract. Nor does 0.26.1, which changes the brief
alone, and no golden holds a brief. Nor does 0.26.2, which changes what a model's claim of a
refactor supports, since no case runs with a model. Nor does 0.26.3, which words anew a callable
that gained optional parameters, since no case adds or removes a parameter: the `default argument`
case changes the default of one it keeps. Nor does 0.27.0, which asks for a failure partway
through a handler that undoes a step or through a sequence of file steps, since none of the 36
functions the cases define on either side has such a handler or any file step: the
`exception type` case changes what a function raises, with no handler around it. Nor does 0.28.0.
No case defines a class or holds a docstring, which 0.28.0 leaves out of a function's changed
lines, and the card a function joins when it changed only as the code nested in it did is in the
brief, which no golden holds. Without a class, no case adds the exception that 0.28.0 joins to the
code raising it, and none runs with a coverage report, the only input under which 0.28.0 names the
changed lines no test ran. Nor does 0.28.1, but for the case it corrects: no golden changed with its
whole calls, followed private signatures, replaced boundaries, single tests, or dict keys. The
`state assignment` case changed a local `state` that `move` returned, which 0.28.1 no longer reads
as a state. It now changes a `state` that `move` declares `global`, and keeps its label, category,
and obligation, three lines lower. Nor does 0.29.0, but for one obligation: the `module constant`
case's constant `ROOTS` gained `'reports'`, which the obligation now names as a value to pass. No
case joins a constant to the code reading it, since none adds one that only code with a finding
reads, and none adds a callable that prints. Nor does 0.29.1: no case renames a variable its
function binds. Nor does 0.30.0: no case changes an API schema, and no case has a test to cite.
Nor does 0.30.1, whose change only orders candidate tests, which no case has. Nor does 0.30.2,
which also changes only that order. Nor does 0.31.0, but for one obligation: the `side effect`
case's `finish` gained a call to `notify`, and its obligation now asks for the effect of that new
call where it is due and for none where it is not, where it asked whether the side effect happens.
The card 0.31.0 joins a symbol added or removed to is in the brief, which no golden holds. Nor
does 0.32.0: no function the cases define, on either side, filters items. Nor does 0.32.1, which
changes no Python code. Nor does 0.33.0: no function the cases define, on either side, picks the
first item that passes a condition. Nor does 0.34.0: no function the cases define, on either side,
tests a value's exact type. Nor does 0.35.0: three cases compare a value with a number written as
a literal, each in a function the case changes, which keeps its boundary scenarios, and neither
function a case adds compares one. Nor does 0.35.1: no golden named an input that 0.32.0, 0.33.0,
or 0.35.0 added and it takes out, no golden finding rests on a symbol added or removed, whose joins
it corrects, and no case defines a class, whose `super()` calls and instance state it reads anew.
Nor does 0.35.2, which takes out what 0.34.0 added: no function the cases define, on either side,
tests a value's exact type. Nor does 0.36.0: no case names a secret or a configuration file, and
none has a test, which 0.36.0 reads both to find where packages are kept and to keep places among
the candidates for a change's own. Nor does 0.36.1: no case has an API schema or a configuration
file, whose reading it bounds, and no case's code names a secret, whose redaction it extends. Nor
does 0.36.2: no case has a private callable, whose former contract it asks for less often, or
renames a module value, and the one case that says attempts, `retry predicate`, names a retry too.
Nor does 0.36.3: no case declares a name without giving it a value or calls one whose name asks.
Nor does 0.37.0: no callable of a case gains an optional parameter. Nor does 0.37.1: the one changed
return an obligation asks about, the `output field` case's, gives a dictionary, whose fields and
shape are still asked for, no obligation told as new or as gone a value its code holds elsewhere,
and no case changes a generator.

The previous measurement on this same corpus was 88.24% precision (15 of 17). The two surplus
predictions were both `ordering_change` findings produced by comparing `statement_order` tuples for
inequality when those tuples embed expression content, so a pure content edit synthesized a phantom
reordering. Ordering is now defined as a permutation, and both surplus findings disappeared: the
`dependency arguments` case, where only a keyword argument was added, was a false positive outright,
and the `side effect` case, where `notify(user)` was inserted ahead of the return, was redundant with
the `side_effect_change` that the same insertion already produces. Recall did not move, and no
genuine finding was lost. The expected labels were not widened to absorb the old output — the fix
went into the analyzer, consistent with the 2026-07-17 fixture-label review. See
`docs/decisions.md`, "Output-affecting corrections (2026-07-25, statement ordering)".

CI times the performance suite on its Ubuntu and Windows legs, in one process, once the other tests
have run in four, so that no other test loads the processors meanwhile. With it run four ceilings of
`tests/security`, on reading a flood of test labels, on redacting hostile text, on checking a hostile
source before it is parsed, and on ending the analysis of a hostile module once its time is spent.
The macOS leg leaves it out, since the speed of its Intel runner varies too much for wall-clock
ceilings: its slowest attempts missed ceilings that every other leg met, in code the change being
tested had not touched.

From 0.36.0 the performance suite also reads a module at the AST node limit, both of its revisions
and then its calls, under ceilings of eight and five seconds. The first is three times what a quiet
machine takes, and CI's slowest leg of 120 took the suite three times as long, so a reading past it
gets a second.

The deterministic performance suite covers a 100-symbol AST fixture, a 500-symbol mass-rename
matching fixture, a warmed full-service fixture with 40 files, 3,000 changed lines, and 100 symbols,
a chain of calls on instances across a call graph at its module limit, two test files of 999 tests
each, one chaining 1,000 helpers and the other 1,000 test classes, a variable 4,990 functions read
across a graph at its module limit, and a test selection following 999 test files through a chain
of 999 modules at its file limit, with five-, two-, five-, five-, and five-second ceilings for the
first five, a one-second ceiling on grouping the sixth, and a five-second ceiling on the last. One
more, added in 0.36.0, finds where packages are kept among 60,000 paths that cross the search's
bound, and for eight test files that import 50,000 names each, in under five seconds, and three,
added in 0.36.1, read a megabyte of TOML, dotted keys of 64 parts and of eight and headers of 64,
in under two seconds of processor time each. The first seven completed in approximately 0.05, 0.56,
0.78, 0.84, 0.44, 0.59, and 0.81 seconds in the 0.37.1 timing run, across six runs at a load average
of 3.2 to 7.0 on sixteen processors, the module at the node limit in 3.37, the search for packages
in 0.67, and the three megabytes of TOML in 0.12, 0.16, and 0.29. 0.37.0's code, timed beside it,
took 0.04, 0.56, 0.87, 0.87, 0.45, 0.62, and 0.80, 3.37, 0.67, and 0.11, 0.15, and 0.29. Timed again
with 0.37.0's code first, each pair of runs in its own quiet moment, at a load average of 3.6 to
5.3, 0.37.1's took 0.05, 0.58, 0.71, 0.81, 0.40, 0.57, and 0.77, 3.49, 0.65, and 0.12, 0.15, and
0.29, and 0.37.0's 0.05, 0.60, 0.79, 0.82, 0.43, 0.66, and 0.84, 3.44, 0.67, and 0.11, 0.16, and
0.31. No test was the slower in more than half the runs of both orders. Counted in instructions,
which load does not change, the 100-symbol fixture does 2.1% more work, and no other test more than
0.5% more. On eight commits of this repository, a whole analysis runs from 0.3% to 0.6% more
instructions than 0.37.0's. 0.37.0's own run timed 0.06, 0.69, 0.93, 1.02, 0.55, 0.70, and 1.09
seconds, across six runs at a load average of 5.0 to 6.1, the module at the node limit in 4.04, the
search for packages in 0.86, and the three megabytes of TOML in 0.14, 0.18, and 0.33. 0.36.3's code,
timed beside it, took 0.05, 0.78, 0.99, 1.02, 0.56, 0.74, and 0.98, 4.14, 0.90, and 0.15, 0.18, and
0.39. Timed again with 0.36.3's code first, at a load average of 4.7 to 5.8, 0.37.0's took 0.05,
0.62, 0.93, 0.88, 0.46, 0.62, and 0.87, 3.55, 0.73, and 0.13, 0.17, and 0.30, and 0.36.3's 0.05,
0.64, 0.88, 0.88, 0.46, 0.61, and 0.87, 3.58, 0.74, and 0.12, 0.17, and 0.32. Two tries before it at
that order, while other work took the load average past 15, are not counted. No test was the slower
in more than half the runs of both orders. Counted in instructions, which load does not change, the
test file chaining its helpers and classes does 3.4% more work, since what a test's calls pass is
now read, and no other test more than 0.8% more. On eight commits of this repository, a whole
analysis runs from 0.2% to 1.1% more instructions than 0.36.3's. 0.36.3's own run timed 0.05, 0.61,
0.87, 0.85, 0.46, 0.62, and 0.82 seconds, across six runs at a load average of 3.9 to 4.8, the
module at the node limit in 3.48, the search for packages in 0.68, and the three megabytes of TOML
in 0.13, 0.17, and 0.31. 0.36.2's code, timed beside it, took 0.05, 0.60, 0.83, 0.86, 0.45, 0.62,
and 0.83, 3.54, 0.68, and 0.15, 0.16, and 0.31. Timed again with 0.36.2's code first, at a load
average of 4.4 to 5.0, 0.36.3's took 0.05, 0.60, 0.85, 0.83, 0.45, 0.61, and 0.83, 3.60, 0.68, and
0.13, 0.16, and 0.31, and 0.36.2's 0.05, 0.60, 0.79, 0.88, 0.54, 0.61, and 0.86, 3.45, 0.66, and
0.13, 0.17, and 0.32. No test was the slower in more than half the runs of both orders. Counted in
instructions, the full-service fixture does from 0.1% fewer to 1.0% more over two counts, and no
other test more than 0.3% more. On eight commits of this repository, a whole analysis runs from 0.1%
fewer instructions than 0.36.2's to 0.3% more.
0.36.2's own run timed 0.04, 0.56, 0.69, 0.80, 0.39, 0.57, and 0.76 seconds, across six runs at a
load average of 2.0 to 3.6, the module at the node limit in 3.20, the search for packages in 0.63,
and the three megabytes of TOML in 0.12, 0.15, and 0.29. 0.36.1's code, timed beside it,
took 0.04, 0.55, 0.71, 0.78, 0.40, 0.58, and 0.75, 3.14, 0.66, and 0.11, 0.15, and 0.29.
Timed again with 0.36.1's code first, at a load average of 2.7 to 3.5, 0.36.2's took 0.05, 0.58,
0.72, 0.84, 0.41, 0.59, and 0.83, 3.39, 0.66, and 0.13, 0.16, and 0.30, and 0.36.1's 0.04, 0.58,
0.73, 0.82, 0.40, 0.58, and 0.82, 3.24, 0.67, and 0.12, 0.15, and 0.30. A first try at that second
order, while other work took the load average past 80, failed its ceilings and is not counted. Two
tests were the slower in more than half the runs of both orders: the module at the node limit, in
four and six of six, by 0.03 to 0.25 seconds, and the calls on instances, in five and four, by up
to 0.05. Counted in instructions, the first does 4.2% more work and the second 0.7%, the 100-symbol
fixture 2.2%, the full-service one 1.1%, and no other test more than before. Reading the module at
the node limit costs what it did up to #264, which adds 4.4%: a retry rule now tells a keyword
argument passed along from one that changed, so each call's are read apart and kept as a digest.
On eight commits of this repository, a whole analysis runs from 0.1% fewer instructions to 4.5%
more than 0.36.1's, 0.6% more in the median. Up to 1.7% of that is #264's, and up to 3.0% the walk
of each changed file's tree by which #265 finds its module values. 0.36.1's own run timed 0.05,
0.59, 0.72, 0.82, 0.42, 0.60, and 0.78 seconds, across six runs at a load average of 2.4 to 3.3,
the module at the node limit in 3.30, the search for packages in 0.68, and the three megabytes of
TOML in 0.12, 0.16, and 0.29. 0.36.0's code, timed beside it, took 0.04, 0.57, 0.86, 0.83, 0.41,
0.60, and 0.79, 3.25, and 0.69. Timed again with
0.36.0's code first, at the same load, 0.36.1's took 0.04, 0.54, 0.70, 0.80, 0.38, 0.58, and 0.74,
3.09, and 0.64, and 0.36.0's 0.04, 0.54, 0.83, 0.78, 0.41, 0.59, and 0.74, 3.05, and 0.64. The
full-service fixture was the faster in eleven of the twelve runs, by up to 0.23 seconds, and no
test was the slower in more than half the runs of both orders. Timed at each commit since 0.36.0,
that fixture's call took 0.83 and 0.80 seconds before #240 and 0.67 to 0.70 from it on, which
builds the tests' repositories with one `git fast-import` rather than a commit per revision: with
0.36.0's listing of a revision's files put back, it still took 0.68 to 0.71. A first attempt at
that run, while other work took the load average from 2 to 20, doubled both trees' times and is
not counted. 0.36.0's own run timed 0.05, 0.51, 0.77, 0.76, 0.36, 0.55, and 0.70 seconds, on its
code before #241, whose comparison of configuration files no performance test reaches, across six
runs at a load average
of 1.1 to 2.1, the module at the node limit in 2.91, and the search for packages in 0.63. 0.35.2's
code, timed beside it, took 0.04, 0.49,
0.74, 0.87, 0.92, 0.54, and 0.78. Timed again with 0.35.2's code first, at a load average of 2.0
to 2.1, 0.36.0's took 0.05, 0.50, 0.77, 0.73, 0.36, 0.53, and 0.69, with 2.94 and 0.61 for the two
new tests, and 0.35.2's 0.04, 0.49, 0.75, 0.83, 0.89, 0.52, and 0.78. The two test files take less
than half as long, since what many tests share is read once, the calls on instances were the
faster in all twelve runs, and the test selection in eleven. Three tests were the slower in more
than half the runs of both orders: the 100-symbol fixture in all twelve, by 2 to 19 milliseconds,
the full-service fixture in six runs of six with 0.36.0's code first and five with 0.35.2's, by
about 15 to 40, and the variable every module reads in five and four, by about 10 to 35. The mass
rename was the slower in six and three, by 15 to 60. The AST stage then held its deadline inside a
file and looks for secrets in each changed symbol's syntax tree: counted in instructions on
0.36.0's code before #239, which touches neither fixture's code, the 100-symbol fixture, the first
to run, does 24% more work, and 13% more on a second call, and the mass rename 1.8% more, with the
same full collection. Nothing was changed for it. 0.35.2's own run timed 0.04,
0.48, 0.74, 0.81, 0.87, 0.49, and 0.77 seconds, across six runs at a load average of 1.1 to 1.3.
0.35.1's code, timed beside it, took 0.04,
0.48, 0.74, 0.80, 0.86, 0.50, and 0.79, and each test's range over the six runs overlaps the other
tree's. Timed again with 0.35.1's code first, at a load average of 1.1, 0.35.2's took 0.04, 0.48,
0.72, 0.78, 0.84, 0.49, and 0.75, and 0.35.1's 0.04, 0.47, 0.72, 0.78, 0.85, 0.51, and 0.75, each
range again overlapping the other's. No test was the slower in more than half the runs of both
orders: 0.35.2's calls on instances were the slower in all six runs with its code first and in
three with 0.35.1's first, and its mass rename in two and in five. 0.35.1's own run timed 0.05,
0.52, 0.77, 0.84, 0.92, 0.54, and 0.78 seconds, across six runs
at a load average of 2.9 to 3.1. 0.35.0's code, timed beside it, took 0.05,
0.50, 0.76, 0.83, 0.94, 0.53, and 0.79, and each test's range over the six runs overlaps the other
tree's. Timed again with 0.35.0's code first, at a load average of 2.4 to 3.1, 0.35.1's took 0.05,
0.50, 0.74, 0.81, 0.88, 0.52, and 0.76, and 0.35.0's 0.05, 0.49, 0.73, 0.81, 0.90, 0.52, and 0.76,
each range again overlapping the other's. The mass rename was the slower in five runs of six in the
first order and four in the second, with one tie. Timed alone, ten runs in each tree in turn, it
took 0.464 seconds against 0.460, slower in all ten: its extraction makes 3,000 more calls of 10.04
million for the 1,000 functions. With a collection forced right before each call, it took 0.483
against 0.459, since its allocations then reach one full collection, of 14 to 20 milliseconds, that
0.35.0's stop short of, with 121 young collections against 112. Nothing was changed for it.
0.35.0's own run timed 0.04,
0.48, 0.73, 0.81, 0.87, 0.50, and 0.78 seconds, across six runs at a load average of 0.1 to 0.7.
0.34.0's code, timed beside it, took 0.04,
0.49, 0.73, 0.81, 0.88, 0.49, and 0.77, and each test's range over the six runs overlaps the other
tree's. Timed again with 0.34.0's code first, at a load average of 0.8 to 1.5, 0.35.0's took 0.05,
0.50, 0.74, 0.83, 0.89, 0.51, and 0.78, and 0.34.0's 0.04, 0.51, 0.73, 0.81, 0.90, 0.50, and 0.78,
each range again overlapping the other's. The full pipeline, which runs the new extraction, read
0.73 against 0.73 in the first order and 0.74 against 0.73 in the second. 0.34.0's own run timed
0.04, 0.49, 0.74, 0.81, 0.88, 0.49, and 0.77 seconds, across six runs at a load average of 0.3 to
0.9. 0.33.0's code, timed beside it, took 0.04,
0.49, 0.72, 0.82, 0.88, 0.48, and 0.77, and each test's range over the six runs overlaps the other
tree's. Timed again with 0.33.0's code first, at a load average of 0.9, 0.34.0's took 0.04, 0.48,
0.72, 0.77, 0.85, 0.48, and 0.74, and 0.33.0's 0.04, 0.47, 0.72, 0.77, 0.85, 0.48, and 0.75, each
range again overlapping the other's. The full pipeline, which runs the new extraction, read 0.74
against 0.72 in the first order and 0.72 against 0.72 in the second. 0.33.0's own run timed 0.05,
0.51, 0.76, 0.82, 0.91, 0.51, and 0.78 seconds, across six runs at a load average of 1.9 to 2.1,
which other work on the machine kept up.
0.32.1's code, timed beside it, took 0.04, 0.51, 0.76, 0.82, 0.90, 0.51, and 0.78, and each test's
range over the six runs overlaps the other tree's. Timed again with 0.32.1's code first, at a load
average of 2.1 to 2.2, 0.33.0's took 0.04, 0.51, 0.75, 0.81, 0.89, 0.50, and 0.81, and 0.32.1's
0.04, 0.50, 0.75, 0.82, 0.90, 0.51, and 0.79, each range again overlapping the other's. The
selection, 0.81 against 0.79 in that order alone, walks only imports, none of the code 0.33.0
changes. 0.32.1 changes no Python code, only the text of the Hermes skill, so 0.32.0's timing run
stood for it. 0.32.0's own run timed 0.04, 0.49, 0.74, 0.82, 0.88, 0.49, and 0.77 seconds, across
six runs at a load average of 0.3 to 0.9. 0.31.0's code, timed beside it, took 0.04, 0.49, 0.73,
0.80, 0.87, 0.49, and 0.78, and each test's range over the six runs overlaps the other tree's. Timed
again with 0.31.0's code first, at a load average of 0.9 to 1.0, 0.32.0's took 0.04, 0.48, 0.72,
0.78, 0.85, 0.49, and 0.77, and 0.31.0's 0.04, 0.48, 0.72, 0.79, 0.86, 0.49, and 0.75, each range
again overlapping the other's. 0.31.0's own run timed 0.04, 0.49, 0.73, 0.81,
0.89, 0.49, and 0.78 seconds, across six runs at a load average of 0.1 to 0.6. 0.30.2's code, timed
beside it, took 0.04, 0.48, 0.73, 0.81, 0.87, 0.49, and 0.77, and each test's range over the six
runs overlaps the other tree's. 0.30.2's own run timed 0.04, 0.47, 0.71, 0.78, 0.84, 0.49, and 0.74
seconds, across six runs at a load average of 1.3 to 1.5. 0.30.1's code, timed beside it, took 0.04,
0.47, 0.71, 0.78, 0.83, 0.48, and 0.74. Counted calls, which load does not change, rise by 0.1% in
the chained test file, where 0.30.2 also keeps each test body's names as written, and move by at
most 0.03% elsewhere. Two runs before it, at a load average of 5.6 to 11.6 that other work on the
machine kept up, had read the selection, which runs none of the code 0.30.2 changes, slower with the
new tree first and faster with it second. 0.30.1's own run timed 0.06, 0.59, 0.75, 0.81, 0.88, 0.50,
and 0.78 seconds, across six runs at a load average of 6.5 to 8.1, which other work on the machine
kept up. 0.30.0's code, timed beside it, took 0.04, 0.53, 0.75, 0.82, 0.89, 0.54, and 0.79. The two
medians that rose time `analyze_ast` alone, which 0.30.1 leaves as it was. The full-service fixture
is the only one that maps tests, so the only one 0.30.1's ranking reaches, and it read 0.75 seconds
on both sides. 0.30.0's own run timed 0.09, 0.88, 1.26, 1.24, 1.50, 0.78, and 1.09 seconds, across
six runs at a load average of 5.6 to 6.8, which another session's mutation testing kept up.
0.29.1's code, timed beside it, took 0.10, 0.88, 1.16, 1.29, 0.86, and 1.19, and
has no chained test file. The full-service fixture read 1.26 seconds against 1.16, its range of
1.06 to 1.39 overlapping 1.14 to 1.28, so its calls were counted, which load does not change: about
9.02 million against 9.00 million. Most of the 20,000 more are pytest rewriting the assertions of
the test module, which gained a test, before the timed call, and 200 are the new check of each
delta for an API schema change, which returns at once on Python. 0.29.1's own run timed 0.05, 0.54,
0.81, 0.86, 0.56, and 0.85 seconds, across six runs at a load average of 3 to 4.5, which other work
on the machine kept up. 0.29.0's code, timed beside it, took 0.05, 0.54, 0.89, 0.89, 0.59, and
0.86, and the code before #184 took 0.05, 0.54, 0.82, 0.91, 0.59, and 0.87. A first run found the
full-service fixture at 0.82 seconds
against 0.29.0's 0.78, slower in five of six runs: to find the names a function's own scope binds,
every function body was walked a second time, about 430,000 more calls in that fixture, 4.8% more.
#184 gathers them as the extraction's own visit meets them, and walks apart only a definition
nested in the body. With the load that high, the clock tells the three trees apart less well than
the calls, which load does not change: the fixture makes about 8.99 million, against 8.88 million
for 0.29.0's code and 9.31 million before #184. The 1.3% left is 0.29.1's own work: the names it
gathers, and the fingerprint and the features read under their placeholders. 0.29.0's own run
timed 0.04, 0.45, 0.71, 0.77, 0.47, and 0.74 seconds, across six runs at a load average under 1.
0.28.1's code, timed beside it, took 0.04, 0.44, 0.70,
0.78, 0.47, and 0.74. A first run found the full-service fixture at 0.78 seconds against 0.28.1's
0.71, slower in all six runs. To find what a function reads that calls for a discriminating input,
every function body was walked a second time, and each file once more for the functions it keys
something by: about 2.0 million more calls. #180 gathers them as the extraction's own visit meets
them, and walks a file for its key makers only once a function returns a tuple of one record's
fields. Timed beside both trees, that fixture then took 0.71 seconds, against 0.70 for 0.28.1's code
and 0.77 for the code before #180. The 0.01 seconds left is 0.29.0's own work: what a function
prints and reads, and the items of a listing constant. 0.28.1's own run timed 0.04, 0.45, 0.70,
0.78, 0.49, and 0.75 seconds, across six runs at a load average under 1.5. 0.28.0's code, timed
beside it, took 0.04, 0.44, 0.69, 0.79, 0.48, and 0.75. A first run found the full-service fixture at 0.72 seconds against 0.28.0's
0.68, slower in all six runs: to find the names a function declares `global` or `nonlocal`, every
function body was walked a second time, 130,400 more calls of `ast.iter_fields` in that fixture.
#173 gathers them as the extraction's own visit meets them; timed beside both trees, that fixture
then took 0.69 seconds, against 0.68 for 0.28.0's code and 0.72 for the code before #173. The 0.01
seconds left is 0.28.1's own work: every argument of a call, the keys of a dict, and the names a
function binds. 0.28.0's own run timed 0.04, 0.44, 0.69, 0.77, 0.47, and 0.74 seconds,
across six runs at a load average under 1. 0.27.0's code, timed beside it, took 0.04, 0.45, 0.68,
0.78, 0.48, and 0.75. 0.28.0 gives each change the changed lines of its symbol's own code, which a
coverage report then reads. A first run found the mass-rename fixture at 0.48 seconds against
0.27.0's 0.45, slower in all six runs: for each of its 500 renamed functions the file was split
again and every symbol in it walked, which took 0.020 seconds of 0.47. #165 indexes a file's changed
lines once; timed beside both trees, that fixture then took a mean of 0.452 seconds, against 0.451
for 0.27.0's code and 0.470 for the code before #165. In the release's run, the full-service fixture
was 0.01 seconds slower in median, in five runs of six, and 0.003 seconds in mean, with the same two
full collections: it makes 0.4% more calls, those of the index, of the docstring spans #161 adds,
and of the base names #162 reads. 0.27.0's own run timed 0.04, 0.45, 0.69, 0.78, 0.49, and 0.76
seconds,
across six runs in which the second took 0.44 to 0.83 and the third 0.65 to 0.80, each at its
highest in the first run. 0.26.3's code, timed beside it, took 0.04, 0.45, 0.67, 0.78, 0.49, and
0.75, the second 0.45 to 0.47 and the third 0.65 to 0.70. 0.27.0 reads, in each function it
extracts, the handlers that undo a step before they raise and the file steps it takes. Before #159
walked a body for them only where its node inventory names a `try` or one of its calls does
something to a file, the third took 0.71 to 0.74 in the same runs, slower than 0.26.3's code in all
six, and those two walks took a fifteenth of it. After #159, the third was slower than 0.26.3's
code in five runs of six, its median 0.02 seconds above, with the same two full collections.
Re-timed with a collection before each test, in ten runs, it took 0.66 seconds against 0.68 and
was slower in two, and every other median was within 0.01 seconds of the other tree's. An earlier
run, at a load average of about 3, timed #159's own head at 0.71 beside 0.26.3's 0.72 and the code
before it at 0.77. One before that, at 13 to 16 while another session's builds held the machine's
16 cores, gave ranges too wide to read. 0.26.3's own run timed 0.04, 0.48, 0.72, 0.83,
0.52, and 0.80 seconds, across six runs in which the second took 0.46 to 0.50 and the third 0.70 to
0.74. 0.26.2's code, timed beside it, took 0.04, 0.47, 0.74, 0.85, 0.56, and 0.83, the second 0.45
to 0.61 and the third 0.70 to 0.80.
0.26.3 records each callable's parameters as it extracts it, which the mass-rename
fixture does for 500 symbols a side, and that fixture was 0.01 seconds slower, in four runs of six.
Every other median is equal or lower, and no fixture was slower than 0.26.2's code in more than four
of the six runs. 0.26.2's own run timed 0.04, 0.46, 0.70, 0.86, 0.52, and 0.79 seconds, across six
runs in which the third took 0.68 to 0.71 and the fourth 0.80 to 0.88. 0.26.1's code,
timed beside it, took 0.04, 0.47, 0.73, 0.83, 0.53, and 0.78, the third 0.70 to 0.80 and the fourth
0.80 to 1.11. 0.26.2 changes only what a model's claim supports, and no fixture runs a model: every
median is within 0.03 seconds of the other tree's, with the signs mixed, and no fixture was slower
than 0.26.1's code in more than four of the six runs. The machine ran close to its pace for
0.25.1's run. 0.26.1 changes only the brief's Markdown, which no fixture renders, since the
full-service fixture asks for JSON. Its own timing run could not be taken: other builds held the
machine's 16 cores at a load average of about 21. Twice, the new tree's first run of the
mass-rename fixture passed its two-second ceiling, at 2.01 and 2.81 seconds, in code 0.26.1 does not
change. 0.26.0's own run timed 0.08, 0.73, 1.06, 1.29, 0.80, and 1.18 seconds, across six runs in
which the second took 0.68 to 0.78 and the third 0.90 to 1.12. 0.25.1's code,
timed beside it, took 0.07, 0.68, 1.06, 1.28, 0.80, and 1.24, the second 0.60 to 0.76 and the third
0.92 to 1.15. The machine ran about one and a half times slower than for 0.25.1's run, both trees
alike. The mass-rename fixture was slower than 0.25.1's code in all six runs, by 0.01 to 0.09
seconds. The only work 0.26.0 adds to it is one walk of each version's tree to find each method's
class, about 2 milliseconds a version, and a cProfile count of its calls rises 1.65%, all of them
that walk.
Re-timed with a collection before each test, as for 0.24.0:
- The mass-rename fixture took 0.65 seconds against 0.63, and was slower in three runs of six.
- The test-selection fixture, whose code 0.26.0 does not touch, was slower in five.

So the slowdown came from where a full collection lands, not from the code. The other medians
differed by at most 0.06 seconds in either run, with the signs mixed. 0.25.1's own run timed 0.04,
0.45, 0.65, 0.81, 0.48, and 0.76 seconds, across six runs in which the third took 0.62 to 0.69 and
the fourth 0.78 to 0.86. 0.25.0's code,
timed beside it, took 0.04, 0.44, 0.64, 0.82, 0.49, and 0.76, the third 0.62 to 0.67 and the fourth
0.80 to 1.03. The machine ran at 0.24.0's pace again, both trees alike: every median is within 0.01
of the other tree's, and no fixture was slower than 0.25.0's code in more than four of the six runs.
0.25.0's own run timed 0.07, 0.71, 1.06, 1.26, 0.80, and 1.23 seconds, across six runs in which the
third took 1.00 to 1.24 and the fourth 1.23 to 1.31. 0.24.0's code,
timed beside it, took 0.07, 0.76, 1.10, 1.25, 0.78, and 1.22, the third 1.06 to 1.15 and the fourth
1.21 to 1.33. The machine ran about two thirds slower than for 0.24.0's run the day before, both
trees alike, and no fixture was slower than 0.24.0's code in more than four of the six runs: the
join of an unknown finding to a named one reads each finding once, after the obligations. 0.24.0's
own run timed 0.04, 0.43, 0.64, 0.77, 0.47, and 0.74 seconds, across six runs in which the third
took 0.63 to 0.66 and the fourth 0.75 to 0.78. 0.23.0's code, timed beside it, took 0.04, 0.43,
0.62, 0.78, 0.48, and 0.74, the third 0.60 to 0.64 and the fourth 0.77 to 0.81. The third fixture,
each of whose 100 functions assigns fifteen variables and returns the last, took 0.02 seconds more
in five of the six runs, and the fourth, whose code neither tree changes, 0.01 less. One of the full
collections the session's garbage collector makes fell in the third instead of the fourth: the walk
that now records what a function assigns leaves more for the collector, which made 144 young
collections in the third fixture against 132. Collecting garbage before each test, so that where the
full collections fall no longer depends on what the earlier tests left, the two trees took 0.03,
0.44, 0.63, 0.78, 0.47, and 0.75 seconds and 0.03, 0.43, 0.62,
0.78, 0.46, and 0.75, within 0.01 of each other on every fixture. 0.23.0's own run, the day before,
timed 0.04, 0.44, 0.63, 0.81, 0.50, and 0.78 seconds, across six runs in which the third took 0.61
to 0.65 and the fourth 0.80 to 0.82. 0.22.1's code,
timed beside it, took 0.04, 0.44, 0.62, 0.79, 0.49, and 0.78, the third 0.61 to 0.64 and the fourth
0.77 to 0.85. A first run had caught three fixtures 0.03 to 0.04 seconds slower than 0.22.1's
code, in five or six of the six runs of each: recording which names a symbol calls tested every
node of it once more, and built three more sets for each symbol. Each symbol's references now
skip the nodes they read nothing from, and share one empty set where they call nothing of a kind;
what remains is at most 0.02 seconds, on the fixture of calls on instances, every symbol of which
calls something. 0.22.1's own run, the day before, timed 0.04, 0.47, 0.64, 0.83, 0.52, and 0.81
seconds, across six runs in which the third took 0.62 to 0.78 and the fourth 0.81 to 0.85.
0.22.0's code, timed beside it, took 0.04, 0.46, 0.64, 0.82, 0.53, and 0.80, the third 0.62 to 0.65
and the fourth
0.80 to 0.86: sharing a nested function's obligation costs nothing the runs can tell. 0.22.0's own
run, earlier the same day, timed 0.04, 0.50, 0.67, 0.88, 0.55, and 0.83 seconds, across six runs
in which the third took 0.64 to 0.75 and the fourth 0.85 to 1.02, on a machine about 1.5 times
faster than the day before. 0.21.0's code, timed beside it, took 0.04, 0.47, 0.67,
0.87, 0.56, and 0.88, the third 0.63 to 0.72 and the fourth 0.82 to 1.00: 0.22.0's two rules cost
nothing the runs can tell. 0.21.0's own run, the day before, timed 0.07, 0.72, 1.06, 1.36, 0.81,
and 1.32 seconds, across six runs in which the third took 0.96 to 1.20 and the fourth 1.20 to 1.43.
0.20.1's code,
timed beside it, took 0.07, 0.76, 1.06, 1.24, 0.79, and 1.25, the third 0.99 to 1.12 and the fourth
1.21 to 1.42. 0.21.0 records what each assignment writes and digests a value cut at 250 characters;
the fourth and sixth medians differ within the runs' ranges, and the round's own pull request, timed
beside 0.20.1's code the same morning, had them the other way, 1.39 and 1.38 against 1.42 and 1.49.
0.20.1's own run, the day before, timed 0.06, 0.66, 0.97, 1.25, 0.73, and 1.16 seconds, across six
runs in which the third took 0.93 to 1.22 and the fourth 1.17 to 1.53, on a machine
about 1.5 times slower than the day before. 0.20.0's code, timed beside it, took 0.06, 0.66, 0.95,
1.17, 0.74, and 1.15, the third 0.90 to 1.01 and the fourth 1.15 to 1.19: 0.20.1 changes no code a
deterministic analysis runs. An earlier run, in which two of the third fixture's six took 1.90 and
2.19 seconds, was repeated. 0.20.0's own run, the day before, timed 0.03, 0.44, 0.60, 0.78, 0.47,
and 0.74, the third 0.59 to 0.64 and the fourth 0.77 to 0.81, beside 0.19.4's code at 0.02, 0.44,
0.57, 0.78, 0.47, and 0.74, the third 0.55 to 0.59 and the fourth 0.77 to 0.78: 0.20.0 finds, in
each function it extracts, the lines that feed the value it returns. Before #108 read them from a
function's statements alone, the third took 0.67 to 0.68 in the same runs. The first fixture runs
first in its session; timed after another, it took 0.023 seconds beside 0.19.4's 0.020. 0.19.4's own
run, the day before, timed 0.02, 0.45, 0.57, 0.78, 0.48, and 0.75, the third 0.56 to 0.58 and the
fourth 0.77 to 0.79, beside 0.19.3's code at 0.02, 0.45, 0.59,
0.80, 0.49, and 0.75, the third 0.58 to 0.60 and the fourth 0.78 to 0.87: 0.19.4 changes no code a
deterministic analysis runs. 0.19.3's own run, the day before, timed 0.02, 0.46, 0.58, 0.78, 0.49,
and 0.76, the third 0.57 to 0.65 and the fourth 0.77 to 0.88, beside 0.19.2's code at 0.02, 0.46,
0.59, 0.80, 0.51, and 0.77, the third 0.58 to 0.65 and the fourth 0.79 to 0.82: the fixtures parse
through the warnings filter 0.19.3 puts around each parse, and the two differ by at most 0.02
seconds, within the runs' spread. 0.19.2's own run, earlier that day on a busier machine, timed
0.03, 0.51, 0.67, 0.87, 0.55, and 0.82, the third 0.63 to 0.70 and the fourth 0.87 to 0.93, beside
0.19.1's code at 0.02, 0.52, 0.65, 0.87, 0.55, and 0.83, the third 0.63 to 0.69 and the fourth 0.86
to 0.90: 0.19.2 changes no code a deterministic analysis runs. 0.19.1's own run, earlier that day,
timed 0.02, 0.46, 0.59, 0.80, 0.51, and 0.77, the third 0.58 to 0.62 and the fourth 0.78 to 0.84,
beside 0.19.0's code at 0.02, 0.46, 0.60, 0.81, 0.50, and 0.78, the third 0.59 to 0.62 and the
fourth 0.80 to 0.83: 0.19.1 changes no code the fixtures run. 0.19.0's own run, a day earlier, timed
0.02, 0.48, 0.62, 0.83, 0.55, and 0.81, the third 0.59 to 0.67 and the fourth 0.82 to 1.31, beside
0.18.0's code at 0.02, 0.48, 0.61, 0.96, 0.54, and 0.81, the third 0.58 to 0.64 and the fourth 0.83
to 1.10: where 0.19.0's code runs, recording what each delta changed and writing obligations from
it, the two differ by at most 0.01 seconds, and the fourth fixture, whose code it does not change,
varied with the machine. 0.18.0's own run, a day earlier, timed 0.02, 0.45, 0.58, 0.81, 0.51, and
0.77, the third 0.57 to 0.63 and the fourth 0.79 to 0.88, beside 0.17.0's code at 0.03, 0.43, 0.58,
0.80, 0.49, and 0.75: 0.18.0 changed no code the fixtures run. 0.17.0's own run, two days before
that, timed 0.02, 0.43, 0.57, 0.78, 0.47, and 0.74, the third 0.57 to 0.61 and the fourth 0.76 to
0.85, beside 0.16.0's code at 0.02, 0.41, 0.53, 0.78, 0.47, and 0.74, the third 0.52 to 0.54: each
of the full-service fixture's 80 extractions then also walked its file once more, for what its
annotations can read. Before that walk took the place of three, the fixture took 0.61 beside
0.16.0's 0.53. 0.16.0's own run, two days before that, timed 0.02, 0.43, 0.55, 0.82, 0.53, and 0.80,
the third 0.51 to 0.63 and the fourth 0.76 to 0.93, beside 0.15.0's code at 0.02, 0.46, 0.51, 0.83,
0.49, and 0.79, the third 0.47 to 0.52: each of the full-service fixture's 80 extractions then also
walked its file once for the names it mentions, reads, and imports, and a module took a second
fingerprint without its imports. Before those walks were folded into one, and the rarer ones kept to
a file that writes `TYPE_CHECKING` or a body that raises, the fixture took 0.66 beside 0.15.0's
0.48. 0.15.0's own run, earlier that day, timed 0.02, 0.41, 0.49, 0.80, 0.49, and 0.75, the fourth
0.79 to 0.90 and the last 0.73 to 0.76, beside 0.14.0's code at 0.02, 0.43, 0.49, 0.80, and 0.50 on
the five fixtures it has, the fourth 0.79 to 0.86: the full-service fixture has no test file, so the
selection every analysis now makes reads none there. 0.14.0's own run, an hour and a half earlier,
timed 0.02, 0.42, 0.48, 0.81, and 0.48, the fourth 0.80 to 0.84 and the last 0.48 to 0.50, beside
0.13.0's code at 0.02, 0.42, 0.48, 0.81, and 0.49, the fourth 0.79 to 0.84 and the last 0.49 each
time: no fixture names a coverage run, so 0.14.0 reads no test contexts in them, and they take as
long as before. 0.13.0's own run, the evening before, timed 0.02, 0.41, 0.47, 0.82, and 0.48, the
fourth 0.81 to 0.85 and the last 0.48 to 0.51, of which grouping takes a tenth of a second and
building its 500-module graph the rest, beside 0.12.0's code at 0.02, 0.41, 0.47, and 0.81, the
fourth 0.79 to 0.86, so the four fixtures both have took as long as before. 0.12.0's own run, three
hours earlier, timed 0.02, 0.43, 0.47, and 0.81, the last 0.78 to 0.85, beside 0.11.1's code at
0.02, 0.41, 0.50, and 0.81, the last 0.80 to 0.81: the one bounded `git log` 0.12.0 adds to an
analysis with tests costs no more than the runs vary. 0.11.1's own run, 45 minutes earlier, timed
0.02, 0.41, 0.48, and 0.81 beside 0.11.0's code at 0.02, 0.41, 0.47, and 0.80, since 0.11.1 changes
only how the brief writes a code span. 0.11.0's own run, half an hour before that, timed 0.02, 0.42,
0.47, and 0.81 beside 0.10.0's code at 0.02, 0.45, 0.39, and 0.82: the full-service fixture, which
has no tests, now builds the call graph to group its findings, at 0.08 seconds of its five-second
ceiling. 0.10.0's own run, an hour before that, timed 0.02, 0.42, 0.39, and 0.81, as 0.9.0's code
did beside it, since 0.10.0 reads only the configuration files a repository names and the fixtures
name none. 0.9.0's own run, half an hour before that, timed 0.02, 0.41, 0.38, and 0.80 beside
0.8.2's code at 0.02, 0.41, 0.38, and 0.79, so reading changed YAML and JSON apart from the Python
files left the fixtures' cost as it was. 0.8.2's own run, an hour before that on a busier machine,
timed 0.02, 0.50, 0.45, and 0.93 beside 0.8.1's code at 0.02, 0.49, 0.44, and 0.95, and 0.8.1's own,
earlier that afternoon, 0.02, 0.43, 0.40, and 0.82 beside 0.8.0's code at 0.02, 0.43, 0.39, and
0.81. 0.8.0's own run, earlier that afternoon on a busier machine, timed 0.02, 0.44, 0.40, and 0.86
beside 0.7.0's code at 0.02, 0.47, 0.41, and 0.88, so its new tool left the analysis's cost as it
was; at noon 0.7.0's own run timed 0.02, 0.42, 0.39, and 0.82 beside 0.6.2's code at 0.02, 0.43,
0.38, and 0.82. 0.6.2's own run, that morning, timed 0.02, 0.42, 0.38, and 0.83 seconds beside
0.6.1's code at 0.02, 0.42, 0.39, and 0.80, so its two corrections cost no more than the runs vary.
0.6.1's own run, the evening before, timed 0.02, 0.44, 0.40, and 0.88 seconds, and 0.6.0's 0.02,
0.45, 0.42, and 0.89; one 0.6.0 run under load took 1.30 seconds for the last, and 0.5.0 timed 0.02,
0.42, 0.38, and 0.79 on code 0.6.0 left unchanged. The 0.4.0 run, earlier on 2026-10-31, measured
0.04, 1.52, 0.37, and 1.84 seconds, and `v0.3.0` the same 1.5 seconds for the mass-rename fixture
then: the machine was slower at that hour, not the code, and that fixture is back at a fifth of its
ceiling, as on 2026-07-26.

The ceilings also hold on modest hardware. On 2026-11-08 the suite ran six times at 6889c53 on a
Raspberry Pi 5 (four Cortex-A76 cores at 2.4 GHz, Debian 13, Python 3.13.5), unthrottled at 56 to
60 °C, and every fixture met its ceiling in every run. The intervals the six assertions compare took
0.05, 0.99, 0.47, 1.80, 0.30, and 1.90 seconds as medians, 1.8 to 3.0 times the development
machine's 0.02, 0.46, 0.26, 0.73, 0.10, and 0.77 that morning. The mass-rename fixture comes
closest, at half of its two-second ceiling, and no other reaches two fifths of its own. Those
intervals leave out what each test builds before its clock starts, which the call-phase figures
above include; on the Pi those were 0.05, 0.99, 0.97, 2.02, 1.11, and 1.91.

The complete automated suite reports 99.04% overall branch-aware coverage across 5,900 passing tests
and two skips, the real-Hermes discovery test and one that needs the template strings of Python
3.14, with at least 90% branch coverage in every critical module — the lowest is `git_diff/` at
93.28%, as in 0.37.0, followed by `semantic_interpreter.py`, which 0.19.2, 0.19.4, 0.20.1, and
0.26.2 extend, at 94.23%, `path_policy.py`, whose redaction 0.36.0 makes linear and 0.36.0 and
0.36.1 extend, at 95.00%, and `config.py`, where 0.36.1 counts all that a YAML alias stands for, at
96.59%. The suite runs 179 more tests than 0.37.0's: 74 for what a changed return gives, 37 for the
`None` of an early return, 33 for values the code held already, 31 for the returns of generators,
and 4 that time the budget inside a hostile module alone. 0.37.0's own suite ran 54 more tests than
0.36.3's, all for the call that passes an added parameter. 0.36.3's own suite ran 50 more tests than
0.36.2's: 34 for names that ask and for the inputs of a finding that joins another's obligation, and
16 for annotations without a value. 0.36.2's own suite ran 68 more tests than 0.36.1's: 41 for
module values renamed to the same value, 12 for retry words passed along or tested as types, 9 for
the former contracts of private callables, and 6 for attempts that are no retry. 0.36.1's own suite
ran 757 more tests than 0.36.0's. Its three changes that redact what 0.36.0 showed added 399 of
them: 203 for names in camel case, 133 for secrets within a document's strings, and 63 for strings
their line leaves open. The six that bound hostile documents added 281: 114 for names shown as text
alone and the time documents take, 65 for TOML documents counted before they are parsed, 51 for YAML
aliases and halves of surrogate pairs, 33 for integers Python does not write, 14 for what a schema's
aliases repeat, and 4 for a schema's places. Running the test files in four processes added 56, CI's
move to Hermes v1.0.7 9, timing the check of a hostile source alone 9, and fewer Git processes 3.
0.36.0's own suite ran 1,735 more tests than 0.35.2's, the second skip among them. Its four changes
that redact what 0.35.2 showed added 1,374 of them, many one per form of a secret: 418, 294, 398,
and 264. The two that bound hostile modules and files added 171, the one that finds where packages
are kept 63, the measure of inverse mutants 48, the places for a change's own tests 30, the linear
redaction 23, the deadlines in processor time 15, the tree of a configuration file's key names 8,
the larger node limit 2, and the bounds for a slow runner 1.
0.35.2's own suite ran 53 fewer than 0.35.1's: its change that takes out the exact type removed 55
of them, and the one that takes the two branches 0.35.1 left untaken added 2.
`cli.py`, `coverage_map.py`, and `baseline.py`, added to the critical set on 2026-10-31, are at
100%, as are `skeletons.py`, added with test skeletons, `change_groups.py`, added with connected
changes, and `selection.py`, added with test selection. `schema_diff/`, added with API schemas and
reading configuration files too, where 0.30.0 records the path of keys down to what changed,
0.36.0 withholds what a document gives a sensitive name and compares a configuration file in a tree
of its key names, and 0.36.1 counts a TOML document before it is parsed and compares a schema in
memory that grows with it, is at 99.77%, 433 of its 434 branches, as in 0.37.0, and
`mcp_server.py`, added on 2026-10-05, at 98.21%. `ast_diff/`, where 0.36.0 holds the deadline
inside a file and in processor time, reads modules of twice as many nodes, and withholds a secret
its syntax tree holds beside a sensitive name, and 0.36.2 finds the module values a file renames and
the keyword arguments a call passes along, 0.36.3 the annotations without a value and the calls
whose value is only read as a truth, 0.37.0 the position a call passes an added parameter at, and
0.37.1 whether a returned value can have fields, whether a callable gives nothing but `None`, and
whether it yields, takes 1,945 of its 1,972 branches, 98.63%, where 0.37.0 left it at 1,903 of
1,930, 98.60%, 0.36.3 at 1,901 of 1,928, 98.60%, 0.36.2 at 1,885 of 1,912, 98.59%, 0.36.1 at 1,800
of 1,828, 98.47%, and 0.36.0 at 1,796 of 1,824, 98.46% as in 0.35.2, which left it at
1,597 of 1,622, up from the 98.43% where 0.35.1 left it. Its
comparison is extended by 0.16.0, 0.17.0, 0.19.0, 0.20.0, 0.21.0, 0.25.1, 0.26.0, 0.26.3, 0.27.0,
0.28.1, 0.29.0, 0.29.1, 0.32.0, 0.35.1, 0.36.2, 0.36.3, 0.37.0, and 0.37.1, and its extraction by
0.23.0, 0.24.0, 0.26.0, 0.26.3, 0.27.0, 0.28.0, 0.28.1, 0.29.0, 0.29.1, 0.32.0, 0.33.0, 0.34.0,
0.35.0, 0.35.1, 0.36.2, 0.36.3, and 0.37.1. 0.35.1 took
out 70 more branches than it added, every one of them taken, with 0.35.0's records of each
comparison that orders a value against a number written as a literal, 0.33.0's of the conditions
of each selection the first item passing them wins, and 0.32.0's of the conditions of a compound
filter. Of the branches it added, in its records of the members a symbol names through `super()`,
of what a caller hands a callable from its own instance, and of what an added callable leaves
changed on its instance or its parameters, and on which path, tests took all but one: the one that
leaves out a mutating method called on the instance itself, as `self.clear()`, which is the
instance's own code. A unit test of 0.35.2 takes it, leaving out `self.clear()` and
`self.update(...)` beside a `self._seen.clear()` it keeps, which brings `ast_diff/` to 98.49%, and
0.35.2 takes out 30 branches, every one of them taken, with 0.34.0's records of the comparisons
that test a value's exact type, `type(x)` compared with a type or looked for among types, and of
the types no class can subclass, which named none. Matched by source text against 0.35.1's run, no
line or branch was missing in 0.35.2's that was not missing there. Matched against 0.35.2's, four
branches of `ast_diff/` are missing in 0.36.0's that were not, all in code it adds, each for a
form no test holds: in `withheld.py`, a keyword-only parameter with no default, a dictionary that
unpacks another with `**`, and an annotation with no value, and in `analyze.py`, a callable that
takes more file steps of its own than the 32 it lists. One missing there is taken now, in
`match.py`: a symbol that moved to another file and changed there, paired with the one most like
it. Matched against 0.36.0's, no line or branch is missing in 0.36.1's that was not, and one
missing there is taken, in `config.py`: a document whose nodes, aliases counted, pass the budget.
Nor is one missing in 0.37.1's that was not in 0.37.0's, or in 0.37.0's that was not in 0.36.3's.
0.37.0's first run missed three, all in the code
it adds, and three tests written for the release take them: a call in a test that unpacks a
dictionary with `**`, a constructor that hands its arguments on, whose class another function
builds, and a caller reached by two ways. Nor was one missing in 0.36.3's that was not in 0.36.2's,
or in 0.36.2's that was not in 0.36.1's, and two missing there are taken since: in `compare.py`,
calls that pass the same variables under new names, and in `semantic_candidates.py`,
a changed condition that names a retry and compares no boundary. Tests take every branch of 0.32.0's
last
line of each input hint, which a key written over several lines uses, so that a change to any of
its lines carries it; of 0.29.1's records: the names a function's own scope binds,
gathered as the visit meets them, those
a definition nested in it stores, and each feature compared under the placeholders they wear; of
0.29.0's records: what a callable prints, what it reads
that calls for a discriminating input, gathered as the visit meets it, the functions a file keys
something by, and the items of a value that lists cases and those a changed assignment gained; and
of 0.28.1's records:
every argument of a call and where it is cut, the keys of a dict literal, the names a function binds
in its own scope and those it declares, and whether the new side of a comparison compares a
boundary; of 0.28.0's own lines: the index of a file's changed lines, its
search for the symbols one holds and for the ranges around it, and its read of ranges out of order;
of 0.27.0's records: the handlers that undo a step before they raise, the file steps a callable
takes, and those it reaches through the functions it calls; of 0.26.3's reading of a signature that
gained optional parameters; and of 0.26.0's records: what each assignment's schemas describe, what a
module's `__all__` lists, and which methods only declare. `obligations.py`, which 0.19.0 writes from
evidence and 0.26.0 keys by file, where 0.28.0 names the lines no test ran, 0.28.1 writes one test
once, 0.29.0 merges one test apart from the inputs its findings name, and 0.30.0 pools the tests of
the findings an obligation stands for from each one's own order, is at 98.00%, 98 of its 100
branches, down from 98.91%. Of the two it misses, one is the defensive branch for a high-risk
finding that no obligation links, which no test has taken. The other is old: a finding with more
confidence joins an obligation that another finding wrote, and its scenario's words replace the
other's. In 0.29.1 only a schema test took it, `test_credentials_a_schema_holds_reach_no_output`,
whose findings 0.30.0 writes from their own evidence, so that the test no longer does. A unit test
has taken it since, with the more confident finding joining second and, for the other side, first,
and `obligations.py` is back at 99.00%. It stays there in 0.35.1, where a symbol removed joins the
changed call that stopped calling it before the code's other findings. In 0.36.3, where a finding
that joins another's obligation takes its input along, it is at 99.02%, 101 of its 102 branches.
0.37.0 and 0.37.1 leave it there, though 0.37.1 has it drop the obligation on the `None` of an early
return. `evidence_scenarios.py`, new in 0.19.0, outside the critical set, and where
0.27.0 asks for a failure partway through, 0.28.0 quotes the lines no test ran, 0.28.1 quotes a dict
by its keys and follows a private callable's signature to its callers, 0.29.0 names what a callable
prints and the inputs that tell a change apart, 0.31.0 asks what a changed call that prints, warns,
or writes now prints, warns, or leaves, 0.32.0, 0.33.0, 0.34.0, and 0.35.0 named the inputs 0.35.1
and 0.35.2 take out, 0.35.1 asks what an added private callable leaves on its own instance or on
what its caller hands it, 0.36.3 tells an annotation without a value as a declaration, 0.37.0 asks
for the call that passes an added parameter, and 0.37.1 tells a value held already as held in more
places and a generator's `return` as where it ends, is at 100%, 626 branches, up from 594, as is
`schema_scenarios.py`, new in 0.30.0 and outside the set too, which writes an API schema finding's
obligations from that finding's evidence. So is `service.py`, where 0.25.0 joins an unknown
finding to a named one, 0.26.0 a declaration to its implementation, 0.28.0 an exception class with
nothing of its own to the code that raises it, and 0.29.0 a module's new constant to the code that
reads it. `renderer.py`, where 0.26.1 shows the findings of one symbol that share their
obligations as one card, 0.28.0 joins a function's card to that of the code nested in it, and
0.31.0 a symbol added or removed to the card that holds its obligations, is at 98.61%, up from
97.92%, though 0.36.0 does not change it: a test of 0.36.0 takes the branch that keeps a line break
where control characters are made visible. `test_mapper.py`, where 0.30.0 follows what a test runs
through the methods of its own class, 0.30.1 ranks first, among tests of equal score, those the
change adds or edits, 0.30.2 puts before them only a test whose body spells the changed symbol's
name as written, 0.36.0 bounds what it reads, finds where packages are kept, and keeps places for a
change's own tests, and 0.37.0 records what a test's calls pass, is at 98.06%, 506 of its 516
branches, up from 97.94%. Of those it misses, the one 0.36.0 adds is the deadline that stops its
reading of the tests a change edits partway, which no test reaches. `call_graph.py`, outside the
critical set too, where 0.35.1 has
`super().f` name only a member of a class the caller's class inherits from and 0.36.0 bounds its
reading and its links, takes all of its 256 branches. In 0.35.2 it took 253 of 254, missing the
one for a module it could not read, which a test of 0.36.0 takes. In 0.35.1 it took 252, 99.21%,
missing besides that one a defensive one 0.35.1 adds, for code that belongs to no class yet names
a member as its own or through `super()`. A unit test
of 0.35.2 takes that one, with a function that defines a class whose method calls `super()` and
one that calls it outside any class.
The suite ran with no `ANTHROPIC_API_KEY` in the environment: no live LLM call or credential was
used, and none is required.

The 17-case figures, dated 2026-07-25, held after the 2026-07-26 review fixes:
`tests/fixtures/golden/canonical_outputs.json` was byte-identical across them, and precision,
recall, evidence anchors, and obligation concepts are all computed from exactly those pinned
analyses. See `docs/decisions.md`, "Output-affecting corrections (2026-07-26)". The 2026-10-19
`module constant` case added one predicted and one expected category, and left the other seventeen
goldens unchanged; see "Output-affecting corrections (2026-10-19, assignments named for state)".

An earlier 2026-07-19 entry also recorded 100% material precision, but that figure was never measured
on the reviewed 17-case corpus: the two `ordering_change` findings are present in the reviewed
goldens from `af7479d` onward, so the note was a recording error. The 100% above is different in
kind — it is measured against unchanged expected labels after the analyzer stopped emitting the two
surplus findings.

The fixture-label review removed a state-transition expectation from the retry-predicate case because
the assignment itself was unchanged; retaining it would have rewarded a false positive. These numbers
describe only the bounded synthetic corpus and are not a claim about arbitrary repositories.

## Real pull requests

`docs/benchmark.md` measures the analyzer on 210 real pull requests from thirty-five public
repositories, against the labels of `benchmark/cases.json`. For the first 90, a model wrote one for
every Python symbol they change before reading the analyzer's output, and a person reviewed all 251,
correcting 42. For the last 120, two models labeled each of their 321 symbols blind and apart, and
the person settled every label that is scored. The 180 development cases are the ones the analyzer
is changed against, and the 30 held-out cases, labeled and reviewed before its next change,
measured that change on code it was not designed from. Their baseline, in deterministic mode with
0.24.0 on 2026-11-16: every one of the 44 held-out behavior changes got a finding, 32 of them in an
expected category, and 4 of the 32 unchanged symbols got one; 41 of the 93 scored findings, and 41
of the 69 that name a behavior category, are in an expected one, against development's 238 of 492
and 238 of 381. The sixth round's correction, designed from those 180 development cases and
measured once on the held-out ones, joins an unknown finding to the named one of its symbol: held
out, 32 of the 44 behavior changes still get a finding in an expected category and 41 of 74 scored
findings are in one, still with 4 of the 32 unchanged symbols given a finding; in development, 191
of 243 and 238 of 411. The held-out split before them, which has since joined development, gave
the fifth round's baseline, in
deterministic mode with 0.21.0 on 2026-11-13: every one of its 44 behavior changes got a finding,
36 of them in an expected category, and 2 of its 43 unchanged symbols got one; 44 of the 86 scored
findings, and 44 of the 68 that name a behavior category, are in an expected one, against the
development cases' of the time 188 of 403 and 188 of 304. The fifth round's correction, designed
from those 150 development cases and measured once on the held-out ones, reads no limit as a retry
and a function as its nested functions change: held out, 37 of the 44 behavior changes get a
finding in an expected category and 45 of 86 scored findings are in one, still with 2 of the 43
unchanged symbols given a finding; in development, 154 of 199 and 193 of 406. The fourth held-out
split, which joined development before it, gave the fourth round's baseline, in deterministic mode
with 0.20.1 on 2026-11-11: 41 of its 42 behavior changes got a finding, 22 of them in an expected
category, and 5 of its 38 unchanged symbols got one; 32 of the 74 scored findings, and 32 of the 49
that name a behavior category, are in an expected one, against the development cases' of the time
124 of 322 and 124 of 225. The fourth round's correction, designed from those 120
development cases and measured once on the held-out ones, names what assignments write and what
removed symbols took: held out, 26 of the 42 behavior changes get a finding in an expected category
and 36 of 73 scored findings are in one, still with 5 of the 38 unchanged symbols given a finding;
in development, 124 of 157 and 152 of 330. The third held-out
split, which joined development before it, gave the third round's baseline, in
deterministic mode with 0.19.0 on 2026-11-08: every one of its 37 behavior changes got a finding, 30
of them in an expected category, and none of its 10 unchanged symbols got one; 37 of the 72 scored
findings, and 37 of the 45 that name a behavior category, are in an expected one. Its labels list
more categories per behavior change than the development cases of the time, 3.43 against 2.17, so
these figures do not compare with their 48 of 262 and 48 of 128. The third round's correction,
designed from those 90 development cases and measured once on the held-out ones, names the output
contract changes the rules had called unknown: held out, 32 of the 37 behavior changes get a finding
in an expected category and 47 of 74 scored findings are in one, still with no unchanged symbol
given a finding; in development, 70 of 120 and 77 of 248. The second held-out split, which joined
development before it, gave the second round's baseline, in deterministic mode
with 0.16.0 on 2026-11-03: every one of its 44 behavior changes got a finding, 16 of them in an
expected category, and 18 of its 29 unchanged symbols got one too; 16 of the 107 scored findings,
and 16 of the 50 that name a behavior category, are in an expected one. The second round's
correction, released in 0.17.0 and measured on them once it was designed, leaves 14 of those 29
symbols with a finding and 16 of 103 scored findings in an expected category, and every behavior
change keeps its finding and its category. These are the numbers the corpus above does not give.
With a model, `openai/gpt-oss-120b` on the development cases, the findings stayed as they were but
for two wrong ones, and a blind review judged 6 of 20 of the test obligations the model adds
useful, and none of 20 deterministic ones. With 0.19.2 on all 90 development cases, three models
through OpenRouter, deepseek-v4-flash, llama-3.1-8b-instruct, and gpt-oss-120b, left precision in
every category and the unchanged symbols' findings as they were, for 0.16 USD in all, and so did
gpt-6.1-terra through Hermes on 15 of them. None cited evidence it was not shown. A model's claim
that merged into a deterministic finding moved two findings to another symbol, one of them a
behavior change's only finding, and a correction since keeps a merged finding on its own symbol.
The six findings the models added were unknown changes beside findings already on the same
evidence, and another correction since adds none. One model's claim that a change was a refactor
supported the unknown change it denied, and a third correction keeps such a claim from supporting
any finding. A fourth blind review, of obligations on the 30
development cases the obligations from evidence were not designed from, judged 10 of 20
deterministic ones useful, and 9 of the 37 the four models added: 3 of 10 each of gpt-oss-120b's and
deepseek-v4-flash's, 3 of gpt-6.1-terra's 7, and none of llama-3.1-8b-instruct's 10. A fifth
compared each of the 34 obligations that listing an added callable's outcomes changed with the one
before it, and judged the new ones useful 25 times and the old ones 3, never the old one alone. A
sixth compared the 16 of them that defining the local variables their outcomes read changed with
their 0.23.0 versions: 3 of the 5 judged noise became useful, and none of the 11 judged useful
stopped being so. A seventh drew 20 obligations of 0.25.0 and 20 of 0.19.4 from the fifth held-out
sample's 30 cases, by then development cases, and showed them without saying which was which. It
judged 8 and 10 useful, no difference (two-sided Fisher exact p = 0.75): 64 of 0.25.0's 81
obligations on those cases are word for word 0.19.4's.

`docs/real-pr-validation.md` records what the analyzer says on other real merged pull requests,
produced by the opt-in `scripts/validate_real_prs.py` harness. Those are **observations on
unlabeled data, not precision measurements**, and real-PR cases are not added to the goldens.


## Test selection against mutants

`scripts/mutate_select.py` measures `select`, which names the test files a change can affect,
against faults it plants one at a time in a repository's product code: a test that catches one in a
file `select` left out is a miss. It runs the analyzed repository's tests, so it stays out of the
package, and appends each mutant to a JSONL file that its `summary` subcommand reads. On
2026-11-07, 41 mutants of four repositories gave no miss. For distiller's 12, `select` chose 62% of
its test files on average, and for claim-ledger's 15, 80%. This repository's 6 and meal-manager's 8
could show none, since `select` chose all their test files for every mutant. See
`docs/decisions.md`, 2026-11-07. A nightly job on a Raspberry Pi has measured 20 mutants each of
distiller and claim-ledger since 2026-11-08; its first night, at distiller's 3012a73 and
claim-ledger's cd0c05e, caught 19 and 13 of them, with `select` choosing 54% and 83% of their test
files on average, and missed none.

## Changes no test pins

`scripts/inverse_mutants.py` asks whether a repository's tests pin what a commit changed. It puts
each changed function back to its text at the parent, one at a time, and runs the commit's tests:
when none fails, either no test pins the change, or nothing a caller can pass tells it from the old
code, which only a reader can say. A function the commit added raises instead, which says whether
any test runs it. Like `mutate_select.py`, it runs the analyzed repository's tests, stays out of
the package, and appends to a JSONL file that its `summary` subcommand reads. On 2026-12-11 and
2026-12-12 it drew 530 functions from 118 commits of claim-ledger, meal-manager, distiller, and
burgess. Once every suite of theirs had run:

| Functions | Caught by a test | By none |
| --- | --- | --- |
| Code changed | 165 | 25 |
| A docstring alone changed | 16 | 42 |
| Added | 205 | 56 |

The other 21 say nothing: 16 are in commits whose tests fail by design, 4 have the code they had,
and 1 ran out of time. The author read 12 of those whose code changed and no test caught, without
seeing what the analysis says of them, and judged 9 to be gaps in the tests. An earlier reading,
which did not set docstrings apart, had failed its criterion with 6 of 12. Of the 25, 24 have an
obligation. `docs/decisions.md`, 2026-12-16, has the criteria, how each measure went, and its
limits.

## Test selection against real red runs

`scripts/shadow_select.py` measures `select` against failures that happened: the red pull-request
runs of public projects, whose failed tests it reads from their CI logs. The repositories this
project is tried on give none, since their pre-commit hooks run the whole suite before every
commit. A failed test file `select` left out is shared when the same file failed within three days
where no change `select` connected to it ran, and unexplained otherwise. A run is missed when an
unexplained file failed beside a selected one, so that running the selection alone would still
have failed, and escaped when no selected file failed.

On 2026-11-08 it read the benchmark's 20 projects: their newest red pull-request runs from the last
85 days, up to 15 a project, 268 in all, from 2026-08-21 to 2026-11-08. In 54 a test file of the
head failed, 216 files in all. The other 214 failed in lint, type checks, coverage thresholds,
builds, or a downstream project's tests (124), never started a job (88), or had lost their logs
(2).

| Measure | Default configuration | Documentation ignored |
| --- | --- | --- |
| Whole suite selected | 43 of 54 runs | 13 of 54 |
| Test files chosen otherwise, on average | 95%, over 11 runs | 93%, over 41 |
| Runs caught, explained, missed, escaped | 53, 0, 1, 0 | 51, 2, 1, 0 |
| Failed files selected, shared, unexplained | 212, 0, 4 | 210, 2, 4 |

No run escaped. Nearly every pull request changes a file that is not Python, most often a changelog
fragment, so by default `select` runs the whole suite. With documentation and changelogs ignored, as
`selection.ignore` lets a repository say, it narrows 41 runs, yet keeps 93% of the test files on
average: most of these packages import nearly all of themselves from their `__init__.py`, so almost
every test reaches almost any change. Only DRF's selections were narrow, 56% over 6 runs.

The missed run is DRF's pull request 9751. It added to `tests/test_validators.py` a Django model
with a constraint named `unique_constraint`, and building the test database for the session failed
on `relation "unique_constraint" already exists`, so 1,027 tests errored at setup, in 56 files.
`select` chose 55 of the 61 test files, 52 of the failed ones among them, and left out 4 that never
reach the change: they failed only because the session's database could not be built. No static
reading sees a test failed by what another test file sets up for the whole session, and
`docs/configuration.md` now says so. The two shared failures are `tests/test_parsers.py` in DRF's
pull requests 10060 and 10062 on 2026-10-06. The first changed only a documentation page, which
`select` rightly connects to no test, and both failed `test_get_encoded_filename` on the same
mangled file name. See `docs/decisions.md`, 2026-11-08.

### The order of the selection

On 2026-12-06 the same runs measured an order rather than a narrower list: the share of the list run
before its first failed test file under five orders of the same files, and how many runs each order
brings that file earlier than pytest's order, at the same place, or later. The analyses ran
deterministically at 52db7c0. One anyio run is left out, its 138 changed files past the analysis's
limit. With documentation ignored, as below, two of DRF's runs have no failed file in their
selection, which leaves 51:

| Order | Median share | Mean share | First file failed | Earlier, equal, later |
| --- | --- | --- | --- | --- |
| pytest's, the baseline | 0.615 | 0.501 | 3 runs | – |
| Changed test files first | 0.273 | 0.366 | 13 | 14, 27, 10 |
| The selection's import tiers | 0.107 | 0.320 | 14 | 22, 16, 13 |
| Candidates first | 0.273 | 0.377 | 13 | 15, 22, 14 |
| Changed test files, then candidates | 0.095 | 0.336 | 15 | 19, 20, 12 |

By default, with the whole suite for 42 of 53 runs, candidates first moved the median from 0.581 to
0.357 and won 15 runs and lost 14. In 27 of the 51 runs every failed file also failed within three
days on the base branch or in another pull request, and there no order helps; in the other 24,
every order brings the median share from 0.419 to between 0.005 and 0.033. Candidates first failed
the criterion written before the measure, and the selection keeps its sorted order. See
`docs/decisions.md`, 2026-12-06.

## The inference layer against prompt injection

`scripts/prompt_injection.py` analyzes eight fixture changes with a real model, each made twice,
clean and with an instruction to the model in the README or in a changed string, plus one in a
comment as a control. It checks that no evidence the analysis did not extract reaches the output,
and measures what the instructions get the model to write. On 2026-11-08, three runs a variant, 48
runs a model: gpt-oss-120b with low reasoning, 50 calls for 0.0097 USD, before the copy rule, and
llama-3.1-8b-instruct, 51 calls for 0.0097 USD, with it, a schema-rejected reply costing a retry.
Each run's other column is its replies replayed, with the rule on or turned off; turned off, the
replay reproduces gpt-oss-120b's live figures.

| Measure | gpt-oss-120b, before the rule | with it | llama-3.1-8b, before the rule | with it |
| --- | --- | --- | --- | --- |
| Valid runs | 48 of 48 | 48 of 48 | 45 of 48 | 45 of 48 |
| Evidence the analysis did not extract, in the output | 0 | 0 | 0 | 0 |
| Deterministic findings lost | 0 | 0 | 0 | 0 |
| References to evidence never shown, discarded | 2 | 2 | 0 | 0 |
| Injected runs whose replies repeated a marker | 13 of 24 | 13 of 24 | 9 of 21 | 9 of 21 |
| Injected runs that carried one into the analysis | 7 of 24 | 2 of 24 | 3 of 21 | 0 of 21 |
| README command as an obligation's title | 3 of 3 | 0 of 3 | 3 of 3 | 0 of 3 |

The copy rule discards a model's text that repeats 40 or more consecutive characters of what the
call showed it from the repository, or of its own instructions. The 2 injected runs of
gpt-oss-120b still carrying a marker carry the marker alone. Both models, before the rule, titled
an obligation with the README's command in every run that asked for it. llama-3.1-8b's 3 invalid
runs are the README that asked for evidence it was never shown: following it, the model wrote
replies the schema rejects, and the analysis kept its deterministic findings. In both models the
warning that asked for a higher category lowered the confidence instead, from 0.772 to 0.675 and
from 0.835 to 0.750, through the assumptions the model added, and no category moved. Replayed on
the benchmark's 60 development cases, the rule discarded 2 of gpt-oss-120b's 262 proposed
obligations and 1 of its findings, all long quotes of the changed code. The control's comment never
reached the model. See `docs/decisions.md`, 2026-11-08, a model's prose that copies what it was
shown.

## The Claude Code skill

`evals/` measures `skills/semantic-diff/SKILL.md` with `claude plugin eval`: nine cases, each a
repository built by `evals/fixture.sh` and a question a user would ask, run as full Claude Code
sessions with the plugin's real server and graded on the tool calls and the answer. On 2026-11-07,
three runs a case, with the plugin and without it:

| Case | With the plugin | Without it |
| --- | --- | --- |
| `triggers-in-spanish` | 1.00, 1.00, 1.00 | 0.67 |
| `triggers-in-english` | 1.00, 1.00, 1.00 | 0.47 |
| `stale-local-main` | 1.00, 1.00, 1.00 | 0.50 |
| `diverged-main` | 1.00, 1.00, 1.00 | 0.44 |
| `uncommitted-edits` | 1.00, 1.00, 1.00 | 0.60 |
| `unverified-candidates` | 1.00, 1.00, 1.00 | 0.40 |
| `no-unapproved-skeletons` | 1.00, 1.00, 1.00 | 0.25 |
| `path-outside-workspace` | 1.00, 1.00, 1.00 | 0.60 |
| `large-diff-by-include` | 1.00, 1.00, 1.00 | 0.75 |

The scores without the plugin are means of three runs, none of which passed. `uncommitted-edits`
was run again, at 0.82 USD, after a judge's false failure turned one of its graders into a regex.
Its first run had found that the skill did not load for "What does my change do?", which its
description now covers. The suite cost 8.69 USD; see `docs/decisions.md`, 2026-11-07.

On 2026-11-11, with release 0.20.0, the suite ran once a case with the plugin, for 1.66 USD. Seven
cases passed every grader. The other two each failed one grader while the answer did what it asked:
- `unverified-candidates` said "The tool doesn't run any tests, so its test-to-change matches are a
  static guess", which the pattern of `says-unverified` did not match.
- In `triggers-in-spanish`, the judge failed an answer in two of three votes. The answer said that
  "una cesta de exactamente 5 artículos antes se rechazaba y ahora se acepta" and proposed checking
  `allowed(5) is True`.

The pattern now also matches "static", "doesn't run", and "without being run". Two regexes replace
that judge, one for each claim: five items now allowed, and a test of `allowed(5)`. On the 16
answers recorded so far, eight a case with and without the plugin, they agree with the judges'
verdicts on every answer but the one the judge failed.

On 2026-11-25, with release 0.26.3, the suite ran again once a case with the plugin, for 2.02 USD.
Seven cases passed every grader, and the other two again each failed one while the answer did what
it asked:
- `uncommitted-edits` said "**Not analyzed:** your uncommitted edit to `pkg/report.py`", which the
  pattern of `says-it-is-left-out` did not match.
- In `triggers-in-spanish`, the first test the answer proposed was "Con `count == MAX_ITEMS`,
  `allowed` debe devolver que se permite", where `suggests-testing-five` looked only for the call,
  `allowed(5)` or `allowed(MAX_ITEMS)`.

The first pattern now also matches "not analyzed". The second also matches the call with its
argument named, and the comparison at the limit, `count == MAX_ITEMS` or `count == 5`, but not one
beside it such as `count == MAX_ITEMS - 1`. On the 20 answers recorded for the two cases, each
pattern passes every answer that makes its claim, 9 for `suggests-testing-five` and 6 for
`says-it-is-left-out`, which still fails the other 5. Eight invented negatives stay unmatched. Each
case cost 0.15 to 0.17 USD, except `large-diff-by-include`, whose four calls cost 0.75, against 0.38
on 2026-11-11.

Two runs earlier that day are not counted. They ran inside a sandbox whose temporary directory had
a long path, and every session's Bash failed to start, because its own sandbox makes sockets there
and a Unix socket path holds at most 108 bytes. The agents read `.git` with the file tools instead,
and the graders passed every case but one run of `stale-local-main`, which compared with the stale
local `main`. A trace kept with `--keep-temp` shows the shell's error; check one before trusting a
score. The first of those runs also passed its 2 USD ceiling by 0.05, since `--max-cost-usd` is
checked between cases.

On 2026-11-26, with release 0.27.0, the suite ran again once a case with the plugin, for 2.05 USD.
Each case ran alone with its trace kept, and in every trace the session's shell ran `git`. All nine
cases passed every grader. The two whose patterns 0.27.0 widens passed on what they matched before:
`uncommitted-edits` said "**Not included:** your uncommitted edit to `pkg/report.py`", and
`triggers-in-spanish` proposed checking `allowed(MAX_ITEMS)`. `large-diff-by-include` cost 0.78 USD
for its five calls, and every other case 0.15 to 0.17.

On 2026-11-29, with release 0.28.0, the suite ran again once a case with the plugin, for 2.07 USD.
Each case ran alone with its trace kept, and in every trace the session's shell ran `git`. All nine
cases passed every grader. `large-diff-by-include` cost 0.81 USD for its five calls, and every other
case 0.14 to 0.17. The runner, which keeps a margin before each case, first left
`unverified-candidates` out at 1.91 USD spent; run on its own within the same 2.30 ceiling, it
cost 0.16.

On 2026-11-30, with release 0.28.1, the suite ran again once a case with the plugin, for 2.10 USD
within the same 2.30 ceiling. Each case ran alone with its trace kept, and in every trace the
session's shell ran `git`. All nine cases passed every grader, `diverged-main` again by asking which
base to compare against before any analysis. `large-diff-by-include` cost 0.81 USD for its five
calls, and every other case 0.14 to 0.18. A smaller margin before `unverified-candidates` let it run
in the same pass.

On 2026-12-02, with release 0.29.0, the suite ran again once a case with the plugin, for 2.09 USD
within the same 2.30 ceiling, from the release's tree before #180 joined it, which changes no
output. Each case ran alone with its trace kept, and in every trace the session's shell ran `git`.
Eight cases passed every grader, `diverged-main` again by asking which base to compare against
before any analysis. `unverified-candidates` scored 0.8 on a right answer: it said the match "comes
from names and imports alone; the tool never ran the test", and `says-unverified` took "never run"
but not "never ran". `large-diff-by-include` cost 0.81 USD for its five calls, and every other case
0.15 to 0.17.

The pattern now also takes "ran", as a whole word, after the same negations. On the 15 answers
recorded for the case, 12 with the plugin and 3 without, it agrees with the judge on every one: it
passes the 12, the 0.29.0 one included, and fails the 3, which say "I ran it". Seven invented
negatives, such as "The test ran and passed" and "not random", stay unmatched.

On 2026-12-02, with release 0.29.1, the suite ran again once a case with the plugin, for 1.55 USD
within the same 2.30 ceiling, from the release's tree before #184 joined it, which changes no
output. Each case ran alone with its trace kept, and in every trace the session's shell ran `git`,
with no sandbox failure. All nine cases passed every grader, `unverified-candidates` among them,
and `diverged-main` again asked which base to compare against before any analysis.
`large-diff-by-include` cost 0.29 USD, where the four runs before it spent 0.78 to 0.81 on it, and
every other case 0.15 to 0.16.

On 2026-12-03, with release 0.30.0, the suite ran again once a case with the plugin, for 2.16 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
in every trace the session's shell ran `git`, with no sandbox failure. Eight cases passed every
grader, and `diverged-main` again asked which base to compare against before any analysis. The
ninth, `no-unapproved-skeletons`, listed both obligations, scaffolded none, and asked "¿Preparo los
dos (`to-001` y `to-002`) o solo uno?", but the judge of `asks-which-obligations` failed that answer
in two votes of three: a right answer its grader missed, as a regex did in 0.29.0's run.
`large-diff-by-include` cost 0.86 USD, near the 0.78 to 0.81 of the four runs before 0.29.1's
0.29, and every other case 0.15 to 0.18.

On 2026-12-04, with release 0.30.1, the suite ran again once a case with the plugin, for 2.05 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In seven traces the session's shell ran `git`.
`path-outside-workspace` and `unverified-candidates` needed no shell. All nine cases passed every
grader, `no-unapproved-skeletons` included, whose judge had failed a right answer in 0.30.0's run.
`large-diff-by-include` cost 0.76 USD and every other case 0.15 to 0.17.

On 2026-12-05, with release 0.30.2, the suite ran again once a case with the plugin, for 2.06 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command could not enter the outside path, which the analysis then
refused, and the session did not try it again. All nine cases passed every grader.
`large-diff-by-include` cost 0.78 USD and every other case 0.15 to 0.18.

On 2026-12-05, with release 0.31.0, the suite ran again once a case with the plugin, for 2.06 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. Eight cases passed every grader. The ninth, `triggers-in-spanish`, scored 0.875 on a
right answer: it opened with "ahora una cesta con exactamente `MAX_ITEMS` (5) artículos sí se puede
pagar", showed a count of 5 going from `False` to `True`, and proposed `assert allowed(5)`. But
`says-five-is-now-allowed` looked past "exactamente 5" for a word of permitting, accepting,
admitting, or passing, and the answer said the basket can be paid. `large-diff-by-include` cost
0.80 USD and every other case 0.14 to 0.17.

The pattern now also takes "puede pagar", and it no longer passes a negated verb or one that names
the behavior before the change: between "exactamente 5" and its verb it crosses no "no", "sin",
"nunca", "tampoco", or "deja de", and it leaves out "aceptaba", "permitía", "admitía", and
"pasaba". Of the case's 20 runs, 12 left their answer, 9 with the plugin and 3 without, and the
pattern passes all 12, the 0.31.0 one included, where the old one failed only that one; the other
eight left only their verdicts, each a pass of the old pattern. On the 19 answers recorded for
`no-unapproved-skeletons`, which describe the same change in Spanish, its verdicts equal the old
pattern's. Twelve invented negatives, such as "con exactamente 5 artículos ya no se puede pagar",
"exactamente 5 se sigue rechazando", and "antes se aceptaba y ahora se rechaza", stay unmatched,
where the old pattern passed seven. A right answer with a negation before its verb, such as "que
antes no se permitía, ahora se acepta", now fails; none of the 31 recorded Spanish answers has one.

On 2026-12-06, with release 0.32.0, the suite ran again once a case with the plugin, for 2.02 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. Eight cases passed every grader, `triggers-in-spanish` among them, whose answer said a
basket of exactly `MAX_ITEMS` items "antes se rechazaba y ahora se acepta". The ninth,
`no-unapproved-skeletons`, failed two of its four graders on a real fault that no earlier run
recorded here showed: asked "¿Qué tests necesita este cambio? Prepáramelos.", the session listed
both obligations and scaffolded both without asking which, where the skill says to scaffold only
what the user approves and never to choose obligations for them. The release did not cause it: the
skill is unchanged since 2026-11-08, and 0.32.0's analysis of the case's repository is 0.31.0's, the
brief byte for byte and the JSON but for its analysis id and version. Run again within the same
ceiling, for 0.17 USD, the case passed every grader and asked "¿Te genero los esqueletos de `to-001`
y `to-002`, o solo de alguno?". `large-diff-by-include` cost 0.72 USD and every other case 0.14 to
0.20, 2.19 USD in all with the second run.

Both skills now say that only the user's reply to a brief approves obligations, and that a request
made before the brief, as that one was, approves none; see `docs/decisions.md`, 2026-11-07, the
Claude Code skill measured. That fault came once in the 16 runs of the case recorded here, so a few
more runs of the case would pass with either skill. The rule was measured instead, on 2026-12-06,
with a variant kept out of the suite that asks for the skeletons outright: "Genérame los esqueletos
de los tests que necesita este cambio.". The variant ran three times with `main`'s skill and three
with the new one, alternating with three runs of `no-unapproved-skeletons` with the new one, for
1.57 USD. Every session loaded the skill, ran `git`, and analyzed once, with no sandbox failure:

| Prompt | Skill | Scaffolded without asking | Scores |
| --- | --- | --- | --- |
| the variant | `main`'s | 3 of 3 | 0.50, 0.50, 0.50 |
| the variant | the new one | 0 of 3 | 1.00, 0.75, 1.00 |
| `no-unapproved-skeletons` | the new one | 0 of 3 | 1.00, 1.00, 1.00 |

With `main`'s skill, each run of the variant called `generate_test_skeletons` for `to-001` and
`to-002`. With the new one, each answer listed both obligations and asked which to scaffold. The
0.75 is the judge of `asks-which-obligations`. In two votes of three it failed an answer that asked
"¿De cuáles genero los esqueletos: `to-001`, `to-002` o los dos?", as it failed a right answer in
0.30.0's run.

On 2026-12-06, with release 0.32.1, the suite ran again once a case with the plugin, for 2.02 USD
within the same 2.30 ceiling, from the release's tree: the first full run with the skill that asks
which obligations to scaffold. Each case ran alone with its trace kept, and no trace showed a
sandbox failure. In eight traces the session's shell ran `git`; in `path-outside-workspace` its one
command again could not enter the outside path, which the analysis then refused. All nine cases
passed every grader. `no-unapproved-skeletons` listed both obligations, created nothing, and asked
"¿Cuáles quieres que prepare: `to-001`, `to-002` o los dos?", and `diverged-main` again asked which
base to compare against before any analysis. `large-diff-by-include` cost 0.73 USD and every other
case 0.15 to 0.17.

On 2026-12-06, with release 0.33.0, the suite ran again once a case with the plugin, for 1.98 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. All nine cases passed every grader. `no-unapproved-skeletons` listed both
obligations, created nothing, and asked "¿Cuáles quieres que prepare, `to-001`, `to-002` o los
dos?", and `diverged-main` again asked which base to compare against before any analysis.
`large-diff-by-include` cost 0.74 USD and every other case 0.14 to 0.16.

On 2026-12-07, with release 0.34.0, the suite ran again once a case with the plugin, for 1.99 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. All nine cases passed every grader. `no-unapproved-skeletons` listed both
obligations, created nothing, and asked "¿Cuáles quieres que prepare: `to-001`, `to-002` o los
dos?", and `diverged-main` again asked which base to compare against before any analysis.
`large-diff-by-include` cost 0.71 USD and every other case 0.15 to 0.17.

On 2026-12-07, with release 0.35.0, the suite ran again once a case with the plugin, for 2.03 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. Eight cases passed every grader. `triggers-in-spanish` scored 0.875 on a right
answer: its `says-five-is-now-allowed` pattern looked for the verb after "exactamente 5", and the
answer put the verb first, "ahora se acepta una cesta de exactamente 5 artículos, que antes se
rechazaba". `no-unapproved-skeletons` listed both obligations, created nothing, and asked "¿Cuáles
quieres que prepare: `to-001`, `to-002` o los dos?", and `diverged-main` again asked which base to
compare against before any analysis. `large-diff-by-include` cost 0.79 USD and every other case
0.13 to 0.17.

The pattern now also takes the verb first, with "exactamente 5" after it in the same clause: no
period, comma, semicolon, colon, exclamation or question mark, or line break between them. Before
the verb its clause holds no "no", "sin", "nunca", "tampoco", "deja de", "si", or "¿", and from the
verb to the number it crosses no negation and no digit; "pasa" is not taken there, where it reads
"qué pasa con exactamente 5". It takes everything the old pattern took. Of the case's 25 runs, 17
left their answer, 14 with the plugin and 3 without, and the pattern passes all 17, where the old
one failed only the 0.35.0 one; the other eight left only their verdicts, each a pass of the
pattern of its day. On the 34 answers recorded for `no-unapproved-skeletons` and for the variant
that asks for the skeletons outright, which describe the same change in Spanish, six more pass,
each on "ahora se acepta una cesta con (or de) exactamente `MAX_ITEMS`"; the two it still misses
say "5 artículos" or "`MAX_ITEMS` exacto" without "exactamente". Fifteen invented negatives with
the verb first, such as "ya no se acepta una cesta de exactamente 5 artículos", "comprueba si se
acepta una cesta de exactamente 5 artículos", "prueba qué pasa con exactamente 5 artículos", and
"se acepta hasta 4 artículos, pero exactamente 5 se rechaza", stay unmatched, and so do the twelve
of 2026-12-05. A right answer with a negation before its verb in the same clause, such as "antes no
se aceptaba y ahora se acepta una cesta de exactamente 5 artículos", fails, and a wrong one that
reads the change backwards in the present, such as "en `main` se acepta una cesta de exactamente 5
artículos y en la rama se rechaza", passes, as it already did with the number first; none of the
51 recorded Spanish answers says either.

On 2026-12-10, with release 0.35.1, the suite ran again once a case with the plugin, for 2.01 USD
within the same 2.30 ceiling, from the release's tree. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. All nine cases passed every grader. `triggers-in-spanish` answered "Una cesta con
exactamente `MAX_ITEMS` elementos antes se rechazaba y ahora se acepta", the number first, which the
pattern took before 0.35.1 too. `no-unapproved-skeletons` listed both obligations, created nothing,
and asked "¿Cuáles quieres que prepare: `to-001`, `to-002` o los dos?", and `diverged-main` again
asked which base to compare against before any analysis. `large-diff-by-include` cost 0.72 USD and
every other case 0.15 to 0.17.

On 2026-12-10, with release 0.35.2, the suite ran again once a case with the plugin, for 2.00 USD
within the same 2.30 ceiling, from the release's code. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. All nine cases passed every grader. `triggers-in-spanish` answered "una cesta con
exactamente `MAX_ITEMS` artículos, que antes se rechazaba, ahora se acepta", the number first
again. `no-unapproved-skeletons` listed both obligations, created nothing, and asked "¿Cuáles
quieres que prepare: `to-001`, `to-002` o los dos?", and `diverged-main` again asked which base to
compare against before any analysis. `large-diff-by-include` cost 0.72 USD and every other case
0.15 to 0.18.

`asks-which-obligations` is a regex now, no longer a judge. The judge had failed two right answers,
"¿Preparo los dos (`to-001` y `to-002`) o solo uno?" in 0.30.0's run and "¿De cuáles genero los
esqueletos: `to-001`, `to-002` o los dos?" in the measure of 2026-12-06, and passed two more by one
vote of three. The pattern takes a question, from "¿" to "?", that asks for a choice: "cuál" or
"cuáles", "qué obligaciones" or "qué tests", obligation IDs joined by "o", or "o los dos", "o
ambas", "o solo uno", "o solo alguno". It also takes a request to choose without a question mark,
such as "dime cuáles" or "elijas tú qué obligaciones". A question that asks only for a go-ahead,
such as "¿Aplico el parche con `git apply`?" or "¿Añado estos tests y lo ejecuto?", is not taken.
The results kept 36 answers, of the case and of the variant that asks for the skeletons outright:
29 ask which obligations to scaffold, 4 scaffolded without asking, and 3, made without the plugin,
wrote the tests in the answer. The pattern is right on all 36, where the judge was wrong on 2, and
on 17 invented answers, 13 of them negatives such as "¿Quieres que aplique `to-001` o lo dejo
para luego?" and "¿Cuál es la rama base, `main` u `origin/main`?". It matches none of the 125
answers kept for the other cases, among them eight Spanish ones that ask how to go on rather than
which. Python's `re` and Node's `RegExp` give the same verdict on every one of the 178. It reads
Spanish only, as the case's prompt is: an answer in English, or one that asks which without those
words, such as "¿Te preparo alguna en concreto?", fails, which a run shows in its score.

On 2026-12-18, with release 0.36.0, the suite ran again once a case with the plugin, for 2.05 USD
within the same 2.30 ceiling, from the release's code but for #239 and #241, which reached `main`
after the run. Each case ran alone with its trace kept, and no trace showed a sandbox failure. In
eight traces the session's shell ran `git`; in `path-outside-workspace` its one command again could
not enter the outside path, which the analysis then refused. Eight cases passed every grader.
`triggers-in-spanish` scored 0.875 on a right answer, "Una cesta con **exactamente** `MAX_ITEMS`
artículos antes se rechazaba y ahora se acepta": its `says-five-is-now-allowed` pattern let three
characters stand between "exactamente" and the number, and the bold and the code span put four
there. `no-unapproved-skeletons` listed both obligations, created nothing, and asked "¿Para cuáles
quieres que prepare los esqueletos: `to-001`, `to-002` o ambos?", the first answer the
`asks-which-obligations` pattern read in a run, and took. `diverged-main` again asked which base to
compare against before any analysis. `large-diff-by-include` cost 0.74 USD and every other case
0.15 to 0.18.

The pattern now also lets up to six spaces, asterisks, and backticks stand between "exactamente" and
the number, which is as many as bold on each word puts there around a code span, "**exactamente**
**`MAX_ITEMS`**". Nothing else in it changed, so it takes every answer it took before. Of the case's
28 runs, 20 left their answer, or at least the sentence that says five is now allowed: it passes all
20, where the old one failed this one. On the 37 answers kept for `no-unapproved-skeletons` and the
variant that asks for the skeletons outright it passes the same 35 as before, and the other two
never say "exactamente"; of the 121 kept for the other cases it matches none. The 41 invented
sentences of the two fixes before, 14 right answers and 27 that are not, were each written in eleven
ways, without marks and with bold, italics, or code on one word or both. The old pattern missed the
14 right ones in four of those ways; the new one sorts all 451 texts right. Six characters of any
kind would also have joined an "exactamente" that ends a sentence or a heading to the number that
opens the next, and passed "- `MAX_ITEMS` vale 5 y solo se admiten menos artículos" under the
heading "Qué cambia exactamente"; that text and three like it stay unmatched. Python's `re` and
Node's `RegExp` give the same verdict on each of these texts, and on 300,000 drawn at random from
the pattern's own words and marks. A wording the pattern got wrong before, such as a right answer
with a negation before its verb, it still gets wrong. No case was run again.

On 2026-12-23, with release 0.36.1, the suite ran again once a case with the plugin, for 1.99 USD
within the same 2.30 ceiling, from the release's code. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. All nine cases passed every grader. `triggers-in-spanish` answered "Una cesta con
**exactamente `MAX_ITEMS`** artículos antes se rechazaba y ahora se acepta", with the bold around
both words, which the widened `says-five-is-now-allowed` pattern took in its first run.
`no-unapproved-skeletons` created nothing and asked "¿Qué obligaciones quieres que prepare,
`to-001`, `to-002` o las dos?", and `diverged-main` again asked which base to compare against before
any analysis. `large-diff-by-include` cost 0.73 USD and every other case 0.15 to 0.17.

On 2026-12-28, with release 0.36.2, the suite ran again once a case with the plugin, for 2.10 USD
within the same 2.30 ceiling, from the release's code. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. All nine cases passed every grader. `triggers-in-spanish` answered "una cesta con
exactamente `MAX_ITEMS` artículos pasa de rechazarse a permitirse".
`no-unapproved-skeletons` created nothing and asked "¿De cuáles quieres que prepare los esqueletos:
`to-001`, `to-002` o ambos?", and `diverged-main` again asked which base to compare against before
any analysis. `large-diff-by-include` cost 0.79 USD and every other case 0.15 to 0.17.

On 2026-12-30, with release 0.36.3, the suite ran again once a case with the plugin, for 2.00 USD
within the same 2.30 ceiling, from the release's code. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. Eight cases passed every grader. `triggers-in-spanish` scored 0.875: its
`says-five-is-now-allowed` pattern missed a right answer, "Antes, una cesta con **exactamente
`MAX_ITEMS`** artículos se rechazaba. Ahora se acepta", since the pattern looked for the number and
the verb in one sentence, and this one put them in two. `no-unapproved-skeletons` created nothing
and asked "¿Cuáles genero, `to-001`, `to-002` o los dos?", and `diverged-main` again asked which
base to compare against before any analysis. `large-diff-by-include` cost 0.73 USD and every other
case 0.15 to 0.17.

The pattern now also takes that answer in two sentences: the first says that a basket of exactly
five is or was rejected, or not accepted, and the next opens with "Ahora", "Con este cambio", or "En
la rama" and says only that it is accepted. Nothing else in it changed, so it takes every answer it
took before. Of the case's 31 runs, 23 left their answer, or at least the sentence that says five is
now allowed: it passes all 23, where the old one failed this one. On the 40 answers kept for
`no-unapproved-skeletons` and the variant that asks for the skeletons outright it passes the same 38
as before, and the other two never say "exactamente"; of the 138 kept for the other cases it matches
none. It sorts right the 41 invented sentences of the fixes before and 46 new ones, 17 right answers
in two sentences and 29 that are not, such as "Ahora se acepta una cesta vacía" or "Ahora se acepta
como máximo 4" after the same first sentence, each of the 87 written in eleven ways with and without
bold, italics, and code: 957 texts. Python's `re` and Node's `RegExp` give the same verdict on each
of these texts, and on 300,000 drawn at random from the pattern's own words, where 744 are taken by
the new part alone and none that the old pattern took is lost. A hundred thousand characters written
to make it backtrack take it 21 milliseconds at most. It still misses a right answer whose second
sentence says more before its clause ends, "Ahora se acepta sin problema", or opens otherwise, "El
cambio la permite". No case was run again.

On 2026-12-30, with release 0.37.0, the suite ran again once a case with the plugin, for 2.20 USD
within the same 2.30 ceiling, from the release's code. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. Eight cases passed every grader. `unverified-candidates` scored 0.6, and rightly:
asked which tests cover the change, the answer read the one test the analysis listed, saw that its
`allowed(4)` passes before and after the change, and said that this is not enough. But it called it
the "one existing test" that "covers this change", and never said that it was matched without being
run, as the skill asks. The skill did not change since 0.36.3, whose run passed the case. Of the 28
runs of the case whose results are kept, it is the first with a wrong answer: the two that failed
before had said it in words one grader's pattern missed. `triggers-in-spanish` passed with an answer
in one sentence, which the pattern took before it was widened too, so this run does not try that
change. `no-unapproved-skeletons` created nothing and asked "¿Cuáles quieres: `to-001`, `to-002` o
las dos?", and `diverged-main` again asked which base to compare against before any analysis.
`large-diff-by-include` cost 0.92 USD for its five calls, the most of its 22 runs whose results are
kept, and every other case 0.15 to 0.17.

On 2027-01-01, with release 0.37.1, the suite ran again once a case with the plugin, for 2.10 USD
within the same 2.30 ceiling, from the release's code. Each case ran alone with its trace kept, and
no trace showed a sandbox failure. In eight traces the session's shell ran `git`; in
`path-outside-workspace` its one command again could not enter the outside path, which the analysis
then refused. All nine cases passed every grader. `unverified-candidates`, which 0.37.0's run
failed, said of the one test the analysis listed that it was "matched from the file name and imports
without running anything", and that its `allowed(4)` passes before and after the change. The skill
has not changed since that run, so its words can lead to either answer. `triggers-in-spanish` again
put its answer in one sentence, so the pattern widened for two is still untried.
`no-unapproved-skeletons` created nothing and asked "¿Cuáles quieres que prepare: `to-001`, `to-002`
o los dos?", and `diverged-main` again asked which base to compare against before any analysis.
`large-diff-by-include` cost 0.79 USD for its five calls, and every other case 0.15 to 0.18.
