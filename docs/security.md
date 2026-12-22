# Security and privacy

## Threat model

The repository, refs, filenames, source, tests, README text, configuration, Git metadata, and model
output are untrusted. The target may contain traversal paths, external diff drivers, symlinks,
credentials, prompt injection, invalid encodings, oversized data, or code intended to execute on
import.

## Invariants

- The target repository is never modified.
- Target code is never imported or executed; tests, hooks, interpreters, builders, package managers,
  generators, and non-Git repository tools are never run.
- Base/head refs are resolved to full commits before diff and blob commands.
- Git uses argument arrays, `shell=False`, timeouts, bounded input/output, noninteractive operation,
  disabled lazy object fetching and replacement objects, a scrubbed Git-specific environment,
  literal untrusted pathspecs, `--no-ext-diff`, and `--no-textconv` where relevant. Each child is
  owned for the length of the call so its pipes close deterministically rather than at collection.
- Malformed Git metadata is treated as untrusted input rather than raising past the declared error
  contract: an unparseable `--numstat` count skips that record, and a truncated rename pair ends
  the record stream.
- Caller-selected repository and profile paths must resolve below bounded host-authorized workspace
  roots; the process working directory is the secure default.
- Every Git/config path is normalized and checked; VCS metadata, traversal, absolute/drive/UNC paths,
  reserved device names, and mandatory secret classes are rejected or excluded.
- Repository-local config symlinks must resolve inside the repository, and both sides of a rename are
  checked so renaming a secret-looking path cannot expose its old committed content.
- Binary, oversized, non-UTF-8, credential-named, cache, environment, and control files are omitted
  visibly.
- What a sensitive name is given, the strings it is compared with, what a lookup by it falls back
  on, as in `os.getenv('PASSWORD', '…')`, authorization values, credential-bearing URIs, common
  tokens, and private keys are redacted before evidence, model input, generated prose, output, or
  errors. A string goes as far as its own closing quote. A secret is told by the name beside it or
  by its own form. A name in camel case is sensitive where its last word is, as `dbPassword` and
  `refreshToken` are and `tokenUrl` is not. In Python code the syntax tree also tells it, so it is
  withheld where the analysis quotes it apart from its name: a call within an argument, a changed
  default, one line of several. In an API schema or a configuration file, the names on the way to a
  value do, so it is withheld at any depth under a sensitive one: the `default` and the `enum` of a
  property `password`, and what stands under `credentials`. What only describes a secret, such as
  that property's `type` or `minLength`, stays shown. A string of either can hold a name and its
  secret both, as a description that shows a JSON example does, so each is redacted as the document
  means it, not only as the JSON that shows it escapes its quotes and line breaks. A literal that
  none of these tells is shown, such as that of `compare_digest(token, '…')`, or what `secretKey` is
  given; `docs/decisions.md` lists the others. Where two texts read alike once redacted, an
  obligation says that they differ only in what is redacted, and gives no digest or length of it,
  which a guess could be checked against. The search takes time and memory linear in the text,
  whatever the repository wrote there: no deadline can stop a regular expression that has started.
  `tests/security/test_redaction_inputs.py` and `tests/security/test_secret_literals.py` hold the
  adversarial regressions.
- Decorator arguments are never retained as evidence; only bounded decorator names are recorded.
- AST node count, depth, extracted symbols, similarity candidates, and a cooperative deadline
  covering parsing, matching, and comparison have immutable budgets; files exceeding a budget fail
  closed with explicit incomplete scope. The deadline bounds the work, as 20 seconds of processor
  time, and the wait, as 60 by the clock. One that has been reached is spent, so platform clock
  granularity cannot extend the budget.
- That deadline, and the one on building the call graph across modules, hold inside a file: each is
  checked between two symbols and at each node read of one, or at each set of links found. Between
  two checks the work grows with the file, not with the square of it, and the graph's links, where
  the memory of building it goes, have a ceiling. A check cannot interrupt one step that has
  started, such as Python's parser, which the byte ceiling bounds, and a pass over the source
  before it. `tests/security/test_analysis_budgets.py` holds the adversarial regressions: modules
  of 600 bytes to 800 KB that took minutes or all the memory there was.
