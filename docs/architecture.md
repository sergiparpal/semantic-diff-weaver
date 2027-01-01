# Architecture

The plugin follows a typed, bounded pipeline:

```text
request/config -> repository + resolved refs -> changed paths -> test selection
-> changed committed blobs -> AST deltas and API schema deltas -> deterministic evidence/candidates
-> static candidate-test index -> optional structured LLM -> reconciliation
-> optional ingested coverage report -> risk/confidence -> obligations
-> unknown findings joined to named ones -> declarations joined to their implementations
-> change groups
-> canonical JSON -> optional Markdown
```

`plugin.py` is the only Hermes adapter, and registers two tools: `analyze_semantic_diff` and
`generate_test_skeletons`. Registration closes over `ctx.llm` but performs no Git or LLM
work. `mcp_server.py` serves the same tools and handlers to Claude Code over MCP stdio, always in
deterministic mode and with the Markdown brief as its default result, and `cli.py` is the standalone command line; all three share `service.analyze`
and the public error payload. `service.py` orchestrates modules without importing Hermes internals. The `git_diff/` package is the sole
subprocess boundary and invokes only Git with argument arrays, resolved commit IDs, timeouts, bounded
captured input/output, disabled external diff/text conversion, and `shell=False`. Tree metadata is
collected once per revision and eligible object IDs are read through bounded `cat-file` batches;
per-file patch hunks retain literal path isolation. Changed test code is not analyzed: collection
drops what a path settles — files under a test root and `conftest.py` — before its budgets, and
`service.py` drops a file named like a test module once the candidate-test parser finds a test in
it (`rules.analyze_test_files` keeps both).

The `ast_diff/` package parses text with the Python AST without importing target modules. It consumes
the `SourceRevisionPair` contract in `source.py` rather than Git types, so structural analysis does not
depend on Git and its safety budgets are passed in as an explicit `AstBudget`. It inventories module,
class, function, async-function, method, and async-method symbols; normalizes complete signatures
including return annotations and PEP 695 type parameters on both callables and classes, and records
a callable's parameters without their typing, so that a signature change callers pass the same
arguments across is reported as typing alone; retains only decorator names; preserves overload-like
duplicate definitions; and correlates conservative moves across files that both remain. A
module's or a class's own statements are compared as they run: an `if TYPE_CHECKING:` block is
set aside and its `else` kept, where the file binds `TYPE_CHECKING` to typing's constant and
nothing in it can rebind the name. A module whose other statements are the same is a refactor
when its imports changed in step with the code using them — each name it newly imports read in
the file, each name it stops importing mentioned nowhere — and so is a body that differs only in
the prose of the messages it raises, or in the names it gives the variables each call binds anew.
Those names are renamed to placeholders, in the order the body first binds them, and the body is
fingerprinted again under them: a parameter, which a caller may pass by name, a name declared
`global` or `nonlocal`, one bound by an `import`, an `except ... as`, or a nested definition, and
any name a scope inside the body binds keep what they are called, and a body that reads its names
as data through `eval`, `exec`, `locals`, or `vars` is compared as it is written. Each feature is
compared under the placeholders too, where both bodies bind their shared variables in the same
order, so that a real change beside a rename stands alone: a boundary moved as `item` became
`value` leaves the comparison changed and the loop and the assignment around it as they were. So
is a callable whose parameters' annotations alone changed, where nothing it is decorated with or defined in can read them and each changed one is
deferred or evaluates only the standard typing vocabulary; a module or a class without
decorators, keywords, or bases from elsewhere whose annotations or type variables alone changed;
and a module whose `__version__` string alone did. The
`AstBudget` deadline counts the processor time of the thread that analyzes, not what the machine
gives to other programs, and bounds that by the clock too (`limits.Deadline`, which the call graph
shares). It is checked before each file is read and before it is compared, between two symbols, and
at each node a symbol's features are gathered from, and counts as spent once reached, so a coarse
platform clock cannot let an exhausted budget read as live. The smallest
files are read and compared first, and reading leaves part of the time (`limits.AST_READING_SHARE`)
to compare what it read. A file whose comparison the deadline stops is reported unread and keeps
none of its findings, since those of its first symbols would read as all that changed.

