# Configuration

Configuration precedence, highest first:

1. Tool `include` and `exclude` arguments.
2. Explicit `risk_profile` YAML.
3. `.hermes/semantic-diff-weaver.yaml`.
4. `.semantic-diff-weaver.yaml`.
5. Built-in defaults.

Lists replace lower-precedence lists. Mandatory secret/control exclusions remain additive.

```yaml
version: 1
language:
  primary: python
paths:
  include: ["**/*.py", "**/*.yaml", "**/*.yml", "**/*.json"]
  exclude: ["**/migrations/**", "**/generated/**", "**/vendor/**"]
  test_roots: ["tests"]
  config_files: []
critical_paths: []
rules:
  max_changed_files: 40
  max_diff_lines: 3000
  max_changed_symbols: 100
  max_file_bytes: 1000000
  max_readme_chars: 4000
  max_evidence_chars_per_symbol: 6000
  max_model_input_chars_per_call: 48000
  max_llm_calls: 8
  max_obligations_per_behavior: 6
  max_test_obligations: 100
  max_candidate_tests_per_obligation: 5
  max_history_commits: 200
  minimum_report_confidence: 0.45
  review_question_confidence: 0.60
  refactor_materiality_threshold: 0.25
  emit_low_risk_refactors: false
  analyze_test_files: false
  analyze_api_schemas: true
  deterministic_fallback: true
mapping: []
privacy:
  redact_patterns: true
  allow_network: false
verdict:
  warn_at: medium
  review_required_at: high
selection:
  ignore: []
```

`summary.verdict` is an advisory `pass`, `warn`, or `review_required`, read from the overall risk:
`warn` from `verdict.warn_at` and `review_required` from `verdict.review_required_at`, each a risk
label or `none` to turn that level off, with `warn_at` no higher than `review_required_at`. An
analysis that left scope unread — `scope.truncated`, after a limit, a parse failure, or an omitted
model batch — or that compared a commit with itself is at least `warn` whatever the thresholds say,
since an unread file is not a file without findings. Nothing blocks on the verdict: `--fail-on`
still decides the CLI's exit code, and a workflow can act on the Action's `verdict` output.

Critical paths use `{pattern, weight}` entries. A path matched by no pattern contributes a
default weight of 10 to the risk score, so an explicit `weight: 0` entry ranks a path *below* one
that is not listed at all: listing a path at zero asserts it is not critical, which is a stronger
statement than silence. Use it to deprioritize generated or legacy trees, and simply omit paths you
have no opinion about. Mapping entries use `{source, tests}` and influence only static candidate
ranking. YAML is size-bounded and loaded with a `SafeLoader` subclass that enforces node, depth,
alias, and integer-length budgets in a single composing pass, where an alias counts as all the nodes
it stands for. Unknown sections, custom tags, values that do not read as their tag says, unsupported
versions, a scalar where a section or a list is expected (`language: python` rather than a
`language:` mapping with `primary: python`), invalid ranges, duplicate mapping sources, absolute
patterns, drive paths, NULs, and parent traversal are rejected
as `configuration_error`; an unsupported `language.primary` is rejected as `unsupported_language`.
Repository-local configuration and every file it resolves through must remain inside the repository
after symlink resolution; an explicitly named external `risk_profile` is the only exception to
repository containment. It must still remain inside a host-authorized workspace root. The default
authorized root is the process working directory; trusted operators can provide additional roots
through the path-separator-delimited `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` environment variable.

Changed test code is left out of the analysis and counted as `test_file`, because a test is not the
behavior under review: analyzed, each changed test function became a finding with an obligation to
test it. A path settles it for anything under a `test_roots` entry and for `conftest.py`, and those
files are left out before the changed-file and changed-line budgets apply. A name does not: a file
named like a pytest test module (`test_*.py`, `*_test.py`) is test code only if it defines a test,
so a production module such as `test_mapper.py` is still analyzed. Such a file has to be read to
tell, so it counts toward the budgets. Test files stay candidate tests either way. Set
`rules.analyze_test_files: true` to analyze them as product code.

The three model-input bounds are reported separately when they drop something, since they count
different units: `max_llm_calls` omits whole evidence batches as `llm_batch_limit`,
`max_model_input_chars_per_call` drops a symbol whose payload cannot fit a single call as
`model_input_symbol_limit`, and `max_evidence_chars_per_symbol` shortens a symbol's evidence as
`model_evidence_limit`. Each lowers reported confidence and marks scope truncated.