- What reaches a change is asked of the linked graph once for each changed symbol, and a
  repository's own configuration may admit thousands. The questions share a budget of symbols
  walked, the answers kept for the next one have a ceiling, and so have the characters that the
  groups of connected changes take, since a group names all that its entry points reach. A question
  past the budget is answered with the symbol alone, changes are never grouped from a part of the
  graph, and a warning says that tests and connected changes may be missing.
- Code is read as changing no behavior only where nothing in its file can run it differently. An
  `if TYPE_CHECKING:` block is set aside only in a file that imports `TYPE_CHECKING` from `typing`
  or `typing_extensions`, or assigns it `False`, and never rebinds it, sets an attribute of that
  name, names it in a string, as `globals()` or `setattr` would, or star-imports another module. A
  literal in a `raise` is a reworded message only when a constructor named as an exception class
  receives it as text, never through another call such as `eval` or `os.system`, and a body that
  differs anywhere else keeps every change. An import changes nothing only when each name it newly
  binds is read by the module's code and named nothing else there before; one nothing reads may run
  anything when it loads. An annotation changes nothing only when evaluating it can run none of
  the project's code, deferred by `from __future__ import annotations` or built only from
  constants, builtin types, and names imported from a standard typing module, none of which the
  file rebinds, sets as an attribute, names in a string, or could receive from a star import of
  another module; and only when no decorator, class decorator, metaclass, base from elsewhere, or
  `__init_subclass__` hook can read it. A type variable changes nothing only when typing defines
  its factory, its arguments run nothing, and only annotations read it, and dropping one is
  always a change. A version string changes nothing only as a literal. A constant a module adds, or
  a private one it removes, changes nothing only when evaluating it can run nothing and it can hold
  no state, a literal, a tuple, a bare name, or a compiled pattern, frozenset, type expression, or
  type variable built only from what runs nothing; when the old file never mentioned an added name
  and it names no builtin, the new file never mentions a removed one, and neither file star-imports
  another module. `tests/security/test_hidden_changes.py` holds the adversarial regressions.
- Candidate-test indexing is bounded by per-file size and aggregate file/byte ceilings; reaching an
  aggregate ceiling marks mapping incomplete instead of silently claiming a complete index.
- No Python file read outside the AST stage, as a test file, a `conftest.py`, or a module the change
  leaves alone, can end an analysis, hang it, or exhaust memory. Before any parse, one linear pass
  refuses a source Python's own parser could not afford, which no deadline interrupts: an import
  naming more than 500 characters, f-strings it would read again for minutes, or more than 1,000,000
  tokens. Reading the test files has a budget of names held for each file and for the index, and
  following the tests into what they import has one of symbols; each has a deadline of 60 seconds
  besides. Names joined from parts stay under 1,000 characters, and a module is looked up by
  at most 64 parts of its name. A file past a bound is reported unread and the rest is kept; a
  search that reaches one gives nothing rather than a part, with a warning. One dense file of a
  megabyte still takes about 900 MB to parse. `tests/security/test_hostile_sources.py` holds the
  adversarial regressions.
- Model input separates trusted instructions from delimited untrusted evidence. Output may reference
  only deterministic evidence IDs and cannot trigger reads, tools, subprocesses, network access, or
  configuration changes.
- The model sees the changed code as the analysis extracts it, expressions and strings but never a
  comment or a docstring, and the README's excerpt. A repository can still write instructions
  there, and the model's prose reaches the report: a finding of its own, an assumption, a proposed
  obligation. That prose is discarded when it repeats 40 or more consecutive characters of what the
  call showed it from the repository, or of its own instructions, since that is the repository
  speaking through the model. Shorter echoes remain possible, and the prose is otherwise only
  redacted and bounded. `scripts/prompt_injection.py` measures this against a model, and
  `tests/security/test_prompt_injection.py` holds the regressions.