A literal that the code gives a sensitive name, compares with one, or falls back on for one, as in
`getenv('PASSWORD', '…')`, is withheld from every text written from the tree, since the analysis
quotes a call, a default, or a changed line by itself, where redaction finds no name beside it.
`withheld.py` marks those literals in the tree before anything else reads it, and leaves them there,
so fingerprints and probes are of the code as it is. A text written without one has `[REDACTED]` in
its place and keeps the text it is compared as, which is never shown, so a comparison finds what it
did. The module's symbol records where they stand, for the lines quoted from the source: those that
changed, and those that no test ran.

The `schema_diff/` package compares the changed YAML and JSON files that are API schemas, and
consumes `SourceRevisionPair` too. Collection reads those files apart from Python source, under a
file count, critical paths first, and a byte total of their own, and with no hunks: a schema's
evidence is the place in the document a change is, not a line. Whether a file is a schema, its
content decides: an OpenAPI 3 or Swagger 2 root, or a JSON Schema whose `$schema` names a
meta-schema. `load.py` parses JSON with the standard library and YAML with a subclass of the
configuration loader's budgeted `SafeLoader`, which counts an alias as all it stands for, since a
few can make a small file a large tree. It then copies the result into plain data under the same
node and depth budgets, whatever the format, with no string that UTF-8 does not write. A TOML
document, which `tomllib` parses with no budget, is counted first by `toml_scan.py`, which reads
where its keys and values start and end, and is refused before it is parsed where the copy would
refuse it after. `compare.py`
compares operations by method and route — parameters, request bodies, responses, media types,
and the security each requires — then global security, servers, and reusable schemas, and within
a schema the keywords that decide what is accepted or returned. Each delta records whether its
place is part of a request, a response, a reusable component, or a standalone JSON Schema, and
`semantic_candidates.py` classifies it by that: a narrowed `enum` validates a request but changes
what a response returns. A delta within a schema also records the path of keys down to what
changed, `status` or `address.city`, which is the field `schema_scenarios.py` says a test sends or
reads. `$ref` is compared as text and never resolved. `settings.py` compares
the configuration files `paths.config_files` names, read with the documents and ahead of them, in
YAML, JSON, or TOML: each value by its dotted key path, a list as one value, and the delta
classified by the words of its key and whether its value is a number or a boolean. Both modules
make their deltas through `deltas.py`, which bounds how many one document makes, cuts each symbol,
and redacts what each shows. The names on the way to a value, a property's or a key's, are in no
text beside it where the patterns could read them, so `withheld.py` follows them as that text is
written, and puts `[REDACTED]` for what a sensitive one is given. A string can hold a name and its
secret both, as the JSON example of a description does, and that text is JSON, whose escapes the
patterns read no name past. So they read each string that has one by itself too, and where a secret
stands in it is redacted in the text that shows it. A configuration key reaches the tests whose body
uses its names.