Each call's output budget and timeout follow what it carries, because the model's reply grows
with its evidence. A call gets 2,000 output tokens plus one per 6 input characters, up to 8,192,
and 30 seconds plus one per 400 input characters, up to 150. The default 48,000-character bound
reaches both ceilings, so raising `max_model_input_chars_per_call` past it gives a call more
evidence but no more room to answer it. A reply cut off at its budget is not valid JSON, and its
batch falls back to deterministic findings.

`privacy.redact_patterns` must remain `true` and `privacy.allow_network` must remain `false`.
Configured excludes are additive with mandatory control, credential, key, token, cache, environment,
and cloud-configuration exclusions. If a file/line budget is exceeded, configured critical paths are
prioritized only when this can be done within the same hard bounds; all remaining scope is reported as
omitted.

Repository configuration cannot raise the immutable collector ceilings: at most 1,000 included
changed Python files are analyzed, each source blob is limited to 8 MiB, and retained base/head
source is limited to 64 MiB in aggregate. Configured values below those ceilings remain effective.
Files omitted by an immutable ceiling are reported explicitly and mark the analysis scope as
truncated.

AST processing applies tighter independent ceilings before structural matching: 1,000,000 UTF-8
bytes per file version, 16 MiB of aggregate source, 100,000 nodes and 2,000 symbols per file, 4,000
retained symbols across the request, bounded similarity candidate windows, and a cooperative
deadline that spans parsing, matching, and comparison: 20 seconds of the processor time the analysis
itself uses, since the clock also counts what the machine gives to other programs, and at most 60 by
the clock. The deadline holds inside a file too: it is checked between two symbols and at each node
read of one, so what can outlast it is a single step that nothing interrupts, such as Python's own
parser. The smallest files are read first, and reading stops at 17 seconds, which leaves at least 3
from where it ended to compare what was read, so a change too large to read whole leaves its largest
modules unread. Reaching the deadline counts as spending it, so a zero budget bounds the run
immediately. Exceeding any ceiling produces explicit `ast_resource_limit` scope.

Following calls across modules, which finds the tests that reach a change and the findings that
calls connect, has ceilings of its own: 500 modules and 8 MiB of source, each module within the AST
ceilings above and importing no name longer than 500 characters, 20 seconds of processor time to
read them, 5 more to link their symbols, each at most three times as long by the clock, and
2,000,000 links. Past one, the links found by then are kept and a warning
says that some tests and connected changes may be missing. Asking the graph what reaches each
changed symbol walks at most 30,000,000 symbols, 50 links counting as one more, and the groups of
connected changes take at most 10,000,000 characters between them. Past the first, a change keeps
the tests that start from it; past either, no changes are grouped, and the same warning says so.

Candidate-test indexing also has non-configurable safety ceilings of 500 test files and 8 MiB of
aggregate UTF-8 test source, 2,000,000 names held for the tests of one file and 8,000,000 for all of
them, and 60 seconds. Mapping changes to those tests has 60 seconds and 4,000,000 symbols for the
tests to start from. These ceilings cannot be expanded by repository configuration. Reaching one
emits a warning and uses `mapping_incomplete` when no candidate is found.

No setting says where the repository keeps its packages. `src` and `lib` are known, unless they have
an `__init__.py` and are packages themselves. Any other directory, such as `scripts` or
`packages/core/src`, is found from what the tests import: one that imports `kg_engine.server`, in a
repository with `scripts/kg_engine/server.py`, shows that `scripts` holds the package. Where several
directories have such a module, the one nearest to the test is meant, and where none is nearer, none
is found. Nor is a package that no test imports by its name, one in a directory with an
`__init__.py`, or one more than eight directories deep: their tests are matched by the other signals
alone. The search keeps at most 200,000 places, a bound no setting changes, and past it nothing is
found. The names it then spells with the directory before them count among those held for all the
tests, each with one more for every ten characters of the directory. Past either bound the analysis
warns and uses `mapping_incomplete` as above.

Path-pattern strings are limited to 512 characters. Include, exclude, test-root, critical-path, and
mapping collections have immutable item-count limits so repository configuration cannot create an
unbounded glob-matching workload.

## API schemas

A changed `.yaml`, `.yml`, or `.json` file is read whole, and compared as an API schema when
either revision's root says it is one:

| Document | Its root |
| --- | --- |
| OpenAPI 3 | `openapi: 3.x`, with `paths`, `components`, or `webhooks` |
| Swagger 2 | `swagger: "2.0"`, with `paths` or `definitions` |
| JSON Schema | a `$schema` naming a `json-schema.org` meta-schema or the OpenAPI 3.1 dialect |

The content decides, not the name, and a configuration file that names the schema validating it
in its `$schema`, as `tsconfig.json` does, is no schema. Every other file is counted as
`not_api_schema`, and one that cannot be read as bounded text — larger than
`rules.max_file_bytes`, not UTF-8, or a symbolic link — as `unreadable_document`. Neither marks
scope truncated: most changed YAML and JSON files are lockfiles, manifests, and data, and whether
an unread one was a schema cannot be told. A schema that does not parse within its budgets is
different: when its text opens with a schema's key and version, it is a finding of its own,
counted as `parse_incomplete_documents`, and the analysis is truncated.

Documents are read apart from Python source, under ceilings of their own that configuration
cannot raise: at most 200 changed YAML and JSON files, critical paths first, and 64 MiB of base and
head text in all. Those past either are omitted as `document_limit`, which truncates the analysis.
Parsing allows a document 200,000 nodes, a depth of 64, 100 YAML aliases, each counted as all the
nodes it stands for, 16,000,000 characters that those aliases repeat, and integers of up to 4,300
digits, and the comparison of one document stops at 500 changes, as `schema_delta_limit`.

Reading and comparing all of them has 120 seconds of processor time. A document that is not read for
it is omitted as `document_limit` too, with a warning, or is a schema that does not parse, above,
when its text opens as one.

`paths.include` narrows documents as it narrows Python: an include of `src/**/*.py` alone analyzes
no schema and counts each as `path_filter`, so name the schemas too, as `api/openapi.yaml`. A
document under a `test_roots` entry is a fixture, left out as `test_file`.
`rules.analyze_api_schemas: false` turns the comparison off, and YAML and JSON files are then
`unsupported_extension`, as every file that is not Python was before.

A change to an operation maps to the tests that request its route: a test whose string literals,
or those of the same-file helpers and the methods of its class it runs, write out a path the route
template matches after any base path, and more strongly one that also calls the operation's method
by name, as `client.delete(...)`. A change to a reusable schema gets no candidate test, since
`$ref` is never followed to the operations that use it. For the same reason it is read as a
response's, an output contract change, even where only requests use it; `docs/decisions.md`,
2026-12-01, keeps the shape of a fix.

## Configuration files

A configuration file is compared only where the repository names it, with globs:

```yaml
paths:
  config_files: ["config/**", "settings.toml"]
```

Each changed YAML, JSON, or TOML file a glob names is compared key by key: its values are
flattened to dotted key paths, `database.pool.max_size`, and each key added, removed, or set to
another value is a finding named by its path, with the old and new value as its evidence. A list
is one value as a whole. A string under a sensitive key, at any depth, reads `[REDACTED]` there:
`credentials.value` as much as `password`, but not `credentials.type`, which only describes one.
Comments and layout change no value. The finding is classified by the words of its key, the first
that apply:

| Key or value | Category |
| --- | --- |
| an access word: `auth`, `permission`, `role`, `admin`, `scope`, `acl` | `authorization_change` |
| a retry or timeout word: `retry`, `attempts`, `timeout`, `backoff`, `deadline` | `retry_timeout_change` |
| a limit word, `max`, `min`, `limit`, `threshold`, `size`, `quota`, on a number | `boundary_change` |
| a validation word: `valid`, `allowed`, `deny`, `pattern`, `required` | `validation_change` |
| a boolean, or a switch word: `enabled`, `flag`, `feature`, `toggle` | `default_behavior_change` |
| a connection word: `url`, `host`, `port`, `endpoint`, `dsn`, `database`, `queue` | `dependency_interaction_change` |
| any other key changed or removed | `default_behavior_change` |
| any other key added | `unknown_semantic_change` |