- Where the repository keeps its packages is found by comparing the names its test files import with
  its paths, both untrusted. Neither is opened, resolved against the file system, or imported, no
  build configuration is read, and the search is bounded in depth, in the parts of a name, and in
  the places it keeps; past its bound it finds nothing, and the report says so. What a test file
  or a module imports is then spelled with the directory before it, which can be as long as Git
  holds a path, within the same budgets as the names themselves.
  `tests/security/test_source_layout_inputs.py` holds the adversarial regressions.
- Delimiter characters inside untrusted model data are JSON-escaped, and terminal/bidirectional
  controls are rendered visibly in Markdown. Repository text in a code span, a symbol or a path, is
  shown as it is between more backticks than it holds, so it can close neither the span nor its
  line; any other repository text in the brief is escaped as Markdown.
- An ingested coverage report is untrusted input data: bounded by `max_coverage_bytes`, read
  as strict UTF-8, parsed with the standard library, and authorized like any other
  caller-selected path. Its entries are lookup keys only — no path inside a report is ever
  opened, resolved against the filesystem, or executed. Traversal, absolute, drive-relative,
  and UNC prefixes are stripped from keys rather than followed, and a null byte discards the
  entry. XML coverage formats are excluded so no entity-expansion surface exists.
  Its per-test contexts are lookup keys too: a label of more than 1,000 characters, or with names
  that are no identifiers, names no test; a label is only matched against the tests the analysis
  indexed, never written into the brief; and the contexts are bounded at 100,000 tests and 2,000,000
  pairs of a line and a test.
- A coverage data file, `.coverage`, is an untrusted SQLite database, read through the standard
  library's `sqlite3`. Its bytes are read under `max_coverage_data_bytes` and handed to SQLite as an
  in-memory database, so SQLite opens no path and writes no journal beside it. Before the schema is
  parsed, the connection takes no attached database, refuses any value over 1 MB, queries read-only,
  and stops a read that runs past ten seconds; `trusted_schema` is off, so a schema can call no
  function that is not innocuous, and on Python 3.12 or later SQLite's defensive mode is on and
  views and triggers are off. Only fixed queries over the tables coverage.py writes are run, and
  each of those must be an ordinary table, never a view or a virtual table. A file that is no such
  database is a `coverage_unreadable` error.
- Test selection reads the head revision's test files, each `conftest.py`, and the modules they
  import as untrusted source: parsed with `ast` under 2,000 files, 32 MiB, ten seconds, and
  `rules.max_file_bytes` each, never imported or run, with a symbolic link never followed and a file
  never read by policy never named. Code a test runs in another Python, given as `-c` text, is
  parsed one level deep. The ten seconds hold inside a file too. A file it cannot read whole, or a
  bound reached, runs the whole suite. A
  selected path goes into a shell and to pytest, so one holding anything but letters, digits, and
  `_./-`, or starting with `-`, makes the whole suite run instead; the Action reads the outputs
  through the environment, never into its script.
- A baseline analysis is untrusted input data in the same way: bounded by `max_baseline_bytes`,
  read as strict UTF-8, parsed with the standard library, authorized like any other
  caller-selected path, and validated field by field — a path in it must be repository-relative,
  and a category or risk must be a known value. Only those validated fields reach the result and
  the brief, escaped; the baseline's summaries and other prose are never rendered.
- An analysis read for test skeletons is untrusted input data in the same way, under the same
  `max_baseline_bytes`, and the code generated from it cannot be written by it. Its text reaches a
  test file only as comments, each on a line of its own, with every non-printable character — line
  breaks, NUL, and bidirectional controls among them — written as its escape, so it can neither end
  its comment nor reorder what a reviewer sees. Test and class names are ASCII identifiers, the only
  string literal names a pattern-validated obligation ID, and no skeleton takes a name its file
  already binds, which would replace an existing test. Test files are read from the analysis's head
  commit, a commit the analysis names exactly rather than a ref of that name; a symbolic link,
  submodule, excluded file, file that does not parse, or path a patch header would need quoted takes
  no skeleton, and neither does a production module merely named like a test. A new test file goes
  beside a candidate only when that candidate is a test file at the analyzed commit, never over a
  module already at its path, and a candidate path the mandatory exclusions refuse, such as one
  under `.git`, is never looked up. Nothing is written: the result is a patch the user reviews and
  applies, and a skipped obligation's reason has its path escaped too.
  `tests/security/test_skeleton_inputs.py` holds the adversarial regressions.