Deterministic rules create evidence before model use. Their term-based probes read the changed
expressions together with the symbol name, because names carry authorization, validation, retry, and
state meaning. For comparisons, conditions, calls, assignments, and loops they read a probe built
from the AST at extraction rather than the display text: identifiers, attribute and keyword
names, and string literals without whitespace (keys, headers, permission names), but not literals
containing whitespace, whose words are prose about the code. An assignment's probe holds its
targets only. A changed assignment is a retry change when the last name it writes, the attribute it
sets rather than the variable it sets it on, means a retry, a timeout, or a sleep, as
`retry_state.upcoming_sleep` does, and otherwise a state transition when what it writes to, or its
symbol, is named for state. A module's `__all__` is its exports and a class's own assignments its
attributes, both output contract changes. Any other is an unknown change for review, unless it
feeds what its function returns, an output contract change, or sets an attribute or an item of its
method's `self` or `cls`, a state transition. A probe covers exactly the values the delta's bounded
display text shows, and only those of them the delta changed: an unchanged `order.status = ...`
does not make a changed `count = ...` beside it a state transition. An annotation without a value,
`b: int`, is kept as its target alone, and an obligation says that it declares the name, not that it
assigns it anything. A delta lists the values one side holds more times than the other, and marks
those both sides hold: an obligation says of these that the symbol does it "in one more place", or
in fewer, and only of the others that it "now also" does it, or "no longer" does. A changed return's
marks whether what it now gives is surely `None`, a boolean, or a number, by its code or by the return
annotation: its obligation then asks for the value and its type, and otherwise for its fields and its
shape too. It also marks where all that changed is a generator's `return`s without a value, unless a
decorator makes it a context manager or a fixture (`compare._only_ends`): such a `return` gives the
caller nothing, so the obligation says that the generator ends at one more, or at one fewer, and asks
for what it yields up to there, or past it. An assignment's
value is shown cut at 250 characters, and one cut there ends with a digest of all of it, so two
values that differ past the cut still differ. A schema whose
`description` texts alone changed, a dict literal with
JSON Schema's `type` or `properties` or a tool's `parameters`, `input_schema`, or `inputSchema`,
keeps its category, and its obligation asks what an agent given the tool tells the user and calls
under the new text: no code computes with a description. So does a return that calls through a
table of callables written in place, `{'a': run_a}[key](args)` or `{...}.get(key, fallback)(args)`,
when the routes are all that changed (`SDW-RULE-ROUTE`): what it returns is what the callable the
key picks returns, so its obligation asks where each changed key now leads, and that every other
key leads where it did. A module's changed top-level names are
judged each on its own. A name whose value changed only in those texts, an f-string's prose
included, takes that obligation even beside other changes, quoting the text that changed. A changed
`__all__` asks what a star import binds. A name the module adds, read only by code with findings of
its own, takes none, since those findings say what the code does with it, and a module finding all
of whose names are such joins the first of those findings once the obligations are written, unless
a name is given a value that lists cases. The rest name only their
own readers, and names no code reads are asked about apart. Reordered comparisons, assignments, or
loops change no value and are read
by their symbol's name; reordered conditions and calls are ordering changes. A changed loop is
a retry only when its own words, or its symbol's name, say so — `attempt`, `retry`, `timeout`,
`sleep`, `backoff`, or `deadline`, but not `limit`, which every loop has and which names no retry
anywhere, a query's `.limit(n)` included — and is otherwise an unknown change. A function whose
own code reads the same, and whose body changed only as the functions nested in it did, takes
every category their findings name, and in each shares the nested finding's obligation where it
can, or has one naming the nested functions. A changed call that no keyword explains is a
dependency interaction unless every
call that changed reaches the project's own code: a function or class the module defines, a method
one of its classes defines, called through `self`, `cls`, or the class, a builtin that computes
in-process, such as `len` or `isinstance`, or what an import of its own package binds, relative or
naming the top-level package its file sits in. Such a change is an unknown change, since the
dependency category's obligations ask how the code handles a dependency's failures, and its summary
and obligation call a builtin the module neither defines nor imports built into Python, not the
project's own code. What an
attribute holds is not known statically, so `self.client.fetch()` and `self.callback()` stay
dependency calls, as does a method inherited from another module's class. `warn` and `print` are
side-effect terms, so a changed `warnings.warn()` or `print()` is a side effect: a warning or a
printed line reaches whoever runs the code, as `pytest.warns` and `capsys` observe.
A name that asks names no effect, whatever word it holds: one whose first word is `is`, `has`,
`should`, or the like, as `has_commit` is, and one that says what something does, as `runs_commit`
does, where the code reads every such call's value as a truth.
The comparison and condition rules' boundary check reads the same probe:
whether a value the delta changed compares a boundary — an ordering (`<`, `<=`, `>`, `>=`), or an
equality or inequality with a number or a `len()` on one side — taken from its operators and
operands and never from characters in its text, where a literal's `'<'`, a shift, or a synthetic
`<module>` name would count and an `==` past the text's cut would not. An identity, membership,
or other equality test (`is None`, `in STARS`, `method == 'GET'`) has no below or above to test,
so it is read as a condition comparing no boundary is: by its authorization, validation, and retry
terms, or as an unknown change. `semantic_interpreter.py` sends bounded, delimited evidence through
`ctx.llm.complete_structured`, locally validates output, rejects fabricated evidence IDs, and cannot
initiate actions. Evidence is batched by module and shared changed dependency calls, prioritized by
configured critical paths, bounded per symbol and per call, and retried once, with twice the first
call's output budget and timeout, only for explicitly retryable schema/transport failures within
the eight-call ceiling. What each bound drops is reported
under its own omission reason, because the three count different units: `llm_batch_limit` for
batches the call ceiling could not accommodate or that retries left unvisited within it,
`model_input_symbol_limit` for a single symbol whose payload cannot fit one call, and
`model_evidence_limit` for a symbol whose evidence was truncated to fit.
A bounded, redacted committed README excerpt may provide repository purpose context. `test_mapper.py`
parses committed tests statically and always labels matches as unverified candidates. A test
imports what its file imports outside test functions and what its own body imports, including
modules loaded with `importlib.import_module` under a name the file writes out or its own
package's name, and the names its file binds to what such a load returns.