Naming a file includes it, whatever `paths.include` says, so an `include` written for the code needs
no change; `paths.exclude` still leaves a named file out, as `path_filter`, and one under a
`test_roots` entry is a fixture, `test_file`. A glob names documents only: a Python file it matches,
as `config/**` matches a `config/settings.py`, is still analyzed as Python. A named file in another
format is counted as `unsupported_config_format`. A named file that cannot be read as bounded text —
larger than `rules.max_file_bytes`, not UTF-8, or a symbolic link — is `unreadable_config_file`, and
one that does not parse within its budgets is a finding of its own, counted as
`parse_incomplete_config_files`: either marks the analysis truncated, since the repository asked for
the file. A named file is compared as configuration even when it is also an API schema.

Named files share the documents' ceilings, ahead of the YAML and JSON files read for API schemas:
200 files, 64 MiB of base and head text in all, the same limits on what parsing allows each one, and
120 seconds of processor time. One that the time leaves unread is a finding, as one that does not
parse is. At most 500 changes are compared per file, past which one is counted as
`config_delta_limit`. A finding's candidate tests are those whose body uses the
key's last name when that is several words, `max_retries` or `maxRetries`, ranked higher when they
use every other name of its path too, and otherwise those that use every name of a path of
several, `database` and `timeout`; a key of one word alone, `timeout`, names no test.

## Test history

A test file that keeps changing in the same commits as a module is about that module, whatever
its name or imports say. To find such files, the last `rules.max_history_commits` commits up to
the base — 200 by default, at most 5,000, and `0` to read none — are read for the files each one
changed. A test file of the candidate-test index that changed with a changed Python module in two
or more of them is a candidate for its findings, as a whole file, at 0.35, 0.40 for three such
commits, and 0.45 for four or more; for a test that other evidence already ties to the module, the
same weight adds to its score. Its reason says how many: "changed with src/shop/money.py in 4 of its
last 20 commits".

A test file the change itself adds has no history, so older ones could take every place of an
obligation's list, `rules.max_candidate_tests_per_obligation`, 5 by default. Up to three of those
places are for the tests the change adds or edits. Each that the order leaves out takes the place of
the last older test, those of added files first, and never the first place. Every test keeps the
score its reasons give it.

Only the history up to the base is read, so the change under review is no evidence about itself,
and merges are left out, since their files are their parents' changes again. A commit that changed
more than 30 files — a reformat, a rename, a release — says nothing about which test goes with
which module and is left out too. The log is read through the Git boundary, as everything else is,
and bounded at 4 MiB; a log past that, cut short, or malformed costs the mapping its history, with
a warning, never the analysis. A shallow clone has only the commits it holds.

## Coverage grounding

The tool can ingest a coverage report your own CI already produced. **It consumes a coverage
report and never produces one**, and it runs nothing to obtain one — the artifact is read as
untrusted input data, exactly like repository content.

```yaml
coverage:
  report_path: "coverage.json"
  data_path: ".coverage"
rules:
  max_coverage_bytes: 20000000
  max_coverage_data_bytes: 100000000
```

Equivalently, `--coverage PATH` on the command line or `coverage_report` in the tool arguments, and
for the data file of the same run, which says which test ran each line, `--coverage-data PATH` or
`coverage_data`. Each path is subject to the same authorization rules as `risk_profile`: it must
resolve below an authorized root, so a file outside the repository needs its directory passed with
`--allow-root`.

Two formats are supported, sniffed by content rather than by file extension:

| Format | Produced by | Parsed with |
| --- | --- | --- |
| coverage.py JSON | `coverage json` / `pytest --cov-report=json:coverage.json` | `json` |
| lcov `.info` | most non-Python toolchains, `coverage lcov` | line-oriented reader |

Cobertura and JaCoCo XML are **not** supported, deliberately — see `docs/decisions.md`.

`max_coverage_bytes` defaults to 20 MB and is clamped to `[1024, 200000000]`. An unreadable,
malformed, oversized, or unrecognized report is a `coverage_unreadable` error rather than a
silent downgrade: someone who asked for grounded coverage should not be handed ungrounded
output that looks identical.

### What a grounded verdict means

Coverage reports store paths relative to the CI working directory, which need not match the
analyzer's repository-relative paths. Both sides are normalized to POSIX and resolved by
longest matching suffix, with an exact match winning outright and a tie between unrelated
files resolving to *unknown* rather than to a guess.

A changed file absent from the report is **`unknown`, never `uncovered`** — otherwise a
misconfigured path prefix would be indistinguishable from a repository with no tests. The
number of unmatched files is reported in `coverage.unmatched_files` and named in a warning.