- A changed YAML or JSON file is untrusted input data, read only to tell whether it is an API
  schema and to compare it: as strict UTF-8 under `max_file_bytes`, at most 200 files and 64 MiB
  of base and head text in all, JSON with the standard library and YAML with a budgeted
  `SafeLoader` subclass that constructs nothing but plain data, so a `!!python` tag is a parse
  failure, and so is a scalar that does not read as its tag says, as in `!!bool maybe`. A document
  is read under a budget of 200,000 nodes, a depth of 64, and 100 aliases, so an alias bomb or deep
  nesting is a schema left unread, never a hang. An alias counts as all the nodes it stands for, as
  deep as they go, while the document is composed, since PyYAML up to 6.0.3 then copies the pairs of
  a mapping at each merge key that names it, and a few hundred characters of `<<: [*base, *base]`
  took gigabytes; a node that holds an alias of itself is refused. The text that aliases repeat is
  counted there too, up to 16,000,000 characters: a long string takes no memory at each of its
  places, and comparing two revisions of it takes time at each. A key that is a number or a date is
  read as its text, since Python looks for one in a mapping where its value alone says, and keys
  chosen to meet there took time that grows with the square of their number; where it looks for a
  string is drawn anew in each process. All the documents of a change share a deadline besides, of
  120 seconds of processor time, asked at each node that is composed and at each schema and each
  value that is compared. One document's parse or copy is not interrupted, and takes seconds at
  most; a document that the deadline stops, or that comes after it, is left unread and the analysis
  says so. The configuration files a repository names come first. An ordered map, a list of pairs,
  and a set are read as lists, so redaction follows the names within them, and what JSON has no form
  for, such as binary data, is written as text once, however many places aliases give it. A document
  with an integer of more than 4,300 digits, or than the process sets as its limit, is left unread
  too: Python reads such an integer in hexadecimal, octal, or binary, as YAML and TOML may write it,
  and raises an error if asked to write it in decimal. A YAML integer of more than 20,000 characters
  is refused before it is read: in base 60, as `1:30:45`, one takes time quadratic in its length.
  Half of a surrogate pair, which JSON and YAML can hold as an escape and UTF-8 does not write, is
  read as the text of that escape, so every string can be written. A symbolic link is never
  read. Nothing a document names is followed: `$ref` is compared as text, and no URL, file, or
  server in it is fetched or opened. What a delta shows is redacted, without what the document gives
  a sensitive name, and cut to 300 characters, and its symbol, a key of the document, to 200; the
  brief escapes both. The place a delta names repeats the keys above it, so each key is written into
  it as far as the 1,200 characters a finding reads of a place, and the path of property names down
  to a change is cut as it is built, keeping the start of its parent's and its own name: a long name,
  or one that aliases repeat at many levels, costs each property and each delta below it that much
  at most, not its whole length. A name that opens a place is kept as far again past its leading
  blanks, which the place strips, so redaction reads what it read of the whole. An alias repeats a
  value without repeating its text, so no text is made of all that it repeats: a parameter is
  matched across revisions by where it goes and its name, as the strings the document holds, and an
  `in` or a `name` that is no string is written as far as a place is read, each string within it
  too, and once for all the operations that share it; and the JSON a delta shows, a security
  requirement's included, is written a part at a time, as far as is read of it. Telling a schema
  that does not parse from a file of no interest searches its text in time linear in its length.
  `tests/security/test_schema_inputs.py` holds the adversarial regressions.