`source_layout.py` names the modules those imports mean. A module's name is its path without a
leading `src` or `lib`, unless that directory has an `__init__.py` and is a package itself. A
package kept in any other directory is found from the tests: a name one imports that no file has
from the root, `src`, or `lib` is looked for in the directories from the test's own up, and the
first that has the module, or has a single directory below it with the module, holds the package,
as `scripts` does when a test imports `kg_engine.server` and `scripts/kg_engine/server.py` is
there. A directory that is a package and the tests' own hold none, a name of the standard library
is not looked for, and one that several directories explain, none of them nearer, is left as it
is. The module keeps the name its path gives it, `scripts.kg_engine.server`, and every test or
module that imports it by the shorter name is read as importing that, so imports, calls, and
mirrored names are matched as they are for `src`.

Tests that match only through evidence about their file — a mapping, a mirrored name, an import, a
run, or a package import — cannot be told apart by it, so several of them stand as one candidate
for the file, with the symbol `<module>`. A package's `__init__.py` is named by its package for
each of them, and a test imports it by importing the package or a name the package binds, never by
importing one of its modules. Top-level code is no name a test can use, but a changed assignment
names the variables it writes to, so a test whose body or name uses one, as `CODE_ROOTS`, is listed
on its own. `call_graph.py` reads the head revision of the modules tests import and of the changed
ones, then follows their imports, under file, byte, and time bounds and the AST stage's parse
budgets, and links their symbols under a time of its own and a bound on the links
(`MAX_CALL_GRAPH_LINKS`), keeping those found when either ends. For each symbol it keeps the names
and attribute chains its code uses, and for each module what its imports bind, so
`messages.unexpected_failure` resolves to a symbol of another module, through re-exporting packages
too. It also keeps which symbols are classes, their bases, and each function's return annotation,
so a call on an instance, `cart.total()`, reaches the method of each class the calling code knows:
one it uses, one a function it calls returns, one held in such a class's fields, one its own class
knows, one a module-level variable it uses holds, its own module's or imported, and the bases they
inherit from, but no subclass's override. An attribute a method reads on `self` names a member of
its own class or its bases only. A name reaches every symbol of its module whose name reads alike, as
`self._helper()` reaching the method needs; where the analysis says which code calls or names a
symbol, only code spelling its name as it is counts (`CallGraph.calling` and `naming`), and
`super().f` only a member of a class the caller's class inherits from. Code reading a module-level
variable calls what its value names without calling it, as a table of functions does —
`classify_delta` runs each classifier `CLASSIFIERS` holds — through the variables and imports the
value copies; what a call in the value calls ran when the module loaded, and is left out.
From what each test names, with the
same-file helpers it calls, the methods of its own class it runs, the modules it imports or runs,
and the names it imports through re-exporting packages, the mapper follows those uses across
modules: a test reaches whatever it names, whatever that uses in turn, the methods it calls on an
instance it holds — of a class it reaches through calls, or one a module-level variable it reads
holds — and the top-level code of every module loading brings in. The methods of its class a test
runs are those it reads from its own instance or class, as `self.run_main(...)`, including those
of the bases its class derives from in the same file; the pytest fixtures of the class it asks for
or uses unasked; and the set-up methods a framework runs before each test. They are followed, as
the file's helpers are, nearest first and at most 64 of each. Reaching a symbol from a module the test imports counts
more than reaching it only through another module, which never makes a strong candidate on its
own. A reach replaces a mention of the symbol in the test's body, the weaker evidence of the same
thing, and among equal scores a test whose body spells the symbol's name ranks first (a name in
another case, as a variable `handler` for a function `HANDLER`, is still a mention but does not
spell it), then one the analyzed change adds or edits, then one whose name shares more words with
the symbol's class, function, or module, each weighed by how few symbols of the modules beside it
name it too, then one reaching the symbol through calls rather than only by loading a module whose
top-level code names it. Up to three of the places the cap leaves are for the tests the change adds
or edits (`with_own_tests`): a file it adds has no history, and older files that kept changing with
the module score above it. While fewer than three show, the next one takes the place of the last
older test, those of added files first. The first place never changes hands, so no coverage status,
test gap, or risk moves, and the last test shown for naming the symbol gives its place only to
another that names it. Where a coverage report says which tests ran the changed lines, only those
count as the change's own. Category terminology adds only to a test named
after the symbol or its module, one that calls the symbol itself, or one only its file ties to the
change. A private, undecorated helper that no test reaches or names gets no candidate from a test
file, since only its module calls it, unless the graph was cut short by its bounds. A change to an
API operation has no Python symbol to import or call, so it maps to the tests that request its
route: string literals in a test or its same-file helpers that are a path, or a URL whose path
is, with an f-string's placeholders standing for one segment each, matched against the route
template after any base path. One that also calls the operation's method by name ranks higher,
and one that calls only other methods is about another operation of the route. A change to a
reusable schema names no route, and has no candidate. `git_diff/history.py` reads the files each
of the commits up to the base changed, and a test file that changed with a changed module in two
of them or more is evidence about it as a file, as a mirrored name is: alone, it makes the file a
candidate.

