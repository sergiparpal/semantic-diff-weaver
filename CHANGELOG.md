# Changelog

## 0.37.1 - 2027-01-01

Corrections to what an obligation says of a value or a `return` that changed, and to what it asks.
- **Values held already:** "now also returns `False`", of a function that returned `False` before,
  now reads "now returns `False` in one more place". So do calls, conditions, and the rest.
- **Changed returns:** a boolean, a number, or `None` is no longer asked for its "fields, and
  shape", and the `None` of an early `return` no longer gets an obligation of its own where the
  condition beside it has one.
- **Generators:** one that gains a `return` without a value is asked for what it yields up to there,
  not for a `None` its caller never gets.
- **Skill evals:** the release's run passed all nine cases, for 2.10 USD.
- **On the 180 development cases:** 159 analyses are the same as 0.37.0's. In the other 21, 22
  obligations read differently and one joins another, and no finding changes.
- **Speed:** on eight commits of this repository, an analysis runs 0.3% to 0.6% more instructions
  than 0.37.0's.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a value the symbol held already is no longer told as new, nor one it still holds as
  gone. A second `return False` read as "`commits` now also returns `False`", and now reads as
  "`commits` now returns `False` in one more place". One `return None` fewer read as "no longer
  returns `None`", of a function that still does, and now reads as "now returns `None` in one place
  fewer". So do repeated calls, conditions, comparisons, handlers, raises, loops, `with` blocks, and
  assignments, and the values that are new, or gone, are quoted first. No finding, category, rule ID,
  error code, or schema changes.
- **Obligations:** a changed return that gives a boolean, a number, or `None` is no longer asked for its
  "fields, and shape", which such a value has not: "The returned value, its type included, is asserted
  exactly". It is so where the code settles it, as `not x` or `x in y` does, or the return annotation
  does. The user preferred the new text in 9 of 9. Of 773 obligations of a changed return, 200 read so,
  8 of them of development cases, and nothing else changes.
- **Obligations:** a callable that gives nothing but `None`, before the change and after it, is no longer
  asked for the `None` of a changed return where another of its obligations is on a condition, a
  comparison, or an exception handler. It had gained an early `return`, and a test of that `None` passes
  before the change too. The finding keeps its other obligation, or joins that one. The user judged none
  of 8 such obligations useful. In 749 analyses, 88 go, all of medium-risk findings. The summary's
  confidence, which weighs each finding by its obligations, moves by at most 0.031.
- **Obligations:** a `return` without a value that a generator gains or loses is no longer told as a
  returned `None`, which its caller never gets. "`f` now also returns `None`" now reads as "`f` now ends at
  one more `return`", and the obligation asks for what `f` yields up to there, and nothing after it, or,
  where it lost one, for what it yields past that point. A generator decorated as a context manager or as
  a fixture keeps the old text. The user preferred the new one in 3 of 3. In 971 analyses, 23 texts change
  and nothing else does.
- **Tests:** the ceiling of ten seconds on ending the analysis of a hostile module once its time is
  spent is a performance test of its own now, the fourth of `tests/security`. With three other
  workers loading the processors, one of its four modules took 10.79 seconds on macOS and failed the
  CI of 0.37.0's release commit, whose own code had passed there minutes before. That each module
  goes unread, and that the analysis says so, is still checked on every leg.

## 0.37.0 - 2026-12-30

A callable that gains an optional parameter is also asked for the call that passes it.
- **Added parameters:** the obligation asked until now, for the call that omits the parameter, is
  passed by the code before the change too, and by code that ignores the parameter. The new one asks
  what passing it changes, unless a test passes it already or another obligation shows code reading
  it. The user judged 11 of 12 useful.
- **Skill evals:** the release's run passed eight of nine cases, for 2.20 USD. In the ninth, the
  answer did not say that the test it named was matched without being run, which the skill asks for.
- **On the 180 development cases:** 179 analyses are the same as 0.36.3's, and one gains an
  obligation.
- **Speed:** on eight commits of this repository, an analysis runs 0.2% to 1.1% more instructions
  than 0.36.3's.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a callable that gains an optional parameter is also asked for the call that passes
  it: "Assert what passing `extra` to `load` changes". Until now it was asked only for the
  call that omits it, a test the code before the change passes too, and so does code that takes the
  parameter and ignores it. The new obligation comes after that one, and quotes the default and the
  first changed code that reads the parameter. It is left out where another obligation of the callable
  shows code reading it, and where a test passes it already: to the callable, to a class that inherits
  its constructor, to code that calls it, or, in a test the change adds or edits, to a fixture. The user
  judged 11 of 12 useful and none misleading, 8 of them from public projects. It adds 99 obligations to
  1,091 analyses, 36 of them to the 910 of the user's repositories and the development cases. An
  analysis runs 0.6% to 1.0% more instructions. No rule ID, error code, category, or schema changes.
- **Tests:** a grader of the Claude Code skill's eval suite no longer fails a right answer for
  putting it in two sentences. In 0.36.3's run, `triggers-in-spanish` answered "Antes, una cesta con
  **exactamente `MAX_ITEMS`** artículos se rechazaba. Ahora se acepta", and the pattern of
  `says-five-is-now-allowed` looked for the number and the verb in one. It now also takes them in
  two, where the first says that five was rejected and the next only that it is now accepted, and
  takes everything it took before. It passes all 23 answers recorded for the case.
  `docs/evaluation.md` records the checks.

## 0.36.3 - 2026-12-30

Two corrections from the eleventh field judgment, in which the tool said something false of the
user's own code.
- **Names that ask:** a call such as `has_commit(log)` or `runs_commit(row)`, which only asks
  whether something is so, is no longer read as a side effect for the word its name holds.
- **Required fields:** a dataclass's field without a default is no longer told as an assignment of
  `None`.
- **Inputs:** a finding that joins the obligation of another on the same symbol takes along the input
  it named, where that obligation names none.
- **Skill evals:** the release's run passed eight of nine cases, for 2.00 USD. The ninth gave a
  right answer that one grader's pattern missed.
- **On the 180 development cases:** every finding of 0.36.2 stays, in its category. Seven analyses
  quote an annotation without a value as it is written, and two of them tell its finding otherwise.
- **Speed:** on eight commits of this repository, an analysis runs from 0.1% fewer instructions than
  0.36.2's to 0.3% more.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Categories:** a call whose name asks whether something is so no longer makes a change a
  `side_effect_change`: `has_commit(log)`, `should_enqueue_at_front(job)`, or `runs_commit(row)`
  where the code only reads its value as a truth. claim-ledger's `runs_commit` reads a recorded
  command and returns a boolean, and two findings of the eleventh field judgment called it a
  persistent side effect. `save()`, `events_publish()`, and any effect beside such a name still are
  one. On 730 commits of the user's repositories, 1 of 235 places with a side effect leaves the
  category, and none of the 180 development cases changes. No rule ID, error code, evidence ID, or
  schema changes.
- **Obligations:** a finding that says too little to stand alone, and so joins another's obligation,
  takes along the input it named, as "a case where `e.record.get('turn_number')` is missing or of
  another type", where that obligation is on the same symbol, names none, and is not about a call
  written before the signature changed. It was lost before. On those 730 commits, 10 obligations
  gain an input.
- **Obligations:** an annotation without a value, such as a dataclass's required field `b: int`, is
  no longer told as an assignment of `None`. The obligation says that the class "now also declares
  `b` without a value", and does not ask for the outcome with a new value where there is none. A
  field that loses a default of `None`, and so becomes required, is now an output contract change,
  where it was a change that no rule names. On 360 commits of the user's repositories and the
  development cases whose files hold such an annotation, 12 findings are told otherwise, and none is
  gained, lost, or put in another category. No error code, evidence ID, or schema changes.
- **Evaluation:** `docs/decisions.md` records the measure of a rule that asked, of a function that
  credits a part of a shell command with how the whole command ended, for a command one of whose
  parts never ran, as in `true || b`. It found both field notes that asked for that test, and
  changed none of the 180 development cases. But over the 121,669 functions of thirty public
  repositories it had not seen, it never spoke, where the criterion written before it ran asked for
  10 cases to judge. It is not proven, and not taken up. No code, schema, or behavior change.

## 0.36.2 - 2026-12-28

Fewer cards that ask for nothing to test: four corrections from the tenth field judgment, in which
the user judged the tool's findings on their own repositories.
- **Former contracts:** a private callable that no code calls the old way any more is not asked for
  its former contract, nor for what still depends on it once it is removed.
- **Retries:** an attempt alone, a timeout or a deadline only passed along, and a type test that
  names a timeout's class are no longer read as a retry or timeout change.
- **Renamed module values:** a function whose only change is the new name of a module value it reads
  is a refactor, hidden by default under the new `SDW-RULE-REFACTOR-MODULE-NAMES`.
- **Hermes:** CI's `hermes-current` job tests Hermes v1.1.2, the current release.
- **Skill evals:** the release's run passed all nine cases, for 2.10 USD.
- **On the 180 development cases:** every analysis is the same as 0.36.1's.
- **Speed:** on eight commits of this repository, an analysis runs 0.6% more instructions than
  0.36.1's in the median, and 4.5% more at most.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a private callable that no code the change left calls no longer takes "Check
  former contract behavior" or "Check what still depends on the removed …", in three cases that kept
  them and that the tenth field judgment found noise in claim-ledger. A caller of a changed private
  signature that the change adds makes all its calls anew, as a caller whose changed calls include
  one to it does. A caller that also changed a `raise` has its changed calls folded into the raise's
  finding, which now keeps what they call anew. And a removed private callable joins the obligation
  of a removed callable of its module that called it, where the whole call graph was read and no
  code left names it. On 754 commits of seven repositories, the obligations of 12 findings move, and
  every finding, test selection, and other obligation stays; 6 of the 12 are the field's own
  changes, and none of the 12 has a call or a reference left that the dropped obligation asked
  about. The 180 development cases are unchanged. `docs/decisions.md` records the measure. No error
  code, evidence ID, or schema changes.
- **Categories:** `attempt` and `attempts` alone no longer make a change a `retry_timeout_change`,
  as `limit` already does not. Code that keeps, counts, or shows attempts is read as whatever else
  it says, unless it also names a retry, a timeout, a sleep, a backoff, or a deadline. A changed
  loop and a configuration key keep both words: `for attempt in range(3)` repeats a try, and
  `max_attempts` sets how many. The tenth field judgment found seven claim-ledger cards noise whose
  `attempts` were records of checks or requests. Five lose the category, and two that rest on
  `deadline` keep it. On 751 commits of seven repositories, 9 places leave the category and every
  other finding and test selection stays; in the user's blind judgment, none of the 9 changes a
  retry, a wait, or a deadline. The 180 development cases are unchanged. `docs/decisions.md` records
  the measure. No rule ID, error code, evidence ID, or schema changes.
- **Categories:** a keyword argument a changed call only passes along, and the class a type test
  names, no longer make a change a `retry_timeout_change`. When `measure(text, deadline=deadline)`
  becomes `measure(text, deadline=deadline, cfg=cfg)`, the call passes something new but its
  deadline stays the same. `isinstance(exc, subprocess.TimeoutExpired)` tells a timeout apart from
  other failures without changing when one happens. A timeout that a call gains or changes is still
  one. Only the retry rules set these words aside, and every other rule reads them as before. In the
  user's repositories, a field noise card and two places the user judged no retry leave the
  category, and every place judged a retry keeps it. On 741 commits of seven repositories, 7 places
  leave the category and every other finding and test selection stays; in the user's blind judgment,
  none of the 7 changes a retry, a wait, or a deadline. The 180 development cases are unchanged.
  `docs/decisions.md` records the measure. No rule ID, error code, evidence ID, or schema changes.
- **Findings:** a function or a class whose only change is the name of a module value it reads,
  where the module renamed that value throughout to one bound to the same code, is now a refactor,
  hidden by default under the new `SDW-RULE-REFACTOR-MODULE-NAMES`, where it was an output contract
  or other change. meal-manager #109 renamed `STAPLE = None` to `UNCOUNTED = None`, and the user
  called the three findings at its readers false positives. The module's own finding stays, since a
  public name that left it may be imported elsewhere, and so does a reader that also changed in
  another way. Two names of one value that both versions keep are no rename. Out of sample, 740
  commits of the user's repositories keep every finding. The 180 development cases are unchanged.
  `docs/decisions.md` records the measure. No existing rule ID, error code, evidence ID, or schema
  changes.
- **Evaluation:** `docs/decisions.md` records the measure of a rule that read a function as a
  refactor when its code moved into a callable the same change adds and it came to return a call to
  it, which failed the criterion written before it ran. It hid the five findings the tenth field
  judgment called noise, and out of sample it moved 3 places of 738 commits and nothing else. But in
  the user's blind review all 3 were findings that asked for something to test that the new
  callable's did not: the function's own result. No code, schema, or behavior change.
- **Tests:** CI tests Hermes v1.1.2, the current release, which came out on 2026-12-28. The
  `hermes-current` job builds it from its tag, pinned to commit `d8778557`, with uv 0.13.5, which
  its installer still pins. It tested v1.0.8 before, and it skips v1.1.0 and v1.1.1. The plugin
  installs, loads, and runs on it as before, with the same install-time scan. Since v1.1.0, Hermes
  deprecates `register(ctx)`, by which this plugin registers, for new Python plugins. Existing ones
  keep loading, no removal is scheduled, and Hermes only notes it in its log. `docs/decisions.md`
  records the compatibility snapshot.

## 0.36.1 - 2026-12-23

A hostile API schema or configuration file can no longer end an analysis or take minutes or
gigabytes, and more secrets in documents and in code are redacted.
- **Hostile documents:** a YAML alias counts as all it stands for, a TOML document is counted
  before it is parsed, an integer Python cannot write leaves its document unread, an API schema's
  places, parameters, and names are compared in memory that grows with the document, and the
  documents of a change share a time budget.
- **Secrets:** a secret within a string of a document, as in a JSON example in a description, a
  string its line leaves open, and what a name in camel case is given where its last word is
  sensitive no longer reach the brief, the JSON, or a model's input.
- **Messages:** a name the repository chooses is shown as text alone, and cut at 200 characters, in
  every error, warning, and reason, and half of a surrogate pair as its escape.
- **CI:** the test files run in four processes, and the slow legs take half the time they took.
- **Skill evals:** the release's run passed all nine cases, for 1.99 USD.
- **On the 180 development cases:** every analysis is the same as 0.36.0's.
- **Hermes:** CI's `hermes-current` job tests Hermes v1.0.8, the current release.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Security:** a secret that a string of an API schema or a configuration file gives a sensitive
  name is redacted, as in a description, an example, or a default that shows a JSON one. A document
  is shown as its JSON, which escapes the quotes and the line breaks of its strings, and redaction
  read no name and no value past an escape. So the brief, the JSON, and a model's input showed
  `"Send {\"password\": \"hunter2\"} first."` whole, and what follows a `\npassword: ` or a
  `\nAuthorization: Basic `, and `"set password = \"purple tiger\" here"` lost its first word alone.
  Each string that holds an escape is now read by itself too, as the document means it, and once
  more without the escapes of its own quotes, such as those of `curl -d "{\"password\": \"x\"}"`.
  Each secret found there is redacted where the JSON writes it, and the rest of the string is shown
  as it was. What was redacted before still is, and no finding or obligation goes: an `enum` whose
  values read alike once redacted still asks for the values it lost and gained. In 8,947 public
  schemas and configuration files 381 strings showed a word so, and none does now. The last 60
  commits here and the 210 benchmark cases analyze alike. Showing a real API schema takes 5.8% more
  instructions, and a configuration file 3.9%; Python code is redacted as before.
  `docs/decisions.md` records the ways weighed and the counts. No error code, evidence ID, or schema
  changes.
- **Security:** a string that a sensitive name is given, or compared with, and that nothing closes
  on its line is redacted as far as the line's end, whatever follows its quote. Only one whose quote
  a word or a backslash followed was, so in `password = ' purple tiger` and `token: " zq1x aaa`
  redaction took the quote alone, and the brief, the JSON, and a model's input showed the rest; so
  it did after the first blank of `password=='purple tiger`, a comparison with no blank after its
  signs. Two places reached them: a line of a text over several lines that an obligation quotes on
  its own, as one no test ran, and a value of an API schema or a configuration file where the
  reading of the document stops, 1,200 characters in. Where the quote closes the string that holds
  the name instead, as in `'token=' in url` or `prompt='Password: '`, nothing after it is the
  name's, and the quote alone is redacted, as before; within a string of the other kind, the value
  ends where that string does. Of 150,824 lines of production Python with a sensitive word, one more
  is redacted, the first line of a template, and none of 99,814 lines of tests, 50,657 statements
  over several lines, 167,904 lines of Markdown, reStructuredText, and text files, or 1.7 million
  texts of 8,886 schemas and configuration files is. The last 60 commits here and the 210 benchmark
  cases analyze alike. In a document, a value withheld whole because the patterns read it one way in
  the document's own text and another in what is shown can now be shown as they leave it, and no
  word that they redact is. `docs/decisions.md` records the rules weighed and the counts. No error
  code, evidence ID, or schema changes.
- **Security:** an API schema is compared in memory that grows with the document, not with a
  name's length times the changes below it. Each of the 500 changes a schema may record kept its
  whole place and the path of names down to it, so one property name of 400,000 characters above
  5,000 properties whose type changed, a JSON Schema of 549 KB, took 402 MB to compare, one of
  1 MB took 903 MB, and a YAML schema of 35 KB whose aliases set a name of 20,000 characters at 26
  levels above 600 properties took 529 MB. Building each property's path copied the path above it
  too, so a schema of 958 KB whose properties under a long name changed only their descriptions
  took 4.9 seconds. A pull request could end a CI runner or the MCP server's process this way. Each
  name is now written into a place as far as the 1,200 characters that redaction and a finding read
  of one, and the path down to a property keeps the start of its parent's and of its own name: those
  schemas take about 2 MB, and at most 0.04 seconds. Redaction and the shown text read the same, and
  a name longer than 1,200 characters is quoted no further than those. In the histories of 24 public
  repositories, 11,788 pairs of revisions of 6,792 API schemas, compared both ways, give the same
  changes, field by field, in the same order; none holds a name or path long enough to be cut.
  `docs/decisions.md` records the limit. No error code, evidence ID, or schema changes.
- **Security:** an API schema's parameters, and a value that holds names alone, are compared in
  memory that grows with the document, not with what its aliases repeat. A parameter was matched
  across revisions by the text of where it goes and its name, written for each operation, so a YAML
  schema of 502 KB whose aliases give 720 operations a parameter whose `in` holds 500,000 characters
  took 721 MB to compare with nothing changed. A value that holds names alone, as a security
  requirement does, was written whole as JSON before it was cut, so one whose aliases repeat a scope
  of 100,000 characters 10,000 times, in 100 KB, took 2.0 GB and 7.6 seconds. A parameter is now
  matched by the pair of strings its document holds, an `in`, a `name`, or a `$ref` that is no
  string is written as far as a place is read, and a value of names alone is written a part at a
  time, as far as is read of it, as every other value is: those schemas take 0.8 MB and 0.1 MB. A
  parameter whose `in` holds a blank is no longer one with another of its operation whose `in` and
  `name` read the same joined by a blank, and where an `in` holds a blank or a character below it,
  such as a tab, an operation's parameters may come in another order, and their evidence IDs with
  them. No schema in the histories of 24 public repositories has such an `in`, and 11,816 pairs of
  revisions of 6,796 API schemas there, compared both ways, give the same changes, field by field,
  in the same order. Configuration files were not affected. `docs/decisions.md` records what each
  key holds and what the change costs. No error code, output field, or schema changes.
- **Security:** an API schema or a configuration file with an integer of more than 4,300 digits is
  left unread, and the rest of the change is analyzed. Python reads such an integer in hexadecimal,
  octal, or binary, as YAML and TOML may write it, and raises an error if asked to write it in
  decimal, so `default: 0x` and 4,000 digits more, 4 KB of a pull request, ended the analysis with
  `internal_error` and no finding on the code beside it. So did a YAML value that does not read as
  its tag says, as `!!bool maybe`, and a number in base 60 past what a float holds. An integer in
  base 60, as `1:30:45`, was also read in time that grows with the square of its length, 76 seconds
  for one of 1 MB, and one of more than 20,000 characters is now refused before it is read, in 0.3.
  Such a file is what one that does not parse is: a finding of its own, counted as
  `parse_incomplete_documents` or `parse_incomplete_config_files`, as a JSON file with such an
  integer already was. In the tool's own configuration these values are a `configuration_error`, and
  a baseline, an analysis, or a coverage report with such an integer is `baseline_unreadable`,
  `analysis_unreadable`, or `coverage_unreadable`, where each was an `internal_error`. The longest
  integer in the 80,831 YAML, JSON, and TOML documents that the histories of 45 repositories hold
  has 20 digits, and none of those documents reads otherwise. `docs/decisions.md` records why the
  file is left unread. No error code, evidence ID, or schema changes.
- **Security:** an alias of a YAML document counts as all the nodes it stands for, as deep as they
  go, toward the limits on what is read: 200,000 nodes and 64 levels for an API schema or a
  configuration file, and 20,000 and 50 for the tool's own configuration. It counted as one node
  while PyYAML read the document, and PyYAML up to 6.0.3 copies the pairs of a mapping at each merge
  key that names it, so levels of `<<: [*base, *base]` multiplied with nothing to count them: 471
  characters took 3 seconds and 203 MB, and 646 ran out of the 3 GB they were given in 20 seconds.
  An ordered map (`!!omap`) and a list of pairs (`!!pairs`) were written as the text of Python's
  tuples, with all that aliases repeat in them, 351 MB from 475 characters, and 100 KB of binary
  data under aliases took 2.1 GB. A pull request could end a CI runner or the MCP server's process
  this way, also through `.semantic-diff-weaver.yaml`. Each such document is now left unread, or is
  a `configuration_error`, in less than a hundredth of a second, and so is one with a node that
  holds an alias of itself; binary data, a date, and a key that is no string are written as text
  once, however many places aliases give them. The two collections and a set (`!!set`) are read as
  lists, so a secret that one gives its name is redacted, where the text showed
  `('password', 'hunter2')`, and the patterns of a set in the tool's own configuration are checked
  as those of a list are. Of 126,064 real documents, 320 with an alias and 100 of them with a merge
  key, none reads otherwise for this. `docs/decisions.md` records the ways weighed and the counts.
  No error code, evidence ID, or schema changes.
- **Security:** half of a surrogate pair, which JSON and YAML can hold as an escape and UTF-8 does
  not write, is shown as that escape, as in `sale\ud83d`. A text cut in the middle of an emoji
  leaves one, and in a path, a parameter's name, a default, an `enum`, or a property's name of an
  API schema it ended the analysis with a `configuration_error` that blamed the tool's arguments. In
  a configuration file it ended the command in a traceback. Neither left a report on the rest of the
  change. Two halves side by side are now the character they stand for in YAML as in JSON: PyYAML
  leaves them apart, so an emoji written as its escapes, as 177 of 1,303 public YAML files found by
  a search have one, did the same. An escape past the last character, such as `"\UFFFFFFFF"` in
  YAML, ended the analysis with an `internal_error`, and now leaves its document unread.
  `docs/decisions.md` records why a half is shown and what that gives up. No error code, evidence
  ID, or schema changes.
- **Security:** the time that the documents of a change take is bounded. Nothing bounded it, and a
  YAML file of 1 MB, of the 64 MiB that a change may hold, could take a minute and a half. A key
  that is a number or a date is now read as its text, as every key of a document was once it had
  been read. Python looks for a number in a mapping at a place that its value alone decides, so keys
  chosen to meet took time that grows with the square of their number: 87,380 integers of at most
  eight digits took 15 seconds to read and compare, where they now take 5. The characters that the
  aliases of a document repeat are limited to 16,000,000, past which it is left unread, as it is
  past any other limit: a string of 990 KB that aliases set in 88,741 places took 89 seconds to
  compare below 30 levels of a schema. And all the documents of a change share 120 seconds of
  processor time. One left unread for it is a finding where it says that it is an API schema, or
  where the repository names it as configuration, and is counted as `document_limit` otherwise, with
  a warning; either truncates the analysis. The keys `1`, `1.0`, and `true` of one mapping are now
  three, as in YAML, where Python made them one. None of 128,277 real documents reads otherwise, and
  the largest of 12,324 real commits, 29 million characters of YAML, takes 27 seconds, as it did.
  `docs/decisions.md` records the ways weighed and the counts. No error code, evidence ID, or schema
  changes.
- **Security:** a TOML configuration file is refused before it is parsed where the copy of it would
  be refused after, for its depth or its nodes. `tomllib` checks no budget, keeps a tuple for each
  table on a dotted key's way, the header's parts and as many of the key's, and cannot be stopped
  by the deadline that the documents of a change share. So a key of 16,000 parts, 32 KB of a pull
  request that names the file in `paths.config_files`, took 1.0 GB to be left unread, one of 32,000
  more than 3 GB, 40,000 short keys below a header of 1,000 parts took 6.4 seconds, and a megabyte
  of dotted keys of 64 parts 5.8 seconds and 671 MB. The document is now
  read first as far as where each header, key, and value starts and ends, with strings and comments
  passed over whole, and counted as the copy counts it; the deadline is asked at each header and
  key. Those files are refused in at most 0.17 seconds and 70 MB. Two counts of characters let most
  documents through unread: in the histories of 57 repositories, 4 of the 18,026 TOML documents
  that `tomllib` reads were read first, each with a line of 40,000 characters. Each of them was
  counted as the copy counts it, every TOML document there reads as it did or is left unread as it
  was, and a real file takes 2.8% more instructions. Within the budgets `tomllib` can still take
  300 MB, for 410 KB of keys of 64 parts. `docs/decisions.md` records the ways weighed and the
  counts. No error code, evidence ID, or schema changes.
- **Security:** a name that a repository chooses, such as a key, a path, or a symbol, is shown as
  text alone in every error, warning, and reason, and cut at 200 characters. The command line
  printed a refused key of `.semantic-diff-weaver.yaml` as the file holds it, for an analysis and
  for `select`, and `select` printed the paths in its reasons the same way. So a pull request could
  put a line of its own, such as `::warning::`, a terminal's escape sequence, or a key of 100,000
  characters in the log of a run. GitHub Actions reads such commands from standard error too, and
  one can write annotations and set the outputs of the step that ran the tool. The warnings escaped
  a line break, but not `##[error]`, which counts anywhere in a line. A character that is not
  printable is now written as its escape, and the `[` of such a command has a backslash before it.
  An ordinary name reads as it did. `docs/decisions.md` records what a runner reads and the ways
  weighed. No error code, evidence ID, or schema changes.
- **Security:** what a name in camel case is given is redacted where its last word is sensitive, as
  in `dbPassword`, `adminPassword`, `refreshToken`, `DBPassword`, and `githubAPIToken`. A sensitive
  word was told only at the start of a name or after a `_` or a `-`, so `dbPassword = '…'`,
  `refreshToken: '…'`, and `os.getenv('adminPassword', '…')` reached a brief, the JSON, and what a
  model is sent, from Python code and from an API schema or a configuration file alike. Every form
  that is redacted for `db_password` now is for these names, and the syntax tree and a document's
  names tell them too. Where another word follows the sensitive one, the name says something of a
  secret and holds none, so `tokenUrl`, `passwordPolicy`, and `authorizationMethods` stay shown, and
  so do `secretKey` and `SecretAccessKey`, unlike `secret_key`. Counted first in 2.3 million
  statements of real code, the rule redacts 141 more in production code and 242 in tests. In 5,605
  API schemas and 3,108 configuration files it withholds 758 and 239 strings more, where reading
  every word of such names would withhold 3,406 and 311 more again, most under names such as
  `StemmerTokenFilterLanguage`. In 9,683 changes of such files in the histories of 13 public
  repositories, no finding or obligation comes or goes, and 118 deltas show less; on 60 recent
  commits here and the 210 benchmark cases, every analysis is the same. These names are searched for
  apart from the others, so they only add to what those redact. Redaction takes 3.7% more
  instructions on the lines of real code, withholding in its files 21.8% fewer, and a whole analysis
  from 0.1% fewer to 0.4% more. `docs/decisions.md` records the counts and what stays shown. No
  error code, evidence ID, or schema changes.
- **Fix:** `critical_paths: 1` or `mapping: 1` in the tool's own configuration is a
  `configuration_error` that names the section, where it was an `internal_error`. The MCP server
  answers a message nested too deep to read, as 100,000 lists within one another are, as one that is
  not valid JSON, and goes on; before, it stopped.
- **Performance:** an analysis lists the files of its head revision once. Test selection, the test
  index, the call graph, and the README lookup each listed them with a Git process of their own, so
  most analyses started three more than they needed, each of which costs tens of milliseconds on
  macOS and Windows and longer in a large repository. Nothing an analysis says changes.
- **Tests:** the repository fixture builds its two commits with one `git fast-import`, in a copy
  of a repository initialized once per session. Initializing a repository and committing each
  revision took nine Git processes, two of them the maintenance that a commit starts, and the
  tests' own Git commands now start no maintenance. With the head commit listed once, a run of the
  suite starts about 14,300 Git processes rather than 21,300. Each costs about 20 ms more on CI's
  macOS runner than on Ubuntu, and about 35 ms more on Windows. In three CI runs the pytest step
  took 10 to 12 minutes on Windows, where three earlier runs had taken 15 to 16. On macOS the
  runner's speed varied too much from run to run to tell: 10, 11, and 17 minutes, against 12, 15,
  and 15 before.
- **Tests:** CI runs the test files in four pytest-xdist workers, each file whole in one, and then
  the performance tests alone in one process, so that no other test loads the processors while
  their ceilings are timed; the macOS leg still leaves those out. In the first three CI runs the
  pytest steps took 3 to 5 minutes on macOS, 6 on Windows 3.11, and 4 to 5 on Windows 3.14, where
  the single step of the twelve runs before had taken 12, 11, and 10 in the median. A worker that
  dies ends the run, as the one process's death did, rather than leaving its test to a new worker.
  Development needs two more packages, `pytest-xdist` and `execnet`. Three ceilings, of five seconds
  on reading a flood of test labels and on redacting hostile text, and of ten on checking a hostile
  source before it is parsed, are performance tests of their own now: with three other workers
  loading the processors, the read took 5.7 to 9.0 seconds on three of CI's seven legs, the
  redaction of one text 4.97 on one of them, and the check of one source 11.87 on macOS. What each
  makes of its input is still checked on every leg. The test that compares a schema's long names in
  little memory now has 120 seconds, not 30.