- A configuration file `paths.config_files` names is read the same way, a TOML one with the
  standard library's `tomllib`, under the same budgets. `tomllib` checks none while it parses, and
  keeps a tuple of its own for each table on a dotted key's way, the header's parts and as many of
  the key's: a key of 16,000 parts, in 32 KB, took it 1.0 GB, and 40,000 short keys below a header
  of 1,000 parts 6.4 seconds. So a TOML document is first read as far as where each header, key, and
  value starts and ends, with strings, multi-line ones included, and comments passed over whole, and
  one that the copy would refuse for its depth or its nodes is refused before it is parsed, a key
  or a header as soon as its parts pass the depth budget; the deadline is asked at each header and
  key. Two counts of its characters let most documents through unread: one with fewer `=`, `[`,
  `.`, and `,` than the node budget, and no line of 32 dots, gives `tomllib` no more to build than
  one within the budgets. Within them, `tomllib` still takes up to 300 MB and 2.4 seconds, for
  410 KB of keys of 64 parts, and a megabyte of YAML up to 150 MB. Such files hold secrets more
  often than any other, and every value a finding shows passes the same redaction, so a password,
  what is nested under a key such as `credentials`, a credential-bearing DSN, an `Authorization`
  value, or a token reaches no evidence, model input, or output. The globs are repository-relative
  patterns, validated like `include`; they name files of the diff, never a path outside the
  repository, and a named symbolic link is not read but counted as `unreadable_config_file`, which
  leaves the analysis incomplete. The two revisions are compared in memory that grows with the
  documents read, not with a key's length times the values under it: the dots of each key divide it
  into names, both revisions set their values in one tree of those names, and a dotted path is
  written only for a value that changed, as far as the 1,200 characters a finding reads of one. The
  keys of one revision may hold 200,000 names, each dot one more and each alias counted again, so
  aliases of a key of many dots cannot hold the analysis; past that the file is left unread, as one
  past the budgets of its reading is.
  `tests/security/test_config_inputs.py` holds the adversarial regressions.
- The commits up to the base are untrusted Git metadata, read for the test files that changed with
  the code: through the same Git boundary, with `git log --no-merges --no-renames --no-ext-diff
  --no-textconv`, up to the base commit only, bounded in commits (`rules.max_history_commits`) and
  in output (4 MiB). Paths are NUL-separated and each commit opens with two NULs, so no path,
  however named — a line break in it, or forty hex digits — can pose as a commit, and a path that
  is not UTF-8 or that normalization refuses is skipped. Only a path of the candidate-test index can
  become a candidate, and a log that cannot be read whole costs the mapping its history, with a
  warning, never the analysis. `tests/security/test_history_inputs.py` holds the adversarial
  regressions.
- The plugin makes no direct network request and emits no plugin telemetry.
- Resource prioritization is deterministic and applies only to explicitly configured critical paths;
  it never expands the configured file, line, symbol, evidence, or model-input ceilings.

Expected errors expose safe normalized counts or paths only. Raw source, prompts, provider responses,
environment values, credentials, and absolute repository paths are not returned.

Most names that an error, a warning, or a reason holds are the repository's: a key of its
configuration, a path, a symbol. A terminal shows those messages, and the runner of a CI job reads
them for commands, from standard error as well as from standard output. So each name is shown as
text alone: a character that is not printable, such as a line break, a terminal's escape, or a
bidirectional control, is written as its escape, the `[` of a command such as `##[error]` gets a
backslash before it, and a name of more than 200 characters is cut.
`tests/security/test_message_names.py` holds the adversarial regressions.

## Authorization on the command line

`path_policy.authorized_roots` defaults to the process working directory. That containment exists
because of *who chooses the path*: under Hermes an instructed model supplies `repo_path`, and the
default root is the only thing between a redirected model and the rest of the filesystem.

On the command line a person types the path, and that typing is the authorization. The CLI therefore
populates `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` from the resolved `--repo` plus any `--allow-root`
values when the variable is unset, and restores the environment afterwards so the grant lasts only
for that analysis.

The concession stops there. When an operator has already set the variable, they have expressed a
narrower intent than the invocation, and the CLI never widens it:

- `--allow-root` is refused outright with a distinct argument-error exit code, not merged;
- a `--repo` outside the operator's bound fails with `path_outside_repository`, as under Hermes;
- a filesystem root (`/`, `C:\`) is refused as an authorization root by either path — the CLI names
  the offending flag, and `authorized_roots` refuses it independently;
- `--risk-profile` remains subject to `ensure_authorized_path`, so an external profile requires its
  directory to be named with `--allow-root`, and a symlink out of the repository is refused after
  resolution rather than before.

Nothing else about the CLI differs from the plugin: the same analysis, the same read-only Git
boundary, the same redaction, and the same stable error codes. `tests/security/test_cli_authorization.py`
holds the adversarial regressions for each rule above.

## Authorization under Claude Code

The MCP server in `mcp_server.py` is the Hermes boundary over a different transport, so it keeps the
Hermes rule rather than the CLI's: a model supplies `repo_path`, and no tool argument ever names or
widens an authorized root. Each schema's `additionalProperties: false` rejects any attempt to pass
one, and the skeleton tool's request model forbids extra fields as well. Every path either tool
takes is authorized alike: `generate_test_skeletons` reads its `analysis_path`, or the
`risk_profile`, `coverage_report`, and `coverage_data` of an analysis it runs again, only below an
authorized root.

The one value taken from the host is the project directory. Claude Code does not document the working
directory it starts a plugin server in, but it exports the project root as `CLAUDE_PROJECT_DIR`; the
server changes into it at start-up, so `path_policy`'s default root is the project rather than the
plugin's installation directory. An inaccessible value stops the server before it reads a message.
An operator-set `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` still takes precedence, so a project outside the
operator's bound fails with `path_outside_repository` exactly as under Hermes. The refusal's
remediation names the two real remedies — a path inside the workspace, or an operator listing the
directory in that variable — with the separator, and warns that setting the variable replaces the
default root, so the project must be listed too. A model that receives it can tell the user exactly
what to do instead of trying another path or reading the source to find out.

Stdout carries the protocol and nothing else: while serving, `sys.stdout` points at stderr. Each
message is bounded to 1 MiB and an oversized line is discarded without being buffered whole. One
nested too deep to read is answered as one that is not JSON, and the server goes on. An unexpected
exception becomes a generic JSON-RPC internal error that never echoes its text, and an analysis
failure is returned as a tool result carrying the stable error payload. A successful default result
is the brief as plain Markdown rather than a JSON string, so the renderer's escaping is what
keeps repository content from posing as the server's own structure: names are escaped, expression
evidence stays on prefixed lines inside a fence it cannot close, and the closing comment carries only
the pattern-validated analysis ID. `tests/security/test_mcp_brief.py` plants a forged footer and
heading to pin that. The server runs the deterministic analysis only and never reads
`ANTHROPIC_API_KEY`. The skeleton tool's result is the JSON its Hermes handler returns: a patch
the server never applies, whose generated code the analysis's text reaches only as escaped
comments, as for the CLI.

`tests/security/test_mcp_authorization.py` holds the adversarial regressions for each rule above.

## The GitHub Action's boundary

The action wraps the CLI and adds two calls through `gh`: `scripts/pr_comment.py` reading its
previous comment's baseline digest, and posting the brief. Both match only the comment the
action's own identity wrote, so another participant's comment carrying the marker is neither
edited nor read; the digest is inflated within a fixed bound and validated by the analyzer like
any baseline, so it cannot change what the brief claims. Each call is argument-list-only with
`shell=False`, the untrusted comment body goes through a file rather than the command line, and
the repository and pull-request number are constrained to their documented shapes before they
are interpolated into a `gh api` resource path, so neither can retarget the request at another
endpoint. The envelope and the brief go to files, never to the step's log, where the runner would
read a command out of what they quote; what the analyzer does print there, an error, names things of
the repository as text alone. The analyzer itself still makes no network request and reads no
pull-request API. See [github-action.md](github-action.md).