When global file or line limits are exceeded, explicitly configured critical paths are analyzed first
and every omitted count/reason is carried into canonical scope and Markdown. Parse-incomplete files
produce bounded unknown findings rather than losing all evidence. Conservative symbol matching can
connect renamed or moved functions, including moves between two existing files, but refuses ambiguous
near-ties and lowers confidence for the unmatched lifecycle findings.

The canonical schema version is `1.5`. Markdown is derived entirely from the canonical analysis.
Risk estimates impact and test gap; confidence estimates support strength. They are intentionally
independent. `change_groups.py` groups the findings in Python code that calls connect, through
`call_graph.py`: a finding reaches another when its symbol's code calls the other's, directly or
through any code between them, changed or not. Each group is led by an entry point, a finding no
other finding of the group reaches unless it reaches that one back, with every finding it reaches;
entry points that reach each other lead one group together, and a finding two entry points reach is
in both groups. Two findings that only share a caller are not connected, since every symbol of a
program shares `main`. A finding in a module's top-level code that changed a variable's assignment
is reached by the code that reads the variable — in its own module, or through an import of the
variable or of its module, unless that code binds the name itself — and by whatever reaches that
code through calls: it joins the groups of the entry points that reach it, leads none, and its group
names the variables it is reached through. The graph is built for this whenever one Python symbol
has findings and a second symbol, or a module's changed assignments, has some too, with tests to
follow or without. No change is grouped from a part of what the graph was asked, which a budget may
leave. Grouping changes no finding, score, or obligation. The summary's advisory verdict
reads the overall risk against the `verdict` thresholds, and an analysis that left scope unread or
compared a commit with itself never passes.
`baseline.py` compares the findings with those of an earlier analysis, read as untrusted JSON, by
category, path, and symbol, and reports each as new, updated, unchanged, or resolved.

`renderer.py` writes the brief, the Markdown of an analysis, with a card for each finding.
Findings of one symbol where the test obligations of one are all also another's are one card. So
are a function that changed only as the code nested in it did and the finding of a nested function
whose obligations hold all of its own. A symbol added or removed, such as a private helper that
shares the obligation of the code calling it, joins the first card that holds all of its
obligations, unless the obligation past the cap covers it. A card names every category, the risk
and confidence of the riskiest, and the evidence of each. The analysis keeps each finding, and a
review question keeps its own card.

