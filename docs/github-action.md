# GitHub Action

The action is a thin wrapper around the standalone CLI. It contains no analysis logic: it sets
up Python, installs this package, runs `semantic-diff-weaver --format both`, writes the resulting
brief to the job summary, and upserts it as a single pull-request comment.

It is a **composite** action rather than a Docker one — nothing to publish to a registry, a
faster cold start, and the dependency surface stays readable in `action.yml` instead of inside
an image.

## Complete workflow

```yaml
name: pr-review

on:
  pull_request:

permissions:
  contents: read
  pull-requests: write

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0        # required — see below
      - uses: sergiparpal/semantic-diff-weaver@v0.35.1
        with:
          include: |
            src/**/*.py
          fail-on: none
```

`permissions` is the complete set the action needs: `contents: read` to check out, and
`pull-requests: write` to post the comment. Grant nothing more. If `comment: false`, drop
`pull-requests: write` as well.

Every example on this page pins third-party actions to a full commit SHA with a version
comment, as `.github/workflows/ci.yml` and `.github/workflows/pr-review.yml` in this repository
do. A moving tag such as `@v7` is a mutable reference: whoever controls it can change what runs
inside a job that holds `pull-requests: write`. Copy the examples as written, and update the
SHAs deliberately.

That reasoning does not stop applying because the action is this one, so **no moving major tag is
published**. There is no `@v0` to float on: the examples name the immutable release tag
`@v0.35.1`, and a full commit SHA is equally accepted if you want exactly the guarantee you are
asking of `actions/checkout`. Upgrades are a deliberate edit, and `CHANGELOG.md` says what each
one changes.

## `fetch-depth: 0` is required

The analyzer reads committed Git objects and **never fetches** — no network, no ref lookup.
`actions/checkout` defaults to a shallow clone that does not contain the pull request's base
commit, so without `fetch-depth: 0` the base revision simply is not on disk.

The action checks for this before analyzing and fails with an explicit message naming the
missing revision, rather than silently analyzing the wrong range. The full fetch also brings the
base branch itself, from which the action finds where the pull request branched off.

## The base is where the pull request branched off

The analyzer compares the base and head trees as they are. The event's
`github.event.pull_request.base.sha` is the base branch as it stood when the pull request was
opened, not where the head branched off: compared from it, commits the base branch gained before
the pull request opened read as reverted by it, and once the head merges the base branch, the
commits it brings in read as the pull request's own.

So unless `base-ref` is set, the action reviews from `git merge-base` of the base branch as
checked out, `refs/remotes/origin/<base>`, and the head. If that ref is missing, as with a
checkout that fetches only some branches, the event's base commit stands in for it: that still
covers a base that moved on, but not one merged into the head. A `base-ref` you set is compared
as given.

## Inputs

| Input | Default | Meaning |
| --- | --- | --- |
| `base-ref` | *(where the pull request branched off)* | base revision, compared as given |
| `head-ref` | `${{ github.event.pull_request.head.sha }}` | head revision |
| `include` | *(empty)* | newline-separated include globs |
| `exclude` | *(empty)* | newline-separated exclude globs |
| `coverage-report` | *(empty)* | coverage.py JSON or lcov `.info` path |
| `coverage-data` | *(empty)* | the same run's `.coverage` data file, recorded with per-test contexts; needs `coverage-report` |
| `risk-profile` | *(empty)* | additional bounded YAML configuration file |
| `baseline` | `previous` | compare with `previous`, the analysis this action recorded in its last comment; `none`; or a path in the checkout to an earlier analysis's JSON |
| `fail-on` | `none` | fail the step at this overall risk level |
| `comment` | `true` | post or update the pull-request comment |
| `python-version` | `3.12` | interpreter used to run the analyzer |