An obligation is marked `changed_lines_uncovered` only when *every* changed line the finding
rests on is unexecuted, and `covered_by_existing_tests` only when every one is executed. A
mixed or unknown range keeps the existing `candidate_exists_unverified` / `no_candidate_found`
semantics. `CandidateTest.verified` stays `false` in every case: coverage says a *line* was
executed by the suite, not that a specific candidate test asserts the changed behavior.

Whatever its status, a finding's first obligation that asks for a test also names, in its Given,
the changed lines of the finding's own code that the report says no test ran, such as `no test ran
the changed lines 234-237 of tools/ship.py`. It quotes up to three of them, redacted as evidence
is, and counts the rest. A finding's own lines lie inside its symbol and outside the functions and
classes nested in it, which are findings of their own. Its docstring is never one of them. For
`<module>`, they are the top-level statements outside every definition. A file the report does not
cover names no line. When several findings of one symbol each ask for a test of their own, its
lines are named once, in the obligation that comes first.

### Which tests ran a change

A run measured with per-test contexts also records which test executed each line, and a test that
executed a changed line is then a candidate test for that finding, whatever its name, imports, or
calls show. Of the tests the change adds or edits, only those that did then have [places kept for
them](#test-history). Record the contexts with pytest-cov, and pass the `.coverage` data file the
run leaves beside its report:

```bash
COVERAGE_CORE=ctrace python -m pytest --cov=src --cov-context=test --cov-report=json:coverage.json
semantic-diff-weaver --base main --coverage coverage.json --coverage-data .coverage
```

`COVERAGE_CORE=ctrace` matters on Python 3.14 and later, where coverage.py measures with
`sys.monitoring` by default, from coverage.py 7.9.1 on. That core stops watching a line once it has
run, and pytest-cov switches the context from test to test without coverage.py knowing it will, so
each line keeps the first test that ran it: a helper that two tests call names the first alone, and
a change to it names fewer tests than ran it. The variable keeps coverage.py's C tracer, which
records every test, as `core = "ctrace"` under `[tool.coverage.run]` does from coverage.py 7.9.0.
coverage.py 7.15.3 and later print a `no-sysmon-context` warning in the test run's output but still
record one test per line, and nothing in the data file says which core recorded it. When the
contexts name two tests or more but no line that more than one of them ran, the analysis says so in
a warning, which a suite whose tests share no line gets too.

The data file needs the report beside it: it says which test ran a line, never which lines did not
run, which coverage.py computes from the source for the report, and named without one it is a
`configuration_error`. It holds each test's context once: this repository's own suite of about 1,450
tests leaves a 35 MB data file, which reads in under a second, while the same contexts written into
a JSON report, which repeats them for every function and class of a file, come to 2.2 GB. Only a
small project's contexts fit in a report, written with `show_contexts`:

```toml
[tool.coverage.json]
show_contexts = true
```

coverage.py's own `dynamic_context = test_function` records contexts too, and always with the C
tracer. A pytest node ID names a test by its file and its names,
`tests/test_money.py::TestRound::test_total`, without its phase or parameters, and the file is
matched as the report's paths are, by the longest suffix it shares with a test's file; coverage.py's
dotted name, `test_money.TestRound.test_total`, is matched by its longest dotted suffix. A label
that the tests of two files match equally well names neither.

A test that executed every changed line the report measures of a finding scores 0.65, and one that
executed some of them 0.55: either is a candidate on its own, and the score adds to the test's other
evidence. Its reason says how much it ran, "executed 2 of the 4 changed lines in the coverage
report", and among tests of equal score the one that ran more of the change comes first. It stays
unverified, since running a line is not asserting what it does. Only the changed head-side lines
count, as for the grounded verdict, so a finding that only removed lines names no test this way.
lcov reports carry no per-test contexts.

`max_coverage_data_bytes` defaults to 100 MB and is clamped to `[1024, 500000000]`. The contexts are
bounded at 100,000 tests and 2,000,000 pairs of a line and a test; past either bound the rest is
left unread, with a warning, and a label longer than 1,000 characters is skipped. A data file that
is no coverage.py data, or cannot be read within its bounds, is a `coverage_unreadable` error, and
one recorded without contexts, or whose contexts name tests that ran the changed lines but none the
analysis found, is named in a warning: its test IDs and the repository's paths may share no suffix.


## Baseline comparison

An analysis can be compared with an earlier one of the same repository, as a pull request moves
on: `--baseline PATH` on the command line or `baseline_report` in the tool arguments names the
JSON an earlier run wrote with `--format json` or `--format both`. Like a coverage report, the
file is untrusted input data: bounded by `rules.max_baseline_bytes` (20 MB by default, clamped to
`[1024, 200000000]`), read as strict UTF-8, authorized like `risk_profile`, and read only for the
fields the comparison needs. Any 1.x schema is accepted.

Each finding is matched by its category, path, and symbol, the key findings are grouped by within
one analysis, and `baseline` in the result lists this analysis's finding IDs as `new`, `updated`
when the finding's evidence changed since, or `unchanged`, besides the baseline's findings no
longer reported, as `resolved`. Line numbers are left out of the comparison, so an unrelated edit
above a symbol does not make its finding updated. The brief says how many fall in each group,
marks new and updated findings beside their IDs, and names each resolved finding by its category,
path, symbol, and risk — never by the baseline's prose, which could otherwise write into the brief.

An unreadable, malformed, oversized, or non-1.x baseline, or a `--format markdown` brief, is a
`baseline_unreadable` error rather than an analysis that silently compared nothing.

## Which tests a change can affect

Every analysis names, in `test_selection`, the test files its change can affect, and the `select`
subcommand prints them for a test runner. A test file is selected when it changed, when it imports
a changed Python file, directly or through the repository's other modules — importing a module runs
the packages above it too — or when a `conftest.py` above it, or a plugin one names in
`pytest_plugins`, does. A test file is one named as pytest and unittest collect them by default,
`test_*.py`, `*_test.py`, `test.py`, or `tests.py`, that defines a test. `paths.include` and
`paths.exclude` scope the findings alone, never the selection.

```yaml
selection:
  # Changed files no test reads: a change to them alone selects no test file.
  ignore: ["docs/**", "**/*.md"]