`skeletons.py` serves the CLI's `skeletons` subcommand, beside the pipeline rather than in it. It
reads an earlier analysis as untrusted JSON, validated like a baseline, and the test files of its
head commit through `git_diff/`, and returns a patch adding a failing test for each obligation the
user approved by ID: at the end of the test file named for the changed module, one of the
obligation's candidate tests first, or in a new file beside the obligation's first candidate test,
or in the first test root without one. The analysis's text reaches the generated code only as
escaped comments, a skeleton never takes a name its file already binds, and the module writes
nothing; the user reviews the patch and applies it. As the `generate_test_skeletons` tool it takes
the analysis by its arguments too, from `base_ref` on, and has `service.analyze` run it again
without inference: a deterministic analysis numbers its obligations alike on every run, so the IDs
of a brief name the same obligations in it.

`selection.py` names the test files a change can affect, as `test_selection`, from every changed
path rather than the analyzed ones, so a changed test or script selects the tests that import it.
It reads the head revision from each test file and `conftest.py` through what they import, as
untrusted source under bounds of its own, locating modules by the names `source_layout.py` gives
their paths, and a name that is none of those by every one that ends with it, since a test file too
many costs a run less than one too few. It follows a module to its package's `__init__.py`, a test
file to each `conftest.py` above it, and a `conftest.py` to the plugins it names. A test file
reaching a changed file is selected, with the nearest such file and the first one on the way there
as its reason; one reaching a file that loads modules it does not name, or one never read by
policy, is selected whenever Python changed. A changed file it cannot follow — not Python and not in
`selection.ignore`, never read by policy, or setting up how Python builds or starts — and a head
revision it cannot read whole make the selection the whole suite, with the reasons. The CLI's
`select` subcommand runs this stage alone, on the paths `git_diff/` lists, without analyzing what
changed.

Semantic candidates are immutable and carry their own `(path, symbol)` identity. The three stages that
merge them — rule grouping, model reconciliation, and service deduplication — each return new values,
so no stage can invalidate a key another stage already computed. `service.py` threads a single
`_PipelineState` for omissions, warnings, and truncation, and carries confidence and candidate tests
on a `_ScoredCandidate` rather than in dictionaries keyed separately by identity and position.

An API schema finding's obligations are written from its evidence too (`schema_scenarios.py`):
the field, the value on each side, and the side of the wire the place is on. A request's scenario
sends a value and asks what the operation answers, a response's reads one and asks what the client
does with it, and a standalone schema's names the validator rather than an operation. An `enum`
asks for a value it lost and one it gained, `required` for a request that omits a property each
way, a bound for either side of it, and a keyword no rule names for what it changes. A reusable
component is the place the analysis cannot put on a side, since a `$ref` is compared as text: its
scenario says so and asks for the test at the operations that use it, on whichever side they do. A
finding whose evidence holds both halves of a pair — a response added and one removed, a property
added and one removed — says both. Two sides that read alike once redacted differ "only in what is
redacted", and the delta of an `enum` with withheld or redacted values tells those it gained and
lost, which its two texts no longer do. A delta of a kind no scenario is written from, a
configuration file's or an unparsed document's, keeps its category's scenarios.

Per-category behavior knowledge lives once, in `taxonomy.py`: impact weight, obligation scenario
templates, and candidate-test terminology. Completeness over `BehaviorCategory` is enforced at import
and pinned by a contract test, so extending the taxonomy cannot half-land.

## Coverage grounding

`coverage_map.py` sits between reconciliation and scoring. It is loaded once per analysis, in
`service._load_coverage`, only when a report path is configured, and it never reaches the
filesystem for anything except that one bounded read. Report entries are lookup keys; none of
them is ever opened, so the no-execute invariant is untouched.

The map is immutable once built, so suffix resolution is memoized and the report's candidate paths
are split once rather than per lookup. `status_for` and `counts_for` resolve independently, and
without the cache every finding paid two full `O(report files)` scans.

What it judges is the lines the diff changed, not the symbols around them. Hunks are collected
with `--unified=0`, so their head-side spans are exactly the added or replaced lines;
`service._finding_lines` cuts each finding's evidence spans down to those lines. An evidence span
is a whole symbol — for `<module>`, the whole file — so judging it directly let one uncovered,
unchanged line hide a covered change, and counted lines no diff touched. The summary counts each
changed line once per file however many findings rest on it.