Outputs: `analysis` (path to the JSON envelope under `RUNNER_TEMP`), `overall-risk`, and, from
0.5.0, `verdict`: `pass`, `warn`, or `review_required`, as `docs/configuration.md` describes. From
0.15.0, `run-all-tests` and `selected-tests` say which tests to run, as [the next
section](#running-only-the-tests-a-change-can-affect) shows.

Set `base-ref` explicitly on any event that is not `pull_request` — there is no pull request to
branch off, and the action fails with a message saying so rather than guessing a range.

## Running only the tests a change can affect

`run-all-tests` is `false` when `selected-tests` names every test file the pull request can affect,
space-separated, and empty when none can be. It is `true` when the whole suite has to run, and
empty when no analysis was written, which means the same. A later step of the same job runs them,
with `id: weaver` on the step that uses the action, reading both outputs through the environment
rather than interpolating them into the script:

```yaml
      - name: Run the tests the pull request can affect
        env:
          RUN_ALL_TESTS: ${{ steps.weaver.outputs.run-all-tests }}
          SELECTED_TESTS: ${{ steps.weaver.outputs.selected-tests }}
        run: |
          if [ "${RUN_ALL_TESTS}" != false ]; then
            python -m pytest
          elif [ -n "${SELECTED_TESTS}" ]; then
            python -m pytest ${SELECTED_TESTS}
          fi
```

A selected path is only ever letters, digits, and `_./-`, and never starts with `-`, so the unquoted
list splits into paths and nothing else; a test file named otherwise makes the whole suite run.
Which test files a change can affect, and when the whole suite runs instead, is in
`docs/configuration.md`. Run the whole suite on the default branch as well: no static reading sees
a test that reaches the code through an installed command.

## Passing a coverage report from a prior job

The tool consumes a coverage report and never produces one. Produce it in the job that runs
your tests, upload it, and hand the path to the action:

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - run: pip install -e . pytest pytest-cov
      - run: pytest --cov --cov-report=json:coverage.json
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: coverage
          path: coverage.json

  review:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2
        with:
          name: coverage
      - uses: sergiparpal/semantic-diff-weaver@v0.35.1
        with:
          coverage-report: coverage.json
```

A changed file absent from the report is reported as **unknown, never uncovered**, so a
report generated in a different working directory shows up as a warning rather than as a fake
coverage gap. See [configuration](configuration.md#coverage-grounding).

To name the tests that ran each changed line as candidates, record the run with per-test contexts,
`pytest --cov --cov-context=test --cov-report=json:coverage.json`, with `COVERAGE_CORE: ctrace` in
the step's `env`, which Python 3.14 and later need. Upload the `.coverage` data file beside the
report — `upload-artifact` leaves hidden files out unless given `include-hidden-files: true` — and
pass it as `coverage-data: .coverage`. See [which tests ran a
change](configuration.md#which-tests-ran-a-change).

## Comment behavior

The comment carries a hidden marker as its first line:

```text
<!-- semantic-diff-weaver:v1 -->
```

`scripts/pr_comment.py` lists the pull request's comments, finds the first one starting with that
marker written by `github-actions[bot]`, the identity `github.token` comments as, and `PATCH`es
it if present or `POST`s a new one if not. **Re-runs edit; they never append.** The author is
matched as well as the marker because anyone can post a comment starting with it: one posted
before the action's own was edited in its place, which GitHub refuses.

### What changed since the last push

The comment ends with a second hidden line, a digest of its analysis — each finding's category,
path, symbol, risk, and a fingerprint of its evidence, compressed and base64-encoded:

```text
<!-- semantic-diff-weaver-baseline:v1 eJy… -->
```

With the default `baseline: previous`, the next run reads that line back from the action's own
comment before it analyzes, and the brief then counts the findings that are new, updated,
unchanged, or resolved since, and marks the new and updated ones. The digest holds no evidence
text and says no more than the brief beside it. It is read only from the comment the action
wrote, inflated no further than 2 MB, and validated by the analyzer like any baseline, so a
crafted comment can neither change what the brief claims nor write into it. A digest that cannot
be compared — an edited comment, or one from an incompatible release — is reported in the log and
left out, and the analysis runs as it would on a first push. One whose findings would not fit
beside the brief, about 20,000 encoded characters, is not recorded. The digest is written to the
checkout's own `.git` directory, which the analyzer already reads and no later step sees as part
of the working tree. `baseline: none` turns all of this off.

GitHub caps a comment at 65,536 characters. A longer brief is truncated at a section boundary
— never mid-sentence — and gains an explicit notice reporting how many lines and findings were
dropped, pointing the reader at the workflow log for the complete output.

`gh` is invoked with argument lists and `shell=False`, and the comment body is passed through a
file rather than the command line, so untrusted repository content never reaches a shell.

The repository and pull-request number are interpolated into the `gh api` resource path, so both
are constrained to their documented shapes first: `owner/repo` against
`^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$`, and the pull request to digits. The argument-list boundary
already ruled out shell injection; this stops a value containing `/` or `..` from retargeting the
request at a different endpoint.

## Job summary

Every run also writes the brief to its job summary, the page of the workflow run itself, before
it comments. A run that cannot comment still shows it there: a push, which has no pull request,
with `base-ref` set, and a fork's pull request, whose token is read-only. GitHub keeps 1 MiB of
summary a step, so a longer brief is cut at a section boundary, as the comment is, with a notice
of what was dropped. The summary is a convenience: one that cannot be written is a warning in the
log, never a failed step.

## Fork pull requests

By default, a workflow triggered by `pull_request` from a fork receives a **read-only**
`GITHUB_TOKEN`, regardless of the `permissions` block. The analysis still runs and the job
summary still shows the brief, but the comment step cannot post and the job fails at that
step.

This is a deliberate GitHub protection, and this action does not work around it — the usual
workaround (`pull_request_target`) runs workflow code with a writable token against the fork's
content, which is exactly the exposure this tool exists to avoid. Options, in order of
preference:

1. **Set `comment: false` for fork pull requests** and read the brief in the workflow log:
   ```yaml
   with:
     comment: ${{ github.event.pull_request.head.repo.fork == false }}
   ```
2. **Use `fail-on`** to gate the merge on risk without needing to comment at all.
3. Accept that fork pull requests get log output only.

## The action runs without a model

Every analysis the action posts comes from the deterministic structural rules. The action declares
no credential or model input and installs the package without the `anthropic` extra, so an
`ANTHROPIC_API_KEY` in the job's environment changes nothing: provider resolution stops at the
missing package, and the run continues deterministically, which is not a failure and emits no
warning. The envelope the `analysis` output names says so in `deterministic_mode`, and a brief
whose findings no model interpreted says so in its limitations.

Inference can be added later — a `model` input, the extra in the install step, and the key arriving
from a repository secret, which a fork's pull request never receives. `docs/decisions.md` records
why it is not there yet. Until then, a workflow that wants the inference layer installs
`semantic-diff-weaver[anthropic]` and runs the CLI itself; it gets no comment, because
`scripts/pr_comment.py`, which upserts the brief and reads the previous analysis's digest, is not
in the wheel.

## What the action deliberately does not emit

**No SARIF and no check annotations.** See `docs/decisions.md` — SARIF's rule/level/location
model flattens the risk-versus-confidence separation this tool exists to maintain, and the
Markdown brief already carries obligations, review questions, and stated limitations.