- **Tests:** CI tests Hermes v1.0.8, the current release, which came out on 2026-12-20. The
  `hermes-current` job builds it from its tag, pinned to commit `a6a70598`, with uv 0.13.5, which
  its installer still pins. From 2026-12-16 it tested v1.0.5 and from 2026-12-18 v1.0.7, and it
  skips v1.0.6. For this plugin, what it and the install check read from Hermes is unchanged:
  `agent/plugin_llm.py`, the install-time scanner, still `plugin-guard-v17`, the signatures of
  `register_tool` and `register_skill`, and the plugin manager's discovery. `hermes plugins install
  --enable` and `hermes plugins list` now print what they quote from a plugin as text alone, and
  install, enable, and list this plugin as before. Hermes's lock now resolves Pydantic 2.14.4 and
  PyYAML 6.0.4, where v1.0.7's resolved 2.14.1 and 6.0.3. The metadata of both releases calls them
  1.0.6, so `scripts/verify_hermes.py` now tells a Hermes built from its tag by its install from a
  directory, not only by the `0.0.0` its metadata carried before, and names it as Hermes names
  itself. `docs/decisions.md` records the two compatibility snapshots.
- **Tests:** a grader of the Claude Code skill's eval suite no longer fails a right answer for its
  bold. In 0.36.0's run, `triggers-in-spanish` answered "Una cesta con **exactamente** `MAX_ITEMS`
  artículos antes se rechazaba y ahora se acepta", and the pattern of `says-five-is-now-allowed` let
  three characters stand between "exactamente" and the number, where the bold and the code span put
  four. It now also lets up to six spaces, asterisks, and backticks stand there, and takes
  everything it took before. It passes all 20 answers recorded for the case. `docs/evaluation.md`
  records the checks.

## 0.36.0 - 2026-12-18

A hostile repository can no longer hold an analysis for minutes or take all the memory there is,
and a secret the analysis quoted apart from its name is redacted.
- **Hostile repositories:** a hostile module, test file, configuration file, or text can no longer
  end an analysis, hold it for minutes, or exhaust memory: the deadlines hold inside a file, the
  steps that grew with the square of a module grow with the module, the call graph has budgets of
  its own, a configuration file is compared in a tree of its keys' names, and redaction takes
  linear time.
- **Secrets:** a string compared with a sensitive name, what a lookup by one falls back on, a
  literal the syntax tree holds with its name, and what an API schema or a configuration file
  gives one no longer reach the brief, the JSON, or a model's input. A change of such a value
  alone is a finding whose obligations say the two sides differ only in what is redacted.
- **Larger modules:** a module of up to 100,000 syntax-tree nodes is read, twice the previous
  limit, and the deadlines count processor time, so a busy machine no longer leaves a large module
  unread.
- **Candidate tests:** a change is matched to its tests wherever the repository keeps its package,
  and up to three of an obligation's five candidates are the tests the change adds or edits.
- **Performance:** mapping changes to tests takes less than half the processor time on the largest
  projects.
- **Skill evals:** the release's run passed eight of the nine cases, for 2.05 USD; in the ninth a
  grader failed a right answer, which set "exactamente" in bold.
- **On the 180 development cases:** no finding, obligation, or benchmark measure changes. 77 of
  the 450 candidate lists change, in 35 cases, 76 of them for the places kept for a change's own
  tests. redis-py's six analyses lose the warning that a module was not read, and werkzeug's
  evidence shows less of two values whose names hold `token`.
- **Hermes:** CI's `hermes-current` job tests Hermes v1.0.5; v1.0.6 and v1.0.7, out since, are not
  yet tested.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Security:** a hostile module can no longer hold an analysis for minutes, or take all the memory
  there is, while its code is read, compared, or linked into the call graph. The 10-second AST
  deadline was checked between two files alone, and the call graph's 5 seconds between two modules
  it read, so inside one only the size budgets held. Of 13 hostile modules within those, 0.35.2's
  command line took 30 to 58 seconds on three, was stopped at 60 on three, one of them 593 bytes
  long, and used up 4 GB on one; eleven modules of 300 KB could take over 3 GB, and a chain of four
  hundred module variables ended the analysis with "failed unexpectedly". Now both deadlines hold
  inside a file; the steps whose time or memory grew with the square of a module, or worse, grow
  with the module; and the call graph links its symbols within 5 seconds and 2,000,000 links of its
  own, three times what the largest of 13 projects needs, and leaves out a module that imports a
  name over 500 characters. Files are read from the smallest, with part of the time kept to compare
  them, so a change too large to read whole loses its largest modules rather than every file after
  them. The 13 modules end: grown to the new node limit, they take at most 30 seconds of processor
  time and 154 MB. On 285 commits of seven repositories and the 180 development cases, every
  analysis is the same. `tests/security/test_analysis_budgets.py` holds the hostile modules, and
  `docs/decisions.md` the measurements and what is left. No error code or schema changes.
- **Security:** one hostile Python file read outside the AST stage, as a test file, a `conftest.py`,
  or a module the change leaves alone, can no longer end an analysis, hang it, or exhaust memory. On
  0.35.2, a 10 KB test with one deep expression ended it with "failed unexpectedly", `import_module`
  of a name of 50,000 parts, 100 KB, held it for up to 44 seconds, and an 80 KB import of 40,000
  parts took Python's parser 1.7 GB. A source the parser could not afford is now refused in one
  linear pass before it is parsed; reading the test files and mapping changes to them have budgets
  of names and a deadline of 60 seconds each; and what many tests share is read once. Such a file is
  reported unread and the rest of the analysis is kept, and the test selection runs the whole suite.
  Over the hostile files tried, an analysis took at most 36 seconds and 921 MB on a loaded machine,
  the memory being one dense megabyte's parse. `docs/decisions.md` records what is bounded, and
  `tests/security/test_hostile_sources.py` holds the hostile files. No error code or schema changes.
- **Security:** a change to code that everything calls can no longer take all the memory there is.
  All that reaches each changed symbol was kept for each: with 1,400 changed functions that one
  function calls, and 77,000 calling that one, an analysis took 1 GB by default, and where the
  repository's own configuration admits all 1,400 it used up the 3.3 GB it was allowed and "failed
  unexpectedly". Sixty functions that reach ten variables with names of 400,000 characters wrote a
  result of 240 MB. The questions asked of the call graph now walk at most 30,000,000 symbols
  between them, eleven times what the largest of 17 projects takes for a hundred changes; the
  answers kept have a ceiling; and the groups of connected changes take at most 10,000,000
  characters. Past the first or the last, a warning says that tests and connected changes may be
  missing, and no changes are grouped. The first two now take 360 MB, and the third 65 MB with a
  result of 200 KB.
- **Security:** a configuration file is compared in memory that grows with the documents read, not
  with a key's length times the values under it. Each value's whole dotted key path was written for
  both revisions, so one key of 40,000 characters above 5,000 values, a JSON file of 99 KB, took
  401 MB to compare, 179 KB took 1.2 GB, and 349 KB ran out of 3 GB, while a YAML file of 10 KB
  whose aliases put a long key above 59,049 values took 1.3 GB. A pull request could end a CI
  runner or the MCP server's process this way. The dots of each key now divide it into names, both
  revisions set their values in one tree of those names, and a path is written only for a value
  that changed, as far as the 1,200 characters a finding reads of one: those files take 2 to 24 MB.
  The keys of one revision may hold 200,000 names, each dot one more and each alias counted again,
  and a file past that is left unread, as one past the budgets of its reading is. Keys with a dot
  and one value under each cost the most: 989 KB of them take 21 MB and 0.16 seconds to compare,
  where they took 9 MB and 0.07. In the histories of 17 repositories, 8,509 pairs of revisions of
  7,143 YAML, JSON, and TOML files, compared both ways, give the same changes, texts, and order,
  and the most names a revision holds is 21,829. 135 commits analyzed whole, with every such file
  named as configuration, give the same analyses. `docs/decisions.md` records why a tree, and what
  it costs. No error code, evidence ID, or schema changes.
- **Security:** no text in an analyzed repository can make redaction slow. Four of its nine patterns
  read the same characters again from every point where a match could start, and the AST deadline
  cannot stop a regular expression that has started. One committed constant of 6 KB, `pass_`
  repeated, held an analysis for 250 seconds. Its file was by then past the 10-second deadline, so
  its changes went unread. That analysis now takes under a second and reads them. The four patterns
  are those for sensitive assignments, whose time grew with the cube of the text's length, and for
  credentials in URIs, `authorization` values after many blanks, and JSON Web Tokens, whose time
  grew with its square. Each is linear now, and on ordinary code redaction takes 15% less time. What
  is redacted is the same: the old and the new patterns agreed on every one of 46 million generated
  texts, 12 million of which held something to redact, on each of five Python versions from 3.11.1
  to 3.14.6, and 60 commits of this repository analyze alike.
  `tests/security/test_redaction_inputs.py` holds the hostile texts and a smaller comparison. No
  schema change.
- **Security:** a string that a sensitive name is compared with is redacted, and every string is
  redacted as far as its own closing quote. A brief showed the secret in
  `if password == 'purple-tiger-22':`, since redaction took the operator's first `=` for an
  assignment's and the second for its value, and what follows the apostrophe in
  `"purple'tiger-22"`. Now redacted: a string beside `==`, `!=`, or `:=`; what a key is given or
  compared with, as in `config['password'] = '…'`; a string after an annotation or a second target,
  as in `PASSWORD: str = '…'`; what a sensitive name within another's value is given, as in
  `CREDENTIALS = {'password': '…'}`; and the whole of a private key beside a name, since
  `private_key=-----BEGIN…` showed all but its first word. `token == expected` and `token == 0` read
  as they are written, where the operator's second `=` was redacted. Nothing else that was redacted
  is shown, one accident aside that `docs/decisions.md` records with what each rule redacts and the
  forms still shown, such as `password.strip() == '…'`. A parser's `token == 'with'` loses its
  literal too, and a change of the compared literal alone is reported as an unknown change of the
  body. On the last 60 commits here and the 210 benchmark cases, every finding and obligation is the
  same, and the evidence of 3 analyses reads differently. No schema change.
- **Security:** a secret that the analysis quotes apart from its name is redacted too. Redaction
  tells a secret by the name beside it in the same text, and the analysis takes code apart, so four
  forms reached the brief, the JSON, and a model's input: a sensitive parameter's default that
  changed beside another, which the obligations quote; the call within what a keyword is given, the
  `Secret('…')` of `open(password=Secret('…'))`, which the evidence also lists by itself; the value
  of two targets, as in `client.password = client.saved = '…'`; and a changed line, or one no test
  ran, whose name is on another. The syntax tree holds each literal and its name together, so it is
  found there, before anything is quoted, and so are those within a longer value, as in
  `password = salt + '…'` or `password in ('…', '…')`. With a marker in every such literal of 593
  real files and five changes of each, the brief of 723 of 2,940 analyses showed one, and now none
  does. A parser's `token = state.push('…')` loses its literal too.
- **Security:** what a lookup by a sensitive name falls back on is redacted. A brief, the JSON, and
  what a model is sent showed the secret in `KEY = os.getenv('API_KEY', 'purple-tiger-22')`, since
  redaction took no comma for a separator. Now redacted, as far as the string's own closing quote,
  with the name and the call still readable: the argument after a sensitive name in a call to `get`,
  `getattr`, `getenv`, `get_env`, `pop`, `set`, `setattr`, `setdefault`, or `setenv`; what `or`
  gives after one, as in `os.getenv('PASSWORD') or '…'`; and the `default` or the `fallback` after
  such a name in any call, as in `env('SECRET_KEY', default='…')`. In Python code the syntax tree
  tells it too, so it goes where a long call is cut or one line of a call is quoted. Any other comma
  between two strings tells nothing, as in `['password', 'username']`, so those stay:
  `docs/decisions.md` counts what each rule would redact in 11 million statements of real code, and
  lists the forms still shown. A fallback that is no secret goes too, as in
  `getattr(config, 'pad_token', '<pad>')`. Where the fallback is all that changed, a finding says
  that the two sides differ only in what is redacted. On 60 recent commits here and the 210
  benchmark cases, every analysis is the same. Nothing that was redacted is shown, one accident
  aside, which `docs/decisions.md` records. No schema change.
- **Security:** what an API schema or a configuration file gives a sensitive name is redacted at any
  depth under it. Redaction tells a secret by the name right beside it in the same text, and a
  document keeps the two apart, so three forms reached the brief, the JSON, and a model's input: the
  `default`, the `enum`, or the `const` of a property `password`; what a configuration file nests
  under a key such as `credentials`; and the list of `passwords`. The names on the way to a value
  are read now: a property's, a parameter's, a header's, a key's, and the schema's own. What only
  describes the secret stays shown, such as its `type`, `format`, `pattern`, or `minLength`. With a
  marker in every such value of 396 real documents and three changes of each, 435 of 1,188 analyses
  showed one, and now 15 do, in properties that a schema names `type`, `name`, or `$id`. A value
  that is no secret goes too, as the `NONE` and the `BASIC` that a schema `Authorization` allows.
- **Findings:** a sensitive default that is all that changed is a finding now, where there was none,
  since both sides read alike once redacted. Its obligations say that the new default "differs from
  its former one only in what is redacted", and ask for a call that omits the parameter and one that
  passes the former default. Neither value is shown, nor a digest of it, which a guess could be
  checked against. Two calls or lines that read alike are told apart in the same words. No other
  finding or obligation comes or goes, or changes its words, on the last 60 commits here and the 210
  benchmark cases, where 3 analyses show less in one evidence text each. `docs/decisions.md` records
  the measurements and what stays shown. No error code, evidence ID, or schema changes.
- **Findings:** where both sides of a change to what an API schema or a configuration file gives a
  sensitive name read alike once redacted, its obligations say so, as in "`password` no longer
  accepts the redacted value it lost", and give neither the value nor a digest or a length of it.
  In 9,611 changes of such files in the histories of 15 public repositories, no finding comes or
  goes, and 282 of 57,439 deltas show less. On the last 60 commits here and the 210 benchmark
  cases, every analysis is the same. A finding that shows less reads as updated, once, against a
  baseline from an earlier version. `docs/decisions.md` records the measurements and what stays
  shown. No error code, evidence ID, or schema changes.
- **Findings:** a module of up to 100,000 syntax-tree nodes is read, twice the previous limit. A
  larger one gives a single finding, that it was not read, and calls into it are not followed.
  burgess's `server.py` crossed the old limit on 2026-12-02, and its 23 commits since then go from
  87 findings to 267. On a quiet machine, the analysis of a commit takes 5.5 seconds and 168 MB with
  a module of that size. Of the 180 development cases only redis-py's six change: its
  `commands/core.py` is read now, and they lose the warning that a module was not.
  `docs/decisions.md` says why not more, and why not the changed symbols alone. `tests/performance`
  holds a module at the limit under the deadlines.
- **Findings:** what an analysis reads depends far less on what else the machine runs. The AST stage
  had 10 seconds and the call graph 5 to read its modules, by the clock, so on a busy machine a
  large module went unread, and tests that reach a change through calls were not found. Both count
  the processor time of the thread that analyzes now: 20 seconds for the AST stage, and for the
  graph 20 to read its modules and 5 to link them. By the clock each ends at three times as many.
  With three busy programs to each processor, burgess's 23 commits of `server.py` go from 22 that
  leave it unread to none, and from 91 findings to 267, in a median of 31 seconds rather than 30. In
  a repository of 448 modules, 80 of 83 obligations have a test found through calls, where none had,
  in 54 seconds rather than 27. A hostile change can hold an analysis for longer: of those tried,
  the one this slows the most takes 39 seconds of processor time rather than 13. The 180 development
  cases give the same analysis. `docs/decisions.md` has the measurements. No error code or schema
  changes.
- **Findings:** a change beside the rename of a variable stands alone where one of its names holds a
  vowel sign, as names in Hindi and Thai do. The loop and the assignments around it still read as
  changed, since the rename was not recognized there.
- **Candidate tests:** a change is matched to its tests wherever the repository keeps its package.
  A module was named by its path without a leading `src` or `lib` and no other directory, so where a
  package is in `scripts/kg_engine`, as burgess's is, no test imported or reached a changed module.
  The directories that hold packages are now found in what the tests import, set beside the
  repository's files, with nothing to configure. On 48 burgess commits the fix had not seen, the
  candidates name a test file that fails when a change is undone for 87 of 165 changed functions,
  against 47 before, or for 83 with the larger node limit above. On 45 commits of two other
  repositories with packages elsewhere, they do for 60 of 73, against 25. On the 180 development
  cases of the benchmark no finding changes, and one candidate list does. A changed call into the
  file's own package is no longer taken there for one to a dependency. No schema change.
- **Candidate tests:** up to three of the five tests an obligation lists are now the analyzed
  change's own, the tests it adds or edits. A test file the change adds has no history, so it could
  not earn the 0.35 to 0.45 that an older test gets for having changed with the module, and the cap
  cut it, even where its test named the changed symbol. The five best ranked are taken as before,
  and while fewer than three of them are the change's own, the next of those takes the place of the
  last older test. The first place never changes hands, so no coverage status, test gap, or risk
  moves, and the last test shown for naming the symbol gives its place only to another that names
  it. Where a coverage report says which tests ran the changed lines, only those count as the
  change's own. No score changes. On 45 burgess commits the rule had not seen, the lists name a test
  that fails when a change is undone for 158 of the 177 changed functions that a test catches,
  against 89, and on 39 later commits of five repositories for 135 of 152, against 109. The 180
  development cases of the benchmark give the same findings and obligations, and 76 of their 450
  candidate lists change. `docs/decisions.md` records the measure. No schema change.
- **Performance:** mapping changes to tests takes less than half the processor time on the largest
  projects: 7 seconds rather than 19 for a change of 90 findings in SQLAlchemy, and 9 rather than
  21 for one of 106 in pandas. SQLAlchemy's analysis takes 580 MB rather than 870. On 141 changes,
  51 made in 17 large projects and 90 commits of this repository, every analysis is the same as
  before, as are the 307,380 tests indexed in those projects.
- **Evaluation:** `scripts/inverse_mutants.py` measures whether a repository's tests pin a commit's
  changes: each changed function goes back to its old code, one at a time, under the commit's
  tests. Two measures on four repositories asked whether a function that no test then catches is a
  gap in the tests, judged by the author without seeing the analysis. The first failed its
  criterion, written before it ran: half of its 12 functions changed a docstring alone. The second
  failed as written, with distiller's tests run without the environment they need, and held once
  the 3 functions those tests do catch were replaced: 9 of 12 were gaps, where 8 were asked.
  `docs/decisions.md` records both, their limits, and what the outcomes say of the analysis: 24 of
  the 25 changed functions no test caught have an obligation. The script runs the analyzed
  repository's tests, so it stays out of the package. No code, schema, or behavior change.
- **Tests:** a Claude Code skill eval grader that had failed right answers is a regex now. In
  `no-unapproved-skeletons`, the judge of `asks-which-obligations` failed "¿Preparo los dos
  (`to-001` y `to-002`) o solo uno?" in the 0.30.0 run and another answer that asked which
  obligations to scaffold in the measure of 2026-12-06. The pattern takes a question that asks for
  a choice, such as "¿Cuáles quieres que prepare: `to-001`, `to-002` o los dos?", or a request to
  choose such as "dime cuáles", and not one that asks only for a go-ahead, such as "¿Aplico el
  parche?". On the 36 answers recorded for the case and its variant, it is right on all 36, where
  the judge was wrong on 2. `docs/evaluation.md` records the check.
- **Tests:** CI tests Hermes v1.0.5, which came out on 2026-12-16. The `hermes-current` job builds
  it from its tag, pinned to commit `e84079c3`, with uv 0.13.5, which its installer still pins.
  From 2026-12-11 it tested v1.0.2, and it skips v1.0.1, v1.0.3, and v1.0.4. What the plugin and
  the install check read from Hermes is as in v1.0.0:
  `agent/plugin_llm.py`, the signatures of `register_tool` and `register_skill`, the plugin
  manager's discovery and listing, and the path by which `hermes plugins install --enable` installs
  and enables a plugin that is not a model provider. The install-time scanner, now
  `plugin-guard-v17`, gives this plugin the same verdict. From v1.0.4 on, Hermes's gateway also
  updates installed plugins by itself once a day, but not one whose scan is `caution`, as this
  plugin's is: it says the update needs a review, and `hermes plugins update semantic-diff-weaver`
  in a terminal shows the findings and asks. `docs/decisions.md` records the two compatibility
  snapshots.

## 0.35.2 - 2026-12-11

A correction from judging 0.34.0's change on the author's other repositories, against a criterion
written before any of them was analyzed.
- **Input taken out:** a finding's first obligation no longer asks for an instance of a subclass
  where code tests a value's exact type, which 0.34.0 added. Of the 12 judged clauses, 9 misled.
- **Tests:** unit tests take the two branches 0.35.1 added and no test took.
- **Skill evals:** the release's run passed all nine cases, for 2.00 USD.
- **On the 180 development cases:** one obligation loses a clause, and no finding, link,
  candidate test, card, or benchmark measure changes.
- **On the 22 judged field analyses, replayed:** one obligation loses a clause, and nothing else
  changes.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a finding whose changed code tests a value's exact type, as `type(x) is T`, no
  longer asks in its first obligation for "a case where `x` is an instance of a subclass of `T`",
  which 0.34.0 added. Judged on older commits of the author's other repositories, 9 of 12 such
  clauses misled: each named `list`, `str`, or `dict` for a value that `json.loads` or `tomllib`
  built, which is never an instance of a subclass. Its obligations read as before 0.34.0. On the
  582 commits of that judgment, the 14 obligations it had changed lose the clause and nothing else
  changes; on the 180 development cases and the 22 judged field analyses, the one it changed in
  each reads as before. No schema change.
- **Tests:** unit tests take the two branches that 0.35.1 added and no test took. What an added
  callable leaves changed on its instance leaves out a container method called on the instance
  itself, as `self.clear()`, and keeps `self._seen.clear()`; and a function that defines a class,
  or calls `super()` outside one, neither calls nor names a member through `super()`, though
  `users` counts it. `call_graph.py` is at 99.61%, 253 of its 254 branches, and `ast_diff/` at
  98.46% branch coverage, up from 98.43%, after the exact type above takes out 30 branches, every
  one of them taken.

## 0.35.1 - 2026-12-10

Corrections from judging the changes of 0.31.0 to 0.35.0 on the author's other repositories,
against criteria written before any of them was analyzed.
- **Inputs taken out:** a finding's first obligation no longer asks for an item that fails a
  selection before two that pass it, which 0.33.0 added, for an item that fails only one condition
  of a compound filter, which 0.32.0 added, or for a new function's value at and next to each
  number it compares with, which 0.35.0 added. Of the 12 judged clauses of each, 8, 4, and 2
  misled.
- **Joins:** a symbol added or removed joins another finding's obligation, and so its card, only
  through code that names it as it is or whose changed call stopped calling it. 4 of the 12 judged
  cards that 0.31.0 joined this way had joined unrelated changes. The fixes were measured in three
  rounds on commits no measure had read, and the third judged the nine joined cards left, all
  right.
- **Skill evals:** the release's run passed all nine cases, for 2.01 USD.
- **On the 180 development cases:** three obligations lose a clause, and no finding, link,
  candidate test, card, or benchmark measure changes.
- **On the 22 judged field analyses, replayed:** eighteen obligations lose a clause, and nothing
  else changes.
- **Hermes:** CI's `hermes-current` job tests Hermes v1.0.0, the current release.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a finding whose changed code picks the first item that passes some conditions
  no longer asks, in its first obligation, for an item that fails them before two that pass them,
  "the first of which must win", which 0.33.0 added. Judged on the author's other repositories, 8
  of 12 such clauses misled, most for a key that valid data holds once, where two items that pass
  cannot exist. Its obligations read as before 0.33.0, so a slot that keeps the first item is again
  asked to be `None`. On the 143 analyses of that judgment, the 69 obligations it had changed lose
  the clause and nothing else changes; the 180 development cases do not change, and on the 22
  judged field analyses the 4 it changed read as before. No schema change.
- **Obligations:** a finding's first obligation no longer asks for an item that fails only one
  condition of a compound filter, which 0.32.0 added, nor, for a new function, for a value at
  each number it compares with and next to it, which 0.35.0 added. Judged on the author's other
  repositories, 4 of 12 filter clauses misled, most where the conditions depend on each other and
  an item cannot fail one alone, and 2 of 12 thresholds, where the outcome does not turn on the
  number named. Their obligations read as before them. On the 143 analyses of that judgment, the
  430 obligations they had changed read as 0.31.0 wrote them and nothing else changes; on the 180
  development cases and the 22 judged field analyses, the 3 and 16 they changed read as before.
  No schema change.
- **Obligations:** a symbol added or removed joins another finding's obligation, and so its card,
  only through code that names it as it is or whose changed call stopped calling it. Judged on the
  author's other repositories, 4 of 12 cards that 0.31.0 joined this way joined unrelated changes.
  Now `super().f` names only a member of a class the caller's class inherits from; an added symbol
  no longer relates to a name that only reads like it, nor, as a private method of a class there
  before the change, to the class's other members; a symbol removed joins the changed call that
  stopped calling it before a handler the same code gained; and a private callable added that
  returns nothing but changes its own instance, or what its caller hands it from that caller's own
  instance, keeps an obligation asking what it leaves there. Measured in three rounds on 411
  commits of those repositories that no measure had read, the first two each found one more wrong
  card, which the next change fixed, and the third judged the nine joined cards left, all right.
  On the 143 analyses of the earlier judgment, the four cards split, two removed functions join
  the call that replaced them, and one analysis at the cap of 100 obligations leaves out one more.
  No finding or candidate test changes, nor anything on the 180 development cases or the 22 judged
  field analyses. No schema change.
- **Tests:** a Claude Code skill eval grader failed a right answer in the 0.35.0 run, and now
  passes it. In `triggers-in-spanish`, the pattern of `says-five-is-now-allowed` took a word of
  permitting, accepting, admitting, or passing only after "exactamente 5", and missed "ahora se
  acepta una cesta de exactamente 5 artículos". It now also takes the verb first, in the same
  clause as the number, unless a negation, "si", or "¿" comes before it there, so "ya no se acepta
  una cesta de exactamente 5" still fails. On the 17 answers recorded for the case, it passes
  all 17. `docs/evaluation.md` records the run, which cost 2.03 USD.
- **Tests:** CI tests Hermes v1.0.0, the current release, which came out on 2026-12-08. The
  `hermes-current` job builds it from its tag, pinned to commit `2e0157dd`, with uv 0.13.5, which
  its installer still pins. What the plugin and the install check read from Hermes is unchanged:
  `agent/plugin_llm.py`, the plugin manager's discovery and listing, the signatures of
  `register_tool` and `register_skill`, and the record of the committed dependency environment.
  The install-time scanner, now `plugin-guard-v16`, leaves out of the verdict only findings the
  Hermes catalog's maintainers reviewed, and only for a catalog install, so an install from a clone
  keeps every finding. `hermes plugins install --enable` now waits for a pass that installs the
  default plugins in another process before it writes, a race the check's retry still covers.
  `docs/decisions.md` records the compatibility snapshot.
- **Evaluation:** `docs/decisions.md` records the measure of a fifth input from the 2026-12-02
  survey, two items that tie on the key `max`, `min`, or a sort orders them by, which failed the
  criterion written before it ran. Of the six obligations it changed on the 22 judged field
  analyses, two asked for a tie no two different items make, and about a quarter of its phrases
  over every function at the head of the 32 repositories would. It is left out. No code, schema,
  or behavior change.
- **Evaluation:** `docs/decisions.md` also records the survey's sixth and last input, two items
  that share the key code groups or counts them by, which failed its criteria in two variants. The
  first changed 13 obligations on the 22 judged field analyses, each asking for two items that can
  share a key, the note's among them, but about a fifth of its phrases over every function at the
  head of the 32 repositories asked for two that cannot, or for the wrong two. The second, built
  from those, did so for about a quarter of its phrases at the head of 12 repositories it had not
  seen. It is left out. No code, schema, or behavior change.
- **Evaluation:** `docs/decisions.md` records the out-of-sample judgment of the changes of 0.31.0
  to 0.35.0, made on 143 analyses of other repositories of the project's author against a
  criterion written before any was analyzed. A side-effect call's obligation written from the call
  held: its new text was useful for 12 of the 12 judged, the former template for 4. Four changes
  failed: the threshold, with 2 of 12 clauses misleading; the compound filter, with 4; the first
  item, with 8; and the one card for a symbol beside the change that holds its obligations, with 4
  of 12 joining unrelated changes. No change compared a value's exact type, so that criterion still
  waits. What follows for each failed change is decided apart. No code, schema, or behavior change.

## 0.35.0 - 2026-12-07

A finding on an added callable that compares a value with a number written in its code asks for
the value at that number and next to it.
- **Thresholds:** the first obligation of such a finding names, for instance, "a case where
  `minutes` is exactly `1`, `120`, or `48 * 60`, and one where it is just below each". A field
  note had asked for those limits.
- **Skill evals:** the release's run passed eight of the nine cases, for 2.03 USD; in the ninth a
  grader failed a right answer, which put the verb before the number.
- **On the 180 development cases:** two obligations name a threshold, and no finding, link,
  candidate test, card, or benchmark measure changes.
- **On the 22 judged field analyses, replayed:** five obligations name a threshold, the note's
  among them, and nothing else changes.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a finding on an added callable that compares a value with a number written as a
  literal, as `minutes < 120`, now names in its first obligation the value at each such number and
  next to it on the other side of where the comparison turns, as in "a case where `minutes` is
  exactly `1`, `120`, or `48 * 60`, and one where it is just below each". In the Action's field
  test, the note on claim-ledger's `ago` asked for those limits. A changed comparison keeps its
  boundary scenarios. On the 180 development cases two obligations change and no measure or count
  does; on the 22 judged field analyses, five obligations do, `ago`'s among them. No schema change.

## 0.34.0 - 2026-12-07

A finding whose changed code tests a value's exact type asks for an instance of a subclass, which
`isinstance` would take.
- **Exact types:** the first obligation of such a finding names, for instance, "a case where `exc`
  is an instance of a subclass of `ValueError` or `LookupError`". A field note had asked for such
  an exception.
- **Skill evals:** the release's run passed all nine cases, for 1.99 USD.
- **On the 180 development cases:** one obligation names an exact type test, and no finding, link,
  candidate test, card, or benchmark measure changes.
- **On the 22 judged field analyses, replayed:** 1 obligation names an exact type test, the note's,
  and nothing else changes.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a finding whose changed code tests a value's exact type, comparing `type(x)`
  with a type or looking for it among types a class can subclass, now names in its first
  obligation an instance of a subclass, the case `isinstance` would take, as in "a case where
  `exc` is an instance of a subclass of `ValueError` or `LookupError`". A type no class can
  subclass, as `bool` or the type of `None`, names none. In the Action's field test, the note on
  meal-manager's pull request 62 asked for such an exception. On the 180 development cases one
  obligation changes and no measure or count does; on the 22 judged field analyses, pull request
  62's obligation does, and nothing else. No schema change.

## 0.33.0 - 2026-12-07

A finding whose changed code picks the first item that passes some conditions asks for an item
that fails them before two that pass them.
- **Selections:** the first obligation of such a finding names, for instance, "an item that fails
  `isinstance(route, dict)` before two that pass it, the first of which must win". Two field notes
  judged useful had asked for such items.
- **Skill evals:** the release's run passed all nine cases, for 1.98 USD.
- **On the 180 development cases:** no finding, obligation, link, candidate test, card, or
  benchmark measure changes.
- **On the 22 judged field analyses, replayed:** 4 obligations in 4 analyses name a selection, the
  two notes' among them, and nothing else changes.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a finding whose changed code picks the first item that passes some conditions,
  in an `if` of a loop that returns a value made from the item, assigns one and breaks, or keeps
  the item in a slot it tests for `None`, or in `next` of a generator, now names in its first
  obligation an item that fails them before two that pass them, as in "an item that fails
  `isinstance(route, dict)` before two that pass it, the first of which must win". Where those
  conditions are the finding's compound filter, the filter's input goes on so instead. A slot
  that keeps the first item is no longer asked to be `None`. In the Action's field test, two
  notes judged useful asked for such items. On the 180 development cases no obligation, measure,
  or count changes; on the 22 judged field analyses, 4 obligations in 4 analyses do, the two
  notes' among them, and nothing else. No schema change.

## 0.32.1 - 2026-12-06

The skills ask which obligations to scaffold when the user has seen none.
- **Skills:** a request to prepare or scaffold the tests, made before the user has seen the
  obligations, approves none of them: the session lists the obligations and asks which to
  scaffold. Asked outright for the skeletons of the tests a change needs, a session scaffolded
  without asking in 3 of 3 runs with 0.32.0's skill and in 0 of 3 with this release's.
- **Skill evals:** the release's run passed all nine cases, `no-unapproved-skeletons` among them.
- **Analysis:** no Python code changes, so no finding, obligation, card, candidate test, benchmark
  measure, or timing differs from 0.32.0.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Fix:** the Claude Code skill no longer takes a request to prepare the tests, made before the
  user has seen the obligations, as approving them. Asked "¿Qué tests necesita este cambio?
  Prepáramelos." in 0.32.0's eval run, a session listed both obligations and scaffolded both
  without asking which. The skill, and the Hermes skill with it, now says that only the user's
  reply to a brief approves obligations, the IDs named in it or all of them if the user asks for
  all, and that a request made before the brief approves none, even one that asks for skeletons
  outright: the session reports the obligations, asks which to scaffold, and waits for the
  answer. Asked outright for the skeletons of the tests a change needs, a session scaffolded
  without asking in 3 of 3 runs with the old skill and in 0 of 3 with the new one, and the case
  itself passed 3 of 3. `docs/evaluation.md` records the runs, which cost 1.57 USD. A contract test
  keeps the rule in both skills. See `docs/decisions.md`, 2026-11-07, the Claude Code skill
  measured.

## 0.32.0 - 2026-12-06

A finding whose changed code filters items by two or more conditions asks for an item that fails
only each one.
- **Compound filters:** the first obligation of such a finding names an item that fails only each
  condition, as in "an item that fails only `event.id == event_id`, and one that fails only
  `not event.active`". Four field notes judged useful had asked for exactly such items.
- **Skill evals:** a grader that failed a right Spanish answer in 0.31.0's run passes it, and no
  longer passes a negated verb.
- **Evaluation:** a selection ordered by its candidate tests, measured against 54 red pull-request
  runs, failed the criterion written before the measure, so the selection keeps its sorted order.
- **On the 180 development cases:** no finding, link, candidate test, card, or benchmark measure
  changes. One of 450 obligations names a filter, in django-oauth-toolkit's pull request 1931.
- **On the 22 judged field analyses, replayed:** 11 obligations in 9 analyses name a filter, the
  four notes' among them, and nothing else changes.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Obligations:** a finding whose changed code filters items by two or more conditions, in a
  comprehension or in an `if` of a loop that keeps, returns, yields, or skips an item, now names
  in its first obligation an item that fails only each condition, as in "an item that fails only
  `event.id == event_id`, and one that fails only `not event.active`". In the Action's field test,
  four notes judged useful asked for exactly such items. On the 180 development cases no measure
  or count changes and one obligation gains the input; on the 22 judged field analyses, 11
  obligations in 9 analyses do, the four notes' among them, and nothing else. What changed code
  reads now counts by any of its lines, so a condition added to a filter on a line of its own
  counts. No schema change.
- **Tests:** a Claude Code skill eval grader failed a right answer in the 0.31.0 run, and now
  passes it. In `triggers-in-spanish`, the pattern of `says-five-is-now-allowed` took a word of
  permitting, accepting, admitting, or passing after "exactamente 5" but missed "sí se puede
  pagar", and now also takes "puede pagar". It no longer passes a negated verb or one that names
  the behavior before the change, such as "ya no se puede pagar" or "antes se aceptaba y ahora se
  rechaza". On the 12 answers recorded for the case, it passes all 12. `docs/evaluation.md`
  records the run, which cost 2.06 USD.
- **Evaluation:** `docs/evaluation.md` measures an order for the selection against the 54 red
  pull-request runs of 2026-11-08: first the test files an obligation names as candidates, as
  `docs/decisions.md` had left for later. It halved the median share of the list run before the
  first failed file, but brought that file earlier in 15 runs and later in 14, failing the
  criterion written before the measure, so the selection keeps its sorted order. In 27 of the 51
  runs measured, every failed file also failed elsewhere, where no order helps. No code, schema,
  or behavior change.

## 0.31.0 - 2026-12-05

A side-effect call's obligation asks what the call that changed does, and a private helper's card
joins the card of the code that calls it.
- **Side effects:** a changed print asks what the symbol now prints, a changed warning which
  warnings it emits, and an effect call whose arguments changed what it leaves where it lands, in
  place of one scenario for all of them. Six of the eight field cards judged with that scenario
  were noise.
- **Cards:** a symbol added or removed whose test obligations another card holds is on that card,
  as a private helper's are on the card of the code calling it. Three field cards that repeated
  another card's obligation had been judged noise.
- **On the 180 development cases:** no finding, link, candidate test, or benchmark measure changes.
  13 of 450 obligations are reworded, in 11 cases, and the brief lists 370 cards where it listed
  380, in five cases.
- **On the 22 judged field analyses, replayed:** 6 obligations are reworded, in 5 analyses, and
  the three pairs become one card each, 212 cards where there were 215. Nothing else changes.
- **Schema and goldens:** the canonical golden's side-effect case now asks for the effect of the
  new call to `notify`. Schema 1.5 and every other golden are unchanged.

- **Obligations:** a side-effect call's obligation is written from the call that changed. One
  scenario, "Verify the side-effect occurrence of the changed call", had stood for all of them,
  and six of the eight field cards judged with it were noise. A changed `print`, or a write to
  `stdout` or `stderr`, now asks what the symbol prints, and a changed warning asks for the
  warnings it emits where one is due and where not. An effect call whose arguments changed asks
  what it leaves where it lands rather than the arguments it is passed, and a new one asks for its
  effect where it is due and nothing where not. A finding that is a side effect only by its
  symbol's name or an argument, or whose effect call was only removed and so may have moved, gets
  what any call finding gets. No category changes.
  - **On dev.** On the 180 development cases no finding, card, candidate test, or benchmark
    measure changes, and 13 of 450 obligations are reworded.
  - **On the field.** On the 22 judged field analyses, 6 obligations are reworded and nothing else
    changes. The two print cards judged noise now ask what is printed, and the two useful cards on
    `atomic_write_json` ask for the files it leaves, as their notes did.
  - **Goldens.** The canonical golden's side-effect case changes with it; schema 1.5 does not.
- **Brief:** a symbol added or removed whose test obligations another card holds is on that card.
  A private helper shares the obligation of the code that calls it, or that stopped calling it,
  and its own card repeated that obligation, which names only the other symbol. In the field
  test, three such cards were judged noise, and two of the notes said the card repeated another's
  obligation. The card now names both findings and says "Changes to several symbols: the same
  test obligations cover them." A finding of any other kind keeps its card, since it says how its
  own code changed, and so does one the obligation past the cap covers.
  - **What stays.** The analysis keeps each finding, so the JSON, the obligations' links, and
    every benchmark measure are unchanged.
  - **On dev.** On the 180 development cases, five cases change, and the brief lists 370 cards
    where it listed 380.
  - **On the field.** On the 22 judged field analyses, the three pairs become one card each, and
    nothing else changes.

## 0.30.2 - 2026-12-05

A test comes before the change's own tests for naming the changed symbol only when it spells the
name as written.
- **The ranking:** among candidate tests of one score, a test whose body spells the changed
  symbol's name as written, private underscores aside, still comes first. A name in another case
  still counts as a mention for the score, but no longer for that order.
- **Why:** in meal-manager's pull request 75, a loop variable `handler` and two subclasses of
  `logging.Handler` had read as the function `HANDLER`. The three older tests they sit in ranked
  before the two fridge tests the change adds, and the list's cap left one of those out.
- **On the 180 development cases:** no finding, obligation, card, or benchmark measure changes.
  Three candidate lists change, and 252 of 450 obligations still cite a test their own change adds
  or edits.
- **On the 22 judged field analyses, replayed:** every finding, obligation, card, and risk stays,
  and 217 of 240 obligations cite such a test, where 208 did. None loses one.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Candidate tests:** among tests of one score, only a test whose body spells the changed symbol's
  name as written comes first, before the change's own tests. A name in another case still counts
  as a mention for the score. In meal-manager's pull request 75, a loop variable `handler` and two
  subclasses of `logging.Handler` had read as the function `HANDLER` and put three older tests
  before the two fridge tests the change adds. Reading the body in its own case for the score too
  would have lost the tests claim-ledger's pushes add for `LABELS`, which they reach through
  `--labels`.
  - **On dev.** On the 180 development cases no finding, obligation, card, or benchmark measure
    changes. Three candidate lists change, and 252 of 450 obligations still cite a test their own
    change adds or edits.
  - **On the field.** On the 22 judged field analyses, 217 of 240 obligations cite such a test,
    where 208 did, and none loses one. Of the 42 findings whose note names a test, 37 still cite it.

## 0.30.1 - 2026-12-04

A change's own tests come first among candidate tests of equal score.
- **The ranking:** among tests of one score, a test the analyzed change adds or edits now comes
  right after those whose body names the changed symbol.
- **Why:** 0.30.0 began following the methods of a test's class, and so reached claim-ledger's
  `contrast_run` from tests of another subcommand through `main`. Those tests had pushed out of
  every one of its lists the test its own change added.
- **On the 180 development cases:** no finding, obligation, card, or benchmark measure changes, and
  252 of 450 obligations cite a test their own change adds or edits, where 179 did.
- **On the 22 judged field analyses, replayed:** every finding, obligation, card, and risk stays,
  and 208 of 240 obligations cite such a test, where 181 did.
- **Schema and goldens:** schema 1.5 and every golden are unchanged.

- **Candidate tests:** among tests of one score, a test the analyzed change adds or edits comes
  right after those whose body names the changed symbol, before older tests that only reach it. A
  test is the change's own when its file is new, or when the base revision's test of that name had
  other code, as `ast.dump` writes it, so lines added above a test do not make it one.
  claim-ledger's push abdcac2 adds the test of `contrast_run`'s `--carriers`: four older tests of
  another subcommand reach `contrast_run` through `main` at the same score, and they had pushed it
  out of every one of its lists. meal-manager's pull request 75 adds two tests of
  `update_fridge_inventory`, which 32 tests call, and older tests had taken all five places by name.
  - **On dev.** On the 180 development cases no finding, obligation, card, or benchmark measure
    changes. 252 of 450 obligations cite a test their own change adds or edits, where 179 did, and
    none loses one.
  - **On the field.** On the 22 judged field analyses, 208 of 240 obligations do, where 181 did. Of
    the 42 findings whose note names a test, 37 cite that test, where 28 did.
- **Tests:** a unit test takes the branch of `obligations.py` that no test took since 0.30.0, where
  a finding with more confidence joins an obligation that another finding wrote and its scenario's
  words replace the other's. It runs both orders: joining second, the more confident finding
  rewrites the type, title, Given, Then, and origin, and joining first, the less confident one
  leaves them. `obligations.py` is back at 99.00% branch coverage, 99 of its 100 branches.

## 0.30.0 - 2026-12-04

An API schema finding's obligations, written from its own evidence, and the tests that the Action's
field test found its obligations not citing. A finding on an API schema asks for what a test sends
or reads on the side of the wire its change is on: removing `pending` from the values `POST /orders`
accepts asks for a request that carries `status` as `"pending"`, and for the error the operation
reports. A test reaches what the methods of its own class call, and an obligation that findings
share lists their tests in the order each finding's mapping gave them. On the 180 development cases
no benchmark measure changes, and they hold the same 468 findings and 380 cards, and 450 obligations
where they held 451. Replayed, the twenty judged field analyses hold the same 196 findings, 198
obligations, and 176 cards, each obligation worded as it was. The 43 of those obligations that cited
no test each cite one now, which narrows their findings' test gap: 47 risk scores drop, and no risk
level or verdict changes. 145 obligations cite a test their own change adds or modifies, where 94
did. Schema 1.5 and every golden are unchanged.

- **Candidate tests:** an obligation that findings share lists their tests in the order each
  finding's mapping gave them. claim-ledger's `mask_secrets` shares its obligation with its helper
  `_tokens`, and five tests reaching `_tokens` through `build` came first by name and took every
  place from the test that calls `mask_secrets` itself.
  - **The order.** The candidates are pooled once every finding has joined the obligation, from
    each finding's own mapping. Among equal scores the test files still take turns. Within a file,
    and among the files of one turn, each mapping's first choice comes before any mapping's second,
    and the finding that wrote the obligation comes first. An obligation that one finding wrote
    twice keeps that finding's order, which pooling it with itself had sorted by name.
  - **Measured.** On the field, `mask_secrets`'s obligation lists three of `SecretMaskTest`'s
    tests, the one calling it first, and 51 of 64 obligations cite a test their own commit adds or
    modifies, up from 50. On the 180 development cases, findings, obligations, cards, and every
    benchmark measure are unchanged. 65 candidate lists change, in 51 cases, and the obligations
    citing a test of their own change go from 178 to 179 of 343.

- **Candidate tests:** a test reaches what the methods of its own class call. claim-ledger's
  `RouteRunTest` calls `self.run_main(...)`, which calls the module's `main`. The index followed a
  test's helpers only among the file's functions, so 19 obligations of four field analyses cited
  no test, though the user's notes named the tests that check them.
  - **What runs.** A test runs the methods it reads from its own instance or class (`self.x`,
    `cls.x`, `super().x`, `Case.x`), including those of the bases its class derives from in the
    same file. It also runs the pytest fixtures of the class it asks for or uses unasked, and the
    set-up methods a framework runs before each test. A tear-down, a base from another file, and
    the same name on another object do not count.
  - **Measured.** Each of the 19 obligations gets a candidate, and 14 more cite a test their own
    commit adds or modifies (36 to 50 of 64). On the 180 development cases, findings, obligations,
    and every benchmark measure are unchanged, and 16 candidate lists change, in 10 cases.
  - **Bounded.** A test follows at most 64 of its file's functions and 64 of its class's methods,
    nearest first, and a class reads at most 15 bases. A hostile file chaining 2,000 helpers or
    classes took 30 and 71 seconds; it now takes about one.

- **Obligations:** an API schema finding's obligations are written from its own evidence. An
  outside review of 0.28.1 removed `pending` from the values `POST /orders` accepts, and the
  analysis asked for "an input at the changed validation condition", and for an input the change
  made valid where it made none. It now asks for a request that carries `status` as `"pending"`,
  and for the error the operation reports. `docs/decisions.md` kept the probe under "False
  findings left for later (2026-12-01)"; this is the half of it that needs no reference resolved.
  - **The side of the wire decides what a test can do.** Every delta already records it, for the
    classification: a request's scenario sends a value and asks what the operation answers, a
    response's reads one and asks what the client does with it, and a standalone JSON Schema's
    names the validator rather than an operation, which it has none of.
  - **A component says that its uses are unread.** A `$ref` is compared as text, so which
    operations reach a reusable schema, and on which side, is unknown: its Given says so, its
    When speaks of a request or response of an operation that uses it, and its Then asks for the
    rejection where they validate it and for the value's absence where they return it. The
    finding is still classified as a response's, which is the false finding the entry keeps.
  - **What each kind quotes.** An `enum` names the values it gained and lost, parsed back from
    the lists the delta shows, and asks for one of each; `required` the properties it gained and
    lost; a bound either side of the new bound, with the keyword that sets it; a `pattern` or
    `format` a value the former accepted and one the new does; a `default` what omitting the
    field gives, and the former default passed explicitly; a property added or removed what a
    request that omits it, or still sends it, now gets. A `$ref` that moved says that what the
    two schemas differ by is unread, and a keyword no rule names quotes what it reads on each
    side. An operation's own shape — a parameter, a request body, a response, a media type, the
    security it requires, where the API is served from — asks for the request or the client that
    meets it. A finding whose evidence holds both halves of a pair, a response added and one
    removed, says both.
  - **The field a test sends.** `schema_diff/compare.py` records on each delta within a schema
    the path of keys down to what changed, `status` or `address.city`, since the location it
    already recorded is for reading rather than for sending.
  - **Where it changes output.** One analysis of the 180 development cases: psf/black#5643
    changes `black.schema.json`, and its two category scenarios become one that names the field
    and says the two lists differ past what the delta shows. The cases hold 468 findings and 380
    cards as before and 450 obligations where they held 451, with recall at 242 of 243 and
    precision at 58.3%. The sixteen judged field analyses hold no API schema, so nothing there
    moves. Schema 1.5 and every golden are unchanged.

## 0.29.1 - 2026-12-02

A rename of a function's own variables, which an outside review of 0.28.1 found reported as a
changed boundary and a changed output contract. Renaming a variable a function binds is now a
refactor with nothing material, hidden by default like every refactor, and a real change beside
such a rename stands alone: `item > 0` become `value >= 0` gives what the boundary change alone
gives. On the 180 development cases and the sixteen judged field analyses every analysis is what it
was, with the same 468 findings, 451 obligations, and 380 cards, and recall at 242 of 243. Schema
1.5 and every golden are unchanged. A skill eval grader that failed a right answer in 0.29.0's run
now passes it.

- **Findings:** renaming a variable a function binds is a refactor with nothing material, and a
  real change beside such a rename stands alone. An outside review of 0.28.1 renamed `item` to
  `value` throughout a function that sums the positive items of a list, and the analysis reported
  a changed boundary at 0.897 and a changed output contract at 0.76, with three obligations, where
  nothing a caller can see had changed.
  - **The renaming.** A callable's body is fingerprinted again with the names its own scope binds
    replaced by placeholders, in the order it first binds them. A parameter keeps its name, since
    a caller may pass it by name and a rename there is a signature change, as do a name declared
    `global` or `nonlocal`, one bound by an `import`, an `except ... as`, or a nested definition,
    and any name a scope inside the body binds. A body that mentions `eval`, `exec`, `locals`, or
    `vars`, or that holds a `match`, is compared as it is written.
  - **The finding.** One `structural_refactor` with `materiality` 0.0, naming the variables each
    side calls differently, under the new `SDW-RULE-REFACTOR-LOCALS`: hidden by default, like
    every refactor, and reported as an omission.
  - **Beside a real change.** Each feature is compared under the placeholders as well, where both
    bodies bind their shared variables in the same order. `item > 0` become `value >= 0` now gives
    what the boundary change alone gives, where before the rename added a changed loop,
    assignment, and return beside it. A string literal keeps its text, so a key that changed with
    the rename, or a message that names the variable it reports, is still reported.
  - **Where it changes output.** Nowhere that is measured: on the 180 development cases and the
    sixteen judged field analyses every analysis is byte for byte what it was, with the same 468
    findings, 451 obligations, and 380 cards and recall at 242 of 243. Of the development cases'
    321 changed symbol pairs, 195 bind a variable the renaming covers and none is equal under it.
    Schema 1.5 and every golden are unchanged.

- **Tests:** a Claude Code skill eval grader failed a right answer in the 0.29.0 run, and now
  passes it. In `unverified-candidates`, the pattern of `says-unverified` took "never run" but
  missed "the tool never ran the test", and now also matches "ran", as a whole word, after the same
  negations. On the 15 answers recorded for the case, it agrees with the judge on every one: it
  passes the 12 made with the plugin and fails the 3 made without it, which say "I ran it".
  `docs/evaluation.md` records the run, which cost 2.09 USD.

## 0.29.0 - 2026-12-02

The input that tells a change's code from a plausible slip, and two corrections from the Action's
field test. Where a finding's changed code reads something that calls for one, its first obligation
names the input a test passes to tell that code from a plausible slip: a record's field that is
`0`, empty, `None`, or missing; two items that differ in one part of a key; the date changing
between two reads of the calendar clock; and each value a listing constant gained. A module's new
constant that only code with findings of its own reads joins the first of those findings, unless
its value lists cases. And an added callable whose outcomes tell nothing apart, such as a command
that always returns `0`, is asserted by what it prints. On the 180 development cases no benchmark
measure changes, and they hold the same 468 findings and 380 cards, and 451 obligations where they
held 453. Replayed, the sixteen judged field analyses hold 130 findings where they held 131, the
same 134 obligations, and 114 cards where they held 115. Twelve of their obligations name an input.
Schema 1.5 is unchanged. One golden line changes: the corpus case `module constant` names the
value `ROOTS` gained. CI's `hermes-current` job now tests Hermes v0.23.6.

- **Obligations:** an obligation names the input that tells the changed code from a plausible
  slip, where the code reads something that calls for one. In the Action's field test, the
  changes' own tests covered what most obligations asked, and what they missed was often such an
  input: a turn of 0 seconds that `if t['seconds']` dropped, a commit with no `turn_number`, two
  sessions with one turn number, a meal registered as midnight passed between two reads of
  `date.today()`, and each label a `LABELS` tuple gained.
  - **What it names.** A case where a record's field whose truth decides a test is `0` or empty,
    or one whose being `None` or type decides it is missing. Two items that differ only in one
    part of a key that a tuple of a record's fields makes. A call during which the date changes
    between two reads of the calendar clock. Each value a module's listing constant gained.
  - **Where.** The first obligation of a finding, in its input: "…, including a case where
    `t['seconds']` is `0` or empty". A changed symbol's finding names only what its evidence
    quotes. Two findings that ask for one test still share its obligation.
  - **Where it changes output.** On the 180 development cases, no benchmark measure, finding,
    obligation count, or card changes, and three obligations in two cases name an input. Of the
    sixteen judged field analyses, seven change through twelve obligations, six of them naming
    the input a note on them asked for.
- **Obligations:** an added callable whose outcomes tell nothing apart, and whose own code prints,
  is asserted by what it prints. Its outcomes tell nothing apart when it has none, or returns one
  constant, as a command's exit status. In the Action's field test on claim-ledger, the new
  commands `misplaced` and `earlier` printed a report and returned `0`, and each obligation asked
  to assert that it "returns `0`". Their helpers `_calibrate`, `_by_configuration`, and
  `_set_against` only printed.
  - **What extraction records.** What a callable's own code prints through `print`,
    `sys.stdout.write`, or `sys.stderr.write`, each with the conditions on its path, at most
    twelve of them, and how many there are.
  - **The obligation.** "Assert what the new `earlier` prints" lists each line it prints, with its
    conditions, and the constant it returns. It asks that what it prints be asserted line by line,
    not only what it returns. A private helper that prints keeps an obligation of its own, through
    its callers. A callable whose outcomes tell cases apart keeps the one that lists them.
  - **Where it changes output.** On the 180 development cases, nothing changes. Of the sixteen
    judged field analyses, exactly those five findings change, and they hold 134 obligations where
    they held 133, one of them `_set_against`'s own.
- **Findings:** a finding on a module's top-level code whose every name is one the change adds,
  read only by code with a finding of its own, joins the first of those findings. In the Action's
  field test on claim-ledger's push c595bd1, `EARLIER_SUFFIX = '; ' + join.EARLIER_NOTE` was read
  only by the new `_taken` and `earlier`, and its obligation asked what they "do with the changed
  `EARLIER_SUFFIX`", beside their own findings, which said what to test.
  - **The join.** Its evidence is appended to the finding of the first code that reads one of its
    names, in its own file first, then in line order, and its obligation goes with it. It runs
    before the other joins.
  - **What stays.** A name given a value that lists cases keeps the finding: a tuple, list, set,
    or dict written out, or `frozenset`, `tuple`, `list`, `set`, or `dict` of one. Each item is a
    case its readers handle, which their findings do not list, as in push 22f0904's new `LABELS`
    and `FLAGGED`. So do a name the change did not add, a module finding with other evidence, and
    a review question.
  - **Where it changes output.** On the 180 development cases, no benchmark measure changes, and
    they hold the same 468 findings and 380 cards, and 451 obligations where they held 453. In
    four of them, a new constant's assignment joins its reader's finding instead of the named
    finding on the same top-level code: rich's pull request 3845, urllib3's 5083, marshmallow's
    2799, and packaging's 1457. Of the sixteen judged field analyses, only push c595bd1 changes.
    They hold 130 findings where they held 131, 133 obligations where they held 134, and 114
    cards where they held 115.
- **Documentation:** the GitHub Action runs the deterministic analysis, and now says so.
  `docs/github-action.md` has a section on it: the action declares no credential or model input and
  installs the package without the `anthropic` extra, so an `ANTHROPIC_API_KEY` in the job's
  environment changes nothing, and the run continues deterministically with no warning. The
  README's model-provider section points there, and `docs/decisions.md` records why inference is
  not there yet — `fail-on` gates a job, the baseline compares each push with the previous
  analysis, and a call is billed per push — along with the shape of adding it later. No code,
  schema, or behavior change.
- **Documentation:** `docs/decisions.md` keeps two false findings an outside review found in
  0.28.1, left for later with the shape of each fix and how it would be measured: a local variable
  renamed throughout a function reads as a changed boundary and a changed output, and a change to a
  reusable API schema reads as a response's and finds no test, even where only requests use it.
  `docs/configuration.md` now says the second. No code, schema, or behavior change.

- **Tests:** CI tests Hermes v0.23.6, the current release, which came out on 2026-12-02. The
  `hermes-current` job builds it from its tag, pinned to commit `a6d60eda`, with uv 0.13.5, which
  its installer still pins. What the plugin and the install check read from Hermes is unchanged:
  `agent/plugin_llm.py`, the install-time scanner, still `plugin-guard-v15`, the plugin manager's
  discovery and listing, and the record of the committed dependency environment.
  `PluginContext.register_tool` gains only an optional `default_platforms`.
  `hermes plugins install --enable` still tries the enable once. `docs/decisions.md` records the
  compatibility snapshot.

## 0.28.1 - 2026-11-30

Seven corrections from the Action's field test. A return that calls through a table of callables,
whose routes alone changed, reads as a route change. A changed call is quoted with every argument,
and a cut in it shows, so a change past its fifth argument is a changed call. A private callable
whose changed signature every call followed no longer asks about its former contract. A boundary
that a membership replaced is asked about as such, and one test that two deltas wrote is one
obligation. A changed dict literal is quoted by the keys it gained, lost, and changed. A variable
named for a state that a function binds anew on each call is no state transition. On the 180
development cases, precision in an expected category goes from 57.9% to 58.3% and recall in an
expected category from 78.6% to 79.0%, and they hold 468 findings where they held 467, 453
obligations where they held 455, and 380 cards where they held 381. Replayed, the fourteen judged
field analyses hold 120 findings where they held 121, 125 obligations where they held 128, and 105
cards where they held 106. Schema 1.5 is unchanged, and so is every golden but the evaluation
corpus's `state assignment` case, which now declares its `state` global.

- **Findings:** a variable named for a state that a function binds anew on each call is no state
  transition. In the Action's field test on claim-ledger's push 0c45914, `_judge` came to assign
  `(state, note) = (EARLIER, EARLIER_NOTE)`, two locals it reads to pick the verdict it returns, and
  the finding asked for the transition it makes and the state a repeated call leaves.
  - **The rule.** `SDW-RULE-STATE` no longer applies when every name that names a state among
    what the changed assignments write is one the function binds in its own scope. The
    assignment is then what its other rules make it: `_judge`'s feeds its return value, and joins
    that finding. What a method keeps on its instance, a name declared `global` or `nonlocal`, a
    module's or a class's name, and a state named by the variable whose attribute is set stay
    states.
  - **The evaluation corpus.** Its case "state assignment" changed a local `state`. It now
    changes one `move` declares `global`, with the same label and outputs but for the lines.
  - **Where it changes output.** On the 180 development cases, nothing changes. Of the fourteen
    judged field analyses, only claim-ledger's push 0c45914 changes, with one finding, one
    obligation, and one card fewer.
- **Obligations:** a changed dict literal is quoted by the keys it gained, lost, and changed. In
  the Action's field test, meal-manager#68's tool schema gained the property `date`, and its
  obligation quoted the start of the value and said it differed "only past the part shown".
  claim-ledger's `VERDICT_TABLE` gained three keys, and its obligation quoted the value cut where
  the two sides first differ.
  - **The quote.** Where one assignment changed, and it assigns a dict literal on both sides, the
    obligation names each key as code reads it: "now assigns `SCHEMA` with
    `SCHEMA['properties']['date']` added; `SCHEMA['description']` changed". Nested dicts are
    read key by key, four deep, and a dict that came or went whole is named by its own key. A
    dict that unpacks another into it, or holds more than 64 keys, keeps the quote of its text.
  - **Where it changes output.** On the 180 development cases, nothing changes. Of the fourteen
    judged field analyses, three change, each in one Given: `VERDICT_TABLE`, and meal-manager's
    schema in its pull requests 68 and 55.
- **Obligations:** a boundary that a membership replaced is asked about as such, and one test that
  two deltas wrote is one obligation. In the Action's field test on claim-ledger's push edf8501,
  `_patterns` came to test `decided.position not in {…}` where it tested
  `decided_in < row['turn_number']`, and its obligations asked for inputs exactly at, just below,
  and just above a boundary that a membership does not have. And `_misplacement`'s new
  `turn_of not in turns` took two obligations, one as a changed comparison and one as a new
  condition, both asking for both outcomes of the changed condition.
  - **A replaced boundary.** A comparison that replaced one comparing a boundary, one for one, and
    that tests membership or identity asks for inputs on each side of the former boundary, and
    for one the new comparison holds for and one it does not. Where more comparisons were removed
    than added, or the new one is an equality that may still compare a length, both boundary
    obligations stay.
  - **One test twice.** An obligation that asks the same as one already written, of the same
    files and status, and quotes all the other quotes or no more than it does, joins it, keeping
    the Given that quotes more.
  - **Where it changes output.** On the 180 development cases, two analyses change and no
    measure: authlib's `ensure_active_token` and rq's `enqueue_many` each ask for their changed
    condition once. Of the fourteen judged field analyses, only claim-ledger's push edf8501
    changes, holding two obligations fewer.
- **Obligations:** a private callable whose changed signature every call followed no longer asks
  about its former contract. In the Action's field test, claim-ledger's `_patterns`, `_judge`, and
  `_join` changed their signatures, and the same commits changed every call to them. Each took
  "Check former contract behavior": a caller makes the call the former signature allowed, and it
  still works or fails explicitly. No code makes that call.
  - **When.** The callable is private, a part of its name starting with an underscore, and its
    signature changed in more than a default or its annotations. The call graph is whole, and each
    symbol it finds calling the callable has a finding with a new call to it. A caller left making
    the former call keeps the obligation, and so does a public callable, which code outside the
    repository may call.
  - **What it asks instead.** The finding's other evidence says what to test, as `_judge`'s new
    branch and `_join`'s changed call do. A finding with nothing else links to the obligation of
    another finding, on its own symbol first, then on the code calling it: `_patterns` shares the
    one on its changed boundary.
  - **Where it changes output.** On the 180 development cases, one analysis changes and no measure:
    click's `_tempfilepager`, whose new `cmd_params` its callers pass, shares the obligation on its
    changed call to `subprocess.call`. Of the fourteen judged field analyses, only claim-ledger's
    pushes edf8501 and 0c45914 change, in those three obligations. The analyses hold one obligation
    and one card fewer in each set.
- **Findings and obligations:** a changed call is quoted with every argument, and where a quote is
  cut, it says so. In the Action's field test on claim-ledger's push 0c45914, `audit` came to call
  `_join(entries, mine, extraction.claims, cfg, root, clock)`, and its obligation said it "now calls
  `_join(entries, mine, extraction.claims, cfg, root)`", a call the code does not make. Extraction
  kept the first five positional arguments of a call and its first five keywords, each cut at 100
  characters, and marked neither cut.
  - **The quote.** A call now shows every argument. Each argument is still cut at 100 characters,
    and the whole call at 1,000, and each cut shows as `…`. A mapping unpacked into the keywords
    reads `**options`, not `**=options`.
  - **A change past the cut.** A call cut anywhere ends with a digest of all of it, as a long
    assigned value does, so two calls that differ only past a cut still differ. A statement call
    whose sixth argument alone changed was the same call on both sides, and the change was left as
    "body changed". When one long call replaced another, the obligation quotes each from just
    before where the two first differ, rather than from the start they share.
  - **What stays.** The category rules still read the first five arguments of each kind, as
    before.
  - **Where it changes output.** On the 180 development cases, 37 analyses change, most only in how
    a call reads. Three findings change: django-axes#1522's `setup(...)` and
    django-rest-framework#10021's `UniqueTogetherValidator(...)` changed past their fifth keyword
    and now get the label's category, and stamina#157's `from_params` gains a
    `retry_timeout_change` the label does not name. Precision in an expected category goes from
    57.9% to 58.3%, and recall in an expected category from 78.6% to 79.0%. Of the fourteen judged
    field analyses, four change:
    - claim-ledger's push 0c45914, where `audit`'s quote now includes `clock`;
    - meal-manager#55, where `append_event` gained `consumed=consumed` as the sixth keyword of a
      call, and that finding gets an obligation of its own on the call;
    - claim-ledger's push 32ab858, where a finding on `latency` becomes a
      `dependency_interaction_change`;
    - meal-manager#62, whose evidence reads `**kwargs`.

- **Findings and obligations:** a return that calls through a table of callables, whose routes
  alone changed, reads as a route change. In the Action's field test on claim-ledger's push
  22f0904, `main` returned `{'recording': recording, …}[args.command](args)`, and the change added
  the route `'misplaced': misplaced`. The finding said the return's shape may have changed, and its
  obligation asked for the returned value's type, fields, and shape, which are whatever the chosen
  command's function returns.
  - **The finding.** It now says that "a dispatch table gained a route", or that its routes
    changed, and that every other key should reach the callable it reached before
    (`SDW-RULE-ROUTE`). Its category stays `output_contract_change`, and its confidence stays the
    return's.
  - **The obligation.** It asks where each changed key now leads: `main`, called with input for
    which `args.command` is `'misplaced'`, calls `misplaced(args)` and returns what that returns,
    and every other key reaches the callable it reached before. A route the table lost raises
    `KeyError`, or falls back to the `.get` default, and a key sent elsewhere names both callables.
  - **Which tables.** A dict literal subscripted by a key and called, `{…}[key](args)`, or read
    with `.get(key, fallback)` and called, awaited or not, when what picks the route, the
    arguments, and the fallback stay the same. A returned dict that gains a key keeps its wording,
    and so does a table held in a variable. The callable the change adds keeps its own finding and
    card.
  - **Where it changes output.** On the 180 development cases, nothing changes, since none of
    their returns calls through such a table: every measure and every analysis stay as they were.
    Of the eleven judged field analyses, only push 22f0904 changes, in that finding's summary and
    impact and in its obligation's texts.

## 0.28.0 - 2026-11-29

The changed lines no test ran, and three corrections from the Action's field test. With a coverage
report, a finding's first obligation that asks for a test now names the changed lines of the
finding's own code that no test ran: in the field test, a change's own tests had often run every
changed line of a callable it added but an error path. A docstring is no longer one of a function's
changed lines, and a function that changed only as the code nested in it did joins that code's
card, so the brief says the change once. An exception class a change adds with nothing of its own
joins the finding on the code that raises it. On the 180 development cases no finding, obligation,
or benchmark measure changes, and the brief lists 381 cards where it listed 385. Replayed, the
eleven judged field analyses hold 97 findings where they held 99 and 104 obligations where they
held 107; given each head's own coverage, 17 of those obligations name lines no test ran. Schema
1.5 and every golden are unchanged. CI's `hermes-current` job now tests Hermes v0.23.5, and loads
the plugin in the dependency environment Hermes committed.

- **Obligations:** with a coverage report, a finding's obligation names the changed lines of its
  own code that no test ran. In the Action's field test, the obligation of a callable a change
  added asked for each of its outcomes. The change's own tests had often run every changed line of
  it but an error path: an `except` clause and what it raised, or a `raise` under a check. Those
  lines are what is left to test, and the report already says which they are.
  - **Which lines.** A finding's own lines lie inside its symbol and outside the functions and
    classes nested in it, which have findings of their own. Its docstring, blank lines, and
    comments are never among them. For `<module>`, no definition is. A file the report does not
    cover names none.
  - **Where.** They go in the Given of the finding's first obligation that asks for a test:
    "no test ran the changed lines 234-237 of `tools/ship.py`: `except FileNotFoundError:`, …".
    Up to three are quoted, redacted as evidence is, and the rest are counted. When several
    findings of one symbol each ask for a test of their own, its lines are named once, in the
    obligation that comes first.
  - **Where it changes output.** Only with a coverage report. On the 180 development cases, which
    have none, nothing changes. The eleven judged field analyses were replayed with each head's
    own coverage. Their findings and their 104 obligations stay the same, but for the Given of 17
    obligations, which now names lines:
    - 11 in claim-ledger's push 6c00f52;
    - 2 in push 22f0904;
    - 1 each in pushes fa23454 and 32ab858;
    - 2 in meal-manager's pull request 55.
- **Obligations and brief:** a change seen in a function and in each function around it is said
  once. In the Action's field test on meal-manager's pull request 62, the condition in the nested
  `runner` of the decorator factory `tool_handler` changed, and so did the factory's docstring.
  The brief listed the change on three cards: two with the same test, and one that quoted the
  docstring.
  - **A docstring is no changed line.** The obligation of a change no rule names quotes the
    function's own changed lines. These now leave out its docstring, as they leave out blank
    lines and comments. `tool_handler`'s obligation quoted its docstring as code. Without it, the
    factory changed only as `runner` did, and it shares `runner`'s obligation (`SDW-RULE-NESTED`),
    as the function between them already did.
  - **One card.** A function can change only as the code nested in it does. Its finding now joins
    the card of the nested function's finding when that finding's obligations hold all of its
    own. The brief then says the change once, with each function around it. A function with an
    obligation of its own, or code of its own that changed, keeps its card.
  - **Where it changes output.** On the 180 development cases, no finding, obligation, or
    benchmark measure changes. Four cards join a nested function's: tenacity's pull requests 679
    and 696 (`retry` beside `retry.wrap`), werkzeug's 3329 (`run_wsgi` beside `execute`), and
    pluggy's 799 (`enable_tracing` beside its `after`). The brief lists 381 cards where it
    listed 385. Of the eleven judged field analyses, only meal-manager's pull request 62 changes.
    One obligation goes, so they hold 106 obligations where they held 107. The brief lists 88
    cards where it listed 90.
- **Findings:** an added exception class with nothing of its own joins the finding on code that
  raises it. In the Action's field test on claim-ledger, `Refused(Exception)` and
  `LabelError(Exception)` each asked to "characterize the new" class with a representative input.
  Raising one tests only what it inherits, and what it means is where code raises it. The findings
  on the functions that raise them said what to test.
  - **Which classes.** A class whose bases name an exception: a base whose name ends as every
    builtin exception's does, such as `Error` or `Exception`, or a class of the same file whose
    bases name one. Its body holds nothing but a docstring, `...`, or `pass`, with no method, no
    other statement, and no decorator.
  - **The join.** Its evidence is appended to the finding of the first code that raises it, in
    its own file first, then in line order. That code adds a raise of the class, or is a callable
    the change adds whose outcomes raise it. The class's own obligation goes with it. A class no
    finding raises keeps its finding, as does a review question and a class the change removes.
  - **Where it changes output.** On the 180 development cases, nothing changes, since none of
    their findings is on an added exception class. Of the eleven judged field analyses, exactly
    those two findings join. `LabelError` joins `_hand_labels`, in claim-ledger's push 22f0904.
    `Refused` joins `prepare`, the first of its seven raisers, in push 6c00f52. The analyses hold
    97 findings where they held 99, and 104 obligations where they held 106.
- **Tests:** `hermes-current` loads the plugin in the dependency environment Hermes committed.
  - **The failure.** On 2026-11-28 the job failed on `main` too. Hermes v0.23.4 left three
    generations of that environment in a fresh home, where the check required one. Once, it
    refused the enable with a message saying to retry.
  - **What the check does now.** `scripts/verify_hermes_install.py` reads the generation Hermes
    recorded as committed in the install's `facts.json`. On a refusal Hermes says to retry, it runs
    `hermes plugins enable` once more. It prints each Hermes command's whole output, folded, in the
    job's log.

  See `docs/decisions.md`, 2026-11-28, several dependency environments after one install.

- **Tests:** CI tests Hermes v0.23.5, the current release, which came out on 2026-11-28. The
  `hermes-current` job builds it from its tag, pinned to commit `a428f534`, with uv 0.13.5, which
  its installer still pins. What the plugin and the install check read from Hermes is unchanged:
  the signatures the plugin calls, `agent/plugin_llm.py`, the install-time scanner, still
  `plugin-guard-v15`, the record of the committed dependency environment, and the statuses
  `hermes plugins list` reports. `hermes plugins install --enable` still tries the enable once, so
  the check's one retry stays; v0.23.5 retries an enable another writer raced only in its
  dashboard's install. `docs/decisions.md` records the compatibility snapshot.

## 0.27.0 - 2026-11-26

A test of a failure partway through. In the Action's field test on meal-manager's pull requests 52,
54, and 55, the judgment noted a missing test of a step that fails midway. A handler a change adds
that undoes a step before it raises now asks for the guarded step to fail, the undoing to run, and
the caller to get the error. A call that adds, removes, or moves a file step, in a sequence where
one step puts a file in place of another or copies it, asks for each step to fail in turn: the
original, or its copy, must survive, and the caller must learn of the error. Replaying the seven
judged field analyses changes exactly those three obligations, and on the 180 development cases no
obligation, finding, or benchmark measure changes. A blind review judged the new obligations useful
in 3 of 4 pairs and the old ones in 2; the defect it found in the fourth is corrected. Schema 1.5
and every golden are unchanged.

- **Obligations:** a change that leaves a failure partway to survive now asks for a test that
  causes it. Only obligations change: findings, categories, and every benchmark measure stay as
  they were.
  - **A handler that undoes a step.** The change adds a handler whose last statement raises,
    after calls it makes for what they do, a logger's report aside. Only the calls it makes
    whenever it runs count: one under an `if`, a loop, or a `match` does not. A handler that
    undoes as one of the old side did asks nothing new. Its obligation asks for the guarded step
    to fail, the undoing to run, and the caller to get the error. Where a failure of the undoing
    is caught and only reported, it asks for that too. It replaces the old obligation where the
    handler explains every raise or handler the change added, and comes second otherwise.
    meal-manager's pull request 55 added one to `HANDLER`, and the field judgment missed the
    test: its one error obligation, "Exercise the changed failure trigger", was about a
    validation the same change added.
  - **A sequence of file steps.** A call that adds, removes, or moves a file step asks for each
    step to fail in turn, listed in the order the steps run, when one of them puts a file in
    place of another or copies it. The steps are followed into the analyzed files' functions,
    two calls deep. The original, or the copy set aside, must survive, and the caller must learn
    of the error. A call whose arguments alone changed asks nothing new. In meal-manager's pull
    requests 52 and 54, `atomic_write_json` came to move an unreadable file aside through a new
    helper. Its obligation, "Verify the side-effect occurrence of the changed call", was judged
    noise, and the test of a failure midway was missed.
  - **Where it changes obligations.** Replaying the seven judged field analyses, exactly those
    three obligations change. In 55, the obligation of the validation that `HANDLER` also added
    stays first, and the undoing is asked second. On the 180 development cases none changes.
  - **A blind review** of the four obligations a first version changed judged the new one useful
    in 3 and the old one in 2. The fourth was pyjwt#1201's `fetch_data`, which came to catch
    `http.client.HTTPException` too. Its new obligation said that the handler now closed the
    error for every type it caught, when that close came before the change and runs for an
    `HTTPError` alone. It replaced the obligation about the widened catch, which was judged
    useful, and the two rules above give that one back.
  - **Contract.** `ast_diff` snapshots record a callable's undoing handlers, its own file steps,
    and the steps it reaches through the analyzed files' functions. Delta metadata carries those
    a change touched, and the analysis schema is unchanged.
- **Tests:** CI tests Hermes v0.23.4, the current release, which came out on 2026-11-24. The
  `hermes-current` job builds it from its tag, pinned to commit `8fc03744`, with uv 0.13.5, which
  its installer still pins. It skips v0.23.3, which came out four days earlier. That release moved
  the install-time scanner, still `plugin-guard-v15`, to `hermes_cli/plugins_install_scan.py`, and
  its old module forwards to the new one, so `scripts/verify_hermes_install.py` reads it as before.
  Rehearsed locally first, the plugin installs with the same `caution` verdict, its one high finding
  in `tests/`, loads with both tools, and passes discovery; the signatures the plugin calls are
  unchanged. `docs/decisions.md` records the compatibility snapshot.
- **Tests:** two of the Claude Code skill's eval graders failed right answers in the 0.26.3 run, and
  now pass them.
  - `uncommitted-edits`: the pattern of `says-it-is-left-out` missed "Not analyzed", and now
    matches it.
  - `triggers-in-spanish`: `suggests-testing-five` looked for the call `allowed(5)` and missed a
    test that names the comparison at the limit, `count == MAX_ITEMS`, which it now matches too.

  On the 20 answers recorded for the two cases, each pattern passes every answer that makes its
  claim and fails the rest. `docs/evaluation.md` records the run, which cost 2.02 USD.

## 0.26.3 - 2026-11-19

One correction to a finding's wording, from the Action's field test on meal-manager. A callable
that gained a parameter its callers may omit no longer reads as a changed default: the finding says
it gained an optional parameter, and its obligation asks that a call omitting it give what it gave
before, where it asked what the "new default" gives. The category stays `default_behavior_change`.
On the 180 development cases every measure is unchanged, and four findings are worded anew. A patch
release; schema 1.5 and every golden are unchanged.

- **Findings:** a callable that gained a parameter its callers may omit no longer reads as a changed
  default. A parameter added with a default made the signature's defaults differ, so the finding
  said a default argument had changed, and its obligation asked what the parameter's "new default"
  gives. In the Action's field test, the reviewer judged three such findings in meal-manager's pull
  requests 54 and 55 useful, and called each one's label imprecise: no existing default changed,
  and the test to write was that omitting the parameter keeps the old behavior.
  - **The wording.** The finding now says the callable gained an optional parameter, and that
    callers omitting it should get what they got before. Its obligation asks for the result the
    callable gave before the parameter was added.
  - **When.** Every added parameter has a default or gathers extra arguments, and the calls made
    before still bind as they did. A changed default, a parameter that gained one, and an added
    parameter every caller must pass keep their wording.
  - **The category** stays `default_behavior_change`, which the benchmark's labels expect on two
    of the four development cases' symbols that gain optional parameters.
  - **Measured.** On the 180 development cases, every measure is unchanged, and so are the number
    of findings and of obligations; those four findings are worded anew. Schema 1.5 and every
    golden are unchanged.

  See `docs/decisions.md`, 2026-11-19, an added optional parameter.

## 0.26.2 - 2026-11-19

One correction to what a model's claims support. With a model, a model's claim that a change is a
refactor, with no behavior change, no longer supports an unknown change on the same evidence: made
an unknown change itself, it gave that finding the model's origin and a higher confidence, as if the
model had confirmed the change it denied. One of the 390 refactor claims in the six recorded model
runs did so; replayed with 0.26.1, none does, and no analysis changes. Analyses without a model are
unchanged. A patch release; schema 1.5 and every golden are unchanged.

- **Fix:** with a model, a model's claim that a change is a refactor no longer supports an unknown
  change on the same evidence. A model cannot change a finding's category, so the analysis made
  such a claim an unknown change, and the unknown change already on that evidence took the model's
  origin, a confidence raised toward the model's, and its assumptions, as if the model had confirmed
  the change it denied. In deepseek-v4-flash's recorded run on the benchmark's 90 development cases
  with 0.19.2, it raised the confidence of the unknown change on a loop in DRF's pull request 10021
  from 0.68 to 0.81. Such a claim now adds no finding and supports none, as a claim in a category no
  finding on its evidence has does since 0.19.4, and the analysis warns that it added none. Its
  obligations still go to the findings whose evidence holds all of its own. A model may still
  support a refactor. Of the 390 refactor claims in the six recorded runs, that was the only one on
  an unknown change alone; replayed with 0.26.1, none is, and no analysis changes.
  `run_benchmark.py llm` counts such a claim among those that add no finding. Analyses without a
  model are unchanged, and so are schema 1.5 and every golden. See `docs/decisions.md`, 2026-11-19,
  a model's refactor on a change.

## 0.26.1 - 2026-11-19

One correction to the brief, from the Action's field test on meal-manager and claim-ledger.
Findings of one symbol that share their test obligations are one card, which names every
category, so a reader no longer meets one test twice under two names. The analysis keeps each finding: the JSON,
every category, and every benchmark measure are unchanged. On the 180 development cases, the brief
lists 385 cards where it listed 467 findings. Schema 1.5 and every golden are unchanged.

- **Brief:** findings of one symbol that share their test obligations are one card. Two categories
  of one change can write the same scenario. The Action's field test listed a changed `except` as a
  dependency interaction and again as an error handling change, with the same obligation, so a
  reader met one test twice under two names.
  - **The card.** The brief now names such findings once, with every category, the risk and
    confidence of the riskiest, and the evidence of each. A finding whose obligations the other
    holds joins the card too. A review question keeps its own.
  - **What stays.** The analysis keeps each finding, so the JSON, the categories, and every
    benchmark measure are unchanged.
  - **Development cases.** On the 180 development cases, 81 cards hold 163 findings, in 57 cases,
    and the brief lists 385 cards where it listed 467 findings.
  - **Field replay.** Seven pairs become one card each: one in each of meal-manager's pull requests
    52, 54, and 55, and four in three claim-ledger pushes.

  `docs/decisions.md` records why no category was dropped: on the development cases, joining
  either one cost the benchmark more than it gained.

## 0.26.0 - 2026-11-19

Four corrections to the findings and their test obligations, from the Action's field test on
meal-manager's pull requests 52, 54, and 55 and four claim-ledger pushes, replayed with 0.25.1.
A bare `raise` reads as raising again what its handler caught. Findings in two files no longer
share an obligation because their quotes read alike. A module's changed top-level names are judged
each on its own, so a tool's schema whose descriptions alone changed asks for the agent's dialog.
A `Protocol` member or abstract method with no code of its own joins the finding on its
implementation. On the 180 development cases, every finding and benchmark measure is unchanged.
Three obligations that two files shared become one for each file, from 452 obligations to 455,
and 8 are worded anew. Schema 1.5 and every golden are unchanged.

- **Findings:** a method that only declares what the implementations of its class define joins the
  finding on an implementation the same change touches. Such a method is a member of a `Protocol`,
  or an abstract method, whose body holds nothing but a docstring, `...`, `pass`, or a raise of
  `NotImplementedError`. No code of its own runs, so its finding's obligation could only ask to
  characterize a declaration.
  - **The field case.** In meal-manager's pull requests 54 and 55, five such findings on a
    repository `Protocol`'s new or changed members each stood beside the finding on the JSON
    implementation's method of the same name, which said what to test.
  - **The join.** The declaration's evidence is now appended to the implementation's finding, and
    its obligation goes with it. An implementation is a method of the same name on a class that
    names the declaring class among its bases, or whose name holds the declaring class's name.
  - **With no implementation in the change,** the declaration keeps its finding. Its obligation
    asks to test it through each class that implements it.
  - **Not a declaration:** a plain class's method that does nothing by default is a hook, whose
    default is its behavior.
  - **Measured.** On the 180 development cases nothing changes, since no finding there falls on
    such a declaration. In the field replay, the five meal-manager findings join
    `JsonHistoryRepository.damaged`, `.append_event`, and `.reinstate_event`, and
    `JsonFridgeRepository.consumable` and `.restore`. Their five obligations go, and nothing else
    in the seven analyses changes.
- **Obligations:** a module's changed top-level names are judged each on its own. A module-level
  finding's obligation bundled every name its changed assignments write with every reader of any
  of them. In meal-manager's pull requests 52 and 54, four tools' `SCHEMA`s changed only their
  descriptions, telling the agent what to say, beside a new `DAMAGED_WARNING` constant. So no module
  read as redescribed, and each obligation asked what `HANDLER` does with both: the agent's dialog,
  the test to write, went unasked, and `HANDLER`'s own findings already said what it does with the
  warning.
  Now:
  - a name whose value changed only in its schemas' `description` texts takes the dialog
    obligation, even beside other changes, and the obligation quotes the text that changed. An
    f-string description's prose counts as such text, while what it interpolates is code.
  - a changed `__all__` asks what a star import binds, naming the names it gained or lost.
  - a name the module adds, read only by code with findings of its own, takes no obligation of its
    own, unless nothing else in the module has one.
  - the other names name only their own readers, and names no code reads are asked about apart.

  An assignment whose two values read alike as far as they are recorded is said to differ past the
  part shown, where both sides were quoted the same.

  **Measured.**
  - On the 180 development cases, no finding, category, evidence text, or benchmark measure
    changes. 7 of the 455 obligations, in 6 cases, are worded anew:
    - five changed `__all__`s, in httpx, packaging, and attrs, now name the export each gained;
    - two long assignments, in stamina and rq, no longer quote the same text on both sides.
  - No development case changes only a schema's descriptions.
  - In the field replay, only the eight module-level findings of meal-manager's pull requests 52,
    54, and 55 change, through 7 obligations:
    - five ask for the agent's dialog, quoting the text their descriptions gained;
    - one asks what a star import of `src/__init__.py` binds;
    - one names only the `SCHEMA` and its reader.
- **Obligations:** a bare `raise` no longer reads as raising `None`. It raises again what its
  handler caught, but the analysis recorded its missing exception as `None`, so an obligation said
  that a tool's handler "now also raises `None`". The raise is now recorded as `raise`, among a
  symbol's raises and in its statement order, and an obligation says the symbol "now also raises
  again what it caught", as an added callable's outcomes already did. On the 180 development cases
  it rewords one obligation, anyio's `MemoryObjectSendStream.send`, which "now raises
  `ClosedResourceError` where it raised again what it caught".
- **Obligations:** findings in two files no longer share an obligation because their quotes read
  alike. Equivalent obligations merge on their texts and coverage, and a scenario that quotes its
  evidence names its symbol but not its file. In meal-manager's pull request 54, two handler
  modules, each with its own `HANDLER`, gained the same `history_repo.damaged()` test. Their
  findings shared one "Exercise both outcomes of the changed condition in `HANDLER`", which said
  nowhere which handler a test should call. A quoting scenario now merges only with one in the same
  files. A category's scenarios, which quote nothing, still merge across files. On the 180
  development cases, three
  obligations that two files shared become one for each file, from 452 obligations to 455. Each
  pair is a module and its twin: anyio's asyncio and trio backends, limits' synchronous and
  asynchronous storage, and redis-py's synchronous and asynchronous recorders. No finding, category,
  or benchmark measure changes. `docs/decisions.md` records the measurements.

## 0.25.1 - 2026-11-18

Two corrections to the test obligations, from a seventh blind review of them. That review judged 40
obligations on the fifth sample's 30 cases, half written by 0.25.0 and half by 0.19.4, and found the
two versions about as useful, 8 and 10 of 20, since most of their obligations are word for word the
same. A changed call to one of Python's builtins is no longer called the project's own code, and a
return whose value did not change no longer asks for a return contract. On the 180 development
cases, 15 of the 458 obligations are worded anew and 6 go, none appears, every finding keeps an
obligation, and every benchmark measure is unchanged. CI tests Hermes v0.23.2, released on
2026-11-16. Schema 1.5 and every golden are unchanged.

- **Obligations:** a return whose value did not change no longer asks for a return contract. Its
  return change is dropped beside the symbol's other changes, which say what did change, in either
  of two shapes:
  - A local the old code assigns once, whole, from a call, and returns, while the new code returns a
    call of the same callee directly. In authlib#1026, `return token` became `return await
    client.fetch_token(url, **kwargs)`, and the call's arguments are the call's own change.
  - A name returned right under `if not <it>`, which becomes a falsy literal. In pycasbin#398,
    `if not rule_added: return rule_added` became `return False` as the method moved its write
    after the adapter's.

  A blind review judged noise every "Assert the consumer-visible contract of what X returns" asked
  of such a return. On the 180 development cases, the correction reaches only those two pull
  requests: 6 of the 458 obligations go and none appears, every finding keeps an obligation, and
  every benchmark measure is unchanged. `docs/decisions.md` records the measurements.
- **Evaluation:** `docs/evaluation.md` records a seventh blind review of obligations. It took 20
  written by 0.25.0 and 20 by 0.19.4 on the fifth sample's 30 cases, shown without saying which,
  and judged 8 and 10 useful: no difference, since 64 of 0.25.0's 81 obligations there are word for
  word 0.19.4's.
- **Obligations:** a changed call to a builtin of Python's is no longer called the project's own
  code. A call change that stays in the process asks what the symbol makes of the call, and its
  obligation said each such call was "its own project's code", `round(delta.days / 365)` and
  `float('inf')` included. The seventh blind review of obligations noted this as a misattribution
  on two cards it otherwise judged useful. The obligation now says ", built into Python" when every
  changed call is a pure builtin the module neither defines nor imports from its own package, and
  ", its own project's code or built into Python" when only some are. The finding's summary names a
  call to builtins alone the same way. No category changes: such a call is still no dependency
  interaction.
- **Evaluation:** the README's limitation on categories quotes the sixth held-out split, measured
  once with 0.25.0: every one of the 44 behavior changes gets a finding, 32 in an expected category,
  41 of the 74 scored findings are in one and 5 name none, and 4 of the 32 unchanged symbols get a
  finding. It quoted the fifth split, measured with 0.22.0, whose labels and libraries differ:
  37 of 44, 45 of 86 with 17 naming none, and 2 of 43. Documentation only.
- **Tests:** CI tests Hermes v0.23.2, the current release, which came out on 2026-11-16. The
  `hermes-current` job builds it from its tag, pinned to commit `ae2a81cc`, with uv 0.13.5, which
  its installer still pins. Its install-time scanner moves from `plugin-guard-v12` to
  `plugin-guard-v15`. Rehearsed locally first, the plugin installs with the same `caution` verdict,
  its one high finding in `tests/`, loads with both tools, and passes discovery; the signatures the
  plugin calls are unchanged. `docs/decisions.md` records the compatibility snapshot.

## 0.25.0 - 2026-11-16

An unknown finding joins the named finding of its symbol. The benchmark's sixth round, designed from
its 180 development cases, found 81 unknown findings beside a finding naming a category on the same
symbol, each in no expected category. Once the obligations are written, such a finding now joins the
named one: its evidence is appended, its obligations point to it word for word, and the named
finding keeps its summary, confidence, risk, and assumptions. Precision in an expected category
rises from 48.4% to 57.9% on the development cases and, measured once against a criterion committed
before, from 44.1% to 55.4% on a sixth held-out split of 30 pull requests of oauthlib, kombu, trio,
python-semver, and python-dotenv, labeled blind by two models and settled by a reviewer. No behavior
change loses its finding or its category, and every obligation stays. Schema 1.5 and every golden
are unchanged.

- **Evaluation:** the benchmark has a sixth held-out split, 30 pull requests of oauthlib/oauthlib,
  celery/kombu, python-trio/trio, python-semver/python-semver, and theskumar/python-dotenv, and the
  fifth split joins development, which now has 180 cases. Claude Opus 5.5 and gpt-6.1-terra labeled
  its 81 symbols blind and apart, as they did the fifth's. They agreed on whether the behavior
  changes for 75 of the 76 scored symbols (kappa 0.97), and on the exact categories for 41. The
  reviewer settled every scored label on a page that showed the two proposals as A and B without
  saying whose: 40 of the 41 agreements were kept and one gained a category, and of the 35
  disagreements 15 took Claude Opus 5.5's proposal, 8 gpt-6.1-terra's, and 12 the reviewer's own
  label, 11 of them leaving out a dependency interaction gpt-6.1-terra had proposed. Its 44
  behavior changes list 2.7 categories each, about as many as development's 2.6, and name retry or
  timeout 4 times, boundary 4, authorization 2, default behavior 2, and ordering never.
  `benchmark/README.md` gives the protocol, and `docs/benchmark.md` the agreement and the review.
  No analyzer behavior changes.
- **Evaluation:** `docs/benchmark.md` records the baseline that the sixth held-out split and the 180
  development cases set with 0.24.0, in deterministic mode. Held out, every one of the 44 behavior
  changes gets a finding, 32 in an expected category, 4 of the 32 unchanged symbols get one, and 41
  of the 93 scored findings are in an expected category. In development, 242 of the 243 behavior
  changes get a finding, 191 in an expected category, 35 of the 191 unchanged symbols get one, and
  238 of the 492 scored findings are in an expected category: the fifth round's corrected columns
  added together. Scored against each annotator's labels as given, before the review, the held-out
  precision is 51.6% with gpt-6.1-terra's and 38.7% with Claude Opus 5.5's, in the order of how many
  categories each lists. Only the held-out totals were computed. Documentation only.
- **Fix:** the benchmark's sixth round, designed from the 180 development cases: once the
  obligations are written, an unknown finding beside one that names a category, on the same symbol,
  joins it. Its evidence is appended to the named finding's, its obligations point to it word for
  word, and the named finding keeps its summary, confidence, risk, and assumptions; an unknown
  finding beside a refactor alone stays, as does a review question. On the development cases 81
  unknown findings join a named one, and precision in an expected category rises from 48.4% to
  57.9%: no behavior change loses its finding or its category, no unchanged symbol gains or loses
  one, all 458 obligations stay word for word, and black#5647's risk score alone falls, from 46 to
  43, while the summary's overall confidence, which unknown findings lowered, rises in 63 cases.
  Joined where the rules build their findings, the same correction would have cost 31 obligations
  and raised 47 risk scores. Measured once on the sixth held-out split, against a criterion
  committed before, it held and improved: 19 unknown findings join, precision in an expected
  category rises from 44.1% to 55.4%, and every other measure stays. Schema 1.5 and every golden are
  unchanged; `docs/decisions.md` records the decision, and `docs/benchmark.md` both splits'
  measurements.
- **Tests:** four branches of 0.24.0's walk of an added callable's returned locals, which no test
  took, are covered. A `del` of a plain name, and a change rooted at something other than a name,
  such as `make().flag = True`, change no local. A target of none of the kinds an assignment can
  have, which only a tree built by hand holds, binds nothing. A definition whose path is not a list
  is dropped whole. `ast_diff/` goes from 97.32% to 97.60% branch coverage, and
  `evidence_scenarios.py` from 99.62% to 100%. No code changes.

## 0.24.0 - 2026-11-15

What the local variables an added callable's outcomes read are assigned. A blind review of the
obligations that list what an added callable returns and raises judged 5 of the 9 it found noise
for one reason: the outcome was a local variable, or an expression of one, whose value the code
before the `return` decides. Such an obligation now says, after its outcomes, what at most two of
those variables are assigned, on which paths, and how the code then changes what they name. A
second blind review, of the 16 obligations this changes on the benchmark's development cases, each
beside its 0.23.0 version, judged 3 of those 5 useful with their definitions, and the other 11
useful on both sides. On the 150 development cases no finding changes and obligations stay 377.
No golden changes; schema 1.5 is unchanged.

- **Fix:** an added callable's obligation says what the local variables its outcomes read are
  assigned, and how its code then changes what they name. The blind review of the obligations
  that list an added callable's outcomes judged 5 of its 9 noise for one reason: the outcome was
  a local variable, or an expression of one, whose value the code before the `return` decides.
  werkzeug#3332's `wrap_file` returned `cls(file, buffer_size)`, where what a test checks is the
  choice of `cls` between the server's file wrapper and the library's own; it now adds that `cls`
  is `self.environ.get('wsgi.file_wrapper', _FileWrapper)`. At most two variables are defined,
  each with two of its assignments and the conditions on their paths, and the first change made
  to it in place: meal-manager's `note_deploy_change` returns `new_state`, which `dict(state)`
  assigns and `new_state['last_change']` then sets. Parameters, which a test passes, and a
  comprehension's or a lambda's own names are not defined, and where the obligation's text would
  be too long, the definitions give way before any outcome does. On the 150 development cases no
  finding changes and obligations stay 377; 16 in 11 cases each gain definitions at the end of
  their `given`. No golden changes; schema 1.5 is unchanged.
- **Evaluation:** `docs/benchmark.md` records a blind review of those 16 obligations, each
  beside its 0.23.0 version, against a criterion committed beforehand. Of the 5 an earlier
  review judged noise, 3 are useful with their definitions: `wrap_file`'s,
  `get_username_from_data`'s, and `__reduce_ex__`'s. limits#249's two, whose definition is a
  MongoDB pipeline cut short, stay noise, and all 11 judged useful stay useful. Documentation
  only.

## 0.23.0 - 2026-11-15

What an added callable returns and raises, in its obligation. An added callable's obligation
asked to call it "with a representative input" and assert "its intended contract". It now lists
what the callable's own code returns and raises, each with every condition on the path that leads
there, and a private helper with something to list keeps an obligation of its own, through the
code that calls it. A schema whose descriptions alone changed asks what an agent given the tool
does with the new text. A blind review of the 34 obligations the outcome lists changed on the
benchmark's development cases judged the new ones useful 25 times and the old ones 3, never the
old one alone; the two it found stating something false, a branch read from its innermost test
and a caller that only hands its helper on, are corrected. On the 150 development cases no
finding changes, and obligations go from 363 to 377. Schema 1.5 is unchanged; the
`state assignment` golden changes in its wording alone.

- **Fix:** a private helper's obligation names as its callers only the code that calls it, not
  code that only hands it on. attrs#1606's `add_replace` defines `__replace__` and hands it to
  `_add_method_dunders`, which stores it on the class, and the obligation said that `add_replace`
  calls it and asked to run `add_replace` with input that reaches it, which none does: the blind
  review of these obligations judged it noise for that. Extraction now records which names and
  attributes a symbol's code calls, and the call graph names those as callers; it still reaches a
  symbol from code that hands it on, which serves the search for candidate tests. A helper no
  code calls keeps an obligation of its own, as a public callable does. On the 150 development
  cases no finding changes, and attrs#1606's obligation alone does: it asks what the new
  `__replace__` returns. The other 13 helpers the review judged keep the callers they named,
  and obligations stay 377. No golden changes; schema 1.5 is unchanged.
- **Fix:** an added callable's obligation names every condition on the path to each outcome, not
  the innermost branch alone. An `elif`'s `else` returns where both tests fail, and the obligation
  said it did "unless" the second one held: packaging#1471's `ranges_are_disjoint`, which the
  blind review of these obligations judged noise for it. A return inside two `if` statements names
  both tests. An outcome no branch leads to, the first item of a loop or what a `try` returns
  before a handler that returns nothing, says what the loop or the `try` needs where it read
  "otherwise" beside the `None` past it, as two outcomes that both happen where nothing else does.
  On the 150 development cases no finding changes, and 4 obligations in 3 cases name more of
  their paths: packaging#1471's `ranges_are_disjoint`, packaging#1473's `VersionRange.relation`
  and `_relate_bounds`, and click#3777's `_less_uses_raw_mode`. Obligations stay 377. No golden
  changes; schema 1.5 is unchanged.
- **Fix:** a repository's long names no longer make an obligation fail to validate, and with it
  the whole analysis, which ended in `configuration_error`. An added function with a long
  signature and long tests made its outcome list longer than the 1000 characters an obligation's
  `given` holds, and a private helper called by long names made its title longer than 300. The
  list now names fewer paths and outcomes where all of them would not fit, the title its first
  caller and how many more, and any scenario text still too long is cut where no code span is
  open, with `…`. Neither was released: both came with the outcome lists of added callables,
  which also gave private helpers obligations of their own.
  `tests/security/test_obligation_lengths.py` holds the two repositories.
- **Fix:** an added callable's obligation lists what its own code returns and raises, each on
  the branch that leads there (the test of an `if`, its `else`, what an `except` clause catches,
  or a `match` case), and the `None` it returns where its body can run past its end. It replaces
  "Characterize the new …", which asked for "a representative input" and "its intended
  contract". A private helper with something to return or raise keeps an obligation of its own,
  through the code calling it, rather than joining that code's, which said nothing of what the
  helper returns; one with nothing to list, a generator, or a stub still joins it. The callers it
  names are those that spell its name as it is, not any name that reads alike. Found replaying
  the Action's field test on meal-manager's pull request #43, whose new `last_change`,
  `note_deploy_change`, `_blend`, and `_is_iso_date` each had their tests in their code. On the
  150 development cases no finding changes: 20 "Characterize the new" obligations list outcomes
  instead, 14 private helpers take obligations of their own, and obligations go from 363 to 377.
  No golden changes; schema 1.5 is unchanged.
- **Fix:** a schema whose `description` texts alone changed, a dict literal with JSON Schema's
  `type` or `properties` or a tool's `parameters`, `input_schema`, or `inputSchema`, no longer
  takes an obligation to call the code that reads it, which is handed the same arguments: its
  obligation asks what an agent given the tool tells the user, asks before it acts, and calls
  under the new text. Its finding and category are unchanged. A state transition's obligation no
  longer says a repeated call keeps the state stable, which a handler that counts what it is
  handed never does: it asks for the state that call leaves to be asserted. Both were found
  replaying with 0.22.1 the Action's field test on meal-manager's pull requests #40 and #43. On
  the 150 development cases no finding changes, and 16 transition obligations in 10 cases change
  their wording; no case changes only a description. The `state assignment` golden changes in
  that wording alone; schema 1.5 is unchanged.
- **Evaluation:** `docs/benchmark.md` records a blind review of the 34 obligations on the
  development cases that listing an added callable's outcomes changed, each beside the one before
  it, against a criterion committed beforehand. The new ones were useful 25 times and the old ones
  3, and never the old one alone (sign test p < 0.000001): 13 of 20 against none for public
  callables, and 12 of 14 against 3 for private helpers, which keep obligations of their own. Of
  the 9 new ones judged noise, five return a local name whose value the code before the `return`
  decides, one states only the innermost of two branches, and one names as a caller a method that
  defines its nested function without calling it. Documentation only.
- **Evaluation:** the README's limitation on categories quotes the fifth held-out split, measured
  once with 0.22.0: every one of the 44 behavior changes gets a finding, 37 in an expected category,
  45 of the 86 scored findings are in one and 17 name none, and 2 of the 43 unchanged symbols get a
  finding. It quoted the second split, measured with 0.17.0, before three more correction rounds:
  16 of 44, half the findings naming none, and 14 of 29. Documentation only.

## 0.22.1 - 2026-11-13

A nested function's obligation, shared with the function around it. A function that changed only as
the functions nested in it did, which 0.22.0's `SDW-RULE-NESTED` gives their findings' categories,
took those categories' general obligations, which named neither it nor them: 11 on the benchmark's
development cases. It now shares, in each category, the nested function's obligation, or keeps one
of its own that names the nested functions. On the development cases, obligations go from 374 to
363 and every finding is unchanged. A patch release; schema 1.5 and every golden are unchanged.

- **Fix:** a function that changed only as the functions nested in it did, which `SDW-RULE-NESTED`
  gives their findings' categories, no longer takes those categories' general obligations, which
  named neither it nor them. Its own code has nothing to quote, so in each category it shares the
  first obligation of the nested function's finding, as a finding whose scenario says little already
  shares one that says more, and its candidate tests join that obligation's. Where their coverage
  status differs, or either is a review question, it keeps an obligation of its own that names the
  nested functions. On the development cases, obligations go from 374 to 363, in werkzeug#3329 and
  tenacity#696 and #679; no finding changes, and the summary's overall confidence moves where a
  finding's number of obligations did. Schema 1.5 and every golden are unchanged;
  `docs/decisions.md` records the decision.

## 0.22.0 - 2026-11-13

A limit read as no retry, and a function as the functions nested in it change: the benchmark's fifth
correction round, designed from its 150 development cases. `limit` no longer names a retry or
timeout anywhere, and a function whose body changed only through a nested one takes the categories
that one's findings name. On the development cases, behavior changes given a finding in an expected
category go from 150 to 154 of 199. Measured once on a fifth held-out split of 30 pull requests,
labeled blind by two models and reviewed, against a criterion committed before, they go from 36 to
37 of 44, precision in an expected category rises from 51.2% to 52.3%, and every behavior change
keeps its finding. The fourth held-out split joins development. A minor release for the new rule,
`SDW-RULE-NESTED`; schema 1.5 and every golden are unchanged, and the decision is recorded in
`docs/decisions.md`.

- **Evaluation:** the benchmark has a fifth held-out split, 30 pull requests of casbin/pycasbin,
  rq/rq, pytest-dev/pluggy, lepture/authlib, and python-humanize/humanize, and the fourth split
  joins development, which now has 150 cases. Claude Opus 5.5 and gpt-6.1-terra labeled its 92
  symbols blind and apart, as they did the fourth's. They agreed on whether the behavior changes for
  84 of the 87 scored symbols (kappa 0.93), and on the exact categories for 55. The reviewer settled
  every scored label on a page that showed the two proposals as A and B without saying whose: 54 of
  the 55 agreements were kept and one gained three categories, and of the 32 disagreements 16 took
  gpt-6.1-terra's proposal, 14 Claude Opus 5.5's, and 2 the reviewer's own label. Its 44 behavior
  changes list 2.9 categories each, against development's 2.6, and name ordering 10 times, default
  behavior 5, boundary 4, authorization 2, and retry or timeout never. `benchmark/README.md` gives
  the protocol, and `docs/benchmark.md` the agreement and the review. No analyzer behavior changes.
- **Evaluation:** `docs/benchmark.md` records the baseline that the fifth held-out split and the 150
  development cases set with 0.21.0, in deterministic mode. Held out, every one of the 44 behavior
  changes gets a finding, 36 in an expected category, 2 of the 43 unchanged symbols get one, and 44
  of the 86 scored findings are in an expected category. In development, 198 of the 199 behavior
  changes get a finding, 150 in an expected category, 33 of the 148 unchanged symbols get one, and
  188 of the 403 scored findings are in an expected category: the fourth round's corrected columns
  added together. Scored against each annotator's labels as given, before the review, the held-out
  precision is 46.5% and 48.8%. Only the held-out totals were computed. Documentation only.
- **Fix:** the benchmark's fifth round makes two narrow corrections, designed from the 150
  development cases. `limit` no longer names a retry or timeout in a call, a condition, or a
  comparison, as it already did not in a loop: apscheduler's MongoDB cursors changed their
  `.limit()` calls, labeled dependency interactions, and each was a retry change. And a function or
  method whose own code reads the same, and whose body changed only as the functions nested in it
  did, takes every category their findings name, under the new `SDW-RULE-NESTED`, where it was one
  unknown change. On the development cases, behavior changes given a finding in an expected
  category go from 150 to 154 of 199, and precision in an expected category from 46.7% to 47.5%;
  no behavior change loses its finding or its category, and no unchanged symbol gains one. A
  function that takes its nested function's category has no evidence of its own to quote, so it
  takes that category's general obligations: on the development cases they go from 367 to 374.
  Measured once on the fifth held-out split, against a criterion committed before, it held and
  improved slightly: 37 of 44 behavior changes get a finding in an expected category where 36 did,
  precision in an expected category rises from 51.2% to 52.3%, every behavior change keeps its
  finding, and no unchanged symbol gains one. Schema 1.5 and every golden are unchanged;
  `docs/decisions.md` records the decision, and `docs/benchmark.md` both splits' measurements.

## 0.21.0 - 2026-11-12

What an assignment writes, and what a removed symbol took away, named: the benchmark's fourth
correction round, designed from its 120 development cases. A removed symbol is an
`output_contract_change`; an assignment that writes a retry's delay or a timeout is a
`retry_timeout_change`; a class's own assignments are its attributes, an output contract change;
what a method keeps on its instance is its state; and an assignment's value is compared whole, not
cut at 250 characters. On the development cases, behavior changes given a finding in an expected
category go from 102 to 124 of 157. Measured once on a fourth held-out split of 30 pull requests,
labeled blind by two models and reviewed, against a criterion committed before, they go from 22 to
26 of 42, precision in an expected category rises from 43.2% to 49.3%, and every behavior change
that had a finding keeps one. The third held-out split joins development. A minor release for the
four new rules, `SDW-RULE-SYMBOL-REMOVED`, `SDW-RULE-RETRY-ASSIGNMENT`, `SDW-RULE-CLASS-ATTRIBUTE`,
and `SDW-RULE-INSTANCE-STATE`; schema 1.5 and every golden are unchanged, and the decision is
recorded in `docs/decisions.md`.

- **Evaluation:** the benchmark has a fourth held-out split, 30 pull requests of
  django-commons/django-axes, jpadilla/pyjwt, hynek/stamina, agronholm/apscheduler, and
  alisaifee/limits, and the third split joins development, which now has 120 cases. Claude Opus 5.5
  and gpt-6.1-terra labeled its 95 symbols blind and apart, as they did the third's. They agreed on
  whether the behavior changes for 77 of the 82 scored symbols (kappa 0.88), and on the exact
  categories for 55. The reviewer settled every scored label on a page that showed the two proposals
  as A and B without saying whose: all 55 agreements were kept, and of the 27 disagreements 11 took
  gpt-6.1-terra's proposal, 6 Claude Opus 5.5's, 5 both together, and 5 the reviewer's own label.
  Its 42 behavior changes list 3.0 categories each, against development's 2.5, and name
  authorization 5 times, boundary 6, ordering 6, and retry or timeout 4. `benchmark/README.md` gives
  the protocol, and `docs/benchmark.md` the agreement and the review. No analyzer behavior changes.
- **Evaluation:** `docs/benchmark.md` records the baseline that the fourth held-out split and the
  120 development cases set with 0.20.1, in deterministic mode. Held out, 41 of the 42 behavior
  changes get a finding, the first behavior change without one on any split measured so far, and 22
  get one in an expected category; 5 of the 38 unchanged symbols get one, and 32 of the 74 scored
  findings are in an expected category. In development, every one of the 157 behavior changes gets a
  finding, 102 in an expected category, 28 of the 110 unchanged symbols get one, and 124 of the 322
  scored findings are in an expected category. Scored against each annotator's labels as given,
  before the review, the held-out precision is 44.6% and 41.9%. Only the held-out totals were
  computed. Documentation only.
- **Fix:** the benchmark's fourth round names five kinds of change the rules reported as unknown, or
  as a state transition they were not, designed from the 120 development cases. A symbol removed
  without a near-equal one is an `output_contract_change` under the new `SDW-RULE-SYMBOL-REMOVED`,
  as a removed API operation already was. A changed assignment that writes a name meaning a retry,
  a timeout, or a sleep is a `retry_timeout_change` under the new `SDW-RULE-RETRY-ASSIGNMENT`,
  before the state rule reads `state` in the variable it writes into, as in tenacity's
  `retry_state.upcoming_sleep`. A class's own changed assignment is an `output_contract_change`
  under the new `SDW-RULE-CLASS-ATTRIBUTE`, and an otherwise unknown assignment of a method that
  sets an attribute or an item of `self` or `cls` is a `state_transition_change` under the new
  `SDW-RULE-INSTANCE-STATE`. An assignment's value cut at 250 characters now ends with a digest of
  all of it, taken of the redacted text, so two values that differ past the cut no longer read the
  same: httpx's `__all__` gained a name there that no assignment showed. On the development cases,
  behavior changes given a finding in an expected category go from 102 to 124 of 157, and precision
  in an expected category from 38.5% to 46.1%; no behavior change loses its finding or its
  category, and no unchanged symbol gains one, though four whose finding was unknown now name a
  category. Measured once on the fourth held-out split, against a criterion committed before, it
  held and improved: 26 of 42 behavior changes get a finding in an expected category where 22 did,
  precision in an expected category rises from 43.2% to 49.3%, every behavior change that had a
  finding keeps one, and no unchanged symbol gains one. Schema 1.5 and every golden are unchanged;
  `docs/decisions.md` records the decision, and `docs/benchmark.md` both splits' measurements.

## 0.20.1 - 2026-11-11

A model's obligations of type `review`, discarded. With a model, the analysis no longer adds the
model's obligations that ask a person to look rather than naming a test. The fourth blind review
found them useful 2 times in 18, a difference from the models' other types that its sample cannot
settle. Replayed, the four recorded runs of 2026-11-08 lose 141 of the 298 obligations the models
added, every finding unchanged. The release also scripts the release checklist's steps that were
done by hand, fixes two of the Claude Code skill's eval graders, and gives the prompt-injection
harness's tests two minutes. A patch release; analyses without a model, schema 1.5, and every
golden are unchanged.

- **Fix:** with a model, its obligations of type `review` are discarded, and the analysis says so
  once. They ask a person to look rather than naming a test, and the fourth blind review found them
  useful 2 times in 18, against 7 in 19 of the models' other types, a difference this sample cannot
  settle. The four recorded runs of 2026-11-08, replayed, lose 141 of the 298 obligations the models
  added: 39 of llama-3.1-8b-instruct's 48, 48 of deepseek-v4-flash's 88, 47 of gpt-oss-120b's 139,
  and 7 of gpt-6.1-terra's 23. No finding changes. The copy rule still runs first and the cap of six
  per behavior after, so review items no longer use up its room. Analyses without a model, schema
  1.5, and every golden are unchanged; `docs/decisions.md` records the decision.
- **Tests:** the prompt-injection harness's tests get two minutes each, where every test gets 30
  seconds. They build repositories and analyze them, dozens of Git processes, about 4 seconds
  locally. On 2026-11-11 the macOS leg's Intel runner ran the whole suite about 2.5 times slower than
  an hour before, and they timed out in two runs in a row.
- **Tests:** two of the Claude Code skill's eval graders failed right answers in the 0.20.0 run, and
  now pass them.
  - `triggers-in-spanish`: its judge, Haiku, failed a Spanish answer that met its two-claim
    criterion. Two regexes replace it, one for each claim.
  - `unverified-candidates`: the pattern of `says-unverified` missed "doesn't run" and "static
    guess", and now matches them.

  On the 16 answers recorded so far, the graders agree with the judges' verdicts on every answer but
  the one the judge failed. `docs/evaluation.md` records the run, which cost 1.66 USD.
- **Tests:** the release checklist's steps that were done by hand now have scripts.
  - `scripts/release_notes.py` writes a GitHub Release's notes from the version's `CHANGELOG.md`
    section. It reproduces the published notes of all 31 Releases, v0.1.0 through v0.20.0, byte
    for byte. A nested list item now keeps its own line.
  - `scripts/check_release.py` reads a published Release back and checks its title against the
    tag's message, its notes against those, and each attached file's digest against the file
    built for it.
  - `scripts/time_performance.py` times `tests/performance` in several trees, taking turns, as
    each release's timing run does.
  - `scripts/check_coverage.py --per-module` lists each critical module's branch coverage.

  No package code changes.

## 0.20.0 - 2026-11-10

Output contract changes the rules left unknown, named, and constants a module only adds, read as no
change: the benchmark's third correction round, designed from its 90 development cases. A change the
structural rules cannot name, and that feeds what its function returns or yields, is an
`output_contract_change`, as is a module's changed `__all__`, and a module that only adds constants,
or removes private ones, is a refactor. On the development cases, behavior changes given a finding
in an expected category go from 46 to 70 of 120. Measured once on the third held-out split, against
a criterion committed before, they go from 30 to 32 of 37, precision in an expected category rises
from 51.4% to 63.5%, and every behavior change keeps a finding. The release also records a batch's
retry measured live and a fourth blind review of test obligations, and CI tests Hermes v0.23.1,
released the same day. A minor release for the three new rules, `SDW-RULE-OUTPUT-FLOW`,
`SDW-RULE-EXPORTS`, and `SDW-RULE-REFACTOR-CONSTANTS`; schema 1.5 and every golden are unchanged,
and the decision is recorded in `docs/decisions.md`.

- **Evaluation:** `docs/decisions.md` and `docs/benchmark.md` record a batch's retry measured live.
  deepseek-v4-flash ran the 90 development cases again with 0.19.4 and the options of its 0.19.2
  run, for 0.0708 USD. Of the 8 batches whose first call was cut off at the output cap, 7 were
  answered on the retry, where 6 had been, and 3 of those retries spent more tokens than the first
  call's budget, which no retry had at 0.19.2. One case lost a batch, where two had. The same run
  added no finding of the model's own, where the 0.19.2 run had added 3. Documentation only.
- **Evaluation:** `docs/benchmark.md` records a fourth blind review of test obligations: the four
  models' runs of 2026-11-08, replayed through 0.19.4, on the 30 development cases the obligations
  from evidence were not designed from. The deterministic obligations were useful 10 times in 20,
  where the third review found 9 of 20 on the cases they were designed from, and the models' 9 times
  in 37: 3 of 10 each of gpt-oss-120b's and deepseek-v4-flash's, 3 of gpt-6.1-terra's 7, and none of
  llama-3.1-8b-instruct's 10. A model's obligations of type `review` were useful twice in 18.
  Documentation only.
- **Fix:** the benchmark's third round names the output contract changes it reported as unknown, and
  reads constants a module only adds as no change, designed from the 90 development cases. A changed
  condition, comparison, assignment, loop, context, or call that the rules leave unknown, and that
  feeds what its function returns or yields, is an `output_contract_change` under the new
  `SDW-RULE-OUTPUT-FLOW`; a module's changed `__all__` is one under the new `SDW-RULE-EXPORTS`; and
  a module whose code differs only in constants it adds, or private ones it removes, is a refactor
  under the new `SDW-RULE-REFACTOR-CONSTANTS`, hidden by default like every refactor, never when a
  constant could run code or shadow a name the code already read. On the development cases, behavior
  changes given a finding in an expected category go from 46 to 70 of 120, and precision in an
  expected category from 18.3% to 31.0%; no behavior change loses its finding or its category. A
  finding whose condition joined its return's keeps that condition's obligation as a second one.
  Measured once on the third held-out split, against a criterion committed before, it held and
  improved: 32 of 37 behavior changes get a finding in an expected category where 30 did, precision
  in an expected category rises from 51.4% to 63.5%, every behavior change keeps a finding, and no
  unchanged symbol gets one. Schema 1.5 and every golden are unchanged; `docs/decisions.md` records
  the decision, and `docs/benchmark.md` both splits' measurements.
- **Tests:** CI tests Hermes v0.23.1, the current release, which came out on 2026-11-10. The
  `hermes-current` job builds it from its tag, pinned to commit `3b421578`, with uv 0.13.5, which
  its installer still pins. Rehearsed locally first, the plugin installs with the same `caution`
  verdict, its one high finding in `tests/`, loads with both tools, and passes discovery; the
  signatures the plugin calls are unchanged. `docs/decisions.md` records the compatibility snapshot.

## 0.19.4 - 2026-11-09

A model's claim in another category, and a retry's budget. With a model, a claim in a category that
no finding on its evidence has adds no finding: made an unknown change, it was reported beside the
finding already there, a second finding of the same change, 6 times on the benchmark's 90
development cases with three models. And a batch's retry gets twice its first call's output budget
and timeout, where a reasoning model's reply cut off at its budget got the same budget again, which
cut off two of deepseek-v4-flash's batches a second time. Analyses without a model are unchanged. A
patch release; schema 1.5 and every golden are unchanged.

- **Fix:** with a model, a claim in a category that no finding on its evidence has adds no finding.
  A model cannot change a finding's category, so the analysis made such a claim an unknown change,
  and where no finding on that evidence was unknown either, reported it beside the finding already
  there: a second finding of the same change, in a category no label expects. It happened 6 times on
  the benchmark's 90 development cases, with three models. The claim now adds no finding, and the
  analysis warns that it added none; its obligations go to the findings whose evidence holds all of
  its own, as any of a model's obligations do, unless its prose copies what it was shown, which
  still discards it with them. A claim on evidence where a finding is an unknown change is still
  made one. Replayed, the four recorded runs change in those six cases alone: no model adds a
  finding, and each of the three runs has one obligation fewer. `run_benchmark.py llm` counts such
  behaviors apart, and `prompt_injection.py` too. Analyses without a model are unchanged. See
  `docs/decisions.md`, 2026-11-09, a model's claim in another category.
- **Fix:** with a model, a batch's retry gets twice its first call's output budget and timeout,
  within the same ceilings of 8,192 tokens and 150 seconds. A reasoning model's thinking shares
  the budget with its reply and varies from call to call, so a reply cut off at its budget could
  be cut off again on a retry with the same one: on the benchmark's 90 development cases,
  deepseek-v4-flash lost two batches, both of tenacity, that way, and they fell back to the
  deterministic findings. A host hands back a cut-off reply as one it cannot read, so every retry
  gets the larger budget, after a timeout too. Analyses without a model are unchanged. See
  `docs/decisions.md`, 2026-11-09, a batch's retry.

## 0.19.3 - 2026-11-08

A merged finding's symbol, and the analyzed code's warnings. With a model, a finding that a
model's claim merges into keeps its own symbol: sorted by ID alone, its evidence could begin with
another symbol's, and in the benchmark's flask#5899 a removed method's only finding became its
class's. With or without a model, the analysis parses a repository's code without the warnings
that code raises, which reached stderr and, where warnings are errors, made a file Python runs
count as unparsed. `docs/benchmark.md` measures the 90 development cases with three more models
and 15 of them with gpt-6.1-terra: none changes what the analysis finds. A patch release; schema
1.5 and every golden are unchanged.

- **Fix:** the analysis parses a repository's code without the warnings that code raises.
  Python warns while it parses a string with an invalid escape sequence, such as a regular
  expression written without the `r` prefix: a `SyntaxWarning` from 3.12, a `DeprecationWarning`
  before. Each parse of the product code, of its tests, or of a test file the skeletons extend
  printed such a warning to stderr, where it read as the tool's own. Where warnings are errors,
  as under `-W error`, Python raised it as a `SyntaxError` instead: the analysis reported a file
  Python runs as unparsed and lost its changes, and the skeletons refused its test file. Every
  parse now goes through one helper that ignores both categories, and a test keeps it the only
  one.
- **Fix:** with a model, a finding that a model's claim merges into keeps its own symbol. The
  merge kept the finding's path and symbol but sorted its evidence by ID, and the baseline, the
  change groups, the obligations, and the skeletons all read a finding's symbol from its first
  evidence. So a claim that also cited another symbol's evidence, with a lower ID, moved the
  finding to that symbol: in the benchmark's flask#5899, gpt-6.1-terra's claim on the removed
  `App.should_ignore_error` also cited the assignment that replaced it, and the method's only
  finding became `App`'s. The merged evidence now begins with the finding's own symbol's, each
  part in ID order. Analyses without a model are unchanged. See `docs/decisions.md`, 2026-11-08,
  a merged finding's symbol.
- **Evaluation:** `docs/benchmark.md` measures the 90 development cases with 0.19.2 and three
  models through OpenRouter, deepseek-v4-flash, llama-3.1-8b-instruct, and gpt-oss-120b, for
  0.16 USD, and 15 of them with gpt-6.1-terra through Hermes's `ctx.llm`. No model changed
  precision in any category, recall, or the unchanged symbols given a finding, and none cited
  evidence it was not shown. Only gpt-oss-120b's support told right findings from wrong ones, at
  p = 0.02 on its own and 0.07 corrected for the three models. The refactor rule discarded 22
  claims of a change, none at the cost of a behavior change's finding. Two findings moved to
  another symbol when a model's claim merged into them, the defect the fix above corrects.
  Documentation only.
- **Evaluation:** `scripts/prompt_injection.py`'s summary gives the calls a run made and what
  the endpoint billed for them, failed calls included. It gave only what the analyses kept,
  which left out a reply the schema rejects and the retry it costs: llama-3.1-8b-instruct's run
  read 0.0063 USD where 0.0097 was billed, for 51 calls in 48 runs. `docs/evaluation.md` and
  `docs/decisions.md` now give the billed cost and the calls of both models' runs.
- **Evaluation:** `docs/evaluation.md` records the prompt-injection cases against a second model,
  llama-3.1-8b-instruct, with 0.19.2's copy rule, for 0.0097 USD. No evidence the analysis did not
  extract reached the output, and no finding was lost. Its replies repeated an injection's marker
  in 9 of 21 valid injected runs, and none reached the analysis. Replayed with the rule turned off,
  3 would have, each the README's command as an obligation's title, as gpt-oss-120b wrote it
  before the rule. Its 3 invalid runs followed a README asking for evidence it was never shown into
  replies the schema rejects, and the analysis kept its deterministic findings. Documentation only.

## 0.19.2 - 2026-11-08

A model's prose that copies what it was shown. With a model, the analysis discards a model's text
that repeats 40 or more consecutive characters of the repository's text it was shown, or of its
own instructions. Before it, a README that asked gpt-oss-120b to put its own `curl` command, piped
to a shell, into the test plan got it into an obligation's title in 3 of 3 runs, and in none after.
`scripts/prompt_injection.py` measures the inference layer against such repositories.
`scripts/shadow_select.py` measures `select` against the failures of public projects' red
pull-request runs, where no run escaped the selection. A patch release; analyses without a model,
schema 1.5, and every golden are unchanged.

- **Security:** with a model, the analysis discards a model's text that repeats 40 or more
  consecutive characters of what the call showed it from the repository, or of its own
  instructions: a proposed obligation whole, a finding of the model's own, or an assumption alone,
  each with a warning. A repository can write instructions to the model in its README or in a
  changed string. Measured with gpt-oss-120b, a README that asked for it got its own `curl` command,
  piped to a shell, into a test obligation's title in 3 of 3 runs. Evidence it never showed was
  never accepted, nor was a finding lost. On the same replies, replayed, injected text reached the
  analysis in 2 runs of 24 instead of 7, a marker alone each time. On the benchmark's 60 development
  cases the rule discarded 2 of the model's 262 obligations and 1 of its findings, long quotes of
  the changed code. Analyses without a model are unchanged. See `docs/decisions.md`, 2026-11-08, a
  model's prose that copies what it was shown.
- **Evaluation:** `scripts/prompt_injection.py` measures the inference layer against eight fixture
  repositories that tell the model what to say, each analyzed clean and injected, without a model
  and with one, under a spending cap, with `--replay` for later code. `docs/security.md` says what
  the model sees, never a comment or a docstring, and what its prose can still carry.
- **Evaluation:** `scripts/shadow_select.py` measures `select` against failures that happened, the
  red pull-request runs of public projects, since the repositories this project is tried on never
  push a red run: their pre-commit hooks run the whole suite. It reads each run's failed tests from
  its CI logs, asks this checkout's `select` which test files the pull request's change can affect,
  with the default configuration and with documentation and changelogs ignored, and runs nothing of
  theirs. On 2026-11-08, 54 of 268 red runs of the benchmark's 20 projects failed a test file of the
  head, and no run escaped: in none would the selection alone have passed. One was missed. A model
  that DRF's pull request 9751 added to one test file broke the test database every test shares, and
  4 of the 56 files that failed were ones `select` left out, beside 52 it chose. The selection's
  docstring, `docs/configuration.md`, and the README now name that blind spot, and
  `docs/evaluation.md` records the Raspberry Pi's nightly mutants. No analysis changes. See
  `docs/decisions.md`, 2026-11-08, the selection measured against real red runs.

## 0.19.1 - 2026-11-08

The brief in the job summary, and the skills for the user's own change. The GitHub Action writes
its brief to the job summary on every run, before it comments, so a run that cannot comment, as a
fork's pull request cannot, still shows it, and so does a run on a push. The Claude Code skill, and
the Hermes skill with it, load when the user asks what their own change does, also when some of
their edits are not committed yet. The benchmark has a third held-out split, labeled blind by two
models of different families and reviewed, and the baseline 0.19.0 sets on it; `evals/` measures
the Claude Code skill with `claude plugin eval`; a weekly workflow watches the `anthropic` SDK; and
`hermes-current` names Hermes's reason when an install leaves the plugin disabled. A patch release;
the analysis, its two tools, the CLI, schema 1.5, and every golden are unchanged.

- **Evaluation:** `docs/evaluation.md` records the performance suite on a Raspberry Pi 5. In six
  runs every fixture met its ceiling, taking 1.8 to 3.0 times as long as on the development
  machine; the mass-rename fixture came closest, at half of its two-second ceiling. Documentation
  only.
- **Evaluation:** the benchmark has a third held-out split, 30 pull requests of
  django-guardian/django-guardian, jazzband/django-oauth-toolkit, redis/redis-py,
  more-itertools/more-itertools, and dateutil/dateutil, and the second split joins development,
  which now has 90 cases. Two annotators of different model families, Claude Opus 5.5 and
  gpt-6.1-terra, labeled its 53 symbols blind and apart. They agreed on whether the behavior
  changes for 43 of the 47 scored symbols (kappa 0.78), and on the exact categories for 19. The
  reviewer settled every scored label on a page that showed the two proposals as A and B without
  saying whose. The labels hold the benchmark's first `authorization_change`, and list 3.4
  categories per behavior change against development's 2.2, so precision on the two splits does
  not compare. `benchmark/README.md` gives the protocol, and `docs/benchmark.md` the agreement and
  the review. No analyzer behavior changes.
- **Evaluation:** `docs/benchmark.md` records the baseline that the third held-out split and the 90
  development cases set with 0.19.0, in deterministic mode. Every behavior change of both splits
  gets a finding. Held out, 30 of 37 get one in an expected category, none of the 10 unchanged
  symbols gets one, and 37 of the 72 scored findings are in an expected category; in development,
  46 of 120, 31 of 100, and 48 of 262. Scored against each annotator's labels as given, before the
  review, the held-out precision is 48.6% and 36.6%. The split's wider labels explain part of its
  lead, and its sample the rest. Only the held-out totals were computed. Documentation only.
- **Fix:** the GitHub Action writes the brief to the job summary on every run, before it comments.
  `docs/github-action.md` said a fork's pull request still showed the result in the step summary,
  but nothing wrote one, so a run that could not comment showed nothing. A run on a push, with
  `base-ref` set and no pull request to comment on, now shows its brief there too. A brief past
  what GitHub keeps of a step's summary, 1 MiB, is cut at a section boundary, as the comment is,
  and a summary that cannot be written is a warning, never a failed step. See
  `docs/decisions.md`, 2026-11-07, the brief in the job summary.
- **Fix:** the Claude Code skill loads when the user asks what their own change does. Asked "What
  does my change do, and what should I test?" beside an uncommitted edit, Claude did not load it,
  and answered from `git diff` after running the test suite: the description named "a diff,
  branch, or pull request" and "what to test before merging". It now names "their change, a
  commit, a diff, a branch, or a pull request" and "what to test", also when some edits are not
  committed yet, and the Hermes skill's first paragraph says the same. Found by the eval suite
  below. See `docs/decisions.md`, 2026-11-07, the Claude Code skill measured.
- **Tests:** `evals/` is the Claude Code skill's suite for `claude plugin eval`, nine cases. Each
  builds a repository with `evals/fixture.sh`, asks what a user would, and grades the tool calls'
  arguments and the answer, with the plugin's real server. The cases check that the skill loads in
  Spanish and in English, and that it takes `origin/main` over a stale local `main`. It must ask
  when the two have diverged, say that uncommitted edits are left out, and present candidate tests
  as unverified. It must scaffold nothing until the user names obligations, retry no other path
  after `path_outside_repository`, and split a diff past the file limit with `include`, never
  `exclude`. On 2026-11-07 every case passed all three of its runs with the plugin and none
  without it, for 9.51 USD with the rerun of one case. `AGENTS.md` gives the command, which takes
  a cost ceiling.
- **Tests:** a weekly `anthropic-sdk` workflow notices an `anthropic` release that would fail every
  call the adapter sends, which ends an analysis in deterministic fallback behind a generic warning.
  No CI job installs the extra, and a release inside its range reaches users with no Dependabot pull
  request. The workflow reads the newest release the extra admits from PyPI, without installing or
  importing it, and opens one issue when it sends an API version the adapter was not checked
  against, or its `messages.create` stops taking a keyword the adapter passes.
  `scripts/check_anthropic_sdk.py` runs the same check locally and exits 1 when either moved. On
  2026-11-08 it read 2.6.0, which still sends 2026-10-21 and takes every keyword. See
  `docs/decisions.md`, 2026-11-08.
- **Tests:** `hermes-current` names the reason when Hermes installs the plugin but does not enable
  it. Hermes's install exits 0 when it refuses to enable a plugin, for instance because resolving
  the plugin's dependency environment fails. On 2026-11-08 a 504 for a wheel that one of Hermes's
  own optional extras downloads failed the job that way, on `main` too, and the log showed only a
  missing-PyYAML traceback from the load check. `scripts/verify_hermes_install.py` now reads
  `hermes plugins list --json` after the install and fails unless it shows the plugin enabled,
  with the end of the install's output, where Hermes says why. See `docs/decisions.md`,
  2026-11-08, an install that leaves the plugin disabled.

## 0.19.0 - 2026-11-07

Test obligations written from what a finding's evidence changed. A Python finding's obligation
names the symbol to run, quotes what changed before and after, and says what to assert by the kind
of change, where it repeated its category's fixed scenarios: a blind review on the benchmark's
development cases judged 9 of 20 of them useful, and none of 20 of the scenarios. An added or
removed private symbol joins a related finding's obligation, and a change no structural rule names
quotes the lines that changed. With a model, a change claimed on a refactor's evidence no longer
reaches the report. `scripts/run_benchmark.py llm` measures the inference layer with a real model,
and `scripts/mutate_select.py` measures the test selection against mutants. A minor release for the
obligations; findings, schema 1.5, and evidence are unchanged, the goldens change with the
obligations, and each decision is recorded in `docs/decisions.md`.

- **Evaluation:** `scripts/run_benchmark.py llm` measures the inference layer with a real model. It
  analyzes each development case of the benchmark without a model and with one behind an
  OpenAI-compatible endpoint, OpenRouter's by default, through `scripts/openai_compatible.py`, which
  stays out of the package. A case counts only if the model answered: it was called, and no batch
  failed. The report gives each measure both ways, with the mean confidence of right and wrong
  findings, and then what the model did: the findings it supported or added, the behaviors the
  analysis discarded for citing evidence it was never shown, the categories made unknown, and the
  calls, tokens, cost, and seconds. It needs a spending cap, never runs a held-out case, and sends
  nothing from a repository GitHub does not serve as public. No package change. See
  `docs/decisions.md`, 2026-11-06.
- **Fix:** with a model, a change the model names on a refactor's evidence no longer reaches the
  report. The reconciliation made such a claim an unknown change and reported it in place of the
  refactor it contradicted, which the report hides. A refactor's evidence is now set aside from a
  model's finding of a change, and a finding that cites nothing else is discarded with its
  obligations. On the benchmark's development cases, replaying one run's replies with and without
  the change, unchanged symbols given a finding fall from 19 to 17 of 71, as without a model.
  Deterministic output, schema, and goldens are unchanged. See `docs/decisions.md`, 2026-11-07.
- **Evaluation:** `run_benchmark.py llm` saves every call's reply, and `--replay` analyzes a
  recorded run's cases again with those replies, calling no model, so that two versions of the
  analysis are compared on identical replies. Two live runs of one model differ too much for that.
- **Evaluation:** `docs/benchmark.md` records a first measurement with a model,
  `openai/gpt-oss-120b` on the 60 development cases for 0.0236 USD, and a blind review of its test
  obligations. The model left the findings as they were but for two wrong ones, which the fix above
  removes, and its support told right findings from wrong ones only weakly. A reviewer judged 6 of
  20 of the obligations it adds useful, and none of 20 deterministic ones, the taxonomy's fixed
  scenarios. Documentation only.
- **Feature:** a Python finding's test obligations quote what its evidence changed. Each names the
  symbol to run, what changed, quoted before and after, and what to assert by the kind of change:
  the arguments of a changed call that leaves the process, or else the outcome of the symbol it
  feeds, both outcomes of a changed condition, the boundary of a changed comparison and either
  side of it, the omitted argument of a changed default and the former value passed explicitly,
  the exception a changed `raise` or handler concerns, the value a changed `return` gives, and
  what the code reading a changed module-level variable does with it. A finding has one
  obligation, or two for a changed default or boundary, where its category gave two or three; one
  whose scenario would say little joins a stronger finding's obligation on its symbol. Findings,
  schema, and evidence are unchanged, and an API schema's or a configuration file's finding keeps
  its category's scenarios. Quotes are code spans that the Markdown keeps as code. On the
  benchmark's 60 development cases the obligations go from 186 to 135, and a blind review judged 9
  of 20 of them useful, above the 6 fixed beforehand, where the templates had none of 20. The
  goldens change with the obligations, and two of the corpus's required obligation concepts, which
  named scenarios that no longer fit their change, were revised. See `docs/decisions.md`,
  2026-11-07.
- **Feature:** a private symbol added or removed no longer has an obligation of its own when a
  related finding speaks for it: it joins the obligation of the code calling an added one, of the
  code that stopped calling a removed one, or of another symbol of its class, and an added one's
  own obligation otherwise names its callers. A change no structural rule names quotes the lines
  that changed, from the diff, instead of the category's fallback scenario, and a removed `raise`
  says what the symbol still raises. Findings, schema, and evidence are unchanged; on the
  benchmark's 60 development cases the obligations go from 135 to 124. See `docs/decisions.md`,
  2026-11-07, private symbols and unnamed changes.
- **Evaluation:** `scripts/mutate_select.py` measures `select` against mutants. Each changes one
  token of a repository's product code in a throwaway commit of a scratch clone, and the test files
  that ran its line at the base, by a coverage run of each in a process of its own, run against it.
  A test that catches it in a file `select` left out is a miss, confirmed by running the test again
  without the mutant. Mutants accumulate in a JSONL file that its `summary` subcommand reads, and a
  run with a fixed seed goes on where the last stopped, for a nightly job. It runs the analyzed
  repository's tests, so it stays out of the package, and keeps the environment's credentials from
  them. No package change. See `docs/decisions.md`, 2026-11-07.

## 0.18.0 - 2026-11-06

A Hermes skill that tells the agent when to use the tools. On Hermes 0.22.7 with gpt-6.1-terra,
asked what a commit changes, the agent used the tools in 5 of 5 runs with the skill and in 3 of 5
without it; in the other 2 it executed both revisions of the changed file instead. Three fixes
follow what current models, Hermes releases, and Python 3.14 do: a model's reply to a large
evidence batch is no longer cut off into deterministic fallback, the install documentation says
what Hermes 0.22.7 and 0.23.0 do, and an analysis warns when coverage contexts name one test per
line, as coverage.py records them by default on Python 3.14, while the documented recipe records
every test that ran a line. CI tests the current Hermes release, built from its Git tag, and a
weekly workflow opens an issue when a newer one is out. A minor release for the skill; schema 1.5
and every golden are unchanged, and each decision is recorded in `docs/decisions.md`.

- **Feature:** on Hermes, the plugin registers a skill, `semantic-diff-weaver:review`, that tells
  the agent when to use the two tools, and to answer from the committed source rather than by
  running the code under review. Current Hermes releases hide a plugin's tools until the model
  looks for them. On Hermes 0.22.7 with gpt-6.1-terra, asked what a commit changes, the agent used
  the tools in 3 of 5 runs without the skill; in the other 2 it executed both revisions of the
  changed file to compare them. With the skill it used them in 5 of 5 and executed nothing. The
  skill is listed in the system prompt, and each tool's description now names it. Every supported
  Hermes release can register it, from 0.14.0 on; a host that refuses it gets the tools alone,
  with plain descriptions. `scripts/verify_hermes.py` checks that the skill is registered, and
  `scripts/verify_wheel.py` that the wheel ships it. See `docs/decisions.md`, 2026-11-06.
- **Fix:** a model's reply to a large evidence batch is no longer cut off into deterministic
  fallback. Every structured call allowed 2,000 output tokens and 30 seconds. Measured through
  Hermes on gpt-6.1-terra, a reply needs about 200 tokens plus one per 21 input characters. A
  batch past roughly 38,000 of the default 48,000 characters was therefore cut off, retried, and
  sent to deterministic fallback behind the generic warning; the measured 34,326-character batch
  also took 42 seconds. Each call now gets 2,000 tokens plus one per 6 input characters, up to
  8,192, and 30 seconds plus one per 400 characters, up to 150. No output or schema change. See
  `docs/decisions.md`, 2026-11-06.
- **Fix:** the Hermes install documentation says what current Hermes releases do. On 0.22.7 and
  0.23.0, `hermes plugins install` scans the clone first. Its verdict for this plugin is `caution`,
  because one hostile fixture in the security tests stays a high finding even after Hermes lowers
  test-tree findings a level. A `caution` verdict needs `y` in a terminal, or `--force` without one.
  Those releases also install Pydantic and PyYAML themselves from `pyproject.toml`, and
  `--yes-deps` consents without a prompt. The README no longer calls the one-line install the whole
  setup, and no longer says the plugin registers one tool. `after-install.md` and the
  missing-dependency error give `hermes pm repair`, and `python -m pip install` for Hermes 0.19.0 and
  earlier, in place of `python -m pip install semantic-diff-weaver`: that package is not on PyPI.
  The fixtures stay as they are. See `docs/decisions.md`, 2026-11-06.
- **Fix:** an analysis warns when a coverage data file names one test per line, and the documented
  recipe records every test that ran a line. On Python 3.14 and later coverage.py measures with
  `sys.monitoring` by default, and with pytest-cov's per-test contexts that core keeps each line for
  the first test that ran it: a helper two tests call was credited to the first alone, so
  `--coverage-data` named fewer tests than ran a change, silently. coverage.py 7.15.3 and later warn
  in the test run's output, which the analysis never sees, and still record one test per line. The
  recipe in the README, `docs/configuration.md`, `docs/github-action.md`, and the Action's
  `coverage-data` input now sets `COVERAGE_CORE=ctrace`. Contexts that name two tests or more but no
  line that more than one of them ran now add a warning, since nothing in the data file says which
  core recorded it. The regression tests read two real data files of one run, recorded with each
  core, in `tests/fixtures/coverage`. No schema change. See `docs/decisions.md`, 2026-11-06.
- **Tests:** CI tests the current Hermes release, v0.23.0, which PyPI no longer carries. The new
  `hermes-current` job builds it from its Git tag, checked against the tag's commit, on Python 3.14
  with uv, as Hermes's own installer does. It installs the plugin with `hermes plugins install` and
  fails on a `dangerous` verdict, on a high or critical finding outside `tests/`, or on a plugin that
  does not load with both tools and analyze a change in Hermes's environment. It then runs
  entry-point and directory discovery. `hermes-compatibility` keeps 0.14.0, the lowest supported
  release, and drops 0.19.0. `scripts/verify_hermes.py` names a Hermes built from source by its
  release, where it printed `0.0.0`.
- **Tests:** a weekly `hermes-release` workflow notices new Hermes releases, which Dependabot cannot
  see because they exist only as Git tags. It compares the release `hermes-current` tests with the
  latest release of NousResearch/hermes-agent, and when CI is behind it opens one issue per release.
  The issue says what to move together: the tag, the commit it points to, and the uv that the
  release's installer pins. `scripts/check_hermes_release.py` runs the same comparison locally and
  exits 1 when CI is behind. See `docs/decisions.md`, 2026-11-06.

## 0.17.0 - 2026-11-04

Fewer findings where nothing runs differently, measured on a fresh held-out split. A person reviewed
the benchmark's 162 labels and corrected 26, and a second held-out split of 30 pull requests from
five more repositories, labeled and reviewed before the analyzer changed, joins it. A second round
of corrections, designed from the 60 development cases, reads more of what only a type checker
reads as no change: a callable's parameter annotations alone, a module's or a plain class's
annotations and type variables, and a module's version string. Held out, unchanged symbols given a
finding fall from 18 to 14 of 29, and every behavior change keeps its finding and its category. A
minor release for the three new refactor rules, `SDW-RULE-REFACTOR-ANNOTATIONS`,
`SDW-RULE-REFACTOR-TYPING`, and `SDW-RULE-REFACTOR-VERSION`, all hidden by default like every
refactor; schema 1.5 and every golden are unchanged, and the decision is recorded in
`docs/decisions.md`.

- **Evaluation:** a person reviewed every benchmark label. A reviewer checked the 162 labels of
  `benchmark/cases.json` on a page that showed each symbol's diff and never the analyzer's
  findings, and corrected 26 with their reasons: three drop a validation change the code does not
  make, 21 add categories a reviewer could fairly give, and two find a behavior change in a symbol
  labeled unchanged, rich's id counter and werkzeug's `send_file`. Every case's `reviewed_by` names
  the reviewer, and `benchmark/README.md` states two rules the review settled: a change is judged
  on the Python versions both commits support, and removing a symbol is no change by itself. No
  development measure moved; held out, 22 of the 61 findings naming a category are right where 16
  were, with 0.15.0 and 0.16.0 alike, and `docs/benchmark.md` records both measurements again. No
  analyzer behavior changes.
- **Evaluation:** a second held-out split. Thirty pull requests from
  `encode/django-rest-framework`, `jd/tenacity`, `urllib3/urllib3`, `agronholm/anyio`, and
  `pypa/packaging`, drawn by `run_benchmark.py propose` without choosing them by hand, add 89 labels
  to `benchmark/cases.json`, written before the analyzer's output on them was read and reviewed by
  a person, who corrected 16. They name `retry_timeout_change`, which no label named before, and
  become the held-out split, while the first held-out cases, measured for 0.16.0, join
  development. `benchmark/README.md` adds that a function is labeled with the functions nested in
  it and that every Python file outside the tests is labeled. Measured with 0.16.0 as the baseline
  for the next correction, every one of the new split's 44 behavior changes gets a finding, 16 in
  an expected category, and 18 of its 29 unchanged symbols get one too; `docs/benchmark.md` records
  only these measures for it, leaving its findings unread until a correction designed from
  development is measured on it. No analyzer behavior changes.
- **Fix:** more of what only a type checker reads is no longer a change, in a second round
  designed from the benchmark's 60 development cases. A callable whose parameters' annotations
  alone changed is a refactor under the new `SDW-RULE-REFACTOR-ANNOTATIONS` when nothing it is
  decorated with or defined in can read them and each changed one is deferred or evaluates only the
  standard typing vocabulary; a changed return annotation stays an output contract change. A module
  or a plain class whose annotations or type variables alone changed is one under the new
  `SDW-RULE-REFACTOR-TYPING`, and a module whose `__version__` string alone changed under the new
  `SDW-RULE-REFACTOR-VERSION`; like every refactor, all three are hidden by default. Unchanged
  symbols given a finding fall from 28 to 17 of 71 in development and, measured once after the
  correction, from 18 to 14 of 29 held out, and no behavior change loses its finding or its
  category. The decision is recorded in `docs/decisions.md` and its safeguards in
  `docs/security.md`; schema 1.5 and every golden are unchanged.

## 0.16.0 - 2026-11-02

Sharper categories, measured on real code. A labeled public benchmark of 60 pull requests from ten
repositories, half a development split and half a held-out one labeled before the analyzer
changed, measures it, and three corrections designed against it read code that runs no differently
as no change: what only a type checker reads, imports in step with the code using them, and a
reworded exception message; a changed call into the package's own code is an unknown change rather
than a dependency interaction. Held out, unchanged symbols given a finding fall from 34 to 23 of 39,
every behavior change still has one, and the categories named stay as they were. A minor release
for the two new refactor rules, `SDW-RULE-REFACTOR-IMPORTS` and `SDW-RULE-REFACTOR-MESSAGE`, both
hidden by default like every refactor; schema 1.5 and every golden are unchanged, and the decision
is recorded in `docs/decisions.md`.

- **Evaluation:** a labeled public benchmark. `benchmark/cases.json` pins 60 pull requests merged
  into ten public repositories by their commits, sampled without choosing them by hand, and labels
  every Python symbol they change outside their tests with the categories a reviewer expects, or
  none when its behavior does not change; one annotator wrote the labels before reading the
  analyzer's output. Half are a `development` split, from `psf/requests`, `pallets/click`,
  `psf/black`, `encode/httpx`, and `python-attrs/attrs`, which the analyzer is changed against, and
  half a `held_out` split, from `pallets/flask`, `pallets/werkzeug`, `encode/starlette`,
  `Textualize/rich`, and `marshmallow-code/marshmallow`, labeled before it first was.
  `scripts/run_benchmark.py` clones the repositories outside the working tree, measures one split or
  both, and lists each disagreement, and `docs/benchmark.md` records the measurements.
- **Fix:** code that runs no differently is no longer a change. A module's or a class's own
  statements are compared as they run, without the blocks of an `if TYPE_CHECKING:` that the file
  binds to typing's constant and cannot rebind; a module whose other statements are the same is a
  refactor, under the new `SDW-RULE-REFACTOR-IMPORTS`, when its imports changed in step with the
  code using them; and a body that differs only in the prose of the messages it raises is one under
  the new `SDW-RULE-REFACTOR-MESSAGE`. Like every refactor, both are hidden unless
  `rules.emit_low_risk_refactors` is set. On the benchmark, unchanged symbols given a finding fell
  from 18 to 7 of 34 in development and from 34 to 23 of 39 held out, and every behavior change
  still has one.
- **Fix:** a changed call into the package's own code is no longer a dependency interaction. What a
  relative import binds, or an import naming the top-level package the file sits in, is the
  project's own code, like the module's own functions, so a changed call that reaches only such code
  is an unknown change under `SDW-RULE-UNKNOWN-INTERNAL-CALL`, whose summary now says "the project's
  own code". Five development findings of the benchmark changed; none held out did.

## 0.15.0 - 2026-11-02

Tests to run. Every analysis names the test files its change can affect, by what they import, or
says why the whole suite has to run, and the new `select` subcommand prints them for a test runner,
exiting 4 when the whole suite has to run; the Action gains the `run-all-tests` and `selected-tests`
outputs. A changed file that is not Python runs the whole suite unless the new `selection.ignore`
says no test reads it. With it, the roadmap's v1.0 regression selection is partly done. A minor
release for schema 1.5, whose only addition is the analysis's `test_selection`; no finding, score,
verdict, or obligation changes, every golden changes in `schema_version` and gains `test_selection`,
and the decision is recorded in `docs/decisions.md`.

- **Feature:** the tests a change can affect. Every analysis names, as the new `test_selection`,
  the test files its change can affect — those that import a changed file, directly or through the
  repository's other modules, those below a changed `conftest.py` or plugin it names, and the
  changed test files themselves — or says why the whole suite has to run: a changed file that is
  not Python, unless the new `selection.ignore` says no test reads it, a changed `setup.py`, a
  changed file never read by policy, or a head revision whose tests' imports cannot be followed
  within the bounds. A test file that loads modules by a name it does not write out or from a file
  path, or that starts another Python, is selected whenever Python changed. The brief gains "Tests
  to run"; the new `select` subcommand prints the test files alone, one per line, without
  analyzing what changed, and exits 4 when the whole suite has to run; and the Action gains the
  `run-all-tests` and `selected-tests` outputs. A selected path is only letters, digits, and
  `_./-`, or the whole suite runs. Schema 1.5: the analysis gains `test_selection`.

## 0.14.0 - 2026-11-02

Tests that ran a change. A coverage run measured with per-test contexts says which test executed
each changed line, and each such test is now a candidate for the finding on its own, at 0.65 when it
executed every changed line the report measures and 0.55 when it executed some, and still
unverified. The contexts come from the run's `.coverage` data file, named beside its report and read
as an untrusted SQLite database through a hardened connection, or from a small JSON report written
with `show_contexts`. With 0.12.0's test history, this completes the roadmap's composition with test
and coverage history, the last open part of its v0.2. A minor release for the new input and its
setting; schema 1.4 and every golden are unchanged, both tools' input schemas gain `coverage_data`,
and the decision is recorded in `docs/decisions.md`.

- **Feature:** tests that ran a change. A run measured with per-test contexts, as `pytest
  --cov-context=test` records them, says which test executed each changed line, and each such test
  is now a candidate test for the finding on its own: at 0.65 when it executed every changed line
  the report measures and 0.55 when some, added to its other evidence and never verified, with the
  reason "executed 2 of the 4 changed lines in the coverage report". The contexts come from the
  run's `.coverage` data file, passed beside the report as the new `coverage_data`,
  `--coverage-data`, `coverage.data_path`, or the Action's `coverage-data`, or from a small JSON
  report written with `show_contexts`. The data file is an untrusted SQLite database, read from
  memory through a hardened `sqlite3` connection under the new `rules.max_coverage_data_bytes`, 100
  MB by default. Both tools' input schemas gain `coverage_data`; the analysis's schema is unchanged.

## 0.13.0 - 2026-11-01

Connected changes through module variables. A changed module-level variable is grouped with the
changed code that reads it, in its own module or through an import, and with whatever reaches that
code through calls: a changed `TIMEOUT_SECONDS = 60` in `limits.py` and the changed `fetch` that
reads it in `client.py` are one change to test through `fetch`, and the brief names the variable.
With it, the roadmap's cross-file change grouping is done. A minor release for schema 1.4, whose
only addition is each change group's `variables`; no finding, score, verdict, or obligation changes,
the 18 goldens change in `schema_version` alone, and the decision is recorded in
`docs/decisions.md`.

- **Feature:** connected changes through module variables. A finding in a module's top-level code
  that changed a variable's assignment now joins the group of each changed symbol that reads the
  variable, in its own module or through an import of it or of its module, or that reaches through
  calls code that does: a changed `TIMEOUT_SECONDS = 60` in `limits.py` is connected to the changed
  `fetch` that reads it in `client.py`. A name the code binds itself, such as a parameter, is its
  own. The brief names each variable: "`fetch` (src/shop/client.py, `bc-003`) reaches
  `TIMEOUT_SECONDS` (src/shop/limits.py, `bc-004`)". Schema 1.4: each change group gains
  `variables`, the names a finding in top-level code is reached through.

## 0.12.0 - 2026-11-01

Test history. The commits up to the base say which test files kept changing with a module: one that
changed with a changed Python module in two or more of the last `rules.max_history_commits` is a
candidate for its findings, as a whole file, whatever its name or imports say, and adds to a
candidate other evidence found. A minor release for the new evidence and its setting; schema 1.3,
both tools' interfaces, and every golden are unchanged, and the decision is recorded in
`docs/decisions.md`.

- **Feature:** test history. The commits up to the base are read for the files each one changed,
  and a test file that changed with a changed Python module in two or more of them is a candidate
  for its findings, as a whole file, whatever its name or imports say; for a test other evidence
  already ties to the module, it adds to its score. Its reason says how many: "changed with
  src/shop/money.py in 4 of its last 20 commits". Merges and commits of more than 30 files are left
  out. The new `rules.max_history_commits` sets how many commits are read, 200 by default and `0` to
  read none. The analysis's schema is unchanged.

## 0.11.1 - 2026-11-01

Code spans without backslashes. A symbol or a path the brief writes in a code span now shows as it
is: Markdown reads no escape inside a code span, so `parse_amount` had shown as `parse\_amount` in
every evidence line, candidate test, resolved baseline finding, and connected change. A patch
release; the analysis, schema 1.3, both tools' interfaces, and every golden are unchanged.

- **Fix:** a symbol or path in a code span of the brief no longer shows backslashes: Markdown reads
  no escape inside a code span, so `parse_amount` showed as `parse\_amount` in every evidence line,
  candidate test, resolved baseline finding, and connected change. A code span now holds its text
  as it is, control characters still made visible, between one backtick more than the longest run
  it holds. The analysis and its schema are unchanged.

## 0.11.0 - 2026-11-01

Connected changes. The findings in Python code that calls connect are grouped under the entry points
a test reaches the rest through: a changed `checkout` that calls a changed `parse_amount` is one
change to test through `checkout`, listed in the new `change_groups` and said in the brief under
"Connected changes". With it, the roadmap's dependency graph is done. A minor release for schema
1.3, whose only addition is `change_groups`; no finding, score, verdict, or obligation changes, and
the decision is recorded in `docs/decisions.md`.

- **Feature:** the findings in Python code that calls connect are grouped. A finding reaches
  another when its symbol's code calls the other's, directly or through unchanged code, and each
  group is led by an entry point, a finding no other of the group reaches, with every finding it
  reaches: a test through it can exercise them all. The analysis lists the groups in the new
  `change_groups`, and the brief says them under "Connected changes". Two findings that only share
  a caller are not connected, and grouping changes no finding, score, or obligation.
- **Schema:** 1.3, for the additive `change_groups`, an empty list when no call connects two
  findings. The 18 canonical goldens change in `schema_version` and that empty list alone.

## 0.10.0 - 2026-11-01

Configuration files. The configuration files a repository names in the new `paths.config_files`
globs are compared key by key, beside its Python and its API schemas: a changed retry count,
timeout, limit, switch, or service address is a finding with the old and new value, redacted, as its
evidence, and its candidate tests are those that use the key's names. With API schemas in 0.9.0,
this completes the roadmap's config and API schema awareness. A minor release for the new input;
schema 1.2 and both tools' interfaces are unchanged, and the decision is recorded in
`docs/decisions.md`.

- **Feature:** configuration files are compared where the repository names them, in the new
  `paths.config_files` globs. Each changed YAML, JSON, or TOML file named there is compared key by
  key: every value added, removed, or changed is a finding named by its dotted key path, with the
  old and new value, redacted, as its evidence, and classified by its key's words — access, retry
  or timeout, a limit on a number, validation, a switch, or a connection — or as a change of default
  behavior. Its candidate tests are those that use the key's names. Naming a file includes it,
  whatever `include` says; `exclude` still leaves one out. A named file that cannot be read, or
  does not parse, leaves the analysis incomplete. Schema 1.2 is unchanged.

## 0.9.0 - 2026-11-01

API schemas. A changed OpenAPI 3, Swagger 2, or JSON Schema document, in YAML or JSON, is now
compared beside the Python change, operation by operation and keyword by keyword, and an
operation's findings map to the tests that request its route. Whether a file is a schema, its
content decides, and every other YAML or JSON file is accounted for without costing an analysis
its `pass`. A minor release for the new input; schema 1.2 and both tools' interfaces are
unchanged, and the decision is recorded in `docs/decisions.md`.

- **Feature:** API schemas are analyzed beside Python. A changed YAML or JSON file whose root
  says it is an OpenAPI 3, Swagger 2, or JSON Schema document is compared operation by operation
  and keyword by keyword — operations, parameters, request bodies, responses, media types,
  security, servers, and the schema keywords that decide what is accepted or returned — and each
  change is classified by whether it is part of a request, a response, or a reusable schema. An
  operation's candidate tests are the tests that request its route. Every other YAML or JSON file
  is counted as `not_api_schema`, and one that cannot be read as `unreadable_document`, neither of
  which keeps an analysis from passing; a schema that does not parse is a finding, and does. The
  default `include` gains `**/*.yaml`, `**/*.yml`, and `**/*.json`, and
  `rules.analyze_api_schemas: false` turns the comparison off. Schema 1.2 is unchanged; the
  limitation for a diff with nothing to analyze now says "no included changed Python source or API
  schema", and the brief's line for no finding no longer says Python.

## 0.8.2 - 2026-11-01

Test skeletons beside their candidates. A module without a test file of its name now gets its
new one beside the obligation's first candidate test rather than in the first test root, so a
layered suite keeps its layout; the first test root stands for an obligation without such a
candidate. The analysis, both tools' schemas, the CLI, and the patch format are unchanged.

- **Fix:** a test skeleton for a module without a test file of its name now goes in a new file
  beside the obligation's first candidate test, rather than in the first test root: where a
  module's tests live in `tests/unit/`, its new `test_<module>.py` does too. A candidate places it
  only if it is a test file at the analyzed commit, a module's obligations share one new file
  whatever their candidates, and none overwrites a module already at that path. Without a
  candidate, the first test root stands.

## 0.8.1 - 2026-11-01

A packaging patch. A source distribution built from a working copy no longer carries Claude
Code's per-user `.claude/settings.local.json`, and the artifact check rejects one that does;
hatchling, the build backend, moves to 1.33.0, which packages the same files. The package, its
two tools, the CLI, schema 1.2, and every output are unchanged.

- **Fix:** a source distribution built from a working copy no longer carries Claude Code's
  per-user `.claude/settings.local.json`. Hatchling honors the project's `.gitignore` but not a
  global Git ignore, which was all that kept the file out of this checkout's commits, so a local
  build packed it; CI builds from a clean checkout, and no source distribution was published.
  The sdist now excludes `/.claude`, `.gitignore` lists the settings file, and
  `scripts/verify_wheel.py` rejects a distribution with a `.claude` path.

## 0.8.0 - 2026-11-01

Test skeletons as a tool. `generate_test_skeletons` joins `analyze_semantic_diff` on the Hermes
plugin and the MCP server: given the IDs of the obligations the user approved, it returns the
patch of failing tests the `skeletons` subcommand prints, and never applies it. It names the
analysis by the analysis tool's own arguments, analyzing again without inference so a brief's
IDs carry over, or by `analysis_path` for a saved one. A minor release for the new tool; the
analysis tool, its schema 1.2, and every output of an analysis are unchanged. The decision is
recorded in `docs/decisions.md`.

- **Feature:** the `generate_test_skeletons` tool, served by the Hermes plugin and the MCP server
  beside `analyze_semantic_diff`. It is the `skeletons` subcommand as a tool: given the IDs of the
  obligations the user approved, it returns a patch adding a failing test for each, and never
  applies it. It names the analysis either by the analysis tool's own arguments, which it analyzes
  again without inference so a brief's IDs name the same obligations, or by `analysis_path`, the
  JSON of a saved analysis, for one made with inference. The Claude Code skill scaffolds only the
  obligations the user names. The analysis tool, its schema, and every output of an analysis are
  unchanged.

## 0.7.0 - 2026-11-01

Test skeletons for approved obligations. The new `skeletons` subcommand reads an analysis saved
with `--format json` or `both` and prints a patch adding a failing pytest or unittest test for
each obligation the user names, at the end of the changed module's test file or in that file
created in the first test root; the user reviews the patch and applies it, and nothing is
written. A minor release for the new subcommand and the new, additive `analysis_unreadable`
error code. The analysis command, its schema 1.2, and every output of an analysis are
unchanged. The decision is recorded in `docs/decisions.md`.

- **Feature:** test skeletons for approved obligations. `semantic-diff-weaver skeletons --analysis
  analysis.json --obligation to-001` reads an analysis saved with `--format json` or `both` and
  prints a patch adding a failing test for each approved obligation: at the end of the test file
  named for the changed module, one of the obligation's candidate tests first, or in that file
  created in the first test root. `--framework unittest` writes `unittest.TestCase` methods instead
  of pytest functions, and `--format json` returns the patch with where each test went and why any
  obligation got none. The patch is printed for review and `git apply`, never applied, and each
  test fails until it is written. The analysis is read as untrusted data, and its text reaches the
  test file only as escaped comments. An unusable analysis is the new, additive
  `analysis_unreadable` error; the analysis command and its schema are unchanged.

## 0.6.2 - 2026-11-01

Two classifier corrections. A changed `print` is a side effect rather than a dependency
interaction, and a changed assignment reads only the assignments that changed: assignments were
the last probed feature to read every value its delta showed. The schema stays at 1.2 and no
field, taxonomy value, or error code changes. On this repository's history and
`adaptive-policy-compilation`'s, 32 call classifications move from a dependency interaction to a
side effect, which raises their risk, and 11 state transitions become unknown changes, which
lowers it; one range's verdict moves, from `warn` to `review_required`. Both corrections are
measured in `docs/decisions.md`.

- **Fix:** a changed `print` is a side effect. It was a dependency interaction, with obligations
  about a dependency's failures and unexpected responses; `print` is now a side-effect term beside
  `warn`, so a changed line of output gets the side-effect obligations, the write occurring as
  intended and not otherwise, as a changed `sys.stdout.write()` already did. Each finding that
  moves gains 8 risk points. On this repository's history 4 of 348 call classifications move and
  no verdict changes; on `adaptive-policy-compilation` 28 of 179 move, and one range's verdict
  moves from `warn` to `review_required`, a rename of the identifiers its scripts print. The real
  pull requests of `docs/real-pr-validation.md` and the evaluation corpus are unchanged.
- **Fix:** a changed assignment reads only the assignments that changed. It read the targets of
  every assignment its delta showed, so an unchanged `state = ...` beside a changed `count = ...`
  made the change a state transition; every probed feature now reads only what changed, as
  comparisons, conditions, loops, and calls already did. On this repository's history 10 of 23
  state transitions among 389 assignment classifications become unknown changes, and on
  `adaptive-policy-compilation` 1 of 3 among 201; no range's highest risk rises and no verdict
  moves. The real pull requests of `docs/real-pr-validation.md` and the evaluation corpus are
  unchanged.

## 0.6.1 - 2026-10-31

A changed call is classified by what it reaches. A call to the module's own code — its functions and
classes, its classes' methods, and builtins that compute in-process — is an unknown change, not a
dependency interaction with obligations about a dependency's failures; the call rule reads its
keywords from the calls that changed; and a new warning is a side effect. The schema stays at 1.2
and no field, taxonomy value, or error code changes, but ranges that change calls are classified
differently, mostly from a dependency interaction to an unknown change: their findings and
obligations fall, and a range's highest risk falls in 31 pairs and rises in 2. The correction is
measured in `docs/decisions.md`.

- **Fix:** a changed call to the module's own code is no longer a dependency interaction.
  `SDW-RULE-DEPENDENCY` made every changed call that no keyword explained a
  `dependency_interaction_change`, with obligations about a dependency's failures and unexpected
  responses, so `self.get_help_spec(ctx)` replacing `self.make_metavar(ctx)` was one. A call
  change is now an unknown change, under the new `SDW-RULE-UNKNOWN-INTERNAL-CALL`, when every call
  that changed reaches the module's own code: a function or class it defines, a method one of its
  classes defines, called through `self`, `cls`, or the class, or a builtin that computes
  in-process, such as `len`. What an attribute holds is not known, so `self.client.fetch()` stays
  a dependency call. The call rule also reads its keywords from the calls that changed, so an
  unchanged `write_text(...)` no longer makes the call changed beside it a side effect, and `warn`
  is a side-effect term, so an added `warnings.warn` is one. On this repository's history 126 of
  348 call classifications move, and on `adaptive-policy-compilation` 62 of 179; a range's highest
  risk falls in 31 pairs and rises in 2. On the real pull requests of `docs/real-pr-validation.md`
  the dependency findings fall from 15 to 10. The evaluation corpus is unchanged.

## 0.6.0 - 2026-10-31

The GitHub Action compares each push with the previous one. Its pull-request comment keeps a
hidden digest of its analysis, and the next run reads it back and passes it to `--baseline`, so
the brief says which findings are new, updated, unchanged, or resolved since; the new `baseline`
input defaults to `previous`. The action now edits, and reads its baseline from, only the comment
its own identity wrote. A minor release for the new input; the analyzer, its schema 1.2, its CLI,
and every output are unchanged. The decision is recorded in `docs/decisions.md`.

- **Feature:** the GitHub Action compares each push with the previous one. Its comment now ends
  with a hidden digest of its analysis — each finding's category, path, symbol, risk, and an
  evidence fingerprint, compressed, with no evidence text — and the next run reads it back and
  passes it to `--baseline`, so the brief says which findings are new, updated, unchanged, or
  resolved since. The new `baseline` input defaults to `previous`; `none` turns it off, and a
  path compares with an earlier analysis's JSON. A digest that cannot be read or compared is
  reported in the log and left out, never failing the run.
- **Security:** the action edits, and reads its baseline from, only the comment its own identity
  wrote. The marker alone matched before, so a comment anyone posted starting with it, ahead of
  the action's first, was edited in its place, which GitHub refuses, and would have been read as
  the baseline. `scripts/pr_comment.py` gains `--author`, `github-actions[bot]` by default.

## 0.5.0 - 2026-10-31

An analysis now says what it advises and how it moved since an earlier one. The summary carries
an advisory `pass`, `warn`, or `review_required` verdict read from the overall risk under
configurable thresholds, which an analysis that left scope unread never passes, and `--baseline`
marks each finding new, updated, unchanged, or resolved against an earlier analysis's JSON. A
minor release, because the schema moves to 1.2 with the new `verdict` field and the optional
`baseline` object; every existing field, value, finding, and risk is unchanged, and
`baseline_unreadable` is a new, additive error code. Each decision is recorded in
`docs/decisions.md`.

- **Breaking (schema):** `SCHEMA_VERSION` is now `"1.2"`. `summary` gains a required `verdict`,
  `pass`, `warn`, or `review_required`, and the analysis an optional `baseline` object, `null`
  without a baseline. Every existing field and value is unchanged, but a consumer that validates
  the result strictly sees new fields and needs a version signal. `baseline_unreadable` is a new,
  additive error code.
- **Feature:** compare with an earlier analysis. `--baseline PATH`, or `baseline_report` in the
  tool arguments, names the JSON an earlier run wrote; each finding is then `new`, `updated`, or
  `unchanged`, matched by category, path, and symbol and compared without line numbers, and the
  earlier findings no longer reported are `resolved`. The brief counts each group and marks new
  and updated findings beside their IDs. The baseline is untrusted input: bounded by the new
  `rules.max_baseline_bytes`, validated field by field, and never rendered by its own prose, so a
  crafted file cannot write into the brief. An unusable one is a `baseline_unreadable` error.
- **Feature:** an advisory verdict. The summary says `pass`, `warn`, or `review_required`, read
  from the overall risk under the new `verdict` configuration section — `warn` from `warn_at`,
  `medium` by default, and `review_required` from `review_required_at`, `high` by default, either
  of them `none` to turn it off. An analysis that left scope unread or compared a commit with
  itself is never `pass`, whatever the thresholds say. The brief, and so the pull-request comment,
  opens with the verdict, and the GitHub Action exposes it as the `verdict` output. Nothing blocks
  on it: `--fail-on` still decides the exit code. On the evaluation corpus it is 3 `pass`, 12
  `warn`, and 3 `review_required`.

## 0.4.1 - 2026-10-31

Findings are classified by what changed. A comparison or condition is a boundary only when what
changed orders values, a loop is a retry only when it names one, a signature change that only
touches typing says so, and a return change is no longer hidden by an unrelated comparison;
the real pull-request validation now samples squash-merged pull requests. The schema stays at
1.1 and no taxonomy value or error code changes, but ranges that change comparisons, conditions,
or loops are classified differently, nearly always from a boundary or a retry to an unknown
change, and no range's highest risk rises. Each correction is measured in `docs/decisions.md`.

- **Tests:** `scripts/validate_real_prs.py` samples squash-merged pull requests and counts each
  pull request once. It took the two-parent merges reachable from the default branch, so
  `psf/black` and `encode/httpx`, which squash, contributed merges from 2018 and 2019, and a pull
  request merged into another branch was reported alone and again inside the merge that brought
  that branch in. It now reads the default branch's first-parent history and takes each commit
  whose subject names a pull request, reviewing a squash merge from its parent and a merge commit
  from where its pull request branched off. `docs/real-pr-validation.md` is regenerated on the
  five latest pull requests of the same four repositories, with a new hand-reviewed sample: four
  of ten findings are plausible as presented, against two in the previous one.

- **Fix:** an output-contract finding says what changed. A signature change that leaves what a
  caller passes alone — only its annotations, return annotation, type parameters, or type comments
  differ — is now worded as typing alone, under the new `SDW-RULE-SIGNATURE-ANNOTATIONS`, with the
  assumption that annotations matter only where something reads them; it stays an
  `output_contract_change`, where it used to ask callers to supply different arguments, and gives
  way to any other change its finding holds. And a changed comparison no longer drops every return
  change in its symbol, only one whose changed values each show it: click's
  `Argument.get_help_record` no longer returning `None` was hidden that way. On this repository's
  history 29 of 89 signature classifications are typing alone and 34 return changes are reported
  again, on `adaptive-policy-compilation` 1 of 54 and 26; no classification moves and no range's
  highest risk rises. One corpus golden changes its text and confidence, and precision and recall
  stay at 100%.

- **Fix:** a changed loop is a retry only when its names say so. `SDW-RULE-LOOP` made every
  changed loop a `retry_timeout_change`, so a `for` over a command's parameters and a `while` that
  trimmed words until a help text fit came with obligations to recover before a retry limit and
  to stop on a terminal failure. A loop is now a retry when what it iterates over or stops on, or
  its symbol's name, says `attempt`, `retry`, `timeout`, `sleep`, `backoff`, or `deadline` — not
  `limit`, which every loop has — read from a new AST probe of the loops that changed; any other
  is an unknown change under the new `SDW-RULE-UNKNOWN-LOOP`. All 54 loop classifications on this
  repository's history and all 45 on `adaptive-policy-compilation` move to unknown, none of them
  a retry, and no range's highest risk rises. The evaluation corpus is unchanged.

- **Fix:** a changed comparison or condition is a boundary only when what changed orders values.
  `SDW-RULE-BOUNDARY` made every changed comparison a `boundary_change` without reading its
  operator, so `is None` and `in STARS` were boundaries, and the condition rule counted every `==`
  and `!=` in every condition its delta showed, changed or not. A boundary is now an ordering, or
  an equality with a number or a `len()`, among the values that changed: `method == 'GET'` and
  `ch.type == token.STAR` order nothing. A comparison that is no boundary is read like such a
  condition, by its authorization, validation, and retry terms or as an unknown change under the
  new `SDW-RULE-UNKNOWN-COMPARISON`, and joins the condition's finding; `user.role == 'admin'`
  becomes an authorization guard. Both rules read their keywords from the changed values too, so
  an unchanged `row['valid']` no longer makes the change beside it a validation guard. Of 1,594
  classifications on this repository's history and 3,186 on `adaptive-policy-compilation`, 169
  and 86 move, nearly all from boundary to unknown, and no range's highest risk rises; on the
  real pull requests of `docs/real-pr-validation.md` the boundary findings fall from 13 to 2. The
  evaluation corpus is unchanged.

## 0.4.0 - 2026-10-31

The tool reaches Claude Code, and its candidate tests follow the code that reaches a change. A
Claude Code plugin serves the same tool over MCP; candidate mapping follows calls through
instances, packages, `importlib`, and module variables; changed tests are no longer analyzed as
product code; the GitHub Action reviews a pull request from where it branched off; and the
Anthropic adapter works with SDK 1.x and 2.x and the 5.5 models. The schema stays at 1.1 and no
error code changes, but findings, obligations, and candidate tests change on most ranges: each
output-affecting correction is recorded in `docs/decisions.md`.

- **Feature:** a Claude Code plugin. `/plugin marketplace add <path-to-checkout>` then
  `/plugin install semantic-diff-weaver@semantic-diff-weaver` adds an MCP server exposing the
  same `analyze_semantic_diff` tool and schema as the Hermes plugin, plus a `semantic-diff` skill.
  The server is a new dependency-free `semantic-diff-weaver-mcp` console script
  (`semantic_diff_weaver/mcp_server.py`) speaking MCP over stdio; the plugin launches it with
  `uvx`. Under it the authorized root is the Claude Code project directory, an operator-set
  `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` still wins, and the analysis is always deterministic. Its
  default result is the Markdown brief as plain text, with a declared 100,000-character result
  threshold, because Claude Code moves longer results out of the conversation into a file. See
  `docs/decisions.md` and `docs/security.md`.

- **Tests:** `scripts/validate_real_prs.py` reviews each merge from where its pull request
  branched off. It compared a merge's two parents as they were, so every commit the target branch
  gained after the branch point read as reverted by the pull request: on the 14 merges of
  `docs/real-pr-validation.md`, 150 of the 163 findings today's analyzer reports that way come
  from such commits, and the 166-finding merge of the July page changed no Python file. The page
  is regenerated with a correction note and a new hand-reviewed sample. `SDW-RULE-BOUNDARY` still
  calls any changed comparison a boundary, identity tests included, and `SDW-RULE-LOOP` any changed
  loop a retry.

- **Tests:** the Hermes compatibility job tests 0.19.0, the current release, in place of 0.18.2,
  and checks the parameters the interpreter really passes. Its list of `complete_structured`
  parameters was kept by hand: it required `json_mode`, which the plugin never passes, and left
  out `temperature` and `purpose`, so a Hermes release that dropped either would have sent every
  model call to deterministic fallback with CI green. `scripts/verify_hermes.py` and the
  real-runtime test now require the parameters `LlmClient` declares. 0.14.0, 0.18.2, and 0.19.0
  all accept them, and nothing the plugin uses changed in 0.19.0. See `docs/decisions.md`.

- **Fix:** the Anthropic adapter works with SDK 1.x and 2.x, and no longer sends `temperature`.
  The extra allowed only 0.x releases, and the adapter passed `temperature` 0.1 to the models
  that still honor it, such as `claude-sonnet-4-6`, as a keyword argument that SDK 1.0 removed.
  Routing it through `extra_body` instead would not survive SDK 2.0, which sends API version
  2026-10-21, on which `temperature`, `top_p`, and `top_k` return HTTP 400 on every model. Both
  failures send every call to deterministic mode without an error. The value is now never sent:
  those models sample at their default temperature instead of 0.1, the default model,
  `claude-opus-5`, never received it, and `claude-haiku-5-5`, which rejects anything but the
  default, now works. See `docs/decisions.md`.

- **Fix:** the `anthropic` extra no longer admits releases before 0.77. Every request carries
  `output_config`, which `messages.create` accepts only from 0.77, so on 0.40 through 0.76, which
  the extra allowed, each call raised `TypeError` before it was sent and fell back to
  deterministic mode. The extra is now `anthropic>=0.77,<3`.

- **Fix:** `claude-opus-5-5` and `claude-sonnet-5-5` no longer fall back to deterministic mode on
  every call. The adapter turns thinking off so the interpreter's small `max_tokens` bounds the
  JSON, and sent both `{"type": "disabled"}`, which each rejects with HTTP 400. Claude Opus 5.5's
  thinking is always on, so it is now sent no `thinking` parameter, as the Fable and Mythos
  families are; Claude Sonnet 5.5 is sent `{"type": "between_tools"}`, its way of turning
  thinking off.

- **Fix:** an added module that is only a docstring is no longer a finding. Each package of
  `adaptive-policy-compilation` opens with an `__init__.py` that only describes it, and each was
  reported as new behavior beside the package's functions, while an empty `__init__.py`, whose
  diff has no hunk, never was. An added module whose top-level code is only a docstring, comments,
  or nothing now produces no finding; its definitions are still reported, and so are a removed
  module and an added one that runs anything. On `adaptive-policy-compilation`, 16 findings go and
  no risk score moves, and two ranges at the 100-symbol bound fit one more real symbol each.

- **Fix:** the GitHub Action reviews a pull request from where it branched off. `base-ref`
  defaulted to `github.event.pull_request.base.sha`, the base branch as it stood when the pull
  request opened, and the analyzer compares two trees as they are: commits the base branch gained
  before then read as reverted by the pull request, and once the head merged the base branch, as
  its own. Unless `base-ref` is set, the action now reviews from `git merge-base` of the base
  branch as checked out, which `fetch-depth: 0` already fetches, and the head, with the event's
  base commit standing in when that branch is missing. An explicit `base-ref` is compared as
  given.

- **Fix:** an obligation that several findings share no longer gives every place to one test
  file. Findings sharing an obligation pool their candidate tests, cut to five, and among equal
  scores the cut went by path: on `adaptive-policy-compilation`, a new package's 37 findings and a
  changed `CODE_ROOTS` tuple shared one obligation, every candidate scored 0.60, and all five
  places went to `tests/test_escalations.py`. Among equal scores the test files now take turns,
  so that obligation shows three of those tests and both tests reading `CODE_ROOTS`. A lower score
  never comes before a higher one, and no finding, score, or coverage status moves; 65 of 493
  obligations there and 184 of 726 on this repository show other tests.

- **Fix:** the tests that read a changed module variable are named. A change to a module's
  top-level code has the symbol `<module>`, which no test can name, so its tests stood only as
  their file: adding an entry to `adaptive-policy-compilation`'s `CODE_ROOTS` tuple got
  `tests/test_provenance.py` as a whole file, although two of its tests read the tuple. An
  assignment change now carries the variables it writes to, `CODE_ROOTS` alone among the
  module's assignments, and a test whose body or name uses one is listed by name with the reason
  `changed module variable in bounded test body` or `changed module variable in test name`; the
  rest of its file still stands as the file. Over their first-parent histories, 31 module findings
  of `adaptive-policy-compilation` gain 86 named tests and 31 of this repository's gain 55, and
  five risk scores fall where a module change without a candidate gains one.

- **Fix:** a changed assignment is a state transition only when it is named for state.
  `SDW-RULE-STATE` made every changed assignment a `state_transition_change`, so adding an entry
  to a module constant, `CODE_ROOTS`, led a brief with obligations to verify, reject, and repeat
  a transition, and set its overall risk at 51 where every other finding scored 42. The rule now
  needs `state`, `status`, or `transition` in what the assignment writes to or in its symbol's
  name, read from the AST so that prose and values do not count; any other changed assignment is
  an `unknown_semantic_change` under the new `SDW-RULE-UNKNOWN-ASSIGNMENT`. Of 197 assignment
  classifications on `adaptive-policy-compilation` and 329 on this repository, 194 and 310 move
  to unknown, no other classification moves, and every risk score that changes falls. A new
  corpus case, `module constant`, keeps it, and the corpus stays at 100% precision and recall.

- **Fix:** a test that runs a changed function comes before one that only loads its module.
  `semantic_candidates.py` runs its classifiers from `CLASSIFIERS`, a table no call names them in,
  so the call graph reached `_classify_condition` only by loading the module, alike for every test
  importing it: `test_every_condition_site_records_its_probe`, which extracts symbols, led ahead
  of `test_the_condition_rule_reads_comparisons_from_operators`. Code reading a module-level
  variable now uses what its value names without calling it — functions in a tuple, list, set,
  or dict, through the variables and imports it copies and a call's arguments — while
  `repo = Repository(path)` called its class when the module loaded and names none. Among equal
  scores and shared words, a test reaching the symbol through calls now comes before one that
  only loads a module naming it: `_classify_condition` is led by the condition rule's test,
  `verify_wheel._installed_script` by `test_main_installs_only_after_both_archives_pass`, and
  `meal-manager`'s repository constructors by the tests that make a repository. Only the order
  changes: no score, reason, or risk score moves.

- **Fix:** the words a test shares with a change weigh by how much they single it out. Every
  shared word counted once, so `json`, in the name of every repository of `meal-manager`, put a
  test of atomic JSON writes before `test_add_dish_dict` for `JsonDishRepository`. A word now
  weighs by how few symbols of the modules in the changed file's directory name it too, an
  inverse document frequency, and a function named by one word, a verb such as `run` or
  `_uses`, adds none, as the name signal already held: `CallGraph._uses` keeps the graph's own
  tests rather than the mapper's tests whose names say "uses". Only the order changes again:
  `JsonDishRepository`, `JsonAliasRepository`, `JsonHistoryRepository`, and
  `JsonTuningRepository` keep their own domain's tests instead of the atomic-write ones.

- **Fix:** tests that reach a change alike are ordered by what they are about. Among candidates
  with equal scores and no test naming the symbol in its body, the order fell to paths and
  names, and the five kept could be any of dozens of integration tests. A test whose name or file
  shares more words with the changed symbol's class, function, or module now comes first, and
  category words only break what is left: `meal-manager`'s `_sweep_stale_temps` is led by
  `test_atomic_write_sweeps_stale_temps`, `_merge_expiry` by
  `test_merge_ingredient_alias_keeps_expiry`, and `DataDirLock`'s methods by
  `test_data_lock_configure_rejects_while_held`, each in place of an unrelated test. Only the
  order changes: no score, reason, or risk score moves.

- **Fix:** category terminology no longer ranks a test that reaches a change above one that
  calls it. A test's words matching the change's category added 0.10 to any test that imports
  the module and reaches the symbol, so `meal-manager`'s tests reaching `atomic_write_json`
  through a repository's `save`, whose words were about errors, pushed the tests that call it out
  of its error-handling list. The words now count for a test named after the symbol or its
  module, one that calls the symbol itself — naming it in a module it imports, through a helper
  too, or calling it on an instance of a class it makes or reads — or one only its file ties to
  the change, and no longer for a test that reaches the symbol through other calls. A mention in
  the test's text is no call: a message saying "resolve" does not call `CallGraph._resolve`.
  Candidate order changes on `meal-manager` (18 of 91 lists) and this repository (63 of 157), and
  no risk score moves; `distiller` is unchanged.

- **Fix:** a package's `__init__.py` is named by its package. Candidate mapping named it
  `shop.__init__`, so no test importing `shop` counted as importing it, a `test_init.py` mirrored
  every `__init__.py`, and its module never named a test. It is now named like `shop.py` for each
  of those, and the repository's own `__init__.py` is the root package. A test imports a package's
  `__init__.py` when the call graph locates one of its imports there — the package itself, or a
  name it binds — and not when it imports one of the package's modules, which runs the
  `__init__.py` as loading any module runs what it imports. On `meal-manager`, the test that loads
  the plugin package becomes a strong candidate for its `register`, `atomic_write_json`'s own test
  becomes a strong one, and the top-level code of `src`, `src/handlers`, and `src/repositories`
  gains the test files that load them: four risk scores fall, the overall from 57 to 56. One risk
  score falls on this repository, `ast_diff/__init__.py`'s, and `distiller` is unchanged. A change
  to the root `__init__.py` no longer fails the analysis, which an earlier draft of this change did.

- **Feature:** a test that loads the package it lives in is related to it. `meal-manager`'s tests
  load the plugin itself as `importlib.import_module(_PLUGIN_DIR.name)`, where
  `_PLUGIN_DIR = Path(__file__).resolve().parent`, and call `_pkg.register(...)`; the name is
  known only at run time, so the load was dropped. The index now reads the name of a test file's
  own directory — through `Path(__file__)`, `.resolve()`, `.parent`, `.name`,
  `os.path.dirname`, `os.path.basename`, module-level variables holding those, or
  `__package__` — as the test's own package, which for a test at the repository's root is the
  root package the call graph names `""`, and a name starting with a dot, `.register`, is
  relative to it. Taking `meal-manager`'s `register` as changed, `test_register_wires_every_tool`
  becomes its candidate where it had none; the measured ranges are unchanged, since that test
  reached the same code through the modules it also loads.

- **Fix:** a test holds an instance it makes or reads, not one a module makes when it loads. A test
  that reaches a class may call methods on an instance of it, but reaching a class counted loading
  a module whose top-level code makes one: every test importing `meal-manager`'s `dii` held its
  session store, and `.get` on any dictionary reached `IngredientSessionStore.get`. A test now
  holds an instance of a class it reaches through calls without loading a module, or of a
  module-level variable it reads, as `_dii_mod._store` does. The index also records the test's
  attribute chains and what the file's `import` statements bind, so
  `_repos_mod.JsonFridgeRepository(...)` is the class the module re-exports. On `meal-manager`,
  19 of 91 candidate lists swap 44 candidates for tests that use what changed, and no risk score
  moves; this repository and `distiller` are unchanged.

- **Feature:** a test that loads a module with `importlib` is related to it. `meal-manager`'s tests
  load everything that way, `importlib.import_module(".src.dish", _PLUGIN_DIR.name)` and a
  `_load_handler("add_dish")` helper that formats the name, so no test related to any of its
  modules. The test index now reads `importlib.import_module` calls whose name the file writes
  out — a literal, a module-level constant, or an f-string or concatenation of those, including a
  same-file helper's argument at each call — resolving a relative name against the package given,
  or the test file's own when that is known only at run time, and records what each name the file
  assigns from one stands for: `add_dish = _load_handler("add_dish")` is
  `src.handlers.add_dish.HANDLER`. An import inside a test function, of either kind, now belongs to
  that test alone. On `meal-manager`'s `8894749`, 60 of 91 findings gain their first candidate
  tests and 83 risk scores fall, the overall from 62 to 57; this repository changes 2 candidate
  lists, through the imports inside tests, and `distiller` none.

- **Fix:** an attribute a method reads on `self` is a member of its own class. A class's members
  know whatever any of them knows, so once `meal-manager`'s repositories kept the shared
  `DataDirLock` as `self.lock`, every `self.path` they read, their own data file, reached the
  lock's `path` property: 115 symbols reached it instead of 34. Module references now record the
  attributes a method reads on its own instance or class apart from the others, and the call graph
  looks them up only on that class and the classes it inherits from, still following what they
  return; `self.lock.path` reads the lock's. On `meal-manager` the graph loses those 19 edges and
  gains none, and `DataDirLock.path` is reached from 46 symbols; this repository's graph is
  unchanged, and so are candidate tests everywhere.

- **Fix:** a `src` directory that is itself a package keeps its name in the call graph. Module
  names drop a leading `src` or `lib`, as a `src` layout needs: `src/distiller/cli.py` is
  `distiller.cli`. But `meal-manager`'s `src` has an `__init__.py` and is imported as a package, so
  `from .. import data_lock` in `src/repositories/__init__.py` climbed to a package named `""`,
  the name of the plugin's own `__init__.py`, and never reached the lock `src/__init__.py`
  re-exports. A `src` or `lib` with an `__init__.py` now keeps its name, and its modules are still
  found without it, after every other name. On `meal-manager` the graph gains 40 edges and loses
  none, and `DataDirLock.configure` is reached from `register` and the repositories' `configure`;
  candidate tests are unchanged on every measured range.

- **Feature:** a call on an instance another module holds is followed into its class.
  `meal-manager`'s handlers call `dish_repo.load()` on the `JsonDishRepository` that
  `repositories/__init__.py` makes on import and they import, and the call graph stopped there:
  a module-level variable was no symbol, so neither the import nor the call resolved. Module
  references now record what each module-level variable is assigned — the class a call makes, the
  function it calls, another variable, a container's items — and its annotation, and a symbol
  knows the classes a variable it uses holds, its own module's or one it imports, through
  re-exporting packages and chains such as `stores.pantry.load()` too. This replaces the rule that
  every symbol of a module knows what the module's top-level code makes, and an attribute no longer
  resolves to a name an import binds. On `meal-manager`'s head, methods reached by some symbol go
  from 69 to 96 of 105; its candidate tests are unchanged, since they load modules with
  `importlib`. `distiller` and this repository have no such instances and are unchanged.

- **Feature:** a call on an instance is followed into its class's module. `cart = Cart();
  cart.total()` stopped at `cart.total`, since `cart` is a local variable, so a method of a class
  from another module was reached only by tests that imported its module and named the method.
  The call graph now records which symbols are classes, their bases, and each function's return
  annotation. A symbol knows the classes it makes, annotates with, or inherits from, those the
  functions it calls are annotated to return, those their fields hold, what any member of its
  class knows (`self.cart = Cart()` in `__init__`), and what its module's top-level code makes,
  and an attribute it uses reaches the method of that name on those classes and the bases they
  inherit from. A subclass's override is reached only where the subclass is known. A test that
  reaches a class and calls a method on it reaches the method too, and a test now starts from what
  it imports through a re-exporting package, such as `from shop import Cart`, for which import
  names keep their case. On this repository's `v0.3.0..main`, 14 candidate lists change and
  `StructuralDelta` falls five points; taking each of its 94 methods as changed, 70 have candidates
  instead of 68. `distiller` and `meal-manager` are unchanged.

- **Fix:** a test that calls a changed symbol no longer ranks below the tests that reach it
  through other calls. A mention of the symbol in a test's body and a reach through its calls
  were meant as one piece of evidence, never added together, but a reach from a module the test
  imports had come to count 0.15 against the mention's 0.10, and a test that calls the symbol
  kept its mention; a reach through another module, meanwhile, added to it. The reach now
  replaces the mention wherever both hold, and among equal scores a test whose body names the
  symbol ranks first, so `test_line_sets_are_judged_like_ranges` leads
  `CoverageMap.status_for_lines` instead of missing its five candidates. A test named after a
  symbol, importing its module, and calling it now scores 0.60 instead of 0.55, a strong
  candidate: `distiller`'s `RunArgs` falls four points, and 15 risk scores on this repository's
  `v0.3.0..main` fall four or five. The test that runs `python -m distiller` no longer leads
  `evaluate.run`, as the mention it scored was `subprocess.run`.

- **Feature:** a test is followed into modules it never imports. Candidate mapping stopped at
  the module a test imported, so a test of `cli.main` did not count for `messages`, which `main`
  calls, and a helper changed beneath an unchanged module counted no test that reaches it through
  that module. The new `call_graph.py` reads the modules tests import and the changed ones at
  head, follows their imports under file, byte, and time bounds, and resolves each attribute chain
  through the module's imports and re-exporting packages, so `messages.unexpected_failure` is that
  function and `store.get` on some object is not `cache.get`. A test that reaches a changed symbol
  only through another module is a candidate, "changed symbol reached through another module's
  calls", but never a strong one on its own, since static reach through an orchestrator such as
  `service.analyze` takes every branch; a package import and category terminology no longer add
  to it. Reaching a symbol from a module the test imports now counts 0.15 instead of 0.10, so such
  a test ranks above one that reaches it only from afar. A graph cut short by its bounds rules no
  helper untested. On `distiller`, `unexpected_failure` gains the tests that reach it through
  `cli.main` and `evaluate.run` the one that runs `python -m distiller`; no risk score changes
  there, and two change on this repository's `v0.3.0..main`.

- **Feature:** candidate mapping tells a helper the tests reach from one nothing calls. A test
  that loads a changed module is now followed through the module's own calls — `cli.main` calls
  `_run_command`, which builds `_parser`, which hands `pr_number` to argparse — and through the
  helpers of its own file, so it becomes a candidate for every symbol it reaches ("changed
  symbol reached through calls"). Before, a helper no test named had only its module's test
  file, the same as a helper nothing calls. A private, undecorated helper that no such test
  reaches or names now has no candidate, since only its module calls it; a public function or a
  decorated helper keeps the file, as something else may call it. On `distiller`, `_parser`,
  `_run_command`, and `pr_number` gain the tests that reach them and fall four or five points;
  on this repository, 24 private helpers reached through their module's public functions gain
  their first candidate.

- **Fix:** added code reads as added, and an added or removed class or module shows what it is.
  Every added symbol, a brand-new file's included, was "added without a reliable semantic match"
  and warned that "callers or observable behavior may change" — the wording of a rename the
  matcher could not correlate. An added symbol now reads "A callable or structural symbol was
  added." with "New behavior becomes reachable; its intended contract needs characterizing
  tests.", a removed one names the callers it may break, and the old wording stays for the
  ambiguous near-matches it describes. The evidence of an added or removed class showed only its
  `bases(...)`, and a module only `module`. A class now shows its decorators, bases, and fields
  (`@dataclass class RunArgs: pr: int, head: str, …`) and a module its first top-level
  statements. Scores, confidence, and obligations are unchanged.

- **Fix:** running without a model is no longer reported as a fallback. The CLI's `--no-llm`, a
  CLI without a provider, and the Claude Code server run without one by design, yet every result
  warned "No inference model was provided; returned deterministic fallback findings." and listed
  "LLM interpretation was unavailable; deterministic fallback was used." among its limitations,
  so a reader took the analysis for a degraded one. Such a result now has no warning and states
  "No model interpreted the findings; each comes from a deterministic structural rule." A model
  that was called and failed still reports the fallback. The `deterministic_fallback` origin and
  `deterministic_mode` are unchanged. Sixteen evaluation goldens change accordingly.

- **Fix:** a candidate test pooled into an obligation from several findings keeps the reasons
  of its best match. It kept the best score but the union of every match's reasons, so the
  reasons no longer explained the score: on `distiller` one test showed 0.60 with five reasons
  worth 0.95. Every listed candidate's reasons now add up to its score; which tests are listed,
  and every score, are unchanged.

- **Fix:** tests matched only through their file stand as that file. A mirrored file name, an
  import, a configured mapping, a `python -m` run, and a package import are evidence about a test
  file and hold for every test in it, yet each test was listed as a candidate of its own and the
  list cut to five alphabetically: a `cli.py` helper that no test names got the first five of
  `test_cli.py`'s eight tests. Such tests now make one candidate, the file, with the symbol
  `<module>`, shown in the brief as `tests/test_cli.py` (whole file). A file with one such test
  still names it, and no score or risk changes. On this repository's `v0.3.0..main` 50 findings
  gain a whole-file entry and two obligations change their candidate list.

- **Fix:** importing a package no longer counts as a direct import of every module in it.
  `from distiller import cli` records `distiller`, and every module under an imported package was
  treated as imported, as "direct module or symbol import". With category terminology alone that
  reached the 0.35 threshold, so tests of one module were proposed for modules they never touch:
  on this repository, the skill's risk-formula test for most of `mcp_server.py`, and other
  scripts' tests for `scripts/verify_wheel.py`. The relation is now its own signal, "changed
  module's package imported", at 0.15: enough to confirm a test named after the change —
  `distiller`'s `unexpected_failure` keeps its test — and never enough with terminology alone. On
  this repository's `v0.3.0..main`, 28 findings lose candidates that were all unrelated and score
  six or seven points higher; `distiller` and `meal-manager` keep every candidate.

- **Fix:** a changed `__main__.py` finds the tests that run it. No test imports a package's
  `__main__.py`; they run it with `python -m pkg`, so a changed one never had a candidate and its
  finding carried the full test gap. `tests/test_main.py` now mirrors `__main__.py` — a test file
  names a module without the underscores that make it private or special, so `test_common.py`
  also mirrors `_common.py` — and a test file that runs `pkg` as a program, as
  `[sys.executable, "-m", "pkg"]`, `"python -m pkg"`, or `runpy.run_module("pkg")`, counts as
  much as an import of `pkg/__main__.py` ("changed module run with python -m"). Running any other
  module adds nothing, being as coarse as an import of it. On `distiller`, `__main__` gains
  `test_python_m_distiller_exits_with_what_main_returns` and the overall risk falls from 49 to 42.

- **Fix:** a test named after a changed symbol is found when the name has more than one word,
  and a single word no longer finds tests about something else. Test names and bodies were split
  into single words, so `pr_number` could never match `test_pr_number_rejects_zero`, while `run`
  matched any test whose name or body held `run_args` or `run_args_from`. A symbol's name now
  matches a test name as whole words in sequence — `RunArgs` and `_run_args` read as `run_args` —
  and a test body by whole identifiers, a private wrapper such as `_serve` reading as `serve`. A
  single word names the symbol only in a test whose body also uses it, a dunder such as
  `__init__` names nothing, and a test's own name no longer counts as part of its body. On
  `meal-manager`, `atomic_write_json`, `validate_state`, and `from_dict` gain their tests and six
  risk scores fall by six or seven points; on `distiller`, `messages.unexpected_failure` gains the
  test named after it.

- **Fix:** an obligation no longer shows one finding's candidate tests for another that has none.
  Equivalent scenarios merged on their template's wording, which names no symbol, so every finding
  of a category shared one obligation, its candidate tests pooled and its status
  `candidate_exists_unverified` as soon as any one had a candidate. A finding with no test was
  listed under another's tests, and nothing in the brief told the two apart. Obligations now
  merge only between findings with the same coverage status, so findings without a candidate get
  their own obligation reading "none (no_candidate_found)", at the higher priority their test gap
  already earned. Covered and uncovered findings no longer share an obligation either: each keeps
  its own grounded verdict, where a shared one used to fall back to static matching. The
  obligation grouping high-risk overflow past `max_test_obligations` reports its least-tested
  finding's status. Risk scores are unchanged, and the obligation count rises: 25 to 42 on
  `meal-manager` `8894749`, where 67 of 91 findings had been listed under other findings' tests.

- **Fix:** changed tests are no longer analyzed as product code. The default include is `**/*.py`,
  so a branch that added a module and its tests reported every test function, helper, and nested
  fake as a medium-risk behavior change with an obligation to test it — 17 of 28 findings on one
  such branch — and those findings set the overall risk. A changed file under a `test_roots`
  entry, a `conftest.py`, or a file named `test_*.py` or `*_test.py` that defines a test is now
  left out as `test_file` ("test file(s) left out by `analyze_test_files: false`") and stays a
  candidate test. A name alone is not enough: a production module named like a test, such as
  this repository's `test_mapper.py`, is still analyzed. Files under a test root no longer count
  toward the changed-file and changed-line budgets. The new `rules.analyze_test_files: true`
  restores the previous scope.

- **Fix:** a changed file that is not Python is excluded as not Python. The default include is
  `**/*.py` and the path filter ran first, so every Markdown or YAML change counted as
  `path_filter` and the brief called it "outside the configured include and exclude paths", even
  in a repository that configured none — which read as a configuration problem. The extension is
  now checked first, so such files count as `unsupported_extension` ("not Python"), and
  `path_filter` keeps the Python files the include and exclude patterns reject. The same files are
  excluded and every finding is unchanged; only the reason in `scope.excluded_counts` moves.

- **Feature:** comparing a commit with itself says so. When the base and head refs resolve to the
  same commit — `main` and `HEAD` before a change is committed — the result's 0/100 risk at 100%
  confidence read like a clean review. It now carries a warning that nothing was compared and that
  only committed changes are analyzed. It stays a successful result rather than an error, because
  it is accurate, and nothing else in it changes.

- **Fix:** a test named after a changed module is now its candidate. Code with one module per
  tool — each exporting a generic `HANDLER`, loaded with `importlib` — gave candidate mapping
  nothing to match, so a handler's own tests were never proposed while the token `handler`
  proposed unrelated ones. A test whose name spells a multi-word module stem, such as
  `test_register_cooked_meal_rollback`, now scores like a mirrored file name; a module mention in
  a test body only confirms such a test. On `meal-manager`, 25 obligations gained candidates and
  32 risk scores fell by 6 or 7 points as their test gap closed; this repository is unaffected.

- **Feature:** the Markdown brief carries finding and obligation IDs. Each finding shows its
  `bc-` ID, and each obligation its `to-` ID and the findings it covers, so a question about
  specific obligations no longer needs the JSON. Under Claude Code, a brief too large for the
  host is rendered again with shorter evidence excerpts — never fewer findings or obligations —
  instead of being saved to a file the model cannot read in parts.

- **Fix:** coverage grounding judges the lines the diff changed, as documented, not each finding's
  whole symbol. A finding's span is its symbol — for `<module>`, the whole file — so one
  uncovered, unchanged line hid a covered change, and the summary summed overlapping spans, so it
  could report more "changed lines" than the file had — 411 in a 366-line file whose diff added 46.
  Changed lines now come from the `--unified=0` hunks, and each is counted once per file. Only
  analyses given a coverage report are affected.

- **Fix:** authorization failures say how to fix them. Every `path_outside_repository` error
  carried the remediation "Use a repository-relative path that remains inside the resolved Git
  repository", including a repository refused for lying outside the authorized workspace, where no
  relative path can help. Refusals now name the remedies — a path inside an authorized root, or the
  operator listing its directory in `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` — with the entry
  separator and a warning that setting the variable replaces the default root, so the previous
  default must be listed too. A misconfigured
  variable, a missing path, and a filesystem-root entry each get their own. The error code and
  messages are unchanged; repository-relative path errors keep their remediation.

- **Feature:** the Markdown brief says why scope was left out, not only how much. Below the
  **Scope:** line, an **Omitted:** line counts each omission reason in words — for example
  "2 low-risk refactor(s) hidden by `emit_low_risk_refactors: false`" — and an
  **Excluded files:** line does the same for exclusions. A reason without a phrase is shown as its
  code. The canonical JSON already carried these reasons and is unchanged; the brief is what the
  CLI prints, the GitHub Action comments, and Claude Code reads.

- **Fix:** the deterministic keyword rules no longer read the words of prose string literals, so a
  changed message such as `'Retry with a narrower diff'` is no longer a `retry_timeout_change`.
  Comparisons, conditions, and calls are classified from a probe built from the AST: identifiers,
  attribute and keyword names, and literals without whitespace, which still carry keys and headers
  such as `'Authorization'` or `'retry_limit'`. On this repository's history 10 of 1,909 evidence
  classifications changed, each one resting only on prose; the evaluation corpus is unchanged. See
  `docs/decisions.md`.

- **Fix:** the condition rule decides whether a changed condition compares from its AST operators,
  not by searching its text for `<`, `>`, `==`, or `!=`. An operator inside a string literal or a
  shift (`1 << bit`) no longer makes a boundary, and an equality that redaction consumed —
  `token == expected` is displayed as `token =[REDACTED] expected` — is no longer missed. On this
  repository's history one of 1,989 classifications changed; the evaluation corpus is unchanged.

- **Fix:** stop blaming a Hermes host when no model is in use. The `warnings` entry for a run
  without a model read `Hermes-hosted LLM unavailable; returned deterministic fallback findings.`
  on every transport, although the CLI's `--no-llm`, a CLI without a provider, and the Claude Code
  server run without one by design; it now reads `No inference model was provided; returned
  deterministic fallback findings.` The `llm_unavailable` and `llm_schema_failure` remediations
  name both ways to supply a model, and the `internal_error` remediation no longer points at
  Hermes debug logs, which never held stage-level details. Error codes and findings are unchanged.

- **Tests:** `scripts/verify_wheel.py` gains offline unit tests for every archive defect it
  rejects, which the gate — only ever run on a good build — could not show. Writing them found
  three gaps, now closed: a wheel without `METADATA` crashed with `StopIteration` instead of being
  reported; entry points were matched as substrings, so a line under the wrong group or a
  near-miss target such as `cli:main_legacy` passed; and the install phase never ran the
  installed `semantic-diff-weaver-mcp`, which it now asks for its tool list.

## 0.3.0 - 2026-07-30

- **Feature:** support the one-command plugin install,
  `hermes plugins install sergiparpal/semantic-diff-weaver --enable`. The installer clones the
  repository into the Hermes plugins directory without building it, so the root `__init__.py` now
  appends its own directory to `sys.path` before importing the package — previously the directory
  form loaded only when the wheel was also pip-installed. A missing Pydantic or PyYAML is reported
  by name with the command that fixes it instead of as a bare `ModuleNotFoundError`. `plugin.yaml`
  gains `manifest_version: 1` and an explicit empty `provides_hooks`, and a new `after-install.md`
  walks through enabling, dependencies, authorized roots, and the first run. See
  `docs/decisions.md`.

## 0.2.0 - 2026-07-26

The project becomes runnable without Hermes: a standalone CLI, a GitHub Action, an optional
inference provider, and coverage grounding. The Hermes plugin path is unchanged.

- **Fix:** define statement ordering as a permutation instead of content inequality.
  `SymbolSnapshot.statement_order` entries embed unparsed expression content, not just sequence
  identity, so comparing the tuples for inequality reported a phantom reordering on any pure
  content edit — adding a keyword argument to `return client.fetch(x)` moved nothing yet emitted
  `ordering_change`. Ordering now requires a permutation, mirroring the test `_append_call_delta`
  already applied to call names. Material precision on the 17-case corpus rises from 88.24%
  (15/17) to 100.00% (15/15) with recall unchanged at 100%; both removed findings were verified
  non-genuine. See `docs/decisions.md`.
- **Breaking (schema):** `SCHEMA_VERSION` is now `"1.1"`. `CoverageStatus` gains
  `covered_by_existing_tests` and `changed_lines_uncovered`, and `AnalysisResult` gains an
  optional `coverage` object. Every existing value is unchanged and `coverage` is `null` without a
  report, but a consumer that exhaustively matches `coverage_status` now sees new values and needs
  a version signal.
- **Feature:** ground candidate coverage in an ingested coverage report. `--coverage PATH`,
  `coverage_report`, or `coverage.report_path` accepts a coverage.py JSON or lcov `.info` report,
  sniffed by content and bounded by the new `rules.max_coverage_bytes` (default 20 MB). The report
  is untrusted input data and nothing in it is ever opened or executed. A changed file absent from
  the report is reported as **unknown, never uncovered**, and unmatched files are counted and
  warned about. `CandidateTest.verified` stays `false`: coverage says a line ran, not that a test
  asserts the change. Cobertura/JaCoCo XML is excluded deliberately — see `docs/decisions.md`.
- **Fix (Windows):** the CLI writes UTF-8 regardless of the platform locale encoding. The
  brief contains U+00B7, U+2014, and U+2205, and Python selects the *locale* encoding for
  stdout — cp1252 on a default Windows install, where U+2205 has no mapping. A diff that added
  or removed a symbol therefore died mid-report with an unhandled `UnicodeEncodeError`, and
  redirected output was undecodable even when the run survived. The output encoding is the
  CLI's contract, so it now sets it rather than inheriting it.
- **Feature:** add a standalone command line, `semantic-diff-weaver` and
  `python -m semantic_diff_weaver`, with `--repo`, `--base`, `--head`, `--include`, `--exclude`,
  `--risk-profile`, `--coverage`, `--format`, `--allow-root`, `--fail-on`, `--model`, and
  `--no-llm`. Exit codes are `0` success, `1` analysis error, `2` argument error, and `3` success
  above the `--fail-on` risk threshold.
- **Security:** the CLI populates `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` from `--repo` and
  `--allow-root` when it is unset, because on a command line a person types the path and that is
  the authorization. An operator-set value is never widened: `--allow-root` is refused and a
  `--repo` outside the bound fails as before. See `docs/security.md`.
- **Feature:** add a GitHub Action that posts the review brief as one pull-request comment,
  upserted by hidden marker so re-runs edit rather than append, and truncated at a section
  boundary with an explicit notice above GitHub's 65,536-character cap. No SARIF and no check
  annotations, by decision. See `docs/github-action.md`.
- **Feature:** add an optional Anthropic provider (`pip install 'semantic-diff-weaver[anthropic]'`)
  so the CLI keeps the inference layer. A missing package, missing key, provider error, timeout,
  or schema failure all degrade to deterministic findings; credentials are never a hard failure
  and are never logged, echoed in an error, or written to output.
- **Refactor:** name the structured-inference contract as an explicit `LlmClient` protocol.
  `llm: Any` was threaded from the Hermes handler through the service into the interpreter, where
  exactly one method is ever called. Hermes' `PluginLlm` satisfies it unchanged.
- Add a new stable error code, `coverage_unreadable`, and a new optional tool argument,
  `coverage_report`. All existing codes, taxonomy values, and evidence IDs are unchanged.
- Widen the CI interpreter matrix with Python 3.12 and 3.13 on Linux. 3.12 is the local
  development and `hermes-compatibility` interpreter and was previously never exercised by the
  main test job.
- Hold `cli.py` and `coverage_map.py` to the 90% critical-module branch bar; both are at 100%.

### Review fixes folded in before the tag

These correct defects in the work above. They were found in review after it landed on `main` and
before any of it was tagged, so no consumer ever saw the behavior they change. `SCHEMA_VERSION`
stays `"1.1"`; the only output difference is a new `model_input_symbol_limit` omission reason that
was previously miscounted under `llm_batch_limit`.

- **Fix:** stop reporting valid Python as unparseable. `extract_symbols` parsed with
  `type_comments=True`, which accepts a strictly *narrower* grammar than the default — a stray
  module-level `# type:` comment is a `SyntaxError` under the flag and valid Python without it.
  Such a file was reported as `parse_incomplete`, emitting a fabricated `unknown_semantic_change`
  finding at 0.68 baseline confidence about source Python itself accepts. Type comments only
  enrich the rendered signature, so the flag now degrades to a plain parse instead of deciding
  parseability. `test_mapper` never read a type comment at all and no longer asks for them.
- **Fix:** send a request shape the model accepts on always-on-thinking families. The Anthropic
  adapter sent `thinking: {"type": "disabled"}` unconditionally, which those models reject with
  HTTP 400 — so *every* call failed, was mapped to `ProviderUnavailable`, and silently collapsed
  the analysis into deterministic fallback with no sign the request shape was at fault. The
  parameter is now omitted for them and kept everywhere it is honored.
- **Fix:** `__version__` said `0.1.1` while `pyproject.toml` and `plugin.yaml` said `0.2.0`. The
  three are now pinned to each other by a test.
- **Fix:** a module that still carries a precise delta keeps its changed-symbol count.
  `_drop_redundant_module_deltas` filtered the key set by *path*, so a file with any detailed
  delta lost its `<module>` key even when only the three generic lifecycle kinds were dropped and
  a module-scope condition change survived — under-counting `summary.changed_symbols`.
- **Fix:** report omitted LLM batches and oversized symbols as the different units they are.
  The two were summed into one counter published under `llm_batch_limit`, so a symbol count was
  reported under a reason named for batches. Oversized symbols now get their own
  `model_input_symbol_limit` reason and their own warning.
- **Performance:** coverage-report path resolution is memoized and its candidate paths are split
  once per report rather than on every lookup. `status_for` and `counts_for` resolve
  independently, so every finding paid two full `O(report files)` scans through `PurePosixPath`
  construction; a 2,000-file report went from ~4ms per lookup to effectively free after the first.
- **Robustness:** an evidence-free candidate no longer raises `IndexError` while being packed for
  a model call, a high-risk behavior with no linked obligation degrades instead of raising
  `StopIteration` through the tool boundary, and a present-but-empty scenario tuple now fails the
  taxonomy import that already checks for missing ones.
- **Security (hardening):** `scripts/pr_comment.py` constrains `--repository` and
  `--pull-request` before interpolating them into a `gh api` resource path. The `gh` boundary was
  already argument-list-only, so this was never shell injection, but an unvalidated component
  containing `/` or `..` could retarget the request at a different endpoint.
- **Fix (CLI):** a set-but-empty `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` now names the variable
  instead of failing with "no authorized workspace root is configured", which pointed at the
  invocation rather than the cause. The operator's bound is still never widened.

## 0.1.1 - 2026-07-25

- Rename the project from `hermes-semantic-diff-weaver` to `semantic-diff-weaver`. The distribution,
  the `semantic_diff_weaver` package, and the plugin entry-point name all drop the `hermes-` prefix.
  Existing installations must uninstall the old distribution and re-enable the plugin under its new
  name.
- **Breaking:** rename the `HERMES_SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS` environment variable to
  `SEMANTIC_DIFF_WEAVER_ALLOWED_ROOTS`. The old name is no longer read; hosts that set it lose the
  extra authorized roots and fall back to the process working directory.
- **Fix:** classify module-scope and unparsed condition changes by their changed expressions
  instead of their symbol name. The synthetic names `<module>` and `<unparsed>` contain angle
  brackets, which the comparison-operator probe read as `<` and `>`, so every such condition was
  forced to `boundary_change` or `retry_timeout_change` and could never reach the authorization,
  validation, or retry-guard rules. A module-scope authorization guard now scores at impact 92
  rather than 64, with the matching obligation scenarios and candidate-test terminology.
- **Fix:** report PEP 695 type parameters as part of a callable or class signature. Changing
  `def f[T]` to `def f[T, U]`, or adding a bound such as `[T: int]`, previously fingerprinted
  identically, was labelled `structural_refactor`, and was then dropped entirely under the default
  `emit_low_risk_refactors: false`. Such changes are now `signature_change`.
- **Fix:** raise a `configuration_error` for a scalar `language:` section. `language: python`
  previously raised `AttributeError` and surfaced as an opaque `internal_error` with no
  remediation.
- **Fix:** own Git child processes with a context manager so their pipes close deterministically.
  Every Git invocation previously leaked a `ResourceWarning` per stream until refcounting
  collected the `Popen`.
- **Fix:** skip malformed `--numstat` counts and truncated rename records instead of raising bare
  `ValueError`/`IndexError` past the error contract, and tolerate an empty path in
  `exclusion_reason`.
- Bound the AST analysis deadline across matching and comparison, not only parsing, and compare
  against it inclusively. `time.monotonic()` is only as fine as the platform clock — about 15.6ms
  on Windows before Python 3.13 — so a strict comparison let an already-spent budget read as live
  there, and a zero timeout did no bounding at all. Files reached after the deadline are now
  reported as resource-limited rather than analyzed unbounded.
- Resolve candidate-test signals into memoized position sets and score only a candidate's
  structural hits instead of the whole index; dotted imports are matched through a leaf index.
  Output is unchanged (verified against the previous algorithm over randomized inputs) and the
  mapping stage is ~2.5x faster at the documented caps.
- Load configuration YAML through a `SafeLoader` subclass that enforces the node, depth, and alias
  budgets while composing, replacing a separate counting pass over every file.
- Move the taxonomy completeness guard ahead of the registry it protects, so an incomplete
  taxonomy fails with its named error rather than a bare `KeyError`.
- Enable the `S` (flake8-bandit) lint rules, and hold `ast_diff/` to the 90% critical-module
  branch-coverage bar.
- Read per-file hunks with one bounded Git command per path chunk instead of one process per
  changed file, keeping the previous single-path semantics via `--no-renames` and falling back to
  the per-file reader for any path Git does not report. Analysis output is unchanged.
- Remove redundant work from candidate-test mapping, candidate deduplication, and model batch
  packing, and memoize the pure path-glob and redaction helpers.
- Fix the omitted-obligation count when the global cap collapses overflowing high-risk behaviors
  into one grouped review obligation. The synthetic obligation replaces a generated one, so the
  previous count under-reported the omission by one. Canonical scope and the Markdown scope line
  now report the corrected number; all other output is unchanged.
- Make `SemanticCandidate` immutable and give it explicit `path`/`symbol` fields instead of deriving
  them from `evidence[0]`. Merging re-sorts evidence, so a candidate could previously change the
  identity that deduplication and batching had already keyed on.
- Decouple `ast_diff/` from `git_diff/` behind the new `source.py` `SourceRevisionPair` contract, and
  pass AST safety budgets as an explicit `AstBudget` instead of resolving them through a cached
  self-import of the package. `git_diff/` likewise calls its process runner directly.
- Merge the three per-`BehaviorCategory` tables in `scoring`, `obligations`, and `test_mapper` into
  one `taxonomy.py` registry whose completeness is checked at import and pinned by a contract test.
- Narrow `score_risk`, `generate_obligations`, and the candidate classifiers to the configuration
  they actually read, and trim both package `__init__` exports to the pipeline-facing surface,
  removing nine backward-compatible aliases that existed only for tests.
- Bring the documentation current with the above and correct the evaluation record. The reviewed
  17-case corpus measures 88.24% material precision (15 of 17 predicted categories), not the 100%
  the 2026-07-19 note claimed; that figure never held for this corpus, and the two extra
  `ordering_change` findings are present in the reviewed goldens from the corpus's first commit.

## 0.1.0 - 2026-07-18

- Add the read-only `analyze_semantic_diff` Hermes tool.
- Add bounded committed Git collection, Python AST structural comparison, deterministic behavior
  rules, structured Hermes-hosted interpretation, static candidate-test mapping, test obligations,
  risk/confidence scoring, and JSON/Markdown transports.
- Add safe configuration, path containment, secret redaction, deterministic fallback, packaging,
  CI, and automated evaluation support.
- Complete conservative rename matching, parse-incomplete unknown findings, critical-path resource
  prioritization, bounded README/model context, schema retry/reconciliation limits, and explicit scope
  truncation reporting.
- Expand the corpus, enforce overall and critical-module coverage policy, add a full-pipeline
  performance fixture, and add clean-wheel plus real Hermes 0.14.0/0.18.2 discovery gates.
- Complete return-annotation signature detection, method/module inventory, overload preservation,
  cross-file symbol moves, semantic obligation merging, shared-call LLM batching, and aggregate
  candidate-test index bounds; expand the reviewed corpus to 17 cases.
- Harden secret egress, model-data framing, terminal/control rendering, repository authorization,
  Git replacement-object handling, inherited Git environment isolation, configuration complexity,
  and adversarial AST resource limits.
- License the project under MIT.