Three hooks consume it:

**Scoring.** `score_risk` takes an optional grounded state and adjusts the existing test-gap
axis only:

```text
test_gap = clamp(static_gap + {uncovered: +10, covered: -15, unknown: 0}, 0, 100)
risk_score = impact*0.35 + critical_path*0.25 + test_gap*0.25 + change_surface*0.15
```

The adjustment is deliberately small. An executed line is real evidence but weaker than a test
that asserts the changed behavior, so coverage nudges the ranking without being able to
override behavioral impact or the critical-path weight. Because the critical-path axis is
scored independently, an uncovered change on a critical path ranks above a covered one on the
same path, and above an uncovered one off it.

**Obligations.** `generate_obligations` receives a per-behavior grounded state and prefers it
over static candidate matching. Obligations merge by normalized Given/When/Then semantics only
between behaviors with the same coverage status, so one obligation can stand for several
behaviors while its status and candidate tests hold for each of them. Once every behavior has
joined, their candidates are pooled from each behavior's own mapping and cut to the per-obligation
cap. Among equal scores the test files take turns, so one file's tests cannot fill every place.
Within a file, and among the files of one turn, each mapping's first choice comes before any
mapping's second, so the order the mapper gave each behavior's tests holds. The change's own tests
keep places in the pool as they do in each mapping. The obligation that
groups high-risk overflow past the global cap reports its least-tested behavior's status. With a
report, each finding's first obligation that asks for a test also names, in its Given, the changed
lines of the finding's own code that no test ran (`service._unrun_lines`,
`evidence_scenarios.with_unrun_lines`):
- **Own lines.** Each delta carries the head-side lines of its symbol's own code that the diff
  changed (`StructuralDelta.own_lines`, set in `analyze._record_own_lines`). They lie inside the
  symbol and outside the symbols it holds, and leave out blank lines, comments, and the docstring;
  for `<module>`, every definition is left out too. They are the same lines that a change no rule
  names quotes.
- **Not run.** `CoverageMap.unexecuted` keeps those the report lists as not executed.
- **Named.** Up to three are quoted, each redacted as evidence is. A line is named once, in the
  obligation that comes first, when several findings of one symbol each ask for a test of their
  own.