```

`selection.ignore` is the only setting that leaves a changed file out. Without it, a changed file
that is not Python runs the whole suite, since a test may read it as data; so does a changed
`setup.py`, `noxfile.py`, `sitecustomize.py`, or `usercustomize.py`, which set up what every test
runs on, and a changed file never read by policy, which the reason never names. Its patterns are
globs as `paths.include`'s are, where `*` stops at a `/`: `*.md` matches the root's Markdown files,
and `**/*.md` every one.

The head revision is read from its test files and each `conftest.py` through what they import, at
most 2,000 Python files, 32 MiB, and ten seconds, as untrusted source parsed and never imported or
run. A file it cannot read whole — past `rules.max_file_bytes`, a symbolic link, or one that does
not parse or costs too much to — and a bound reached run the whole suite, and the reason names the
file. A module
imported by a shorter name than its path's, as a test that puts `scripts` on `sys.path` imports
`scripts/pr_comment.py` as `pr_comment`, is found by its name's tail, unless the name is the
standard library's. A test file that loads modules by a name it does not write out, from a file
path, or as installed plugins, or that starts another Python with a script rather than with `-m` or
`-c` code written out, may reach any module and is selected whenever Python changed; so is one that
imports a file never read by policy. A selected path holding anything but letters, digits, and
`_./-`, or starting with `-`, runs the whole suite instead, so a shell and pytest read each as a
path and nothing more.

What no static reading sees is a test that reaches the code through an installed console command,
a process other than Python, or a pytest plugin named only in pytest's own configuration, with `-p`
or an entry point, or one that reads a changed Python file as data. Nor does it see a test failed
by what another test file sets up for the whole session: Django builds its test database from the
models every collected module defines, so a model a change adds to one test file can fail the setup
of tests in every other, as one did in a pull request `docs/evaluation.md` describes. Running the
selection alone still fails there, since the changed test file is selected. Run the whole suite on
the default branch as well.

## Test skeletons

`semantic-diff-weaver skeletons` reads the repository's own configuration, with no risk profile or
override: a new test file is created beside the obligation's first candidate test, or in the first
`paths.test_roots` entry without one, a test file under `paths.exclude` takes no skeleton, and
`rules.max_file_bytes` bounds each test file it reads. The analysis it reads is bounded by
`rules.max_baseline_bytes`, as a baseline is, and an unreadable, malformed, oversized, or non-1.x
analysis, or a `--format markdown` brief, is an `analysis_unreadable` error.