An added callable's obligation lists what its own code returns and raises, and every condition on
the path to each, which extraction records for every callable, with what the local variables those
values read are assigned and how the code then changes what they name. Extraction also records what
its own code prints, through `print`, `sys.stdout.write`, or `sys.stderr.write`, each with the
conditions on its path. Where its outcomes tell nothing apart, none or one constant it returns, as a
command's exit status, and it prints, its obligation asks for what it prints instead, line by line.
A private one with something to list keeps that obligation rather than joining its callers', what it
prints included, and so does one that returns and prints nothing but changes in place what outlives
the call: its own instance, in a class there before the change, or what code calling it hands it
from that code's own instance, as a cache. Its obligation lists each such change with the conditions
on its path and asks what it leaves there. A method of a class the change adds shares the class's
state, which a test of the class reaches, and a list its caller makes and returns is what that
caller's obligation asserts. Any other private symbol added joins the obligation of code naming it
as it is, never of code whose names only read like it, and that of another member of its class only
where the change adds the class. One removed joins the obligation of the changed call that stopped
calling it before any other of the code that made it: a handler that code gained says nothing of
what the symbol did. A callable that gave nothing but `None` before the change, and gives nothing
else now, is not asked for the `None` of a changed return where another of its scenarios is on a
condition, a comparison, or an exception handler (`evidence_scenarios.without_empty_returns`): a
test of that `None` passes before the change too. The finding keeps its scenario on the change
beside the return, if it has one, and otherwise joins that other obligation. Extraction marks such a
callable (`extract.gives_nothing`), and a generator, or one annotated to return anything else, is
none. A finding's first obligation also names the input that tells its changed code from a plausible
slip, where that code reads something that calls for one: a record's field whose truth, being
`None`, or type decides a test, as `0` or empty, or missing; the parts of a key a tuple of one
record's fields makes, as two items that differ in one part only; two reads of the calendar clock,
as the date changing between them; and the values a module's listing constant gained. Extraction
records each with its first and last line (`extract.input_hints`), so a part added to a key on a
line of its own counts, and a changed symbol's finding names those its evidence quotes.
A callable that gained optional parameters is asked for two calls: the one that omits them, which the
code before the change passes too, and the one that passes them
(`evidence_scenarios.with_passed_parameters`). The second is left out for a parameter that another
obligation of the callable, or of a function nested in it, shows code reading, and for one a test
passes already (`evidence_scenarios.tested_parameters`). The test index holds what each test's calls
pass, by keyword and by position (`test_mapper.passed_in`), and it is read only where a callable
gained one. A test passes a parameter to the callable by its name, or, by keyword, to a class that
inherits its constructor or to code that calls it, which the call graph finds, at most 200 symbols of
them. A test the change adds or edits also does by giving that keyword to a fixture, or to what it is
parametrized with, whose name says not what it calls.
Two findings that ask for one test still share its obligation, and one that says too little to stand
alone takes the inputs it names along to the obligation it joins, where that one is on the same
symbol, names none, and is not about a call written before the signature changed. A scenario's texts
fit the lengths
the obligation's schema allows: a list too long for them defines fewer variables,
then names fewer paths and outcomes, and any text still too long is cut where no code span is open,
since an obligation that does not validate fails the whole analysis. Once the obligations are
written, a finding on a module's top-level code whose every name is one the change adds, read only
by code with a finding of its own, joins the first of those findings, in its own file first, then in
line order, and its obligation goes with it. A name given a value that lists cases keeps the
finding: a tuple, list, set, or dict written out, or `frozenset`, `tuple`, `list`, `set`, or `dict`
of one, whose items its readers' findings do not list. So do a module finding with other evidence
and a review question. This join runs first, while the findings keep the numbers the call graph's
contexts name them by. Then an unknown finding beside one that names a category, on the same symbol,
joins it unless it is a review question: its evidence is appended to the named finding's, its
obligations point to that finding, and findings and obligations are numbered again, so a scenario
its evidence wrote stays word for word. The named finding keeps its summary, confidence, risk, and
assumptions, and the summary, the change groups, and the baseline comparison read the joined
findings. Then a finding on a method that only declares what its class's implementations define
joins the finding on an implementation the same change touches. Such a method is a member of a
`Protocol`, or an abstract method, whose body holds nothing but a docstring, `...`, `pass`, or a
raise of `NotImplementedError`. The implementation is a method of the same name on a class that
names the declaring class among its bases, or whose name holds the declaring class's name. The
declaration's evidence is appended to the implementation's finding, and its obligations go with it.
One with no such implementation stays, and its obligation asks to test it through each class that
implements it. Last, a finding on an added exception class with nothing of its own joins the finding
on code that raises it. Such a class names an exception among its bases, and its body holds nothing
but a docstring, `...`, or `pass`, with no method and no decorator. Its evidence is appended to the
finding of the first code that raises it, in its own file first, then in line order, and its
obligation goes with it. That code adds a raise of the class, or is a callable the change adds whose
outcomes raise it. One that no finding raises stays.

**Candidate tests.** A run measured with per-test contexts also says which test executed each line:
the coverage.py data file, `.coverage`, that `coverage_map.load_coverage_data` reads beside the
report, or a small report written with its contexts. `service._executed_tests` asks it which context
labels executed each Python finding's changed lines and the report how many of those lines it
measures, and `coverage_map.ContextTests` names the indexed tests each label stands for, a pytest
node ID by its file's longest shared suffix and its names, coverage.py's dotted name by its longest
dotted suffix, never a tie between files. `map_candidate_tests` makes each such test a candidate for
the finding, at 0.65 when it executed every changed line the report measures and 0.55 when it
executed some, added to its other evidence, and among equal scores puts first the test that ran more
of the change.

The data file is a SQLite database, and untrusted: its bytes are read under their own bound and
deserialized into an in-memory connection hardened before its schema is parsed, so SQLite opens no
path, and only the tables coverage.py writes are queried, each an ordinary table. `docs/security.md`
lists the settings.

`AnalysisResult.coverage` reports what the report actually matched — source format, matched and
unmatched file counts, and changed/covered/uncovered line counts — so a reader can audit the
claim rather than take it on faith.

