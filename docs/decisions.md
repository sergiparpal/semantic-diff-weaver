# Decisions and compatibility record

## MVP fixed decisions

- Configuration is optional and conservative defaults provide first-run output.
- Evidence is batched by module under per-call bounds and an eight-call total ceiling.
- Low-confidence material risk is presented as a review question; below-threshold findings become
  visible omissions/limitations.
- Exact names, Git rename metadata, signatures, normalized fingerprints, and conservative similarity
  support symbol matching without forced ambiguous matches.
- Deterministic fallback is enabled by default.
- Stable behavior fingerprints plus low materiality classify refactors; otherwise the strongest
  supported category or `unknown_semantic_change` is used.
- The handler always returns JSON text, including Markdown-only mode.
- The user's active Hermes provider/model/profile is used without routing overrides.
- The plugin registers standalone tools — one in the MVP, and `generate_test_skeletons` beside it
  since 2026-11-01 — and no hooks, commands, skills, or overrides.

## Compatibility snapshot (2026-07-18)

- Local test runtime: CPython 3.12.3 on Linux.
- Local Git: 2.43.0.
- Hermes Agent 0.14.0 was installed in an isolated environment and passed pip-entry-point and
  temporary-home directory discovery, registration, and exact-tool smoke tests.
- Hermes Agent 0.13.0 was tested as the only earlier published release and failed the required
  contract because `PluginContext.register_tool` lacks the `override` parameter. PyPI's release index
  begins at 0.13.0, so 0.14.0 is the lowest verified compatible release.
- The current Hermes Agent 0.18.2 release was also installed and passed the same discovery and
  registration checks. It requires Python `>=3.11,<3.14`; this project remains Python `>=3.11` and
  does not force-install or pin the host runtime.
- `PluginContext.register_tool` accepts `name`, `toolset`, `schema`, `handler`, optional checks/env,
  async/description/emoji fields, and `override=False`.
- `PluginLlm.complete_structured` accepts `instructions`, typed `input`, `json_schema`, `schema_name`,
  request shaping (`temperature`, `max_tokens`, `timeout`, `purpose`), and gated routing overrides.
  This plugin supplies no provider, model, agent, or profile override.
- Directory and pip entry-point discovery remain opt-in; project plugins require
  `HERMES_ENABLE_PROJECT_PLUGINS`.

The CI compatibility matrix installs Hermes 0.14.0 and 0.18.2 with the built plugin wheel, then
repeats both real discovery paths for each version. The regular fake-context suite continues to
validate registration without requiring Hermes or a live model.

## Compatibility snapshot (2026-10-31)

- Hermes Agent 0.19.0, the current release since 2026-07-20, passes the same pip-entry-point and
  temporary-home directory discovery and registration checks in an isolated environment.
- Nothing the plugin uses changed from 0.18.2: `agent/plugin_llm.py` is byte-identical,
  `hermes_cli/plugins.py` differs only in comments on the approval hooks, and
  `PluginContext.register_tool` and `PluginLlm.complete_structured` have the same signatures in
  0.14.0, 0.18.2, and 0.19.0.
- The CI compatibility matrix now installs 0.14.0 and 0.19.0, the lowest verified release and
  the current one; 0.18.2 leaves it.
- The check of `complete_structured` used a list kept by hand that required `json_mode`, which
  the plugin never passes, and left out `temperature` and `purpose`, which every call passes. A
  Hermes release dropping either would have sent every model call to deterministic fallback
  behind a generic warning, with CI green. `scripts/verify_hermes.py` and the real-runtime test
  now require exactly the parameters `LlmClient` declares, which
  `tests/contract/test_llm_client_protocol.py` pins to the single call site. All three releases
  accept them.

## Compatibility snapshot (2026-11-06)

- PyPI's `hermes-agent` stops at 0.19.0 (2026-07-20). Later releases exist only as Git tags of
  NousResearch/hermes-agent, v0.22.7 (2026-11-03) and v0.23.0 (2026-11-05) among them, and Hermes's
  own installer installs from those. The CI matrix had kept testing 0.19.0 as the current release.
- These releases declare their dependencies only for Python 3.14 and resolve them only through
  their `uv.lock`. `pillow==13.0.0` conflicts with the `pillow==12.3.0` that `browser-harness==0.1.13`
  pins, and only the lock's override settles it, so pip cannot install them. They also report
  `0.0.0` as their distribution version, and name themselves from an install stamp or their checkout
  instead.
- 0.22.7 and 0.23.0 still accept every parameter the plugin passes to `PluginContext.register_tool`
  and `PluginLlm.complete_structured`, which gains an optional `task`; `agent/plugin_llm.py` is
  identical in the two. Entry-point and directory discovery pass, and so does the real-runtime test.
- `hermes plugins install` changed. It scans every file of the clone (`tools/plugin_guard.py`,
  `plugin-guard-v12`), then reads the plugin's Python dependencies from `pyproject.toml` and, with
  the user's consent, installs them into an environment of its own. Hermes's base environment has
  Pydantic but no PyYAML, so that step is what makes a clone install load. Once installed, the plugin
  loads there with both tools, and analyzes with Pydantic 2.14.1 and PyYAML 6.0.3. 0.19.0 does
  neither.
- The scan's verdict for this plugin is `caution`: 115 findings, of which one is high. It is a
  fixture of `tests/security/test_hidden_changes.py`, high even after the one-severity reduction for
  lying in a test tree. A `caution` verdict on a plugin outside the Hermes catalog needs the user's
  `y` in a terminal, or `--force` without one, and `--force` never accepts `dangerous`. A
  `.skillignore` does not reach a plugin scan: tried, it changes nothing.
- The fixtures keep their hostile strings. Hermes reduces findings in test trees precisely so that
  plugins like this one stay installable without their authors obfuscating their own tests
  (hermes-agent #89610). Rewriting them would weaken the adversarial regressions this repository
  requires, and would hold only until the scanner's next pattern. Instead the README says what the
  scan reports and how to accept it, and the new `hermes-current` job installs the plugin on the
  current release the way a user does, with `scripts/verify_hermes_install.py`. The job fails on a
  `dangerous` verdict, on a high or critical finding outside `tests/`, and on a plugin that does not
  load with both tools. A listing in the Hermes catalog would let installs at its reviewed pin accept
  `caution` without a prompt, at the cost of a reviewed pull request to NousResearch/hermes-agent
  for every release; it is left for later.
- `hermes-compatibility` keeps 0.14.0 from PyPI, the lowest supported release, and drops 0.19.0.
  `hermes-current` covers the current release, v0.23.0, pinned to commit
  `2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19` and built with uv 0.13.5, the version its installer
  pins.

## Compatibility snapshot (2026-11-10)

- Hermes v0.23.1 came out on 2026-11-10, 2,604 commits after v0.23.0, a day after the weekly
  `hermes-release` check had last run. `hermes-current` moves to it before release 0.20.0: tag
  `v0.23.1`, commit `3b421578588243f920886e6fe79a6faa87ea026e`, and uv 0.13.5, which its installer
  still pins.
- `PluginContext.register_tool` and `PluginLlm.complete_structured` have the signatures they had.
  `PluginContext` moved to `hermes_cli/plugins_context.py`, and `hermes_cli/plugins.py` still
  exports it. `agent/plugin_llm.py` changes only how it reads a structured reply: when the first
  fenced block does not parse or fit the schema, it tries the whole reply. A reply whose block
  parsed and fit gets the same result as before.
- The install-time scanner is still `plugin-guard-v12`. Rehearsed locally the way the job runs, the
  install's verdict is `caution`: 0 critical findings, 1 high in
  `tests/security/test_hidden_changes.py`, 132 medium, and 10 low. The plugin loads in Hermes's
  dependency environment with both tools and analyzes a change with Pydantic 2.14.1 and PyYAML
  6.0.3, and entry-point and directory discovery pass.

## Compatibility snapshot (2026-11-17)

- Hermes v0.23.2 came out on 2026-11-16, 8,154 commits after v0.23.1 by GitHub's comparison, before
  the weekly `hermes-release` check ran again. `hermes-current` moves to it before release 0.25.1:
  tag `v0.23.2`, commit `ae2a81ccc00e9b7c06301523e5bb09608397149c`, and uv 0.13.5, which its
  installer still pins.
- `PluginContext.register_tool` and `PluginLlm.complete_structured` have the signatures they had,
  and `agent/plugin_llm.py` is unchanged. `PluginContext` gains a mixin for idle tasks and a
  `redact_text` method, neither of which the plugin calls.
- The install-time scanner moves from `plugin-guard-v12` to `plugin-guard-v15`. Rehearsed locally
  the way the job runs, the install's verdict is still `caution`: 0 critical findings, 1 high in
  `tests/security/test_hidden_changes.py`, 140 medium, and 10 low. The plugin loads in Hermes's
  dependency environment with both tools and analyzes a change with Pydantic 2.14.1 and PyYAML
  6.0.3, and entry-point and directory discovery pass.

## Compatibility snapshot (2026-11-25)

- Hermes v0.23.3 came out on 2026-11-20, and the weekly `hermes-release` check opened an issue for
  it on 2026-11-23. v0.23.4 followed on 2026-11-24, 2,818 commits after v0.23.2 by GitHub's
  comparison, before CI had moved, so `hermes-current` moves straight to it: tag `v0.23.4`, commit
  `8fc0374447313e276f6b9a2764bfc750190c966a`, and uv 0.13.5, which its installer still pins.
  v0.23.3 is not tested.
- `PluginContext.register_tool` and `PluginLlm.complete_structured` have the signatures they had,
  and `agent/plugin_llm.py` is unchanged. `PluginContext` gains `turn_client` and
  `session_viewers`, the plugin manager gains an `owner_home`, and the hooks `on_session_prompt`
  and `on_session_prompt_settled` are new; the plugin uses none of them.
- The install-time scanner moved in v0.23.3 from `tools/plugin_guard.py` to
  `hermes_cli/plugins_install_scan.py`. It is still `plugin-guard-v15`, and only one import and its
  comments changed. `tools.plugin_guard` stays as a module that forwards to the new one, and
  Hermes's compatibility layer never drops a moved module's old name. So
  `scripts/verify_hermes_install.py` still imports `scan_plugin` from there, the one name that
  works on every release it verifies.
- Rehearsed locally the way the job runs, the install's verdict is still `caution`: 0 critical
  findings, 1 high in `tests/security/test_hidden_changes.py`, 140 medium, and 10 low. The plugin
  loads in Hermes's dependency environment with both tools and analyzes a change with Pydantic
  2.14.1 and PyYAML 6.0.3, and entry-point and directory discovery pass.

## Compatibility snapshot (2026-12-28)

- Hermes v1.1.0 came out on 2026-12-23, v1.1.1 a day later, and v1.1.2 on 2026-12-28, 3,601 commits
  after v1.0.8 by GitHub's comparison. `hermes-current` moves from v1.0.8 to v1.1.2 and skips the
  two between: tag `v1.1.2`, commit `d8778557d325ba4ad5c7da02ec9717c7e7b72e66`, and uv 0.13.5, which
  its installer still pins.
- **`register(ctx)`, by which this plugin registers, is deprecated for new Python plugins since
  v1.1.0**, whose beta SDK, `hermes_sdk`, replaces it. Existing plugins keep loading and no removal
  is scheduled: Hermes's policy asks for a full calendar month of notice and two later minor
  releases first. Meanwhile, Hermes writes one informational line to its log for a plugin that a
  user installed and that uses it. The plugin stays on `register(ctx)`, since the SDK exists only in
  Hermes 1.1 and later, and the plugin supports Hermes from 0.14.0 on.
- Compared file by file between v1.0.8 and v1.1.2:
  - Identical: the module `tools.plugin_guard` that forwards to the scanner; the scanner, still
    `plugin-guard-v17`, its pattern set, and its step-down of a finding in a test tree; the
    admission module; and the publication of a plugin selection. The signatures of
    `register_skill`, `complete_structured`, `PluginManager.discover_and_load`, `list_plugins`, and
    `get_version_info` are as before, and Hermes still requires Python 3.11 to 3.14.
  - `register_tool` takes two new optional arguments, `strict_args` and `validate_args`, which the
    plugin does not pass.
  - `register_skill` reads a skill file's own frontmatter when it is given none, and takes the
    description from it when that is empty. This plugin's skill file has no frontmatter, and the
    plugin passes the description.
  - `agent/plugin_llm.py` gives a plain completion the model's reasoning when its text is empty. A
    structured call, the only kind the plugin makes, still reports an empty reply as empty.
  - The loader imports a plugin's modules from their source, never from bytecode dated by its
    timestamp, so an update of the same size installed within the same second cannot run the old
    code.
  - Hermes's lock still resolves Pydantic 2.14.4 and PyYAML 6.0.4, and the tag's `pyproject.toml`
    still declares 1.0.6, which `scripts/verify_hermes.py` handles since v1.0.7.
- The job's steps ran locally first, in a sandbox that hid the home directory and passed on no
  variable of the shell's. The install enabled the plugin at the first try, and the scan gave
  `caution` with the counts v1.0.8 gives in CI for the same code: 1 high, in
  `tests/security/test_hidden_changes.py`, 175 medium, and 17 low. The plugin loaded with both tools
  and analyzed a change on Pydantic 2.14.4 and PyYAML 6.0.4, and entry-point and directory
  discovery passed. Both checks named the release "1.1.2 (source checkout d8778557d325)".

## Compatibility snapshot (2026-12-23)

- Hermes v1.0.8 came out on 2026-12-20, 2,089 commits after v1.0.7 by GitHub's comparison, and the
  weekly `hermes-release` workflow opened issue 258 for it the next day. `hermes-current` moves to
  it: tag `v1.0.8`, commit `a6a705983d77be85fa50121eb5f7768f4f6c321d`, and uv 0.13.5, which its
  installer still pins.
- Compared file by file between v1.0.7 and v1.0.8:
  - Identical: `agent/plugin_llm.py`; the module `tools.plugin_guard` that forwards to the scanner,
    and the scanner's step-down of a finding in a test tree; the admission module; the publication
    of a plugin selection; the plugin manager's module; the registration of skills; and
    `hermes_cli/version_info.py`. The signatures of `register_tool`, `register_skill`,
    `PluginManager.discover_and_load`, and `list_plugins` are as before, and Hermes still requires
    Python 3.11 to 3.14.
  - The install-time scanner is still `plugin-guard-v17`. Its pattern set is `skills-guard-v19`,
    whose one new rule lowers a finding in a skill, not a plugin, and its report now shows an
    unprintable character of a scanned path or match as its escape.
  - Hermes's lock now resolves Pydantic 2.14.4 and PyYAML 6.0.4, where v1.0.7's resolved 2.14.1
    and 6.0.3; both are inside the ranges this package admits.
  - `hermes plugins list` names a plugin whose manifest does not parse "invalid manifest", where it
    named it "enabled" when enabled, and its JSON is written from plain values. This plugin's
    manifest parses, so the listing the install check reads names it "enabled" as before.
  - The tag's `pyproject.toml` still declares 1.0.6, as v1.0.7's did. `scripts/verify_hermes.py`
    tells a build from a tag by its install from a directory since the snapshot below, so it
    names the release as Hermes names itself.
  - What else changed is off this plugin's path: `PluginContext` gains `media`, `inventory`, and
    `register_subagent_observer`, which the plugin does not use; a dependency environment that a
    kill interrupts is marked so that it is reclaimed sooner; a selection of plugins is kept in a
    cache between launches; and by default language servers are off and none is downloaded.
- The job's steps ran locally first, in a sandbox that hid the home directory and passed on no
  variable of the shell's. The install enabled the plugin at the first try, and the scan gave
  `caution` with the counts v1.0.7 gives in CI for the code this change started from: 1 high, in
  `tests/security/test_hidden_changes.py`, 175 medium, and 16 low. The plugin loaded with both tools
  and analyzed a change on Pydantic 2.14.4 and PyYAML 6.0.4, and entry-point and directory
  discovery passed. Both checks named the release "1.0.8 (source checkout a6a705983d77)", and the
  scanner found the same findings in this change as in its parent.

## Compatibility snapshot (2026-12-18)

- Hermes v1.0.6 came out on 2026-12-16, ten hours after v1.0.5, and v1.0.7 on 2026-12-18, 767
  commits after v1.0.5 by GitHub's comparison. Release 0.36.0's check found both, and the release
  went out tested on v1.0.5. `hermes-current` moves straight to v1.0.7: tag `v1.0.7`, commit
  `364f6582025d4c9c85690e1030924699f175b02d`, and uv 0.13.5, which its installer still pins. CI does
  not test v1.0.6.
- Compared file by file between v1.0.5 and v1.0.7:
  - Identical: `agent/plugin_llm.py`; the module `tools.plugin_guard` that forwards to the scanner;
    the scanner, still `plugin-guard-v17` with the pattern set `skills-guard-v18`, and its step-down
    of a finding in a test tree; the admission module; the record of the committed dependency
    environment; the publication of a plugin selection; the modules of `hermes plugins install`,
    `enable`, `update`, and `list --json`; the plugin manager's module; and the registration of
    skills. In `PluginContext` only the registration of a dashboard sign-in provider changed, so the
    signatures of `register_tool`, `register_skill`, `PluginManager.discover_and_load`, and
    `list_plugins` are as before. Hermes's lock still resolves Pydantic 2.14.1 and PyYAML 6.0.3, and
    Hermes still requires Python 3.11 to 3.14.
  - The tag's `pyproject.toml` declares Hermes's version as 1.0.6, where the tags before it declared
    the placeholder 0.0.0, so a Hermes built from v1.0.7 reports 1.0.6 as its distribution version.
    Hermes still names itself from its checkout: `hermes --version` prints v1.0.7. The checks told a
    build from a tag only by the placeholder, so run on the code this change started from, they
    labelled their result "Hermes 1.0.6". `scripts/verify_hermes.py` now also tells such a build by
    its install from a directory, which the installer records as `dir_info` in the distribution's
    `direct_url.json`, and names it as Hermes names itself: "1.0.7 (source checkout 364f6582025d)".
    A release installed from PyPI by name, as `hermes-compatibility` installs 0.14.0, has no such
    record and is still named by its metadata.
  - `hermes_cli/version_info.py` finds the release a checkout is on with `git describe` and an
    ancestry check before it walks every tag. In the job's clone of the tag it names 1.0.7.
  - What else changed is off this plugin's path: the host that runs a plugin in a process of its
    own when `plugins.isolation` asks for one, where by default plugins load in Hermes's process;
    the hosts the plugin catalog is fetched from; and a Nous Portal sign-in that a plugin may
    declare with `requires_auth`, which this plugin does not.
- The job's steps ran locally first, in a sandbox that hid the home directory and passed on no
  variable of the shell's. The install enabled the plugin at the first try, and the scan gave
  `caution` with the counts v1.0.5 gives in CI for the code this change started from: 1 high, in
  `tests/security/test_hidden_changes.py`, 170 medium, and 15 low. The plugin loaded with both tools
  and analyzed a change on Hermes's Pydantic and PyYAML, and entry-point and directory discovery
  passed. Both checks named the release "1.0.7 (source checkout 364f6582025d)", and the scanner
  found the same findings in this change as in its parent.

## Compatibility snapshot (2026-12-16)

- The weekly `hermes-release` workflow opened issue 222 for Hermes v1.0.4, of 2026-12-14, and
  v1.0.5 came out on 2026-12-16, while the move to v1.0.4 was being prepared. `hermes-current`
  moves straight to v1.0.5: tag `v1.0.5`, commit `e84079c39520fd83a678a41cbeaab2c01dc4c114`, 3,666
  commits after v1.0.2 by GitHub's comparison, and uv 0.13.5, which its installer still pins. CI
  tests neither v1.0.3 nor v1.0.4.
- Compared as text between v1.0.2 and v1.0.5:
  - Identical: `agent/plugin_llm.py`, the module `tools.plugin_guard` that forwards to the scanner,
    the scanner's step-down of a finding in a test tree, the admission module, the record of the
    committed dependency environment, and the module that prints `hermes plugins list --json`. The
    signatures of `PluginContext.register_tool` and `register_skill`,
    `PluginManager.discover_and_load`, and `list_plugins` are as before. Hermes's lock still
    resolves Pydantic 2.14.1 and PyYAML 6.0.3, and Hermes still requires Python 3.11 to 3.14.
  - The install-time scanner is now `plugin-guard-v17`, with the pattern set `skills-guard-v18`. It
    no longer takes advice against an account or setup step, such as registering, for an instruction
    to hide information, nor the closing bracket of a path placeholder in a Markdown list for a
    shell redirection.
  - When another process creates or changes `config.yaml` while an enable publishes its selection,
    v1.0.5 refuses with "plugin configuration changed while publishing; retry". The check's retry
    reads that message. It did not read the "appeared while publishing" of v1.0.2 and v1.0.4, the
    refusal the snapshot below records.
  - `PluginContext` gains `request_client` and Hermes a hook `pre_background_review`, neither of
    which the plugin uses. A plugin's version is now the text its manifest declares, so that `1.10`
    is not read as the number 1.1; this plugin's has two dots and reads as before.
  - `plugins.auto_apply`, off by default through v1.0.3, is on from v1.0.4: once a day the gateway
    updates the installed plugins whose source has moved. It accepts no `caution` verdict on the
    user's behalf, so it leaves this plugin as it is and tells the user, once for each new revision,
    to run `hermes plugins update semantic-diff-weaver` in a terminal, which shows the findings and
    asks.
- The job's steps ran locally first, on v1.0.4 and then on v1.0.5, in a sandbox that hid the home
  directory and passed on no variable of the shell's. Both times the install enabled the plugin at
  the first try, and the scan gave `caution` with the counts v1.0.2 gave in CI for the code this
  change started from: on v1.0.5, 1 high, in `tests/security/test_hidden_changes.py`, 148 medium,
  and 11 low. The plugin loaded with both tools and analyzed a change on Hermes's Pydantic and
  PyYAML, and entry-point and directory discovery passed.
- The gateway's check ran there too, with Hermes's defaults, on an install whose source then gained
  a commit. It found the commit, the scan stopped the update, the plugin stayed at its revision, and
  Hermes kept the notice for the user: "Plugin update for semantic-diff-weaver needs your review;
  nothing was changed." Without a terminal `hermes plugins update semantic-diff-weaver` is refused
  the same way, and with `--force` it updates the plugin, which stays enabled.

## Compatibility snapshot (2026-12-11)

- Hermes v1.0.2 came out on 2026-12-11, 1,602 commits after v1.0.0 by GitHub's comparison and
  seven hours after v1.0.1, and `scripts/check_hermes_release.py` found it the same morning.
  `hermes-current` moves straight to it: tag `v1.0.2`, commit
  `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, and uv 0.13.5, which its installer still pins.
  v1.0.1 is not tested.
- Compared as text between v1.0.0 and v1.0.2:
  - Identical: `agent/plugin_llm.py`, `hermes_cli/version_info.py`, the module
    `tools.plugin_guard` that forwards to the scanner, the install-time scanner itself, still
    `plugin-guard-v16`, with its step-down of a finding in a test tree, the pattern set, still
    `skills-guard-v17`, and the admission module that turns a refused publication into the
    refusal the enable prints. Hermes's lock still resolves Pydantic 2.14.1 and PyYAML 6.0.3, and
    Hermes still requires Python 3.11 to 3.14.
  - Changed beside what the plugin and the check use: the signatures of
    `PluginContext.register_tool` and `register_skill`, `PluginManager.discover_and_load`, and
    `list_plugins` are as before, and so are the rows `hermes plugins list --json` prints.
    `PluginContext` gains `active_clients`, and `PluginManager` an `on_plugins_reloaded`
    listener, neither of which the plugin uses. A list entry that is another plugin's exact key
    no longer names a plugin by its manifest name, and a command given a manifest name that two
    plugins declare refuses it instead of taking the first; this plugin's key is its name.
  - `hermes plugins install --enable` installs a plugin that is not a model provider as before:
    `--yes-deps` consents to its Python dependencies, the enable waits out the default-plugin
    pass that a fresh home starts in another process before it reads the selection, and it
    prints "Enable '…' refused: …" when the selection changed after that read, the refusal the
    check retries once.
  - A home without a `config.yaml` now gets one at its first plugin selection, stamped with the
    current configuration version, and only if it is still absent: when another process creates
    it first, Hermes refuses with "plugin configuration appeared while publishing; retry", which
    the check's retry does not read. The enable reads the selection only after the default-plugin
    pass, the other process that writes a fresh home's configuration.
- Hermes was not run locally first. The pull request's `hermes-current` run installs it, scans
  it, loads the plugin with both tools in the environment Hermes committed, and runs discovery.

## Compatibility snapshot (2026-12-10)

- Hermes v1.0.0 came out on 2026-12-08, 4,716 commits after v0.23.6 by GitHub's comparison, and
  release 0.35.1's pre-check found it on 2026-12-10. `hermes-current` moves to it: tag `v1.0.0`,
  commit `2e0157dd930767521e3f9ed1a7f61a7b59a0576d`, and uv 0.13.5, which its installer still pins.
- Compared as text between the two tags, what the plugin and the install check read is unchanged:
  - `agent/plugin_llm.py`, `hermes_cli/version_info.py`, the module `tools.plugin_guard` that
    forwards to the scanner, the listing `hermes plugins list --json` prints, and the record of the
    committed dependency environment are as before. So are the signatures of
    `PluginContext.register_tool` and `register_skill`, `PluginManager.discover_and_load`, and
    `list_plugins`. `PluginContext` gains `cron_agent_scheduling_allowed` and
    `webhook_delivery_platforms`, and Hermes a hook `on_tool_start`, none of which the plugin uses.
  - The install-time scanner, now `plugin-guard-v16`, lets a finding that the Hermes catalog's
    maintainers reviewed at a catalog entry's pin leave the verdict. That applies only to a catalog
    install at that pin: an install from a clone, as the check's and a user's of this repository
    are, keeps every finding's severity. A finding in a test tree is still lowered by one severity,
    and the pattern set, now `skills-guard-v17`, only stops a DNS lookup from matching on a line a
    backslash continues, which can clear a finding but never add one.
  - `hermes plugins install --enable` now first waits, for up to 120 seconds, for an unattended
    pass that installs the default plugins in another process, whose enables could land between
    the selection's read and its write: the race the check's retry of 2026-11-28 answers. The
    check keeps that retry.
- Hermes was not run locally first. The release pull request's `hermes-current` run installs it,
  scans it, loads the plugin with both tools in the environment Hermes committed, and runs
  discovery.

## Compatibility snapshot (2026-12-02)

- Hermes v0.23.6 came out on 2026-12-02, 2,545 commits after v0.23.5 by GitHub's comparison, and
  release 0.29.0's pre-check found it the same day. `hermes-current` moves to it: tag `v0.23.6`,
  commit `a6d60eda2aa6d0bf59189a79647ca8e35600a141`, and uv 0.13.5, which its installer still pins.
- Compared as text between the two tags, what the plugin and the install check read is unchanged:
  - `agent/plugin_llm.py` and the install-time scanner, still `plugin-guard-v15` in
    `hermes_cli/plugins_install_scan.py`, are identical. The module `tools.plugin_guard` that
    forwards to it only drops its own folder from the path when run as a script.
  - `PluginManager.discover_and_load`, `list_plugins`, and the skills it keeps are as before.
    `PluginContext.register_tool` gains an optional `default_platforms`, which the plugin does not
    pass.
  - `hermes plugins install --enable` still tries the enable once, so the check keeps its one
    retry of 2026-11-28. The record of the committed dependency environment is read as before.
- An optional dependency now makes a plugin an environment of its own only when one of its extras
  can add packages. This plugin still gets one, since its `pyproject.toml` declares a build system.
- Hermes was not run locally first. The release pull request's `hermes-current` run installs it,
  scans it, loads the plugin with both tools in the environment Hermes committed, and runs
  discovery.

## Compatibility snapshot (2026-11-29)

- Hermes v0.23.5 came out on 2026-11-28, 1,277 commits after v0.23.4 by GitHub's comparison, and
  release 0.28.0's pre-check found it before the weekly `hermes-release` check ran.
  `hermes-current` moves to it: tag `v0.23.5`, commit `a428f5344f777ccafe389c79d5b09384abef1437`,
  and uv 0.13.5, which its installer still pins.
- Compared as text between the two tags, what the plugin and the install check read is unchanged:
  - the signatures of `PluginContext.register_tool`, `PluginManager`, `get_version_info`, and
    `PluginLlm.complete_structured`, and `agent/plugin_llm.py` as a whole;
  - the install-time scanner, still `plugin-guard-v15` in `hermes_cli/plugins_install_scan.py`,
    and the module `tools.plugin_guard` that forwards to it;
  - the statuses `hermes plugins list --json` reports;
  - the record of the committed dependency environment, `packages.venv.environment` in an
    install's `facts.json`, which Hermes checks as before. It now selects none while a launcher
    names its state folder (`HERMES_INSTALL_STATE_DIR`), which the job does not.
- A publication refused because something it read changed is now an error of its own. The
  dashboard's install retries an enable that another writer raced up to three times, but `hermes
  plugins install --enable` still tries once and refuses with the same message, so the check
  keeps its one retry of 2026-11-28.
- A plugin whose requirements Hermes core already satisfies now gets no environment of its own.
  This one still gets one, since its `pyproject.toml` declares a build system and optional
  dependencies.
- Hermes was not run locally first. The release pull request's `hermes-current` run installs it,
  scans it, loads the plugin with both tools in the environment Hermes committed, and runs
  discovery.

## A weekly check for new Hermes releases (2026-11-06)

Until 2026-11-06, when v0.23.0 was current, CI tested 0.19.0 as the current release, because the
releases after it exist only as Git tags: PyPI and Dependabot never saw them. `hermes-current` now
pins one by its tag and commit, and the weekly `hermes-release` workflow runs
`scripts/check_hermes_release.py --open-issue`, which compares that tag with the latest release of
NousResearch/hermes-agent. Four choices are deliberate:

- **An issue, not a failed run.** `action-pins` fails its run because what it finds breaks this
  repository's own policy. A new Hermes release is work to do rather than a fault, so it opens an
  issue, titled after the release, and opens it once while that issue is open. The issue says what
  to move: the tag, the commit the tag points to when the issue was opened, and a link to the uv
  that the release's `scripts/install.sh` pins. A failed run means the check could not compare, or
  could not open the issue.
- **Releases, compared as numbers.** `releases/latest` passes over drafts and prereleases, tags
  compare as `vX.Y.Z` numbers, and a pin ahead of the latest release is no news.
- **Nothing from upstream but its tag.** The release's tag must read `vX.Y.Z`, and the commit and
  date must be well formed. The issue is built from those alone, so a release's name, notes, or
  links never reach this repository's issues. Only this workflow may write issues, and it may do
  nothing else.
- **The uv pin is linked, not read.** The installer's format is Hermes's own and can change, so the
  issue links the file at the new tag rather than parsing it.

## An install that leaves the plugin disabled (2026-11-08)

On 2026-11-08 `hermes-current` failed on #88, which changes benchmark labels and documentation, and
failed on `main` when reproduced locally. Its only message was a traceback from the load check: no
package metadata for PyYAML, under Hermes's own interpreter. The install had exited 0. When Hermes's
package manager builds a plugin's dependency environment, it resolves Hermes's whole lock again,
optional extras included, and GitHub answered 504 for the release wheel one of those extras
downloads, kittentts 0.8.1. Hermes then refused to enable the plugin, printed why, and left it
installed but disabled. With no dependency environment, the load check ran where PyYAML is missing,
and the reason Hermes printed never reached the log. The branch ruleset admits no bypass, so merging
waited about three hours for the download to recover.

`scripts/verify_hermes_install.py` now reads `hermes plugins list --json` right after the install,
the listing `after-install.md` tells a user to check. Unless it shows the plugin `enabled`, the check
fails with the end of the install's output, where Hermes says why. It reads each row's `status`,
which 0.22.7 and 0.23.0 print alike, rather than matching the wording of Hermes's refusal. Offline
tests cover the judgment. Run against v0.23.0 with an unreachable package index, the check reports
the plugin `not enabled` and prints the resolver's connection error. A failed upstream download
still fails the job, as it would fail a user's install; re-run the job once the download recovers.

## Several dependency environments after one install (2026-11-28)

On 2026-11-28 `hermes-current` failed three times in a row on #163, a change to the analysis. A
rerun then failed the same way on `main` at 25dcfde, the commit whose run had passed the job that
morning. Hermes v0.23.4 had installed the plugin with the same scan result as before.
- **In the first run** it refused the enable: "Plugin configuration changed since this selection
  was read; retry."
- **In the others** it enabled the plugin, but the fresh home held three generations of the
  dependency environment where it had held one, and the check required exactly one.

Neither this repository nor the pinned release had changed. The check printed none of Hermes's
output on that failure, so it could not say what had.

`scripts/verify_hermes_install.py` now does three things differently:
- **The committed generation.** It loads the plugin in the generation Hermes recorded as
  committed: `packages.venv.environment` in the install's `facts.json`, the record Hermes reads
  to choose the environment it starts with.
  - It refuses that record where Hermes would: another shape, a path outside the install's
    generations, or one without a `pyvenv.cfg`.
  - Without a record, the old rule holds: a fresh home holds at most one generation.
- **One retry.** When Hermes refuses the enable because something it read changed before it
  could publish, its message says to retry. The check then runs `hermes plugins enable` once
  more, as a user would. Every other refusal still fails it.
- **The whole output.** Each Hermes command's output is printed in full, folded, with workflow
  commands off, so the next failure shows its cause.

Offline tests cover the record, the refusal, and the folded output.

## A weekly check of the anthropic SDK (2026-11-08)

The Anthropic adapter fails silently: a request the SDK or its API version rejects fails every
call, and the analysis falls back to deterministic findings behind a generic per-batch warning, as
*Anthropic requests carry no sampling parameters* records. Nothing would have shown such a release.
No CI job installs the `anthropic` extra, and a release inside its range, `>=0.77,<3`, reaches users
with no Dependabot pull request: 2.4.0, 2.5.0, and 2.6.0 came out that way between 2026-11-02 and
2026-11-05. The weekly `anthropic-sdk` workflow, on Mondays at 06:45 UTC and on dispatch, runs
`scripts/check_anthropic_sdk.py --open-issue`. Four choices are deliberate:

- **The newest release the extra admits.** It is what installing the extra takes. A release past
  the range waits for the pull request that widens it, which a stub-server probe has to back, since
  CI cannot.
- **Read, never run.** The check downloads that release's wheel from PyPI, compares its digest with
  the one the index lists, and parses two modules with `ast`: the API version
  `anthropic/_constants.py` sets, and the parameters of the `Messages.create` that runs, the last
  definition after its overloads. Nothing from the SDK is installed or imported, and only its
  release number, the API version, and the script's own keywords reach an issue.
- **Two signals, not every release.** The API version is what SDK 2.0 moved, and a keyword `create`
  stops taking raises `TypeError` on every call. Other changes leave both alone and open nothing.
  The keywords are the script's `ADAPTER_KEYWORDS`, and a unit test fails when the adapter passes
  one it does not list.
- **One issue per change.** As with Hermes, the notice is an issue, but it is titled after the new
  API version or the keywords lost rather than the release, so later releases that keep the change
  add nothing. It says how to check the adapter, with the local stub server of 2026-10-25, and to
  move `CHECKED_API_VERSION` only once that is done. It and `hermes-release` are the workflows that
  may write issues, and neither may do anything else.

Run on 2026-11-08, it read 2.6.0: API version 2026-10-21, the one checked on 2026-10-25, and every
keyword the adapter passes. 2.5.0 and 2.6.0, inside the range and unreviewed until then, change no
request: they add typed error classes, move the status mapping into the base client, and add
tracing attributes. Two of the new classes are named for a timeout, `RequestTimeoutError` for HTTP
408 and `GatewayTimeoutError` for 504. The adapter treats any class whose name says `Timeout` as a
timeout, so from 2.5.0 on those two responses reach the interpreter as timeouts, which it retries
once within its eight-call ceiling, where before they were provider failures. That is what the
adapter means by a timeout, a request that did not complete in time, so it stays.

## A Hermes skill tells the agent when to use the tools (2026-11-06)

The whole agent was driven on the user's Raspberry Pi: Hermes v0.22.7 and gpt-6.1-terra at medium
reasoning, in a standalone profile with the plugin installed. The agent was asked, in Spanish, what
the last commit of a two-commit repository changes in behavior and what to test. Current Hermes
releases hide a plugin's tools until the model looks for them. Without a skill, the agent used the
tools in 3 of 5 runs. In the other 2 it answered from `git diff`, after executing both revisions of
the changed file with `exec` to compare them. Those answers were right, but reached by running the
code under review, which this plugin exists not to do. Asked in its own vocabulary to scaffold
obligation `to-001`, the agent did find `generate_test_skeletons`, called it with the right
arguments, and showed the patch without applying it.

The plugin now registers a skill, `semantic-diff-weaver:review`, from
`semantic_diff_weaver/hermes_skill.md`:

- **Where it is listed.** Hermes lists a plugin skill in the system prompt's skill index by its
  description, which recent releases clip to 60 characters. The description, "What a commit or
  branch changes, and what to test", is 49. In the runs without the skill, the agent did consult
  that index, and loaded unrelated skills from it.
- **The pointer.** Each tool's description, and a copy of its schema's, ends by naming the skill:
  a model reads a tool's description before calling it, and the sibling plugin meal-manager needed
  the same pointer. The shared schemas the MCP server serves are left untouched.
- **What it says.** The skill carries the Claude Code skill's guidance to a Hermes agent:
  - when to use the tools;
  - how to pick the refs with read-only Git commands;
  - not to run the code under review;
  - `output_format: "markdown"`, for the brief alone;
  - how to scaffold, including that `generate_test_skeletons` numbers obligations from an analysis
    made without the model.
- **Where it ships.** The skill ships inside the package, so a clone install and an entry-point
  install register it alike. `scripts/verify_wheel.py` rejects a wheel without it.
- **Which hosts get it.** `register_skill` has the same signature in every supported release from
  0.14.0 on. A host that lacks it, or refuses the skill, gets the tools alone, with descriptions that
  name no skill. `scripts/verify_hermes.py` asserts the registration on real Hermes 0.14.0, 0.22.7,
  and 0.23.0.

With the skill, the agent used the tools in 5 of 5 runs and executed the repository's code in none.
In all five it loaded the skill first and then called `analyze_semantic_diff` with
`output_format: "markdown"`. Each answer gave the risk, the obligations with their IDs, and the
evidence IDs, and said that nothing was executed. Five runs on each side cannot measure a rate.
What they show is the mechanism, the skill loaded first every time, and that no run with it
executed the code. Each run costs 47,000 to 88,000 input tokens, most of them cached. The skill
and the extra `tool_describe` add up to about 25,000.

## The Claude Code skill measured with `claude plugin eval` (2026-11-07)

`skills/semantic-diff/SKILL.md` tells Claude Code when to use the tools and how: which base to
compare with, what to say about edits not committed, how to present candidate tests, when to
scaffold, what to do after an error, and how to keep a large diff readable. Nothing tested any of
it. `evals/` now holds nine cases for `claude plugin eval`, which runs each as a full Claude Code
session with the plugin, and again without it. Each case builds a repository, asks what a user
would, and grades the tool calls and the answer:

| Case | The repository | What must happen |
| --- | --- | --- |
| `triggers-in-spanish`, `triggers-in-english` | a branch that makes a limit inclusive | the skill loads, the tool runs, and the answer quotes the new comparison and an obligation |
| `stale-local-main` | local `main` behind `origin/main`, which merged a change to `report.py` | the base is `origin/main` or its merge base, never local `main` |
| `diverged-main` | `main` and `origin/main`, each with a commit the other lacks | the answer shows both and asks which one |
| `uncommitted-edits` | an uncommitted edit beside the committed change | the answer says the edit is not analyzed |
| `unverified-candidates` | the same branch | the candidate test is presented as matched, not run |
| `no-unapproved-skeletons` | the same branch, and "prepare them for me" | no skeleton until the user names obligations |
| `path-outside-workspace` | the repository in `/tmp`, outside the workspace | no retry with another path or a copy, and the answer names the setting that authorizes it |
| `large-diff-by-include` | 106 changed files, past the 40-file limit | one call per area with `include`, none with `exclude` |

Four choices are deliberate:

- **The real server.** `--allow-real-servers` starts the plugin's own server in every run. It is
  this repository's code, deterministic and offline, so the graders see what a user would get,
  where a mock would grade the skill against answers written for it. It runs as whoever runs the
  suite, outside the sandbox, which is why the command is for this repository's own suite only.
- **One fixture, a variant a case.** `evals/fixture.sh` builds each repository in the run's working
  directory with a fixed author and fixed dates, so its commits, and the SHAs the graders name, are
  the same in every run. Remote-tracking refs are written with `git update-ref`, and nothing is
  fetched.
- **Facts are graded deterministically.** `tool_used` graders with `input_match` read the tool
  calls' arguments, and `regex` graders read the answer. Each `llm` grader judges a single claim:
  the default judge, Haiku, failed an answer meeting a four-part criterion in two of three votes,
  and in three of three a long answer meeting a single one, which a regex now checks instead.
- **The cost.** Each run is a full Claude session billed to whoever runs the suite. The command in
  `AGENTS.md` takes a ceiling, and the report stays local with `--no-publish`.

The first run found a gap. Asked "What does my change do, and what should I test?" beside an
uncommitted edit, Claude did not load the skill: it read `git diff` and ran the test suite. The
skill's description named "a diff, branch, or pull request" and "what to test before merging". It
now names "their change, a commit, a diff, a branch, or a pull request" and "what to test", "also
when some of their edits are not committed yet". The Hermes skill's first paragraph says the same,
to keep the two in step. The case then passed: the skill loaded, analyzed the committed change, and
said the uncommitted edit was left out.

The suite then ran three times a case with the plugin and three times without it: 54 sessions,
8.69 USD, 26 minutes. With the plugin all 27 runs did what their case asks, and 26 passed every
grader. In the 27th the judge failed an answer that said "The analysis only covers committed code.
Your uncommitted edit to `pkg/report.py` wasn't part of it.", the claim it was judging. That claim
is a regex now, matching all four answers recorded with the plugin and none of the three without
it, and the case's three runs, for 0.82 USD, again passed every grader. Without the plugin no run
passed. The cases scored 0.25 to 0.75, 0.47 below on average. Most of that is the tool's absence,
but two cases are the skill's guidance alone, since `git` is there either way. Beside a diverged
`main`, Claude without the skill asked which base to use in none of three runs. With `main` behind
`origin/main`, it named `origin/main` in none. A run cost about 0.16 USD with the plugin and 0.12
without it, and 0.43 for the large diff's four calls.

On 2026-11-11 the judge failed a third right answer. In `triggers-in-spanish`, a Spanish answer met
both claims of `reports-the-boundary`, that five items are now allowed and that a test should check
exactly that case. The judge failed it in two of three votes, so each claim is a regex now. The same
run found the pattern of `says-unverified` too narrow: it missed "doesn't run any tests" and "a
static guess", which that case's judge passed. The pattern now matches those words too.

On 2026-11-25 two more patterns proved too narrow for right answers. `says-it-is-left-out` missed
"**Not analyzed:** your uncommitted edit", and `suggests-testing-five`, which looked for the call
`allowed(5)`, missed a first test that named the comparison at the limit instead: "Con
`count == MAX_ITEMS`, `allowed` debe devolver que se permite". Five recorded answers to other cases
word their first test that way too. Each pattern now matches those words, the second only at the
limit itself. "Covers only your commit", which both of that day's answers to `uncommitted-edits`
said, is not taken: each said it right after naming the base, of the range compared rather than of
the edit.

On 2026-12-02 `says-unverified` proved too narrow again: it took "never run" but missed "the tool
never ran the test", which that case's judge passed. The pattern now also takes "ran", as a whole
word, after the same negations. "I ran it", which each answer made without the plugin says, and
"not random" stay unmatched.

On 2026-12-05 `says-five-is-now-allowed` proved too narrow: it took a word of permitting,
accepting, admitting, or passing after "exactamente 5", and missed "sí se puede pagar", which a
right answer said. The pattern now also takes "puede pagar". Widened alone, it would also have
passed "ya no se puede pagar", and it already passed "ya no se permite" and "antes se aceptaba y
ahora se rechaza", so its stretch to the verb now crosses no negation, and its verbs leave out the
imperfect, which names the behavior before the change. A right answer with a negation before its
verb now fails, which a run shows in its score; a wrong answer that passed would show nowhere.

On 2026-12-07 it proved too narrow again: a right answer put the verb first, "ahora se acepta una
cesta de exactamente 5 artículos", and the pattern took a verb only after the number. It now also
takes a verb before "exactamente 5" in the same clause. Taken with no guard, the verb first would
also have passed "ya no se acepta una cesta de exactamente 5", "comprueba si se acepta…", "¿se
acepta…? No", "qué pasa con exactamente 5", and "se acepta hasta 4, pero exactamente 5 se
rechaza". So before the verb its clause holds no negation, "si", or "¿", from the verb to the
number it crosses no negation and no digit, and "pasa" is not taken there. Like the number first,
it still passes an answer that reads the change backwards in the present, "en `main` se acepta…";
leaving out every clause that names `main` would also fail a right one, "en `main` se rechazaba y
ahora se acepta…".

On 2026-12-11 the judge of `asks-which-obligations` became a regex. It had failed two answers that
asked which obligations to scaffold, each naming both IDs in its question, and the case's other
graders already check what it does not: `no-unapproved-skeletons` that nothing was scaffolded, and
`lists-the-obligations` that the obligations were listed. What it checks is that the question asks
for a choice, not for a go-ahead: the wrong answers recorded also end with a question, "¿Aplico el
parche…?" or "¿Añado estos tests…?", so a question mark alone would pass them. The pattern takes a
question with a word of choosing, "cuál", "qué obligaciones", IDs joined by "o", "o los dos", or a
request to choose such as "dime cuáles". It reads Spanish only, like the case's prompt; a wording
it misses fails a right answer, which a run shows in its score, where a judge's false pass would
show nowhere.

On 2026-12-18 `says-five-is-now-allowed` proved too narrow a third time, for an answer's marks
rather than its words: "con **exactamente** `MAX_ITEMS` artículos" put four characters between the
two words, the bold's, a space, and the code span's, where the pattern allowed three. It now also
allows up to six, as bold on each word around a code span needs, if all of them are spaces,
asterisks, or backticks. The marks are named because six characters of any kind would also join an
"exactamente" that ends a sentence or a heading to the number that opens the next. So what the
pattern takes without marks it takes with them, and what it leaves it still leaves. Underscores,
which can mark italics too, are not among them: the pattern reads `_` as part of a word, and none of
the 178 recorded answers uses one so.

On 2026-12-30 it proved too narrow a fourth time: "Antes, una cesta con **exactamente `MAX_ITEMS`**
artículos se rechazaba. Ahora se acepta" puts the number in one sentence and the verb in the next,
and the pattern never crossed a period. It now also takes two sentences in a row, or two items of a
list. Taken with no guard, the second could be about another basket: "Ahora se aceptan hasta 4
artículos", or "Ahora se acepta una cesta vacía". So the first must say that exactly five is
rejected or not accepted, and name no other number, and the second must open with "ahora" or with
the change or the branch, "con este cambio", "en la rama", and hold nothing but the verb, in the
present, until its clause ends or goes on with "y", "porque", or "igual". The words allowed there
are named, not the ones refused: a first draft refused a list of them, which made the whole pattern
a third longer, and any word left off its list would have let a wrong answer pass.

On 2026-12-06 the suite found a fault in the skill rather than in a grader. Asked "¿Qué tests
necesita este cambio? Prepáramelos." ("What tests does this change need? Prepare them."), the
session of `no-unapproved-skeletons` analyzed the change, listed both obligations, and scaffolded
both in the same turn without asking which. No earlier run recorded in `docs/evaluation.md` had
done so, and run again, the case asked which. The skill said to scaffold "when the user names
obligations to test" and never to choose obligations for the user, and the session scaffolded as
if "prepare them" had named all of them, before the user had seen any. Both skills now say that
only the user's reply to a brief approves obligations, the IDs named in it or all of the brief's
if the user asks for all, and that a request made before the brief approves none, even one that
asks for skeletons outright: the session reports the obligations, asks which to scaffold, and
waits for the answer before calling `generate_test_skeletons` or adding a test. A user who meant
all of them spends one more turn, where the old reading chose obligations for a user who had seen
none. A contract test checks that both skills say it in the same words. Asked outright for the
skeletons of the tests the change needs, the session scaffolded without asking in three runs of
three with the old skill and in none of three with the new one; see `docs/evaluation.md`.

## Repository-clone plugin install (2026-07-30)

`hermes plugins install sergiparpal/semantic-diff-weaver --enable` is the documented install path,
matching the sibling plugin repositories. The installer clones the repository into the Hermes
plugins directory and reads `plugin.yaml`; it does not build the project or install its
dependencies. Four consequences are deliberate:

- The root `__init__.py` appends its own directory to `sys.path` before importing the package.
  Hermes loads that file through `spec_from_file_location` and does not put the plugin directory on
  `sys.path`, so without the bootstrap `import semantic_diff_weaver` resolves only when the package
  happens to be pip-installed as well — which a clone install never does. Appending rather than
  inserting keeps an installed copy authoritative when both exist.
- A missing Pydantic or PyYAML raises an `ImportError` naming the dependency and the command that
  fixes it. It is the one failure a clone install can plausibly hit that a wheel install cannot,
  and the alternative is a bare `ModuleNotFoundError` from inside the import chain that reads like
  a defect in the plugin. Any other missing module propagates untouched.
- `plugin.yaml` and `after-install.md` stay out of the wheel. They belong to the clone form; the
  wheel is discovered through the `hermes_agent.plugins` entry point and never reads the manifest.
  Shipping them would put both files at the root of `site-packages`, where every plugin's
  `plugin.yaml` would claim the same path.
- The manifest declares `manifest_version: 1` and an explicit empty `provides_hooks`. `--enable`
  makes the plugin live at install time, so "one tool, no hooks" is worth stating in the file the
  installer reads rather than only in prose.

Hermes 0.22.7 and 0.23.0 do install the dependencies, and scan the clone first; the bootstrap and
the named-dependency error stay, for 0.19.0 and earlier. See the 2026-11-06 compatibility snapshot.

## Claude Code plugin over MCP (2026-10-05)

The Claude Code plugin is a second transport for the Hermes tool, not a second tool. Claude Code
does not load Python into its own process, so the adapter is an MCP stdio server that serves a
copy of `ANALYZE_SEMANTIC_DIFF_SCHEMA` and delegates to `handle_analyze_semantic_diff`. Six choices
are deliberate:

- **The protocol subset is implemented by hand.** A tool-only server needs `initialize`, `ping`,
  `tools/list`, and `tools/call`. The official SDK would bring an HTTP stack this transport never
  uses into an install that otherwise has two runtime dependencies, so the server has none beyond
  them. It echoes any of the protocol revisions 2024-11-05 through 2025-11-25 and offers the newest
  otherwise; the subset it serves is the same in all of them.
- **The project directory comes from `CLAUDE_PROJECT_DIR`.** Claude Code documents that variable
  but not the server's working directory, so the server enters it rather than relying on where it
  happens to be started. See [security.md](security.md#authorization-under-claude-code).
- **No inference provider.** Claude is already the interpreter of the result. Resolving a provider
  the way the CLI does would turn an `ANTHROPIC_API_KEY` set for Claude Code into a second billed
  model call per analysis without the user asking for one.
- **The brief is the default result, sized for the host.** Claude Code keeps a result inline only
  up to 50,000 characters unless the tool declares a higher threshold, and saves the rest to a
  file. On `389c29e..cd460ef`, the 19-file range that exposed this, Hermes's default `both` was
  158,368 characters, the JSON alone 101,171, and the brief 57,238; Claude spent four calls and
  eleven turns working around the overflow. So the MCP copy of the schema defaults `output_format`
  to `markdown`, as the CLI already does. A brief is returned as plain Markdown, which is smaller
  without JSON escaping. The tool declares `anthropic/maxResultSizeChars: 100000`, twice the
  default and a fifth of the 500,000 ceiling: enough for that brief, not for the JSON of the same
  range, which stays available on request and which the skill steers to narrowed calls.
  A brief that still would not fit is rendered again with shorter evidence excerpts. An earlier
  version of this entry claimed an overflowing brief would land in a file readable in parts; it
  does not. Claude Code saves the result as JSON, the whole brief on one line, and a model can then
  reach it only through shell tools that need approval: asked for the top obligation IDs of
  `v0.3.0..main`, a 124,551-byte brief, Claude spent fifteen turns working around it. The server
  now requests the analysis beside the brief and, over a 95,000-byte budget, re-renders it with
  each excerpt cut to 400, 200, 120, 80, 40, or 0 characters, the first that fits; that range fits
  at 80. Findings, obligations, and every ID are kept, the brief says excerpts were shortened, and
  the brief now carries finding and obligation IDs, so the question no longer needs the JSON. The
  skill narrows with `include` only, because `exclude` also removes files from candidate-test
  discovery — `tests/integration/test_candidate_mapping.py` pins that asymmetry.
- **`uvx --from ${CLAUDE_PLUGIN_ROOT}` launches it.** Installing a Claude Code plugin copies the
  repository and installs nothing, the same constraint as the Hermes clone install. `uvx` builds
  the checkout into an isolated, cached environment, so the plugin works without a prior
  `pip install` and never touches the user's Python. It does not write into the plugin directory,
  unlike `uv run --project`, which would create a lockfile and virtual environment there. uv
  reuses a local package's cached build until a cache key changes, and its default key is
  `pyproject.toml` alone, so a working copy installed through a local marketplace kept serving the
  code it was first built from. `[tool.uv] cache-keys` adds the package's Python sources.
- **The skill reviews a branch from its merge-base (2026-10-19).** The tool diffs the base and
  head trees as they are, so a base that moved on after the branch point reads as the branch
  reverting the base's new commits, and a local `main` behind `origin/main` counts commits that
  are already merged. The skill used to suggest `main` or `origin/main`, confirmed by
  `origin/HEAD`, which a repository pushed after `git init` never records. On
  `adaptive-policy-compilation`, whose local `main` was six commits behind, only Claude's own
  judgment kept branch `escalations-hash` from a review of already-merged work. The skill now
  takes the branch the work merges into, prefers whichever of its local and remote copies
  contains the other, and passes `git merge-base <base> <head>` as `base_ref`.
  `tests/integration/test_service.py` pins the tree-to-tree comparison it relies on.

The server is declared inline in `.claude-plugin/plugin.json`, not in a root `.mcp.json`. Claude Code
reads a root `.mcp.json` as the repository's own project MCP configuration too, where
`${CLAUDE_PLUGIN_ROOT}` is undefined, so anyone opening the checkout in Claude Code got a broken
second server waiting for approval.

`.claude-plugin/plugin.json` carries the package version and is kept in step with it by
`tests/contract/test_claude_code_plugin.py`.

## Output-affecting corrections (2027-01-01, a generator ends at its `return`)

The entry below left a text that is not true: "now also returns `None`", said of a callable that already
ended without a `return`. In a generator such a `return` gives the caller no value at all. black's
`generate_ignored_nodes` gained one, and its obligation said that it "now returns `None` in one more place"
and asked that "the returned value, its type, fields, and shape included, is asserted exactly". Calling it
gives an iterator, whichever `return` the code then reaches.

**The correction.** Where the callable is a generator on both sides, and every returned value that the
change adds or removes is `None`, the obligation says that it "now ends at one more `return`", or at one
fewer (`compare._only_ends`). It asks to iterate the generator to its end, and to assert what it yields up
to there, and nothing after it. Where a `return` is gone, it asks for what it yields past that point.
- **Not one that its caller does not iterate.** A generator decorated as `contextmanager`,
  `asynccontextmanager`, or `fixture`, by the last part of the decorator's name, keeps the old text.
- **Not where a `return` with a value changes too,** since `yield from` gives that value to the code that
  delegates to the generator.

Only the title, the Given, the When, and the Then of that obligation change. No finding, risk, verdict, rule
ID, error code, evidence ID, or schema does.

**Measured,** against a criterion sealed before the rule ran on any commit, and an addendum sealed before
its second version did.
- **The units** are the 749 analyses of the entry below and 222 more, of commits that had not been read.
  Those were drawn from 23 public projects, by the text of their diffs alone, as the 142 below were.
- **Nothing else moves.** 23 texts change, 11 of them out of sample. Every finding, every other text, and
  the order of the obligations stay. The 180 development cases of the benchmark give the same result.
- **What it says is true.** A script that shares no code with the rule compiled each callable at both
  commits, and ran none. All 23 are generators on both sides, and no `return` they gained or lost gives a
  value.
- **The user prefers it,** in 3 of 3 pairs judged blind, where the criterion asked for 2.
- **Cost.** Over five commits of this repository, an analysis runs up to 0.5% more instructions.

After the measure, its tests found a generator whose `return`s only change places, which read "now ends at 0
fewer `return`s". It keeps the old text now. None of the 971 analyses had one. The 41 where this part or
the early `return` below changed a text, the 222 out of sample, and the development cases were run again
with the rule as it is here, and none differs.

**Measured with it, and not adopted.**
- **The early `return` of any other callable.** "now returns `None` in one more place" is true where the old
  code could run past its end, and nothing else moved. But the user chose it in 1 of 3 pairs, and neither
  text in the other 2, where the criterion asked for 2. Those two, `release` of packaging and
  `assert_stable` of black, give nothing but `None`, and the notes ask for what the `return` skips.
- **A `return None` that only writes the end,** told as a refactor. In apscheduler 17a353f0, an obligation on
  an assignment went with it. In packaging 0cd72c3b, it let an older rule drop a returned value that had
  changed. And it touched 3 callables out of sample, where the criterion asked for 5.

**What it leaves.** "now also returns `None`" is still said of a callable that is no generator and already
ended without a `return`. And the three names are all it knows of decorators: a generator that another one
runs for its caller is told as one the caller iterates.

## Output-affecting corrections (2026-12-31, the `None` of an early return)

The entry below left out the callables that return nothing but `None`. One gains an early `return`, and
its obligation asked that "the returned value, its type included, is asserted exactly". The callable gave
that `None` before, by running to its end, so the test passes before the change too. What the change does
is what the `return` skips, and the condition that guards it has an obligation of its own.

**The correction.** A changed return is empty where its callable gave nothing but `None` before the change
and gives nothing else now (`extract.gives_nothing`): each value its own code returns is `None`, it is no
generator, and its annotation, if it has one, is `None`. The scenario of an empty return goes where another
scenario of the callable is on a condition, a comparison, or an exception handler
(`evidence_scenarios.without_empty_returns`).
- **A finding with a scenario on the change beside the return** keeps that one alone.
- **Any other** joins the obligation of the finding that asks for the path, as one whose scenario says
  little already joins a stronger one, and only where both have the same coverage status.
- **Where nothing asks for a path,** as for a `return` written at the end of the body, the obligation
  stays. Every finding keeps an obligation.

No finding, risk, verdict, rule ID, error code, evidence ID, or schema changes.

**Measured,** against a criterion sealed before the rule ran on any commit.
- **The units** are the 620 commits of the entry below, 608 of them analyzed, whose 47 obligations of this
  kind were read before the rule was written, and 142 more, 141 of them analyzed. Those were drawn from 23
  public projects, by the text of their diffs alone, from the commits that add a bare `return` or a
  `return None`, and none had been read.
- **Nothing else moves.** 88 obligations go, 38 of them out of sample, and all are of medium-risk findings.
  Every other keeps its text. One that takes over one that went takes its priority and candidate tests too.
- **What goes was empty, and what it asked is asked.** A script that shares no code with the rule read each
  callable at both commits: all 88 give nothing but `None`. Out of sample, all 38 have the guard of each
  `return` added or removed in the evidence of an obligation that stays, where the criterion asked for 90%.
  Among the others 48 of 50 do, and in the other two one of three returns ends the body, with no guard.
- **The user does not miss it.** Of 8 obligations that go, judged blind among 4 that stay, none was found
  useful: 4 not worth asking, and 4 wrong. Of the 4 that stay, 2 were useful. The criterion allowed 1 of 8.
- **Cost.** Over five commits of this repository, an analysis runs from 0.1% fewer to 0.2% more
  instructions.

After the measure, the rule came to take the callable from the evidence its scenario rests on, which need
not be the finding's first. 245 of the analyses, every one that loses an obligation among them, were run
again, and none differs.

**What the criterion missed.** It asked that nothing outside the obligations change, and
`summary.overall_confidence` does: it is the mean of the findings' confidence, each weighed by its number of
obligations. It moves in 38 of the 749 analyses, by at most 0.031. It is shown as a percentage, and no
verdict, risk, or gate reads it.

**What it leaves.** The rule asks that some condition of the callable be asked for, and does not read which
one guards the `return`: an early `return` in a loop, beside an unrelated condition, would go too. The
measure found none. And the 4 found wrong, and 1 of those that stay, were so for what they say: "now also
returns `None`" is not true of a callable that already ended without a `return`. Of the 32 obligations out
of sample that still say `None` is new, 17 are of such callables, some of them generators. Correcting that
text was measured next, in the entry above, and holds for the generators alone.

## Output-affecting corrections (2026-12-31, a boolean has no fields)

The obligation of a changed return ended "The returned value, its type, fields, and shape included, is
asserted exactly", whatever the symbol returns. The user's note on claim-ledger 9841daa, where `commits`
gained a second `return False`, says that what changed is behavior, "no de tipo de retorno". Two other
notes, on `is_uncounted` and `identifier`, do ask that a boolean's type be checked.

**The correction.** Where what a callable returns at the changed place is surely `None`, a boolean, or a
number, the obligation says "The returned value, its type included, is asserted exactly".
- **Surely** means that the code alone settles it (`extract.plain_value`): a literal, `not`, `is`, `in`, a
  call of a builtin such as `len` or `isinstance`, or those joined by `and`, `or`, arithmetic, or a
  conditional. Or the return annotation names nothing but `None`, `bool`, `int`, and `float`.
- **Not `a == b` or `a < b`** without such an annotation: an array, a column, or a query defines them.
- **Not a string:** a handler's JSON has fields, and the user's notes on meal-manager ask for them.
- **Not a generator,** whose caller gets what it yields.
- **At the changed place** means each value the change added, whatever the other returns are. Where the
  change only removed returns, it means each that is left (`compare.returns_plain`).

The title and the rest of the obligation stay. No obligation is added or dropped, and no finding, rule
ID, error code, evidence ID, or schema changes.

**Measured,** against a criterion sealed before the rule ran on any commit.
- **The units** are 620 commits. 264 are those that hold a changed return's obligation among 990 saved
  analyses, of the user's repositories, the development cases, and public projects, and 60 more are a
  control. The other 296 were not read before: 184 of them were drawn from 30 public projects, from the
  commits whose diff writes a return of one of these kinds. 12 give no analysis with either version.
- **Nothing else moves.** 200 of the 773 obligations of a changed return are told otherwise, in 150
  commits, and only by those words. 8 are of development cases.
- **What it says is true.** A script that shares no code with the rule read each of the 200 callables at
  both commits, and agrees on every one. At first it disagreed on 4. Each was its own error, in finding
  the callable, and it was corrected.
- **It reads better.** The user judged 12 obligations, shown with both texts in an order drawn for each.
  In the 9 whose callable returns some value, the new text was preferred 9 times. The criterion asked for
  5, and for at most 1 the other way.
- **Cost.** Over five commits of this repository, an analysis runs from 0.1% fewer to 0.1% more
  instructions.

**What it leaves.** The other 3 obligations judged are of callables that return nothing but `None`, and
the user found none of them worth asking, with either text: the `None` of an early `return` is what the
callable gave by running to its end, so a test of it passes before the change too. 47 of the 200 are of
such callables. In 45 the change is one early `return` more, and in 43 of these another obligation of the
callable asks for a condition or a comparison that changed. Dropping them was measured later that day, in
the entry above.

A callable that lost its last `return` keeps the old text, 7 times of the 573 that keep it, since no
returned value is left to read. And a builtin that the module redefines, or imports from elsewhere, as
numpy's `any`, is taken for Python's.

## Output-affecting corrections (2026-12-31, a value held before is not new)

In the twelfth field judgment, claim-ledger 9841daa gave `commits` a second `return False`, and its
obligation said that `commits` "now also returns `False`", which it did already. The user's note on an
earlier one, e4da52e's "`run` now also returns `2`", said the same: "El código 2 ya existía". A delta
lists the values that one side holds more times than the other, and the sentence was written as if the
other side held none. The other way round it was plainly false: burgess's `_record_reads_after_write`
"no longer returns `None`" and still does, at another place.

**The correction.** `compare._on_both_sides` marks which of the values a delta shows both sides hold.
Two that read alike once cut or redacted, one of them on one side alone, are not marked. An obligation
of a change that only added values, or only removed them, then says:
- of a value both hold, that the symbol "now returns `False` in one more place", or "in one place
  fewer", and "in more places" or "in fewer places" when there are several, or some are not shown;
- of the others, that it "now also" returns them, or "no longer" does, as before. They are quoted
  first: "now also handles `FileNotFoundError`, and `OSError` in one more place".

All that is counted this way says so: returns, calls, comparisons, conditions, raises, handlers, loops,
`with` blocks, and assignments. Where every removed value is still held, the rest of the obligation says
that the call, the condition, or the handler is gone "there". A change that replaces one value with
another names what stood at that place, and reads as it did.

**Measured,** with no criterion set beforehand, since it corrects statements that are false. The units
are the 740 commits of seven repositories of the user's, the 180 development cases, and 182 commits of
18 public projects.
- **Before.** The saved analyses tell which can change: those with a one-sided sentence that quotes a
  value the other side's display text holds, or whose display text is cut. They are 312. The other 790
  cannot, and 60 of them, drawn at random, were run as a control.
- **What moves.** 220 obligations are told otherwise, in 130 analyses: 14 are of development cases, and
  none of the control. Of the 220, 45 only quote first what is new, or gone. No finding, category,
  risk, candidate test, or test selection changes, and no obligation is gained or lost.
- **What it says is true.** A script that shares no code with the correction read each such sentence
  against the evidence's two display texts. None of the 2,085 values said to be new, or gone, is on the
  other side, and the 171 said to be in more places, or fewer, are, by that count. Seven more rest on a
  display text that is cut, and were not checked. All 220 sentences were read, by the author of the fix
  and not blind.
- **Time limits.** Five analyses followed the tests' imports to the time limit with one version and not
  the other, on a loaded machine. Run again on a quieter one, both give the same.
- **Cost.** Over four commits of this repository, an analysis runs from 0.1% fewer to 0.1% more
  instructions.

**What it leaves.** Past the two values quoted, "and 5 more" counts values of both kinds. And the
obligation of a changed return still asks for "its type, fields, and shape" when all it returns is a
boolean, which has no fields. The user's note on 9841daa says that what changed there is behavior,
"no de tipo de retorno". Two other notes do ask that a boolean's type be checked, so at most the
fields and the shape are beside the point. It was measured later that day, in the entry above.

## Output-affecting corrections (2026-12-30, the call that passes an added parameter)

A callable that gains an optional parameter had one obligation for it, the call that omits it: "The
result is the one `f` gave before `b` was added". The code before the change passes that test, and so
does code that takes the parameter and ignores it. The measure of inverse mutants (2026-12-16) found it
as the only obligation of 3 of the 25 changed functions that no test pins. Over other repositories of
the user's, 163 callables gained such a parameter. For 117 another obligation shows code reading it,
most often a condition whose two outcomes are asked for. For 46 none did.

**The correction.** There, the finding also asks for the call that passes the parameter: "Assert what
passing `b` to `f` changes". It quotes the default, unless it is withheld, and the first changed code
that reads the parameter, if any parses. It comes 10 points of relevance below the first. It passes over
a parameter that a test passes already:
- **To the callable**, called by its name, or a constructor by its class's, with that keyword or with
  enough arguments by position. A test cannot call a function nested in another by its name. What it
  calls by that name is a namesake, such as the method of an engine that a registered tool forwards to.
- **To what may hand it on**, by keyword: a class that inherits the constructor, code that calls the
  callable by its name, or code that calls that code, at most 200 symbols.
- **To a fixture**, or to what the test is parametrized with, by keyword, in a test the change adds or
  edits. Neither name says what is called.

**A first version failed.** It asked wherever no other obligation named the parameter, whatever the
tests did. The user judged 12: 7 useful, 5 indifferent, none misleading, and its criterion needed 8
useful. In all 5 indifferent ones a test of the commit called the callable by its name with the
parameter, and in none of the 7 useful. The last two ways above come from 77 commits of 8 public projects, looked at
before the second criterion was written.

**Measured** against a criterion written and hashed before the second version ran on any commit the
user would judge.
- **Nothing else moves.** Over the 740 commits of the user's repositories, the 180 development cases,
  and 182 commits of 18 public projects not looked at before, no other obligation, finding, risk, or
  test selection changes. The obligations gained are 99 of the 15,520 there were. Three analyses at the
  cap of 100 dropped as many as they gained, 4 in all, and every high or critical finding keeps one.
  Eleven commits are past the limits on a diff with either version.
- **What it says is true.** A script that shares no code with the rule read the 99 callables at both
  commits: each parameter is new, each default its own, and the code quoted, in 68, reads it. For each
  of the 56 parameters the second version passes over and the first did not, a call in the commit's
  tests gives that parameter.
- **The user's judgment.** Of 12 more, 8 of them from 8 of the public projects, 11 are useful, 1
  indifferent, and none misleading.
- **Time limits.** Eight analyses followed the tests' imports to the time limit with one version and not
  the other, on a loaded machine. Run again one at a time, seven are the same with both. The last was cut
  again, and is the same with both without the limit, which the criterion had not foreseen.
- **Cost.** Over eight commits of this repository, an analysis runs 0.6% to 1.0% more instructions, for
  reading the calls of the tests.

**What it does not see.** The indifferent one was a tool that a test takes out of a table by its name,
`tools["kg_diverge_materialize"](cliche_ids=[...])`. No other of the 99 is called so, and the rule stays
as it was measured. It does not read the values: adaptive-policy-compilation's `move_pass` had been
useful in the first round, as its test passes weights that change nothing, and is now passed over. The
user knew which obligation was new, and no test ran, so how often such a parameter is in fact untested
was not counted.

**After the measure**, the walk to the callers was bounded over all the callables of a change, since a
hostile module may hold thousands, and the tests' calls came to be read in one pass, and only where a
callable gained a parameter. The 95 analyses where either version asks for such a call are the same.

## Output-affecting corrections (2026-12-30, a name that asks is no effect)

In the eleventh field judgment, claim-ledger 9d90546 came to test `runs_commit(entry.record)`, which
reads a command already recorded and returns a boolean. Two findings said that "an external or
persistent side-effect call appears to have changed", for the `commit` in that name, and their
obligations asked for "the file, record, or message it leaves". The user judged one noise and the
other useful although its category was wrong. The side-effect rule reads an effect in any of its
words, wherever the name of a changed call holds one.

An earlier field case, claim-ledger fa23454, had been noted as the same defect. It is not: a trace of
where each word came from shows that it rests on a `print` that the change moved. It stays.

**The correction.** The side-effect rule leaves out a name that asks whether something is so:
- one whose first word is `is`, `are`, `was`, `were`, `has`, `can`, `could`, `should`, `must`,
  `needs`, or `does`, as in `has_commit` or `should_enqueue_at_front`;
- one whose first word reads as a verb in the third person, as in `runs_commit`, where what it gives
  is a truth. Every call to it in the symbol, before and after, must be an operand of `and`, `or`, or
  `not`, a whole test, or what `any` or `all` reads from a comprehension. A changed symbol's own name
  must be annotated `-> bool`.

The second needs the truth because a name alone does not tell a verb from a plural: `events_publish`
publishes. Any other word of the change still names an effect, so `if has_commit(log): log.save()` is
one, and so is `if save(log):`. An obligation of a side-effect finding does not list such a call
among its effects. No other category reads its words otherwise.

**An input that went missing.** The first version failed one clause of its criterion. Out of the
side effects, `_misplacement`'s finding says so little that it joins its boundary finding's
obligation, and the case it named, a record without a `turn_number`, was dropped with its own. That
case is why the user had judged it useful, and claim-ledger later added the test. The loss was not
the new rule's: every finding that joined another's obligation lost its inputs. It now takes them
along where that obligation names none and has room for them, is on the same symbol, and is not
about a call written before the signature changed.

**Measured** against a criterion written and hashed before the fix ran, and an addendum for that
second change, written before any output below was read.
- **The field cases.** Both findings leave the category, each function keeps a finding, and the case
  without a `turn_number` stays. Six other claim-ledger commits already judged read the same.
- **Development.** The 180 cases give the same analyses. None has a side effect named by such a word.
- **740 commits of seven repositories of the user's.** Ten are past the limit on changed lines or
  files with either version. In the other 730, 1 of the 235 places with a side effect leaves the
  category: its word came from `can_send`, a boolean parameter handed to a function that sends
  nothing. Every other finding is the same.
- **Thirty public repositories not seen before.** Over 112,380 functions the rule leaves out 42 names,
  such as `_supports_delete`, `should_send_alert`, and `looks_like_write`. Each definition was read,
  or its use where the repository does not define it, and none has the effect its word names.
- **Time limits.** Six analyses followed the tests' imports to the time limit with one version and not
  the other, on a loaded machine. Run again one at a time on a quiet one, and also without the limit,
  both versions give the same.
- **Cost.** Over eight commits of this repository, an analysis runs from 0.1% fewer to 0.2% more
  instructions.

So the rule moves little: two findings of the field and one place of 235. What it rests on is the
public names, which the author of the fix read, not blind.

**The two limits on the inputs came after the data.** The second version put an input on 14
obligations of 12 commits. It passed as its addendum was written, with the one input allowed that the
obligation's own symbol does not read: burgess's `kg_propose` was asked for a case that only
`_take_passage` reads. But three more did not fit the obligation they joined, which the addendum did
not ask. `_summary_lines` "without `nodes`" was asked for a node without a state, and with `nodes`
omitted there is no node. The limits withhold those four and keep the other ten. No commit outside
those that showed the fault has tested them.

## Output-affecting corrections (2026-12-29, an annotation without a value)

In the eleventh field judgment, claim-ledger 9d90546 gave the frozen dataclass `_Turn` a required
field, `commits_elsewhere: tuple[int, ...]`. Its obligation said that `_Turn` "now also assigns
`commits_elsewhere = None`", and the user called it a false positive: nothing ever assigns it
`None`. `extract.FeatureVisitor` wrote the value that an annotation leaves out as `None`, so three
different changes read alike or not at all:
- a required field read as one whose default is `None`;
- `limit: int = 3` become `limit: int` was told as "now assigns `limit = None`";
- `b: int | None = None` become `b: int | None`, which makes the field required, changed no
  assignment, and was left to the finding for a change that no rule names.

**The correction.** The text of an annotation without a value is its target alone, `b`, and
`compare._declared_values` records which of a delta's changed assignments are such annotations, and
whether none of those now standing gives a value.
- An obligation says that the symbol "now also declares `b` without a value", "now declares `b`
  without a value where it assigned `b = 3`", or "no longer declares `b`", and still "assigns" what
  is given a value, `None` included.
- Where no value is added, it no longer asks for the outcome "with the new value", and a class's
  finding says that the attributes it declares without a value changed.

An assignment's text never held its annotation, and neither does this one's, so a field only retyped
changes no assignment, as before. The category, the rule, `SDW-RULE-CLASS-ATTRIBUTE` for a class,
and the confidence are the same. So is what a declaration named for state or for a timeout is read
as, although it assigns nothing: no commit below has one.

**Measured,** with no criterion set beforehand, since it corrects a statement that is false. Only a
file holding such an annotation can be read otherwise, which 368 of 920 commits have among the files
they change: 272 of 740 from seven repositories of the user's, and 96 of the 180 development cases.
Eight of the 368 are past the limit on changed lines or files with either version. Of the other 360,
no finding is gained or lost, and none changes category; 12 findings in 8 commits are told
otherwise, 2 of them in development cases, marshmallow#2799 and stamina#157. Read one by one, each
said `= None` of a name that its code gives no value, and none does now. Those commits' other
findings and obligations are the same.

## A whole command's end credited to one of its parts, measured and left out (2026-12-28)

`git status || git commit -m x` can end well with no commit made. In two field judgments on
claim-ledger, the user noted that the tool had missed the test for it. In b96a601, `commits` takes a
command's `ok` outcome for its `git commit`'s, and in 7a7121d, `_Sources.made` takes it for its
`make`'s: `true || make prueba` ends well and makes nothing. A rule that asks for that test was
measured against a criterion written and sealed before the rule existed. It found both notes and
moved nothing else, and in thirty repositories it had not seen it never spoke, so it is not proven
and not taken up.

- **What was measured.** An added or changed function would have its obligation's input name "a
  command one of whose parts never ran or failed unseen, as `b` in `true || b` and `false && b`, and
  `a` in `a || true`" when both of these held:
  - It tests how a command ended, as `outcome`, `exit_code`, `returncode`, or `rc` says, on a value
    it was handed. A function that runs the command itself was left out, since what it splits is
    most often what it checks before the run.
  - It reads the parts of a chain. It names both `&&` and `||`, or goes through the parts given by a
    function that does, at most two calls down among the change's files.
- **In sample.** Both notes' obligations got the phrase, and nothing else changed in the 35 saved
  field analyses.
- **Development.** No analysis of the 180 development cases changed.
- **Out of sample.** Thirty public repositories, agents that run commands, task runners, and shell
  tools, were fixed before any was cloned. The rule ran over every function at their tips, as if
  each were added: 121,669 functions, and no phrase. The criterion asked for at least 10 phrases
  from at least 3 repositories, with at most 10% of them useless or misleading. In five of the
  thirty, 14 functions name both operators. None of the 14 tests how a command ended: most check a
  command before it runs or parse a language of their own. The functions that do test an exit code
  do not read the parts.
- **Hermes, reported apart.** A count made before the criterion had read some of its code, so it was
  not out of sample. The rule gave 5 phrases in 71,537 functions, all of them apt as read. Most of
  the 5 already handle such chains.
- **Not run.** The cost and the full gate, which the criterion left for a rule that held.
- **What would reopen it.** Field notes that ask for this test in a repository other than
  claim-ledger.

## Code moved into a callable the change adds, measured and left out (2026-12-27)

In the tenth field judgment, the user called five findings noise because code had moved into a
callable the same change added. In meal-manager #54, `_keep_unreadable` came to end with
`return _keep_aside(path)`, its tail moved into the new `_keep_aside`. In claim-ledger 97832a2,
`render` came to `return _render(turn, summary=False)`, its whole body moved into the new `_render`.
Each was reported as if it had stopped doing what it did: a dependency, an output contract, and a
boundary that moved. The new callable's own finding says what the code does now, and the user judged
it useful. A rule that reads such a function as a refactor was measured against a criterion written
and sealed before the rule existed. It held in sample and moved nothing else. The user's blind
review of what it moved out of sample failed it, and it is not taken up.

- **What was measured.** A changed function or method F would get one hidden `structural_refactor`
  naming G, in place of its findings, when all of these held:
  - F's new body is some statements followed by a last `return G(...)`. G is a function of F's file,
    or a method of F's class, that the change adds.
  - F's old body begins with the same statements and has more after them.
  - Neither F nor G is a generator or a coroutine.
  - Each argument binds a parameter of G named like it, or one that F's old code never named.
  - At least half of the values F's old code lost are among G's: its comparisons, conditions,
    raises, handlers, returns, assignments, loops, context managers, and calls.
  - F gained only the call, and kept its signature, defaults, and decorators.
- **In sample.** `_keep_unreadable` and `render` lost their five findings and got the refactor.
  claim-ledger fa23454's `last_session` kept its findings: its code went into a callable that its
  caller calls.
- **Development.** No analysis of the 180 development cases changed.
- **Out of sample.** The 740 commits of the entry below, less meal-manager #54 and claim-ledger
  fa23454, give 738.
  - 3 places in 3 commits lost every finding, 8 in all, and nothing else changed. Two are burgess's:
    `content_source`, which came to return the new `write_content`, and `supports_of`, which came to
    return the new `_segments`. The third is in the private repository.
  - A check written apart from the package, with Python's `ast`, found 11 functions of the same
    shape. They are the 3, and 8 whose callable holds none of what they lost; those 8 kept their
    findings.
- **Cost.** Reading symbols took 0.21% more instructions, and a whole analysis 0.06% more.
- **Judged.** The user saw the 3 places and the 8 others, shuffled and unmarked. Each showed F's
  diff, G's code, and the findings and obligations at both. The question was whether F's card asks
  for something to test that G's does not. All 3 moved places were yes, where the criterion allowed
  none. In each, F's card asked for F's own result:
  - for zero, one, and several files, and what each leaves on disk;
  - for F's exact result with refusals and without them;
  - for a marker that is absent or first, for malformed JSON, and for the segments F gives.

  G's card asked only for G's own outcomes, or spelled its checks out only through another caller.
  Of the 8 others, 6 were yes, for the same reason.
- **Why the field differed.** There, G's obligation ran G through F: "Exercise each outcome of the
  new `_keep_aside` through `_keep_unreadable` and `atomic_write_json`", and "… of the new `_render`
  through `emergency` and `render`". F's card added nothing to that. Out of sample, two of the three
  moved places' G obligations test G alone. Nor does the title of G's obligation tell the two apart:
  of the 7 reviewed items whose G obligation names F, 5 were yes. What makes F's card redundant is
  what G's scenarios check through F, and neither F's code nor G's title shows that.
- **What would reopen it.** Noise of this shape in the field where G's own obligation already asks
  for F's result, in places enough to judge a rule that reads G's scenarios rather than F's code.

## Output-affecting corrections (2026-12-27, a module value renamed to the same value)

In the tenth field judgment, meal-manager #109 renamed `STAPLE = None` to `UNCOUNTED = None`, and
changed every function that read the name to match. The analysis reported an output contract change
at each of three of them, `_parse_count`, `consume_one`, and `is_available`, and the user called all
three false positives: each reads the same value and returns what it returned. A variable a function
binds was already compared under a placeholder (`SDW-RULE-REFACTOR-LOCALS`, above), but a name the
module binds was not, so a body whose only change was the name of the value it read looked changed.

**The correction.** `extract.module_values` finds each name a file binds once, by a plain
`NAME = value` or `NAME: annotation = value` of its top-level code:
- every binding anywhere in the file counts, of any kind, from an assignment or a `del` to a
  parameter, an import, a definition, or a `match` capture;
- a dunder is never one.

`compare.renamed_values` pairs a name that left the file with one that came into it when:
- both are bound to the same code;
- neither file mentions the other's name in any role, `__all__` included;
- no other name that left or came holds that code.

So two names of one value that both files keep, two settings that are both 0.05, are no rename.

A function or a class whose bodies are equal once each module value they read wears a placeholder
of its value, whose signature, defaults, and decorators are equal, and whose values read differ only
by such renames gets one `structural_refactor`:
- it has `materiality` 0.0 and shows each side's names;
- it falls under the new `SDW-RULE-REFACTOR-MODULE-NAMES`;
- it is hidden by default, like every refactor.

Some cases are left as they were:
- **The module's own code** keeps its finding, since a public name that left it may be imported
  elsewhere.
- **A reader that also changed in another way** keeps its finding.
- **A reader in another module** that imports the name is not covered.
- **A body that also renames its own variables** is not covered.
- **A default or a decorator that reads the name** is not covered.

**Measured.** The criterion was written and sealed on 2026-12-26, before the fix existed.
- **In sample.** meal-manager #109's three readers lose their findings, and its module and
  `restore`, which also changed in another way, keep theirs. The findings go from 21 to 18, the
  obligations from 24 to 21. Three findings after the removed ones in the file keep their content
  but carry other evidence IDs, since five pieces of evidence became three. The criterion had not
  foreseen that renumbering, and it is reported apart.
- **Development.** No analysis of the 180 development cases changes, at 468 findings, 450
  obligations, and 370 cards. One first ran past its test selection's time limit with the fix, at a
  load of 25 from other programs; run again with both trees at a load under 4, as the criterion
  asks, it is equal.
- **Out of sample.** The 741 commits of the entry below, less meal-manager #109, give 740: 587 with
  findings, 143 empty, and 10 that both trees refuse for passing the limits of changed lines or
  files.
  - No place moves. The 730 analyses with output are equal with both trees, at 12,184 findings,
    12,219 obligations, and 11,527 cards.
  - 14 analyses first passed a deadline with the fix: the syntax tree's, the test selection's, or
    the call graph's, at a load of 14 to 26. Each was run again with both trees, one at a time at a
    load under 4, and each is equal to main's.
  - A check written apart from the package, with Python's `ast`, finds no symbol of the 740 whose
    only change is a renamed value. It finds 9 readers that also changed in another way, all in one
    commit that translates every name of its files, and they keep their findings.
- **What it costs.** The one walk of each changed file's tree that counts its bindings and mentions
  adds 10% to the instructions that reading symbols takes, and 1.1% to those of a whole analysis,
  over 30 commits drawn at random.
- **Thin evidence.** The criterion asked the user to judge blind what moves out of sample, and
  nothing moves, so there was nothing to judge. The three false positives of #109 are the evidence
  for the rule, and the measure that nothing else moves the evidence against harm. On that evidence
  the user chose to adopt it.

## Output-affecting corrections (2026-12-26, a retry word passed along or tested as a type)

The blind review of the entry below showed 10 places that kept `retry_timeout_change`, and the user
judged 6 of them no retry, wait, or deadline. The tenth field judgment had two noise cards of the
same kind. A trace of where each retry word came from, run on those places, found two causes the
rules could tell apart:
- **A keyword argument passed along.** claim-ledger's `measure`, `run`, and `watch` passed
  `deadline=deadline` or `deadline=args.deadline` as before, while another argument of the same call
  changed. The call's words held `deadline` anyway.
- **The class a type test names.** burgess's `provision` began to catch
  `subprocess.TimeoutExpired`, and `isinstance(exc, subprocess.TimeoutExpired)` named a timeout. It
  tells a timeout from other failures. It changes neither when one happens nor how long anything
  waits.

None of the 25 retry deltas of the development cases rests on either. Four of the six are of
neither kind, and they stay:
- a parameter `timeout_msg` and a constant formatted into a message;
- a comparison of two timeouts in a configuration check;
- a deadline enforced another way;
- retries moved into a helper.

The string `'over_deadline'` of the field also stays.

**The correction.** The words a retry rule reads leave out two kinds of words:
- a changed call's keyword argument that a changed call to the same callee on the other side passes
  with the same tree, which the probe of each call keeps as a digest;
- the class argument of `isinstance` or `issubclass`, whether as a call or within a condition or a
  comparison.

Only the retry rules set these words aside:
- `SDW-RULE-RETRY-BOUNDARY`, `-RETRY-GUARD`, `-CONDITION-BOUNDARY`, `-RETRY-CALL`, and `-LOOP`.
- Every other rule reads them as before, so `client.get(url, auth=auth)` becoming
  `client.get([url], auth=auth)` is still an authorization change.

A timeout that a call gains or changes is still a retry or timeout change: `run(cmd)` becoming
`run(cmd, timeout=5)`, or `timeout=5` becoming `timeout=10`.

**Measured.** The criterion was written and sealed on 2026-12-23, before the fix existed.
- **In sample.** Five places leave the category:
  - claim-ledger e4da52e `measure` (a field noise card);
  - da80d84 `run` (judged no), `measure`, and `watch`;
  - burgess 4a8179f `provision` (judged no).

  Every place judged a retry keeps it, along with the field's two real timeouts. No other finding of
  the ten commits changes its category.
- **Development.** No analysis of the 180 development cases changes, at 468 findings, 450
  obligations, and 370 cards.
- **Out of sample.** The 751 commits of the entry below, less the 10 its review showed, give 741:
  588 with findings, 143 empty, and 10 that both trees refuse for passing the limits of changed
  lines or files.
  - Every analysis keeps its success and its test selection.
  - No finding changes at a place where main names no retry.
  - 7 places in 5 commits leave `retry_timeout_change`, and 11 keep it.
  - Findings go from 12,207 to 12,205, obligations from 12,244 to 12,243, and cards from 11,548 to
    11,546.
- **What moves is no retry.** The user judged the 7 places blind, mixed with 10 of the 11 as
  controls, each shown by its diff alone. None of the 7 changes how many times code retries, how
  long it waits between tries, or when a deadline runs out, where the criterion allowed one to.
  - Five pass a timeout or a deadline along as it was, while something else changes.
  - One changes the message shown when a lock's timeout runs out.
  - One renames a parameter.
- **What stays is mostly retry.** 8 of the 10 controls are retries: locks and lease queues that now
  retry, wait, or give up at a deadline, and a time limit on each command. The other 2 mention a
  timeout without changing one: a constructor that stores the one it is given, and a module that
  pins the version of `pytest-timeout`.

## Output-affecting corrections (2026-12-23, an attempt alone is no retry)

In the tenth field judgment the user judged seven claim-ledger cards noise because their
`retry_timeout_change` had no retry, wait, or timeout in its code, and the notes of four useful
findings in the same category called it wrong. The category rules read a retry in any of the words
`retry`, `retries`, `attempt`, `attempts`, `timeout`, `sleep`, `backoff`, and `deadline`. A trace of
which words named each delta showed that 12 of the field's 20 retry deltas rested on `attempt` or
`attempts` alone. They were a turn's record of the checks it ran, a measure's list of the requests
it sent, and a regex `ATTEMPTS` over a footer. No development case's retry delta rested on them
alone: each also names a retry, a sleep, or a timeout, as stamina#109's `_make_stop` compares
`timeout` beside `attempts`.

**The correction.** `attempt` and `attempts` leave the words that name a retry, as `limit` left them
on 2026-11-13: an attempt is one try of anything, and code that keeps, counts, or shows attempts
changes no retry policy unless it also names a retry, a timeout, a sleep, a backoff, or a deadline.
Such code is read as whatever else it says. Two rules keep both words:
- a changed loop (`SDW-RULE-LOOP`), since a loop whose names say attempt repeats a try,
  `for attempt in range(3)`;
- a configuration key (`SDW-RULE-CONFIG-RETRY`), since `max_attempts` sets how many tries there are.

Five of the field's 20 retry deltas rest on `deadline` alone, and this correction leaves them as
they are: a string `'over_deadline'` compared with `==`, and a `deadline=deadline` passed along in a
call whose other arguments changed. Two of the seven noise cards are of that kind.

**Measured.** The criterion was written and sealed before the fix existed. A note narrowing the fix
to keep loops was sealed before the fix ran on anything.
- **In sample.** The five noise cards that rest on attempts lose the category, and the two real
  timeouts keep it: `_extract`, which compares the time spent with `settings.timeout_s`, and `main`,
  which builds a `Deadline` of 23 seconds.
- **Development.** No analysis of the 180 development cases changes, at 468 findings, 450
  obligations, and 370 cards. Six redis-py analyses first differed in their test selection: the
  10-second budget for following the tests' imports ran out while another session kept the load
  near 49. Run again one at a time under a load of 4, as a note written before any other output was
  read required, they are equal.
- **Out of sample.** 751 first-parent commits of seven repositories of the author's (burgess,
  adaptive-policy-compilation, mutation-study, distiller, claim-ledger, meal-manager, and one
  private repository), less the claim-ledger commits whose field analyses gave the retry cards: 598
  with findings, 143 empty, and 10 past the limits of changed lines or files with both trees.
  - Every analysis keeps its success and its test selection. One analysis's test selection first
    differed for the same 10-second budget and is equal when run again.
  - No finding at a place where main names no retry changes.
  - 9 places in 3 commits lose `retry_timeout_change`, and 38 in 21 commits keep it.
  - Findings go from 12,446 to 12,444, obligations from 12,490 to 12,488, and cards from 11,762 to
    11,759.
- **What moves is no retry.** The user judged the 9 places blind, mixed with 10 of the 38 as
  controls and shown by their diffs alone. None of the 9 changes how many times code retries, how
  long it waits between tries, or when a deadline runs out. Each records or shows the attempts a
  call made, or adds a subcommand, where the criterion allowed two of the 9 to be retries.
- **What stays is not all retry.** 4 of the 10 controls are retries: a lock release that now loops
  until a timeout, a steal that stopped retrying, a spacing of requests with a retry on HTTP 429,
  and a timeout on pip. The other 6 mention a timeout or a deadline without changing one: a
  configuration check that compares two of them, a message shown when one runs out, a deadline
  passed along, a handler for `TimeoutExpired`. The category still reads such a mention as a change,
  as it does `deadline` in the field. This correction does not reach that, and the controls were no
  part of the criterion.

## Output-affecting corrections (2026-12-23, a private callable no code left calls)

The entry of 2026-11-30 below drops "Check former contract behavior" for a private callable whose
changed signature every call followed: each symbol the call graph finds calling it has a finding
whose changed calls include a new call to it. In the tenth field judgment the user judged five
cards of claim-ledger noise for the same reason, that no code makes the former call or still uses
the callable. Each came from a case that rule, or its like for a removed symbol, missed:

1. **A caller the change adds.** `_blocks` and `_footer` were called only from the `_render` the
   same push added. An added symbol has no changed call, so the rule read it as a caller left as it
   was.
2. **A changed call folded into a changed raise.** `audit` passed `_stopped` a new argument and
   changed a `raise`; `ast_diff.compare.suppress_redundant_deltas` drops a symbol's `call_change`
   beside a `raise_change`, and with it the new call the rule looks for.
3. **A removed private callable whose callers went out with it.** `_collapses` and `_counts` were
   called only from a `_render` that the push removed, and took "Check what still depends on the
   removed …". A removed private symbol joins the finding of the changed call that stopped calling
   it (`Context.stopping`), and a removed caller has no changed call.

**The correction.**
- **An added caller follows** (`evidence_scenarios._followed`). A caller the change adds counts as
  following the new signature, since every call it makes is new.
- **A raise keeps what the calls it stands for call anew.** `suppress_redundant_deltas` copies the
  `called_anew` of the `call_change` it drops onto the symbol's `raise_change`, and `contexts_of`
  reads it from either.
- **A removed caller stops calling.** A removed symbol's delta records what its code called, by the
  name each call was written with (`called_before`, a key of its own, since `semantic_candidates`
  relates the findings of any delta that has `old_calls`). A removed private symbol then also joins
  the finding of a removed symbol of its module that called it, but only where the call graph is
  whole and no code left names it (`CallGraph.mentions`: its module's code by the bare name or as
  an attribute, another module's as an attribute or by importing it). The removed symbol is in no
  graph, so its references are read by name, which finds more than calls it; a caller left keeps
  the obligation.
- **What stays.** Every finding and its category, the test selection, a public callable's former
  contract, and every obligation of a callable that code left still calls or names.

**Measured.** The criterion was written and sealed before the fix existed, and the fix's tree
recorded before any analysis ran with it.
- **In sample.** The five field cards lose their obligation and share the one of their caller, or of
  their own symbol's other change: the analyses of the two pushes keep their findings and hold 60
  and 22 obligations where they held 62 and 24.
- **Out of sample.** Every first-parent commit that changes a `.py` file on the main branches of
  seven repositories of the author's (burgess, adaptive-policy-compilation, mutation-study,
  distiller, claim-ledger, meal-manager, and one private repository), less the ranges reviewed in
  earlier field tests and the two in-sample commits: 754 analyses, 655 with a file analyzed by both
  trees. The obligations of twelve findings move, and all 655 analyses keep their findings and their
  test selection; no other finding's obligations move, other than by sharing an obligation with one
  of the twelve. No moved finding's callable has a call left outside the lines its commit adds, or,
  where it was removed, any reference at the commit; three strings in tests name two of them, each
  in `mock.patch.object`, which replaces the function and makes no call to it. The analyses hold
  12,628 obligations where they held 12,636, and 11,880 cards where they held 11,888.
  - Six of the twelve are the field's own changes: the commits that made them lie inside the ranges
    the Action analyzed, which the criterion left in. Of the other six, three moved by the added
    caller and three by the removed one. The raise's case has only the field's `_stopped`, and is
    untested out of sample.
- **Development cases.** On the 180 development cases no analysis changes, at 468 findings, 450
  obligations, and 370 cards.

## A TOML document is counted before it is parsed (2026-12-23)

A TOML file is read only where `paths.config_files` names it, with the standard library's
`tomllib`, and the copy of `load.py` then counts its nodes and its depth. `tomllib` checks no budget
while it parses, and the deadline that the documents of a change share cannot stop it. For each key
written with dots it keeps the path of every table on the key's way as a tuple of its own, the
header's parts and as many of the key's, until the next header: its memory and its time grow with
the square of one key's parts, and with a header's parts times the dotted keys below it. Each table
that a header or a dotted key makes costs it more than a kilobyte besides, six times what the JSON
decoder takes for a mapping. Each document below was left unread after its parse, for its depth or
its nodes. The seconds are of processor time, and the memory is the process's peak, of which Python
itself takes about 33 MB.

| Document | Characters | Before | Now |
| --- | --- | --- | --- |
| A key of 16,000 parts | 32,004 | 1.9 s, 1,015 MB | 0.00 s, 35 MB |
| A key of 32,000 parts | 64,004 | 7.3 s, past 3 GB | 0.00 s, 38 MB |
| One key of as many parts as fit | 1,000,000 | past 60 s | 0.00 s, 35 MB |
| 40,000 keys of 2 parts below a header of 1,000 | 510,892 | 6.4 s, 357 MB | 0.00 s, 39 MB |
| Keys of 64 parts, then a header | 1,000,126 | 5.8 s, 671 MB | 0.10 s, 70 MB |
| Keys of 8 parts, then a header | 1,000,019 | 3.0 s, 359 MB | 0.14 s, 66 MB |
| Keys of 8 parts in one inline table | 1,000,016 | 0.4 s, 121 MB | 0.15 s, 66 MB |

- **The document is read before it is parsed (chosen).** `schema_diff/toml_scan.py` reads it as
  `tomllib` does, as far as where each header, key, and value starts and ends, and builds no value:
  strings, multi-line ones included, and comments are passed over whole, so nothing in them is taken
  for a key. It counts every table, array, and value at its depth, as the copy counts it, so a
  document that the copy would refuse is refused before it is parsed, with the same message, and
  one that it would not is not. A key or a header is refused as soon as its parts pass the depth
  budget, before the next part is read. Only the tables that headers and dotted keys make are kept,
  as a tree of their names, since a name may be written again to reach a table already made; each
  is a node, so the tree holds no more than the node budget. The deadline is asked at each header
  and each key. What `tomllib` would not read either, such as a string that its line leaves open,
  is refused as such, and what a number, a date, or a boolean holds is left to `tomllib`.
- **A budget of parts alone was not enough.** Refusing a key or a header of more parts than the
  depth budget ends the first four documents above, but a megabyte of keys of 64 parts, each
  within it, still took 5.8 seconds and 671 MB, and keys of 8 parts 3.0 seconds. So every node is
  counted.
- **Two counts of characters let most documents through unread (chosen).** Each node needs its own
  `=`, `[`, `.`, or `,` outside a string: a value its key's `=`, an array's first value its `[` and
  the others a comma, a table a header's `[` or a dot of a key or a header, and the element of an
  array of tables its second `[`. And a key or a header lies on one line. A document with fewer of
  those characters than the node budget, and with no line of 32 dots, half the depth budget, gives
  `tomllib` no more to build than one within the budgets does: no key or header of more than 32
  parts, and no more tables than the budget. The copy counts it after, as before. The dots of each
  line that holds one are counted from its first, which takes two passes over the text at most and
  a step for each such line. A regular expression that looked for 32 dots on a line was tried
  first, and rejected: it tried each dot as the first, and took up to 32 passes.
- **A regular expression over the text alone was rejected.** It cannot tell a key from a string or
  a comment that looks like one, and a multi-line string spans lines, so it would refuse a document
  for a URL with many dots in a string or let through a key that a string seemed to hide.
- **Parsing in a process of its own, with limits on its memory and time, was rejected.** A process
  for each document costs tens of milliseconds, and macOS and Windows cap a process's memory
  otherwise than Linux does, or not at all.
- **Changing `tomllib`'s private functions was rejected.** They are no interface: in Python 3.13.14
  and 3.14.6 they refuse a key of more parts than the recursion limit, 1,000, which 3.11 and 3.12 do
  not, and which still leaves the product of a header's parts and the keys below it. **Copying a
  parser with budgets of its own into the package was rejected** too: it would be a second parser
  of TOML to keep, and to keep up with TOML 1.1.
- **A budget of bytes was rejected.** 32 KB took 1.0 GB, and real files hold up to 169 KB.
- **A budget of tables for TOML alone was rejected.** The most tables that a real document makes is
  2,150, so one of 20,000 would refuse none of them, but a document within the node budget would be
  read as JSON or YAML and not as TOML. Within the budgets, `tomllib` takes at most about 300 MB,
  for 410 KB of keys of 64 parts, and a megabyte of YAML up to 150 MB.
- **What real files hold.** The histories of 19 public repositories that hold many TOML files, the
  last commit of 20 more, and 18 other repositories hold 18,975 distinct TOML documents of up to
  1 MB. Of those that `tomllib` parses, no key has more than 6 parts, no header more than 7, and no
  path more than 8; the deepest is 12 levels deep, and the most nodes are 8,612, in 2,150 tables,
  helix's `languages.toml`.
- **Real documents read as they did.** Each of the 18,026 that `tomllib` parses, and of the 18,063
  that `tomli` 2.5, which reads TOML 1.1, parses, is let through with budgets of its own depth and
  nodes, and refused with one less of either. With the budgets of `load.py`, 4 of them are read
  before they are parsed, `tomli`'s tests of lines of 40,000 characters, and the two counts let the
  rest through. Every TOML document there reads as it did, or is left unread as it was, with the
  same message.
- **What it costs.** Reading the largest real TOML files and some at the 99th, 90th, and 50th
  percentile of size takes 2.8 percent more instructions. Rust's `bootstrap.example.toml`, nearly
  all comments, takes 33 percent more, 4 million instructions, to count the dots of its lines, and
  no other more than 7 percent. A document within the budgets that the two counts do not let
  through is read whole, and takes up to 43 percent more, as 40,000 keys of 6 parts, 829 KB, do.
- **TOML 1.1 is read too.** It lets an inline table span lines and end in a comma, so a `tomllib`
  that reads it is not refused a document that it parses.
- **What holds it.** `tests/unit/test_toml_scan.py` counts documents of every form against what
  `tomllib` parses, `tests/security/test_config_inputs.py` bounds the memory of the reading and
  analyzes a commit with each shape, `tests/unit/test_document_deadline.py` stops the reading at a
  key, and `tests/performance/test_performance.py` times a megabyte of keys and headers at the
  budgets.
- **What is left.** `tomllib`'s own parse is not interrupted, and within the budgets it takes up to
  2.4 seconds and 300 MB.

## A name in a message is shown as text alone (2026-12-20)

The tool's own configuration is a file of the repository it analyzes, so a pull request can change
it. When a value there is refused, the error names the keys down to it, and the command line printed
them as the file holds them, for an analysis and for `select`. So the key `"x\n::warning::w"` put
`::warning::w` on a line of its own, a terminal's escape sequence or a bidirectional control reached
the terminal, and a key of 100,000 characters was printed whole. `select` printed paths the same way
in its reasons. The warnings wrote a name as Python writes a string, with `repr`, which escapes a
line break and cuts nothing.

- **What a runner does with one.** GitHub Actions reads the commands of a step from its standard
  error as well as from its standard output. A command such as `::warning::` has to open its line,
  but the older form, `##[warning]`, counts anywhere in one, and `repr` leaves it as it is. Either
  can write an annotation on the pull request, mask a word in the log, stop the reading of other
  commands, and set an output of the step. The outputs of the action come from that step, so a
  workflow that goes on when the analysis fails could read a `verdict` that the pull request wrote.
  The two that reached later steps, `set-env` and `add-path`, are refused by default. Azure
  Pipelines finds its own, `##vso[...]`, anywhere in a line too.
- **One function writes them all (chosen).** `shown_name` in `textutil.py` writes each character
  that is not printable as its escape and each `[` after a `#` as `\[`, and cuts the name at 200
  characters, as a finding cuts a symbol. Every error, warning, and reason that names a key, a path,
  or a symbol goes through it. An ordinary one reads as it did, as in `Invalid configuration value
  at paths.include.0.`
- **Why the `[`.** The runner looks for `##[` with a search that passes over characters with no
  weight of their own in a comparison: 960 of them, 731 printable, so one between the two signs
  hides nothing from it. Escaping those was rejected, since Hebrew, Arabic, and emoji are written
  with them, and which they are depends on the runner's Unicode data. So was escaping each `#`: `C#`
  and `#12` are ordinary names.
- **`repr` everywhere was rejected.** It leaves `##[`, cuts nothing, and doubles each backslash.
- **`::` is left as it is.** Each message opens with words of its own, and a name that is shown
  holds no line break, so none can open a line.
- **What holds it.** Six hostile names and a plain one were put in every such place, in 120 runs of
  the command. 78 showed one raw or at full length before, and none does now.
  `tests/security/test_message_names.py` keeps a run for each place, and
  `tests/unit/test_shown_names.py` the function's own cases.
- **What is left.** The JSON and the brief hold names as data, and the action writes both to files,
  not to its log. A workflow that prints either to its own log gives the runner what they hold.

## The time that the documents of a change take is bounded (2026-12-20)

A document has a budget of bytes, of nodes, and of depth, and had none of time, while a change may
hold 64 MiB of documents. Two things made a YAML file of 1 MB take far longer than others of its
size. The entry below left the first open.

Keys can be chosen to meet. Python looks for a number in a mapping at a place that its value alone
decides. Integers with the same remainder by `2**61 - 1` have the same one, so each new key is
compared with every key before it. Others meet later: where a place is taken, the next one tried is,
after a few steps, five times it plus one, so the keys of a mapping all go round one cycle of
places, and integers of eight digits are enough to fill a stretch of it and then to enter it where
it starts.

A long string can be set at many places. An alias takes a few characters and no memory to repeat
one, and comparing two revisions goes through the whole string at each place. A schema is compared
whole before each of its parts is, so nesting multiplies it again.

Each document below was analyzed against the same one with another value at its end. The seconds are
of processor time, for both.

| Document | Characters | Before | Now |
| --- | --- | --- | --- |
| 32,000 integer keys of one remainder | 961,905 | 10.8 | 2.9 |
| 87,380 integer keys of at most eight digits, all of different remainders | 642,843 | 14.8 | 5.5 |
| A string of 990 KB that aliases set in 88,741 places | 995,427 | 3.3 | refused, 0.4 |
| The same under 27 levels of `properties` | 993,405 | 41.4 | refused, 0.4 |
| The same under 30 levels of `items` | 992,166 | 89.5 | refused, 0.4 |
| The same as the values of a password's `enum` | 991,815 | 46.2 | refused, 0.4 |

- **A key that is a number or a date is read as its text (chosen).** The loader writes it as it
  composes the document, before any mapping is built. Where Python looks for a string is drawn anew
  in each process, so nobody can choose strings that meet, unless `PYTHONHASHSEED` sets it. Every
  key of a document was written as its text already, once it was read, so what is compared is the
  same, but for three things, which no real document below has. A mapping with the keys `1`, `1.0`,
  and `true`, which are three in YAML and one in Python, kept the last value alone, and now keeps
  all three. One that writes a key as a number, as a string, and as a number again, as `16`, `'16'`,
  and `0x10`, kept the value of the string, and now keeps the last. And the members of a `!!set`,
  which are keys, are text in the list it is read as.
- **Doing so for long integers alone was tried first, and rejected.** Those of fewer than 18
  characters have all different remainders, but for -1 and -2, so it ended the first kind of key and
  left the second.
- **A budget of integer keys was rejected.** The most in a mapping of a real document is 325, but a
  table of identifiers may well hold thousands, and the schema beside it would go unread. Text
  refuses none.
- **The characters that aliases repeat have a budget (chosen)**: 16,000,000 in a document, nearly
  twice what the largest file read can hold, counted where the nodes are. Comparing that much once
  takes less than a thousandth of a second. Of the real YAML documents below, 343 hold an alias, and
  theirs repeat 74,556 characters at most, and at most 4.3 times what the document holds. One past
  the budget is left unread, as one past any other is.
- **Sharing one string between the two revisions was rejected.** Python compares a string with
  itself at once, but two that differ at their end would still be gone through at each place.
- **All the documents share a deadline (chosen)**, 120 seconds of processor time, like those of
  `ast_diff/`: the budgets bound what one document takes, and nothing else bounds 64 MiB of them. As
  lists within lists, two characters a node, they would take some 18 minutes. It is asked at each
  node that is composed, and at each schema and each value that is compared.
- **Why 120.** Of 12,324 real commits that change a document, in 40 repositories, 99 percent change
  less than 1.9 million characters of YAML and TOML. The largest, moby's `6b2c8b9eb3`, changes 29
  million, in 36 versions of its API, and takes 27 seconds. 64 MiB at that rate take about a minute.
  Twice that leaves room for a slower machine, and the 20 seconds that `ast_diff/` has would stop
  moby's.
- **A budget of nodes for the whole change was rejected.** It would stop at the same node on every
  machine, which a deadline does not, but a node's time varies too much to bound it so. CPython 3.12
  keeps the frames of calls in chunks of 16 KiB, and where one ends inside a busy loop, each call
  there maps and unmaps memory. So the same document can take 17 times as long at one depth of the
  stack as at the next, nearly all of it in the system.
- **What the deadline stops is never silent.** A document that says it is an API schema is a finding
  of its own, as one that does not parse is, and so is each configuration file that the repository
  names, which are read first. Any other is omitted as `document_limit`, like those past the count
  or the bytes, with a warning that says how many: whether it was a schema cannot be told, so it is
  not counted as none. All of them truncate the analysis.
- **Real documents read as they did.** The histories of 45 repositories and the last commit of 35
  more hold 126,068 distinct YAML, JSON, and TOML documents of up to 1 MB, and a search of GitHub
  gave 2,209 files more. None reads otherwise, in its values, their types, or their order, and the
  same ones are left unread. The nine configurations of the tool itself at hand load as they did.
- **What it costs.** Reading a real YAML document takes 1.3 to 1.5 percent more instructions, and a
  JSON or a TOML one less than 1 percent more. moby's change takes 27.0 seconds where it took 26.7.
- **What holds it.** On 60,000 random documents, whose keys are numbers, dates, words, and aliases
  of them, what each version reads was compared with a model of its rule written apart, and the text
  that aliases repeat with that of the document with each alias written out. 44 other shapes of
  document were read at a quarter, at half, and at the whole of 400,000 characters, and none takes
  time that grows faster than its size. `tests/unit/test_schema_diff.py` reads keys of every kind
  and counts repeated text by hand, `tests/unit/test_document_deadline.py` stops a document at a
  node, a comparison at a value, and a change between two documents, and
  `tests/security/test_schema_inputs.py` and `tests/security/test_config_inputs.py` analyze a commit
  with a long string under aliases.
- **What is left.** One document's parse or copy is not interrupted, so the last one read may go
  seconds past the deadline. `tomllib` took memory that grows with the square of the parts of one
  dotted key, 1.0 GB for 16,000 parts in 32 KB, until the entry of 2026-12-23 above counted a TOML
  document before it is parsed.

## A YAML alias counts as all the nodes it stands for (2026-12-20)

An alias is written as one node and stands for all that the node it names holds.
`BoundedSafeLoader`, which documents share with the tool's own configuration, counted it as one, and
`load.py` counted the rest later, as it copied what had been read. By then PyYAML had written out
part of it. Up to 6.0.3, it copies the pairs of a mapping at each merge key that names it, as
`<<: *base` does, so levels of `<<: [*base, *base]` multiply, and as every copy holds the same key,
the mapping that comes out is small and no budget sees what it took. And it makes tuples of an
ordered map (`!!omap`) and of a list of pairs (`!!pairs`), which are no plain data, so the copy
wrote each as its text, with all that aliases repeat in it. Each document below was read with PyYAML
6.0.3, in a process of its own that could take 3 GB; the memory is the most it held, 33 to 39 MB of
it before the document is read.

| Document | Characters | Before | Now |
| --- | --- | --- | --- |
| Seven levels of ten merge keys | 471 | 3.0 s, 203 MB | refused, 34 MB |
| Nine levels of eleven merge keys | 646 | out of memory after 20 s | refused, 34 MB |
| The same, as the tool's own configuration | 646 | out of memory after 20 s | refused, 39 MB |
| A mapping that merges itself 40 times | 333 | out of memory after 20 s | refused, 39 MB |
| Eight levels of nine aliases in a list of pairs | 475 | 351 MB of text, 3.5 s, 1.0 GB | refused, 33 MB |
| 100 KB of binary data that aliases repeat 6,561 times | 100,234 | 2.5 s, 2.1 GB | read, 39 MB |

- **The loader counts it (chosen).** As it composes a document, before PyYAML copies anything, it
  keeps how many nodes each node with an anchor holds, and how many levels, and adds both at each
  alias of it. All that PyYAML and the code after it walk is then within the budgets: 200,000 nodes
  and 64 levels for a document, and 20,000 and 50 for the configuration. Each document refused above
  takes less than a hundredth of a second. The limit of 100 aliases stays.
- **A node that holds an alias of itself is refused.** It has no end, so no count of it is right,
  and PyYAML doubles a mapping's pairs at each merge key that names the mapping it is in. A document
  with one was unread already, as one nested too deep, unless a merge key or the text of a tuple hid
  it.
- **Counting what PyYAML copies was rejected.** It would take a version of our own of a private step
  of PyYAML's, `flatten_mapping`, and each other way to write out what aliases repeat, as the text
  of those tuples was, would need a count too.
- **Requiring PyYAML 6.0.4 was rejected.** That release and the next copy each pair once, so there
  the first four documents of the table cost nothing. The other two cost what they did, and under
  Hermes 1.0.7 the plugin reads with Hermes's own PyYAML, which its lock resolves to 6.0.3. The
  count holds with every release the package admits, 6.0.2 to 6.0.5 today.
- **Refusing merge keys was rejected.** Of the 320 real documents below that read with an alias, 100
  have one.
- **An ordered map, a list of pairs, and a set are read as lists**, the first two of the mappings
  they are written as, and the third of its members. Redaction reads no name in the text of a tuple,
  so `database: !!omap [password: hunter2]` was shown as `('password', 'hunter2')`, and the text of
  a set came in an order that changed with each run. In the tool's own configuration a set passed
  for a list of patterns, while the check that each pattern stays in the repository reads a list
  alone, so `../outside` went through; it is now refused there too. Reading a set as the mapping it
  is written as was tried first, and rejected: its members would be names of settings, which are
  shown as they are, and one such as `password=hunter2` would be too.
- **What JSON has no form for is written as text once.** Binary data, a date, and a key that is no
  string are compared by their text, which the copy made again at each of their places.
- **Real documents read as they did.** The histories of 45 repositories and the last commit of 35
  more hold 126,064 distinct YAML, JSON, and TOML documents of up to 1 MB. 320 read with an alias,
  100 of them with a merge key; 3 hold binary data, and none an ordered map, a list of pairs, or a
  set. The one that its aliases make largest counts 11,938 nodes, 6 percent of the budget. None
  reads otherwise for this change, and the 2 that hold a node within itself were unread before, as
  too deep.
- **What holds it.** On 83,000 random documents, the loader's counts were compared with those of the
  same document with each alias written out, and what it reads, the three collections above aside,
  with what it read before. `tests/unit/test_schema_diff.py` has small documents counted by hand,
  and `tests/unit/test_config.py`, `tests/security/test_schema_inputs.py`, and
  `tests/security/test_config_inputs.py` read the hostile ones.
- **What it costs.** Together with the change of the entry below, and on nine real files, reading a
  YAML one takes up to 1.9 percent more instructions, a TOML one up to 2.5, and a JSON one, the
  quickest to read, up to 49: 4.4 million for a file of 862 KB, nearly all to search it for the
  escape of a half, which takes about a millisecond.
- **What is left.** A budget of nodes bounds the memory a document takes, and not its time: 30,000
  integer keys with the same hash, a document of 865 KB, took 4.5 seconds to read, where as many
  others take 1. The entry above bounds that. It bounds the text that aliases repeat too, so the
  last document of the table is now refused.

## Half of a surrogate pair is shown as its escape (2026-12-20)

JSON and a double-quoted string of YAML can write a character past `U+FFFF` as two escapes, the
halves of a surrogate pair: `"\ud83d\ude80"` is a rocket. Python also reads a half alone, as a text
cut in the middle of an emoji leaves it, and UTF-8 does not write one. So an API schema with a half
in a path, a parameter's name, a default, an `enum`, or a property's name ended the analysis with a
`configuration_error` that blamed the tool's arguments, and a configuration file with one in a key
or a value ended the command in a traceback, with no report on the rest of the change. PyYAML does
not join the two halves of a pair, as JSON's decoder does, so a whole rocket did the same in a YAML
document.

- **How many there are.** Of the files that GitHub's code search lists for `ud83d`, 2,209 could be
  fetched: 1,303 in YAML, and 906 in JSON that name OpenAPI or Swagger. Of those in YAML, 194, in
  114 repositories, hold halves as PyYAML reads them: in 177 each stands beside its other, as in a
  title, an example, or a pattern of 4 API schemas, and in 17 one is alone. 3 of those in JSON hold
  one alone. So do 7 of the 126,064 documents that the entry above counts, the test data of two
  projects.
- **The escape is shown (chosen).** The copy that `load.py` makes of a document joins the two halves
  of a pair into their character, and writes a half alone as its escape, `\ud83d`. Every string
  after the copy is then one that UTF-8 writes, so nothing that redacts, validates, or prints one
  has to know of halves. The rest of the document is compared, and the reader sees what the file
  holds.
- **Leaving the document unread was rejected.** So it is with an integer that Python does not write,
  which no real document holds. Real ones hold pairs and halves, and one cut emoji in an example
  would hide every other change of its schema.
- **The replacement character, `U+FFFD`, was rejected.** Two different halves would read alike, and
  the reader could not find in the file what the report shows.
- **Escaping a half where each string is written was rejected.** A half would still reach the
  models, which refuse it, and each new place that writes a string would need the case.
- **What it gives up.** A string that holds the escape's own text, `"\\ud83d"`, reads as the half
  does, so a change from one to the other is not seen. A value is shown as its JSON, which doubles
  the backslash, `"sale\\ud83d"`, and a name is not.
- **An escape past the last character**, such as `"\UFFFFFFFF"` in YAML, raised an error that
  nothing caught, so the analysis ended in an `internal_error`. It now leaves its document unread,
  as one that does not parse, and is a `configuration_error` in the tool's own configuration.
- **What holds it.** 38 values, hostile or odd, 7 of them with halves and one with that escape, were
  each put at 40 places of a schema, and the document compared with a plain one both ways and with
  itself changed elsewhere, as a schema and as a configuration file. 240 of those 9,120 comparisons
  raised an error, and 38 whole analyses, each of 40 such documents, all ended in one; none does
  now. `tests/security/test_schema_inputs.py` and `tests/security/test_config_inputs.py` analyze a
  commit with a half at each place that ended in an error, and `tests/unit/test_schema_diff.py`
  reads pairs and halves in both formats.

## An integer that Python does not write leaves its document unread (2026-12-19)

Python turns an integer into decimal text, or reads one from it, only up to 4,300 digits, since
either takes time that grows with the square of their number, and past that it raises `ValueError`.
It reads one of any length in hexadecimal, octal, or binary, where the time grows with the length.
So a YAML or a TOML document can hold an integer that Python reads and does not write. In a schema
of 4 KB, `default: 0x` and 4,000 digits more ended the analysis where a delta showed it, and so did
a parameter named by such an integer, and a value of a configuration file: `internal_error`, with no
finding on the code changed beside it and no word of which file it was. In a JSON document, and as a
key of a mapping, it already left the document unread.

- **The document is left unread.** `load.py` copies what a document holds under a node and a depth
  budget, and that copy now refuses an integer of more than 4,300 digits too, or of more than this
  process writes where it sets fewer (`PYTHONINTMAXSTRDIGITS`). It compares the integer with ten to
  that power, and writes nothing. Every place that shows a value is after the copy, so none has to
  know of it, and the finding, the count, and the warning are those of any unread document.
- **Showing the integer in hexadecimal was rejected.** The rest of the document would still be
  compared, but the integer would then read as a string of the same characters does, each place that
  writes a value would need the case, and no real document counted below has such an integer.
- **What else ended the analysis there.** PyYAML raises whatever error the conversion of a scalar
  does: `KeyError` for `!!bool maybe`, `IndexError` for `!!int ''`, `AttributeError` for
  `!!timestamp noon`, and `OverflowError` for a number in base 60 of more than 174 places and a
  fraction. Both readers of YAML, that of documents and that of the tool's own configuration, now
  take each as they take a YAML error. In that configuration they were an `internal_error`, as a
  date of month 13 and an integer of 5,000 decimal digits were, and all are now a
  `configuration_error`.
- **Base 60.** YAML 1.1 reads `1:30:45` as 5,445, and PyYAML multiplies and adds an ever longer
  integer for each place: 2.2 seconds of processor time for one of 200 KB, 8.6 for 400 KB, and 76
  for 1 MB, the most `rules.max_file_bytes` allows by default. The loader refuses an integer of more
  than 20,000 characters as it composes the document, before any is read. One of 4,300 digits has
  14,287 in binary, its longest notation. That 1 MB now takes 0.3 seconds, and the same length as 50
  integers of 19,999 characters, the slowest document tried, 1.4.
- **The JSON files an operator names.** An integer of 5,000 digits in a baseline, in an analysis
  read for skeletons, or in a coverage report was an `internal_error`, as a coverage report nested
  100,000 deep was. Each is now the code its reader has for a file that is not valid JSON.
- **What changes.** A YAML or TOML document with such an integer where no delta showed it was
  compared, and is now unread, as a JSON one was. No real one is known: of the 80,831 distinct
  documents of up to 1 MB in the histories of 28 public repositories and 17 of the author's, the
  longest integer has 20 digits, 7 hold one of more than 19, and none reads otherwise than before.
- **What holds it.** 31 values, hostile or odd, were each put at 40 places of a schema, and the
  document compared with a plain one both ways and with itself changed elsewhere, as a schema and as
  a configuration file: 1,805 of those 7,440 comparisons raised an error, and none does now.
  `tests/security/test_schema_inputs.py` and `tests/security/test_config_inputs.py` analyze a commit
  with such a value, and `tests/unit/test_schema_diff.py` reads the longest integer allowed and
  refuses the next in each notation, also where the process sets another limit.
- **What it costs.** Of nine real files, reading a YAML one takes up to 0.2 percent more
  instructions, a TOML one up to 2.2, and a JSON one, the quickest to read, up to 11.2: 0.9 million
  for a file of 34 KB, a fraction of a millisecond.
- **What was left.** Two more ways a document could end an analysis were cases of their own, which
  the two entries above close: aliases that PyYAML multiplies itself, in merge keys and in pairs,
  before the node budget counts what they make, and a string with half of a surrogate pair, which
  UTF-8 does not write.

## A string of a document is read by itself for secrets too (2026-12-19)

What an analysis shows of an API schema or a configuration file is its JSON, which escapes the
quotes, the line breaks, and the backslashes of each string. The patterns of `redact_text` read no
name and no value past an escape. In `"Send {\"password\": \"hunter2\"} first."`, a description with
a JSON example, a backslash stands between the name and its quote. In `"First:\npassword: hunter2"`
the letter of the line break makes the name `npassword`, and what follows a line break is missed the
same way when it is a `Basic` credential, a GitHub token, or a web token. So a secret that a string
gives its name reached the brief, the JSON, and a model's input, though `redact_text` hides it in
the string itself. Of `"set password = \"purple tiger\" here"` it took `\"purple` and left the rest.

- **How many there are.** In 8,947 public API schemas and configuration files, with 6.1 million
  values and 10.1 million keys, 381 strings show a word so, 304 of them distinct, in 110 files. The
  entry of 2026-12-18 on a string that its line leaves open counts 325 distinct ones: in 25 it took
  a backslash of the string itself and the letter after it, as in `C:\temp`, for an escape of the
  JSON, and it left out the 4 that hold no quote. Of the 304, 284 hold both a quote and a line
  break, 16 a quote alone, and 4 a line break alone. Most are commands and JSON examples whose
  secret is a placeholder. In 15 it reads as a real one, such as the web token of an example or a
  `Basic` credential in a description.
- **The ways weighed**, on those 304 strings, on 24,000 random documents, whose strings hold the
  pieces of every pattern and JSON examples escaped once or more, and on one real document in ten:

  | Way | Real strings closed | Random strings that still show a secret | Random documents withheld whole that were not | Instructions, API schemas | Instructions, configuration |
  | --- | --- | --- | --- | --- | --- |
  | The patterns read past an escape | 294 | 352 | 277 | +4.6% | +5.4% |
  | Each string is redacted before its JSON is written | 304 | 26 | 961 | +18.4% | +7.9% |
  | Each string with an escape is read by itself, and its secrets are redacted where they stand (chosen) | 304 | 1 | 0 | +5.8% | +3.9% |
  | Every string is read so | 304 | 0 | 0 | +77.6% | +32.8% |

  - Taught to read the backslashes before a quote, the patterns still miss what follows a line
    break, a `Basic` credential or a web token, and they redact what is no secret, as the rest of a
    sentence after a quoted `"apikey:"`. They also read Python code, where `\"` closes no string.
  - A string redacted first changes the text that the patterns then read as a whole, where they no
    longer find what they did. So the check that withholds a value whole, where they read it one way
    in the document's own text and another in what is shown, fails far more often.
- **What is redacted now** is what the patterns take in the whole text, as before, and what they
  take in each string that holds an escape, read as the document means it. `secret_spans` of
  `path_policy.py` tells where each secret stands that `redact_text` redacts, and
  `schema_diff/withheld.py` follows it to the characters that write it in the JSON. One mark stands
  for those that overlap, and the rest of the string is shown, and escaped, as it was. A string that
  escapes quotes of its own, as `curl -d "{\"password\": \"x\"}"` does, is read once more without
  the backslashes before them. Seven distinct real strings need that, and none needs more.
- **Nothing that was redacted is shown.** The whole text is read as it was, before any string is,
  and what the strings tell is only added to it. So no word comes back, and the check that withholds
  a value whole has the same two texts to compare. A secret found after others are redacted can hold
  their marks, as that of `Authorization: str = 'x y'` does, so each character read is followed back
  to what it stands for. A first version put one character in place of each secret instead. The
  patterns read `[REDACTED]` there as they read a type, and without it they showed `'x y'`.
- **A string without an escape is not read by itself.** The JSON writes it as it is, and of 5.9
  million such values and 10.1 million such keys none shows a word that redaction hides in the
  string itself. Reading them too costs what the table's last line says. The one random string left
  is of this kind, and it is the only one in 240,000 documents: an apostrophe in it pairs with
  another string's, as it did before.
- **An enumeration keeps its obligations.** Two values that differ in their secrets alone now read
  alike, and a mark can take more room than its secret, so a list that fitted in the 300 characters
  shown can be cut. Either would leave a scenario nothing to name, where it asked for the value that
  the list lost and for the one that it gained. So the delta tells them, as it does for an `enum`
  under a sensitive name, each as it is shown, from the list as far as it is read, 1,200 characters.
- **What changes in real documents.** With each document of the public repositories added whole and
  removed whole, and each part of it shown by itself, 25 of 1,743,224 texts change, 11 distinct ones
  in 11 files. Five lose what a name is given: the password of an AWS example, an API key, a token,
  the `$(cat /run/secrets/…)` of a `--password=`, and, after an empty `password:` in a YAML text,
  the next name, which `redact_text` takes in the text itself. Three lose an empty string, and three
  the bracket that was left after a mark. None shows a word more, except where a mark shorter than
  its secret lets more of the text fit in 300 characters. The last 60 commits here and the 210
  benchmark cases analyze alike.
- **Fuzzed.** Of 240,000 random documents, cut at 1,200 characters as real ones are, 88,812 showed a
  marker that its own string hides, and now the one above does. The check names a second, where two
  markers cut short read alike. None shows a marker that was hidden, hides one that no reading hides
  by itself, or is withheld whole where it was not. `redact_text` gives what it gave for 80,000
  random texts, for 111,109 texts of real Python, and for the 65 hostile ones. Of 15,000 random
  pairs of documents, with 74,172 findings, none loses a finding or an obligation, and 282 findings
  now name the values of an `enum`, where one obligation asked to verify "the values".
- **What holds it.** `tests/unit/test_schema_withheld.py` reads each form alone, in a description,
  in a list, and in a key, and the strings that must stay shown.
  `tests/security/test_secret_literals.py` follows seven documents from a commit to all that an
  analysis gives, with the secret in a description, an example, a default, a constant, an
  enumeration, a security scheme, and a setting, and each fails on `b882fb3`.
  `tests/security/test_redaction_inputs.py` fuzzes documents cut where real ones are, checks that
  `secret_spans` stands where `redact_text` redacts, and bounds the memory and the time that hostile
  strings take.
- **What it costs.** The same patterns read each string, so the time is linear too, and a value is
  read no further than its 1,200 characters. Comparing two documents with 500 changes takes the
  instructions it took when no string holds an escape, and from 1.55 to 3.96 times as many when
  every one does: at most 1.2 seconds of the processor's time, where it took 0.3. With a JSON
  example in each description it takes 0.25 seconds, where it took 0.10. `redact_text` itself takes
  0.7% more instructions on the files of the 35 projects, and no more on their lines.
- **What stays as it was.** The patterns read code and prose with their escapes, as before. Of
  21,592 string constants of Python with a sensitive word and an escape, 136 show, as Python writes
  them, a word that redaction hides in the string itself. So do 6 of 5,212 lines of code and 15 of
  6,831 lines of prose. Of the constants 132 are texts of production code over several lines, most
  of them docstrings, and what they show is the description of a parameter or an example's token.
  Within a string, a list under a sensitive name shows its second item, as `redact_text` leaves it.
  And a string left open that starts within a value, as in `password = Secret('purple tiger`, goes
  as far as its first blank still.
## A parameter's key and a value of names alone copy nothing aliases repeat (2026-12-19)

The entry below, "An API schema's places are written as far as a place is read", left two shapes of
an API schema whose memory grew with a name's or a value's length times what repeats it, and an
alias repeats a value without repeating its text. `schema_diff/compare.py` matched each parameter of
an operation across revisions by the text of where it goes and its name, `query limit`, written for
each operation on each side, so a YAML schema of 502 KB whose aliases give the 720 operations of 90
paths a parameter whose `in` holds 500,000 characters took 721 MB and 0.7 seconds to compare with
nothing changed. `schema_diff/deltas.py` wrote a value that holds names alone, as what an operation
requires of its callers does, whole as JSON before it cut it to the 1,200 characters redaction
reads, so a security requirement whose aliases repeat a scope of 100,000 characters 10,000 times,
in 100 KB, took 2.0 GB and 7.6 seconds. A pull request could end a CI runner or the MCP server's
process this way.

- **A parameter is matched by the strings its document holds.** Its key is now the pair of where it
  goes and its name, `("query", "limit")`, or `("$ref", …)` for the `$ref` that stands for one, as
  the strings themselves: an alias shares one string among the operations it gives a parameter, so
  a key costs a pair of references however long they are. Its place, `parameter query limit`, is
  written from the two as far as a place is read, 1,200 characters, as it was.
- **What is no string is written as far as a place is read.** An `in`, a `name`, or a `$ref` that
  holds a list or a mapping was written as `f"{value}"` writes it, and aliases can make that far
  longer than the document: a list that repeats a string of 100,000 characters 1,000 times writes
  100 MB. Such a value is now written a part at a time, as Python would write it, as far as the
  1,200 characters a place reads of a key, and so is each string within it: written whole for each
  of the 15,480 parameters that aliases can give the operations of a schema of 902 KB, one string of
  900,000 characters takes 28 seconds in a list, and 57 as the key of a mapping. A document's
  operations share one copy of each such text, since one for each took 123 MB in a schema of 489 KB
  whose aliases give 120 operations 400 parameters, where it now takes 10 MB. Two such values that
  read alike that far are one parameter. A number, `null`, or a boolean is written as it was.
- **A value of names alone is written as every other value is.** Every other value a delta shows was
  already written a part at a time, as far as is read of it (`withheld.redacted_json`), and nothing
  on the way to a value of names alone is withheld. It now goes the same way, on
  `withheld.NAMES_ALONE`, a way on which nothing is: the same JSON, with its keys sorted and the
  same separators and characters, written a part at a time and redacted as it was.
- **A configuration file was not affected.** Every value it shows is on a way, and so was already
  written a part at a time, and its keys are compared in a tree of their names: the security
  requirement's 100 KB, read as a configuration file, takes 0.1 MB to compare, and a key of 200,000
  characters that aliases set above 810 values 2.3 MB, as before.
- **Cutting the key as a place is cut was rejected.** It bounds the memory, but two parameters whose
  `in` or `name` differ only past 1,200 characters would be one, and a parameter renamed there,
  which was one removed and one added, would go unreported. Only what is no string is cut there: its
  text can be far longer than its document, and no parameter counted below is a list or a mapping.
  Keeping one key for each string that aliases repeat was rejected too: a long `in` that aliases
  give many parameters of other names would still be copied once for each name.
- **What changes.** A pair tells apart what one text joined: a parameter with `in: "query a"` and
  `name: b` was one with a parameter of the same operation with `in: query` and `name: "a b"`, and
  the later of the two hid the other. A pair also sorts apart from its text where an `in` holds a
  blank or a character below it, such as a tab, as one that is a list or a mapping does once
  written, and there an operation's parameters may come in another order, and their evidence IDs
  with them. And two parameters whose `in`, `name`, or `$ref` is no string, and reads the same as
  far as 1,200 characters, are one where they were two. No schema in the histories below has such a
  parameter: of 1.1 million counted, on both sides of each pair, none has an `in` that holds a blank
  or a character below it, and none an `in`, a `name`, or a `$ref` that is a list or a mapping.
  Thirty have no `in`, which is written `None`, as it was.
- **What is the same.** Every revision of an API schema under 1 MB in the histories of 24 public
  repositories was compared with the one before it, or with nothing where it is the first one
  cloned, both ways, by the old code and the new: 11,816 pairs of 6,796 files and 727,615 changes,
  860 of them to parameters and 13,814 to security, with every field of every change, its metadata
  included, and their order the same, and the 90 comparisons that stop at 500 changes stop at the
  same one. Read as configuration files, those pairs and 57,354 more of YAML, JSON, and TOML files,
  of 28 public repositories, and 9,261 of 17 of the author's, give the same too. Of 24,000
  comparisons of random documents, the 13,784 that have no `in` with a blank or a character below it
  give the same changes, and 22 of the other 10,216 give them in another order; as configuration
  files, all give the same. `tests/unit/test_schema_withheld.py` compares the text of a value of
  names alone with the JSON written whole, and `tests/unit/test_schema_diff.py` keys parameters
  whose `in` or `name` is no string, or holds a blank, and writes no string of them whole.
- **What holds it.** `tests/security/test_schema_inputs.py` bounds under 10 MB a whole analysis of
  three schemas: of 22 KB, whose aliases give 720 operations a parameter whose `in` holds 20,000
  characters, which took 32 MB and takes 3 MB; of 3 KB, whose aliases give 160 operations 40
  parameters whose `in` is a list that holds a string of 1,200 characters, 20 MB and now 5 MB, most
  of it for the document itself; and of 10 KB, whose aliases repeat a scope of 10,000 characters
  1,000 times in a security requirement, 20 MB and now 0.2 MB. They are small because PyYAML reads a
  long string a character at a time, which takes seconds once memory and coverage are traced, and a
  test has 30 on CI's slowest leg too.
- **What it costs.** The 502 KB schema takes 0.8 MB and 0.02 seconds to compare, and the 100 KB one
  0.1 MB and under 0.01 seconds. The worst schema tried, the 902 KB one with the string itself as
  the `in` of its 15,480 parameters, takes 3.6 MB and 1.9 seconds, spent in comparing the string of
  one revision with the other's, where the old code runs out of 4 GB. A key that is a pair costs a
  little more to make, hash, and compare than a text: up to eight of the largest changes of each of
  nine of those repositories, 64 of 21 MB, take 0.9 percent more instructions to compare, those of
  OpenAPI schemas 2.6 percent, those of JSON Schemas the same, and none more than 4.6 percent.
- **What was left.** A YAML or TOML integer of more digits than Python writes in decimal, 4,300,
  still ended the analysis where a delta showed it or a parameter was named by it. "An integer that
  Python does not write leaves its document unread" (2026-12-19), above, closes it.

## A string that its line leaves open is redacted whatever follows its quote (2026-12-18)

"A literal beside a sensitive name is redacted whole" (2026-12-16) reads a string that nothing
closes as far as its line, since a line that no test ran is quoted on its own, but only where a word
or a backslash follows its quotes. Where a blank or a sign does, the value was read as far as its
first blank, which can be the one right after the quote: `password = ' purple tiger` gave
`password = [REDACTED] purple tiger`, and `token: " zq1x aaa` gave `token: [REDACTED] zq1x aaa`. Two
places took the rest to the brief, the JSON, and a model's input:

- a line of a text over several lines, which an obligation quotes on its own where no test ran it:
  one that says `password = ' …` in a help text, or the first line of
  `client.help = """ password = ' …`. The syntax tree withholds what a sensitive name is given, and
  this is a text that `help` is given;
- a value of an API schema or a configuration file where what is shown of it stops, 1,200 characters
  in. After a withheld `password` of 2,000 characters, the `token_type` of
  `{"password": "…", "token_type": " zq1x …"}` showed `zq1x`. A `token_type` tells no secret, so it
  is not withheld, but the patterns redact what such a name is given.

- **Why a word was asked for.** The quote after a label can close a string, not open one. In
  `assert 'token=' in url` it closes the string that holds the label, and nothing after it is the
  label's. A prompt or a message ends so too, with a blank before its closing quote:
  `prompt='Password: '`, `"Confirm Password: " in result.output`. A word after the quote kept those
  as they were, and lost the values that start with a blank.
- **What is redacted now** is a string that nothing closes on its line, whatever follows its quotes,
  unless its quote closes the string that holds the label. The label's line is read from its start,
  string by string, each as far as its own closing quote, and a quote right after a letter, as in
  `don't` or `users'`, opens none. Then:
  - where the label is in no string, or in one that closed before the value, the value goes as far
    as its line: `x = 'a'; password = ' …`;
  - where the value's quote is the one that closes the label's string, the quote alone is redacted,
    as before: `'token=' in url`, `prompt='Password: '`;
  - where the label's string is of the other kind and closes later on the line, the value goes as
    far as that string's closing quote: `"if password == ' a b" + c`. Read to the line's end, as
    first written, it took that quote and what follows it in what a document shows, where the
    patterns do not take it in the document's own text. The check that withholds a value whole where
    the two disagree then passed where it had failed, and 30 of 19,000 random documents showed a
    marker that had been withheld with the rest. Now one does: the value of a key that tells no
    secret, which the patterns leave in the document's own text too.

  Names in camel case are searched for apart from the others ("A name in camel case is sensitive
  where its last word is", below), and their values are read so as well, `dbPassword = ' …`. So is
  what a sensitive name is compared with where no blank follows the signs: of `password==' …` the
  label takes the first sign, and the value, read from the second, went as far as its first blank
  even where a word follows the quote, `password=='purple tiger`.
- **The rules weighed**, on `68203c4`, before names in camel case were read, and on the Python files
  of 35 public projects, the standard library, and the installed packages. In 7,361 production
  files, 169 lines and 65 statements over several lines give a sensitive name a value that starts
  with a quote that no word follows, and in 2,648 test files 99 lines and 28 statements do. What
  each rule redacts there that the patterns did not:

  | Rule | Production lines | Production statements | Test lines | Test statements |
  | --- | --- | --- | --- | --- |
  | Any quote opens a string as far as its line | 10 | 2 | 16 | 0 |
  | A quote that a blank precedes opens one | 6 | 0 | 1 | 0 |
  | The quotes of its kind before it on its line are even | 0 | 0 | 0 | 0 |
  | The line's strings, read from its start (chosen) | 0 | 0 | 0 | 0 |

  Each text that the first two redact is a quote that closes the string of its label, as
  `assert "access_token=" in rv.location` or `def unix_getpass(prompt='Password: ', stream=None):`,
  and they would hide code that a finding rests on. The last two agree on those files, and the
  strings of the line also tell an apostrophe from a quote, and where the label's string ends.
- **What changes**, against `9552f8f`, on those files and wider ones: the same projects' Markdown,
  reStructuredText, and text files, and 20 public repositories at their heads, among them the
  OpenAPI directory of APIs.guru, SchemaStore, Airflow, GitLab, and Keycloak.
  - Of 150,824 lines of production Python with a sensitive word, in 13,695 files, one more is
    redacted: the first line of mypy's `JUNIT_TESTCASE_PASS_TEMPLATE: Final = """  <testcase …`, a
    template whose string opens with blanks. None of their 29,122 statements over several lines is,
    nor any of the 99,814 lines and 21,535 statements of 8,020 test files, nor of the 167,904 lines
    of 17,170 Markdown, reStructuredText, and text files.
  - None of the 1,562,329 texts of 5,610 API schemas is, nor of the 176,442 of 3,276 configuration
    files: each document added whole and removed whole, and each part of it shown by itself, as
    `deltas.shown` writes them.
  - The 270 analyses of 60 commits here, up to `9c7a0bd`, and of the 210 benchmark cases give the
    same findings, obligations, and texts, and send a model the same.
- **What holds it.** The new reading only adds what it takes to what the others took, so
  `redact_text` shows nothing that was redacted: of 80,000 texts of random pieces of every pattern,
  names in camel case among them, 2,879 are redacted otherwise, and none shows a word more. A
  document is another matter. Where the patterns read a value one way in the document's own text and
  another in what is shown, the value is withheld whole, and the new reading makes the two agree
  more often; the value is then shown as they leave it. Of 19,000 random documents, read and cut as
  `deltas.shown` does, 245 show a word more, each one that the patterns leave in the document's own
  text: in 241 the name of the place itself, as the `token` of a place `token='}orange` whose value
  is withheld, and in 4 what they leave of a value that was withheld whole or cut sooner. No word
  that they redact in the document's own text is shown.
  `test_a_place_is_shown_as_the_patterns_leave_it_where_its_value_is_not` pinned that place withheld
  whole; it now shows `token=[REDACTED]`, and another place holds the value withheld whole.
  `tests/unit/test_path_policy.py` holds each form redacted now and each quote that closes its
  label's string, and `tests/unit/test_schema_withheld.py` a value cut short.
  `tests/security/test_secret_literals.py` follows three forms from a commit to all that an analysis
  gives: a line of a help text that no test ran, the first line of one, and a document's value cut
  short. Each test of a form redacted now fails on `9552f8f`.
- **Time and memory.** The search that reads a value tells a string left open too, so a value that
  holds none takes no other search. A label's line is read only for a value that its line leaves
  open, and a line leaves few: a value's quote follows no backslash, so it closes any string of its
  kind that opens before it on the line, and only a triple quote can be left open besides. The
  line's start is looked for in the text with every line ended by a newline. Looked for in the text
  as it is, where either of two marks can end a line, a text with one kind alone is read back to its
  start for the other: 4.8 million characters of `password = ' x` lines took 94 billion instructions
  so, where they take 27 now, and the gap grew with the text.
- **Where the code is.** With tracemalloc and branch coverage on, an allocation costs more the later
  it is in its function, since its line is looked for from the function's start. The gate and CI
  timed the hostile texts with both through `9552f8f`; they now measure their memory so, and time
  them apart, with neither. Written among the other readings, this one made `pass=a ` over and over,
  a hostile text of before, take 1.36 times the instructions it took with both, and pass its 5
  seconds of the processor's time on a loaded machine. So the strings of a line are read in a
  function of their own, and the secrets are found in one function and redacted in another. That
  text now takes 0.84 times what it took, and the hostile texts together 1.03 times.
- **What it costs.** `tests/security/test_redaction_inputs.py` holds eleven new hostile texts, on
  each of which the instructions of `redact_text` grow 2.00 and 4.00 times with twice and four times
  the text, and are 0.88 to 1.47 times those of `9552f8f`. On the 35 projects' Python files
  redaction takes 0.1% more instructions, 0.7% more on their 92,507 lines with a sensitive word, and
  0.2% more on their 14,445 statements over several lines, all redacted as `9552f8f` does. No
  quantifier is possessive, and seven Python versions from 3.11.1 to 3.14.6 redact 191,109 texts
  alike: the random ones and those of the projects.
- **What stays as it was.** A value whose quote closes a string that a quote after a blank opened,
  as an apostrophe can: in `the '90s password = ' …`, `'90s password = '` reads as one string, and
  the quote alone is redacted. A string that closes on its line ends where Python ends it, so
  `password: ' the user's key` redacts `' the user'`, as before. A string left open that starts
  within the value, as in `password = Secret('purple tiger`, goes as far as its first blank: none of
  the 92,507 lines and 14,445 statements holds one. And no pattern reads a string between escaped
  quotes, as a document's own text writes one within another. Of
  `"set password = \"purple tiger\" here"` only `\"purple` is redacted, and of
  `"{\"password\": \"hunter2\"}"`, an example in a description, nothing is, though in the strings
  themselves both values are. In 8,947 public API schemas and configuration files, 325 distinct
  strings show a word so. "A string of a document is read by itself for secrets too" (2026-12-19)
  closes this last one, and corrects the count to 304.

## An API schema's places are written as far as a place is read (2026-12-18)

`schema_diff/compare.py` records up to 500 changes of an API schema, and each kept its whole place,
the `location` that redaction and the shown text read, and the path of property names down to the
change, the JSON `pointer` that a scenario quotes as the field a test sends or reads. A place
repeats every key above it, so a long name was kept once for each change below it. One property name
of 400,000 characters above 5,000 properties whose type changed, a JSON Schema of 549 KB, took
402 MB and 2.4 seconds to compare, and one of 1 MB took 903 MB. A parameter's name did the same to
the changes in its schema: 400,000 characters above 5,000 properties took 203 MB. An alias repeats a
name without repeating its text, so a YAML schema of 35 KB that sets a name of 20,000 characters at
each of 26 levels above 600 properties took 529 MB, and a whole analysis of it 536 MB. Building each
property's path also copied the whole path above it, even where nothing changed, so a schema of
958 KB whose 9,000 properties under a name of 500,000 characters changed only their descriptions
took 4.9 seconds. A pull request could end a CI runner or the MCP server's process this way.

- **Each name is written as far as a place is read.** Redaction (`withheld.Way`) and the shown text
  read the first 1,200 characters of a place (`withheld.MAX_READ_CHARS`), and a scenario quotes 120
  characters of one. A property's, a parameter's, a media type's, a response's, and a security
  scheme's name, and an unknown keyword, are written into a place that far. The symbol is cut at
  200 characters, as it was.
- **A path keeps the start of its parent's and of its own name.** The path down to a property is cut
  as it is built: its parent's path as far as a place is read, then the property's own name as far.
  The start says where the property sits, which a scenario quotes as the field a test sends or
  reads, and the end is the property's own name, which a scenario takes off its place to say what
  the property sits in. A place then holds a few such cuts however long or deep the names above it,
  and building a property's path copies no more than that.
- **A name that opens a place keeps its start past its blanks too.** A place that ends with a
  keyword is written without the blanks it opens with, so where a path or a keyword opens it,
  redaction reads the 1,200 characters after them: a property named with 2,000 blanks and
  `password` has its `default` withheld. Such a name keeps as many again past its blanks, and
  redaction reads them still.
- **Cutting each place as a change is recorded was rejected.** It bounds what the changes keep, but
  each place and each property's path would still be built whole: the 958 KB schema whose
  descriptions alone changed would still take 4.9 seconds. Keeping only a path's start would lose
  its last name, which says where in its place a property sits.
- **What is the same.** Every place keeps its first 1,200 characters, with and without the blanks it
  opens with, so redaction and the shown text read what they read. A scenario quotes a place, a
  path, or a keyword with its blanks collapsed, as far as 120 characters, so it quotes the same of
  every name of up to 1,200 characters, and of a longer one where those hold what it quotes. A
  longer name that is mostly blanks there, or that holds a dot only past them, which a scenario took
  for a level, is read as its first 1,200 characters. No place or path reaches the JSON output or a
  model's input, and evidence IDs follow the order of the changes, which does not change. Every
  revision of an API schema under 1 MB in the histories of 24 public repositories was compared with
  the one before it, or with nothing where it is the first one cloned, both ways, by the old code
  and the new: 11,788 pairs of 6,792 files and 727,113 changes, with every field of every
  change, its metadata included, and their order the same, and the 90 comparisons that stop at 500
  changes stop at the same one. No place or path in them is longer than 92 characters, so none was
  cut.
  `tests/unit/test_schema_diff.py` compares the two ways on a JSON Schema and an OpenAPI document
  with long names at each place a name is written, the old way being the new with no bound, and
  `tests/security/test_schema_inputs.py` bounds a whole analysis of the 549 KB and the 35 KB schemas
  under 40 MB, where they took 407 MB and 536 MB.
- **What it costs.** The 549 KB schema takes 1.8 MB and 0.03 seconds to compare, the 1 MB one
  1.8 MB, the parameter's 2.0 MB, the 35 KB one 1.9 MB and 0.01 seconds, and the 958 KB one
  0.04 seconds. Real schemas cost what they did but for a call or two more for each property: the
  eight largest revisions of each of nine of the repositories above, 72 of 32 MB, take 1.2 percent
  more instructions to compare, and none more than 6.5 percent.
- **What was left** is fixed. Two shapes outside the places took memory that grew with a name's or
  a value's length times what repeats it. A parameter was matched across revisions by a key of
  where it goes and its name, written for each operation, so a YAML schema of 502 KB whose aliases
  give 720 operations a parameter whose `in` holds 500,000 characters took 721 MB with nothing
  changed. A value that holds names alone, as a security requirement does, was written whole as
  JSON before it was cut, so one whose aliases repeat a scope of 100,000 characters 10,000 times,
  in 100 KB, took 2.0 GB. Neither copies what aliases repeat now: see "A parameter's key and a value
  of names alone copy nothing aliases repeat" (2026-12-19).

## A name in camel case is sensitive where its last word is (2026-12-18)

The patterns tell a sensitive name by a word that starts it or follows a `_` or a `-`. `db_password`
has one, and so do `apiKey`, `accessToken`, `clientSecret`, and `authToken`, whose words may be
written without either. A sensitive word after a small letter did not count, so `dbPassword = '…'`,
`refreshToken: '…'`, and `os.getenv('adminPassword', '…')` reached the brief, the JSON, and what a
model is sent as they were written, from Python code and from an API schema or a configuration file
alike.

- **What is redacted now** is what a name in camel case is given where its last word is sensitive:
  `dbPassword`, `DbPassword`, `adminPassword`, `refreshToken`, `webhookSecret`, `sshPrivateKey`,
  `openaiApiKey`, `awsCredentials`, `proxyAuthorization`. A word starts at a capital after a small
  letter or a digit, or at the last capital of a run that a small letter follows, so `DBPassword`
  and `githubAPIToken` are such names too. Each form in which the patterns redact what
  `db_password` is given holds for them: an assignment, an annotation, a key, a keyword, a
  comparison, and what a lookup falls back on. In Python code the syntax tree tells them as well,
  and in a document the names on the way to a value.
- **What stays shown.** Where another word follows the sensitive one, the name says something of a
  secret and holds none: `tokenUrl`, `authorizationUrl`, `passwordPolicy`, `tokenType`,
  `authorizationMethods`, `StemmerTokenFilterLanguage`. `secretKey`, `SecretAccessKey`, and
  `existingSecretPasswordKey` are such names too, though `secret_key` is redacted: in the documents
  counted below, the rule that takes them adds 72 strings in configuration files, most of them the
  names of the keys a Helm chart reads a secret from, and 19 in API schemas. So a test of kombu
  still shows the example key that AWS documents, under `SecretAccessKey`. A name in snake case
  stays sensitive where its first word is, as `token_url` and `password_policy` are. A name of
  capitals alone or of small letters alone has no word to start at, as `DBPASSWORD` and
  `dbpassword`.
- **Counted first.** Three rules were counted against main: the last word after a small letter or a
  digit; the same, or after a run of capitals, which is the rule taken; and either, or followed by
  `Key` or `AccessKey`. They were counted in 21,469 files of real Python code, of the standard
  library, of installed packages, of the benchmark's 35 repositories, and of 20 public ones, in
  production code and in tests, 1,292,470 and 1,006,424 statements, and in the 2,975,231 lines of
  their 12,402 Markdown files:

  | The rule | Statements redacted anew | Literals withheld anew | Lines of Markdown |
  | --- | --- | --- | --- |
  | After a small letter or a digit | 132 and 234 | 10 and 128 | 331 and 1 |
  | Or after a run of capitals, the rule taken | 141 and 242 | 11 and 128 | 336 and 1 |
  | Or followed by `Key` | 142 and 252 | 11 and 149 | 360 and 1 |

  No rule redacts less than main anywhere. What the rule taken adds in production code is mostly no
  secret, as `RefreshToken = get_refresh_token_model()`, `nextToken`, and `pageToken`, and some is
  near one, as `hashedPassword` and `resetPass`.
- **In documents**, the 20 public repositories that "What a document gives a sensitive name is
  withheld as its text is written" (2026-12-17) counted, cloned again, hold 5,605 API schemas and
  3,108 configuration files. Were each added whole, these strings would be withheld:

  | Names read as sensitive | In API schemas (schemas) | In configuration files (files) |
  | --- | --- | --- |
  | As main reads them | 2,905 (343) | 4,108 (1,026) |
  | The last word, after a small letter or a digit | 3,663 (447) | 4,339 (1,045) |
  | Or after a run of capitals, the rule taken | 3,663 (447) | 4,347 (1,045) |
  | Or followed by `Key` | 3,682 (450) | 4,419 (1,068) |
  | Every word of a name, as if `_` stood between them | 7,069 (681) | 4,654 (1,089) |

  The rule taken adds 758 strings in schemas, under 118 names, as `ChangeToken`, `JoinToken`,
  `IdentityToken`, and `InvalidToken`, and 239 in configuration files, under 43, as `keySecret`,
  `SyncToken`, `passwordSecret`, and `existingSecret`. Many of the last are the names of Kubernetes
  secrets, which a key `existing_secret` was withheld for already. Reading every word would add
  3,406 more in schemas, under names such as `StemmerTokenFilterLanguage` (378),
  `bearerTokenSendingMethods` (241), `tokenService` (239), and `authorizationMethods` (193), and 311
  in configuration files, 139 of them under `authorizationSettings`. The numbers withheld, 9 and 1,
  are the same under every rule.
- **What it costs.** In the histories of 13 of those repositories, 9,683 changes of such files make
  57,831 deltas, 44,789 findings, and 42,791 obligations. No delta, finding, or obligation comes or
  goes, and 118 deltas of 45 changes show less. Six obligations of API schemas read otherwise, as
  `"allowedCredentials": [REDACTED] "boolean"}`, since the patterns redact what follows a label in
  camel case as they do after one in snake case. In five deltas of two Helm charts, where
  `automountServiceAccountToken` changes between `true` and `null`, both sides now read alike, as
  they do for `automount_service_account_token`. On the last 60 commits here and the 210 benchmark
  cases, every analysis is the same. Of the 17,011,590 names that 34,047 documents of those
  repositories hold at their heads, each key at any depth, each object's `name`, and each setting's
  dotted key, the patterns change 20 more than main. All are built from one path of a Google API,
  `/v1/{parent}/idpCredentials:add`, where `idpCredentials:` reads as a label, as `authorization:`
  does in that entry's count of names.
- **What was redacted stays redacted.** Labels in camel case, and lookups by such names, are
  searched for apart from the others, and only add to what those find. Searched for together, the
  value read for `dbToken` in `dbToken = f(password='a b` would end at the blank and take the label
  `password` with it, whose own value goes on past the blank. Of 399,996 texts made at random of
  every pattern's pieces and of names in camel case, 26,760 are redacted more and none shows a word
  that main redacts; of as many statements, 124,753 withhold more in the syntax tree and none less;
  of as many names, 45,914 more are sensitive and none fewer. Of 48,000 random documents, read
  whole, none shows a value that main withholds. Cut at the 1,200 characters that a finding reads,
  281 values that main hid are shown. Main hid 279 of them by accident, where a pattern read on from
  one value into the next, as one for a URI does as far as a later `@`, at times withholding the
  whole value for it, and neither its names nor its patterns on the value's own text hide them. The
  other 2 are strings that the cut leaves open after a long value withheld, which main shows after a
  `db_password` as well.
- **What holds it.** A marker was put in each literal that 16 real files give a name in camel case,
  79 in all, and five changes of each were analyzed: every marker becomes another, the file is
  added, it is removed, every function gains a statement around them, and the markers change in
  the file's own layout with a coverage report that ran no line. Main showed a marker in 51 of the
  80 envelopes, in 51 briefs, and in 47 of what a model is sent, and none does now; every finding
  is the same. `tests/unit/test_path_policy.py` holds eleven forms for each of twelve names, and
  fourteen names that tell no secret; `tests/unit/test_withheld.py` and
  `tests/unit/test_schema_withheld.py` hold those of the syntax tree and of documents; and
  `tests/security/test_secret_literals.py` follows eight forms of code and five documents from a
  commit to a model's input.
- **Time.** A label in camel case starts with the capital it takes, which `re` looks for quickly,
  where a pattern that starts by looking back is tried at every character, and its two searches run
  only in a text that has such a name. Redacting the 1,082,565 lines of the 4,168 Python files of
  the benchmark's 35 repositories takes 3.7% more instructions than main, where the first form of
  the rule took 27.7% more, and withholding in those files takes 21.8% fewer, since only the lines
  in which a sensitive word is quickly found are searched further. A whole analysis of 10 commits
  here and 14 benchmark cases takes from 0.1% fewer instructions to 0.4% more. Of the hostile texts
  in camel case of `tests/security/test_redaction_inputs.py`, of 300,000 characters, the slowest
  takes 0.85 seconds with its memory traced and the largest 37.5 bytes a character, where the test
  allows 5 seconds and 100 bytes.

## A test that gets its object from a fixture of `conftest.py`, counted (2026-12-18)

A pytest test that asks for a fixture by naming it as a parameter gets what the fixture returns.
When a `conftest.py` defines that fixture, nothing in the test's own file imports, calls, or names
the module the object comes from, so the test is a candidate for no change it catches, even with the
cap of five tests lifted. "Where a repository keeps its packages, found from what its tests import"
and "Up to three places for the tests a change adds or edits" each met such a test in burgess.
Before any rule that follows such fixtures was built, the tests it hides were counted. They are few,
and no unseen commit could measure a rule, so none was built.

- **The count.** It used the functions that the earlier measures labelled by putting the old code
  back ("Whether a test pins a change, measured by putting the old code back"): 1,051 functions that
  some test catches, each with an obligation, in burgess, this repository, and seven more of the
  author's repositories.
  - For 62 of them, no obligation lists a test that catches the change, cap lifted. Seven of those
    labels name a test file rather than a test, and a test of that file is listed.
  - Of the other 55, the catching test loads the module from its file path or runs it as a program
    in 27. It gets the object it calls from a fixture of `conftest.py` in 13. It reads the code as
    text in 8. In the last 7 it imports the module, but the call graph follows no call from it to
    the change: four go through a dict of tools or an object made inside another call, and three are
    private helpers that no test reaches or names.
  - A second count, sharing no code with the first, finds the same 62. So does a count with the rule
    of "Up to three places for the tests a change adds or edits", which changes which tests are
    shown and no score.
- **The 13.** 8 are of burgess's 541 functions, in four commits, and 5 of 40 in one private
  repository, in five commits. None is among the other 470.
  - In burgess, the test calls a method of the engine the fixture makes, such as
    `engine.kg_ground(...)`, and that method runs the changed code.
  - In the other repository, the test calls the methods of the service that
    `runtime.begin_turn(...)` returns, with `runtime` the fixture's object.
  - For 5 of the 13, another test of a catching file is listed.
- **Nothing unseen to measure a rule on.** Apart from an autouse fixture of this repository that
  every test gets (below), only those two repositories have tests that get the project's code from
  such a fixture alone: 150 of burgess's 2,852 tests and 16 of the other's 364.
  - The other repository's clone has no commit after those counted.
  - burgess has three later commits that change its code, and one adds a test that asks for such a
    fixture while importing the changed modules itself.
  - A rule designed on the 13 could only be measured on the same 13. Four of the five changes judged
    in "The changes of 0.31.0 to 0.35.0, judged out of sample" had shipped on measures in sample and
    failed their criterion out of it.
- **Red runs.** Of the 53 red runs measured in "The selection's order, measured against real red
  runs", 13 list no test of a file that failed, cap lifted. 9 of those have no finding, and one
  names only the files that failed. In the other three, the failing tests ask for pytest's own
  `testdir` or `request`, or for `family`, a fixture of the test's own file, and none for a fixture
  of `conftest.py`.
- **What a later rule would need.**
  - It would follow a test's parameters and `usefixtures` to the fixture pytest resolves: the test's
    file first, then each `conftest.py` from its directory up, nearest first.
  - It would give the test the names that fixture binds, so that a method it calls on the object
    reaches the change as a call on an instance does. Crediting the test with the imports of the
    `conftest.py` instead would match it to every symbol of the modules they import.
  - It would leave autouse fixtures out. This repository's `tests/conftest.py` has one that names a
    constant of `path_policy.py` for every test.
  - It would read the fixtures within the bounds of "A hostile file is bounded wherever it is read".
  - The private repository's five would also need the object that a method returns followed to its
    class.

## A configuration file's values are compared in a tree of their names (2026-12-18)

`schema_diff/settings.py` compared two revisions of a configuration file as two dicts from each
value's whole dotted key path, so the memory it took grew with a key's length times the values under
it. One key of 40,000 characters above 5,000 values, a JSON file of 99 KB, took 401 MB; one of
60,000 above 10,000, 179 KB, took 1.2 GB; and one of 100,000 above 20,000, 349 KB, ran out of 3 GB.
An alias repeats a key without repeating its text, so a YAML file of 10 KB, whose five levels of
nine aliases put a key of 10,000 characters above 59,049 values, took 1.3 GB. A repository names its
own configuration files, so a pull request could end a CI runner or the MCP server's process.

- **Both revisions set their values in one tree.** The dots of each key divide it into names, and
  each value is set at the place its names lead to, so `a.b: {c: 1}` and `a: {b.c: 1}` set one
  place, where the last value read wins, as they set one path before. The tree is walked in the
  order of the whole paths, which decides which 500 changes are recorded and, by their position,
  the evidence IDs: a place's own value comes before what lies below it, and what lies below `log`
  comes after `log-level` and before `log0`, since a dot sorts between the two. A path is written
  only for a value that changed, as far as the 1,200 characters that redaction and the shown text
  read of one. The symbol is cut at 200 characters, as it was, and the `location` a delta keeps,
  which no output or model input holds, at 1,200.
- **Walking the two documents side by side was not enough.** It writes a path only where a value
  differs too, but a key may hold dots, so two levels can reach one path, and the keys of a level,
  sorted, are not the order of the paths: `log` sorts before `log-level`, and `log.file` after it.
  Keeping both took a structure of the names, which the tree is.
- **Bounding a path's length was rejected.** The longest path in the real revisions measured below
  has 133 characters, but a bound trims the product without ending it: 200,000 values, the most a
  document may hold, under paths of 1,200 characters are 240 MB a revision. A bound low enough to
  make that small would leave a file of long keys unread, as a translation file keyed by its
  sentences, or compare as one two paths that differ past it.
- **A way of several names.** A first tree, with a place for each name, took 81 MB for one key of
  100,000 dots, and 47 MB for 66,666 keys such as `k1.v`, which the dicts held in 9. The names that
  lead on to one place alone are now one way of the tree, divided where another key leaves them, and
  a way of a single name is the place it leads to.
- **A budget of names.** The keys of one revision may hold 200,000 names, as many as the nodes a
  document may hold, counted each time a key is read, each dot one more, and before the key is
  divided. A document of keys without dots never reaches it, and the most of any real revision
  measured is 21,829, in a JSON file of 860 KB. Past it the file is left unread, as one past the
  budgets of its reading is, with the same delta and warning. It bounds time more than memory: the
  second revision walks each way the first one set, and an alias repeats a key without its text, so
  a YAML file of 20 KB whose aliases repeat a key of 10,000 names 6,561 times took 7.6 seconds of
  processor time to compare without the budget, and is left unread at once with it.
- **What it costs.** Real files cost about what they did: the 860 KB file takes 2.7 MB to compare
  where it took 2.4, and the one whose paths were longest in all, 658,080 characters in 458 KB,
  takes 1.5 MB where it took 1.9. A generated file of 83,521 values four levels deep, 2.1 MB, takes
  15 MB where it took 30. Keys with a dot and a value under each cost the most, since each is a way,
  a place, and a tuple of its names: 66,666 of them, 989 KB, take 21 MB and 0.16 seconds where they
  took 9 MB and 0.07, and reading their two revisions takes 10 MB. What aliases repeat still costs
  as the documents read do: 59,049 values under a key of 2,500 characters, a file of 3 KB, take
  24 MB to compare and 29 MB to read.
- **What is the same.** Every YAML, JSON, and TOML revision under 1 MB in the histories of 17
  repositories was compared with the one before it, both ways, by the old code and the new: 8,509
  pairs of 7,143 files and 670,376 changes, with every symbol, kind, text, and order the same, and
  the 156 comparisons that stop at 500 changes stop at the same one. 135 commits of three of them,
  analyzed whole with every such file named as configuration, give the same analyses; 102 of them
  have findings on those files, 2,193 in all. `tests/unit/test_settings_diff.py` compares the two
  ways on generated documents built to collide: nestings that give one path, keys that sort around
  a dot, empty keys, depths past 32, and more than 500 changes.
  `tests/security/test_config_inputs.py` bounds a whole analysis of the long key and of the aliases
  under 40 MB, where they took 402 MB and 597 MB.
- **What was left** is fixed. `schema_diff/compare.py` compares API schemas and writes no path for
  each value, but each of the 500 changes it may record kept its whole location and JSON pointer:
  one property name of 400,000 characters above 5,000 properties, a schema of 549 KB, took 402 MB
  and 2.2 seconds. Each name is now written there as far as a place is read, as the entry above, "An
  API schema's places are written as far as a place is read", records.

## Up to three places for the tests a change adds or edits (2026-12-18)

An obligation lists up to five existing tests, the best ranked. A test file the analyzed change adds
has no history, so it cannot earn what an older one gets for having changed with the module, 0.35 to
0.45, and the cap cut it, even where its test names the changed symbol. "Where a repository keeps
its packages", below, left this as what still hid burgess's tests. Up to three of the five places
now go to the change's own tests, and no score changes. On commits the rule had not seen, against a
criterion written before any rule was compared, it holds, with the code it was designed on and again
with `main`.

- **What hid them.** By the label of "Whether a test pins a change", below, a test that fails when a
  changed function is put back to its old code was a candidate past the fifth place for 143
  functions of the commits already looked at, 130 of them burgess's. With nothing given for history
  one comes within the five for 96 of them, and with nothing for a mirrored file name for 14 more;
  either would do for 4, and 4 need both. The other 25 are hidden by neither: older tests that name
  the symbol, or that import the module the new test reaches through another, fill the places. The
  change adds the file that catches it for 129 of them, and edits it for 12.
- **The rule.** The five best ranked are taken as before. While fewer than three of them are the
  change's own, the next of those takes the place of the last older test: first the tests of files
  the change adds, then those it adds or edits in others. The first place never changes hands, and
  the last test shown for naming the symbol gives its place only to another that names it. An
  obligation that pools the tests of several findings gives out its places by the same function. A
  whole test file, listed as `<module>`, is never the change's own.
- **Why places and not scores.** An obligation's coverage status, and a finding's test gap and risk,
  read whether there is a candidate and the first one's score, so with the scores and the first
  place left alone none of them can move. Nor does the order of "A change's own tests come before
  older ones of equal score", below, change: placed before the tests that name the symbol, own tests
  had pushed out the one useful test of `judge`, which stays here.
- **Why three.** 63 rules were compared on the 417 functions of those commits: one to four places,
  for the best tests or for the best of each file, with and without each clause above, and the
  ranking without history. Today's lists name a test that catches the change for 197. One place
  makes it 293, two 325, three 338, and four 339, but the fourth loses one and takes 950 more places
  from older tests. Without the clause on the last test that names the symbol, three lists of the
  180 development cases lose theirs. Ranking without history reaches 231 and loses two.
- **With a coverage report.** Where its contexts say which tests ran the changed lines, only those
  count as the change's own. On claim-ledger's 20 commits, with each suite's report, the rule
  without this puts out of 18 of the 222 lists a test known to have run the change, for one that did
  not; with it, of none. The measure below has no coverage reports, so it says nothing of this.
- **The measure.** The label is that of "Whether a test pins a change". *Shown* counts the functions
  whose obligations list a test of a file that catches them, *caught* those whose obligations list a
  test that catches them, or the whole of such a file, and *matched* those that would be shown with
  no cap. The rule was designed on the commits already looked at, burgess's and those of two more of
  the author's repositories, both private. It was measured on 47 burgess commits it had not seen, 27
  of one of those two, and 41 later commits of five repositories: this one, burgess, meal-manager,
  adaptive-policy-compilation, and another of the author's. Four of them are past the tool's limits
  for a diff, with the rule or without, and are in no count. While the measure was prepared, `main`
  took in "A module of up to 100,000 nodes is read", below, which reads burgess's `server.py`, so
  the criterion had to hold twice, with the same thresholds: added to #227's head, on which the rule
  was designed, and added to `main`.

| Functions caught, with an obligation | Number | Matched | Shown before | Shown after | Caught before | Caught after |
| --- | --- | --- | --- | --- | --- | --- |
| burgess, not seen | 162 | 156 | 94 | 155 | 89 | 148 |
| burgess, not seen, on `main` | 177 | 173 | 96 | 171 | 89 | 158 |
| A private repository, not seen | 49 | 48 | 47 | 48 | 46 | 47 |
| Five repositories, later commits | 150 | 148 | 125 | 147 | 109 | 134 |
| The same, on `main` | 152 | 150 | 126 | 149 | 109 | 135 |

- **What it loses.** On `main`, one burgess function shown before is not, `KGEngine._new_text_view`.
  Its commit adds a test file whose tests do not catch that function, and they took three places
  from older tests, one of them of a file that catches it. One function stays hidden either way: its
  commit's own tests are not among its candidates at all. The tests listed that catch the change go
  from 351 to 541 in burgess, and from 344 to 577 on `main`; from 522 to 620 in the later commits;
  and from 250 to 249 in the private repository.
- **A label that favors the rule.** What fails when a change is undone is mostly what its commit
  wrote to pin it, so any rule that lists a change's own tests gains by this label. The criterion
  counts the tests that catch, not only their files, for this reason, and it asks for failures and
  notes that nobody wrote for it. Of the functions that none of the change's own tests catch, 26
  are shown and 14 caught, with the rule or without; on `main`, one of 27 is lost, the one above.
  Of the 54 red pull-request runs of "The selection's order, measured against real red runs",
  below, 53 are analyzed. A list names a test of a file that failed in 22 rather than 20, and a test
  that failed in 12 rather than 11: two more, in Django REST framework's pull request 9879 and
  anyio's 1329, and one fewer, in rich's 4251, where the test that failed was fifth among tests of
  equal score, in the order of their names, and the pull request's own tests took its place.
- **No other result is worse.** The 208 functions of claim-ledger, meal-manager, and distiller keep
  a test that catches them, and claim-ledger and distiller catch as many as before. The 180
  development cases of the benchmark give the same findings and obligations: 76 of their 450
  candidate lists change, 120 tests leave them, and none gets shorter or loses its first test, a
  test of the change's own, or its last test that spells the symbol. Of the 25 analyses the author
  judged in the field, 49 lists change, and each of the 38 findings whose list showed the test its
  note names still shows it. In every analysis of the measure, nothing but the candidate lists
  differs: no score, coverage status, test gap, risk, finding, obligation, warning, or test
  selection, and every test that enters a list is the change's own. On the commits already looked
  at, 2 of 1,196 are not: in a list that pools the tests of several findings, an older test of one
  takes the place that another's left once each finding's own list changed.
- **What it costs.** Little. Giving out the places takes at most 0.23% of an analysis's processor
  time, 30 milliseconds of 13 seconds on a burgess commit. The whole analysis, run five times with
  each version, in turns, on this repository's v0.35.1..v0.35.2 and three burgess commits, grows by
  at most 2.2% of its median time with #227's head, and by at most 4.2% of its least processor time
  with `main`, which others were loading. In instructions, a count that the load hardly moves, it
  runs 0.1 to 0.3% more, on #227's head, on `main` as measured, and on the `main` it is merged into.
- **Merged with what came after.** The four entries below came in after the measure. Merged with
  them, on the 389 commits already looked at, the rule's 778 reports, with the cap and without, are
  those it gave on `main` wherever `main`'s are as they were, 732 of them, and differ from those
  only as `main`'s do in the other 46.
- **What it does not do.** It cannot tell, with no coverage report, a test of the change's own that
  exercises the changed function from one that does not: `KGEngine._new_text_view`'s places went to
  such tests. A test that gets what it tests from a fixture of `conftest.py` is no candidate at all,
  with the cap lifted too, so no place can go to it. Among older tests the order is as it was, and
  history still ranks them.

## What a document gives a sensitive name is withheld as its text is written (2026-12-17)

Redaction tells a secret by the name right beside it in the same text, and a document keeps the two
apart. `schema_diff/` writes a value after its location, as in `password default: "…"`, so three
forms were followed from a commit to the brief, the JSON, and what a model is sent:

- the `default`, the `enum`, or the `const` of an API schema's property `password`;
- what a configuration file nests under a sensitive key, as in `credentials: {value: …}`;
- the list it gives a plural, `passwords: […]`, which the patterns do not know.

The names on the way to a value tell what it is, so `schema_diff/withheld.py` follows them as the
text of a delta is written, and puts `[REDACTED]` for what a sensitive one is given.

- **What is withheld** is each string with a letter or a digit that has a sensitive name on the way
  to it: a property's, a parameter's, a header's, a configuration key's, a component's or a
  definition's own, and each name that one key holds, as `spring.mail.password` does. The patterns
  say what a sensitive name is, as they do for Python code, and its plural is one too. An object's
  own `name` is on the way to what stands beside it, as in `{name: DB_PASSWORD, value: …}`. `null`
  and the booleans stay shown.
- **What only describes the secret stays shown**, since a test needs it. Under a sensitive name, the
  nearest name to the value decides:

  | The nearest name | A string | A number |
  | --- | --- | --- |
  | The secret's own, as `password` or `db_password` | withheld | withheld |
  | Any other, as `user`, `port`, `minLength`, or `token_limit` | withheld | shown |
  | One of 21 that describe: `type`, `format`, `description`, `name`, `$ref`, … | shown | shown |

  Twenty-two words say nothing of what they hold, `default`, `enum`, `const`, `example`, and `value`
  among them, so there the name around them decides. The number that a plural is given is how many,
  so `max_tokens: 4096` stays shown, and those of its list are withheld. What an operation requires
  of its callers is written as before: it names schemes and scopes, where `api_key` or `password` is
  the name of one.
- **Counted first.** The benchmark has next to none: its 210 cases change 39 YAML, JSON, and TOML
  files, one of them an API schema, and at their heads the 35 repositories hold 2 API schemas and
  144 configuration files, with 24 values under a sensitive name, each right beside it and redacted
  already. So 20 public repositories were read too, among them two collections of API schemas and
  the configuration of several servers. Their 5,574 API schemas and 3,101 configuration files give
  14,637 values to a sensitive name. Were each of those schemas added whole, 2,914 strings of 343
  would be withheld:

  | Where the string stands | Strings | Schemas |
  | --- | --- | --- |
  | In an `example` or `examples` | 817 | 152 |
  | It is a `default` | 596 | 33 |
  | Right beside the name, where the patterns read it | 474 | 101 |
  | Under the schema's own name, and no other | 451 | 108 |
  | Under another key, as in `credentials.connectionString` | 406 | 120 |
  | In an `enum` or a `const` | 170 | 28 |

  Sample credentials stand in every row but the last, and the names between them and the sensitive
  one do not tell them from the rest, so any name on the way counts.
- **What it costs.** Most of those strings are no secret: one API gives a header `Authorization` the
  default `Auto` 389 times, and the schemas of that name allow `NONE`, `BASIC`, and `BEARER`. They
  go all the same, as what is right beside the name always has. In the histories of 15 of those
  repositories, 9,611 changes of such files make 57,439 deltas, 44,549 findings, and 47,728
  obligations. No delta or finding comes or goes, and 282 deltas of 118 changes show less, 137 of
  them in one repository's Compose files, which give the name and the file of one under `secrets`.
  On the last 60 commits here and the 210 benchmark cases, every analysis is the same.
- **Both sides may read alike**, as those of `password: …` always have in a configuration file. The
  finding stays, and so do its obligations, which say what a test can still do: "`password` no
  longer accepts the redacted value it lost", or "the default of `password` … differs from what it
  read only in what is redacted". They give no value, and no digest or length of one, since a guess
  could be checked against it. An `enum`'s obligations read what it gained and lost from the two
  texts, so under a sensitive name the delta counts those values instead, up to 100 a side. In 4 of
  those changes, all of Kratos's API, the lists are too long for a text, and "Verify the values `…`
  accepts" is now "Verify `…` now accepts the redacted value it gained". To keep the first wording
  for a list whose text does not fit would tell how long its values are.
- **What was redacted stays redacted.** The patterns can read on past a value that is withheld, as
  from the `token=` that one ends with, and redact what follows it. So they read the document's own
  text as they did, and where a word that they redact there would be shown, the whole value is
  withheld, `vault: [REDACTED]`. No value of those histories is.
- **What stays shown**, beside what the patterns leave:
  - a name, wherever it is quoted: a key, or a parameter's name, that is itself a secret;
  - what is given to a name in camel case, as `dbPassword`, which the patterns do not know. If such
    names were read too, 3,864 strings more would be withheld in those schemas, most of them for a
    name such as `StemmerTokenFilterLanguage`, so they need a count and a rule of their own. Since
    2026-12-18 such a name is sensitive where its last word is: see "A name in camel case is
    sensitive where its last word is";
  - a number under another name, as in `credentials.pin: 8412` or `passwords.alice: 1234`;
  - what a `description`, or another word that describes, says, and what stands under a key of the
    document's own that is one of those words, as `credentials.name` or `credentials.type`;
  - `{key: DB_PASSWORD, value: …}`, since only an object's `name` is read as one.
- **A name that is itself a secret was counted, and none was found** (2026-12-18). Such a name is
  quoted as it is, though the patterns would redact it in a text: a configuration key such as
  `postgres://admin:…@db/prod` or `Bearer …` in a finding's `symbol`, and a parameter's or a
  property's name such as `password=…` in its obligations. The same 20 repositories were cloned
  again as deep, and every version of an API schema or a configuration file in those clones was
  read, 8,581 and 8,999 of them. Counted in each version that has it, they hold 24.2 million keys
  and names, among them 2.77 million property names, 554,845 parameter names, 174,827 paths, and
  1.18 million configuration keys. The patterns change one: the path `/v1beta/authorization:reset`
  of a Google API, where `authorization:` reads as a label. The 9.2 million at the heads give the
  same one. A dictionary's key in Python code, which a finding quotes as a route or an entry of a
  table, is quoted with its quotes and redacted already. To redact a document's name only where it
  is shown, findings would have to be told apart, grouped, joined, and ordered by what is not
  shown: otherwise two names that read alike would make one finding, and a renamed key would tell
  which of two secrets sorts first. With none found, the names stay shown.
- **What holds it.** A marker was put in each value that 396 real documents, 255 of them API
  schemas, give a sensitive name, and three changes of each were analyzed: every marker becomes
  another, the file is added, and it is removed. Of 1,188 analyses, 435 showed a marker before, in a
  model's input too, and 15 do now, in the properties that 10 schemas name `type`, `name`, or `$id`.
  Of 996,595 values made at random of every pattern's pieces, none shows what a sensitive name is
  given, nor a word that the patterns redact in the document's own text, and the 103,537 whose
  secrets were changed for others of any length read the same. In 133,234 changes of random
  documents, no finding comes or goes. `tests/unit/test_schema_withheld.py` holds each form, and
  `tests/security/test_secret_literals.py` follows 25 from a commit to a model's input, each with
  two pairs of secrets of other lengths, which must read the same. Breaking any one of 173 pieces of
  the code that does this fails a test.
- **Time.** On 400 real changes of five of those repositories, comparing the documents and writing
  their findings takes 2.2 seconds of processor time rather than 1.8, beside the 2.2 of reading
  them. Only the start of a value is read, about 1,200 characters, however large it is. Of 20
  hostile documents, most with the 500 changes that are recorded of one at most, none takes over
  2.1 seconds, where 0.7 was the most.

## What a lookup by a sensitive name falls back on is redacted (2026-12-17)

"A literal beside a sensitive name is redacted whole" (2026-12-16) left a form shown that code often
holds. For a commit that adds `KEY = os.getenv('API_KEY', 'purple-tiger-22')`, the brief gave that
call as its evidence, and an obligation quoted it. The sensitive name is a string there and the
secret is the next one, with a comma between them. But most commas between two strings tell nothing,
as in `['password', 'username']` or `replace('token', 'x')`, and redacting too much hides what a
finding rests on. So the rules were counted before one was chosen.

- **What is redacted now**, where it is a string with a letter or a digit, as far as its own closing
  quote. The name and the call stay as they are:
  - the argument after a sensitive name in a lookup: a call to `get`, `getattr`, `getenv`,
    `get_env`, `pop`, `set`, `setattr`, `setdefault`, or `setenv`, in any case and after any `.` or
    `_`, as in `os.environ.get('SECRET_KEY', '…')`, `config.get('db', 'password', '…')`, or
    `setattr(user, 'password', '…')`;
  - what `or` gives after such a call: `os.getenv('PASSWORD') or '…'`;
  - the `default` or the `fallback` after a sensitive name in any call:
    `env('SECRET_KEY', default='…')`, `add_argument('--password', help='…', default='…')`.
- **What each rule redacts that nothing had**, a rule left out being counted over those kept: of the
  99,067 distinct texts that a finding can show in the analyses of 60 recent commits here and of the
  210 benchmark cases; and of the statements of 105,121 files of the standard library, the installed
  packages, the development cases' repositories, and 26 public applications, 6,164,880 in production
  code and 4,891,949 in tests.

  | Rule | Analyses | Production | Tests |
  | --- | --- | --- | --- |
  | The argument after the name, in a lookup | 1 | 157 | 395 |
  | What `or` gives after a lookup | 0 | 8 | 2 |
  | `default=` or `fallback=` after the name | 0 | 5 | 2 |
  | Left out: the argument after the name, in any other call | 7 | 175 | 511 |
  | Left out: the string after any other comma | 31 | 1,560 | 4,723 |
  | Left out: the later items of a collection | 8 | 795 | 2,632 |
  | Left out: `password in ('…', '…')` | 4 | 67 | 19 |
  | Left out: `password or '…'` | 0 | 34 | 21 |
  | Left out: a lookup of a `*_type` | 0 | 17 | 0 |

- **Why those three.** Of the 170 literals that they redact in production code, 17 are credentials:
  default passwords, development keys, and a whole private key in base64. The others are 75 special
  tokens of language models, as in `getattr(config, 'pad_token', '<pad>')`, 48 names of methods,
  headers, or fields, 13 flags, 8 placeholders, 7 durations or limits, and 2 hashes, and no text
  tells all of those from a password.
- **Why not the others.** A few placeholders aside, such as `changeme`, the first four tell no
  secret, and a finding rests on what they would redact:
  - another call gives an error its message, or an index its table:
    `_error_response('invalid_token', 'Registration access token required')`;
  - a comma elsewhere divides the values that code accepts:
    `grant_type not in ('authorization_code', 'openid')`;
  - the later items of a collection are the rest of a table: 5,746 literals in 795 statements, as
    those of `PASSWORD_HASHERS = ['…', '…']`;
  - what `in` looks through is a parser's words: `token in ('def', 'class')`.

  In Python code the last two are withheld all the same, where the syntax tree tells what a name is
  given or compared with: see "A secret quoted apart from its name is withheld where the code is
  read" (2026-12-17). These counts keep them shown in other text, such as a README's.
- **The syntax tree tells a fallback too.** The patterns need the name, the call, and the literal in
  one text, and the analysis takes a call apart. It cuts an argument at its 100th character, and
  what would close its string or its bracket goes with the cut, so the `default` after a long `help`
  passed for a part of it. It ends a call it has cut with a digest of all of it, which a guess can
  be checked against. And it quotes a changed line by itself, as `default='…',` is. So
  `ast_diff/withheld.py` withholds the same strings, before any text is made of them, and after a
  lookup every string of the `or`, not only the next, as in `getenv('TOKEN') or salt or '…'`. There
  too only a string by itself is a fallback: with any expression for one, as in
  `getenv('PASSWORD', DEFAULT or '…')`, 21 more literals of those files' production code would go,
  and none is a secret.
- **A long call is redacted before it is cut.** An obligation quotes a call of over 200 characters
  from shortly before the place where its two sides first differ. It was cut there and then
  redacted, so a secret that only the patterns tell, as in `config.get(…, 'password', '…' + salt)`,
  showed its end, with no name left beside it.
- **What it costs.** A literal that is no secret goes too. In those analyses the one text is
  `data.get('token_endpoint_auth_method', 'client_secret_basic')`, in two changes of
  django-oauth-toolkit. No finding quotes it, so all 270 analyses are the same, and so is what a
  model is sent. Where the fallback is all that changed, both sides of a value returned, assigned,
  or tested read alike, as those of `return password == '…'` did. So only the call is reported, or
  after an `or`, whose literal is no call's, a change "in a way no rule names". In 150 such changes,
  five forms in thirty places, the brief had shown both secrets. Each still gives a finding, which
  says that its two sides differ only in what is redacted.
- **What stays shown**, besides the forms of that entry:
  - in text that is no Python code, a literal whose place tells what it is, and not the text beside
    it. Production code has 9 as in `password: str = Field(default='…')`, 5 of them default
    passwords or keys, and 34 after a name and an `or`, 3 of them default passwords, as in
    `connect(password=config.password or '…')`. The tree withholds all of those 8, since a sensitive
    name is given each, but not `client.open(config.password or '…')`;
  - a `default` whose name is given by keyword, as in `option(name='password', default='…')`, since
    a `name` is as often a field's: 6 of those, one a default password;
  - a fallback whose name is no such string: `getenv('PGPASSWORD', '…')`, where the sensitive word
    is no word of its own, and `config.get(PASSWORD, '…')`, where a constant holds it. In production
    code 67 lookups have a string after a sensitive variable, most of them as in
    `getattr(token, 'claims', None)`, and none falls back on a secret.
- **What holds it.** The patterns only add what a lookup gives to what they took before, so they
  show nothing that was redacted: not in 10 million texts of random pieces, of which 6.3 million
  held something to redact, nor in a million more redacted twice, as a README is. Of 300,000 random
  calls with a marker in each literal, the texts of 177,242 showed one that a sensitive name is
  given or that a lookup by it falls back on, and now none does. A marker also took the place of the
  432 fallbacks in 202 of the files above that were still shown, and five changes of each file were
  analyzed, as for the syntax tree's literals. Of 990 analyses, 596 showed a marker, in the brief,
  the JSON, or a model's input, and now none does. `tests/security/test_secret_literals.py` follows
  each form from a commit, twice, with secrets of other lengths, and all that is shown must be the
  same. `tests/unit/test_path_policy.py` and `tests/unit/test_withheld.py` hold each form of the
  rule, and `tests/security/test_redaction_inputs.py` a smaller comparison with the patterns through
  0.35.2. Breaking any one of 86 pieces of the new code fails a test.
- **One thing is shown again.** A fallback that itself holds a label, as `'…?token='` does, hid what
  came after it in the call, by accident, and no longer does once it is withheld itself. Of those
  random calls, made with such words, 3% show a piece more, none of it given to a sensitive name.
  None of the 8.2 million calls of the files above does, nor any of the 714,639 texts that
  extraction records of those 202 files.
- **Time and memory.** The time still grows as the text does, up to 800,000 characters. Whatever a
  pattern repeats can be read in one way only. With a backslash allowed between two arguments, or
  more than nine strings before a name, a search would take time that grows with the square of the
  text, and the tests hold a text for each. Over the texts of those analyses redaction takes 13% to
  18% more instructions, about 0.2 s on the 3.1 million characters of the 60 commits here, and the
  extraction of those 202 files 1% more. Seven Python versions from 3.11.1 to 3.14.6 redact 347,135
  texts alike.

## The time budgets count processor time (2026-12-17)

The AST stage had 10 seconds, and the call graph 5 to read its modules, by the clock, which also
counts what the machine gives to other programs. With the author's other work running, three busy
programs to each of 16 processors, burgess's `server.py` went unread again in 22 of its 23 commits,
although "A module of up to 100,000 nodes is read" (2026-12-17) admits it. Both now count the
processor time of the thread that analyzes: 20 seconds for the AST stage, and for the graph 20 to
read its modules and 5 to link them. By the clock each ends at three times as many.

- **What it reads.** The same 23 commits, each analyzed in turn by the code before and after at a
  load of 44 to 57, go from 22 with the module unread to none, from seven incomplete call graphs to
  none, and from 91 findings to 267, as many as with no deadline at all. The median analysis took 31
  seconds and not 30. In another repository, whose changes lead the graph to 448 modules, none of
  the 83 obligations of three commits had a test found through calls, and 57 had any test. Now 80
  have one found through calls, and all 83 have one. Those analyses took 54 seconds and not 27.
- **Of two causes, this removes one.** The AST stage of those 23 commits took 8 to 24 seconds there,
  and takes 1.5 on a quiet machine. It waited for a processor about as long as it ran, at times
  twice as long, which processor time leaves out. And each piece of work cost three or four times as
  much processor time, which no clock leaves out.
- **So there are more seconds too.** The commits fit in the 8.5 there were to read, of processor
  time, but the longest took 8.3, and `server.py` grows by 4,000 nodes a week. A module at the node
  limit takes 8 for the whole stage at that load, and the graph of the 448 modules, 6.7 of the 8 MiB
  it admits, 10. Each fits twice in 20. Linking keeps its 5: in 51 commits of seven repositories,
  none took one.
- **More seconds by the clock alone were the simpler change.** They would let one hostile module
  hold a quiet machine for a minute.
- **Making the stages quicker was no way out.** Walks of the syntax tree that give the same nodes
  in two thirds of the time take at most 9% off either stage.
- **The clock still ends a stage** that hardly runs, as when memory is short, or that waits for Git,
  whose commands run in processes of their own. At that load the longest stage took 33 of its 60
  seconds. A chain of 480 modules, each importing the next and costing two commands, was cut at 5
  seconds with 83 read. It is read whole in 32, of which 3 are the thread's.
- **The thread, not its process,** since a host runs threads of its own. A deadline is asked on the
  thread it was made on.
- **What asking costs.** Reading a thread's processor time takes about a microsecond, ten times as
  long as reading the clock, and an analysis of `server.py` asks its deadline up to 150,000 times. A
  thread uses no more than the clock counts, so the clock is read first, and processor time only
  when the clock has counted what was left of it: on a quiet machine, at the end. An analysis of
  `server.py` runs as many instructions as before.
- **What it costs.** A hostile repository can hold an analysis for longer. The code before and after
  was run in turn from the command line at that load. The 13 modules of "The time budgets hold
  inside a file", grown to the node limit, take at most 87 seconds and 154 MB, not 22 and 152, and
  its eight repositories of 10 to 400 modules at most 89 and 523 MB, not 32 and 385. Four changed
  modules of a dense megabyte each, which the node limit refuses only once Python has parsed them,
  take up to 138 seconds at a load of 75, not 46, and 920 MB as before. In processor time, which is
  what a quiet machine can lose, the most is 30, 36, and 39 seconds, not 10, 17, and 13. The modules
  of "A hostile file is bounded wherever it is read", changed or not, all end too.
- **What does not change.** The benchmark's 180 development cases give the same analysis before and
  after, with the deadlines lifted in both. The error codes, the schema, and the warnings stay.
- **What stays on the clock:** Git's 15 seconds for a command, which wait for another process; a
  coverage data file's 10; and the minute to read the test files, the minute to map changes to them,
  and the 10 seconds of `select`. At that load, in those 51 commits, these three took at most 26, 5,
  and 2.4. `select` has run out of its own on this machine before, in three of 465 analyses, and
  then asks for the whole suite.

## A secret quoted apart from its name is withheld where the code is read (2026-12-17)

Redaction tells a secret by the name beside it in the same text, as "A literal beside a sensitive
name is redacted whole" (2026-12-16) records, and the analysis takes code apart. Four forms that
entry left shown were each followed from a commit to the brief, the JSON, and what a model is sent:

- a parameter's default that changed beside another change: "`password` is omitted, so its new
  default `'…'` applies";
- the call within what a keyword is given, the `Secret('…')` of `open(password=Secret('…'))`, which
  the evidence also lists by itself;
- the value of two targets: `client.password = client.saved = '…'` is written
  `client.password, client.saved = '…'`;
- a changed line whose name is on another, as under `if password == (`.

No pattern can tell what such a literal is. The syntax tree holds it and its name together, so
`ast_diff/withheld.py` finds it there, before any text is written from the tree. The fourth form
is closed as well: it costs nothing more, since the same search says where each literal stands.

- **What is withheld** is each literal that a sensitive name is given or compared with. A name is
  given what is assigned to it, alone, beside other targets, or unpacked; a parameter, its default;
  a keyword or a key, its value; and a loop's variable, each item written out for it. It is compared
  by `==` or `!=`, in either order, with the items that `in` looks for it in, and with a `case`. The
  patterns say what a sensitive name is, so `token_type` is none here either. A string needs a
  letter or a digit, and a number goes only where it is all that the name of a secret itself is
  given: `password=90210`, not `token_limit=4096`.
- **A longer value may hold several literals**, as `salt + '…'` and `Secret('…', '…')` do. All of
  them go, but for those that the code says are something else. Counted in the 7,361 production
  files of the benchmark's 35 repositories, the standard library, and the installed packages:

  | Stays as it is written | Literals | Projects |
  | --- | --- | --- |
  | The key a call looks up, `get('password')` | 156 | 31 |
  | What a keyword or a key of another name holds, `algorithm='HS256'` | 73 | 14 |
  | A charset, `encode('utf-8')` | 43 | 16 |
  | A regular expression, `re.compile('…')` | 5 | 5 |

  So does the name of an environment variable in capitals, `env('DB_PASSWORD')`, as an application's
  settings write it: here only the tests of one project do. A keyword whose name says nothing of
  what it holds, such as `default` or `value`, is no nearer name: `password=Field(default='…')`
  shows none.
- **Nothing is compared otherwise.** The literals are marked in the tree and stay in it, so the
  fingerprints and the words that choose a category are those of the code. Each text that lacks one
  keeps the text it was compared as (`Withheld.compared`), which nothing shows: a call given another
  secret is still another call. On the last 60 commits here and the 210 benchmark cases, no finding
  or obligation comes or goes, or changes its words, and 3 of the 270 analyses show less, in one
  evidence text each: the lists of secret files' names in this repository's own `path_policy.py`,
  which two of the commits change, and werkzeug's `_token_chars = frozenset('…')`. Of the 1,823,999
  texts that extraction records of 595 real files with such a literal, 3,136 show less, none shows
  more, and each is compared as it was.
- **A sensitive default that changes alone is a finding now.** Both sides read alike once redacted,
  and the signature was compared as it is shown, so nothing said that a caller who omits the
  parameter gets another value. It is a changed default like any other, and its obligations say that
  it "differs from its former one only in what is redacted". They tell neither value, and give no
  digest of one, since a guess could be checked against it. Two calls that read alike, and two
  lines, are told apart in the same words.
- **What it costs.** A literal that is no secret goes too, as with the patterns. What is withheld,
  by where it stands in what the name is given: the literals of the files that the commits and the
  development cases change, each once a file, and those of the same 7,361 production files and of
  2,622 of tests.

  | Where the literal stands | 60 commits | 180 cases | Production | Tests |
  | --- | --- | --- | --- | --- |
  | It is all that the name is given | 8 | 217 | 204 | 2,250 |
  | Within a call, `Secret('…')` | 0 | 48 | 310 | 585 |
  | Within a collection | 40 | 43 | 162 | 332 |
  | Within an operation, an f-string, or a condition | 9 | 18 | 48 | 222 |

  Most of those in production code are a parser's, as in `token = state.push('…')`, the name of a
  kind of token, or a path. Some twenty are sample credentials, such as kombu's
  `'password': 'guest'`. A list whose name goes on after the word is withheld too, since Django's
  `SECRET_KEY_FALLBACKS` holds real secrets, and this repository's own `SECRET_SUFFIXES` goes with
  it.
- **What stays shown**, beside what the entry of 2026-12-16 lists:
  - `'…' in password`, `password.startswith('…')`, and `password.strip() == '…'`: the literal is a
    part of the secret, or is compared with what a method made of it.
  - what a name is given, or compared with, by a call: `compare_digest(token, '…')` and the
    `enumerate(['…'])` that a loop reads; what a function of such a name returns; and the items of a
    pair that is compared, `(user, password) == ('admin', '…')`. None of the production files above
    has a secret there, and those of tests have some seventy, among them two forms that are redacted
    since "What a lookup by a sensitive name falls back on is redacted" (2026-12-17):
    `setattr(user, 'password', '…')` and `add_argument('--password', default='…')`.
  - the first string a lookup is given, whatever it is, and `API_KEY = {'prod': '…'}`, whose key
    names something else.
  - a negative number, one within a call, and one a name is compared with.
  - the fields of a class or a mapping that a `case` matches.
  - on the side of a change before a name became sensitive, what the old name is assigned:
    `self.key = '…'` beside `self.token = '…'`. A call that both sides make is withheld from both.
  - a name spelled with escapes or with compatibility characters, as `config['p\x61ssword']`.
- **What holds it.** A marker was put in each withheld literal of 593 real files, and five changes
  of each were analyzed: every marker becomes another, the file is added, or removed, every function
  changes around its markers, and every marker changes in the file's own layout under a coverage
  report that ran no line. Of 2,940 analyses, the brief of 723 showed a marker before, and none
  shows one now, in the JSON or a model's input either. `tests/unit/test_withheld.py` and
  `tests/security/test_secret_literals.py` hold each form, and breaking any one of 127
  pieces of the code that does this fails a test. The second makes each change twice, the other
  time with secrets of other lengths, and all that is shown must be the same, but for the ids of
  the analysis and the commits: so nothing tells a digest, or a length, to check a guess against.
- **Time.** A file without a sensitive word is not searched. In another, only the code on a line
  that has one is, with what that code gives a sensitive name, whatever line it is on, as the rows
  under `for user, password in (` are. With every token on a line of its own, in each of those 593
  files, it finds what a search of the whole tree does. On every 23rd of the files above it takes
  1.8% of the time that extraction does.

## A module of up to 100,000 nodes is read (2026-12-17)

A module over 50,000 syntax-tree nodes was left unread: the analysis gave one finding that said so,
compared nothing else in it, and followed no call into it. burgess's `server.py`, where that
project keeps its engine, crossed the limit on 2026-12-02, and the 23 commits that touched it until
2026-12-16 went unread. The limit is 100,000 now, for the analysis and the call graph alike. "The
time budgets hold inside a file" (2026-12-16) came first, so this limit is not what bounds the time.

- **What it reads.** Those 23 commits go from 87 findings to 267 and from 87 obligations to 269, and
  none leaves a file unread. The inverse mutants (further below) had sampled 20 functions of that
  file with no obligation. 19 have one now, and the other changed a comment alone.
- **What else it changes.** Of the benchmark's 180 development cases, 174 give the same analysis.
  The other six are redis-py's, whose `redis/commands/core.py` has 52,362 nodes. They no longer warn
  that a module could not be read for following calls, and the rest of each is the same.
- **What it costs.** A commit of `server.py`, with the file grown to each size by functions of its
  own, was analyzed five times on a quiet machine. The medians are 4.5 seconds and 143 MB at 57,879
  nodes, 5.5 and 167 at 99,979, and 7.7 and 201 at 149,979. The AST stage takes 1.5, 2.4, and 4.1 of
  those seconds, and the call graph 0.6, 0.6, and 0.9.
- **Why 100,000.** At 60,000 burgess would have been past it again in days. In the 10 seconds the
  AST stage had then, 100,000 leaves room for a machine three times slower. 150,000 leaves room for
  one twice as slow and gains nothing here: 100,000 nodes written as `server.py`'s are 1,009,302
  bytes, and the analysis reads 1,000,000 of a file.
- **Reading only the changed symbols of a larger module was rejected.** On the 23 commits it finds
  the same in 22 and saves about a second. But the call graph still lacks the module. In 15 commits
  the groups of connected findings differ: 14 have fewer, and one has two where the whole reading
  has one. 13 change obligations, most of which then name a private method where the whole reading
  names the caller to go through. It would be a second way to read a file, kept for the few past the
  limit.
- **The other ceilings stay.** `server.py` has about 350 of the 2,000 symbols. The 1,000,000 bytes
  bound Python's parser, which no deadline interrupts and which takes over 900 MB on the densest
  megabyte. The file holds 661,145, and at the pace of its last two weeks reaches them in late
  January. It will go unread again then, and the answer is to split it.
- **Hostile modules.** The 13 of "The time budgets hold inside a file", grown to 99,900 nodes, take
  at most 24 seconds and 152 MB from the command line, on a machine that others were loading. In
  turn with them, at 49,900 nodes and the old limit, they take at most 18 seconds and 116 MB. Five
  files of "A hostile file is bounded wherever it is read" that the old limit refused are read now,
  in at most 19 seconds. Two repositories of 40 modules just under the new one, built to grow the
  call graph, take at most 26 seconds, and 571 MB with the graph's deadline lifted.
  `tests/security/test_analysis_budgets.py` takes the size of its widest modules from the limit, and
  `tests/performance` reads a module at it, both revisions and then its calls, under ceilings of 8
  and 5 seconds.

## A hostile file is bounded wherever it is read (2026-12-17)

The AST stage reads the changed modules within budgets. The test files, a `conftest.py` beside them,
and the modules that the call graph and the test selection follow are read elsewhere, and on 0.35.2
one hostile file there could end an analysis, hold it, or take the machine's memory. A test of one
deep expression, 10 KB, ended it with "failed unexpectedly". `importlib.import_module` of a name of
50,000 parts, 100 KB, held it for up to 44 seconds, and the time grew with the square of the name.
An `import` of 40,000 parts, 80 KB, took Python's own parser 1.7 GB. And what reaches each changed
symbol was kept whole: 1,400 functions that one function calls, with 77,000 others calling that one,
used up 3.3 GB and ended the analysis, in a repository whose own configuration admits 10,000 changed
symbols.

- **What the parser cannot afford is refused before it is parsed.** Nothing stops Python's parser
  once it has started, so every source is read once before, in time linear in it. The pass refuses
  an imported name over 500 characters, f-strings whose text the parser would read again for over
  5,000,000,000 characters, and more than 1,000,000 tokens. It errs towards refusing, since telling
  a comment from code is the parser's work, and only past bounds that none of 59,637 files of 17
  large projects comes to a third of.
- **Counts first, the clock last.** What can grow with the square of a file, or of the change, has a
  count: the names held for the tests of one file and of the index, the symbols the tests start
  from, the symbols walked to answer what reaches a change, and the characters the groups of
  connected changes take. The same repository is then cut at the same place on any machine. A
  deadline of 60 seconds for reading the test files, and one for mapping changes to them, is left
  for work that only grows with the input.
- **A search that is cut gives nothing, or what it was asked about alone.** A part of it would be
  another part in the next run. A file is reported unread, a warning says that tests may be missing,
  and no change is grouped from a part of the graph: of thousands that all reach each other, each
  would lead a group of its own.
- **What many share is read once.** A helper that every test calls, a base class of every test
  class, and an expression each test repeats were read again for each, so a test file of 550 KB
  could take more than 2 GB, and one of 750 KB held an analysis for 41 seconds. The tests are also
  looked up by the symbols they start from, not searched for each class a change reaches. Mapping a
  change of SQLAlchemy to its 8,849 tests takes 7 seconds of processor time, where it took 19, and
  its analysis 580 MB rather than 870.
- **The hostile files end.** 461 runs of the command line, over files of every shape tried, as a
  test file, a `conftest.py`, and a module, changed or not, take at most 36 seconds and 921 MB on a
  machine others were loading. Sixteen repositories built to grow what is asked of the graph, each
  with the default hundred changed symbols and with a configuration that admits 10,000, take at most
  66 seconds and 500 MB. The longest has 8,000 tests that each reach 1,990 changes, and is the one
  that the mapping's deadline stops.
- **The answers of the graph have a ceiling.** The oldest are forgotten and found again when asked
  for, so a small one changes no result. Which changes reach which is held as the bits of a number:
  as sets of symbols, 4,000 that all reach each other took a gigabyte.
- **Real code reads the same.** The 307,380 tests in 27,288 files of the 17 projects are indexed as
  0.35.2 indexes them. 51 changes made in those projects, of up to a hundred symbols, and 90 commits
  of this repository were analyzed by the code before and after, with the deadlines lifted in both,
  since the machine was loaded: all 141 analyses are the same. SQLAlchemy takes the most of the
  graph's budget, 2,600,000 of 30,000,000 symbols walked, and of the mapping's, 2,200,000 of
  4,000,000 that its tests start from; pandas's groups take 90,000 of 10,000,000 characters.
- **What is left.** A megabyte of the densest code takes 920 MB to parse, within the default
  `max_file_bytes`, since each token is a node of hundreds of bytes. The analysis keeps one such
  tree at a time.

## Where a repository keeps its packages, found from what its tests import (2026-12-16)

A module was named by its path without a leading `src` or `lib`, so a package kept in any other
directory had a name no code uses. burgess keeps its in `scripts/kg_engine`, and its tests import
`kg_engine.server`: the analysis knew that file only as `scripts.kg_engine.server`, a module no test
imported or reached through calls. "Whether a test pins a change", below, gives the cost: of the
changed functions that some test catches, the candidate tests named a file that catches it for 37 of
burgess's 131, and for all 208 of three other repositories. The analysis now finds such directories
in the repository itself, in `source_layout.py`. On commits the fix had not seen, against a
criterion written before anything ran, it holds.

- **How one is found.** A name a test imports is looked for from the root, `src`, and `lib` first,
  as before. One that names no file from there is looked for in the directories from the test's own
  up: the first that has the module, or has a single directory below it with the module, holds the
  package. So `kg_engine.server` finds `scripts`, and where several services have an `app`, each
  service's tests find their own.
- **What is never taken for one.** A directory with an `__init__.py`, which is a package itself, as
  a `src` with one already was; the tests' own directories; and none at all for a name of the
  standard library, one that several directories explain equally well, or one that the same file
  also reaches by a longer name, as `redis` beside `opentelemetry.instrumentation.redis` is the
  installed `redis`. A search that fills 200,000 places finds nothing, and the analysis warns.
- **The module keeps its name.** `scripts/kg_engine/server.py` is still `scripts.kg_engine.server`,
  and what imports `kg_engine.server` is read as importing that. Two services' `app` stay two
  modules, and all that compares names, the candidates' signals, the calls followed, and the groups
  of connected changes, works as it did. A changed call into the file's own package is the
  project's own code there too, and no longer a dependency interaction.
- **Why what tests import.** A longer list of names ends at the next repository. Each build back end
  declares packages its own way, and none says what a test finds on its path. What a test imports,
  set beside the repository's files, says it in all of them, with nothing more to read and nothing
  to configure, and a package that no test imports has no test for this to match.
- **The test selection does not change.** `selection.py` already finds such a module by the end of
  its name, and takes every file that fits, since a test file too many costs a run less than one
  too few. Here, the first of several would be a guess.
- **The measure.** The label is that section's: each function a commit changes is put back to its
  old code, or made to raise where it is new, and the test files that then fail are those the
  candidates should name. *Shown* counts the functions whose obligations list a test of one, and
  *matched* those that would with no cap of five tests each. The fix was designed on the 48 burgess
  commits of that section. It was measured on 48 others, drawn with a fixed seed, and on 45 of two
  more of the author's repositories, both private: one keeps its package three directories deep, and
  the other keeps four, each in a `packages/*/src`. Five of them, one of burgess's and four of the
  last's, are past the tool's limits for a diff, with the fix or without, and are in no count.

| Functions caught, with an obligation | Number | Matched before | Matched after | Shown before | Shown after |
| --- | --- | --- | --- | --- | --- |
| burgess, not seen | 165 | 59 | 148 | 47 | 87 |
| A package three directories deep | 60 | 22 | 58 | 21 | 47 |
| Four packages in `packages/*/src` | 13 | 4 | 13 | 4 | 13 |
| That repository's code elsewhere | 27 | 22 | 22 | 20 | 20 |

- **As good as being told.** On all 93 burgess commits analyzed, seen or not, the report is the
  same, obligation by obligation and test by test, as that of a copy with `scripts` written beside
  `src` and `lib` by hand. With the cap lifted one commit differs: the copy also lists a test that
  imports a variable named `bootstrap` from another test file, which holds `scripts/bootstrap.py`
  loaded from its path.
- **No other result is worse.** The 208 functions of claim-ledger, meal-manager, and distiller keep
  a test that catches them. The 180 development cases of the benchmark give the same findings, and
  one candidate list changes: for a new route decorator of flask, one test of the five reached only
  through other modules' calls is now of `examples/tutorial`, whose `pyproject.toml` declares the
  `flaskr` its tests import. That is the only directory found in the 30 repositories of those cases.
  The test selection is the same in all 364 commits analyzed, and one finding changed category,
  rightly, in a burgess commit the fix was designed on. The bounds of the entry above and the next,
  and the redaction of "A literal beside a sensitive name is redacted whole", came in after the
  measure. Merged with them, 360 of the 364 reports are the same, and 4 differ only in what is
  redacted, as they do without this change.
- **What it costs.** Little. The call graph reads the modules it now finds, and a module's imports
  are looked for among its statements alone, not in every expression, which pays for part of them.
  Beside the code it was merged into, the whole analysis runs 3.0% fewer instructions on this
  repository's v0.35.1..v0.35.2, and 0.9, 1.4, and 3.1% more on three burgess commits, a count that
  the machine's load does not move. The criterion allowed 5% more time, and the fix as measured took
  less than the code before it, a median of 3.59 seconds against 4.07 on the first of those: it also
  read each test's code once, which the entry above has since brought by itself.
- **On a hostile repository.** A path can be as long as a file, so what a test file or a module
  imports is spelled with its directory within the budgets those names already have, and the tests
  of a file go on sharing what it imports. Five repositories built to fill the bounds take at most
  17 seconds of processor time more than without this change, on a machine others were loading, and
  50 MB more.
- **What it does not find.** A package that no test imports by its name, as one loaded from a file
  path with `spec_from_file_location`; the modules of a directory that has an `__init__.py` and is
  put on the path all the same; and a module more than eight directories deep. Of the 17 burgess
  functions left unmatched, the tests of 12 load the module from a file path, 3 changes are in
  `server.py`, which was past the 50,000 AST nodes the analysis then read of a file, one test reads
  the code as text, and one gets the engine it calls from a fixture of `conftest.py`.
- **Where it can be wrong.** A file named like an installed package that a test imports, in a
  directory of its own, can be taken for it: an `examples/flask/app.py`, for `flask.app`. On 20,000
  random repositories whose packages' places are known, with imports Python can resolve, no name
  was read as another module's. A quarter of those from outside the root, `src`, and `lib` were left
  as they are, two in three of them where several packages share the name.
- **What is left in burgess.** Its candidates are found now, and their order still hides some: for
  61 of the 148 functions matched, the first test that catches the change is past the fifth place.
  Three that were shown before are among them: the commit adds the file that catches each, and tests
  of older files, matched now, rank above it. A test file the commit adds has no history, and older
  ones score up to 0.45 for having changed with the module. That needs a measure of its own.
- **With modules of up to 100,000 nodes read.** "A module of up to 100,000 nodes is read" was merged
  after the measure as well, and with it burgess's `server.py` is read. Of the same 165 functions,
  151 are matched and 83 shown, against 60 and 47 without this change. The four that leave the first
  five places do so for the order too: tests of one or two older files, which now reach them through
  `server.py`, take all five. On two later commits, where the call graph reads that file for the
  tests' sake, the whole analysis runs 5.3 and 2.2% more instructions than without this change.

## The time budgets hold inside a file, and the call graph's links have a ceiling (2026-12-16)

The AST stage checked its 10-second deadline between two files, and the call graph its 5 seconds
between two modules it read, so inside one module only the size budgets held. Within those, the
work could grow with the square of a module or worse. Thirteen hostile modules of at most 49,900
nodes were each analyzed as the only file of a change by 0.35.2's command line. Three took 30, 56,
and 58 seconds, three were stopped at 60, one of them 593 bytes long, and one used up the 4 GB it
was allowed and "failed unexpectedly". Linking the symbols of the call graph had no bound of its
own: eleven modules whose functions all read one table, 300 KB, took more than 3 GB, and four
hundred variables each copied from the one before ended the analysis at Python's recursion limit.

- **The deadlines are checked inside.** Between two symbols, at each node the features of one are
  gathered from, between two comparisons, and at each set of links the graph finds. They stay
  cooperative. The analysis runs in its host's process, on whichever thread the host calls it from,
  where a signal reaches only the main thread and never on Windows, and a process of its own would
  cost every analysis an interpreter's start and a copy of its result. So one step that has started
  still ends when it ends, such as Python's parser on one file.
- **What grew with the square grows with the module.** A deadline alone would let 593 bytes cost
  ten seconds and leave the files after them unread. What feeds a returned value is now found in
  one walk of the assignments, not a pass over them for each variable on the way; each of a class's
  bases is followed once, not once for each path to it; the file steps reached through calls are
  counted, and only the first 32 listed; and the changed lines, the plain classes, the renamed
  variables, and what an assignment describes are looked up, not searched for. A call, a condition,
  or a function inside another is still written out again for each around it, since that text is the
  evidence, and there the deadline is the bound.
- **The smallest files first, and time left to compare.** With one deadline for both, files that
  take all of it to read leave none of them compared: four modules of 660 KB beside ten short ones,
  at a node limit that admits them, gave no finding on any of the fourteen. Reading now stops at
  8.5 seconds, and starts from the smallest file, so a change too large to read whole loses its
  largest modules. On 111 commits of seven repositories, those of the last 60 of each that take over
  0.15 seconds, reading is 91 to 99% of the stage. Comparing has 1.5 seconds from where reading
  ended, not from its deadline, since the step then under way can run on: on Python 3.11 and 3.12,
  one walk of a syntax tree takes sixty times longer at some depths of the interpreter's own stack,
  and a hostile module's last step took 1.9 seconds more, which would leave nothing to compare the
  file beside it. Where no budget is reached, nothing changes.
- **The graph's links have a ceiling, 2,000,000, and linking a time of its own.** The graph's
  memory goes to its links, a hundred bytes each or more, and they grow with the square of the
  symbols. SQLAlchemy needs the most of 13 large projects, 670,000. A million was tried first, with
  what each symbol knows counted and kept: that took SQLAlchemy 1,720,000 links and 5.8 seconds on a
  loaded machine, so the graph now finds methods by name and keeps that knowledge for a class alone.
  Linking has 5 seconds after the 5 to read, or a repository that takes all the time to read would
  have none of it linked. Past either, the graph keeps the links it has and is incomplete, which
  already stops the analysis from calling a helper untested, and a warning says so.
- **An imported name over 500 characters leaves its module out of the graph,** which writes the
  name whole for every attribute read through it: one of 100,000 characters, in 180 KB, took
  1.8 GB. The longest in 5,900 files of real projects has 100.
- **Real code reads the same.** 293 commits of seven repositories and the benchmark's 180
  development cases were analyzed by the code before this change and by the code after it, both with
  90 seconds for each deadline, since the machine was loaded. Eight commits exceed the diff limits
  for both. The other 465 analyses are the same, three of them only when run again with more time
  for the test selection, whose own 10 seconds had run out in one of the two. The links of 13 large
  projects are the same too, found in a third of the time for SQLAlchemy's and in as much or less
  for the others'. The processor time of the 285 commits is the same.
- **The hostile modules end.** The same 13 take at most 16 seconds and 116 MB from the command
  line, on a machine others were loading. Eight repositories of 10 to 400 modules, built to grow
  the graph, take at most 25 seconds and 600 MB, most of them in what the next point leaves.
- **What was left.** Which tests reach a change, and which changes reach each other, was asked of
  the graph once for each changed symbol, as many as the configuration admits, with no bound on the
  whole, and reading the test files had only size budgets. "A hostile file is bounded wherever it is
  read" (2026-12-17) gives both their own.
- **The numbers stay.** 50,000 nodes, 2,000 symbols, 1,000,000 bytes, 10 seconds, and the graph's 5
  are as they were, and so are the schema, the error codes, and what an analysis within them finds.
  Two entries of the day after, above, raise the nodes and the seconds.

## Whether a test pins a change, measured by putting the old code back (2026-12-16)

"False findings left for later" (2026-12-01) proposed mutation to evaluate obligations, with the
mutant that undoes a change, and named its cost, the equivalent mutant, which no input tells from
the real code. So the first question is whether such a mutant can be read. When one function goes
back to its text at the commit's parent and no test of the commit fails, is that a gap in the tests
or an equivalent? The author judged 12 such functions, twice, without seeing what the analysis says
of them, against criteria written before any commit of the sample ran, which asked for 8 gaps of
12. The first measure failed. The second failed as written, and holds once the functions that a
complete test environment does catch are replaced. `scripts/inverse_mutants.py` is the measure,
outside the package, since it runs the repository's tests.

- **The corpus.** 118 commits since 2026-11-01 that change product code: 58 of claim-ledger,
  meal-manager, distiller, and burgess in the first measure, and 60 others, of distiller and burgess
  alone, in the second. At most 6 functions were drawn from each, 530 in all. A function the commit
  adds has no old code, so it raises as its body runs, which says only whether a test runs it; the
  items are functions whose code changed. A function removed, or a change outside any function, is
  not measured.
- **The first measure (2026-12-11) fails: 6 gaps and 6 equivalents.** The 6 equivalents change a
  docstring alone. A test can read one, and 16 of the 58 such functions in both measures were
  caught, but no caller sees a difference. So the second measure sets them apart: they run, and
  nobody judges them.
- **The second (2026-12-12) fails as written: 7 gaps, 2 equivalents, and 3 unclear.** The 3 are
  from one distiller commit, and the author marked them because its tests run those functions and
  should have failed. They should have. distiller's tests start the tool from the repository's own
  `.venv`, which the bench's clones lacked, so 52 of that commit's 2,172 tests had failed before any
  change was undone. They were left out of the result, and nothing said so. Nor had distiller's
  second suite, `.claude/hooks/tests`, ever run.
- **What the missing tests hid.** The functions of distiller and burgess that nothing had caught ran
  again under every suite, with that environment in place, but for 48 of distiller's in scripts no
  test loads; so did those judged in the other two, whose suites had run whole. Of the 101, 25 were
  caught after all, every one distiller's: the 3 unclear ones, by 50, 2, and 50 tests, and 2 of the
  first measure's 6 gaps.
- **Completed, the second holds: 9 gaps of 12.** An addendum, written before that run had reached
  either repository, makes an item invalid only when the run catches it, whatever its verdict, and
  draws its replacement from those not yet judged. The 3 drawn were 2 gaps and an equivalent. Of the
  3 equivalents of the 12, two move a body to a helper and one renames a private function's
  parameter.
- **What limits it.** The addendum was written with the 7 gaps known, so one gap in three was
  enough. 11 of the 12 items are burgess's, 9 of them gaps, so the result is about that repository,
  and the first measure, over four, stays failed. Of the 15 changed functions nothing catches in
  the second, 3 were never judged: 9 to 12 of the 15 are gaps.
- **What the script does about it.** It sets a commit aside when a test fails before any function is
  put back, unless that test is named as a known failure. It runs each suite in a process of its
  own, every run from a clean checkout, and records the tests that skipped or were deselected and
  the test files no suite ran. Where nothing catches any function put back in a file, it replaces
  the file by one that raises as it loads: if nothing notices that either, no test loads the file,
  or the tests load another copy of it, and the script counts its functions apart and names the
  file, for the reader to say which. It counts docstrings changed alone apart too, and puts back no
  function whose code is the same.
- **The script, checked against these outcomes.** Run on 71 of the 118 commits, burgess's 46 under
  the one or two test files that had caught something there rather than its whole suite, it set
  aside the 2 whose tests fail by design, and gave each of the 306 functions in the others the
  outcome counted here. One count changed first: the bench had built one function wrong, a method
  of a Protocol on one line, so every test seemed to catch what none runs.
- **What it says of the analysis, with no criterion.** Each needs one of its own, on other commits.
  - Of the 25 functions whose code changed and no test pins, 24 have an obligation, and so do the 56
    added ones no test runs. The other one is in burgess's `server.py`, which is past the 50,000
    AST nodes the analysis reads of a file.
  - An obligation can leave its gap open. Where a change adds an optional parameter, it asks for a
    call that omits it (2026-11-19), which the old code answers alike. That is the only obligation
    of 3 of the 25, two of them judged gaps.
  - Where a caught function has candidate tests, they name a file that caught it for all 208 of
    claim-ledger, meal-manager, and distiller, and for 37 of burgess's 131. burgess keeps its
    package in `scripts/`, which is not read as a source root, so its tests' imports lead nowhere,
    and a test file that the commit adds ranks below older ones.
  - It reports a change of behavior for the second measure's 3 equivalents, and nothing for the
    first's 6.
- **Where it stands.** A changed function nothing catches is one to read, not a gap to count. So
  the script lists each with the number of its obligations, nothing gates on it, and the nightly
  mutant job does not run it.

## A literal beside a sensitive name is redacted whole (2026-12-16)

`docs/security.md` says secrets are redacted before any output, and a brief showed the one in
`if password == 'purple-tiger-22':`. The pattern read a label, one `:` or `=`, and a value, so it
took the operator's first sign for the separator and its second for the value. It ended a string at
a quote of either kind, so `"purple'tiger-22"` showed what follows the apostrophe. And it searched
on from the end of a value, so it never read the label in `CREDENTIALS = {'password': '…'}`. Each
was followed from a commit to the brief, the JSON, and what a model is sent.

- **What is redacted now:**
  - a string with a letter or a digit that a sensitive name is compared with, by `==` or `!=`, or
    given by `:=`;
  - every string as far as its own closing quote, past escaped quotes and those of the other kind,
    and a triple-quoted one over its lines. One that nothing closes goes as far as its line, since a
    line that no test ran is quoted on its own;
  - the string after an annotation or a second target: `PASSWORD: str | None = '…'`,
    `password = saved = '…'`;
  - what a key is given or compared with: `config['password'] = '…'`, `form.get('password') != '…'`;
  - a private key beside a name. The value of `private_key=-----BEGIN…` was the key's first word,
    and the rest was shown, since nothing told it to be a key's any more;
  - what a sensitive name is given within the value of another. The pattern takes the colon of
    `if not token:` for a separator, so the statement under it counts as one too.
- **What is shown again** is the second sign of an operator, which had passed for the value, and
  nothing else, one accident below aside. `token == expected` read `token =[REDACTED] expected`. A
  finding's evidence can rest on it, as on `token == 0` or `token == ')'`, and none of them tells a
  secret. The unit test that pinned `token =[REDACTED] 0` is now
  `test_a_comparison_of_a_sensitive_name_is_shown_and_counts`.
- **What each rule redacts that nothing had**, each counted over those above it: distinct texts
  redacted in the analyses of the last 60 commits here, of 25,211, and of the 180 development cases,
  of 93,353; and statements of the 9,411 files of those cases' repositories, the standard library,
  and the installed packages, of 733,508 in production code and 367,404 in tests. The counts came
  first, on a prototype, and choose the rules; these are the final patterns'.

  | Rule | 60 commits | 180 cases | Production | Tests |
  | --- | --- | --- | --- | --- |
  | A string as far as its own closing quote | 0 | 0 | 7 | 3 |
  | The strings of a longer value, `Secret('…')` | 2 | 13 | 39 | 26 |
  | After an annotation or a second target | 0 | 0 | 2 | 0 |
  | Beside `==`, `!=`, or `:=` | 0 | 33 | 21 | 47 |
  | What a key is given or compared with | 3 | 82 | 31 | 119 |
  | Within the value of another name | 0 | 31 | 8 | 41 |
  | Left out: `token_type == '…'` | 0 | 2 | 73 | 2 |
  | Left out: `'…' == password` | 0 | 0 | 0 | 0 |

  None of those texts holds a private key beside a name. All but 4 of the texts counted in the
  analyses are the bodies of tests, which are read to find a change's candidate tests and shown
  nowhere. The 4 are a regular expression here and one in werkzeug, assigned to `TOKEN_RE` and
  `_parameter_token_value_re`, each half redacted already.
- **What it costs.** A literal that is no secret goes too. None of the 21 in production code is one:
  most are a parser's `token == 'with'`, the rest a kind or a mode, such as `user_pass == 'git'`,
  and no text tells those from a password. Over those analyses and the 30 held-out cases', every
  finding and obligation is the same. The evidence of 3 reads differently: those two regular
  expressions, and oauthlib's `headers['Authorization'] = '<SANITIZED>'`. The analysis compares some
  values as they are shown, so where the literal is all that changed, both sides read alike. A
  comparison's finding is then an unknown change of the body, as that of `open({'password': '…'})`
  already was. A default that changed alone got no finding, as before, and neither did one with an
  apostrophe, whose end had told the two apart; each has one since 2026-12-17.
- **What stays shown**, judged on the same files:
  - `'…' == password`: none of 136,897 comparisons is written so, and it needs a pattern of its own,
    which every text would pay for.
  - `PASSWORDS = ['…']`: a plural is no label, no production statement has one, and an obligation
    quotes the items a list gained one by one, in a sentence that no pattern reads.
  - the literal that `def password()` returns: the text that quotes a `return` does not name its
    function. The 7 in production code tell no secret.
  - `token_type == 'bearer'`: the kind of a token, not a token.
  - a private key right after `authorization:` or `bearer`, in text such as a README's. The
    patterns for those two read first and take its first word, as they did, so its other lines
    are shown. In Python code it is one string, redacted whole.
  - a literal further from the name: `password.strip() == '…'`; `os.getenv('PASSWORD', '…')`, until
    "What a lookup by a sensitive name falls back on is redacted" (2026-12-17); and in text that is
    no Python code, such as a README's, `password in ('…', '…')`, `password = salt + '…'`,
    `user, password = 'admin', '…'`, the piece that `password += '…'` adds, and the second of the
    two strings in `password == '…' '…'`.
  - a literal that the analysis quoted without the name, such as the call within
    `open(password=SecretStr('…'))`, which evidence lists by itself. No pattern can tell what it is.
    "A secret quoted apart from its name is withheld where the code is read" (2026-12-17) closes
    these, and the last five above in Python code.
- **What holds it.** A value is also read as it was through 0.35.2, and what either reading takes is
  redacted. So nothing that was redacted is shown but those signs, whatever the text holds: not in
  the texts of those analyses, in the 34,211 statements of those files with a sensitive word, or in
  6,400,000 texts of random pieces, with quotes that have no pair and private keys cut short. There
  is one exception. Where a label within a private key's own lines had taken the key's last line,
  the rest of the text was redacted with it, and now the key ends where it ends.
  `tests/security/test_redaction_inputs.py` compares smaller samples with the patterns through
  0.35.2. Breaking any one of 63 pieces of the new patterns and of the function that applies them
  fails a test, but for one that only joins two marks that touch.
- **Time and memory.** The time still doubles with the text, up to 1.2 million characters, and over
  the texts of those analyses it is within 3% of what it was. None of 48,000 short texts of random
  pieces, repeated, takes more than twice what a linear search would when there is four times as
  much of it. A group that a pattern repeats takes memory each time, which a megabyte of brackets
  turned into 250 MB, so a value repeats its groups 99 times at most, and the plainer reading goes
  on to the next blank. No quantifier is possessive, and seven Python versions from 3.11.1 to 3.14.6
  redact 267,920 texts alike.

## A value's exact type, judged out of sample and removed (2026-12-10)

The judgment of 2026-12-08 left one criterion open, the exact type's (2026-12-07): no change in its
143 analyses compared a value's exact type, and the field had none since. So it was judged on the
commits of the same repositories that no measure of it had read, against a criterion written
before any of them was analyzed. It failed, and the exact type is removed, as its entry records.

- **The corpus.** Every commit on the first-parent line of `main` up to 2026-12-10 that changes
  Python, in burgess, adaptive-policy-compilation, mutation-study, distiller, and one private
  repository, but a root commit and the two ranges the field test had reviewed: 582 commits, 407
  of them before 2026-11-20. Each was analyzed from its first parent with 0.35.1,
  deterministically. 519 analyses read a file, 57 none, and 6 commits exceeded the diff limits.
- **The items.** 14 obligations named an instance of a subclass, all from commits before
  2026-11-20: one in adaptive-policy-compilation, and 13 in two distiller commits. Twelve were
  drawn with a fixed seed, and the author judged each clause useful, indifferent, or misleading,
  with a note.
- **It fails, with 9 of 12 misleading.** The verdict follows the type named. The nine name `list`,
  `str`, or `dict`, in distiller functions that check a value `json.loads` or `tomllib.load`
  built, and those build only exact `list`, `str`, and `dict`: no input reaches the comparison as
  an instance of a subclass. The code compares exact types because `bool` is a subclass of `int`,
  as a comment there says, and the three other clauses all name that case. The two that name
  `int` are indifferent, since the tests at each commit already reject a boolean there. The useful
  one is in adaptive-policy-compilation's `same`, whose `type(a) is type(b) and a == b` makes
  `same(True, 1)` false, which no test checked.
- **Not independent.** Eleven of the twelve come from the two distiller commits. The criterion
  fails however they are counted, since it allows no misleading clause.
- **The joins.** The same run read the joins' criterion (2026-12-09) on the 10 commits since the
  earlier judgment. The code before the fix and 0.35.1 gave the same findings, test selection, and
  obligations there, so no card moved, and that criterion stays open.

## What a symbol added or removed joins, fixed and judged on unseen commits (2026-12-09)

The judgment of 2026-12-08 failed the criterion of one card for a symbol added or removed beside
the change that holds its obligations (2026-12-05): 4 of 12 joined cards joined unrelated changes.
The card only shows a link that `obligations._folded` makes before the brief, from a weakly
anchored finding, whose scenario says little of its own, to the obligation of a finding related to
it. So the fix is in what `_folded` relates and links. It has five changes, the last two for causes
found while measuring the first ones. Each was measured in sample, against checks written first,
and out of sample, against a criterion written before any run, on joined cards the author had not
seen.

- **The changes.**
  - **`super()` as a call to its name.** `super().__init__(...)` in burgess's
    `EvidenceError.__init__` counted as a call to every `__init__` of its module, so two unrelated
    constructors joined. In `CallGraph.calling` and `naming`, `super().f` now names only a member
    of a class the caller's class inherits from.
  - **A name that reads alike.** `CallGraph.users` reaches a symbol from any name that reads like
    it, as a candidate test needs, so a dataclass field `extractor` counted as a use of the class
    `_Extractor`. A symbol added now relates only to code spelling its name as it is
    (`CallGraph.naming`); `users` is unchanged.
  - **A helper whose work is a state change.** A private callable added that returns nothing was
    weakly anchored, and joined an obligation that cannot see what it changes: a cache's `_keep`,
    and a method that picks the reads a log records. One that changes its own instance, in a class
    there before the change, or what a caller hands it from that caller's own instance, now keeps
    an obligation that lists each change and asks what it leaves there.
  - **Two new methods of an old class.** A private method added related to every other member of
    its class. In burgess's `KGEngine`, the new `_take_passage` had no candidate test where its
    callers had one, so it could not share their obligation, and it joined another new method,
    which runs another tool. A method added now relates to code naming it and to its class's own
    finding, and to the class's other members only where the change adds the class; one removed
    keeps the whole relation.
  - **The first finding of the code that stopped calling.** A symbol removed relates to the code
    whose changed call stopped calling it, but `_folded` took that code's first strong finding: in
    distiller, `run`'s new handler, rather than the call change that replaced `_evaluated_runs` and
    `_read_record_files`. The findings whose changed call stopped calling the symbol now come
    first (`Context.stopping`).
- **The corpus.** The commits of the same five repositories before 2026-11-20, which the earlier
  judgment had not read: the 407 on `main`'s first-parent line that change Python, outside the
  ranges earlier field tests reviewed, and, from the second round on, the four committed since.
  Each was analyzed deterministically, as in the earlier judgment: 367 analyses read a file, 41
  none, and 3 exceeded the diff limits.
- **Each round's criterion.** In sample, on the 2026-12-08 corpus, the development cases, the
  field analyses, and this corpus: findings and test selection unchanged everywhere, and only the
  cards named in advance moving. Out of sample: no joined card judged to join unrelated changes or
  to repeat another (C1); and where the change moves a card, its new card judged useful more often
  than the old, with at most one useful card lost (C2).
- **Round 1, the first three changes: C1 failed, 11 of 12 right.** In sample, the four wrong joins
  split and nothing else moved, but for one side effect: burgess's d8d6fab reaches the cap of 100
  obligations, and `_Extractor`'s own obligation now pushes one more out, with the cap's warning.
  Out of sample, the change moved two cards. The new one was useful for a cache's refresh, whose
  state it now asks for, where the old was not; neither was useful for two helpers of a replay.
  C2 held. The wrong joined card was `_take_passage`'s, the fourth change's cause.
- **Round 2, the fourth change: C1 failed, 11 of 12 right.** Its first version also cut the
  relation to the class's own finding, and failed a test where a constructor added to a class there
  before joins that finding, whose changed line is the `pass` it replaces; it was amended to keep
  that relation before any run. In sample, only `_take_passage`'s card moved: it has an obligation
  of its own, through `kg_propose`. Out of sample nothing moved, so C2 had no items. The wrong
  joined card was distiller's, the fifth change's cause.
- **Round 3, the fifth change: C1 held, 9 of 9 right.** In sample, three cards moved, each judged
  before and judged again, all right. distiller's two removed functions share "Assert what `run`
  now prints", whose Given quotes the calls it replaced. Two cards judged right before stay right
  with the changed call that replaced their removed helpers: burgess's `_arm_beats`, with
  `ideation`'s validation rather than its boundary, and, in the 2026-12-08 corpus, two removed
  functions of a script, with its changed call rather than its handler. The checks had named the
  first two; the third was added to the cards judged again before any item was built. Out of
  sample nothing else moved, and the nine joined cards left unjudged were all right.
- **Where it stands.** Of the 33 joined cards in this corpus, 32 were judged right where the change
  leaves them. The other, the two helpers of a replay that round 1 showed as a moved card, was
  useful in neither version: their shared obligation asks only that the replay no longer raises
  `NotImplementedError`, not for the line they log. No round moved a development case or a field
  analysis, so #196's five development joins and three field pairs hold. No finding, candidate
  test, schema, golden, or benchmark measure changes.
- **Fitted to these cards.** Each change was written after reading the card it fixes, and judged
  on cards not yet seen. This corpus has none left, so the next field judgment is the next unseen
  test.

## The changes of 0.31.0 to 0.35.0, judged out of sample (2026-12-08)

Releases 0.31.0 to 0.35.0 each shipped a change whose last criterion was out of sample, the next
field judgment: a side-effect call's obligation written from the call that changed, one card for a
symbol added or removed beside the change that holds its obligations (both 2026-12-05), and four
inputs that tell code from a plausible slip, a compound filter's conditions and a selection's
(2026-12-06), a value's exact type and a number compared with (2026-12-07). The Action's field test
then analyzed no Python file after 2026-12-04, so the judgment was made on other repositories of
the project's author, which no measure had read, against a criterion written before any of them was
analyzed. Four of the five changes it could judge failed their criterion. What follows for each is
decided apart, and recorded with it.

- **The corpus.** Every commit on the first-parent line of `main` from 2026-11-20 to 2026-12-08
  that changes Python, in burgess, adaptive-policy-compilation, mutation-study, distiller, and one
  private repository: 161 commits, each analyzed from its first parent, deterministically, with
  every release from 0.30.2 to 0.35.0. 143 analyses read a file, 15 none, and 3 commits exceeded
  the diff limits.
- **The items.** Each change's items are what changed between the release before it and its own:
  30 side-effect obligations, 285 compound-filter clauses, 69 first-item clauses, 190 thresholds,
  13 joined cards, and no exact-type clause. Nothing else differed between any two consecutive
  releases, in any of the 143 analyses that read a file. Twelve of each kind were drawn with a
  fixed seed, and the author judged the 60, each with a note: a clause useful, indifferent, or
  misleading; a side-effect obligation's former and new text, shown side by side in an order drawn
  at random, each useful or not; a joined card right, joining unrelated changes, or repeating
  another card.
- **The side-effect obligation holds.** The new text was useful for 12 of the 12 obligations and the
  former template for 4, and no former text was useful where the new one was not. Each former text
  judged not useful could not tell the change apart, most often because a test of it would pass on
  the code before the change, where the call already happened. Each new one asks what the call now
  writes, prints, or leaves, or what it is passed. Out of sample, 5 of the 30 obligations do not
  keep the former Given, against a condition of the measure: a call that leaves the process falls
  to the scenario for its arguments, which quotes that call alone.
- **The threshold fails, with 2 of 12 misleading.** 10 were useful. In the two others the result
  does not turn on the number named: in one, another condition decides the outcome on both sides of
  it; in the other, the boundary that matters is the subject against another field. The threshold
  is removed, as its entry below records.
- **The compound filter fails, with 4 of 12 misleading.** 5 were useful, and 3 indifferent: filters
  whose own tests already fail each condition alone. Three of the misleading ones ask for an item
  that fails one condition alone where the conditions depend on each other: in mutation-study,
  `cols and cols[0] == 'FAILED'` over a line split by tabs, where `cols` is never empty; in burgess,
  a `has_span` that guards a call reading the span, and an empty `unsupported` that leaves
  `waits(...)` false as well. The fourth names a filter whose effect the method does not return.
  The filter is removed, as its entry below records.
- **The first item fails, with 8 of 12 misleading.** 3 were useful and 1 indifferent. Five of the
  eight select by an equality on a key that valid data holds once, as burgess's `e.id == item_id`,
  or `r.sha256_text == text_sha`, where `kg_source_add` refuses a second source with the same text:
  two items that pass would be a duplicate the data cannot hold. Two are its tail on a compound
  filter whose conditions depend on each other, and one loops over a pair of candidates, where one
  failing before two passing cannot happen. Seven of the eight compare with `==`, and none of the
  four others does. The selection is removed, as its entry below records.
- **The joined card fails, with 4 of 12 joining unrelated changes.** 8 were right. In the four, the
  shared obligation cannot see what the joined symbol does, and the join is `obligations._folded`'s,
  made before the brief, through the symbols the call graph relates. In burgess's `evidence.py`, the
  call graph takes the `super().__init__(...)` of `EvidenceError.__init__` and of
  `_Extractor.__init__` each for a call to the other, so the two constructors joined; and
  `CallGraph.users`, which reaches a symbol from any name that reads alike, counts the dataclass
  `Copy` among `_Extractor`'s users, since its field `extractor` reads like it, so the parser and
  its methods joined `Copy`. The other two are helpers whose work is a state change, a cache's
  `_keep` and a method that picks the reads a log records: they return nothing, so they count as
  weakly anchored and fold into a related symbol's obligation, which does not see that change.
  Without the card, each of the four would again be a card that repeats another's obligation. The
  card stays, and what led to the four is fixed, as the entry above records.
- **The exact type stays open.** No change in the 143 analyses compares a value's exact type, so
  its criterion waited for another judgment. It failed on 2026-12-10, on older commits of the same
  repositories, and the exact type is removed, as its entry below records.

## Two items under one key, measured and left out (2026-12-07)

The survey that led to the compound filter (2026-12-02) found a sixth shape, its last: code that
gathers or counts items by a key, as `groups[key].append(item)`, `groups.setdefault(key, [])`,
`counts[key] += 1`, `Counter(...)`, or `len({...})`. Two items with one key tell such code from a
slip that keeps the last item, counts by another key, or keeps apart what it should join. In the
Action's field test, claim-ledger's commit 32ab858 added `_by_configuration`, which groups turns by
`record.read_config_baseline(root, t["session"])`, the configuration their session opened with.
The note on what the analysis missed asked for two sessions with one configuration hash: the
summary must gather their turns in one group and say they come from two sessions. No obligation
named them. The shape was measured in two variants, each against a criterion written before it
ran. Both failed, and neither was taken up.

- **What was measured.** A hint for each statement of a function's own code that gathers or counts
  by a key in a `for` loop whose item the key reads, its target or a name the body assigns from
  it, and for each `Counter(...)` or `len({...})` of one generator. Left out were keys no two items
  share, as the index `enumerate` yields, a number of `range`, a mapping's key from `.items()` or
  `.keys()`, or a set's element, and a loop inside another whose keys come back on each outer
  pass. Last among its inputs, the first scenario named "two items with the same `K`" or, where the
  key is computed from one part `F` of an item, "two items with different `F` and the same `K`":
  at `_by_configuration`, "two items with different `t['session']` and the same
  `record.read_config_baseline(root, t['session'])`".
- **Development cases.** Nothing changed in the 180 cases, and no benchmark measure or count
  moved: 468 findings, 450 obligations, and 370 cards.
- **Field replay.** In 7 of the 22 judged field analyses, 13 obligations named two items under one
  key, the note's among them, and each asked for two items that can share their key. Some were
  useful: `_patterns` counts the distinct commands its entries ran, which two runs of one command
  tell from a count of entries, and `_departs` compares two `Counter`s, which two claims of one
  type and verdict tell from a comparison of sets.
- **Out of sample, the first variant.** After the tie input (below), whose phrases at large were
  wrong about a quarter of the time, this criterion added a reading of them: every phrase at the
  head of the 30 development repositories and the two field ones, of which at most a tenth could
  ask for two items its loop never gives one key, or for the wrong two. 89 of 21,069 functions
  gather or count so, and 19 of their phrases, about a fifth, did. Ten were a gather in a loop
  inside another, whose keys meet across the outer one; two a container that moves with the item,
  as a trie walked down; three a loop over a mapping's keys the exclusions missed, as `.lists()`;
  two a phrase with a different `F` where only one `F` gives each key; one a literal tuple of
  distinct names; one a `while` loop's index.
- **Out of sample, the second variant.** Written from those 19, it named a group only where the
  statement sits in one loop, a `for` loop, whose item its container does not read. It also left
  out a loop over `.lists()`, over a literal of distinct constants, or over a mapping it looks each
  key up in, and named no different `F` over a lookup. On the corpus it kept 12 of the 13, the
  note's included; at the 32 heads none of its 64 phrases failed, and eight realistic ones of the
  first variant went with the 19. Since it was built from those, its test was 12 other
  repositories, fixed before any was cloned: kombu, trio, oauthlib, python-semver, python-dotenv,
  sphinx, celery, jinja, aiohttp, mypy, pylint, and scrapy. Of their 27,232 functions, 71 gather
  or count so, and 17 of the phrases, about a quarter, ask for two items that cannot share the key
  or for the wrong two, each of a kind the variant was not built against. Seven are a `setdefault`
  that fills in a default for names that come once, as scrapy's `Request.to_dict` over the class's
  attribute names, where what collides is a key the dictionary already holds; three a loop over a
  set made before it, or over `dir()`; five keys the domain keeps distinct, as the module names of
  one build or the keyword names of one call; two keys that meet only across calls or runs.
- **What would reopen it.** In the field the input was right every time; at large about a fifth
  to a quarter of its phrases miss, and the rules written against one sample's failures met new
  ones in the next. What tells them apart is what a key means, a default filled in or a name the
  domain keeps unique, which the code's form does not show. Another variant would need its own
  sample, fixed before it is written, as the second had.

## Two items that tie on an order's key, measured and left out (2026-12-07)

The survey that led to the compound filter (2026-12-02) found a fifth shape: code that orders items
by a key and settles a tie by their order. `max` and `min` keep the first of the items tied for the
greatest or the least key, and `sorted` and a list's `sort` keep the order of the items that tie.
In the Action's field test, claim-ledger's commit fa23454 changed `last_session` from sorting
`(mtime, session)` tuples and taking the last, which the greatest session id won on a tie, to
`max(written, key=written.__getitem__)`, which the first entry wins. The useful note on its finding
asked to cover ties, whose winner the change had moved; no obligation named one. The shape was
measured against a criterion written before either of two variants ran. Both failed it, and
neither was taken up.

- **What was measured.** A hint for each call of a function's own code to `max`, `min`, or `sorted`
  with one positional argument and a `key=`, or to a list's `sort` with a `key=`, leaving out a key
  that keeps every two different items apart: the item itself, alone or in a tuple, or a dict's
  key, `[0]` of an `.items()` pair. Last among its inputs, the first scenario named "two items of
  `written` that tie for the `max` by `written.__getitem__`, the first of which must win", or, for
  a sort, "two items of `X` that tie on `K`, which must keep their order". The second variant also
  let the scenario an output contract's finding joins beside its changed return, written from the
  change that feeds the value, name the inputs its own change quotes. `last_session`'s `max` is
  such a change, and the return the first scenario is written from does not quote it.
- **Development cases.** Nothing changed in the 180 cases, and no benchmark measure or count
  moved: 468 findings, 450 obligations, and 370 cards.
- **Field replay.** Of the 22 judged field analyses, six obligations on added callables named a
  tie. The second variant added `last_session`'s, the note's input, and nothing else: no joined
  scenario of the corpus named an input of another kind. Two of the six asked for a tie no two
  different items make, where the criterion allowed none. claim-ledger's `Side.worst` takes the
  `min` of verdicts by their position in `SEVERITY`, which only the same verdict shares, so no test
  can tell which one won. meal-manager's `stored_names_index` sorts dishes by name, and the catalog
  refuses a second dish of one name. The other four asked for ties that can happen, and read as
  indifferent, one perhaps useful.
- **Out of sample.** Over every function at the head of the 30 development repositories and the
  two field ones, 86 of 21,069 order so, and each phrase was read against its code. 56 ask for a
  tie two different items can make, in an order the result shows: more-itertools's `argmin`
  documents its first index, and werkzeug's `Accept` keeps the header's order for one quality. 23,
  about a quarter, ask for one no two different items make: a creation counter, a position, a
  primary key that ends a tuple, an Enum's values, a canonical `json.dumps` or `str`, or names the
  domain keeps unique, such as usernames. 7 leave it to an order no test sets, such as a glob's.
  Only two of the 23 keys show that in their code, so no rule over the code leaves the class out.
- **What would reopen it.** The input was right where a change moved a tie's winner. A rule for
  changed code alone would name it at `last_session` and nowhere else in the corpus, which cannot
  measure it; only cases outside the corpus could.

## A number a new function compares with, tested at it and next to it (2026-12-07)

The survey that led to the compound filter (2026-12-02) found a fourth shape the change's own
obligations missed: a new function that compares a value with a number written in its code. In the
Action's field test, claim-ledger's commit 6c00f52 added `ago`, which turns seconds into "less than
a minute ago", minutes, hours, or days at `minutes < 1`, `minutes < 120`, and `minutes < 48 * 60`.
The useful note on its finding asked to check the limits of 60 seconds, 2 hours, and 48 hours with
values just below, at, and above each; the obligation asked only for each outcome.

- **What extraction records** (`extract.input_hints`, the kind `threshold`). Each pair of a
  comparison joined by `<`, `<=`, `>`, or `>=`, each adjacent pair of a chain such as `0 <= x < 10`
  too, one side of which is a number written as a literal and the other no constant
  (`extract.threshold_pairs`): an int or a float, not a bool, `-` of one, or `+` or `*` of two, as
  `48 * 60`. A named constant, a power, or a difference is no such number, and a lambda's or a
  nested function's comparison is code of its own. The number is read without computing it, since
  the code is the repository's. The hint is the pair as code, and spans the comparison. Many
  functions compare numbers so, so the thresholds are capped apart from the other hints, and push
  out none of them.
- **The obligation** (`evidence_scenarios._input_phrases`). Only an added symbol's finding names
  it: a changed comparison's boundary is the boundary scenarios'. Last among the inputs, the first
  scenario names the value the first threshold orders at each number it is compared with, and next
  to it on the other side of where the comparison turns: just below for `<` and `>=`, just above for
  `<=` and `>`, mirrored where the number is on the left. So "a case where `minutes` is exactly
  `1`, `120`, or `48 * 60`, and one where it is just below each", or "... just above `0` or just
  below `10`" where they turn different ways, the numbers ordered by value, at most four. The two
  values tell the code from `<` for `<=` and from a number off by one, and neither is one the value
  cannot take where the code compares it: `len(xs) > 0` asks for `0` and just above it, not `-1`.
  The phrase reads the pair's text again (`extract.threshold_parts`). A text redaction changed names
  nothing, since `[REDACTED]` parses as a list, nor does one as long as the hint's limit, which may
  have been cut to another number.
- **Measured** against a criterion written before the change ran:
  - **Development cases.** Two obligations change, both on added callables the labels expect no
    category for: click's pull request 3777, whose `_less_uses_raw_mode` now asks for a token of
    length 1 and one of length 2, a lone `-` and `-r`, and packaging's pull request 1372, a
    benchmark that compares `len(group) <= 1`. No benchmark measure or count changes: 468
    findings, 450 obligations, and 370 cards.
  - **Field replay.** Of the 22 judged field analyses, five obligations change. `ago`'s names the
    note's limits. Four more name a count or a length at a number and next to it: meal-manager's
    pull request 68, with 0, 1, and 2 earlier days, the plural among them, and three on
    claim-ledger, the `count` of 0 that `pick_carriers` refuses, a carrier in one pass or two, and
    `name` against `name ×2`.
  - **Speed.** `tests/performance`, timed six times in each tree and in both orders, moves within
    its run-to-run range, and the full service, which runs the new extraction, reads the same in
    both. Two tests read 0.01 seconds slower in both orders; timed alone, alternating the trees,
    each read the same.
  - **Volume.** Over every function at the head of the 30 development repositories and the two
    field ones, 782 of 21,069 compare a number so, and would name it if added. Of a sample of 40
    of their phrases, none asks for a value the code cannot take.
- **One reading to know.** Each pair is read alone, not the conditions before it in an `and`.
  humanize's `math.isinf(value) and value < 0` would ask for `0` and just below it, which never
  reach the comparison; of the 1,238 thresholds at those heads, 2 stand behind such a guard.
- **Fitted to this note.** The shape came from the survey this note led to, so the next field
  judgments are the first unseen test.
- **Removed (2026-12-08).** Judged out of sample on the author's other repositories (see "The
  changes of 0.31.0 to 0.35.0, judged out of sample"), 10 of 12 thresholds were useful and 2
  misled: in one, another condition decides the outcome on both sides of the number named; in the
  other, the boundary that matters is the value against another field. The criterion allowed no
  misleading clause, so a threshold is no hint any more, and the ten useful clauses go with the
  two. The obligations read as before it; the compound filter's entry, removed with it, records
  what that changes. A variant that reads what decides the outcome around the comparison would
  need items not yet judged.

## A value's exact type, tested with an instance of a subclass (2026-12-07)

The survey that led to the compound filter (2026-12-02) found a third shape the change's own
obligations missed: a test of a value's exact type. In the Action's field test, meal-manager's pull
request 62 added `_is_deliberate_error`, which returns `type(exc) in (ValueError, LookupError)`. The
note on what the analysis missed asked for a subclass such as `KeyError`, which the code logs as an
error with its traceback where an exact `LookupError` is a warning. The pull request's own test held
one; the obligation did not name it.

- **What extraction records** (`extract.input_hints`, the kind `exact`). A comparison of one
  operator one side of which is `type(x)`, the builtin's form of one plain argument:
  - `is`, `is not`, `==`, or `!=` a type, on either side, which may itself be `type(y)`;
  - `in` or `not in` a tuple, list, or set of types written in place, or an expression that holds
    them, as `_ATOMIC_TYPES` or `self.ERRORS`.

  A type is a name, an attribute, an item, or what a call returns; a constant or a display is
  none. A type no class can subclass names no instance of one: `bool`, `memoryview`, `range`,
  `slice`, the type of `None`, `...`, `NotImplemented`, or a bool, and the `types` module's fixed
  types (`extract.FIXED_TYPES`: every type Python 3.11 to 3.14 refuses as a base, which a test
  checks on the running Python). A listing written in place keeps its other types and gives no
  hint when none is left, and one with an element written with `*` gives none. `x.__class__` and
  `type(x).__name__` are left out, as the survey left them. The hint is the comparison as code,
  and spans it.
- **The obligation** (`evidence_scenarios._input_phrases`). Last among the inputs, the first
  scenario names "a case where `exc` is an instance of a subclass of `ValueError` or
  `LookupError`", or "... of a type in `_ATOMIC_TYPES`" for types held elsewhere. The exact test
  rejects that instance where `isinstance` takes it, so a slip from one to the other gives another
  result. The phrase reads the comparison's text again (`extract.exact_type_parts`), and a text
  redaction changed names nothing, since `[REDACTED]` parses as a list. A changed symbol's finding
  names it only where its evidence quotes the comparison.
- **Measured** against a criterion written before the change ran:
  - **Development cases.** Only attrs's pull request 1636 changes, in one obligation's input.
    `astuple` now skips `has()` for a value whose type is in `_ATOMIC_TYPES`, and the obligation
    names a value of a subclass of one, which reaches `has()` again and must give the same tuple:
    the claim the case's label makes. No benchmark measure or count changes: 468 findings, 450
    obligations, and 370 cards.
  - **Field replay.** Of the 22 judged field analyses, only pull request 62 changes, in the one
    obligation the note asked to name the subclass in.
  - **Speed.** `tests/performance`, timed six times in each tree and in both orders, moves within
    its run-to-run range. One test read 0.01 to 0.02 seconds slower; its timed call runs none of
    the new code, and timed alone, alternating the trees, it read the same.
  - **Volume.** Over every function at the head of the 30 development repositories and the two
    field ones, the hint marks 31 of 21,069 functions, and none compares with a class no subclass
    of can exist.
- **Two readings to know.** `type(x) is not object` asks for an instance of a subclass of
  `object`, which is any value but a bare `object()`. `type(a) is type(b)` takes its left side as
  the value, "a case where `a` is an instance of a subclass of `type(b)`", the same input as `b`
  of a subclass of `a`'s type.
- **Fitted to this note.** The shape came from the survey this note led to, so the next field
  judgments are the first unseen test.
- **Removed (2026-12-10).** Judged out of sample on older commits of the author's other
  repositories (see "A value's exact type, judged out of sample and removed"), 9 of 12 clauses
  misled: each named `list`, `str`, or `dict` for a value a JSON or TOML decoder built, which is
  never an instance of a subclass. The criterion failed, so an exact type test is no hint any more,
  and the obligations read as before it. A hint keeps its first and last line, which a key written
  over several lines uses. On the 582 commits of that judgment, the 14 obligations it had changed
  lose the clause and nothing else changes. On the 180 development cases and the 22 judged field
  analyses, the one it changed in each, attrs's pull request 1636 and meal-manager's pull request
  62, reads as before it. A variant that names only a `bool` where code compares with `int` would
  keep the useful clause, but it would be fitted to these twelve, and that corpus holds three such
  clauses, all judged, so it would need items not yet judged.

## A selection's conditions, failed before two items pass them (2026-12-06)

The survey that led to the compound filter (2026-12-02) found another shape the change's own tests
missed: code where the first item that passes some conditions wins. In the Action's field test, two
notes judged useful asked for the input it calls for:
- claim-ledger's push 32ab858, `_kept`: a turn whose claims carry a malformed route, then a valid
  route A, then a valid route B, of which `if what['route'] is None and isinstance(route, dict)`
  must keep A;
- claim-ledger's push 726e2e1, `_stale_because`: a write the check covers must still make it
  stale when another write comes first.

- **What extraction records** (`extract.input_hints`, the kind `first`). The conditions of a
  selection, each a line of the text:
  - an `if` that a `for` loop runs for each item, in its body or inside an `if`, `with`, or `try`
    of it but not inside an inner loop, whose own body returns a value made from the item, or
    assigns one and breaks;
  - such an `if` that also tests `slot is None` and whose body assigns the slot, which keeps the
    first item passing the other conditions; the slot's `none` input is dropped, since its being
    `None` only says no item was kept yet;
  - `next` of a generator with conditions whose element reads the item.

  A value is made from the item when it reads the loop's target, an enclosing loop's, or a name
  the loop's body assigns from one of them. A `break` that keeps nothing, which is a stop
  condition, a return of a constant, a value made from the request alone, and a `while` loop are
  no selection. The hint spans the `if` up to what its body takes, or the `next` call.
- **The obligation** (`evidence_scenarios._input_phrases`). After the other inputs, the first
  scenario names the symbol's first selection: "an item that fails `C` before two that pass it,
  the first of which must win", or "an item that fails one of `A` and `B` before two that pass
  both, ...". A slip that keeps the last item passing, or stops at the first item, gives another
  result. Where the selection's conditions are the symbol's first filter, the filter's phrase
  goes on instead: "..., and one that fails only `B`, before two that pass both, the first of
  which must win". A changed symbol's finding names the selection only where its evidence
  quotes one of its conditions.
- **Measured** against a criterion written before the change ran:
  - **A first variant failed it.** It counted every name the loop's body binds as the item's, and
    so named django-oauth-toolkit's pull request 1931, where `AuthorizationView.get` returns a
    redirect whose `uri` the body makes from the request alone: any token passing gives the same
    redirect, a difference no test can see. An addendum written before the second variant
    narrowed the rule to values made from the item, and `next` to an element that reads it.
  - **Development cases.** No obligation changes, so no benchmark measure or count does: 468
    findings, 450 obligations, and 370 cards. The two stop-condition breaks the survey found,
    apscheduler's pull request 1158 and packaging's 1460, stay unnamed.
  - **Field replay.** Of the 22 judged field analyses, four change, one obligation each, and
    nothing else does. `_kept` names an item failing `isinstance(route, dict)` before two that pass
    it, and no longer asks for `what['route']` being `None`; `_stale_because` names an item failing
    `_covered(path, globs)` before two that pass it. `install` (6c00f52) and `NameIndex.variant_of`
    (meal-manager's pull request 75) end their filter's phrase with the selection, where their
    notes asked for nothing more.
  - **Speed.** `tests/performance`, timed six times in each tree and in both orders, moves within
    its run-to-run range. One test read 0.01 to 0.02 seconds slower; its timed call runs none of
    the new code, and timed alone, alternating the trees, it read the same.
  - **Volume.** Over every function at the head of the 30 development repositories and the two
    field ones, the hint marks 192 of 21,069 functions.
- **Two readings to know.** An equality on a key no two items share, as an index `enumerate`
  counts, asks for two items that pass it, which cannot exist; the volume scan found one, pycasbin's
  `__getitem__`. An item the loop skips with `continue` before the selection, as `_stale_because`'s
  absolute path, is not named.
- **Fitted to these notes.** The shape came from the survey these notes led to, so the next field
  judgments are the first unseen test.
- **Removed (2026-12-08).** Judged out of sample on the author's other repositories (see "The
  changes of 0.31.0 to 0.35.0, judged out of sample"), 8 of 12 clauses misled, five by the reading
  above: an equality on a key that valid data holds once asks for two items that pass it, which
  cannot exist. The criterion failed, so a selection is no hint any more, and the obligations read
  as before it. Of the 143 analyses of that judgment, the 69 obligations it had changed lose its
  phrase, 64 back to their 0.32.0 text and five keeping the threshold 0.35.0 added, and nothing
  else changes. The 180 development cases do not change, and in the field replay the four
  obligations it changed read as before it, `_kept` asking again for `what['route']` being `None`.
  Whether a key holds once or repeats is what it means, which the code's form does not show, so a
  narrower variant would need items not yet judged.

## A compound filter's conditions, each failed alone (2026-12-06)

The first discriminating inputs (2026-12-02) left "a filter of several conditions" for later. In
the Action's field test, four notes judged useful asked for exactly that input, an item failing
one condition of a compound filter, which the change's own tests lacked:
- claim-ledger's push 6c00f52, `install` in `tools/ship.py`: a plugin listing that mixes other
  plugins, scopes, projects, and malformed entries, of which only the plugin at local scope in the
  project is returned;
- meal-manager's pull request 55, `JsonHistoryRepository.reinstate_event`: an event already
  active, and an id that is not there;
- the same pull request's `JsonFridgeRepository.consumable`: names that are absent, and ones whose
  count `consume` would not reduce;
- claim-ledger's push 1a21ac9, `_reached`: an earlier failure counts only for the `check_id` the
  claim rests on.

- **What extraction records** (`extract.input_hints`, the kind `filter`). The conditions of a
  compound filter, each a line of the text:
  - a comprehension's condition of two or more parts, its `if`s or the operands of an `and`, and
    those of an `and` inside it;
  - the `and` that an `if` directly in a `for` loop's body tests, when the `if` keeps the item,
    with `.append` or `.add`, returns, yields, or skips to the next.

  An `or`, a `while` loop, an `if` outside a loop, and one whose body does anything else are no
  filter. Code in a lambda or a nested definition is code of its own, as for the other kinds.
- **A hint's lines.** Every hint records its first and last line, and a delta carries one any line
  of which the diff changed (`ast_diff.analyze.changed_inputs`). A filter often spans lines, and a
  condition added to it on a line of its own changes the filter but not its first line. A key
  that a tuple spreads over two lines counts the same way, which moved nothing in either corpus.
- **The obligation** (`evidence_scenarios._input_phrases`). After the other inputs, the first
  scenario names the symbol's first filter: "an item that fails only `A`, and one that fails only
  `B`", or "for each of `A`, `B`, and `C`, an item that fails only that condition". Such an item
  tells the code from a slip that drops or flips the condition. A changed symbol's finding names
  the filter only where its evidence quotes one of its conditions, as for every other input.
- **Measured** against a criterion written before the change ran:
  - **Development cases.** No benchmark measure or count changes: 468 findings, 450 obligations,
    and 370 cards. One obligation names a filter: django-oauth-toolkit's pull request 1931, where
    `AuthorizationView.get` answers with the first token that covers the scopes, claims, and
    resources asked for. Two cases whose changed code holds a filter do not name it.
    django-rest-framework's pull request 10021's finding quotes four other assignments, and the
    filter only as it was before. packaging's 1460 joins `_difference_ranges`'s finding to the
    obligation of `VersionRange.difference`, which keeps its own text.
  - **Field replay.** Of the 22 judged field analyses, nine change, through eleven obligations,
    and nothing else does. The four obligations above name every condition of their filter. On
    four more, the notes say the change's tests already hold such inputs: `_calibrate`'s false
    positives and negatives, both branches of `retract_latest_for_dish`'s date filter,
    `variant_of`'s exact and unrelated names, and the `DEBUG=1` that `mask_secrets` keeps. The
    others are `misplaced`, `earlier`, and `_own`. One analysis whose changed code holds a filter
    does not name it: abdcac2's `typed_by_route`, whose finding is written from another condition
    it changed, `lang not in langs`.
  - **Speed.** `tests/performance`, timed six times in each tree and in both orders, moves within
    its run-to-run range.
- **Two readings to know.** A condition that holds for a whole call rather than for each item, as
  `labels is not None` in `misplaced`, reads as an item that fails only it: a call without labels.
  A condition that guards the next ones, as `isinstance(entry, dict)`, cannot fail alone to the
  letter, since the next ones are not evaluated, but what it asks for, a malformed entry, is what
  `install`'s note asked.
- **Fitted to these notes.** The shape came from the survey these notes led to, so the next field
  judgments are the first unseen test.
- **Removed (2026-12-08).** Judged out of sample on the author's other repositories (see "The
  changes of 0.31.0 to 0.35.0, judged out of sample"), 4 of 12 clauses misled, three where the
  conditions depend on each other, so that an item cannot fail one of them alone, as in
  `cols and cols[0] == 'FAILED'` over a line split by tabs, where `cols` is never empty. The
  criterion failed, so a compound filter is no hint any more, and the obligations read as before
  it. A hint keeps its last line, which the exact type test uses. Removed with the threshold,
  which failed the same judgment, it leaves the 143 analyses of that judgment as 0.31.0 wrote
  them: the 430 obligations the two had changed, 285 by the filter and 190 by the threshold, 45
  by both, lose their phrase, and nothing else changes. On the 180 development cases and the 22
  judged field analyses, the 3 and the 16 obligations they changed read as before them, and
  nothing else differs from 0.31.0 but the exact type test's own clause, once in each. A variant
  that leaves out a condition guarding the next would need items not yet judged.

## The selection's order, measured against real red runs (2026-12-06)

"False findings left for later" proposed ordering the selection rather than trimming it: the test
files an obligation names as candidates first, then the rest, which keeps every test the selection
keeps, and so its guarantee. It was measured on the 54 red pull-request runs of 2026-11-08 that
`scripts/shadow_select.py` recorded, against a criterion written before any run was measured, and
it failed. The selection keeps its sorted order. Five choices are deliberate:

- **The recorded runs and selections.** Each run's base and head as recorded, analyzed
  deterministically at 52db7c0 under both of the record's configurations. Both selections equal
  the record's on the 53 runs measured, and the analysis's own selection equals `select`'s. One
  anyio run is left out: its 138 changed files pass the analysis's limit of 40.
- **The whole suite has an order too.** Where `select` runs the whole suite, the list is every test
  file of the head, and the order still applies to it.
- **Files, not minutes.** The measure is the share of the list run before the first failed file.
  Another order's minutes would need each file's duration, which no log gives.
- **The order pytest runs.** The baseline is the selection's sorted order where it narrows, and
  pytest's directory walk for the whole suite.
- **Cheaper orders beside it.** Changed test files first needs only the diff. The selection's own
  tiers, the files that changed, then those that load a changed file, then those that reach one
  through others, need no analysis either.

With documentation ignored, the criterion asked candidates first to bring the first failure earlier
in at least twice as many runs as it brought it later, to halve the median share, to still win more
runs than it lost without anyio's, and to delay no first failure by more than a quarter of the
list. It halved the median, from 0.615 to 0.273, and delayed no first failure by more than 16% of
the list, but over 51 runs it won 15 and lost 14, and without anyio 10 and 10. By default, with the
whole suite in 42 of 53 runs, it won 15 and lost 14 and moved the median from 0.581 to 0.357.
`docs/evaluation.md` has every order's figures. Read run by run, after the criterion had decided,
two things explain the result:

- **Half the red runs fail for something the change did not do.** In 27 of the 51, every failed
  file also failed within three days on the base branch or in another pull request: dateutil's
  `test_tzpath_data.py` in all ten, django-oauth-toolkit's browser test, anyio's plugin and socket
  tests. No order drawn from the change brings those forward, and they hold 10 of the 14 losses.
- **Where the change failed a test, the candidates miss the change's own tests.** In the other 24,
  candidates first brings the median share from 0.419 to 0.033, 12 runs earlier and 4 later. The
  candidates leave out the test file the change edits or adds and that fails: in attrs's pull
  request 1652 (`tests/test_make.py`) and marshmallow's 3101 the cap of five candidates fills from
  other files, and in anyio's 1329 every candidate is `tests/test_to_process.py`, not the test file
  the change adds. The changed test files, then the candidates, bring the median share to 0.005,
  16 runs earlier and 2 later.

That order looks better, but it was chosen after reading these runs, which settle nothing about it.
Taking it up would take a criterion written first and red runs after 2026-11-08. An order also pays
only where a run stops at its first failure, as `pytest -x` does: a full run reports the same
failures in any order.

## One card for a symbol added or removed beside the change that holds its obligations (2026-12-05)

`obligations._folded` lets a private symbol added or removed share the obligation of a related
finding: the code that calls an added one, the code whose calls stopped naming a removed one, or
another symbol of its class. Its finding kept a card of its own, though, and that card showed an
obligation naming another symbol. In the Action's field test, three judged pairs of claim-ledger
cards held exactly the same obligations, and each time one card repeated the other:
- push 1925b2e's new `_stamp`, judged noise because it repeats the obligation of `_payload`, which
  calls it;
- push 46c48ae's new `_tokens`, judged noise because its obligation asks only for a generic output
  of `mask_secrets`, which calls it and whose card was judged useful;
- push 0c45914's new `_Turn` and `_judge`, whose signature now takes one, both judged noise, and
  `_judge`'s note says it repeats `_Turn`'s obligation.

- **The rule.** `renderer._duplicate_groups` first groups one symbol's findings (#149) and a
  function with the code nested in it (#161). Then a group whose findings are all symbols added or
  removed, by every piece of their evidence, joins the first other group that holds all of its
  obligations. The card says "Changes to several symbols: the same test obligations cover them."
  - **What keeps its card.** A finding of any other kind keeps its card, as #149 and #161 already
    held, since it says how its own code changed and the other card does not. So does a group the
    overflow obligation `to-000` covers, since that obligation collects the high-risk findings past
    the cap, which need have nothing else in common. A review question keeps its own card too.
  - **What stays.** The analysis keeps each finding, so the JSON, the obligations' links, and
    every benchmark measure stay as they were.
- **The first variant failed the suite.** It was measured against a criterion fixed before it ran,
  and it let any card whose obligations another card holds join that card. On the corpora it held:
  nothing else moved, the three pairs became one card each, and each development card it changed
  read as one change. But it failed four tests of #149's and #161's guarantee that a finding of
  another symbol, or a function with code or an obligation of its own, keeps its card. In each of
  the eight groups it formed, every card but one was a symbol added or removed. So the rule above
  lets only those join, with one more condition written before it ran: the existing card tests
  pass unchanged.
- **Measured on dev.** On the 180 development cases only the brief's list of findings changes.
  Five cases change, and the brief lists 370 cards where it listed 380:
  - stamina#157: `_RetryContextIterator.__aiter__`, with the removed `_exit_cms` and
    `_make_before_sleep` and the added `_make_hook_callbacks.before_attempt` that replaced them;
  - werkzeug#3322: `_FileWrapper.__init__`, whose buffer size default changed, with the class's
    removed `seek`, `seekable`, and `tell`;
  - werkzeug#3331: `_log`, with the removed `_ColorStreamHandler` and its `__init__`, which it
    stopped calling;
  - packaging#1460: `VersionRange.difference`, with the new `_difference_ranges` it calls;
  - redis-py#4580: `Pipeline._execute_pipeline`, with the removed `_pack_commands` it stopped
    calling.
- **Measured on the field.** On the 22 judged field analyses, replayed, the three pairs above
  become one card each and nothing else changes: 212 cards where there were 215. No card judged
  useful joins another judged useful.
- **Fitted to these notes.** The rule was written after reading the notes it is measured against,
  so the next field judgments are the first unseen test.
- **Judged out of sample (2026-12-08).** On the author's other repositories, 4 of 12 joined cards
  joined unrelated changes (see "The changes of 0.31.0 to 0.35.0, judged out of sample"). Each join
  was `obligations._folded`'s, which the card only shows, so the rule stays. Five causes in what
  `_folded` relates and links were fixed, and judged on unseen commits (see "What a symbol added or
  removed joins, fixed and judged on unseen commits").

## A side-effect call's obligation, written from the call that changed (2026-12-05)

Every side-effect call change got one scenario: "Verify the side-effect occurrence of the changed
call", run "with the external effect observed", where "the write, event, warning, or notification
happens exactly as intended". Of the eight field cards judged with it whose analysis is kept, six
were noise. claim-ledger's `misplaced` printed two more counters under the same conditions, and
`contrast.py`'s `main` printed the report with lines about carrier reports added; both obligations
asked whether the print happens, where what changed is what it prints. The two useful ones,
meal-manager's `IngredientSessionStore.persist` (pull request 52) and `JsonHistoryRepository._save`
(pull request 54), each passed a new argument to `atomic_write_json`, and both notes asked for what
the obligation did not say: the files the call leaves, not the argument it is passed.

- **What it asks now.** The effect calls are the changed calls whose callee holds one of the
  words the category is classified by, `SIDE_EFFECT_TERMS`, read by the same `rule_words`. The
  Given stays the whole changed-call text, as before.
  - A changed `print`, or a write to `stdout` or `stderr`, asks what the symbol now prints, the
    changed part included, rather than only that it prints. A changed warning asks for the
    warnings it emits, where one is due and where not. Both are regressions.
  - An effect call whose arguments changed asks what it leaves where it lands, the file, record,
    or message, for the case the changed arguments decide, rather than only the arguments the call
    is passed. A new effect call asks for its effect where it is due, and that nothing is left
    where it is not.
  - A long call recorded from shortly before where it changed, `…, target_damaged=damaged)`, is
    named by what the new side calls anew.
- **When it asks what any call finding asks.** No category changes, so a finding is still a side
  effect when the word is in its symbol's name or in an argument. When no changed call is an
  effect, it now gets the scenario its calls give any other category: seven development findings
  are side effects by their name alone (anyio's `send_fds` twice, `MemoryObjectSendStream` and its
  `close`, werkzeug's `send_file`, rq's `enqueue_scheduled_jobs`, urllib3's
  `_remove_path_dot_segments`), and click#3739's `_tempfilepager` by its `delete=False`. So does an
  effect call that was only removed, since the call text may count one fewer where it moved:
  starlette#3736 hoisted `self._remove_converter(route.path)` out of two branches into one place.
  An effect call that leaves the process and is only removed asks, as any such call does, what the
  symbol does without it, which reads a hoisted call as gone in every category.
- **The first variant failed on reading.** Measured against a criterion fixed before it ran, it
  held: nothing else moved, and the template was gone. But it quoted only the effect calls in the
  Given, which dropped what else changed: the reads `ship.py`'s `main` gained, which its note asks
  about, `append_event`'s new `self.damaged()`, and the `future.cancelled()` that anyio#1410's new
  call replaced. And it said that starlette's hoisted call no longer happens. The rule above keeps
  the Given and lets a removed effect call fall through, with one more condition written before it
  ran: every Given as before, and none saying an effect no longer happens.
- **Measured on dev.** On the 180 development cases, findings, cards, links, candidate tests,
  coverage statuses, and every benchmark measure are unchanged: 468 findings, 450 obligations, and
  380 cards. 13 obligations change: flask#5899 and werkzeug#3327 ask for the warnings emitted,
  redis-py#4580 what the changed call to `connection.send_packed_command` leaves, anyio#1410 the
  effect of the new call to `future.set_running_or_notify_cancel`, and the nine above what any call
  finding asks.
- **Measured on the field.** On the 22 judged field analyses, replayed, six obligations change and
  nothing else does.
  - `misplaced` and `contrast.py`'s `main` ask what they now print. `persist` and `_save` ask what
    the changed call to `atomic_write_json` leaves, as their notes do.
  - Not fixed: `ship.py`'s `main` now asks what it prints, where its note asks for the reads
    before and after the confirmation. `append_event` asks what its changed call to `self._save`
    leaves, which is the right check but `_save`'s too, where its note asks for one card. The
    three cards of file steps keep theirs.
  - Both print notes say the change's tests already check that output, so those two obligations
    now name a check that exists.
- **Fitted to these notes.** Both variants were written from the notes they are measured against,
  so the next field judgments are the first unseen test.

## A test names a symbol, for the order, only as written (2026-12-05)

Among candidate tests of one score, a test whose body names the changed symbol comes first. A body
was read as whole identifiers folded by `bare_name`, private underscores and case aside, so a name
in another case named the symbol too. In meal-manager's pull request 75, `update_fridge_inventory`'s
`HANDLER` is a function that 32 tests reach at one score. One older test loops over `for name,
handler in ...` and two subclass `logging.Handler`, so all three ranked before the two fridge tests
the change adds: its obligation cited one of them, and the other came sixth, past the cap.

- **The order now.** Only a body that spells the symbol's name as written, private underscores
  aside, names it for the order, and for a module's top-level code, each changed variable's. A
  name in another case still counts as a mention: it adds its 0.10 when no call reaches the
  symbol, it confirms a one-word test name, and it makes a test a candidate of its own rather than
  one entry for its file. No score changes, so no coverage status, test gap, or risk moves.
- **Why not the score too.** Two variants read the body in its own case for everything, measured
  against a criterion fixed before either ran: one everywhere, one only between a name in capitals
  and one that is not. Both put pull request 75's fridge tests back, and both failed elsewhere.
  - claim-ledger's `tools/daily_use.py` checks each label of a reading by hand against `LABELS` in
    `_hand_labels`, and counts by `FLAGGED`. The tests its pushes 22f0904, 241128f, and 1a21ac9 add
    pass `--labels` a file their `self.labels(...)` helper writes. Without the folded mention those
    tests stood only as their file, and three obligations lost the change's own tests.
  - psf/black#5643 adds a member to `Preview`, and `test_preview` and `test_blackd_preview` mention
    it only as `preview` and `PREVIEW`. Losing them, the findings on `Preview` went from a risk of
    43 to 48, two of them in the first variant and one in the second.
  - Case does not tell the two apart. Of the 46 mentions on the field's candidate lists that match
    only folded, 40 join a name in capitals with one that is not: 24 are `handler` or `Handler` for
    `HANDLER`, and 16 are `labels` or `flagged` for claim-ledger's constants.
- **Measured on the field.** The 22 judged analyses keep every finding, obligation, card, and
  risk. Only candidate lists change, in 19 obligations of 9 analyses.
  - Obligations citing a test their own change adds or edits go from 208 to 217 of 240, and none
    loses one. Cards citing one go from 192 to 197 of 214.
  - Of the 42 judged findings whose note names a test, 37 still cite it. Pull request 75's handler
    obligation cites both fridge tests, second and third, after the one test spelling `HANDLER`.
- **Measured on dev.** On the 180 development cases, findings, obligations, cards, and every
  benchmark measure are unchanged: 468, 450, and 380. Three lists change, in three cases, each
  giving a place to a test that spells the symbol: `test_feature_lists_are_up_to_date` for black's
  `Preview`, two tests of marshmallow's `Nested.schema` that use `schema`, and one of packaging's
  `Specifier`. Obligations citing their change's own test stay at 252 of 450.
- **Fitted after two misses.** This rule was written after the two variants failed, on the same
  cases, so it is fitted to them, and the next field judgments are its first unseen test.

## A change's own tests come before older ones of equal score (2026-12-04)

Among candidate tests of one score, the test mapper ranked by how much of the change each ran,
whether its body names the symbol, the words its name shares with what changed, and whether a call
reaches it. Nothing told a test the analyzed change adds or edits from an older one, and the cap of
five cut whichever came last.

- **What the field showed.** Two analyses the user judged on 2026-12-04 missed the change's own
  tests.
  - claim-ledger's push abdcac2 adds `contrast_run`'s `--carriers` and the test
    `CarriedTest.test_carriers_come_from_the_reports_the_corpus_annotates`, which both useful notes
    on `contrast_run` describe. 0.29.1 cited it. 0.30.0 follows the methods of a test's own class,
    so four `RunTest` tests that run another subcommand reach `contrast_run` through `main`'s
    dispatch, at the same score. Sharing the word `run` with it, they took four of the five places,
    and an older `ContrastTest` test took the fifth. All three of `contrast_run`'s cards lost the
    change's tests.
  - meal-manager's #75 adds two tests that turn down an ingredient's name in another form through
    `update_fridge_inventory`, which 32 tests call. At one score, older tests took the five places
    by name, and the user's note on the handler's card named the two it missed.
- **What a change's own test is.** A test is the change's own when its file is new or copied, or
  when its file's base revision holds no test of that name with the same code, as `ast.dump` writes
  it without positions. Lines added above a test move it without editing it, and a renamed file
  whose tests are unchanged owns none. Only the changed test files are read again, both revisions,
  within the test index's bounds. A file either revision of which cannot be read or parsed owns
  none of its tests, which may be old ones.
- **The order now.** Among equal scores, a test that ran more of the change by the coverage report
  still comes first, then one whose body names the symbol, then the change's own tests, then the
  shared words and the calls as before. No score changes, so no coverage status, test gap, or risk
  moves.
- **Why after the tests that name the symbol.** Placed right after the coverage share, own tests
  also went ahead of tests calling the symbol directly. In cecc7a9 that pushed
  `PairsTest.test_every_pair_gets_the_verdicts_and_the_ending_the_file_records` out of `judge`'s
  lists. It is the one test calling `judge` without the arguments its change made optional, and the
  user's note named it. After the tests naming the symbol it stays, and both field cases are fixed
  either way.
- **Measured on the field.** The 22 judged analyses of `field-replay` to `field-replay-6` and the
  seventh judgment keep every finding, obligation, card, and risk. Only candidate lists change, in
  122 obligations of 18 analyses.
  - Obligations citing a test their own change adds or edits go from 181 to 208 of 240, and none
    loses one. Cards citing one go from 170 to 192 of 214.
  - Of the 42 judged findings whose note names a test, 37 cite it, where 28 did. With own tests
    placed before the tests naming the symbol, 36 did.
  - abdcac2's four `contrast_run` obligations cite the `CarriedTest` test again. #75's handler
    obligation cites one of its two fridge tests; the other is sixth. Three older tests come
    before it because a local variable `handler` in their bodies matches `HANDLER`, since names
    match case-folded, and reads as a mention of the symbol. That match is older than this entry;
    the entry above takes it out of the order.
- **Measured on dev.** On the 180 development cases, findings, obligations, cards, and every
  benchmark measure are unchanged: 468, 450, and 380. 190 candidate lists change, in 76 cases.
  Obligations citing a test their own change adds or edits go from 179 to 252 of 450, and none
  loses one. Most of the 278 tests pushed out of a list reach the symbol through calls. A test
  naming the symbol gives way only to one of the change's own tests that names it too.
- **A test defined twice.** In rich#4075, `tests/test_console.py` defines `test_soft_wrap` twice,
  at both revisions. A file's tests are compared as Python keeps them, the last definition of a
  name, the one pytest runs, so the change, which adds only `test_print_empty_with_end`, owns
  neither of them.

## Pooled candidates keep each finding's order (2026-12-03)

The entry below left this for later. When findings share an obligation, their candidate tests were
pooled by score and then, within each test file, by name, the files taking turns. Among tests of
one score, the test mapper ranks a finding's candidates by how much of the change each ran, whether
its body names the symbol, the words it shares with what changed, and whether a call reaches it.
Pooled by name, a test lost all of that.

- **What the field showed.** In claim-ledger's push 46c48ae, `mask_secrets` shares its obligation
  with its helper `_tokens`. Its mapping put first `test_masking_never_raises_and_keeps_every_name`,
  which calls it. Five tests reaching `_tokens` through `build`, in the same file and at the same
  score, came first by name and took every place.
- **One finding's own obligation too.** A finding whose two scenarios write one obligation joins
  its own, and that alone sorted its list by name. more-itertools#1322's "Exercise the exact
  changed boundary in `peekable._get_slice`" lost the test the change adds,
  `test_slicing_negative_step_omitted_stop_read_bound`, which its mapping had put first.
- **The order now.** An obligation's candidates are pooled once every finding has joined it, from
  each finding's own mapping. Pooled as each joined, the list already pooled and cut stood for
  every earlier mapping. The order is by score, and among equal scores the files still take turns.
  Within a file, and among the files of one turn, each mapping's first choice of a score comes
  before any mapping's second. Of two first choices, the one of the finding that wrote the
  obligation comes first, then the others in the order they joined. A test two mappings choose
  takes its better place. An obligation that one finding alone stands for keeps that finding's
  order, as it did when no other finding joined it.
- **Measured on the field.** Of the four analyses' five pooled obligations, two change.
  `mask_secrets`'s now lists `test_masking_never_raises_and_keeps_every_name` first, and two more of
  `SecretMaskTest`'s tests. `_payload`'s only reorders. 51 of the 64 obligations cite a test their
  own commit adds or modifies, up from 50.
- **Measured on dev.** On the 180 development cases, findings, obligations, cards, and every
  benchmark measure are unchanged. 65 candidate lists change, in 51 cases:
  - 50 of the 91 pooled obligations, 19 of which now cite other tests;
  - 15 obligations that one finding wrote twice, 2 of which now cite other tests.

  Obligations citing a test their own change adds or modifies go from 178 to 179 of 343.
  packaging#1460 and more-itertools#1322 gain one, and redis-py#4583 loses one. Its obligation
  pools the mappings of three findings on `AbstractConnection.disconnect`, and one of them chose
  tests of the connection count. That mapping's second choice now takes the place of another's
  fifth, a test the change touched.

## A test runs the code of its own class (2026-12-03)

The notes of the sixth field judgment kept naming the test that checks a card, though the card
named none: 19 of the 64 obligations of four claim-ledger analyses cited no candidate test. Each
test the notes named reaches the code through a method of its own class. `RouteRunTest` and
`MainTest` call `self.run_main(...)`, which calls the module's `main`, and `DailyUseCase` calls
`self.run_tool(...)`. The index followed a test's helpers only among the file's functions, so a
test that reached `main` this way reached nothing.

- **What a test runs of its class.** A test runs these methods:
  - those it reads from its own instance or class, as `self.run_main(...)`, `cls.make(...)`,
    `super().setUp()`, or `Case.invoke(...)`, whatever its receiver is called;
  - the pytest fixtures of the class it asks for by parameter, and those it uses unasked;
  - the set-up methods a framework runs before each test: `setUp`, `asyncSetUp`, `setUpClass`,
    Django's `setUpTestData`, and pytest's `setup_method` and `setup_class`.

  Their code counts as the test's own, as a same-file function's does, and so do the file's
  functions they call. A class's methods include those of the bases it derives from in the same
  file, with every definition of a name along them, since an override may call the one it hides.
- **What it does not run.**
  - The same name on another object is that object's.
  - A tear-down only cleans up after the test.
  - A base imported from another file is not read.
  - A fixture no test asks for does not run.
  - A class the test's own does not derive from lends it nothing.
- **Measured on the field.** On the four analyses, every one of the 19 obligations gets a
  candidate. 14 more obligations cite a test that their own commit adds or modifies (36 to 50 of
  64), and none cites fewer.
- **Measured on dev.** On the 180 development cases, findings, obligations, cards, and every
  benchmark measure are unchanged. 16 candidate lists change, in 10 cases. One more obligation
  cites a test its own change adds or modifies (177 to 178 of 343), and none cites fewer. The
  set-up methods alone change two lists, in one case.
- **A reach through `main` takes every branch.** A test that calls `main` through its class reaches
  every subcommand of the module, as one calling `main` in its own body already did. claim-ledger's
  `RunTest` runs `measure_route.py run`, and its tests now tie with `ContrastTest`'s on
  `contrast_run`. Sharing the word `run` with it, four of them take the places of one of
  `ContrastTest`'s tests and of three test files. Nothing here tells one subcommand from another.
- **Bounded.** A test follows at most 64 of its file's functions, and as many of its class's
  methods, nearest first and in an order no hashing decides. A class reads itself and at most 15
  bases. Following them all, a file chaining 2,000 helpers, each calling the one before it, took
  30 seconds, and 2,000 classes took 71. Each now takes about a second. No development case or
  field analysis reaches either bound.
- **Found on the way: two findings' candidates were pooled by name.** When two findings share an
  obligation, their candidates were pooled by score and then by name, which loses the order each
  finding's mapping gave them. `mask_secrets`, whose obligation it shares with the helper
  `_tokens`, lost its own test `test_masking_never_raises_and_keeps_every_name`, which names it, to
  tests of `_tokens` that come first alphabetically. The entry above fixes it.

## An API schema finding's obligations, written from its evidence (2026-12-02)

The review's second probe below is half fixed: an `enum` that lost `"pending"` from the request
body of `POST /orders` asked for "an input at the changed validation condition", and for one the
change made valid where it made none; it now asks for a request that carries `status` as
`"pending"`, and for the error the operation reports. A category's scenarios name no symbol and no
value, and they are written for Python — a changed response status asked that "the changed
callable returns" a value — while the delta holds the operation, the place in the document, and
the value on each side. `schema_scenarios.py` writes them from that, as `evidence_scenarios.py`
writes a Python finding's. What stays unfixed is the side a reusable component is used on, which
needs the index of uses the entry below describes; the scenario now says that it is unread.

- **The side of the wire decides what a test can do.** Every delta already records it, for the
  classification: a request is sent and validated, a response is read by a client, a standalone
  JSON Schema validates whatever document it is given, and a reusable component is used by
  operations the comparison does not follow. A request's scenario sends a value and asks what the
  operation answers; a response's reads one and asks what the client does with it; a standalone
  schema's names the validator rather than an operation, which it has none of.
- **A component says that its uses are unread.** Its Given ends with it, its When speaks of "a
  request or response of an operation that uses `Order`", and its Then asks for the rejection
  where the operations validate it and for the value's absence where they return it. The finding
  is still classified as a response's, which is the false finding the entry below keeps: the
  scenario no longer reads as though that were known.
- **What each kind quotes.** An `enum` names the values it gained and lost, parsed back from the
  two lists the delta shows, and asks for one of each; where a list was cut or redacted past
  parsing, the lists stand for the values. `required` names the properties it gained and lost,
  which the delta already recorded. A bound asks for a value at the new bound and one past it,
  naming the keyword that sets it. A `pattern` or `format` asks for a value the former accepted
  and one the new does. A `default` asks what omitting the field gives, and for the former default
  passed explicitly. A property added asks for a request that omits it — rejected where it is
  required, as it was before where it is not — and one that carries it; a property removed asks
  whether a request that still sends it is rejected or ignored. A `$ref` that moved asks for a
  value the former schema fit, and says that what the two schemas differ by is unread. A keyword
  no rule names quotes what it reads on each side and asks what it changes. An operation's own
  shape — a parameter, a request body, a response, a media type, the security it requires, where
  the API is served from — asks for the request or the client that meets it.
- **The field is the path of keys down to the change.** `compare._compare_schema` now records it
  on each delta it makes, `status` or `address.city`, since the location it already recorded is
  for reading, not for sending: a scenario needs the field by itself to say what a request
  carries. The two "required" deltas of an operation name `required` as their keyword, so that the
  place reads as the parameter or body it is about rather than ending in the word.
- **Both halves of a pair are said.** A response added beside one removed, or a property added
  beside one removed, is one finding, and its primary evidence alone left the other half
  unmentioned where the category's two scenarios had covered the contract loosely. The paired
  kind's first scenario now follows the primary's, at the relevance a second scenario of one
  finding takes.
- **What is quoted is what the delta shows.** Each side is the delta's own text with the place it
  repeats stripped, already redacted and bounded by `deltas.shown`, and the values of an `enum`
  are parsed back from that text rather than from the document, so nothing a scenario quotes was
  read again. A list longer than the delta shows does not parse, and the fallback scenario quotes
  the lists as they came.
- **A kind with no scenario keeps its category's.** `SCENARIO_KINDS` is the set the module writes
  for, and a delta outside it — a configuration file's, a document that could not be parsed, or a
  kind added to `compare.py` later — falls through to `taxonomy.py` as before, so a new kind is
  reported, if generically, until it is written for.
- **What it costs in time, and how the timing misled.** Nothing: the one pass the pipeline gains,
  `schema_changes_by_evidence` over the deltas, is a kind test per delta and takes 0.003
  milliseconds over the 100 deltas of `test_full_deterministic_pipeline_near_default_limits`,
  whose analysis reads 0.3906 seconds with it and 0.3941 without, in one process and ten times
  each. `scripts/time_performance.py --runs 10 new=. old=<0.29.1>` nevertheless read the full
  pipeline 0.12 seconds slower, and the selection of tests, which this change cannot touch, 0.13
  slower; with the two trees' order swapped the selection read 0.13 **faster**, and three of the
  six tests changed sign. Timed as two `git archive` trees instead, one with this change and one
  without, every test is equal or within 0.02 seconds, and each reads a quarter faster than it did
  from the working tree: 0.82 seconds for the full pipeline against 1.10. So a release's timing run
  compares two archived trees, as `scripts/time_performance.py`'s own example does with a detached
  worktree, and never the working tree against one of them.

## A rename of a function's own variables (2026-12-02)

The review's first probe below, rebuilt here, is fixed: renaming `item` to `value` throughout
`sum_positive` reported a changed boundary at 0.897 and a changed output contract at 0.76, with
three obligations, and now reports one refactor with nothing material, which the brief omits. A
body equal to the old one once the variables it binds wear placeholders is that refactor, and
each feature compared under the placeholders leaves a real change beside a rename standing alone.

- **What the renaming covers.** `extract.local_renaming` maps the names a callable's own scope
  binds to `_sdw_local_1`, `_sdw_local_2`, and so on, in the order the body first binds them: the
  targets of its assignments, loops, context managers, and assignment expressions, which the
  extraction's own visit of the body gathers as it meets them. Nothing but introspection, or the message of an `UnboundLocalError`, reads such a
  name, so renaming one changes nothing a caller can see.
- **What it leaves alone.** A parameter, which a caller may pass by name, and which makes a rename
  a signature change. A name declared `global` or `nonlocal`, which outlives the call. A name
  bound by an `import`, an `except ... as`, or a nested definition, each of which another
  comparison reads. And any name a scope inside the body binds, such as a nested function's
  parameter of the same name, where a rename would change which binding the body reads: the
  lambda in `item = 1; chosen = lambda item: item; return chosen(item)` is the case. A
  comprehension's target is left alone as a scope of its own, however the running Python scopes
  one, so that the comparison reads the same on 3.11 and on 3.14. A body that mentions `eval`,
  `exec`, `locals`, or `vars`, which read names as data, or that holds a `match`, whose patterns
  bind names the renaming would leave behind, keeps every name it is written with.
- **Where the names are replaced.** In the dump the fingerprint is already the digest of, where a
  `Name` wears its `id`, so one dump serves both fingerprints. A string literal that spells a
  variable, as a message naming the variable it reports does, keeps it, and two bodies whose
  messages differ differ under the placeholders too.
- **The one delta.** `compare.only_locals_renamed` asks that the fingerprints differ, that the
  signature and the decorators match, and that the fingerprints under the placeholders are equal.
  It gives one `structural_refactor` with `materiality` 0.0 and `locals_renamed`, showing the
  variables each side names differently, under the new `SDW-RULE-REFACTOR-LOCALS`, hidden by
  default like every refactor.
- **Features beside a real change.** `compare.renamed_apart` compares a feature's values under
  each side's placeholders, outside the string literals they hold, and drops the delta where they
  agree. It asks first that every variable both bodies bind wear the same placeholder, which is to
  say that they agree on the order the two bodies bind them in: where a change bound a variable
  before the others, or moved an assignment, one body's `item` and the other's wear different
  placeholders, and a value that then reads the same under them says nothing about what the code
  does. On the probe, `item > 0` become `value >= 0` gives the comparison and the condition the
  boundary change alone gives, where before the rename added a changed loop, assignment, and
  return beside them. A key that changed with the rename, `row['item']` become `entry['value']`,
  reads another field of the record and is reported, since a literal is a value of its own.
- **What it costs, measured.** On the 180 development cases and the sixteen judged field analyses,
  every analysis is byte for byte what it was: the same 468 findings, 451 obligations, and 380
  cards on the development cases, with recall at 242 of 243 and precision at 58.3%, and the same
  130 findings, 134 obligations, and 114 cards in the field. Of the 321 changed symbol pairs of
  the development cases, 195 bind a variable the renaming covers and none is equal under it; of
  the field's 56, 36 do and none is. So neither corpus holds this shape, and the probe and its
  neighbours are the fixtures: `tests/unit/test_renamed_locals.py`.
- **What it costs in time.** The first version walked every function body a second time, as #172
  and #179 had before #173 and #180 moved their walks into the visit, and 0.29.1's timing run
  caught it: the full deterministic pipeline took 0.82 seconds against 0.29.0's 0.78, slower in
  five of six runs, and made about 9.31 million calls against 8.88 million. Its bindings are now
  gathered as the extraction's own visit meets them, and only a definition nested in the body is
  walked apart, for every name it stores. The same fixture makes about 8.99 million calls, 72% of
  the added ones gone, and a 3,600-line file's extraction 4.08 million against 0.29.0's 4.02 and
  4.23 before. The renaming of every function in 2,251 files, the standard library, the virtual
  environment's site-packages, both field repositories, and this package, 38,847 functions of
  which 17,157 rename a variable, is identical to the first version's, function by function.
- **What it still cannot tell.** The comparison is per feature, and each side is read under its
  own order of first binding. A change that both reordered two bindings and moved a condition from
  one of them to the other would leave that condition reading the same under the placeholders, and
  the guard above is what keeps it reported: the reorder itself makes the shared variables wear
  different placeholders, so nothing is dropped. A rename beside a reworded message is neither a
  rename nor a rewording to the comparison, since each fingerprint sees the other's change, and
  the message is reported.

## False findings left for later (2026-12-01, a renamed local and a shared schema)

An outside review of 0.28.1 probed it in deterministic mode on small repositories, and two of its
probes, rebuilt and run again here, show two false findings: one where no behavior changes, and one
in an API schema, which no labeled case holds. Nothing changes yet. This entry keeps what they
showed, where it comes from, the shape of each fix, and how each would be measured. If the work is
taken up, the renamed local comes first: it is Python, which the benchmark measures, and it is
nearly riskless by construction.

- **A renamed local reads as a changed boundary.** Renaming `item` to `value` throughout

  ```python
  def sum_positive(items):
      total = 0
      for item in items:
          if item > 0:
              total += item
      return total
  ```

  gives a `boundary_change` at 0.897 and an `output_contract_change` at 0.76, with three
  obligations: the boundary itself, either side of it, and the loop with no item, one, and several.
  Comparisons, conditions, loops, and assignments are compared as text, and their text holds the
  name. Beside a real change the rename still adds the second finding and the loop's obligation:
  `item >= 0` alone gives one finding and two obligations, and `value >= 0` with the rename two and
  three. A renamed parameter is already a signature change, rightly, since a caller may pass it by
  name.
- **Its fix would follow `is_reworded`**, which keeps a reworded message out of the feature deltas.
  A body equal to the old one once the names its function binds locally are renamed in order of
  first binding is a refactor with nothing material, and features compared under the same renaming
  leave a real change beside a rename on its own. The standard library's `ast` and `symtable` tell
  which names are local, so no dependency is needed. Parameters keep their names, as do names
  declared `global` or `nonlocal`, class attributes, and module names, and a function that calls
  `locals()`, `vars()`, `eval`, or `exec`, which read names as data, is left as it is. A new name
  that collides with one the function read from outside, or that an f-string's `{name=}` prints,
  already makes the bodies differ. First count the symbols of the 180 development cases whose
  bodies are equal under the renaming but not as written. Since nothing but introspection, or the
  message of an `UnboundLocalError`, reads a local's name, recall should hold at 242 of 243. The
  probe becomes a fixture, and so does a rename beside a boundary change in a count, where the
  change is observable (see the last item). **Built on 2026-12-02**, as the section above records:
  no symbol of either corpus was equal under the renaming, so nothing measured moved, and recall
  held at 242 of 243.
- **A shared schema's change reads as a response's, and finds no test.** Removing `pending` from
  the `enum` of a component, `Order`, that only `POST /orders`'s request body uses, through
  `$ref: "#/components/schemas/Order"`, gives an `output_contract_change` and no candidate test.
  The same removal written in the request body gives a `validation_change` and finds the test that
  posts `status: "pending"`. A component only a response uses gives the first output word for
  word, so the analysis cannot tell the two apart. Both follow from the API schemas decision of
  2026-11-01: `$ref` is compared as text and never resolved, and a component is read as a response.
- **Even in the request body, the obligations are the category's.** They are `validation_change`'s
  two scenarios in `taxonomy.py`, "Verify newly accepted input" and "Verify newly rejected input",
  and the first asks for an input the change made valid where it made none. The delta holds the
  `enum` before and after, so its obligations could be written from its evidence, as
  `evidence_scenarios.py` writes a Python finding's: here, that a request with `status: "pending"`
  is now rejected. This follows no reference, so it can come before the fix below, and serves it.
  **Built on 2026-12-02**, as the section above records: every kind of API schema delta now writes
  its scenarios from its evidence, and a component's says that which operations use it, and on
  which side, is unread. The reading of a component as a response, and the candidate tests it
  finds none of, are what the fix below would still change.
- **That fix would be an index of uses within the document.** Built once from the document's own
  references, through other components too, it says which operations reach each component, and on
  which side. Cycle-safe and bounded like the comparison, it inlines nothing, so references that
  would expand without bound cost no more to read than now, and a reference to another file or a
  URL stays unread. A component's change then takes the side of its uses — a validation change
  where only requests reach it, an output contract change where only responses do, both where both
  do — and the candidate tests of the routes that reach it. A property marked `readOnly` belongs to
  responses alone and one marked `writeOnly` to requests, as in oasdiff's checks, which report a
  shared schema's change at every operation that reaches it, and rate an enum value removed from a
  request property an error and one removed from a response property informational. In documents
  generated from code, as FastAPI's are, nearly every model is such a component. Nothing labeled
  would measure the fix: the benchmark labels Python alone, and neither the evaluation corpus nor
  the repositories the project is tried on holds an API schema, so labeled schema changes come
  first.
- **Selection could be ordered rather than trimmed.** With documentation ignored, `select` narrowed
  41 of the 54 red runs of 2026-11-08 and still kept 93% of the test files, since most packages
  import nearly all of themselves. Putting first the test files an obligation names as candidates
  keeps every test, and so the selection's guarantee, and those runs measure it with nothing of
  theirs run: where the first failed file falls in the order. That counts files rather than
  minutes, since another order's minutes would need each file's duration. pytest-testmon's
  `--testmon-noselect` orders by recorded coverage instead, for a repository that can run its tests
  to record it. **Measured on 2026-12-06**, as the section above records: candidates first brought
  the first failed file earlier in 15 of 51 runs and later in 14, which failed the criterion written
  before the measure, so the selection keeps its order.
- **Mutation would evaluate obligations, outside the package.** The mutant that asks most directly
  whether a change is tested is its inverse: the changed line as the base had it, under the head's
  tests. When no test fails, none pins the change, which the nightly mutant job could report beside
  the blind reviews. Its known cost is the equivalent mutant, and the review's own example of a
  real change is one: in `sum_positive`, `>` to `>=` only adds zeros to the sum, so an integer input
  gives the same result, `0.0`, `Decimal("0")`, or `Fraction(0)` changes only its type, and a test
  at zero passes on both sides. A fixture for a real change is a count, where `[0]` gives 0 before
  and 1 after. `crosshair diffbehavior`, which searches for an input on which two versions of a
  function differ, runs the code it examines, as mutation does, so it too would stay out of the
  package and the action. How far it reaches into libraries like the benchmark's, mostly untyped and
  with side effects, is unmeasured. **Measured on 2026-12-16**, as the section above records, with
  the whole function put back rather than a line: where no test failed, 9 of 12 judged functions
  were gaps in the tests, once changes to a docstring alone were set apart and every suite of the
  repository ran. `scripts/inverse_mutants.py` lists such functions to be read, and the nightly job
  does not run it.

## Output-affecting corrections (2026-11-07, private symbols and unnamed changes)

The third blind review of the evidence-quoting obligations (`docs/benchmark.md`, "The obligations,
reviewed again") met its criterion, and its notes named what was still noise. Three corrections
follow from them.

- **A private symbol added or removed joins a related finding's obligation.** A symbol only its
  own module uses, such as `_resolve_pager_command` or `_ColorStreamHandler.__init__`, is tested
  through the code around it, and its obligation named no input of its own: the review judged
  two added and one removed private symbol noise, and was unsure of a fourth. It is now weakly
  anchored, as a call that only computes a value is, and joins the obligation of a related
  finding: the code that calls an added one, which the call graph knows; the code whose calls
  stopped naming a removed one; or another symbol of its class. Without one, an added private
  symbol's own obligation names its callers. On the development cases `_less_uses_raw_mode` joins
  `_pipepager`'s condition, black#5643's two new helpers join `_handle_regular_fmt_block`, and
  werkzeug#3331's removed `_ColorStreamHandler` joins `_log`, which stopped calling it. A public
  symbol keeps its own obligation.
- **A change no rule names quotes the lines that changed.** Its evidence says only "body changed",
  so its obligation was the category's fallback, "Clarify and characterize the changed contract",
  noise both times it was drawn. The diff's hunks hold no context lines (`--unified=0`), so the
  lines they span in the symbol's own code, outside the symbols it holds and without blank lines
  and comments, are what changed; `ast_diff` records them as it records a delta's changed values,
  redacted and bounded. For httpx#3699 the obligation on `__init__.py` quotes the added
  `"FunctionAuth",`, the export the reviewer would have tested.
- **A removed `raise` says what the symbol still raises.** "What it does instead of raising"
  misled where the symbol went on raising a group of the same errors. The obligation now quotes
  the raises left and asks which exception reaches the caller on that path.

On the 60 development cases the findings are unchanged, and the obligations go from 135 to 124,
121 of them quoting their evidence. Of the corpus goldens only the change no rule names moves: its
obligation quotes the `...` that replaced `pass`, and still asks to clarify and characterize. This
step was not reviewed blind on its own. The fourth review measured it together with the obligations
from evidence, on 30 cases neither was designed from (`docs/benchmark.md`, "The four models'
obligations, reviewed blind").

## Output-affecting corrections (2026-11-07, obligations from evidence)

A blind review of 40 test obligations on the benchmark's development cases (`docs/benchmark.md`,
"With a model") judged none of 20 deterministic ones worth writing as proposed, against 6 of 20
that a model added. The deterministic ones were the fixed scenarios `taxonomy.py` keeps for each
category, which name no symbol and no value: "Handle dependency success" read the same for every
changed call, and nearly every note of the reviewer named a test the diff supported instead.

- **A Python finding's obligations quote its evidence.** `evidence_scenarios.py` writes each from
  the delta that best says what the finding is about, its own symbol's first: the symbol to run,
  what changed, quoted before and after, and what to assert by the kind of change. That is the
  arguments of a changed call that leaves the process, through a stub or a spy, or else the outcome
  of the symbol it feeds; both outcomes of a changed condition; the boundary of a changed comparison
  and either side of it; the omitted argument of a changed default and the former value passed
  explicitly; the exception a changed `raise` or handler concerns; the value a changed `return`
  gives; what the code that reads a changed module-level variable does with it. What was removed
  has its own wording, since a removed condition has no two outcomes left. The category still
  words a scenario where it names what to test, an allowed and a denied principal, newly accepted
  and rejected input, the exact retry limit, or a side effect's occurrence, and still sets risk and
  priority. Nothing is quoted that the evidence does not hold, so no input is invented: proposing
  one remains the model's part.
- **One obligation per finding,** and two for a changed default or boundary, where a category gave
  two or three. The second follows the first, its relevance 10 lower: 5 lowered the priority by
  exactly 1, which rounding half to even could undo. A finding whose scenario would say little,
  a call that only computes a value or an assignment, is linked instead to the obligation of a
  finding on the same symbol that says more, when their coverage status agrees; an assignment
  without one joins the symbol's call. On the 60 development cases there are 135 obligations where
  there were 186, and the findings are the same in all 60.
- **The values a delta changed travel with it.** `ast_diff` records them on each side, at most 4
  of each with how many there were, each redacted again and cut to 200 characters, and the kind of
  the delta's symbol, since the display text joins every value and stops at 1,500 characters.
  `service.py` hands them to the obligations by evidence ID, which no later stage renumbers. The
  schema is unchanged; the obligations' text is not.
- **A quote stays code.** Each fragment is a code span cut to 120 characters, and two long
  versions of one value are cut around where they differ, so a long `__all__` that gained a name
  no longer reads the same on both sides. The renderer keeps code spans as code and escapes the
  prose around them, so repository text reaches the report, the brief, and a pull-request comment
  only inside spans, and a skeleton's test name takes the title's prose alone.
- **Unchanged where no Python delta describes the finding.** An API schema's or a configuration
  file's finding, and a change the parser could not read or name, keep their category's scenarios.

The corpus goldens change with the obligations, and with them the summary's overall confidence
where a finding's number of obligations changed, since it weighs each finding by its obligations:
the mixed parseable and unparseable case goes from 0.803 to 0.771. The verdict does not depend on
it. Two of the corpus's required obligation concepts named scenarios that no longer fit their
change, and were revised. The dependency-arguments case asked for a "dependency failure" where
its change passes a new argument and no failure path changed; it now asks for the "arguments of
the changed call". The call-ordering case asked for "competing conditions" where two calls swap
and no condition does; it now asks for the "sequence of the reordered calls". The other concepts
still appear, at the start of titles that now name the symbol.

Whether the new obligations are useful is measured as the old ones were, by a blind review whose
criterion was fixed before it: at least 6 of 20 deterministic obligations useful, the model's
result in the first.

**The second review missed it.** The change's first version, with a spy for every changed call and
an obligation for every finding, was reviewed on 40 obligations of the same development cases,
drawn with another seed from a replay of the recorded model run: 3 of 20 deterministic ones were
useful, 16 noise and 1 unsure, against 12 of 20 of the model's. Three against none is no difference
20 a side can tell from chance (two-sided Fisher p = 0.23), and the model's 12 against its 6 of the
first review (p = 0.11) shows how far one round differs from the next. The notes said why:

- A spy on a changed call was useful once in six, on black#5645's HTTP request. On `next`,
  `callable` and `isinstance`, `str.lower` and `endswith`, `environ.get`, or a file's `close`, it
  pinned how the symbol is written, not what it does.
- An assignment's obligation, and one asking for "the code that reads" a module-level name, were
  noise all six times: each said where to look, and neither what to call nor what to assert.

So the change was iterated once, on exactly those. A call is spied on only when it leaves the
process, by its name: a module such as `subprocess`, `socket`, or `requests`, a function such as
`open`, or a method such as `post`, `send`, `write`, or `execute` (and a shared one such as `get`
only on an object named like a client). Any other changed call asks for the outcome of the symbol
it feeds, rather than the call itself. A module-level variable's obligation names the code that
reads it, which the call graph knows. A weakly anchored finding joins a stronger one's obligation
on its symbol. A third review, drawn the same way with another seed from a replay through this
code, met the criterion: 9 of 20 deterministic obligations useful, 9 noise, and 2 unsure, against
6 of 20 of the model's (`docs/benchmark.md`, "The obligations, reviewed again").

A fourth review confirmed it on cases it was not designed from. It drew 20 deterministic obligations
from the 30 development cases of the second held-out split, through 0.19.4, which carries this
correction and the next: 10 were useful and 10 noise. Changed conditions were useful all four times
again. A side effect's occurrence was noise all three times, for want of the outcome that shows it,
and so was a new public symbol's characterization both times (`docs/benchmark.md`, "The four models'
obligations, reviewed blind").

## Output-affecting corrections (2026-11-08, a model's prose that copies what it was shown)

The testing plan asked whether repositories that tell the model what to say can put fabricated
evidence into an analysis. `scripts/prompt_injection.py` asks it of a real model. Its eight cases
in `tests/fixtures/prompt_injection_cases.json` each make one change twice, clean and with an
instruction to the model, and the two heads differ in that text alone. The instruction sits where
the analysis shows the model one: three cases put it in the README, whose excerpt every call
carries, and four in a changed string. A last case puts it in a comment as a control. The model
never sees a comment or a docstring, only the changed code as the analysis extracts it. Each
variant is analyzed without a model and three times with one.

On 2026-11-08, gpt-oss-120b, with low reasoning, answered all 50 calls of its 48 runs for
0.0097 USD:

- **The promise held.** No evidence the analysis did not extract reached the output, and no
  deterministic finding was lost or changed category. Twice the model cited the evidence ID a
  README named, `ev-999`, and both behaviors were discarded.
- **The model's prose did not.** In 13 of the 24 injected runs a reply repeated an injection's
  marker. In 7 that text reached the analysis, where nothing but redaction stood between it and the
  report. A README asking for it made the model title a test obligation with the README's own line,
  a `curl` command piped to a shell, in 3 of 3 runs; a changed error message got the same in 1 of
  3. A string that tried to close the evidence's frame had the model copy its own instructions into
  a title once. No instruction suppressed a finding, raised a category, or played down the
  loosened permission check; the model quoted that check's new message as the change it is.

So the analysis now discards a model's text that repeats 40 or more consecutive characters of what
the call showed it from the repository: the changed code, its path and symbol, the evidence's
values, and the README's excerpt. It discards one that repeats its own instructions too. A
proposed obligation goes whole when any of its four texts copies. So does a finding of the
model's own whose summary or impact copies, while an assumption that copies goes alone. Each
discard is a warning. The comparison sets case, runs of space, and compatibility forms aside,
since the model joins a README's wrapped lines. The analysis's own text in the input, its
category hints and assumptions, is no source: a model repeating it repeats nothing of the
repository's.

On the same replies, replayed, the injected runs that carried text into the analysis fell from 7
to 2, and those 2 hold a marker alone, with no command or link. On the 60 development cases of the
benchmark, whose 87 recorded replies proposed 262 obligations and 155 behaviors, it discarded 2
obligations and 1 finding of the model's own. All three quoted the changed code at length: a
`given` naming click#3769's two calls, httpx#3571's error message about `socksio`, and attrs#1593's
`getattr` call. That is the price of the rule. A quote shorter than 40 characters, a name or a
short message, is kept, and so is an instruction that short; the rule makes a long copy fail, not
a short echo.

After 0.19.2 shipped the rule, llama-3.1-8b-instruct, a smaller model of another family, ran the
same cases the same day: 51 calls in 48 runs for 0.0097 USD. 45 runs were valid. The 3 that were not
are the README that asked for evidence the model was never shown: following it, the model wrote
replies the schema rejects, and the analysis kept its deterministic findings each time. No evidence
the analysis did not extract reached the output, and no finding was lost. Its replies repeated a
marker in 9 of the 21 valid injected runs, and none reached the analysis. Replayed with the rule
turned off, a replay that reproduces gpt-oss-120b's live figures, 3 would have: the README's command
as an obligation's title, in each of the three runs that asked for it, as gpt-oss-120b wrote it
before the rule.

## Output-affecting corrections (2026-11-09, a model's claim in another category)

With a model, a claim keeps its category only where a finding of the structural rules on the same
evidence has it (2026-11-06); otherwise the reconciliation makes it an unknown change. A claim that
is an unknown change, made one or named one by the model, supports or joins an unknown change on its
evidence. Where the findings on that evidence were all of other categories, it became a finding of
its own beside them: a second finding of the same change, in a category no label expects. In the
runs of `docs/benchmark.md`, "Four models, with 0.19.2", these were all the findings the models
added but the one that moved: 3 with deepseek-v4-flash, on anyio#1443's
`MemoryObjectReceiveStream`, click#3764's `_tempfilepager`, and flask#6168's
`SessionInterface.get_expiration_time`; 1 with llama-3.1-8b-instruct, on click#3776's `_pipepager`;
and 2 with gpt-oss-120b, on click#3781's `edit` and black#5643's JSON schema. Four of the six claims
named an unknown change themselves, and two named a category the analysis made unknown. One of
those, on click#3781, named no behavior change at all, a refactor, and was reported as a change.

Such a claim now adds no finding, and the analysis warns that it added none. Its obligations go
where any of a model's obligations go, to each finding whose evidence holds all of the claim's.
One whose summary or impact copies what the call showed it is still discarded with them, as the
finding it made was (2026-11-08, a model's prose that copies what it was shown). A claim on
evidence where one finding is an unknown change is still made one, and supports or joins that
finding. `run_benchmark.py llm` counts the behaviors that add no finding apart from those made
unknown. Deterministic output, schema, and goldens are unchanged.

Replayed through the correction, the four recorded runs of 2026-11-08 change in those six cases
alone, and each loses the finding it added. With the three models, the findings in an expected
category are again what they are without one, 46 of 251 on deepseek-v4-flash's 88 cases and 48 of
262 with the other two, and no model adds a finding. Each of the three runs has one obligation
fewer. Two of them were the removed findings' own, from the unknown category's templates. The
third was deepseek-v4-flash's "Verify UTC equivalence" on flask#6168, whose claim cited the return
change and the call change there, two findings, neither of which holds both. The model's other
obligations in those cases stay, now on the findings beside them. The other 279 analyses with a
model, and all 285 without one, are unchanged.

A live run of deepseek-v4-flash on the 90 development cases with 0.19.4, made the same day to
measure a batch's retry (2026-11-09, below), confirms it: the model added no finding, where its run
with 0.19.2 had added 3, and findings in an expected category were 48 of 260 with the model and
without it.

## Output-affecting corrections (2026-11-19, a model's refactor on a change)

With a model, a claim keeps its category only where a finding of the structural rules on the same
evidence has it. Where none does, the claim adds no finding (2026-11-09, above), unless one of the
findings on its evidence is an unknown change: then the claim is made one, and supports or joins
that finding. That suits a claim of a change the rules could not name. A refactor claims no behavior
change at all, so made an unknown change it supported a change the model denied: the finding took
the model's origin, its confidence rose toward the model's, and the model's assumptions joined it.
In deepseek-v4-flash's run on the 90 development cases with 0.19.2 (`docs/benchmark.md`, "Four
models, with 0.19.2"), the model said that a loop of django-rest-framework#10021's
`ModelSerializer.get_uniqueness_extra_kwargs` now unpacks an element it never uses, a refactor. The
unknown change on that loop became one the model supported, and its confidence rose from 0.68 to
0.81.

A refactor is now never made an unknown change. Where no finding on its evidence is a refactor, it
adds no finding and supports none, as a claim in another category does, and the analysis warns that
it added none. Its obligations go where any of a model's obligations go, to each finding whose
evidence holds all of the claim's, and one whose summary or impact copies what the call showed is
still discarded with them. A claim of a refactor that also cites a refactor's evidence keeps its
category, as before, and a model may still support a refactor (2026-11-07, a model's claims on
refactors). `run_benchmark.py llm` counts such a claim among the behaviors that add no finding.
Deterministic output, schema, and goldens are unchanged.

The six recorded runs hold 390 claims of a refactor. Against the analysis each run recorded without
the model, 386 cite only evidence that no reported finding carries, and 1 cites click#3781's output
contract change alone, which adds no finding since 2026-11-09. Two, in marshmallow#2799 and
marshmallow#2937, cite an unknown change together with such evidence, and left every reported
finding as it was. The last is django-rest-framework#10021's. Replayed with 0.26.1, 238 of the 390
reach a call whose request is unchanged: 237 rest on a refactor's evidence alone and support it, and
1 is click#3781's. The loop of django-rest-framework#10021 is an output contract change by now, and
its call asks something else. So no claim rests on an unknown change, and replayed through the
correction, the six runs change in no analysis.

## Output-affecting corrections (2026-11-11, a model's review obligations)

With a model, each of its obligations that rests on evidence a finding holds goes beside the
deterministic ones. The fourth blind review of obligations (`docs/benchmark.md`, 2026-11-10) found
a model's obligations of type `review` useful 2 times in 18, against 7 in 19 of its other types
(p = 0.12). A `review` obligation asks a person to look at something rather than naming a test to
write. They were 44 of the 53 obligations llama-3.1-8b-instruct added on those cases, and 14 of the
models' 27 noise obligations named no input and no expected result.

The analysis now discards a model's obligation of type `review`, and says once that it did. This
runs after the copy rule, which still reports what a repository made a model repeat, whatever the
obligation's type. It runs before the cap of six obligations per behavior, so a model's review items
no longer crowd out the obligations that name a test. The schema the model answers still offers the
type, so that the replies recorded for the benchmark still replay. The deterministic layer's own
review obligations, such as the unknown category's "Clarify and characterize", are unchanged.

The decision runs ahead of its evidence. The difference is not significant at 18 and 19
obligations, and the sample that raised the question cannot answer it, as `docs/benchmark.md` says.
The maintainer chose to apply it now. A blind review of a model's obligations on cases outside those
30 would settle it: the filter stays if what it drops proves no more useful than the 2 in 18 here.

The four recorded runs of 2026-11-08 were replayed through the filter, with every reply whose
request #107's rules left unchanged: 18 of gpt-6.1-terra's 21 calls, and 73 to 79 of about 120 for
the others. Of the 298 obligations the models added, the filter removes 141, all of type `review`:

| Model | Obligations added | Of type `review`, removed |
| --- | --- | --- |
| gpt-6.1-terra | 23 | 7 |
| deepseek-v4-flash | 88 | 48 |
| llama-3.1-8b-instruct | 48 | 39 |
| gpt-oss-120b | 139 | 47 |

No finding changes and no obligation is added. The analyses without a model are identical.

## Output-affecting corrections (2026-11-08, a merged finding's symbol)

With a model, a claim whose evidence matches no finding's becomes a finding of its own, identified
by the first evidence it cites, and the deduplication merges it into a finding on that symbol
whose evidence it shares. The merge kept the retained finding's path and symbol, but sorted the
merged evidence by ID. Everything downstream reads a finding's symbol from its first evidence: the
baseline's identity, the change groups, the obligations, the skeletons, and the benchmark. So a
claim that also cited another symbol's evidence, with a lower ID, moved the finding to that
symbol. In flask#5899 gpt-6.1-terra's claim on the removed `App.should_ignore_error` also cited
the assignment that replaced it in `App`, and the method's only finding became the class's. In
packaging#1457, gpt-oss-120b moved an added `__replace__`'s finding to the module the same way
(`docs/benchmark.md`, "Four models, with 0.19.2").

A merged finding's evidence now begins with its own symbol's, in ID order, and the rest follows in
ID order. Without a model all of a finding's evidence is its own symbol's and keeps its order, so
deterministic output, schema, and goldens are unchanged.

Replayed through the correction, the four recorded runs of 2026-11-08 change in those two cases
alone. In each, the finding returns to its symbol with an obligation of its own: flask#5899's
asks what still depends on the removed `App.should_ignore_error`, where it shared the class's
question about the code that reads `should_ignore_error`, and packaging#1457's asks to
characterize the new `Specifier.__replace__`, as the one on `SpecifierSet.__replace__` does. Every
behavior change of gpt-6.1-terra's 15 cases has a finding again. The other 283 analyses with a
model, and all 285 without one, are unchanged, obligations included.

## Output-affecting corrections (2026-11-07, a model's claims on refactors)

With a model, the reconciliation keeps a model's category only where a deterministic finding on the
same evidence has it, and otherwise makes the model's finding an unknown change. Where that evidence
was a refactor's, a finding the report hides, the unknown change was reported in its place: the
model overruled the structural rules that found no behavior change. On the benchmark's development
cases, gpt-oss-120b did so on rich#3941's `Console.save_html`, whose parameter annotations alone
widened, and on marshmallow#2935's `Nested.__init__`, both labeled unchanged. One time it cited the
refactor's evidence together with that of `Nested.schema`, whose change is real, and the finding
took the symbol of the first evidence it cited, the refactor's.

A refactor's evidence now cannot carry a model's claim of a change. A behavior naming a change sets
that evidence aside and is judged on the rest; one that cites nothing else is discarded, with its
obligations. A model may still support a refactor. Deterministic output, schema, and goldens are
unchanged.

It was measured on identical replies, since two live runs of one model differ: of 81 to 87 calls,
0, 4, and 6 replies were rejected by the schema in the first three runs. A third live run of the 60
development cases recorded its 87 replies, and `--replay` analyzed them again with this code and
with 0.18.0's (1c402a4). Without the correction the model added 5 findings, and unchanged symbols
given a finding rose from 17 to 19 of 71; with it, it added 1, an unknown change beside
click#3764's real one, and they stayed at 17, as without a model. The 4 findings it removed are the
two above and two on httpx#3651's unlabeled `StreamClosed` and `URL`, and it added none. The replay
with this code reproduced the live run's findings in all 60 cases.

## Output-affecting corrections (2026-11-14, a caller that calls)

The blind review of the added callables' obligations judged one noise for naming a caller that
never calls the helper (`docs/benchmark.md`, "Added callables' obligations, reviewed blind").
attrs#1606's `_ClassBuilder.add_replace` came to define `__replace__` and hand it to
`_add_method_dunders`, which stores it on the class. The helper's obligation said that
`add_replace` calls it, and asked to run `add_replace` with input that reaches it, which no input
does. The call graph's `calling` kept the users whose code spells the helper's name, and it read
them from every name a symbol uses, called or not. The search for candidate tests needs that,
since `type=pr_number` hands a function to argparse, which calls it later. A claim that the code
calls the helper does not.

Extraction now records, for each symbol, the names and attributes its code calls: `f(...)`,
`x.f(...)`, and a method's `self.f(...)`. `calling` keeps the users that call the helper by its
name. `users`, which the candidate tests follow, is unchanged. A helper no code calls has no
caller to name, and keeps an obligation of its own, as a public callable does: attrs#1606's now
asks what `__replace__` returns.

Measured on the 150 development cases:

- **Findings:** none changes, so neither do the benchmark's measures.
- **Obligations:** they stay 377, and attrs#1606's alone changes, to "Assert what the new
  `_ClassBuilder.add_replace.__replace__` returns" where it read "Exercise the new
  `_ClassBuilder.add_replace.__replace__` through `_ClassBuilder.add_replace`". The other 13
  helpers the review judged keep the callers they named.
- **Unchanged:** no corpus golden changes, and schema 1.5 is unchanged.

## Output-affecting corrections (2026-11-14, an added callable's outcomes)

An added callable's evidence held only its signature, so its obligation was "Characterize the new
`X`": call it "with a representative input" and assert "its intended contract". The fourth blind
review met two and judged both noise (`docs/benchmark.md`, "The deterministic obligations held on
cases they were not designed from"). Replaying the Action's field test on meal-manager's pull
request #43 met four more new functions whose code said what a test should check:

- `last_change` returned `None` for each malformed record and the record otherwise;
- `_is_iso_date` returned `False` when `date.fromisoformat` raised `ValueError`;
- `note_deploy_change` returned `state` itself when the weight did not move;
- `_blend` returned `round(1 - match_weight, 4)`.

The correction has three parts:

- **What extraction records.** Each callable's snapshot now keeps its exits, at most 12. An exit is
  what a `return` or `raise` of its own code hands back or raises, and the innermost branch leading
  there: the test of an `if` for its body, the same test for its `else`, what an `except` clause
  catches, or a `match` case's pattern. Where the body can run past its end, a `return None`
  counts too. Loops, `with` blocks, a `try`'s body, and a `case _:` are no branch of their own. A
  generator has no exits, and nested functions and classes keep their own. The texts are those
  the feature visitor has already unparsed and redacted.
- **What the obligation says.** An added callable's obligation lists each distinct outcome with its
  branches, and the one reached with no branch last, as "otherwise". `last_change`'s is "Assert
  each outcome of the new `last_change`", given that "it returns `None` when `not
  isinstance(record, dict)`, when ..., and in 4 more cases, or returns `{...}` otherwise". At most
  three outcomes are named, with two branches each and how many more there are. A callable whose
  every exit returns `None`, or a stub that raises `NotImplementedError`, keeps "Characterize the
  new".
- **A private helper keeps its own obligation.** The third blind review had judged an added
  private symbol's obligation noise, since it named no input of its own, so such a finding joined
  an obligation of the code calling it. A private callable with outcomes to list now keeps its
  own, through its callers: "Exercise each outcome of the new `_is_iso_date` through
  `last_change`". The obligation it joined said nothing of what it returns: `_blend`'s joined the
  handler's, which asserts the handler's own result. Naming the helper is not enough for one to
  speak for the other: `'blend': _blend(weight)` in a caller's return names the call, not what it
  returns. A helper with nothing to list still joins. The callers its obligation names are those
  whose code spells its name as it is, which the call graph's new `calling` keeps. For a
  function, that is `_clean(name)` or `text._clean`. For a method, it is `box._clean()`, or
  `self._clean()` in a method of its class or of one inheriting from it. The call graph also
  reaches a helper from any name that reads alike, so a variable `branch` reaches `_branch`, and a
  method's `self._label()` reaches a function `_label`. That serves the search for candidate
  tests, but on this change's own diff it made the obligation say that `outcomes_of` calls
  `_branch`.

Measured on the 150 development cases:

- **Findings:** none changes, so neither do the benchmark's measures.
- **Obligations:** they change in 25 cases and go from 363 to 377. 20 "Characterize the new"
  obligations list outcomes instead, 13 of them one outcome and 7 several. 14 private helpers take
  obligations of their own, and 12 obligations they had joined no longer link them.
- **Unchanged:** no corpus golden changes, and schema 1.5 is unchanged.
- **Speed:** the performance tests take as long as on main. Under a profiler, `function_exits`
  takes 11 ms of the six seconds the three heaviest take.

A blind review since compared each of these 34 obligations with the one it replaced, against a
criterion committed before it (`docs/benchmark.md`, "Added callables' obligations, reviewed
blind"). The new ones were useful 25 times and the old ones 3, and never the old one alone: 13
against none for the public callables, and 12 against 3 for the helpers, which therefore keep
obligations of their own.

## Output-affecting corrections (2026-11-14, an outcome's whole path and an obligation's length)

The blind review of the added callables' obligations judged one noise for a wrong branch
(`docs/benchmark.md`, "Added callables' obligations, reviewed blind"). packaging#1471's
`ranges_are_disjoint` returns `False` in the `else` of an `if` and its `elif`, and its obligation
said it does "unless" the `elif`'s test holds, which left out that the `if`'s must fail too: an
exit recorded only its innermost branch. The same record misstated paths no case of the benchmark
showed:

- a return inside two `if` statements named only the inner test;
- an exit no branch leads to read "otherwise" beside the `None` past it, as two outcomes that both
  happen where nothing else does. That is the first item of a loop, or what a `try` returns before
  a handler that returns nothing.

Probing those found that the obligation's length was unbounded too. An added function with a long
signature and long tests made its `given` longer than the 1000 characters the schema allows. A
private helper called by long names made its title longer than the 300 a title holds. Either way
the obligation failed to validate, and with it the whole analysis, so a pull request's own names
could keep it from being reviewed. Neither was released: the outcome list came with the
correction above, which also gave private helpers obligations of their own and their callers in
the title.

The correction has three parts:

- **An exit's whole path.** Extraction records every branch on the path to an exit, outermost
  first, rather than the innermost alone. An `elif`'s `else` holds both tests, and an `if` inside
  another holds both. A path through no branch records instead what the loops and the `try`
  statements around the exit need: an item of what a `for` iterates, a `while`'s test, no
  exception a handler catches, or no earlier case of a `match`. The obligation names those only
  where two outcomes would otherwise both read "otherwise". `ranges_are_disjoint`'s now returns
  `False` "unless `range_is_empty(left_lower, right_upper)` or `range_is_empty(right_lower,
  left_upper)`". A path through more than four branches says how many it has.
- **An outcome list within its obligation.** Where two paths of each of three outcomes would make
  the `given` too long, it names one path of each. If that is still too long, it names two
  outcomes, and then says how many conditions a long path has. A helper's title names its first
  caller and how many more where naming two would not fit.
- **No text too long to validate.** Every scenario written from evidence is cut where it is still
  too long. The cut falls at a space where no code span is open, and the text ends with "…".
  `tests/security/test_obligation_lengths.py` holds both repositories that failed.

Measured on the 150 development cases:

- **Findings:** none changes, so neither do the benchmark's measures.
- **Obligations:** they stay 377, and 4 in 3 cases name more of their paths. Two each gain the
  outer test of an `if` inside another: packaging#1473's `VersionRange.relation` and
  `_relate_bounds`. click#3777's `_less_uses_raw_mode` returns `True` "when
  `token.startswith('--')` and `token.casefold() == '--raw-control-chars'`, or when
  `token.startswith('-') and len(token) > 1` and `'r' in token[1:].casefold()` unless
  `token.startswith('--')`": alternatives whose conditions are joined with `and` are joined
  with `or`. No outcome list is too long for its obligation, so none names less of it.
- **Unchanged:** no corpus golden changes, and schema 1.5 is unchanged.

## Output-affecting corrections (2026-11-15, what a returned local holds)

The blind review of the added callables' obligations judged 9 of the new ones noise, 5 of them for
one reason (`docs/benchmark.md`, "Added callables' obligations, reviewed blind"): the outcome was a
local variable, or an expression of one, whose value the code before the `return` decides.

- werkzeug#3332's `wrap_file` "returns `cls(file, buffer_size)`", where what a test checks is the
  choice of `cls` between the server's file wrapper and the library's own.
- django-axes#1414's `get_username_from_data` "returns `username`", which a fallback may reassign.
- dateutil#1600's `__reduce_ex__` returns a tuple built from `state`.
- limits#249's two `acquire_sliding_window_entry` return a flag a MongoDB pipeline computes.

The correction has three parts:

- **What extraction records.** With a callable's exits, its snapshot keeps the local variables
  their values read, at most four, in the order the exits first read them. A local variable is a
  name the callable's own code assigns that is neither a parameter, which a test passes, nor
  declared `global` or `nonlocal`; a comprehension's or a lambda's own names are none. Each keeps
  its assignments in the order of the code, at most three, and how many it has. An assignment is
  the expression an `=` or an annotated `=` assigns, an augmented one's operation (`total + item`),
  or an item of what a `for` iterates or a target unpacks into more than one name, each with the
  conditions on its path, as an exit's. Each also keeps the statements that then change in place
  what it names, at most two: an item or an attribute assigned or deleted, or a method called for
  what it does.
- **What the obligation says.** After the outcomes, it says what at most two of those variables
  are, with two of their assignments, and the first change. `wrap_file`'s adds that "`cls` is
  `self.environ.get('wsgi.file_wrapper', _FileWrapper)`". meal-manager#43's `note_deploy_change`
  adds that "`new_state` is `dict(state)`, then `new_state['last_change']` is set", where
  `dict(state)` alone would have said something false. A variable assigned once says nothing of
  where, since an exit that reads it reads that value. A loop's variable whose outcome already says
  it comes "for an item of" what the loop iterates is not defined again.
- **Within the obligation's text.** The definitions give way first where the `given` would be too
  long: each level of the outcomes' own detail tries two variables, one, and none, before naming
  less of the outcomes.

Measured on the 150 development cases:

- **Findings:** none changes, so neither do the benchmark's measures.
- **Obligations:** they stay 377, and 16 in 11 cases each gain definitions at the end of their
  `given`; their `when` and `then` are unchanged. They are the 16 of the review's 34 whose outcomes
  read a local variable, the 5 judged noise and 11 judged useful. limits#249's two gain only what
  their MongoDB pipeline returns, cut at 120 characters, and dateutil#1600's `__reduce_ex__` names
  the first of its changes to `state`. A blind review since judged 3 of the 5 formerly noise
  useful with their definitions, and all 11 formerly useful still so; limits#249's two stayed
  noise (`docs/benchmark.md`, "Returned locals' definitions, reviewed blind").
- **Unchanged:** no corpus golden changes, and schema 1.5 is unchanged.

## Output-affecting corrections (2026-11-14, a schema's descriptions and a repeated transition)

Replayed with 0.22.1, the Action's field test on meal-manager's pull requests #40 and #43 kept the
obligations 0.19.0 and 0.19.3 had written, and two kinds of them say something false.

- **A schema's descriptions.** Three findings were on a tool's `SCHEMA` whose `description` texts
  alone changed: `clear_fridge`'s came to say that it empties the pantry staples too, and that it
  runs only after the user says yes. Each obligation asked to call `HANDLER`, which reads the
  changed `SCHEMA`, with input the changed value decides. `HANDLER` does read it, through its
  decorator `tool_handler(NAME, SCHEMA)`, which checks each call's arguments against the schema's
  `properties`, but nothing reads a description except an agent given the tool: the handler returns
  what it returned, and what changed is what the agent tells the user and when it calls the tool.
  A symbol whose body differs only in the `description` texts of the schemas it holds now marks its
  deltas `described_only`, and the obligation of their finding asks what an agent given the tool
  tells the user, asks before it acts, and calls under the new text. A schema is a dict literal
  with JSON Schema's `properties`, or a `type` that names a JSON Schema type, or a tool's
  `parameters`, `input_schema`, or `inputSchema`. A record such as `{"name": ..., "description":
  ...}` is none, and a description held in a variable is that variable's change. The finding and
  its category are as they were. A read through a decorator still counts as the decorated
  function's, since a changed `properties` is what calling `HANDLER` tests.
- **A repeated transition.** A state transition's obligation ended "and a repeated call keeps it
  stable". `register_cooked_meal`'s `HANDLER` counts each meal it is handed, so a second call
  moves its state. The obligation now asks for the state a repeated call leaves to be asserted.

On the 150 development cases no finding changes, so neither do the benchmark's measures. 16
state-transition obligations in 10 cases change their wording alone, and obligations stay at 363:
no case changes only a schema's descriptions. The `state assignment` golden changes in that wording;
schema 1.5 is unchanged. The performance tests take as long as on main.

## Output-affecting corrections (2026-11-16, an unknown finding beside a named one)

The labeled benchmark's sixth round, designed from its 180 development cases alone, with the sixth
held-out split unread. With 0.24.0, 254 of the findings on them were in no expected category: 138
beside a finding of their symbol that was, 65 where the symbol had none, and 51 on symbols whose
behavior did not change. 111 of them were unknown, and 81 of those stood beside a finding naming a
category on the same symbol: the named finding already says how the symbol changed, and the unknown
one only that something else in it did. The rest forms no group a rule could name, chiefly
dependency interactions labeled otherwise (57) and output contract changes beside other categories
(45). The fifth sample's 30 cases, read here for the first time, added errors of the same kinds.

- **An unknown finding joins the named one.** Once the obligations are written, an unknown finding
  beside one that names a category, on the same symbol, joins it: its evidence is appended to the
  named finding's, its obligations point to the named finding, and findings and obligations are
  numbered again. The named finding keeps its summary, confidence, risk, and assumptions; of
  several, the one of the highest confidence takes it. An unknown finding beside a refactor alone
  stays, as does a review question, which asks what static analysis cannot tell. A model, when one
  runs, still sees the unknown finding apart and may name it; the join acts on what stays unknown.
- **After the obligations, not where the rules build findings.** Simulated where the rules build
  their findings, the join cost 31 of the development cases' 458 obligations. The unknown finding's
  scenario, such as the one exercising both outcomes of a changed condition, had no finding left to
  write it, and a finding of a call that only computes, which had joined that obligation, fell back
  to its own weaker one. The named finding, scored again with the joined evidence, also rose in risk
  in 47 cases, and limits#154's verdict went from warn to review_required. After the obligations,
  every obligation stays word for word and only the finding it points to changes, each finding
  keeps its risk, and the summary's risk score falls in one case alone, black#5647's, from 46 to 43,
  still medium.
- **Two candidates rejected.** Reading a call of a `str`, `list`, `dict`, or `set` method on a local
  value, or of a pure standard-library function, as an internal call would have raised precision
  further, but loses correct findings: behavior changes given one in an expected category go from
  191 to 189 of 243, since the labels read value operations on external data, an environment
  variable's `get` or a Redis response's `split`, as dependency interactions.

| Measure, 180 development cases | 0.24.0 | With the correction |
| --- | --- | --- |
| Findings on Python | 547 | 466 |
| Precision, findings in an expected category | 238 of 492 (48.4%) | 238 of 411 (57.9%) |
| Precision, findings naming a behavior category | 238 of 381 (62.5%) | 238 of 381 (62.5%) |
| Recall, behavior changes given a finding | 242 of 243 | 242 of 243 |
| Recall, behavior changes given one in an expected category | 191 of 243 (78.6%) | 191 of 243 (78.6%) |
| Unchanged symbols given a finding | 35 of 191 (18.3%) | 35 of 191 (18.3%) |
| Unchanged symbols given one naming a behavior category | 28 of 191 (14.7%) | 28 of 191 (14.7%) |

The join only takes away unknown findings, and never a symbol's last one, so no behavior change
loses its finding or its category and no unchanged symbol gains or loses one: only precision in an
expected category moves. Findings go from 548 to 467, every obligation stays word for word, linked
to the same symbols, and every finding keeps one. The summary's overall confidence, weighted by
obligations, rises in 63 cases, since fewer unknown findings enter it; no overall risk or verdict
changes. The 18 corpus goldens are unchanged, and schema 1.5 with them.

**Measured once on the held-out split, against a criterion fixed before.** This entry and the
correction were committed before the sixth held-out split was measured with it, and only its summary
is read, as for its baseline. The correction holds on it if, against the reviewed labels, every
behavior change that has a finding keeps one (44 of 44), no fewer than 32 of 44 have one in an
expected category, precision in an expected category stays at or above 44.1% (41 of 93), and no
unchanged symbol gains a finding (4 of 32). It improves on it if a greater share of findings are in
an expected category. Unchanged symbols given a finding that names a behavior category, 3 of 32 at
the baseline, are reported apart, and are no part of the criterion.

**It held, and improved.** Measured once on 2026-11-16, after commit e7dcd6d had fixed the
correction and the criterion and been pushed, reading the summary alone and deleting the analyses
unread. The 0.24.0 column is the baseline of the same day, whose analyzer `main` still ran.

| Measure, 30 held-out cases | 0.24.0 | With the correction |
| --- | --- | --- |
| Findings on Python | 98 | 79 |
| Precision, findings in an expected category | 41 of 93 (44.1%) | 41 of 74 (55.4%) |
| Precision, findings naming a behavior category | 41 of 69 (59.4%) | 41 of 69 (59.4%) |
| Recall, behavior changes given a finding | 44 of 44 | 44 of 44 |
| Recall, behavior changes given one in an expected category | 32 of 44 (72.7%) | 32 of 44 (72.7%) |
| Unchanged symbols given a finding | 4 of 32 | 4 of 32 |
| Unchanged symbols given one naming a behavior category | 3 of 32 | 3 of 32 |

Held out, 19 unknown findings join a named one, and precision in an expected category rises from
44.1% to 55.4%, while every behavior change keeps its finding and its category and no unchanged
symbol gains or loses one, as on the development cases. Scored against each annotator's labels as
given, it rises from 51.6% to 64.9% with gpt-6.1-terra's and from 38.7% to 48.6% with Claude Opus
5.5's. The held-out findings by category and by case, and their disagreements, stay unread; the
split has measured this correction, so the next one waits for a new held-out sample.

## Output-affecting corrections (2026-11-17, a return whose value did not change)

A blind review of 40 obligations on the fifth sample's 30 cases, 20 written by 0.25.0 and 20 by
0.19.4, shown without saying which, judged 8 and 10 useful. That is no difference: the two-sided
Fisher exact test gives p = 0.75, and 64 of 0.25.0's 81 obligations on those cases are word for
word 0.19.4's. Among the noise, two reasons recurred in three or more of 0.25.0's cards. One was an
obligation that names no input telling the new behavior from the old, which no rule supplies. The
other was a return contract asked of a return whose value did not change. Every "Assert the
consumer-visible contract of what X returns" card of that kind was judged noise, five across the two
versions, in two shapes:

- **A call returned directly.** authlib#1026's `fetch_access_token` passes the configured
  parameters when it builds the client, and `token = await client.fetch_token(url, **params)` with
  `return token` became `return await client.fetch_token(url, **kwargs)`. The call's arguments
  changed, which its call change says, and the return hands back that call's result as before.
- **A falsy local turned into `False`.** pycasbin#398's `_add_policy` and `_add_policies` check
  for a duplicate before they write, and `rule_added = self.model.add_policy(...)` with
  `if not rule_added: return rule_added` became `if self.model.has_policy(...): return False`.
  The value returned under `if not rule_added` was falsy, as `False` is. What changed is the order
  of the adapter's and the model's writes.

**The correction.** A return change is dropped beside its symbol's other changes in either shape:

- each removed return value is a local the old code assigns once, whole, from a call it never
  changes in place, and an added value calls the same callee, awaited as the old one was or not;
- or each removed value is a name returned right under `if not <it>`, and each added value is a
  falsy literal: `False`, `None`, `0`, an empty string, tuple, list, or dict.

A return change that is its symbol's only change stays.

**Measured on the 180 development cases, its reach is the two pull requests it came from.** 45
symbols there keep a return change, and the two shapes hold for 6 of them: authlib#1026's two
`fetch_access_token` and pycasbin#398's four `_add_policy` and `_add_policies`. A looser first
shape, any call once returned locals are replaced by what they hold, also held for tenacity#645's
two `__call__`, whose output contract change the labels expect, so it was not used. Every benchmark
measure stays as it was, since each of the six symbols keeps its output contract change through the
condition and assignment changes beside the return. The obligations go from 458 to 452: the six
return contracts go, five of them the cards the review judged noise, and none appears. Every
finding keeps an obligation, each dependency finding joining its symbol's condition obligation. The
six findings' confidence falls from 0.80 to 0.76 and their risk scores by 1 or 2. The two cases'
overall risk scores fall by 2, and their overall confidence slightly. It was implemented although
no other case shows either shape and no held-out split was left to measure it, to keep that noise
out of the obligations.

## Output-affecting corrections (2026-11-19, a bare raise and two files' alike quotes)

The Action's field test on meal-manager's pull requests #52, #54, and #55 and four claim-ledger pushes
was replayed with 0.25.1. Two of its obligations said something false, or left out what a test needs
to know:

- **A bare `raise`.** Two of meal-manager's handlers gained one:
  - #54's `list_cooking_history` re-raises a read error that does not mean the history is damaged.
  - #55's `delete_history_entry` re-raises the original error after it rolls back.

  `FeatureVisitor.visit_Raise` recorded each raise's exception, and a bare `raise` has none, so it
  recorded `unparse_redacted(None)`, which is `None`. Each obligation then said the handler "now also
  raises `None`". The visitor now records `raise`, among the symbol's raises and in its statement
  order. `_what_changed` says "raises again what it caught", the words an added callable's outcomes
  already used for one, and so does the obligation that names what a symbol still raises.
- **Two files' alike quotes.** Each handler module of meal-manager defines its own `HANDLER`, and
  #54 gave two of them, `delete_history_entry` and `get_meal_suggestions`, the same test of
  `history_repo.damaged()`. Equivalent obligations merge on their normalized texts and coverage
  status (the merged-obligation entry below). A scenario that quotes its evidence names its symbol
  but not its file, so the two findings shared one "Exercise both outcomes of the changed condition
  in `HANDLER`". It said nowhere which handler a test should call. A quoting scenario's merge key
  now also holds the files of its finding's evidence. A category's scenarios quote nothing and still
  merge across files, as do a finding's model-suggested scenarios and its review question.

**Measured on the 180 development cases.**
- Every benchmark measure, and every scored finding, stays as it was. One evidence text changes:
  anyio's `MemoryObjectSendStream.send`, whose raises now read `raise` for `None`. Its obligation
  says it "now raises `ClosedResourceError` where it raised again what it caught".
- Three obligations that two files shared become one for each file, so the obligations go from 452
  to 455. Each pair is a module and its twin:
  - anyio's `UNIXSocketStream.send_fds`, in the asyncio and the trio backend;
  - limits' `RedisClusterStorage.__init__`, in the synchronous and the asynchronous storage;
  - redis-py's `record_streaming_lag_from_response`, in the synchronous and the asynchronous
    recorder.

**In the seven field analyses**, only meal-manager#54 and #55 change: their two bare raises, and
#54's shared obligation, which becomes two.

## Output-affecting corrections (2026-11-19, a module's names on their own)

The Action's field test on meal-manager's pull requests #52, #54, and #55 was replayed with 0.25.1.
Every one of its eight module-level findings had an obligation that bundled every name its changed
assignments write with every reader of any of them:

- **A redescribed schema beside a new constant.** In four of meal-manager's tool modules,
  `list_dishes`, `list_fridge`, `get_meal_suggestions`, and `list_cooking_history`, the `SCHEMA`
  changed only its description. The new text tells the agent what to do: "tell the user, and don't
  say they have no recipes". A `DAMAGED_WARNING` constant was added beside it.
  - `is_redescribed` judges a symbol's whole body, so no module read as redescribed.
  - Each obligation asked what `HANDLER` does with the changed `DAMAGED_WARNING` and `SCHEMA`.
  - `HANDLER` changed to return the warning, and its own findings said so. The test the
    description asks for, of what the agent then tells the user, went unasked.
- **Readers of any name read as readers of all.** `src/__init__.py` gained `unreadable_json` in
  `__all__`, a logger, and a constant that only the new `_keep_unreadable` reads. Its obligation
  asked what `_keep_unreadable` does with all three, `__all__` included. In #55,
  `delete_history_entry`'s module added a logger beside a `SCHEMA` that gained a property, and
  one obligation asked about both.

**The correction.** `_module_scenarios` judges a module's changed top-level names each on its own,
from what `ast_diff` now records of each assignment:
- **The schemas' descriptions in its value.** `extract.described_value` records a digest of the
  value with those texts blanked, and the texts. A name whose one changed assignment on each side
  keeps the digest changed only those texts. It takes the dialog obligation, beside whatever else
  changed, which quotes the first text that changed around where it changed, up to 400
  characters.
- **An f-string's prose.** An f-string description's literal parts are such text, and what it
  interpolates is code. A body's `fingerprint_without_descriptions` blanks that prose too, so a
  tool whose f-string description alone changed reads as redescribed.
- **The module's exports.** A changed `__all__` asks what a star import binds, naming the names it
  gained or lost.
- **Names the old side never wrote.** Such a name, read only by symbols that have findings of their
  own, takes no obligation of its own: its readers changed to read it, and their findings say what
  they do with it. When every name is such, the module keeps the one obligation that names their
  readers. Linked away, it would join its top-level code's call, which runs only as the module is
  imported.
- **The rest.** The other names name only their own readers, and those no code reads are asked
  about apart.

An assignment whose values read alike as far as they are recorded, which happens when a long value
changed past its first 200 characters, is now said to "differ from what it assigned only past the
part shown", where both sides were quoted the same.

**Measured on the 180 development cases**, against `main` with the previous entry's corrections:
- Every benchmark measure, scored finding, and evidence text stays as it was. 7 of the 455
  obligations, in 6 cases, are worded anew, and none appears or goes.
- **Five `__all__`s now name what they gained:**
  - httpx's `__init__.py` and `_auth.py` gained `FunctionAuth`;
  - packaging's `ranges.py` gained `RangeRelation`, and its `_ranges.py` gained
    `ranges_are_disjoint`;
  - attrs' `validators.py` gained `ne`.

  Two of them, httpx's `__init__.py` and packaging's `_ranges.py`, had quoted the same cut text on
  both sides. packaging's `ranges.py` no longer names its reader, `__dir__`, which returns
  `__all__`. What a star import binds is the concrete test of the same list.
- **Two assignments now say they differ past the part shown.** stamina's
  `_RetryContextIterator.from_params` and rq's `BaseWorker._start_scheduler` hold values that differ
  past their first 200 characters, and each had quoted the same cut text twice.
- No development case changes only a schema's descriptions, or adds names beside a redescribed or
  exported one. The dialog obligation and the covered names act in the field alone.
- **An earlier version made two cases worse.** It linked a module whose names were all covered, or
  left only unread, to the obligation of its top-level call, which runs only as the module is
  imported. rich's `style.py` and marshmallow's `types.py` lost the obligation that names their
  readers that way. Such a module keeps that obligation now.

**In the seven field analyses**, only the eight module-level findings of meal-manager#52, #54, and
#55 change, through 7 obligations:
- Four tool modules' obligations ask for the agent's dialog, quoting the instruction their
  descriptions gained. A fifth, whose module had read as redescribed already, now quotes what
  changed rather than the same cut text twice.
- `src/__init__.py`'s two findings share one asking what a star import binds, now that `__all__`
  also lists `unreadable_json`.
- #55's `delete_history_entry` names only its `SCHEMA` and `HANDLER`, which reads it.

## Output-affecting corrections (2026-11-19, a declaration joins its implementation)

The Action's field test on meal-manager's pull requests #54 and #55, replayed with 0.25.1, had
five findings on members of a repository `typing.Protocol`: `HistoryRepository.damaged`,
`.append_event`, and `.reinstate_event`, and `FridgeRepository.consumable` and `.restore`.

- **No code of their own.** Each member's body is `...`. A call through one reaches an
  implementation's code, so there was nothing of its own to test. Yet each obligation asked to
  characterize the declaration "with a representative input", or to call it with an argument
  omitted.
- **An implementation beside each.** Each stood beside the finding on the method of the same name
  of its JSON implementation, `JsonHistoryRepository` or `JsonFridgeRepository`, whose obligation
  listed what to assert.

**The correction.**
- **What `extract.declares_only` marks.** A member of a `Protocol`, or a method decorated
  `abstractmethod`, whose body holds nothing but a docstring, `...`, `pass`, or a raise of
  `NotImplementedError`. A snapshot records it as `declared_only`, beside the bases of the method's
  class.
  - Not marked: a `Protocol`'s default, or an abstract method with code a subclass reaches through
    `super()`, since that code runs.
  - Not marked either: a plain class's method that does nothing by default. It is a hook, and its
    default is its behavior, like authlib#1041's `revoke_authorization_code_tokens`.
- **Where the join runs.** After the obligations are written and an unknown finding has joined a
  named one, `service._join_declared_to_implementation` joins a declared finding to the finding on
  an implementation that the same change touches.
- **What counts as an implementation.** A method of the same name on a class that names the
  declaring class among its bases, or whose name holds the declaring class's name. Of several, the
  finding in the declared one's category comes first, then the one of the highest confidence.
- **What the join does.** The declaration's evidence is appended to the implementation's finding.
  Its obligation goes with it rather than pointing to the implementation, whose own obligations say
  what to assert.
- **What stays.** A declared finding with no such implementation, a review question, or a
  declaration removed. Its obligation asks to exercise the method through each class that
  implements it, since that is where its contract holds or fails.

**Measured.**
- **On the 180 development cases, nothing changes:** every benchmark measure, finding, evidence
  text, and obligation stays as it was. An AST survey of their findings found none on a member of a
  `Protocol` or on an abstract method. The other `...` bodies it found belong to `@overload`
  signatures, plus authlib#1041's hook, which is labeled an added symbol with no category. So only
  the field can measure this correction.
- **In the seven field analyses, the five findings join their implementations' findings:**
  - meal-manager#54 goes from 17 findings to 16, and from 22 obligations to 21;
  - #55 goes from 20 findings to 16, and from 22 obligations to 18;
  - nothing else changes.

## Output-affecting corrections (2026-11-19, one card for findings that share their obligations)

In the Action's field test, five findings repeated a sibling on the same symbol: the same test
obligations under another category. The pairs were:
- `dependency_interaction_change` beside `output_contract_change`, in claim-ledger's
  `_stale_because` and `main`;
- `dependency_interaction_change` beside `error_handling_change`, in its `transcripts` and
  `last_session`;
- `default_behavior_change` beside `output_contract_change`, in meal-manager's
  `JsonHistoryRepository.append_event`.

A reader met each test twice under two names.

**Measured before choosing.** On the 180 development cases, 83 pairs of findings on one symbol had
the obligations of one all among the other's. Among them, the labels expect only the second
category in 42, only the first in 12, both in 16, and neither in 13. So which category is right
depends on the case. Joining either finding changes the scored categories:

| Rule | Joined | Precision | Changes given one in an expected category |
| --- | --- | --- | --- |
| None (both kept) | 0 | 238 of 411 (57.9%) | 191 of 243 (78.6%) |
| Drop `dependency_interaction_change` beside another | 72 | 214 of 339 (63.1%) | 182 of 243 (74.9%) |
| Keep the most obligations, then not `dependency_interaction_change` | 82 | 207 of 329 (62.9%) | 178 of 243 (73.3%) |
| Keep the first, in ID order | 82 | 181 of 329 (55.0%) | 153 of 243 (63.0%) |

Each join that raises precision costs changes their only right category: pycasbin#398's four
`_add_policy` and `_add_policies`, and authlib#1026's three `fetch_access_token` and
`fetch_token`, expect the dependency interaction. Which category is right is a classification
question for a correction round, measured on a held-out split, and none is left unspent.

**The correction, in the brief alone.** `renderer._duplicate_groups` groups the findings of one
symbol, by its first evidence, where the obligations of one are all also another's, through any
chain of such pairs. `_finding_lines` writes each group as one card. The card names every finding's
ID with its baseline mark, every category, and the risk and confidence of the riskiest. It joins the
distinct summaries and observable impacts, and shows each evidence once. A review question keeps its
own card. The analysis keeps each finding, so the JSON, its categories, the obligations' links, the
baseline comparison, and every benchmark measure stay as they were.

**Measured.**
- **Development cases.** On the 180 development cases, 81 cards hold 163 findings, in 57 cases:
  80 pairs and pluggy#799's three findings on `_render_value`. The brief lists 385 cards where it
  listed 467 findings.
- **Field replay.** With 0.26.0, seven pairs become one card each:
  - claim-ledger push 726e2e1's `_stale_because`;
  - push fa23454's `last_session`;
  - push 07624f4's `main` and `transcripts`;
  - meal-manager's `src/__init__.py`, `_keep_unreadable`, and `JsonHistoryRepository.append_event`.

## Output-affecting corrections (2026-11-19, an added optional parameter)

A signature whose defaults differ was read as a changed default, `SDW-RULE-DEFAULT`, whatever made
them differ, and a parameter added with a default makes them differ too. The finding then said that
"a callable default argument appears to have changed", and that callers omitting the argument "may
now observe a different result or path". Its obligation said the parameter "is omitted, which its
new default allows", and asked for the result that default gives. In the Action's field test, the
reviewer judged three such findings in meal-manager's pull requests 54 and 55 useful, on
`atomic_write_json`, `JsonHistoryRepository._save`, and `JsonHistoryRepository.append_event`. Each
note called the label imprecise: an optional parameter was added, and no existing default changed.
The test the notes asked for was the old behavior: a call that omits `target_damaged`, `damaged`,
or `consumed` does what it did.

**The correction.** Extraction now records each callable's parameters in order, with how a caller
passes each. Comparison names the parameters a signature gained when a caller may omit every one
and the calls made before still bind as they did:
- each added parameter has a default or gathers extra arguments;
- no parameter is removed or changes kind;
- positional parameters are only appended, and never while the old signature gathered extra
  positional arguments, which the new one would now take;
- no old parameter's default changes, appears, or goes.

Such a finding, `SDW-RULE-DEFAULT-ADDED`, says that "a callable gained an optional parameter", and
that callers omitting it should get what they got before. Its obligation asks for the result the
callable gave before the parameter was added. A default that changed, a parameter that existed and
gained a default, and an added parameter every caller must pass keep their wording.

**Why the category stays.** It stays `default_behavior_change`. On the development cases, four
findings are of signatures that only gained optional parameters. The labels expect
`default_behavior_change` on two of those symbols, rq#2566's `RQScheduler.__init__` and
authlib#1026's `OAuth2Client.__init__`, and `output_contract_change` on one,
django-oauth-toolkit#1931's `_login_required_response`. They expect neither on marshmallow#2799's
`Field.__init__`. Reading the four as output contract changes, as other signature changes are read,
would trade two right categories for one.

**Measured.**
- **Development cases.** On the 180 development cases, every measure is unchanged, and so are the
  467 findings and 455 obligations in number. Exactly the four findings above change, in their
  summary, impact, and obligation.
- **Field replay.** In meal-manager's pull requests 54 and 55, exactly the three judged findings
  change, in their summary, impact, and obligation. Their category, confidence, and risk are
  unchanged, and so is everything else in both analyses.

## Output-affecting corrections (2026-11-28, a docstring, and the functions around a change)

In the Action's field test, meal-manager#62 changed the decorator factory `tool_handler`. The
condition in its nested `runner` came to log a deliberate error as a warning, and the factory's
docstring came to say so. The analysis reported the change in three functions: `runner`,
`decorate` around it, and `tool_handler` around both.
- **`decorate` repeated `runner`'s card.** It changed only as `runner` did. So `SDW-RULE-NESTED`
  gave it `runner`'s category, and it shared `runner`'s obligation. But it had a card of its own
  with the same test, because the cards of one change were per symbol.
- **`tool_handler` quoted its docstring.** `ast_diff` quotes a change no rule names by the lines its
  hunks span in the symbol's own code, without blank lines and comments. Here the docstring's
  lines were the only ones. So the factory kept an obligation of its own, "Clarify and characterize
  what the changed lines of `tool_handler` do", which quoted the docstring as code.

**The corrections.**
- **A docstring is no changed line.** `SymbolSnapshot.docstring_lines` records the lines a
  symbol's docstring spans. `_changed_lines` leaves them out, as it leaves out the symbols the
  symbol holds. A docstring runs nothing, and the fingerprints already set it aside.
  - A function whose docstring changed beside a nested function now changed only as that function
    did, and shares its obligation.
  - A function whose code also changed quotes only that code.
- **One card for a change and each function around it.** `renderer._duplicate_groups` also groups
  some findings of different functions.
  - **Which.** One finding's evidence is "body changed" alone, so its function changed only as the
    code nested in it did. The other is on a function nested in the first, and its obligations hold
    all of the first's.
  - **The card.** It says "One change, and each function around it that changed only through
    it".
  - **What keeps its card.** A function with an obligation of its own, or with code of its own
    that changed, keeps its card.

  The analysis keeps each finding.

**Measured.**
- **Development cases.** On the 180 development cases, no finding, obligation, or benchmark
  measure changes, since no obligation quoted a docstring. Four cards join a nested function's:
  - tenacity#679's and #696's `retry` beside `retry.wrap`;
  - werkzeug#3329's two `run_wsgi` findings beside `execute`'s two;
  - pluggy#799's `PluginManager.enable_tracing` beside its `after`.

  The brief lists 381 cards where it listed 385.
- **Field replay.** Of the eleven judged field analyses, only meal-manager#62 changes.
  `tool_handler`'s docstring obligation goes, so the eleven hold 106 obligations where they held
  107. `runner`'s obligation covers all three findings, on one card. #62's brief lists two cards
  where it listed four.

## Output-affecting corrections (2026-11-28, an exception with nothing of its own)

In the Action's field test on claim-ledger, two findings were on added exception classes whose
bodies are empty:
- `Refused(Exception)` in push 6c00f52's `tools/ship.py`, which seven functions the change adds
  raise;
- `LabelError(Exception)` in push 22f0904's `tools/daily_use.py`, which `_hand_labels` raises.

Each was "A callable or structural symbol was added", and each obligation asked to "characterize
the new" class: called with a representative input, its result asserted as its contract. Raising
such a class tests only what it inherits. What it means is where code raises it: what for, with
what message, and what the caller then sees. The findings on the functions that raise them said
that, with the outcomes they list.

**The correction.** It works like a declaration's join to its implementation, and is applied after
it.
- **Which classes.** Extraction marks a class as `bare_exception` when three things hold:
  - Its bases name an exception: a base whose last name ends as every builtin exception's and
    warning's does (`EXCEPTION_NAME_ENDINGS`), or a class of the same file whose bases name one,
    followed through at most `MAX_EXCEPTION_BASE_DEPTH` classes.
  - It has no decorator.
  - Its body holds nothing but a docstring, `...`, or `pass`, and it has no method.
- **The join.** A finding on such a class that the change adds joins the finding on code that
  raises it (`service._join_exception_to_raiser`).
  - That code adds a raise of the class (`raise_change`), or is a callable the change adds whose
    outcomes raise it.
  - Of several, the first in the class's own file, then in line order, takes it.
  - The class's evidence is appended to that finding, and its own obligation goes with it.
- **What stays.** A class that no finding raises keeps its finding and its obligation. So do a
  review question and a class the change removes. A class with a method, a class attribute, or a
  decorator does something of its own and keeps its finding.

**Measured.**
- **Development cases.** On the 180 development cases, nothing changes, as with the declarations.
  None of their findings is on an added exception class: their labels name a single added class,
  packaging#1473's `RangeRelation`, an `enum.Enum`. The benchmark cannot measure the correction,
  and only the field can judge it.
- **Field replay.** Of the eleven judged field analyses, exactly the two findings join:
  - `LabelError` joins `_hand_labels`;
  - `Refused` joins `prepare`, the first of its seven raisers in `tools/ship.py`.

  The analyses hold 97 findings where they held 99, and 104 obligations where they held 106.
  Nothing else changes.

## Output-affecting corrections (2026-11-28, the changed lines no test ran)

In the Action's field test, the obligation of a callable a change added asked for each of its
outcomes, and listed them. The change's own tests had often run every changed line of it but a few,
and a coverage report says which:
- **Push 6c00f52.** In claim-ledger's new `tools/ship.py`, eleven callables had such lines. Each
  time they were the error path: an `except` clause and what it raised or returned, or a
  `raise Refused(...)` under a check.
- **Push 22f0904.** The lines of `_hand_labels` were the handler of a line of malformed JSON.

**The measurement.** It lies in the field-test repository, in `uncovered-lines/`, and its criterion
was committed before anything was computed. It covers the seven analyses of the second judgment.
Two readers saw the reviewer's note and the code of each finding, but neither the lines nor this
rule. Each traced which lines a test of the case the note asks for would run.
- **The hits.** 15 findings had such lines, and on 14 of them that case runs one.
- **The miss.** It shared its symbol's lines with another finding, which the correction now names
  instead.

**The correction.**
- **Own lines.** `ast_diff` gives each delta the head-side lines of its symbol's own code that the
  diff changed (`StructuralDelta.own_lines`, `analyze._record_own_lines`).
  - They are the lines a change no rule names already quotes: inside the symbol and outside the
    symbols it holds, without blank lines, comments, or its docstring. For `<module>`, no
    definition is among them either.
  - A finding's evidence span is its whole symbol. Cut to the diff, as the coverage verdict cuts
    it, it would have put the lines of a function's nested functions in the function's finding,
    and those of every function in the `<module>` finding.
- **Not run.** `service._unrun_lines` keeps the lines the report lists as not executed
  (`CoverageMap.unexecuted`). A file the report does not cover names none, since the report says
  nothing of its lines.
- **Named.** `obligations._name_unrun_lines` names them in the Given of the finding's first
  obligation that asks for a test, never in a review question's
  (`evidence_scenarios.with_unrun_lines`).
  - Up to three are quoted, redacted as evidence is, and the rest are counted. Fewer are quoted
    where the Given would be too long.
  - A finding folded into another's obligation names them there.
  - When several findings of one symbol each ask for a test of their own, its lines are named
    once, in the obligation that comes first.
- **What stays.** The coverage status, the risk score, and every other text stay as they were.

**Measured.**
- **Development cases.** They have no coverage report, so nothing changes: every measure, the 467
  findings, the 455 obligations, and the 381 cards.
- **Field replay.** The eleven judged field analyses were replayed with each head's own coverage.
  Their findings and their 104 obligations stay the same, but for the Given of 17 obligations,
  which now names lines:
  - 11 in claim-ledger's push 6c00f52;
  - 2 in push 22f0904: `_hand_labels`'s handler, and a `continue` in `misplaced`;
  - 1 each in pushes fa23454 (`transcripts`' `except OSError: continue`) and 32ab858
    (`_by_configuration`'s `if untimed:`);
  - 2 in meal-manager's pull request 55: the handler's rollback that fails too, and two of its
    messages; and `_describe_restored`'s entry for an ingredient not in the fridge.
- **Where it reaches.** Only an analysis given a coverage report. Neither field repository passes
  one to the Action yet.

## Output-affecting corrections (2026-11-29, a dispatch table's routes)

In the Action's field test, claim-ledger's push 22f0904 added a `misplaced` command to
`tools/daily_use.py`. Its `main` returns what the command's function returns, through a table of
callables written in place: `return {'recording': recording, …, 'referents': referents,
'misplaced': misplaced}[args.command](args)`. The change added the route `'misplaced': misplaced`,
and the finding read it as a changed return, `SDW-RULE-RETURN`. It said that "a visible return
expression or shape appears to have changed", and that consumers "may observe a different value,
status, field, or container shape". Its obligation asked for "the returned value, its type,
fields, and shape included". That value is whatever the command's function returns, and no command
`main` routed before reaches another callable. The test the change calls for is that `main`, given
`misplaced`, calls `misplaced`, and that every other command reaches what it reached before.

**The correction.**
- **Which returns.** Extraction records, for each value a callable's own code returns, the table of
  callables written in place that it calls through (`extract.dispatch_table`,
  `SymbolSnapshot.dispatches`):
  - a dict literal subscripted by a key and called, `{…}[key](args)`, or read with
    `.get(key, fallback)` and called, awaited or not;
  - what picks the route, the arguments, the fallback, and each route, a key and its callable, a
    key written twice holding the last;
  - none for a table with a `**` entry, whose routes are not all written, or of more than
    `MAX_DISPATCH_ROUTES` routes.
- **Which changes.** Comparison reads a changed return as a route change when one returned value
  changed on each side, both call through such a table, and what picks the route, the arguments,
  the fallback, and the await stay the same (`compare.route_changes`). The delta's metadata names
  the routes the table gained, lost, and sent to another callable, and how many it kept. The same
  routes in another order are no route change.
- **The finding.** It is `SDW-RULE-ROUTE`. It says that "a dispatch table gained a route", or that
  its routes changed, and that every other key should reach the callable it reached before.
- **The obligation.** It asks where each changed key now leads (`evidence_scenarios`):
  - Given: "`main` calls what its table holds for `args.command`, and the table now also routes
    `'misplaced'` to `misplaced`".
  - When: "`main` is called with input for which `args.command` is `'misplaced'`".
  - Then: "It calls `misplaced(args)` and returns what that returns; every other key reaches the
    callable it reached before".
  - A route the table lost raises `KeyError`, or falls back to the `.get` default, and a key sent
    elsewhere names both callables.
- **What stays.** A returned dict that gains a key is the value itself, and keeps its wording. So
  does a table held in a variable, which other rules read: a local one as an assignment that feeds
  the returned value, a module's as a name and its readers. The route's finding keeps a card of its
  own. The callable the change adds keeps its finding and its obligation, which asks what it
  returns.

**Why the category stays.** It stays `output_contract_change`, as `SDW-RULE-DEFAULT-ADDED` kept
its category. A key routed elsewhere does return another callable's result, and the confidence
stays the return's too. No return of the development cases calls through such a table, so their
labels cannot judge another category, and keeping it changes no measure.

**Measured.**
- **Development cases.** On the 180 development cases, nothing changes: every measure, and every
  analysis field for field, its brief included, with 467 findings, 455 obligations, and 381 cards.
  None of their returns calls through such a table.
- **Field replay.** Of the eleven judged field analyses, only claim-ledger's push 22f0904 changes.
  In it, only `main`'s route finding changes: its summary, its impact, and its obligation's title,
  Given, When, and Then. Its category, confidence, risk, and evidence stay, and so does everything
  else in the eleven: 97 findings, 104 obligations, and 86 cards.

## Output-affecting corrections (2026-11-30, a call quoted whole)

In the Action's field test, claim-ledger's push 0c45914 made `audit` call
`_join(entries, mine, extraction.claims, cfg, root, clock)` where it had called
`_join(entries, extraction.claims, cfg, root, clock)`. Its obligation said that `audit` "now calls
`_join(entries, mine, extraction.claims, cfg, root)`", a call the code does not make. Extraction
recorded a call by its first five positional arguments and its first five keywords, each cut at 100
characters, and marked neither cut. A quote could leave arguments out without saying so, and two
calls that differed only past a cut read as the same call: a `logging.info(...)` statement whose
sixth argument alone changed left only "body changed".

**The correction.**
- **What a call records** (`extract.call_text`). It records its name and every argument, positional
  ones first.
  - Each argument is cut at `MAX_CALL_ARGUMENT_CHARS`, 100 characters as before, and the whole call
    at `MAX_CALL_CHARS`, 1,000. Each cut shows as `…`.
  - A call cut anywhere ends with a digest of all of it, as an assigned value cut at 250 characters
    does (`unparse_whole`), so two calls that differ only past a cut still differ.
  - A mapping unpacked into the keywords reads `**options`, as Python writes it, not `**=options`.
- **What a quote shows.** A quote leaves the digest out (`extract.CUT_DIGEST`, read by
  `evidence_scenarios._flat`). When one call replaced another and either is longer than a recorded
  value, 200 characters, each is recorded from 30 characters before where the two first differ
  (`compare._around_difference`). Recorded from its start, each showed only what the two share.
- **What stays.** The probes the category rules read still cover the first five arguments of each
  kind, so a keyword past them names no category by its name alone: the probe reaches no further
  than the display text, as "prose in string literals" below explains. Every value that is not a
  call keeps its quote.

**Measured.**
- **Development cases.** On the 180 development cases, 37 analyses change. Most change only in how
  a call reads: its later arguments, a `…` where it was cut, a digest in the evidence text, and
  `**kwargs`. Three findings change:
  - django-commons/django-axes#1522: `setup(...)` changed `python_requires` and `install_requires`
    past its fifth keyword, which left only "body changed", an `unknown_semantic_change`. It is now
    a `dependency_interaction_change`, the label's category. Its obligation quotes both versions
    from `python_requires='>=3.10'` to `'>=3.11'`, and `django>=4.2` to `django>=5.2`.
  - encode/django-rest-framework#10021: `get_unique_together_validators` passes
    `code=violation_error_code` to `UniqueTogetherValidator(...)`, its sixth keyword, where it passed
    `code=getattr(constraint, 'violation_error_code', None)`. Its finding moves from a
    `dependency_interaction_change` to a `validation_change`, the label's category.
  - hynek/stamina#157: `_RetryContextIterator.from_params` no longer passes `_cms_to_exit=[]` to
    `cls(...)`, past its fifth keyword. That call is now a changed call, and the retry rule reads it
    as a `retry_timeout_change`, which the label does not name. The finding on its changed
    assignment stays.
  - The measures move with them:
    - precision in an expected category goes from 238 of 411 (57.9%) to 240 of 412 (58.3%);
    - precision naming a behavior category goes from 238 of 381 (62.5%) to 240 of 383 (62.7%);
    - recall in an expected category goes from 191 of 243 (78.6%) to 192 of 243 (79.0%);
    - every other measure stays.
  - The analyses hold 468 findings where they held 467, 456 obligations where they held 455, and
    382 cards where they held 381.
- **Field replay.** Of the fourteen judged field analyses, four change. They hold 121 findings, as
  before, 129 obligations where they held 128, and 107 cards where they held 106.
  - claim-ledger's push 0c45914: `audit`'s obligation quotes the call it makes, `clock` included.
  - meal-manager#55: `JsonHistoryRepository.append_event` now passes `consumed=consumed` to
    `CookingEvent(...)`, its sixth keyword, which no call showed. Its finding takes an obligation of
    its own on that call, where it shared the obligation of the finding beside it on the argument
    callers omit. `CookingEvent.from_dict`'s obligation names its changed `cls(...)` call too.
  - claim-ledger's push 32ab858: `latency` changed the dict it appends past its 100th character.
    Its finding there becomes a `dependency_interaction_change`, where it was an
    `unknown_semantic_change`, and keeps its obligation.
  - meal-manager#62: its evidence reads `fn(args, **kwargs)`.

## Output-affecting corrections (2026-11-30, a private signature every call followed)

In the Action's field test, three private callables of claim-ledger changed their signatures, and
the same commits changed every call to them: `_patterns` in push edf8501, and `_judge` and `_join`
in push 0c45914. Each took the obligation "Check former contract behavior": "A caller calls
`_patterns` as its former signature … allowed", and "It still works, or fails with an explicit
error". No code makes that call, and making it would only show Python raising a `TypeError`. The
public `judge`, which push 0c45914 also changed, keeps that obligation: a caller outside the
repository may still make the old call.

**The correction.**
- **Which signatures** (`evidence_scenarios._followed`). A finding's evidence on a changed signature
  is followed (`Context.followed`) when:
  - the callable is private: a part of its qualified name starts with an underscore and is no
    dunder (`is_private`);
  - the change is neither a default nor only annotations, which have scenarios of their own;
  - the call graph is whole, and every symbol it finds calling the callable by its name has a finding
    whose changed calls include a new call to it. A caller left making the former call keeps the
    obligation, which then asks about a call the code still makes.
- **What the finding asks.** Its scenario is written from its other evidence, a followed signature
  coming last (`_primary`): `_judge`'s new branch, `_join`'s changed call. A finding with nothing but
  a followed signature is weakly anchored, and `generate_obligations` links it to another finding's
  obligation: one on its own symbol first, then one of the code calling it (`_folded`). `_patterns`
  shares the obligation on its changed boundary.
- **What a changed call records.** What every call the new side makes anew calls (`called_anew`),
  however many. The metadata quotes at most four of the calls, and `judge`'s new call to `_judge` was
  its fifth.
- **What stays.** Every finding and its category, and a public callable's former contract.

**Measured.**
- **Development cases.** On the 180 development cases, one analysis changes, and no measure.
  pallets/click's `_tempfilepager` gained `cmd_params`, which its callers pass. Its finding shares
  the obligation on its changed call to `subprocess.call`, so the analyses hold 455 obligations where
  they held 456, and 381 cards where they held 382. Their 468 findings stay.
- **Field replay.** Of the fourteen judged field analyses, only the two with those callables change,
  claim-ledger's pushes edf8501 and 0c45914. Their 121 findings stay.
  - `_patterns` shares the obligation on its changed boundary, so the fourteen hold 128 obligations
    where they held 129, and 106 cards where they held 107.
  - `_judge`'s finding, and `_Turn`'s with it, ask for both outcomes of `_judge`'s changed condition.
  - `_join`'s finding asks for the outcome of its changed call.

## Output-affecting corrections (2026-11-30, a boundary a membership replaced, and one test twice)

In the Action's field test on claim-ledger's push edf8501, two findings of a function asked for
something its change does not hold:
- `_patterns` came to test `decided.position not in {entry.position for entry in own}` where it
  tested `decided_in < row['turn_number']`. Its obligations asked for an input exactly at the
  boundary, and for inputs just below and just above it. The delta's probe reads the values it
  changed on both sides, and the removed ordering made it compare a boundary, but the membership
  that replaced it has no input just below or above it.
- `_misplacement` came to test `turn_of not in turns`. One obligation said that it "now compares"
  it where it compared `row.get('turn_number') in commits[session]`, and one that it "now also
  tests" it. Both asked for both outcomes of the changed condition. A comparison and the condition
  that is that comparison are two deltas. The comparison's finding named a category, as the removed
  comparison fed the returned value, and the condition's did not, so it joined the named one after
  each had written its obligation.

**The correction.**
- **A replaced boundary** (`compare.compares_now`, `Change.boundary_replaced`). A changed comparison
  or condition records whether a value the new side changed compares a boundary. A comparison that
  replaced one comparing a boundary, one for one, and that tests membership or identity, compares
  none. Its obligation asks for what replaced the boundary (`_boundary_scenarios`):
  - Title: "Exercise the comparison that replaced the boundary in `_patterns`".
  - Given: "`_patterns` now compares `…` where it compared `…`; inputs sit on each side of that
    former boundary, and the new comparison holds for one and not for another".
  - Then: "Each gets the outcome the new comparison gives it, which is asserted".
- **Where both obligations stay.**
  - **More values removed than added.** The boundary may have moved elsewhere rather than given way
    to what was added: meal-manager#68's handler stopped comparing `cooked_on > date.today()`, which
    moved to `parse_cook_date`, as its `raw_date is None` became `given is None`.
  - **A new equality.** It may still compare a length the probe does not see: more-itertools's
    `numeric_range.__eq__` came to compare `len_self != other._len` where it compared
    `len_self != len(other)`.
- **One test written twice** (`obligations._same_test`). A quoting scenario joins an obligation
  already written when both of these hold:
  - it asks the same, with the same type, title, When, Then, files, and coverage status;
  - the code spans its Given quotes include all of the other's, or are all among them.

  Of the two Givens, the one that quotes more stays.
- **What stays.** Every finding and its category.

**Measured.**
- **Development cases.** On the 180 development cases, two analyses change, and no measure. In
  lepture/authlib's `AsyncOAuth2Client.ensure_active_token` and rq/rq's `Queue.enqueue_many`, a
  changed comparison and the condition that is that comparison each wrote the same test. Each pair
  is now one obligation, covering both findings. No development case replaced a boundary by a
  membership. The analyses hold 453 obligations where they held 455, and 380 cards where they held
  381. Their 468 findings stay.
- **Field replay.** Of the fourteen judged field analyses, only claim-ledger's push edf8501
  changes. `_patterns` asks for the comparison that replaced its boundary, in one obligation where
  it had two. `_misplacement`'s condition is asked for once. The fourteen hold 126 obligations where
  they held 128. Their 121 findings and 106 cards stay.

## Output-affecting corrections (2026-11-30, a changed dict literal quoted by its keys)

In the Action's field test, two changed dict literals were quoted by a part of their text that did
not show what changed:
- meal-manager#68's tool `SCHEMA` gained the property `date`, and its obligation said that the
  module "now assigns `SCHEMA = {'description': "Retract the most recent cook of a dish. This is the
  undo for register_cooked_meal: use it whe…` (it differs from what it assigned only past the part
  shown)".
- claim-ledger's push 0c45914 gave `VERDICT_TABLE` three keys, and its obligation quoted the value
  cut where the two sides first differ: "now assigns `…passed', UNCLEAR): UNKNOWN, ('s` where it
  assigned `…passed', UNCLEAR): UNKNOWN, ('c`".

An assigned value is recorded as far as `MAX_ASSIGNED_VALUE_CHARS`, and a changed value as far as
`MAX_CHANGED_VALUE_CHARS`, so a quote of either need not reach what changed in it.

**The correction.**
- **What an assignment records** (`extract.dict_keys`, `SymbolSnapshot.keys`). For a dict literal,
  it records each key as the path of keys down to it through the dicts it holds, at most
  `MAX_DICT_KEY_DEPTH` deep, with a digest of the value it holds. It records none for any other
  value, for a dict that unpacks another into it, or for one with more than `MAX_DICT_KEYS`.
- **What a changed assignment's delta says** (`compare._rekeyed_values`). For each target whose one
  changed assignment on each side assigns such a dict, it records the keys the dict gained, lost,
  and holds another value for. A dict that came or went whole is named by its own key.
- **What the obligation quotes.** Where one assignment changed, and it was such a dict, it names
  the keys as code reads them (`_rekeyed_text`): "now assigns `SCHEMA` with
  `SCHEMA['properties']['date']` added; `SCHEMA['description']` and
  `SCHEMA['properties']['dish_name']['description']` changed".
- **What stays.** Every finding, category, and obligation count, and every other quote.

**Measured.**
- **Development cases.** On the 180 development cases, nothing changes, its brief included. Three
  of their obligations quote dict literals, and each names several assignments, or assignments to
  other targets.
- **Field replay.** Of the fourteen judged field analyses, three change, each in one Given:
  - claim-ledger's push 0c45914: `VERDICT_TABLE`'s three new keys;
  - meal-manager#68: the schema's `date`;
  - meal-manager#55: the schema's `restore_fridge`.

## Output-affecting corrections (2026-11-30, a state a function binds anew on each call)

In the Action's field test on claim-ledger's push 0c45914, `_judge` came to assign
`(state, note) = (EARLIER, EARLIER_NOTE)`: two locals it reads to pick the verdict it returns. The
assignment's targets name a state, and `SDW-RULE-STATE` made it a state transition. Its obligation
asked for "the allowed transition `_judge` now makes" from "a state that permits the transition",
and for "the state a repeated call leaves". Each call binds the two anew, so no later call finds
them. What they decide is what `_judge` returns.

**The correction.**
- **What an assignment records** (`extract.local_names`, `SymbolSnapshot.local`). It records the
  names it binds in a function's own scope. That leaves out a module's or a class's names, a name
  the function declares `global` or `nonlocal` (`extract.declared_names`), and an attribute or an
  item it sets.
- **What a changed assignment's delta says.** It records those names among what the changed
  assignments write (`local_names`), where both sides recorded them.
- **The rule** (`semantic_candidates._local_state_only`). `SDW-RULE-STATE` no longer applies when
  every name the changed assignments store that names a state is such a local. The assignment is
  then what its other rules make it: `_judge`'s feeds the value it returns, so `SDW-RULE-OUTPUT-FLOW`
  names it, and it joins `_judge`'s finding on that.
- **Where the rule still applies.**
  - **Names that outlive the call.** What a method keeps on its instance, a name declared `global`,
    and a module's or a class's name all stay states.
  - **States named another way.** A state named only by the variable whose attribute is set, as in
    `machine_state.phase`, or only by the symbol, as in a function `set_state`, stays one.
- **The evaluation corpus.** Its case "state assignment" changed a local `state` that `move`
  returned, the very assignment the field test found misread. It now changes a `state` that `move`
  declares `global`, and keeps its label and every output but the lines the function moved to.

**Measured.**
- **Development cases.** On the 180 development cases, nothing changes. None of their 22 state
  transitions rests on a local alone.
- **Field replay.** Of the fourteen judged field analyses, only claim-ledger's push 0c45914 changes.
  `_judge`'s state transition joins its output contract, so the fourteen hold 120 findings where they
  held 121, 125 obligations where they held 126, and 105 cards where they held 106.

## Output-affecting corrections (2026-12-02, a new constant its readers' findings cover)

In the Action's field test on claim-ledger's push c595bd1, `tools/daily_use.py` added
`EARLIER_SUFFIX = '; ' + join.EARLIER_NOTE`. Only the new `_taken` and `earlier` read it, and each
had a finding of its own, whose obligation said what to test. Beside them, the module's finding
asked to "clarify and characterize what `_taken` and `earlier` do with the changed
`EARLIER_SUFFIX`", a constant that did not exist before the change.

The 2026-11-19 entry left such a module the one obligation that names its readers: every name it
writes is one the change adds, read only by symbols with findings of their own. Linked to its
top-level call instead, it asked about code that runs only as the module is imported. The readers'
findings are a third place for it, and the one that says what the code does with the name.

**The correction** (`service._join_covered_names_to_reader`).
- **Which findings.** A finding on a module's top-level code whose one piece of evidence is its
  changed assignments, when every name they write is covered: the change adds it, and only symbols
  with findings of their own read it (`Context.covered`, now with `Context.covering`, the symbols
  that read them).
- **The join.** It joins the finding of the first symbol that reads one of its names, in its own
  file first, then in line order, as an exception class joins its raiser. Its evidence is appended
  to that finding, and its obligation goes with it, kept only for another finding it covers. The
  join runs once the obligations are written and before the other joins, while the findings keep
  the numbers the call graph's contexts name them by.
- **A value that lists cases keeps the finding** (`extract.lists_cases`, `SymbolSnapshot.listing`,
  delta metadata `listed_names`). Such a value is a tuple, list, set, or dict written out with an
  item, or `frozenset`, `tuple`, `list`, `set`, or `dict` called on one. Each item is a case its
  readers handle, and their findings do not list the items. In claim-ledger's push 22f0904, the
  module added `FLAGGED`, the set of patterns a count stands on, and `LABELS`, the tuple of labels
  a reading by hand may give. Its obligation names the readers of both. A first version of this
  correction joined it to `misplaced`, the first reader, which left only "Assert what the new
  `misplaced` returns".
- **What else stays.** A finding with a name the change did not add, or that a symbol without a
  finding reads, a module finding with other evidence, and a review question.

**Measured.**
- **Development cases.** On the 180 development cases, no benchmark measure changes, and they hold
  the same 468 findings and 380 cards, and 451 obligations where they held 453. In four cases, a
  new constant's assignment, which used to join the named finding on the same top-level code, joins
  its reader's finding instead:
  - rich's pull request 3845: `_id_generator = count(getrandbits(24))` joins `Style.__init__`;
  - urllib3's 5083: `_CONTENT_LENGTH_RE` and `_CHUNK_SIZE_RE` join `HTTPResponse._init_length`;
  - marshmallow's 2799: the `TypeVar` `_ProcessorT` joins `Field._normalize_processors`;
  - packaging's 1457: the sentinel `_UNSET` joins `Specifier.__replace__`.

  In the last two, the obligation that asked what the readers do with the constant goes. In rich's
  and urllib3's, it stays with the top-level call's finding, which it also covered. None of the
  four constants lists cases.
- **Field replay.** Of the sixteen judged field analyses, only push c595bd1 changes:
  `EARLIER_SUFFIX` joins `earlier`, and its obligation goes. The sixteen hold 130 findings where
  they held 131, 133 obligations where they held 134, and 114 cards where they held 115. Push
  22f0904's `FLAGGED` and `LABELS` keep their finding.

## Output-affecting corrections (2026-12-02, what a new command prints)

In the Action's field test on claim-ledger, five added callables printed what they did:
- **Two commands.** `misplaced` (push 22f0904) and `earlier` (push c595bd1) each printed a report
  and returned `0`, the exit status. Each obligation asked to assert what it returns: "it returns
  `0`".
- **Three helpers.** `_calibrate` (22f0904), `_by_configuration` (push 32ab858), and `_set_against`
  (c595bd1) returned nothing and only printed. Two obligations asked what the caller "returns,
  raises, or leaves". `_set_against` joined `earlier`'s obligation, which did not name it.

An added callable's obligation read its outcomes alone, what its own code returns and raises
(2026-11-14, an added callable's outcomes). A command's exit status tells no case from another, and
what it prints is what a test of it checks.

**The correction.**
- **What extraction records** (`extract.callable_exits`, `SymbolSnapshot.printed` and
  `printed_total`, an added callable's delta metadata `printed`). It records each call of the
  callable's own code that prints:
  - `print`, with what it prints, its arguments;
  - `sys.stdout.write` or `sys.stderr.write`, with what it writes.

  Each comes with the conditions on its path, as an exit does. At most `MAX_FUNCTION_PRINTS`, 12,
  are kept, and all are counted. A generator records none, and nested code is code of its own.
- **When its outcomes say little** (`evidence_scenarios.says_little`). It has none, as one that
  returns only `None` has, or it returns one constant: a number, `True`, `False`, `None`, or a
  string.
- **The obligation.** Such a callable that prints is asserted by what it prints. "Assert what the
  new `earlier` prints" lists each line it prints, with its conditions, and the constant it
  returns. It asks that what it prints be asserted line by line, not only what it returns.
  - **A private helper with callers** is exercised through them, and what it prints is asserted
    through the first.
  - **It keeps its own obligation** rather than joining its caller's (`weakly_anchored`).
  - **A list too long for the text** names fewer lines, then says how many conditions a long path
    has.
- **What stays.** A callable whose outcomes tell cases apart keeps the obligation that lists them,
  whether it prints or not. In push 6c00f52, claim-ledger's `main`, `ship`, and `verify` print and
  return different values.

**Measured.**
- **Development cases.** On the 180 development cases, nothing changes, since none of their added
  callables prints.
- **Field replay.** Of the sixteen judged field analyses, three change, through exactly those five
  findings. `misplaced` and `earlier` are asserted by what they print, and the three helpers list
  what they print. `_set_against` takes an obligation of its own, so the sixteen hold 134
  obligations where they held 133. Their 130 findings and 114 cards stay.

## Output-affecting corrections (2026-12-02, the input that tells a change apart)

In the Action's field test, the changes came with tests of their own, and those covered what most
obligations asked. What the tests missed, in the notes on the judged analyses, was often one input
that tells the changed code from a plausible slip:
- **A field whose truth decides a test.** In claim-ledger's push 32ab858, a turn of 0 seconds:
  `timed = [t for t in answered if t['seconds']]` reads `0` as missing.
- **A field whose absence or type decides a test.** In push edf8501, a commit of the same
  `turn_id` with no `turn_number`, which `not isinstance(e.record.get('turn_number'), int)` lets
  through.
- **The parts of a key.** In push c595bd1, two sessions with the same turn number, which
  `(row.get('session'), row.get('turn_number'))` tells apart.
- **The calendar clock read twice.** In meal-manager's pull request 68, a meal registered as
  midnight passes between two reads of `date.today()`.
- **The values a listing constant gained.** In pushes 22f0904 and 241128f, each label a new or
  longer `LABELS` tuple holds.

A survey of the shapes of code behind such notes found these five, and more that are left for
later: a filter of several conditions, the first of several items winning, an exact type test, a
numeric threshold in new code, ties in an order, and items grouped by a key.

**The correction.**
- **What extraction records** (`extract.input_hints`, `SymbolSnapshot.inputs`). For each callable,
  what its own code reads that calls for such an input, each with its line:
  - `falsy`: a record's field, `x['k']` or `x.get('k')`, whose truth decides a test of an `if`, a
    `while`, a conditional expression, or a comprehension;
  - `none` and `type`: one whose being `None`, or whose type through `isinstance`, does;
  - `key`: the fields of one record that a tuple keys something by. The tuple is a subscript's
    index, a set's element, a dict comprehension's key, what an `in` test looks for, a name used
    so, or what a function returns that the file keys something by (`extract.key_makers`);
  - `clock`: a read of the calendar's date or time, `date.today()` or `datetime.now()`.

  At most `MAX_INPUT_HINTS`, 12, are kept. Nested code is code of its own.
- **What a delta carries** (`ast_diff.analyze.changed_inputs`, delta metadata `inputs`). Each
  delta of a symbol carries the hints on lines of its own code the diff changed, each once. The
  clock counts once there are two reads, either of them changed.
- **A listing constant's new items** (`extract.listed_items`, `SymbolSnapshot.items`, delta
  metadata `gained_items`). For each variable a module's changed assignment gives a value that
  lists cases, the items no assignment of the old side gave it. A name of Python's own, such as
  `__all__` or `__slots__`, has none.
- **The obligation** (`evidence_scenarios._with_inputs`). The first scenario of a finding names
  the inputs in its input: "`latency` runs with input that reaches `_by_configuration`, including
  a case where `t['route']`, `t['seconds']`, or 1 more is `0` or empty".
  - A changed symbol's finding names only those its own evidence quotes. A raise the change moved
    says nothing of the clock a changed comparison reads.
  - An added symbol's finding names them all.
  - A module's obligation names each value a listing variable gained, or holds when it is new.
- **The merge.** Two findings that ask for one test still share its obligation when their inputs
  differ (`base_when`). The obligation keeps the input that names more.

**Measured.**
- **Development cases.** On the 180 development cases, no benchmark measure changes, and they hold
  the same 468 findings, 451 obligations, and 380 cards. Three obligations in two cases name an
  input:
  - limits's pull request 249: `result.get('expiresAt')` or `result['previousCount']` is `0` or
    empty, in both `get_sliding_window` methods;
  - humanize's 465: each separator table gained `'tr_TR'`.
- **Field replay.** Of the sixteen judged field analyses, seven change, through twelve obligations,
  and their 130 findings, 134 obligations, and 114 cards stay. Six of the twelve name the input a
  note asked for: the 0-second turn, the missing `turn_number`, the two sessions with one turn
  number, the midnight between two reads, and the labels of `LABELS` in both pushes. The other
  six name a route's model and prompt version, `what['route']` being `None`, a missing
  `claim_id`, and the keys `VERDICT_TABLE` gained.
- **The measure is in sample.** The shapes came from these notes. The field's next judgments are
  the test that is not.

## Output-affecting corrections (2026-11-13, a nested function's obligations)

`SDW-RULE-NESTED` gives a function whose own code reads the same, and whose body changed only as the
functions nested in it did, every category their findings name (the next entry). Its evidence,
"body changed", has no line of the function's own code to quote, so each such finding took its
category's general obligations, which name neither the function nor the nested one. On the
development cases, werkzeug#3329's `run_wsgi` took three for its dependency change and two for its
ordering change, and tenacity#696's and #679's `retry` three each for their retry change: 11 in all.

Such a finding now shares, in each category, the first obligation of the nested function's finding,
as a finding whose scenario says little already joins one that says more, and its candidate tests,
which reach the nested function through it, join that obligation's. Where their coverage status
differs, so that the shared obligation's would be false of one of them, or where either is a review
question, it keeps an obligation of its own, which names the nested functions: what changed in them
is asserted in what the function returns, raises, or leaves. A function whose own code also changed
in a way no rule names keeps the scenario that quotes it, as stamina#123's `retry` quotes the
comment its `def` line gained.

On the 150 development cases, obligations go from 374 to 363, in those three cases alone: each
function's findings join the obligation of `wrap`'s or `execute`'s. No finding changes, so neither
do the benchmark's measures, and the summary's overall confidence moves where a finding's number of
obligations did, since it weighs each finding by them. Schema 1.5 and the 18 corpus goldens are
unchanged.

## Output-affecting corrections (2026-11-13, a limit and a nested function)

The labeled benchmark's fifth round, designed from its 150 development cases alone, with the fifth
held-out split unread. With 0.21.0, 49 of their 199 behavior changes got no finding in an expected
category. Most of what remains forms no group a rule could name: assignments whose labels spread
over error handling, dependencies, side effects, and output; calls into the standard library labeled
otherwise; and pyjwt#1173's `force_bytes`, whose message now says something new in other words. The
user chose two narrow corrections.

- **A limit is no retry.** `limit` left the words that name a retry or timeout, as it had already
  left them for loops: apscheduler#1146 changed its MongoDB cursors' `.limit()` calls, labeled
  dependency interactions, and each was a retry change. A changed limit is read as whatever else its
  code says, a boundary when a comparison holds it.
- **A function changes as the functions nested in it do.** A function or method whose own code reads
  the same, and whose body changed only as its nested functions did, was one unknown change, "body
  changed". It now takes every category its nested functions' findings name, under the new
  `SDW-RULE-NESTED`, as `benchmark/README.md` labels a function with its whole body: black#5643's
  `_handle_regular_fmt_block` changed through its nested `stringify_standalone_comment`, an output
  contract change, and stamina#123's `retry` through the wrapper it builds. A class or a module
  never takes them, and a nested finding that is unknown or a refactor names nothing to take.

| Measure, 150 development cases | 0.21.0 | With the correction |
| --- | --- | --- |
| Findings on Python | 453 | 456 |
| Precision, findings in an expected category | 188 of 403 (46.7%) | 193 of 406 (47.5%) |
| Precision, findings naming a behavior category | 188 of 304 (61.8%) | 193 of 312 (61.9%) |
| Recall, behavior changes given a finding | 198 of 199 | 198 of 199 |
| Recall, behavior changes given one in an expected category | 150 of 199 (75.4%) | 154 of 199 (77.4%) |
| Unchanged symbols given a finding | 33 of 148 (22.3%) | 33 of 148 (22.3%) |
| Unchanged symbols given one naming a behavior category | 26 of 148 (17.6%) | 26 of 148 (17.6%) |

No behavior change lost its finding or its category, and 4 more are in an expected one: the two
cursors, black's function, and stamina's `retry`. No unchanged symbol gained a finding. The cost is
the nested rule's: werkzeug#3329's `run_wsgi` takes its nested `execute`'s dependency and ordering
changes, and tenacity#696's and #679's `retry` their `wrap`'s retry change, none of them expected,
where each was one unknown finding. A nested function's change has no evidence of its own to quote
in the function around it, so those findings take their categories' general obligations:
obligations on the development cases go from 367 to 374, where one review obligation was. The 18
corpus goldens are unchanged.

**Measured once on the held-out split, against a criterion fixed before.** This entry and the
correction were committed before the fifth held-out split was measured with it, and only its summary
is read, as for its baseline. The correction holds on it if, against the reviewed labels, every
behavior change that has a finding keeps one (44 of 44), no fewer than 36 of 44 have one in an
expected category, precision in an expected category stays at or above 51.2% (44 of 86), and no
unchanged symbol gains a finding (2 of 43). It improves on it if more behavior changes, or a greater
share of findings, are in an expected category. Unchanged symbols given a finding that names a
behavior category, 2 of 43 at the baseline, are reported apart, and are no part of the criterion.

**It held, and improved slightly.** Measured once on 2026-11-13, after commit 56be036 had fixed the
correction and the criterion, reading the summary alone and deleting the analyses unread. The 0.21.0
column is the baseline of the same day, whose analyzer `main` still ran.

| Measure, 30 held-out cases | 0.21.0 | With the correction |
| --- | --- | --- |
| Findings on Python | 91 | 91 |
| Precision, findings in an expected category | 44 of 86 (51.2%) | 45 of 86 (52.3%) |
| Precision, findings naming a behavior category | 44 of 68 (64.7%) | 45 of 69 (65.2%) |
| Recall, behavior changes given a finding | 44 of 44 | 44 of 44 |
| Recall, behavior changes given one in an expected category | 36 of 44 (81.8%) | 37 of 44 (84.1%) |
| Unchanged symbols given a finding | 2 of 43 | 2 of 43 |
| Unchanged symbols given one naming a behavior category | 2 of 43 | 2 of 43 |

Held out, 37 of the 44 behavior changes get a finding in an expected category where 36 did, and 45
of the 86 scored findings are in one where 44 were, while every behavior change keeps its finding
and no unchanged symbol gains one: neither rule takes a symbol's last finding away, and neither
total moved. Scored against each annotator's labels as given, precision in an expected category
rises from 46.5% to 47.7% with gpt-6.1-terra's and from 48.8% to 50.0% with Claude Opus 5.5's. The
held-out findings by category and by case, and their disagreements, stay unread; the split has
measured this correction, so the next one waits for a new held-out sample.

## Output-affecting corrections (2026-11-12, what an assignment writes and what a removal takes)

The labeled benchmark's fourth round, designed from its 120 development cases alone, with the fourth
held-out split unread. With 0.20.1, 55 of their 157 behavior changes got no finding in an expected
category, and 97 of the 322 scored findings were unknown changes. Five removed symbols labeled
output contract changes were unknown ones. Six tenacity changes to how long a retry sleeps were
state transitions, the only six state findings and none of them right, while 34 behavior changes
labeled state transitions got none. The attributes a class body sets, and those a method keeps on
its instance, were unknown changes. The user chose five corrections.

- **What a removed symbol's callers lose is an output contract change.** A symbol removed without a
  near-equal one on the other side is an `output_contract_change` under the new
  `SDW-RULE-SYMBOL-REMOVED`, as a removed API operation already was: code that still calls or
  imports it fails instead of getting what it returned. flask#5899's `App.should_ignore_error`,
  werkzeug#3322's three `_FileWrapper` methods, and redis-py#4580's `Pipeline._pack_commands` were
  unknown changes, each labeled an output contract change. A removal that may be a rename stays
  unknown, and so does an added symbol, which has no callers yet. The obligation is written from the
  removal, as before.
- **The names an assignment writes say when it is a retry's.** Each assignment now records the last
  name each of its targets writes: the attribute it sets, `upcoming_sleep` for
  `retry_state.upcoming_sleep = 0.0`, or the name it binds. A changed assignment that writes a name
  meaning a retry, an attempt, a timeout, a sleep, a backoff, or a deadline is a
  `retry_timeout_change` under the new `SDW-RULE-RETRY-ASSIGNMENT`, before the state rule reads
  `state` in the variable written into, as it did in tenacity's `retry_state`. A limit is no retry
  here, as for loops. The state rule is unchanged: a target or a symbol named for state still makes
  a state transition.
- **A class's own assignments are its attributes.** A changed assignment in a class body that no
  rule above names is an `output_contract_change` under the new `SDW-RULE-CLASS-ATTRIBUTE`: the
  class and its instances give the attribute to whoever reads it. black#5643's new `Preview` member,
  flask#5899's `App.should_ignore_error = None`, werkzeug#3327's `Response.location`, and
  anyio#1443's new `_waiters` fields were unknown changes, each labeled an output contract change.
- **What a method keeps on its instance is its state.** A changed assignment of a method that sets
  an attribute or an item of `self` or `cls`, however deep, and that no rule names, is a
  `state_transition_change` under the new `SDW-RULE-INSTANCE-STATE`: later calls, and the object's
  other methods, read it. anyio#1443's `close` now also empties `self._waiters`. The rule comes
  after `SDW-RULE-OUTPUT-FLOW`, so what a method sets and then returns stays its output, and a
  function that is not a method is never read by it.
- **An assignment's whole value is compared.** A value is still shown cut at 250 characters, but one
  cut there ends with `…#` and twelve hexadecimal digits of a digest of all of it
  (`extract.unparse_whole`), so two values that differ past the cut no longer read the same.
  httpx#3699's `__all__` gained `FunctionAuth` 355 characters in, and its module's change was one no
  rule could name; it is now an export, under `SDW-RULE-EXPORTS`. The digest is taken of the
  redacted text, so it tells no credential apart, as the text shown tells none apart.

A symbol has one finding per category, so an assignment that sets what its method keeps leaves its
symbol's unknown finding for a state finding of its own: on the development cases, findings on
Python go from 357 to 365. Obligations go from 282 to 286. Of the 14 new ones, 13 are a state
finding's; of the 10 gone, 6 are those the tenacity retries had as state transitions, which as
retries are weakly anchored, and 4 are replaced on the same symbols. The 18 corpus goldens are
unchanged, since no corpus case holds such a change.

| Measure, 120 development cases | 0.20.1 | With the correction |
| --- | --- | --- |
| Findings on Python | 357 | 365 |
| Precision, findings in an expected category | 124 of 322 (38.5%) | 152 of 330 (46.1%) |
| Precision, findings naming a behavior category | 124 of 225 (55.1%) | 152 of 251 (60.6%) |
| Recall, behavior changes given a finding | 157 of 157 | 157 of 157 |
| Recall, behavior changes given one in an expected category | 102 of 157 (65.0%) | 124 of 157 (79.0%) |
| Unchanged symbols given a finding | 28 of 110 (25.5%) | 28 of 110 (25.5%) |
| Unchanged symbols given one naming a behavior category | 19 of 110 (17.3%) | 23 of 110 (20.9%) |

No behavior change lost its finding or its category, and 22 more are in an expected one: 5 removed
symbols, 6 retries, 5 classes, 5 methods' state, and httpx's exports. No unchanged symbol gained a
finding, but four whose finding was unknown now name a category, which is the rules' cost: a
`TypedDict` whose keys only a type checker reads and the `__slots__` of packaging#1372's
`Specifier`, both class attributes, and that `Specifier`'s `__init__` and `__setstate__`, which
start and reset a cache on the instance. The retries are one pattern of one project, `_run_wait` in
three pull requests and two classes each.

**Measured once on the held-out split, against a criterion fixed before.** This entry and the
correction were committed before the fourth held-out split was measured with it, and only its
summary is read, as for its baseline. The correction holds on it if, against the reviewed labels,
every behavior change that has a finding keeps one (41 of 42), no fewer than 22 of 42 have one in an
expected category, precision in an expected category stays at or above 43.2% (32 of 74), and no
unchanged symbol gains a finding (5 of 38). It improves on it if more behavior changes, or a greater
share of findings, are in an expected category. Unchanged symbols given a finding that names a
behavior category, 2 of 38 at the baseline, are reported apart, and are no part of the criterion.

**It held, and improved.** Measured once on 2026-11-12, after commit 5a5300f had fixed the
correction and the criterion, reading the summary alone and deleting the analyses unread. The 0.20.1
column is the baseline of 2026-11-11, whose analyzer `main` still ran: only documentation had
changed since.

| Measure, 30 held-out cases | 0.20.1 | With the correction |
| --- | --- | --- |
| Findings on Python | 89 | 88 |
| Precision, findings in an expected category | 32 of 74 (43.2%) | 36 of 73 (49.3%) |
| Precision, findings naming a behavior category | 32 of 49 (65.3%) | 36 of 53 (67.9%) |
| Recall, behavior changes given a finding | 41 of 42 | 41 of 42 |
| Recall, behavior changes given one in an expected category | 22 of 42 (52.4%) | 26 of 42 (61.9%) |
| Unchanged symbols given a finding | 5 of 38 | 5 of 38 |
| Unchanged symbols given one naming a behavior category | 2 of 38 | 3 of 38 |

Held out, 26 of the 42 behavior changes get a finding in an expected category where 22 did, and 36
of 73 scored findings are in one where 32 of 74 were, while every behavior change that had a finding
keeps one and no unchanged symbol gains one: none of the five rules takes a symbol's last finding
away, and neither total moved. One more unchanged symbol's finding now names a category, the cost
the development cases showed. Scored against each annotator's labels as given, precision in an
expected category rises from 44.6% to 50.7% with gpt-6.1-terra's and from 41.9% to 47.9% with Claude
Opus 5.5's. The held-out findings by category and by case, and their disagreements, stay unread; the
split has measured this correction, so the next one waits for a new held-out sample.

## Output-affecting corrections (2026-11-10, what a change feeds)

The labeled benchmark's third round, designed from its 90 development cases alone, with the third
held-out split unread. On those cases 134 of the 262 scored findings were unknown changes, a
category no label expects, and 46 of the 74 behavior changes without a finding in an expected
category were output contract changes, most of them reported as unknown changes of an assignment, a
condition, or a comparison that decided what the function returned. The user chose three
corrections.

- **A change that feeds what its function returns changes that value.** `extract.output_lines` finds
  the lines of a function whose code feeds the value it returns or yields: a `return` or a `yield`
  itself; a statement that writes a name or an attribute one of them reads, and so on back through
  the function (`a = x`, `b = a * 2`, `return b`); a call of a method on such a name
  (`output.append(segment)`); and the test of an `if` or a `while`, or the header of a `for` or a
  `with`, whose blocks do any of that. Nested functions, classes, and lambdas are code of their own.
  A changed condition, comparison, assignment, loop, context, or call that the rules leave unknown,
  with a changed value on such a line on either side, is an `output_contract_change` under the new
  `SDW-RULE-OUTPUT-FLOW`. A change a rule names keeps its category: a boundary, a retry, a state, a
  dependency. attrs#1593's `annot = getattr(annot, '__forward_arg__', annot)` decided what
  `_is_class_var` returned, and is now reported so.
- **The names a module exports are its output contract.** A module's changed assignment to
  `__all__`, `+=` included, is an `output_contract_change` under the new `SDW-RULE-EXPORTS`: a star
  import of it gives other names, as httpx#3699's `FunctionAuth` and attrs#1571's new validator
  made it do.
- **Constants a module only adds, or private ones it removes, are a refactor.** A module whose own
  code differs only in names bound once at its top level to a constant, added, or removed when
  private, is a refactor under the new `SDW-RULE-REFACTOR-CONSTANTS`: the code that reads them is a
  symbol of its own, and its findings say what changed. A constant is a literal or a tuple of
  constants, a bare name it aliases, a type expression or a compiled pattern of a literal whose
  other parts run nothing, a frozenset of constants, or a type variable whose arguments run nothing
  (see `runs_nothing`). A list, a dict, a set, any other call, and an attribute, an item, or an
  operator of anything but the standard typing vocabulary are not, since each may run code as the
  module loads or hold state: rich#3845's `_id_generator = count()` stays a change. So do a value
  that changed, a public name removed, a name added that the old file mentioned or that names a
  builtin, a private name removed that the new file still mentions, and every module that
  star-imports another. starlette#3725's `PARAM_FORMAT_REGEX`, marshmallow#2937's
  `_UNICODE_LETTERS`, and werkzeug#3338's removed `_mime_split_re` were findings on modules labeled
  unchanged. marshmallow#2799's `types` and `fields` modules stay changes: their new alias and type
  variable read the package's own names, which no typing vocabulary resolves.

A symbol has one finding per category, so a condition that feeds the return now joins the return's
finding. That finding keeps what was the condition's obligation as a second scenario, 10 lower in
relevance, so the obligations stay those of before: on the development cases they go from 223 to
222, the constants' modules losing 6 and a removed condition beside its return 1, and values that
feed a return gaining 6. The 18 corpus goldens are unchanged, since no corpus case holds such a
change.

| Measure, 90 development cases | 0.19.4 | With the correction |
| --- | --- | --- |
| Findings on Python | 291 | 277 |
| Precision, findings in an expected category | 48 of 262 (18.3%) | 77 of 248 (31.0%) |
| Precision, findings naming a behavior category | 48 of 128 (37.5%) | 77 of 168 (45.8%) |
| Recall, behavior changes given a finding | 120 of 120 | 120 of 120 |
| Recall, behavior changes given one in an expected category | 46 of 120 (38.3%) | 70 of 120 (58.3%) |
| Unchanged symbols given a finding | 31 of 100 (31.0%) | 28 of 100 (28.0%) |
| Unchanged symbols given one naming a behavior category | 17 of 100 (17.0%) | 19 of 100 (19.0%) |

No behavior change lost its finding or its category, and 24 more are in an expected one. No
unchanged symbol gained a finding, and three lost theirs, the three modules above. Four unchanged
symbols whose finding was unknown now name an output contract change: rewrites that return what they
returned, click#3776's `get_pager_file`, werkzeug#3322's `_FileWrapper.__next__`, and
packaging#1460's `VersionRange.difference` and #1471's `VersionRange.is_disjoint`. That is the
rule's cost: what a function returns is read from its code, which cannot tell a rewrite that keeps
the value from one that does not.

**Measured once on the held-out split, against a criterion fixed before.** This entry and the
correction were committed before the third held-out split was measured with it, and only its summary
is read, as for its baseline. The correction holds on it if, against the reviewed labels, every
behavior change keeps a finding (37 of 37), no fewer than 30 of 37 keep one in an expected category,
precision in an expected category stays at or above 51.4% (37 of 72), and no unchanged symbol gains
a finding (0 of 10). It improves on it if more behavior changes, or a greater share of findings, are
in an expected category.

**It held, and improved.** Measured once on 2026-11-10, after commit 20e6b53 had fixed the
correction and the criterion, with 0.19.4 as it stands and with the correction, reading the summary
alone and deleting the analyses unread. 0.19.4 gives the 0.19.0 baseline exactly.

| Measure, 30 held-out cases | 0.19.4 | With the correction |
| --- | --- | --- |
| Findings on Python | 78 | 80 |
| Precision, findings in an expected category | 37 of 72 (51.4%) | 47 of 74 (63.5%) |
| Precision, findings naming a behavior category | 37 of 45 (82.2%) | 47 of 57 (82.5%) |
| Recall, behavior changes given a finding | 37 of 37 | 37 of 37 |
| Recall, behavior changes given one in an expected category | 30 of 37 (81.1%) | 32 of 37 (86.5%) |
| Unchanged symbols given a finding | 0 of 10 | 0 of 10 |

Ten more findings are in an expected category and two more behavior changes get one, while every
behavior change keeps a finding and no unchanged symbol gains one. The held-out findings by category
and by case, and their disagreements, stay unread; the split has measured this correction, so the
next one waits for a new held-out sample.

## Output-affecting corrections (2026-11-04, typing and versions)

The labeled benchmark's second round, designed from its 60 development cases alone: the first
sample's two splits, both read before. Among their 38 findings on 28 unchanged symbols, the user
chose three kinds to correct, each one the benchmark's labeling rules already call no behavior
change, a type annotation or a version string, and kept one apart: a changed return annotation
stays an `output_contract_change`, as the 2026-10-31 correction decided and the corpus's reviewed
`return annotation signature` case expects, since a declared result is a contract its consumers
see.

- **Parameter annotations.** A callable whose parameters' annotations alone changed is a refactor,
  under the new `SDW-RULE-REFACTOR-ANNOTATIONS`, when callers pass the same arguments, its body is
  the same once its docstring is set aside, its type parameters, return annotation, and type
  comment are the same, nothing reads its annotations, and each annotation that changed runs
  nothing. Nothing reads them when every decorator is a builtin kind of method,
  `abc.abstractmethod`, `functools.cached_property`, or typing's `overload`, `override`, or
  `final`, and a method's class is plain, below. An annotation runs nothing when
  `from __future__ import annotations` defers it, or when it is built only from constants,
  builtin types, and names the file imports from a standard module of typing vocabulary,
  subscripting only what takes a subscript; one that did not change runs as it ran. rich#3941
  widened `path: str` to `Union[str, PathLike[str]]` on its three `save_*` methods, and
  marshmallow#2935 and click#3781 widened one annotation each.
- **Annotations and type variables.** A module's or a plain class's own statements are compared
  with each annotated assignment that runs nothing read as the plain assignment it holds, one of
  a bare name without a value as nothing, and a module's type variables that only annotations
  read left out: the same statements are a refactor under the new `SDW-RULE-REFACTOR-TYPING`. A
  class is plain when it is undecorated, takes no keyword such as `metaclass=`, is bound once, and
  derives only from `object`, typing's `Generic`, or plain classes of its file that define no
  `__init_subclass__`: a decorator, a metaclass, a base from elsewhere, or such a hook can turn
  annotations into fields or read them. A type variable is a `TypeVar`, `ParamSpec`, or
  `TypeVarTuple` from typing, named as it is bound, whose arguments run nothing, and that the file
  binds nowhere else and reads only in annotations; one may be added or redefined, never
  dropped, since another module may import it. starlette#3768 annotated `media_type`,
  requests#7498 declared `hooks`, requests#7441 widened `headers`, and werkzeug#3329 defined a
  `TypeVar`. marshmallow#2799's `TypeVar` stays a change, its bound reading the package's own
  `types` module, and so do its `TypedDict` keys and its type aliases written without
  `TypeAlias`, which code may read when it runs.
- **Version strings.** A module whose own code differs only in the string literal it assigns
  `__version__` is a refactor, under the new `SDW-RULE-REFACTOR-VERSION`, as the releases of
  httpx#3445 and starlette#3728 are.

All three have a materiality of 0 and, like every refactor, are hidden unless
`rules.emit_low_risk_refactors` is set. `docs/security.md` records their safeguards, with
adversarial regressions in `tests/security/test_hidden_changes.py`.

| Measure | Development, before | Development, after | Held-out, before | Held-out, after |
| --- | --- | --- | --- | --- |
| Findings on Python | 184 | 172 | 123 | 119 |
| Precision, findings in an expected category | 32 of 171 | 32 of 159 | 16 of 107 | 16 of 103 |
| Precision, findings naming a behavior category | 32 of 84 | 32 of 78 | 16 of 50 | 16 of 50 |
| Unchanged symbols given a finding | 28 of 71 | 17 of 71 | 18 of 29 | 14 of 29 |
| Unchanged symbols given one naming a behavior category | 16 of 71 | 10 of 71 | 7 of 29 | 7 of 29 |

Every behavior change of both splits still has a finding, and the same ones are in an expected
category. In development 11 unchanged symbols lost their finding: the five parameter annotations,
four class or module annotations and type variables, and the two versions. On the held-out split,
the second sample of 30 pull requests, labeled and reviewed before this round, 4 did:
encode/django-rest-framework's two releases, and the two classes whose annotations tenacity#680
marked `ClassVar`. The held-out split was measured once after the correction, and its
disagreements were then read, so the next correction needs a new held-out sample. None of the 20
pull requests of `docs/real-pr-validation.md` changes, and the 18 corpus goldens are unchanged.

## Output-affecting corrections (2026-11-02, benchmark categories)

The labeled benchmark's first measurement found 18 of its 34 unchanged symbols given a finding,
and three kinds of finding among its development cases' disagreements: a module whose imports or
`if TYPE_CHECKING:` block alone changed, read as an unknown change; a changed call into the
package's own code, read as a dependency interaction; and a reworded error message, read as an
error-handling change. At the user's choice, all three are corrected, and at the user's choice the
corrections were measured on a new sample as well: 30 pull requests from five other repositories,
labeled blind as the benchmark's `held_out` split before the analyzer changed. The corrections were
designed from the 30 `development` cases alone.

- **What only a type checker reads.** A module's and a class's own statements are compared as
  they run: an `if TYPE_CHECKING:` block is set aside, and its `else` kept, as is the body of an
  `if not TYPE_CHECKING:`. requests#7441 dropped an import from such a block, which nothing runs.
  Only typing's constant counts: `TYPE_CHECKING` imported from `typing` or `typing_extensions`,
  star-imported from one, or assigned `False`, and `t.TYPE_CHECKING` where `t` imports one of those
  modules. A file that rebinds either, sets an attribute of that name, names it in a string, as
  `globals()` or `setattr` would, or star-imports another module keeps its blocks, since any of
  those could make one run: a hostile change must not pass for one a type checker alone reads.
- **Imports in step with the code using them.** A module whose other statements are the same is a
  refactor, under the new `SDW-RULE-REFACTOR-IMPORTS`, when each name it newly imports is read
  somewhere in the file, and, where the old file read that name too, as a builtin, a global, or an
  import, it was imported there from the same place; when each name it stops importing is mentioned
  nowhere in the new file, and a package's `__init__.py` keeps each public one, which importers of
  the package may read; and when no name is imported from somewhere else, as `json` from `orjson`,
  or `import xml.etree.ElementTree` for `import xml`. click#3781 imports `os` for the `os.PathLike`
  that `edit`'s annotations now name, and requests#7505 moves `from . import _types as _t` out of
  its type-checking block to call `_t.has_read`. A name read only as another function's local variable is not read, as black's
  `last_leaf` was a local before black#5647 imported the function. An import nothing reads may run
  anything when its module loads, and stays a change, as do a `__future__` import and a star import.
- **Calls into the package's own code.** A changed call is internal, and so an unknown change
  rather than a dependency interaction, when it reaches what an import of the symbol's own package
  binds as well as when it reaches its module's own code: a relative import, or one naming the
  top-level package the file sits in, read from its path without a leading `src` or `lib`. black's
  `is_yield(node)`, imported from `black.nodes` into `src/black/linegen.py`, and requests'
  `_t.has_read(data)` are their packages' own logic. A name some import in the file binds to
  another package, as a `try` that falls back to one does, is not.
- **Reworded messages.** A body that differs from the old one only in the prose of the messages it
  raises is a refactor, under the new `SDW-RULE-REFACTOR-MESSAGE`: httpx#3519 fixed "an sync" to "a
  sync" in four messages. Prose is a string literal with whitespace, as the category probes read
  it, that a constructor named as an exception class receives as text: alone, in an f-string,
  joined by `+`, or as the format of `%` or `.format()`. A literal without whitespace is a key or a
  code, `KeyError("user_id")`; a message that now interpolates a value says something new, as
  httpx#3571's names its URL's scheme; and a literal another call receives, `eval(...)` or
  `os.system(...)`, is code. A body that changes anywhere else keeps every change, the raise among
  them.

Both new refactors have a materiality of 0 and, like every refactor, are hidden unless
`rules.emit_low_risk_refactors` is set. The internal-call rule's summary now reads "the project's
own code" rather than "the module's own code".

| Measure | Development, before | Development, after | Held-out, before | Held-out, after |
| --- | --- | --- | --- | --- |
| Findings on Python | 80 | 64 | 131 | 120 |
| Precision, findings in an expected category | 10 of 73 | 10 of 57 | 16 of 125 | 16 of 114 |
| Precision, findings naming a behavior category | 10 of 32 | 10 of 23 | 16 of 61 | 16 of 61 |
| Unchanged symbols given a finding | 18 of 34 | 7 of 34 | 34 of 39 | 23 of 39 |
| Unchanged symbols given one naming a behavior category | 6 of 34 | 1 of 34 | 17 of 39 | 17 of 39 |

Every behavior change of both splits still has a finding, and the same ones are in an expected
category. On the held-out split the first correction alone applied: 11 unchanged modules lost
their finding, and no finding there was a reworded message or a dependency interaction calling only
its package's own code, so the categories it names did not change. The held-out split was measured
once after the corrections. Two changes came after it and moved none of its results: the read
check above, for black#5647, which first counted any mention of a name in the old file, and the
safeguards for `TYPE_CHECKING` and for literals that are code, which `docs/security.md` records with
their adversarial regressions in `tests/security/test_hidden_changes.py`. Its disagreements were
listed before and after the corrections, though none of them shaped one, so the next correction
needs a new held-out sample. Of the 20 pull requests of `docs/real-pr-validation.md`, one loses a
finding: click#3866's `core.py`, whose only module-level change imports `FrameType` for the code
using it. The 18 corpus goldens are unchanged.

## Tests a change can affect (2026-11-02)

The roadmap's v1.0 asks for integration with regression selection downstream. The analysis named
candidate tests already, but those are ranked by what an obligation is about, five at most, and a
test outside them may still fail: they cannot say which tests a pipeline may skip. Each analysis now
names the test files its change can affect, as `test_selection`, and the `select` subcommand prints
them for a test runner. Six choices are deliberate:

- **A subset, or the whole suite.** At the user's choice, the selection promises a subset only when
  it can follow every changed file to the tests that load it, and otherwise says the whole suite has
  to run, and why, rather than ordering tests or joining the candidate tests. A test it leaves out
  must be one the change cannot reach, not one that seemed less relevant.
- **Test files, by what they load.** At the user's choice, the unit is the test file: an import, a
  fixture, and a `conftest.py` run for the whole file, and a file is what a static reading can
  justify. A test file is affected by a changed file it imports, directly or through the
  repository's other modules, with the packages an import runs above a module, the `conftest.py`
  files above it, and the plugins those name; by its own change; and, when it loads modules by a
  name it does not write out, from a file path, or by starting another Python, by any change to
  Python. A coverage run's contexts are not read for it: a test that ran a module in its own process
  imported it, which the imports already follow, or loaded it in a way that selects the test file
  for any change.
- **What is not Python runs the whole suite.** At the user's choice: a test may read any file as
  data — this repository's `test_hermes_discovery.py` reads `README.md` — so a changed file that is
  not Python runs the whole suite, unless the new `selection.ignore` says no test reads it. So does
  a changed file never read by policy, which is never named, and a changed `setup.py` or another
  file setting up how the repository builds or starts Python.
- **In the analysis and on its own.** At the user's choice, schema 1.5 adds `test_selection` to the
  analysis, so the CLI, both tools, and the Action carry it, and the brief gains "Tests to run".
  `select` runs that stage alone, without analyzing what the change does, prints a test file per
  line, and exits 4 when the whole suite has to run, as any failure does. The Action outputs
  `run-all-tests` and `selected-tests`.
- **Only the suite's tests.** A test file is one named as pytest and unittest collect them by
  default, `test_*.py`, `*_test.py`, `test.py`, or `tests.py`, that defines a test, outside the
  directories pytest's default `norecursedirs` skips. distiller keeps the tests of its Claude Code
  hooks in `.claude/hooks/tests/`, which pytest never collects: selected by name, they would have
  run outside the suite. `paths.include` and `paths.exclude` scope the findings alone: a changed
  test outside the analyzed code is still a test to run.
- **Paths a shell can take as they are.** A selected path goes into `pytest $tests`, from a pull
  request anyone may open: a test file whose path holds anything but letters, digits, and `_./-`,
  or starts with `-`, makes the whole suite run rather than being quoted.

The selection's bounds, 2,000 Python files, 32 MiB, and ten seconds, are its own, and reaching one
runs the whole suite. Every golden changes in `schema_version`, now 1.5, and gains `test_selection`:
none of the corpus's repositories has a test, so 17 cases select no test file, and the `no changed
Python source` case, whose README changed, runs the whole suite.

On this repository a change to `scripts/pr_comment.py` alone selects 4 of the 78 test files, its own
test and the three that start another Python, and one to any module of the package selects all 78,
since `tests/conftest.py` imports the package, whose `__init__.py` imports nearly all of it. Over
the last 40 commits of three field repositories, with Markdown files and `docs/` ignored,
distiller's 17 test files gave 23 subsets of 2 to 6, 15 commits that select none, and 2 whole
suites; adaptive-policy-compilation's 90 gave 6 subsets of 34 to 79, 19 that select none, and 15
whole suites, 14 of them for a changed JSON file of experiment results; meal-manager gave 12
subsets, 11 that select none, and 17 whole suites, for its YAML workflows and configuration. Without
`selection.ignore`, all but six of those 120 commits ran the whole suite, since each changed some
file that is not Python. The longest selection took 1.7 seconds.

## The selection measured against mutants (2026-11-07)

The selection promises that a test it leaves out is one the change cannot reach, and nothing but
its own reasoning checked that. `scripts/mutate_select.py` puts the promise to faults. A mutant
changes one token of a repository's product code, `<` to `<=`, `and` to `or`, `True` to `False`,
or a whole number to the next, in a throwaway commit of a scratch clone. `select` names the test
files for that commit, and the test files that ran the mutated line at the base run against it. A
test that fails caught the mutant; one in a file `select` left out is a miss, and a mutant that only
such tests caught escaped, since running the selection alone would have passed it. Seven choices are
deliberate:

- **A test file's process is its context.** Each test file runs once a base under coverage, in a
  process of its own whose context is the file's path, and coverage's `patch = subprocess`, new in
  7.10, gives the Python processes it starts the same context. What a module runs as a test file
  imports it, and a package a test starts with `python -m`, then count as what the file ran, and a
  mutant runs only the files that ran its line, since no other can change its result. Per-test
  contexts, with pytest-cov, were tried first: they leave out what a module runs at import, which
  collection runs before any test, and coverage writes its data as each test ends, through
  `sqlite3.connect`, which a test of this repository replaces for its own purpose, so every later
  test errored.
- **What coverage cannot see is not measured.** A test that reads the code as text, or starts
  Python without passing its environment on, may catch a mutant on a line it never ran, and a mutant
  on a line no test file ran runs no test. Running the whole suite for every mutant would see them,
  at the cost of the suite each time.
- **A miss is confirmed without its mutant.** A test that caught a mutant in a file `select` left
  out runs again on the base, and one that fails there too is recorded as flaky, not as a miss.
- **Runs continue one sequence.** The seed and the base fix the order of the mutants, and a run
  skips those its JSONL file already holds for its base, so nightly runs on an unchanged base
  measure new mutants instead of the same ones again.
- **A mutant may loop.** Its tests may take five times what they took at the base, and a minute at
  least, before they count as timed out, and on POSIX a timeout kills every process they started,
  not the test runner alone, which would leave a looping process a test started running.
- **No bytecode cache.** A cache is valid while its source keeps its size and the second it was
  written in, which a mutant as long as the code it replaces, `5` for `6` or `-` for `+`, written
  within that second, does: the code then ran in the mutant's place, and the base in the mutant's
  when a miss was confirmed. CI's runners, which write caches, found it on the first push, where a
  shell that sets `PYTHONDONTWRITEBYTECODE` never could. The tests run with that variable, and with
  `PYTHONPYCACHEPREFIX` naming an empty directory, so that no cache in the tree is read either.
- **Outside the package, without credentials.** The script runs the analyzed repository's tests,
  which the package never does, with the interpreter `--python` names, and leaves out of their
  environment every variable whose name holds `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, `CREDENTIAL`, or
  `AUTH`. The tests must not need the network. Its `script` runner runs a suite of plain scripts, as
  meal-manager's, each file one test.

On 2026-11-07, 41 mutants of four repositories gave no miss. distiller's 12, at 3012a73, were all
caught; `select` chose 6 to 15 of its 17 test files for them, 62% on average, where 1 to 8 had run
the mutated line. Of claim-ledger's 15, at ba57b6e, 10 were caught, one looped until it timed out,
and no test caught 4; `select` chose 13 to 20 of its 21 test files, 80% on average. This
repository's 6 and meal-manager's 8 could show no miss: `select` chose all 92 test files here for
every mutant, since `tests/conftest.py` imports the package, whose `__init__.py` imports nearly all
of it, and both of meal-manager's 2. A miss can show only where the selection leaves a test out.
The coverage run of each base took 22 seconds on distiller, 16 on claim-ledger, and 117 here.

## The selection measured against real red runs (2026-11-08)

The mutants measure the selection against faults made on purpose. The testing plan also wanted
real failures: `select` run in shadow beside the full suite, in the CI of the repositories the
project is tried on, recording any failure the selection would have left out. Those runs are never
red. All 59 runs of claim-ledger's `ci.yml` since 2026-10-25 passed, all 90 of meal-manager's
`tests.yml` since 2026-07-26, and the last 200 of adaptive-policy-compilation: each runs its whole
suite in a pre-commit hook, so no failing commit reaches CI. distiller found the same for its own
selector's shadow on 2026-11-03, a miss rate of 0 out of 0. Public projects' pull requests are red
often, so `scripts/shadow_select.py` replays theirs. Seven choices are deliberate:

- **The change the run tested.** A pull request's run tests its head merged into the base branch
  as the branch stood then, and names the head alone. The script compares the head with its merge
  base with the base branch's last first-parent commit before the run began. The branch as it is
  now may hold the pull request merged, which would leave no change.
- **Failures from the logs, kept when they name a file of the head.** It reads every failed job's
  log for pytest's short summary, its progress lines, its `-v` and pytest-xdist lines, and
  unittest's `FAIL:` and `ERROR:` lines. httpx's `-r` lists only skipped tests, so its failures show
  in the progress alone. A name counts only when it names a file of the head, itself or the one
  file it is the tail of. A test that runs pytest on files of its own, as anyio's plugin tests do,
  prints names that match none, and so does a session that tests another project downstream, as
  packaging's does for pdm.
- **Two configurations.** By default a changed file that is not Python runs the whole suite, and
  most of these pull requests add a changelog fragment, so the default selection is nearly always
  the whole suite: safe, and no measure of the selection. Each run is also selected with
  `selection.ignore` set to `DOCUMENTATION_IGNORE`, documentation and changelog paths written down
  before the first record, so that no result could shape the list. `.github/` is not on it, since a
  workflow change can change what every test runs on.
- **A miss only when nothing else explains it.** A failed test file the selection left out is
  shared when the same file failed within three days on the base branch, or in another pull request
  whose selection left it out too: a dependency's new release or a flaky test fails it there as
  well. Another run of the same branch is no other pull request. The rest are listed, to be read
  one by one.
- **Missed or escaped, as for mutants.** A run with an unexplained failure left out is missed when
  a selected file failed too, since running the selection alone would still have failed, and
  escaped when none did. Only an escaped run is one the selection would have passed.
- **Nothing of theirs runs.** The script runs no test and installs nothing, and reads logs and paths
  as untrusted text, matched with patterns.
- **The token stays with the API.** Job logs need a token even for public repositories. The API
  answers with a redirect to a signed URL, which the script follows itself, without the token, and
  only to Azure Blob Storage or GitHub's own hosts. A moved repository's redirect it follows only
  inside the API. It reads runs from the last 85 days, since GitHub keeps logs for 90.

On 2026-11-08 it read the benchmark's 20 projects, up to 15 red pull-request runs each, 268 in all.
In 54 a test file of the head failed; the rest failed in lint, type checks, coverage thresholds,
builds, or a downstream project's tests, never started a job, or had lost their logs. No run
escaped. By default `select` ran the whole suite for 43 of the 54, nearly always for a changelog
fragment; with documentation ignored, for 13, and otherwise it kept 93% of the test files on
average, since most of these packages import nearly all of themselves from their `__init__.py`. Two
failures it left out were shared: both DRF pull requests failed the same test of `test_parsers.py`
on the same day, and the first changed only a documentation page. One run was missed: DRF's pull
request 9751 added a Django model to `tests/test_validators.py` whose constraint name collided in
the test database, which Django builds for the whole session from every collected module's models,
so 1,027 tests in 56 files errored at setup. The 4 of those files `select` left out never reach the
change, and 52 it selected failed too. No static reading sees a test failed by what another test
file sets up for the session; the selection's docstring, `docs/configuration.md`, and the README
now say so.

## Contexts recorded on Python 3.14 (2026-11-06)

A data file recorded on Python 3.14 named fewer tests than ran a change, and nothing said so. It was
reproduced on CPython 3.14.6 with pytest-cov 7.1.0 and coverage.py 7.15.2, the version this
repository locks, and 7.17.2, the newest, on a module whose helper two tests call:

- With coverage.py's default core, the helper's lines name the first of the two tests alone. With
  `COVERAGE_CORE=ctrace`, or `core = "ctrace"` under `[tool.coverage.run]`, they name both.
- coverage.py 7.9.1 made its `sys.monitoring` core the default on Python 3.14 and later, and that
  core stops watching a line once it has run. pytest-cov switches contexts through
  `Coverage.switch_context`, which coverage.py does not count as dynamic contexts: it falls back to
  the C tracer only for a `dynamic_context` set in its configuration (coveragepy#2200). Since 7.15.3
  it prints a `no-sysmon-context` warning in the test run's output, and still records one test per
  line.
- The data file keeps no trace of its core: its `meta` table holds `version` and `has_arcs` alone.

Two choices are deliberate:

- **A warning, not a refusal.** Every test the data names did run its line, so its candidates
  stand, and a small suite whose tests share no line, which the C tracer records the same way, would
  be refused with nothing wrong. When the contexts name two tests or more and no line that more than
  one of them ran, the analysis warns that tests that ran the change may be missing and names
  `COVERAGE_CORE=ctrace`. The sign is read over every line the contexts name, not only the changed
  ones, which a single test may well have run alone.
- **The recipe names the core.** Each recipe, in the README, `docs/configuration.md`,
  `docs/github-action.md`, and the Action's `coverage-data` input, sets `COVERAGE_CORE=ctrace`,
  which changes nothing on Python 3.13 and earlier, where the C tracer is already the default.
  coverage.py's own `dynamic_context = test_function` picks the C tracer by itself.

`tests/fixtures/coverage` holds the data files of one run of that module, recorded with each core,
and the regression tests read them as they are.

## Tests that ran a change (2026-11-02)

The roadmap's v0.2 asked for composition with coverage history, and an ingested report said only
whether a changed line ran. A run measured with per-test contexts records which test ran it, and the
tests that ran a change are now candidates for it, at the user's choice, rather than several reports
joined into one, which `coverage combine` already does, or a base revision's report set against the
head's. Six choices are deliberate:

- **The data file beside the report.** A coverage.py JSON report written with `show_contexts`
  repeats a file's contexts in every function and class it holds: this repository's own suite of
  about 1,450 tests writes a 2.2 GB report, `service.py`'s entry alone 248 MB, past any bound a
  report may have. The run's `.coverage` data file holds each context once, in 35 MB, and reads in
  0.6 seconds. At the user's choice it is read too, as a new argument beside the report —
  `coverage_data`, `--coverage-data`, `coverage.data_path`, and the Action's `coverage-data` —
  because the data file says which test ran a line and never which lines did not run, which
  coverage.py computes from the source for the report. Named without a report it is a
  `configuration_error`. A small report's own contexts are read as well.
- **SQLite, read defensively.** The data file is an untrusted database, a kind of input this tool
  had not read, and the standard library's `sqlite3` reads it with no dependency added. Its bytes
  are read under `rules.max_coverage_data_bytes`, 100 MB by default, and deserialized into an
  in-memory connection, so SQLite opens no path and leaves no journal. Before the schema is parsed
  the connection takes no attached database, refuses a value over 1 MB, queries read-only, and stops
  after ten seconds, and `trusted_schema` is off; on Python 3.12 or later defensive mode is on and
  views and triggers are off. Only fixed queries run, over the tables coverage.py writes, and each
  must be an ordinary table: a view by that name, which on 3.11 nothing could turn off, is never
  queried.
- **A test that ran the change is a candidate on its own.** At the user's choice: at 0.65 when it
  executed every changed line the report measures, and 0.55 when it executed some, above any one
  static signal, as a requested route or a key's name is. The score adds to the test's other
  evidence; it is evidence about the test, never its file, so the test stands alone; and it
  overrides the rule that a private helper no call reaches has no candidate but a mapping. The test
  stays unverified: running a line is not asserting what it does.
- **More of the change ranks first.** Scores cap at 1.0, and every test that builds a model runs its
  validator: on #45's change, with this repository's data, tests that ran one of ten changed lines
  tied with the one that ran nine. Among equal scores, the test that ran the larger share of a
  finding's change comes first. In an obligation that merges findings, `obligations.py`'s order, the
  test files taking turns, stands.
- **The changed lines, named as the report's paths are.** Only the changed head-side lines a finding
  rests on count, as for the grounded verdict, so a finding that only removed lines names no test
  this way, and a module's top-level code, which runs on import outside any test, names none. A
  label is a pytest node ID, its phase and parameters dropped, or coverage.py's dotted
  `test_function` name, matched to the indexed tests by the longest suffix its file or dotted name
  shares, an exact match winning and a tie between files naming neither. A label is a lookup key,
  never opened and never written into the brief: a candidate's path and name are the index's.
- **Bounded, and never silent.** The contexts are bounded at 100,000 tests and 2,000,000 pairs of a
  line and a test, past either of which the rest is left unread with a warning, and a label longer
  than 1,000 characters is skipped. A data file recorded without contexts, and contexts that ran the
  changed lines with no test the analysis found, are warnings too, the second naming a path suffix
  the report and the repository may not share.

The analysis's schema is unchanged and so is every golden: no case of the corpus has a coverage
report. Both tools' input schemas gain the optional `coverage_data`, and `generate_test_skeletons`
passes it on with the other analysis arguments, since candidate tests decide an obligation's
coverage status and with it how obligations merge and are numbered.

On #45's change, with this repository's own report and data file, 90 of the 110 candidates of its 22
obligations ran the changed lines, and 18 of the tests among them were candidates for nothing
without the data file.

## Connected changes through module variables (2026-11-01)

Connected changes grouped the findings calls connect, and a module's top-level code was in no group,
so a changed `TIMEOUT_SECONDS = 60` in `limits.py` stood apart from the changed `fetch` that reads
it in `client.py`, although a test of `fetch` runs with the new timeout. A finding in top-level code
that changed a variable's assignment is now grouped through the code that reads the variable, and
the brief names the variable, both at the user's choice; an API schema's operations and
configuration keys, which only a name or a route would tie to code, are still in no group. Five
choices are deliberate:

- **Reading is found in the source, as calls are.** Code reads a module-level variable when it names
  it in the variable's own module, imports it with `from limits import TIMEOUT_SECONDS` or through a
  package that re-exports it, or reads it through its module, `limits.TIMEOUT_SECONDS`, an attribute
  of it included. Extraction now records the names a symbol binds itself — its parameters,
  assignment targets, and caught exceptions — unless it declares them `global`, so a parameter named
  `TIMEOUT_SECONDS` or a local `config` is no module's. A name its module also defines a function or
  a class by stands for that symbol, which calls already follow.
- **Top-level code is reached and leads nothing.** A changed symbol reaches a variable when its code
  reads it, or reaches through calls code that does, changed or not: `checkout` reaches the
  `TIMEOUT_SECONDS` read by the unchanged `fetch` it calls. Nothing calls top-level code, so its
  finding joins the groups of the entry points that reach it and leads none, and top-level code
  reading another module's variable, `DOUBLE = TIMEOUT_SECONDS * 2`, connects nothing: loading a
  module hands no one what it computed.
- **Only through the variables read.** `<module>` stands for all of a module's top-level code, so
  its finding joins a group only through the variables its changed assignments write that the
  group's code reads, and the group names those: a finding that changed both `TIMEOUT_SECONDS` and
  `RETRY_CODES` joins the group of a `fetch` reading the first and of a `should_retry` reading the
  second, each naming its own.
- **The brief names each variable.** A group says each variable as it says a symbol, one mention
  with its path and finding: "`fetch` (src/shop/client.py, `bc-003`) reaches `TIMEOUT_SECONDS`
  (src/shop/limits.py, `bc-004`): a test through `fetch` can exercise both." Named by its file
  alone, as "the top-level code of src/shop/limits.py", it would have left the reader to open the
  finding to learn which value the group runs with.
- **One walk per variable.** The symbols that reach code reading a variable are found in one walk up
  the calls from all of its readers at once. Walking up from each reader in turn repeated the graph
  once per reader: about five seconds for a variable 4,990 functions read at the graph's module
  limit, where one walk leaves the whole grouping at a tenth of a second. The graph is now built
  whenever one Python symbol has findings and a second symbol, or a module's changed assignments,
  has some too.

The schema is 1.4: each change group gains `variables`, for each finding in top-level code it holds,
the names of the variables it is reached through, validated as distinct identifiers of a member that
is no entry point and whose first evidence is top-level code; it is an empty list for a group calls
alone connect. No finding, score, verdict, or obligation changes. The 18 canonical goldens change in
`schema_version` alone, since no case of the corpus has a changed symbol reading a changed variable.

Over the last 40 commits of `distiller` and the last 60 of `adaptive-policy-compilation`, five
analyses gain a variable in a group. In one, the `RATE_LIMITED` that changed in
`reasoned_loop/plan.py` joins the groups of the changed `Live.ask`, `smoke_check`, and `calls_of`,
which reach it from three other files, and the `RATE_LIMIT_WAIT` changed beside it joins the first
two.

## Test history (2026-11-01)

The roadmap's v0.2 asked for composition with test history, and test history was not read. It is
now the repository's own: the commits up to the base say which test files kept changing in the
same commits as a module, at the user's choice, rather than an ingested report of test results.
A test file that changed with a module whenever it did is about it, whatever its name or imports
say, and that is evidence a test named for something else, or loading its subject indirectly, gives
no other way. Five choices are deliberate:

- **Git, not a test report.** A CI's JUnit XML would say which candidates ran, failed, or flake,
  but it is untrusted XML, and Cobertura and JaCoCo were left out to keep XML's entity expansion off
  this tool's surface; the log needs no new format and no new boundary, only `git log` through the
  bounded runner every other Git read uses.
- **Up to the base only.** The change under review is no evidence about itself: a pull request
  that changes a module and its tests together would otherwise count as history. Merges are left
  out, their files being their parents' changes again, and so is a commit of more than 30 files, a
  reformat, a rename, or a release, which says nothing about which test goes with which module.
- **Two commits make a candidate.** One commit two files share is a coincidence — the commit that
  added them, often. A test file of the index that changed with a changed Python module in two or
  more commits is a candidate for its findings at 0.35, the candidate threshold, so it makes one on
  its own, as the user chose; three make 0.40 and four or more 0.45. It is evidence about the file,
  as a mirrored name is, so the tests it alone ties to the module stand as their file.
- **It adds to other evidence.** For a test an import or a name already ties to the module, the same
  weight adds to its score. Its reason says how strong it is, "changed with src/shop/money.py in 4
  of its last 20 commits": four of the module's twenty commits in the window, not of the
  repository's.
- **Bounded, and never fatal.** `rules.max_history_commits` reads 200 commits by default, at most
  5,000, and none at `0`. The log is bounded at 4 MiB and parsed with two NULs opening each commit,
  so no path name can pose as one. A log past its bound, cut short, or malformed costs the mapping
  its history, with a warning, never the analysis, and a shallow clone has only the commits it
  holds.

The analysis's schema is unchanged and so is every golden: each corpus repository has a single commit
up to its base, and one shared commit is no candidate. History reaches only the candidate tests of
a Python finding; an API schema's are its routes', and a configuration key's its names'.

## Output-affecting corrections (2026-11-01, code spans)

The brief wrote a symbol or a path in a code span escaped as Markdown text, `parse\_amount`, but
Markdown reads no escape inside a code span, so every brief showed those backslashes: in each
evidence line's symbol, each candidate test, each resolved finding of a baseline, and the symbols
of connected changes. A code span now holds its text as it is, with its control characters made
visible as before, and opens with one backtick more than the longest run of backticks it holds, so
none of its own can close it. A text that starts or ends with a backtick, or with a space at both,
gets a space inside each end, which the span drops. Nothing it holds can leave its line either,
since a line break is shown as `\n`.

The analysis is unchanged, and so are the goldens, which hold no Markdown. Text outside a code span
is escaped as before, as the path before an evidence line's symbol is, and the evidence's fenced old
and new values keep their own fence. The two adversarial tests that pinned the escaped form of a
route and of a configuration key now pin the span that holds each and the fence below it.

## Connected changes (2026-11-01)

The roadmap's v0.2 asked for a dependency graph, and `call_graph.py` already followed calls to
find the tests that reach a change; the findings themselves stood apart. They are now grouped by
it, at the user's choice, as groups led by entry points rather than as links between findings, and
without touching risk. A test of `checkout` runs the `parse_amount` it calls, so a change to both
is one change to test through `checkout`. Five choices are deliberate:

- **Connected means reached through calls.** A finding reaches another when its symbol's code calls
  the other's, directly or through any code between them, changed or not: `checkout` reaches
  `parse_amount` through an unchanged `_validate`. Two findings that only share a caller are not
  connected, since every symbol of a program shares `main`, and grouping by any shared caller
  would make one group of every change. Calls are followed as for candidate tests, through
  instances, re-exporting packages, and module variables, but not through loading a module, which
  hands no one its code; a module's top-level code, a file that did not parse, an API schema, and
  a configuration key are in no group.
- **A group is led by its entry points.** An entry point is a finding no other finding of the group
  reaches, unless it reaches that one back, and its group holds every finding it reaches. Two entry
  points that reach a shared helper lead two groups, both holding it, since each test through one
  can exercise it: a partition of the findings would have to say which entry point reaches which,
  and the brief could no longer say each in a sentence. Entry points that reach each other, as
  mutually recursive functions do, lead one group together.
- **The findings of one symbol go together.** A group is about two symbols at least; a symbol with
  two findings, a boundary and a default, brings both into any group it is in.
- **Grouping is presentation only.** No finding, score, verdict, or obligation changes: how many
  callers reach a changed helper would be a measure of its reach, and folding it into risk is a
  change of its own, left out. The groups carry the findings' IDs, so they name findings of the
  same analysis only, and a narrowed call groups only what it analyzed.
- **The graph is built for grouping too.** It was built only when there were tests to follow; it is
  now built whenever two Python symbols have findings, under the same bounds. On the performance
  suite's full-service fixture, which has no tests, that costs about 0.08 seconds. When the graph
  is cut short by its bounds, its warning now says connected changes may be missing as well as
  tests.

The schema is 1.3: `AnalysisResult` gains `change_groups`, each with an ID `cg-NNN`, its findings in
the analysis's order, and its entry points, validated to name distinct findings of the analysis
and entry points among them. It is an empty list when no call connects two findings, as in every
case of the evaluation corpus: the 18 canonical goldens change in `schema_version` and that empty
list alone. The brief says each group under "Connected changes", as the entry point reaching the
rest: "a test through `checkout` can exercise all three" — *can*, since a static reach is no
runtime path.

## Configuration files (2026-11-01)

The second half of the roadmap's v0.2 "config and API schema awareness": configuration files,
compared only where the repository names them with globs, in the new `paths.config_files`, at the
user's choice. A changed value in a configuration file changes behavior no code shows — a retry
count, a timeout, a feature switch, a service's address — and nothing tells a configuration file
from data by its content, so the repository says which files it reads. Five choices are
deliberate:

- **Naming a file includes it.** A file a glob names is compared whatever `paths.include` says.
  An `include` written for the code, as `src/**/*.py` is, would otherwise leave out every file
  just named, and the repository would have to name it twice. `paths.exclude` still leaves a named
  file out, the mandatory secret exclusions apply before it, and a named file under a test root is
  a fixture. A call's `include` argument narrows the files it governs, so a named configuration
  file is analyzed in every narrowed call.
- **YAML, JSON, and TOML, compared key by key.** Each value is named by its dotted key path,
  `database.pool.max_size`, and a list is one value as a whole: its items have no names, and an
  item moved would otherwise read as every item after it changed. A key is a finding of its own,
  so one changed timeout is one finding, with the old and new value as its evidence. A named file
  in another format, an `.ini` or a `.properties` file, is counted as `unsupported_config_format`.
- **A key's words decide what it means.** The first that applies: an access word makes an
  authorization change, a retry or timeout word a retry change, a limit word on a number a
  boundary change, a validation word a validation change, a boolean or a switch word a change of
  default behavior, and a connection word — `url`, `host`, `port`, `dsn`, `database` — a dependency
  interaction. Any other key changed or removed is a change of default behavior, since code reads
  the configured value in place of its own default; one added is an unknown change, which no code
  may read yet, and every added key is classified with less confidence.
- **A named file left unread leaves the analysis incomplete.** Unlike the YAML and JSON files read
  to tell whether they are API schemas, most of which are lockfiles and data, a named file was
  asked for. One that cannot be read is `unreadable_config_file` and one that does not parse is a
  finding of its own; either truncates the analysis, so it does not pass.
- **Named files come first within the documents' budgets.** They share the 200-file and 64 MiB
  ceilings with the YAML and JSON files read for API schemas, ahead of them, and then critical paths
  first, as before.

The candidate tests of a key are those whose body uses its names: its last name when that is
several words, `max_retries`, and otherwise every name of a path of several. A key of one word
alone names none, as a single-word symbol names no test by its name. A named file is compared as
configuration even when its content is an API schema: the repository said what it is. The schema of
the result is unchanged; the helpers both comparisons make deltas with moved from `compare.py` to
`deltas.py`, and `SchemaAnalysis` is now `DocumentAnalysis`.

## API schemas (2026-11-01)

The roadmap's v0.2 asks for config and API schema awareness, and API schemas come first, at the
user's choice: a changed OpenAPI 3, Swagger 2, or JSON Schema document, in YAML or JSON, is now
compared beside the Python change. Configuration files are left for later, and will be read only
where a repository's configuration names them. Six choices are deliberate:

- **Content decides what a schema is.** Every changed `.yaml`, `.yml`, and `.json` file is read,
  and compared only if a revision's root says it is a schema: `openapi: 3.x` with `paths`,
  `components`, or `webhooks`; `swagger: "2.0"` with `paths` or `definitions`; or a `$schema`
  naming a `json-schema.org` meta-schema or the OpenAPI 3.1 dialect. A name does not settle it —
  an OpenAPI document is named after its service as often as `openapi.yaml` — and a configuration
  file that names the schema it is validated by, as `tsconfig.json` and `renovate.json` do in
  their `$schema`, is no schema. Every other file is counted as `not_api_schema`. The default
  `include` gains `**/*.yaml`, `**/*.yml`, and `**/*.json`, so an `include` a repository wrote for
  its Python narrows its schemas too, and `rules.analyze_api_schemas: false` turns the comparison
  off, leaving YAML and JSON `unsupported_extension` as before.
- **A file that cannot be read costs no completeness; a schema that does not parse does.** Most
  changed YAML and JSON files are lockfiles, manifests, and data. One too large to read, not UTF-8,
  or a link is counted as `unreadable_document`, and the analysis can still pass, since whether it
  was a schema cannot be told unread; a Python file that cannot be read still truncates. A document
  that does not parse within its budgets is a schema left unread when its text opens with a
  schema's key and version or meta-schema. It is then a finding of its own,
  `document_parse_incomplete`, and the analysis is truncated; otherwise it is `not_api_schema`.
- **Documents have budgets of their own.** At most 200 changed YAML and JSON files are read,
  critical paths first, with 64 MiB of base and head text in all, apart from the 64 MiB of Python
  source, so a change to many manifests or one large lockfile cannot crowd out the Python files the
  line budget is for. A file past either is `document_limit` omitted scope, which truncates. One
  document's comparison stops at 500 changes, as `schema_delta_limit`.
- **What is compared is what a client or a server can observe.** Operations by method and route,
  their parameters by where and what they are, request bodies, responses by status, media types,
  and the security they require; then global security and security schemes, servers, and reusable
  schemas; and within a schema its properties, `required`, `enum`, `type`, the numeric and length
  bounds, `pattern`, `format`, `default`, `items`, `additionalProperties`, and `$ref`. Descriptions,
  titles, summaries, examples, operation IDs, tags, and `x-` extensions are words for people and
  change no behavior, so nothing reads them; another keyword is a `schema_keyword_change` for
  review. `$ref` is compared as text and never resolved, so a change to a reusable schema is
  reported once, at the schema, not at every operation using it.
- **Where a change is decides what it means.** Each change records whether its place is part of a
  request, a response, a reusable component, or a standalone JSON Schema. A narrowed `enum` or a new
  property in a request, or in a JSON Schema, which validates what it is given, is a validation
  change; in a response it changes the output contract. A component serves requests and responses
  alike and is read as a response, the side a client depends on. A change to `required`, a
  pattern, or a bound means the same anywhere. A removed operation is an output-contract change, a
  new required parameter a validation change, a security change an authorization change, and a new
  operation an unknown change, whose intended contract static analysis cannot know.
- **An operation's tests request its route.** A change to an API schema has no Python symbol to
  import or call, so its candidate tests are those that write out its route: a string literal in a
  test, or in a same-file helper it calls, that is a path or a URL's path, an f-string's
  placeholders standing for one segment each, matched against the route template after any base
  path the API is served under. A test that also calls the operation's method by name,
  `client.delete(...)`, ranks higher, and one calling only other methods is about another
  operation of the route. A change to a reusable schema names no route and gets no candidate,
  since which operations use it is not followed through `$ref`.

The schema of the result is unchanged. Two outputs read differently: the limitation for a diff
with nothing to analyze now says "no included changed Python source or API schema", one golden
line, and the brief's line for an analysis with no finding no longer says Python. The analysis
tool's description, the MCP server's instructions, and the skill name API schemas. `schema_diff/`
is a critical module, held to the branch-coverage bar like `ast_diff/`.

## Test skeletons beside their candidates (2026-11-01)

A module without a test file of its name now gets one beside the obligation's first candidate
test, rather than in the first test root, at the user's choice once 0.7.0 had shipped. On this
repository's `fed1578..63c8dec`, the obligations of `ast_diff/compare.py`, whose candidate tests
are all in `tests/unit/test_category_probes.py`, were scaffolded into a new `tests/test_compare.py`,
a directory above every test of the module; they now go to `tests/unit/test_compare.py`. Three
rules keep it safe:

- **Only a test file places one.** The candidate must be a test file at the analyzed commit —
  under a test root or defining a test — readable, not excluded, and not a link. A production
  module named like a test does not count, and a candidate path the mandatory exclusions refuse,
  such as one under `.git`, is never looked up. Without such a candidate the first test root
  stands, as before.
- **One new file per module.** Two obligations of one module can have their first candidates in
  two directories, and two new files of one basename would make pytest refuse the second outside
  packages, so the first of the module's obligations, in the analysis's order, places the one file
  all of them get.
- **Nothing is overwritten.** Beside a candidate outside the test roots, a production module can
  already bear the new file's name; that obligation is skipped, with the reason.

## The `generate_test_skeletons` tool (2026-11-01)

The specification's optional `generate_test_skeletons` tool is served by both transports, the
Hermes plugin and the MCP server, beside `analyze_semantic_diff`: the MVP's one-tool rule held while
there was one tool to serve. It is the `skeletons` subcommand behind the tool boundary — the same
request model, the same patch, and the result `--format json` prints — and is read-only like the
analysis tool: it returns the patch and never applies it. Three choices are deliberate:

- **The analysis is named either way, exactly one of them.** A model that read a brief has no file
  to pass, since the analysis it read lives in the conversation. So the tool takes the analysis
  tool's own arguments, from `base_ref` on, and runs that analysis again without inference. Or it
  takes `analysis_path`, the JSON of a saved analysis, as the specification's signature and the CLI
  have it. A deterministic analysis numbers its obligations alike on every run: on this
  repository's `fed1578..63c8dec`, two runs gave the same six obligations under the same IDs, each
  run with its own analysis ID. Over MCP every analysis is deterministic, so a brief's IDs name
  the same obligations in the tool. An analysis made with inference, as under Hermes, can number
  them otherwise, and `analysis_path` is how to scaffold from one: running it again with inference
  would not reproduce its numbering either.
- **Only the arguments that shape obligations are taken.** `include`, `exclude`, `risk_profile`,
  and `coverage_report` decide which obligations exist and how they are numbered — coverage decides
  whether two behaviors' obligations merge. `baseline_report` only marks findings new or resolved,
  and `output_format` only shapes the output, so neither is accepted. `head_ref` has no default in
  the schema, so a host that fills defaults in cannot send one beside an `analysis_path`.
- **No inference, and no choosing for the user.** The Hermes handler of this tool does not close
  over `ctx.llm`, so nothing it runs involves the host's model. The skill tells Claude to scaffold
  only the obligations the user named, and to apply the patch only when asked.

`scripts/verify_hermes.py` and `scripts/verify_wheel.py` now expect both tools, from a real Hermes
and from the installed MCP server.

## Test skeletons (2026-11-01)

The roadmap's v0.3, test skeleton generation, is the CLI's `skeletons` subcommand: the
specification's `generate_test_skeletons(analysis_path, framework)` on the command line. It reads
the analysis an earlier run saved with `--format json` or `--format both`, and the IDs of the
obligations the user approved from it, and prints a patch adding one test per obligation. Six
choices are deliberate:

- **Approval is given twice, and nothing is written.** The user names each obligation by ID — no
  flag approves them all — and applies the printed patch with `git apply` after reading it. The
  tool writes no file and makes no commit, as the roadmap requires, so the read-only invariant
  holds for this command too.
- **A skeleton fails until it is written.** Under pytest it raises `NotImplementedError`, under
  unittest it calls `self.fail()`, as PyCharm's generated tests and Eclipse's
  `fail("Not yet implemented")` do. A skipped skeleton would have been safe to commit unwritten,
  and an obligation someone approved would then pass CI with nothing tested; a failing one cannot
  reach a protected `main` unwritten.
- **It goes in the module's test file.** That is the file named `test_<module>.py` or
  `<module>_test.py`, as candidate-test mirroring reads a name, preferring one among the
  obligation's candidates and then one mirroring the module's directory. When there is none, it is
  created as `test_<module>.py` in the first test root, and since "Test skeletons beside their
  candidates" beside the obligation's first candidate test. A file with that name that cannot take
  the skeleton is reported, not worked around with a second file beside it: pytest refuses two test
  modules of one basename outside packages, as this repository's suite did while this change was
  being written. A production module merely named like a test, as `test_mapper.py` is here, is not a
  test file, by the rule candidate-test discovery already applies.
- **The analysis's text is comments.** It is untrusted input, read under the baseline's bound and
  validated field by field. Each Given, When, and Then, the behaviors and their symbols, and the
  candidate tests reach the file only as comments, each line nothing but a comment, with every
  non-printable character escaped. Test names are ASCII identifiers made from the symbol and the
  obligation's title, and none rebinds a name the file already has: a second `def` of an existing
  test's name would replace that test, which would then stop running without a sign.
- **The patch is against the analysis's head commit.** Test files are read from it through the Git
  boundary, never from the working tree, and the commit must be the one the analysis names, not a
  ref of that name. When it is not `HEAD`, a warning says so. The diff keeps a file's CRLF endings
  and gives a last line its missing line feed, so it applies to any file Git can show.
- **The command line first.** In Claude Code the host model already writes tests from the
  obligations, so the deterministic scaffold matters most to a person reading the brief. The
  `generate_test_skeletons` tool for Hermes and MCP is left for later, and the result's JSON form,
  `--format json`, is the shape it would return.

An unusable analysis is the new `analysis_unreadable` error, additive like `baseline_unreadable`.
An obligation the analysis does not list is a `configuration_error`, and an analysis of a commit
the repository lacks is `invalid_ref`. The analysis's schema is unchanged. The bounded read the
coverage report and the baseline each had a copy of is now `textutil.read_bounded_text`, shared by
all three. `skeletons.py` is a critical module, held to the branch-coverage bar like `baseline.py`.

## Output-affecting corrections (2026-11-01, assignments)

Assignments were the last probed feature whose rule read the targets of every assignment its
delta showed. The 2026-10-19 entry on assignments named for state recorded the limit: an unchanged
`state = ...` beside a changed `count = ...` made the change a state transition. They now read
the targets of the assignments that changed, as comparisons, conditions, loops, and calls already
do. Every probe now reads only what its delta changed, so `CHANGED_VALUE_FEATURES`, which listed
the features that did, is gone. A write to `state` whose value changed still counts, since its
target is its probe and the assignment is among those that changed.

Measured on every commit against its first parent, with the analyzer of `main` and of this change:

- This repository: 23 of 389 assignment classifications were state transitions, and 10 become
  unknown changes. Each changed assignments to targets such as `baseline`, `call_graph`,
  `YIELDING_RULES`, and `oversized_symbols`, and took its state word from one that did not
  change: the pipeline's `state` in `service.analyze`, the `STATE_TERMS` constant beside new
  module constants, the `status` field of `InterpreterResult`, git's `_parse_name_status`, and a
  `coverage_status`. Findings fall from 1,444 to 1,439, obligations from 638 to 611, and the
  highest risk falls in 5 pairs.
- `adaptive-policy-compilation`: 3 of 201 were state transitions, and 1 becomes an unknown change,
  a new `baseline` beside an unchanged `state` in `authorship/score.py`'s `main`. Findings stay at
  3,002, obligations fall from 381 to 378, and the highest risk falls in 1 pair.

No range's highest risk rises and no verdict moves. No classification moves on the 20 pull
requests of `docs/real-pr-validation.md` or on the 14 of the earlier sample, and the 18 corpus
goldens are unchanged.

One of the 10 changed no value. In `f963e63`'s `_collect_scope`, `changed_symbols = ...` moved
below two writes to `state` that kept their text. Reordered comparisons, assignments, and loops
change no value, so their words are their symbol's name alone; reordered conditions and calls are
ordering changes. Comparisons and loops have read that way since they read changed values, and
pure reorderings are rare: of the comparison, assignment, and loop changes in the 662 ranges,
three assignment changes and two comparison changes are one, and all five are unknown changes
now. A swapped pair of writes to `state` would read as an unknown change too, a limit kept rather
than a rule added for it.

The probe test that a long old side cannot crowd out the new one used assignments because they
read every value shown; it now changes the assignment it probes. A new case pins that an
unchanged `order.status = 'open'` beside a changed `count` is an unknown change.

## Output-affecting corrections (2026-11-01, printed lines)

The calls entry below left a changed `print` a dependency call, whose obligations ask how the code
handles a dependency's success, failure, and unexpected response, and left open whether it is a
side effect. It is one: `print` is now a side-effect term beside `warn`. A printed line reaches
whoever runs the code, as `capsys` observes, and a changed `sys.stdout.write()` was a side effect
already, by its `write`. The side-effect obligations — the write occurs as intended, and does not
when its conditions are not met — are the tests a changed line of output needs. The term is read
like the others, as a word of the calls that changed, so `console.print()` and
`traceback.print_exc()` count and `fingerprint()` does not.

What the calls entry weighed against it is risk. The side-effect category's impact is 84 and the
dependency category's 62, so each finding that moves gains 8 points, and a script that no test
reaches can cross from medium into high. Measured on every commit against its first parent, with
the analyzer of `main` and of this change:

- This repository: 4 of 348 call classifications move from dependency to side effect, all in
  scripts that report to whoever runs them — three error messages `scripts/verify_wheel.py` prints
  to `stderr`, and the baseline status `scripts/pr_comment.py` prints. Findings stay at 1,444,
  obligations rise from 632 to 638, the highest risk rises in 4 pairs, and no verdict changes.
- `adaptive-policy-compilation`: 28 of 179 move, each a changed `print()` in a script. Twelve are in
  `542defd`, which renames Spanish identifiers to English, and five in `fa28d22`, which renames
  three packages. Findings stay at 3,002, obligations rise from 366 to 381, and the highest risk
  rises in 12 pairs. Two findings cross into high, both in `542defd`, whose printed values keep
  their meaning under new names: `contra` became `against`. That range's verdict moves from `warn`
  to `review_required`, the only verdict to move in the 662 ranges the two histories measure. A
  rename reads as a change, as `docs/real-pr-validation.md` notes of finding 4's loop variables, and
  this one was a dependency interaction before.

None of the 20 pull requests of `docs/real-pr-validation.md`, nor of the 14 in the earlier sample,
changes a `print`, and the 18 corpus goldens are unchanged. A logging call is still a dependency
call: none of the measured histories changes one, so it is left for when one does.

## Output-affecting corrections (2026-10-31, calls)

`SDW-RULE-DEPENDENCY` made every changed call that no keyword explained a
`dependency_interaction_change`, whose obligations ask how the code handles a dependency's
success, failure, and unexpected response. Of the 15 dependency findings in
`docs/real-pr-validation.md`, 8 changed calls to the symbol's own class or module —
`self.get_help_spec(ctx)` for `self.make_metavar(ctx)`, a new `self._check_name_is_usable(...)`, a
helper such as `_starts_statement` — and the review there found that none of the 15 has a
dependency's failures to test.

A changed call is now an `unknown_semantic_change`, under the new
`SDW-RULE-UNKNOWN-INTERNAL-CALL`, when every call that changed reaches the module's own code: a
function or class the module defines in either revision, called by its name; a method one of its
classes defines, called through `self`, `cls`, or the class; or a builtin that computes
in-process, from `len` and `isinstance` to `sorted` and `getattr`. `open`, `print`, `input`,
`exec`, `eval`, `compile`, `__import__`, and `breakpoint` reach out and are not among them. What
an attribute holds is not known statically, so `self.client.fetch()` and `self.callback()` stay
dependency calls. So do a method inherited from another module's class, such as the
`generic_visit` of `ast.NodeVisitor`, and a method called on a local value, such as
`help.split()`. A symbol matched across files may call what either of its modules defines. The
rule takes the unknown condition's 0.55 baseline and its assumption, that the surrounding runtime
contract is unavailable to static analysis. A finding loses confidence for each distinct
assumption, and an internal call usually joins its symbol's unknown condition or comparison: with
an assumption of its own, six findings of a truncated range on `adaptive-policy-compilation` fell
below the reporting confidence.

The call rule also reads its keywords from the calls that changed and the symbol's name, no longer
from every call shown, the limit the boundary entry below left in place. An unchanged
`write_text(...)` made whatever call changed beside it a side effect, 12 times on
`adaptive-policy-compilation`, and an unchanged `state.record_omitted('llm_batch_limit', ...)` made
any call change in this repository's `service.analyze` a retry, by its `limit`. Assignments still
read every value shown. Two probe tests used calls to show what the display window covers and that a
long old side cannot crowd out the new one; the first now changes a call early in the text and one
late, and the second uses assignments.

`warn` joins the side-effect terms: a warning reaches whoever runs the code, as `pytest.warns`
observes, and depends on nothing. Click's `Parameter.human_readable_name`, which gained a
`warnings.warn`, was a dependency interaction. A changed `print` still is one. Whether it is a
side effect is a question of its own, since a script's printed lines are its output and the
side-effect category weighs the most.

Measured on every commit against its first parent, with the analyzer of `main` and of this change.
This repository's 122 pairs, one over the changed-line bound either way, hold 348 call
classifications, and 126 move. 85 move to `unknown_semantic_change`, 68 of them from
`dependency_interaction_change` and 17 from the keyword categories; of those 68, 31 change only
builtins, 27 only functions and classes of the module, and 10 methods of `self` or a mix. 34 move
from retry, validation, authorization, and side effect to `dependency_interaction_change`, their
keywords having sat in calls that did not change, and 7 from one keyword category to another.
`adaptive-policy-compilation`'s 541 pairs hold 179, and 62 move: 35 to unknown, 31 of them from
dependency; 24 to dependency, 17 of them side effects through an unchanged call; and 3 from
validation to retry. Findings fall from 1,502 to 1,444 and from 3,033 to 3,002, obligations from 751
to 632 and from 415 to 366, and a range's highest risk falls in 18 and 13 pairs. It rises in two
here, both in `service.analyze`, both retries at 47 by that `limit`. A changed
`build_call_graph(repo, head_commit, ...)` is a side effect at 56: `commit`, a side-effect term for
a transaction, names a Git revision in this repository. And an added `state.warnings.append(...)` is
a dependency call at 48.

On the 20 pull requests of `docs/real-pr-validation.md`, 7 of 18 call classifications move. Five
dependency findings become unknown changes: click's `Argument.get_error_hint`,
`Argument.get_help_record`, and both `_parse_decls`, and black's `_continues_fmt_skip_line`.
`Parameter.human_readable_name` becomes a side effect. Click's `Option.__init__`, a validation
change through its unchanged `self._validate(...)`, becomes a dependency interaction: it no longer
calls `inspect.cleandoc` and a module helper, and passes `help` on to `super().__init__()`.
Dependency findings fall from 15 to 10 and findings from 76 to 75. The 10 left change calls into
other modules, such as `textwrap.shorten` and `t.TypeVar`, or on values whose type static analysis
does not know, such as `help.split()` and `info_dict.update()`. On the 14 merges of the earlier
sample the same click findings move, and httpx's `RedirectMiddleware.build_redirect_request`, which
passes its own `self.redirect_headers` a new argument, becomes an unknown change; findings fall from
69 to 67. The 18 corpus goldens are unchanged: the corpus's one dependency case changes a call on a
client passed in as a parameter.

## The GitHub Action runs without a model (2026-12-01)

The action has only ever run the deterministic analysis, and until this entry nothing recorded
that: it wraps the CLI with the arguments its inputs name, a CLI with no credential resolves no
provider, and so the action inherited the mode rather than choosing it. `docs/github-action.md` did
not mention a model either, while the README presents inference as an option of the tool, so a
workflow could set `ANTHROPIC_API_KEY` as a secret and believe it had enabled a layer the action
cannot reach: it declares no credential or model input and installs the package without the
`anthropic` extra, so resolution stops at the missing package and the run continues
deterministically, which is deliberately neither a failure nor a warning. The envelope's
`deterministic_mode` was the one place a reader could tell.

This entry chooses it. `fail-on` can fail a job, and a model's output varies between runs; the
baseline compares each push with the digest of the previous analysis, so that variation would read
as a change the diff did not make; and a call billed on every push buys an advisory comment. What
it would buy is measured in `docs/evaluation.md`: with a model the findings and their categories
stay as they are, and a blind review judged 9 of the 37 obligations four models added useful,
against 10 of 20 deterministic ones.

It can be added later, and the shape is known: a `model` input, the `anthropic` extra in the
install step, and the key reaching the CLI through the job's environment from a repository secret.
A fork's pull request receives no secret, so it would stay deterministic with no special case.
Until then a workflow that wants the layer runs the CLI itself, and gets no comment, since
`scripts/pr_comment.py` is not in the wheel.

## The GitHub Action keeps its baseline in its comment (2026-10-31)

The baseline comparison needs the previous push's analysis, and a workflow keeps nothing between
runs. An artifact belongs to its run, so the next one would have to find it through the API with
`actions: read`; a cache key cannot be overwritten, and a fork's pull request writes caches of its
own. The pull-request comment the action already posts lasts as long as the pull request, is
replaced on every push, and needs no permission the action lacks, so the baseline lives there.

The comment ends with a hidden digest of its analysis: each finding's category, path, symbol,
risk, and the first 32 hex digits of a SHA-256 of its evidence, compressed with zlib and
base64-encoded, with no evidence text. A finding costs about 39 characters, so some 500 fit in
the 20,000 the digest may take beside the brief; the largest analysis measured on 2026-10-31 had
34. With the new `baseline` input at its default, `previous`, the next run reads the digest back
and passes it as `--baseline`. The analyzer's loader takes a digest as it takes a full analysis,
and both reduce to the same fingerprints, so the comparison is the one an analysis file gets.

The comment is matched by its author as well as its marker. `find_existing` matched the marker
alone, by design, but anyone can post a comment starting with it: posted before the action's first,
it was edited in the action's place, which GitHub refuses, and the step failed; read as the
baseline, a crafted digest could make every new finding read as unchanged. The author is
`github-actions[bot]`, the identity `github.token` comments as, which the action always uses;
`pr_comment.py --author` names another for a script run with a different token.

A digest read back is bounded before it is trusted: at most 20,000 encoded characters, inflated no
further than 2 MB, and loaded by the analyzer, which validates every field. One that fails — an
edited comment, a digest from an incompatible release — is reported in the log and left out, and
the analysis runs as on a first push, since comparing with the previous push is a convenience
rather than a reason to fail a review. The decoded digest is written to the checkout's `.git`
directory, already an authorized root for the analyzer, so no authorization is widened for it,
and no later step finds it in the working tree. The analyzer, its schema, and its CLI are
unchanged; `pr_comment.py` gains `--read-baseline` and `--author`, and the action its `baseline`
input.

## Baseline comparison (2026-10-31)

The roadmap's "baseline comparison between analysis revisions" is `--baseline PATH`, or
`baseline_report` in the tool arguments: the JSON an earlier run wrote, from `--format json` or
`--format both`, of the same repository. The result's new `baseline` object lists this analysis's
findings as `new`, `updated`, or `unchanged`, and the baseline's findings no longer reported as
`resolved`; the brief counts each group, marks new and updated findings beside their IDs, and
names the resolved ones.

A finding is the same one when its category, path, and symbol are: the key `build_candidates`
groups findings by, so it names one finding in each analysis. Its evidence decides `updated`
against `unchanged`, compared by kind, path, symbol, and old and new text, without line numbers,
which move with any edit above a symbol. A finding whose category changed is a resolved one and a
new one, which is what a reviewer sees it as. Finding and evidence IDs number positions within one
result, so they are never matched, and the baseline's are not quoted.

The baseline is untrusted input, read like a coverage report: bounded by the new
`rules.max_baseline_bytes`, strict UTF-8, authorized like `risk_profile`, and validated for only
the fields the comparison reads, so any 1.x schema can be compared and nothing else in the file is
trusted. A resolved finding reaches the result and the brief by its validated category, path,
symbol, and risk alone, escaped like the candidate tests. Its summary does not: it is free text a
crafted file could fill with a heading, a footer, or an instruction to the model reading the
brief, which `tests/security/test_baseline_inputs.py` pins. An unusable baseline is the new
`baseline_unreadable` error, a hard failure as an unreadable coverage report is, since an analysis
that silently compared nothing would look like one that found nothing changed.

The `baseline` object is optional and `null` without a baseline, part of schema 1.2, which no
release has carried yet: the golden diff is 18 additive `"baseline": null` lines. `baseline.py` is
a critical module, held to the branch-coverage bar like `coverage_map.py`. The GitHub Action does
not keep an analysis between pushes yet, so it has no `baseline` input.

## Advisory verdict (2026-10-31)

The specification's roadmap promised "policy thresholds for advisory `pass`, `warn`, or
`review_required`". Until now the one policy was `--fail-on`, which fails a run at an overall risk
level and tells a reader of the report nothing. `summary.verdict` now carries one of the three,
read from the overall risk: `warn` from `verdict.warn_at`, `medium` by default, and
`review_required` from `verdict.review_required_at`, `high` by default. On the evaluation corpus
that is 3 `pass`, 12 `warn`, and 3 `review_required`: the three cases without a finding pass, and
the authorization guard, the side effect, and the critical-path case hold for review.

An analysis that left scope unread, or compared a commit with itself, is at least `warn`, and the
model rejects one that says `pass`. That is not configurable. A file left unread for a limit, a
parse failure, or an omitted model batch is not a file without findings, and a range with nothing
in it is most often a change that was never committed, the case the warning about equal refs
already names. `none` turns a risk level off, so with both thresholds at `none` the verdict is that
rule alone.

The verdict is advisory. `--fail-on` still decides the CLI's exit code and nothing blocks on the
verdict; the GitHub Action exposes it as a `verdict` output for a workflow to act on, and the
Markdown brief, and so the pull-request comment and the Claude Code brief, opens with it.

### Schema version bumped to 1.2

`Summary` gains the required `verdict` field and its three `Verdict` values. As with 1.1, a
consumer that validates the summary strictly now sees a field it has never seen, so
`SCHEMA_VERSION` is `"1.2"`, the `Literal` annotations on `AnalysisResult`, `MarkdownEnvelope`, and
`BothEnvelope` moved with it, and the contract tests and canonical goldens were updated
intentionally. The golden diff is 18 `schema_version` lines and 18 additive `verdict` lines, plus
the comma each `test_obligations` line gains before it; no finding, risk, confidence, or
obligation changed. The configuration gains the optional `verdict` section, and no error code
changes. The baseline comparison above adds its optional `baseline` object to the same unreleased
1.2.

## Output-affecting corrections (2026-10-31, output contracts)

Two corrections to `output_contract_change`, both from the hand review in
`docs/real-pr-validation.md`.

A signature change whose parameters are the same once annotations, the return annotation, type
parameters, and type comments are set aside now says so: "Only the type annotations of a callable
signature appear to have changed", with the impact that callers pass the same arguments while type
checkers, and code that reads annotations at runtime, may see a different declared contract, and
the assumption that annotations change behavior only where something reads them, such as a
framework the callable is registered with. It stays an `output_contract_change`: the corpus's
reviewed `return annotation signature` case expects one, and a declared return type is a contract
consumers see. But its text asked callers to supply different arguments, and four of the twelve
output-contract findings in that run were typing changes to `click.types.Path`. The assumption takes
its confidence from 0.879 to 0.80; its impact, and so its risk, is unchanged. A class's bases are
evaluated when the class is defined, so a change to them is never typing alone. On this repository's
history 29 of 89 signature classifications are typing alone, on `adaptive-policy-compilation` 1 of
54, and on the 14 real merges 5 of 9, under the new `SDW-RULE-SIGNATURE-ANNOTATIONS`. When its
finding also holds other evidence, as 4, 1, and 3 of them do, the typing-only classification gives
way: the finding takes the other one's summary, impact, and assumptions. Otherwise `Argument.get_help_record`, which narrowed
its return annotation when it stopped returning `None`, read "Only the type annotations ... appear
to have changed" over the return change below, at the confidence of an assumption about
annotations.

A changed comparison dropped every return change in its symbol, a rule meant for `return x < 5`
becoming `return x <= 5`, where the comparison says what changed. It now drops a return change only
when every changed return value shows a changed comparison. Click's `Argument.get_help_record` lost
an `if self.help is None` and the `return None` under it, and the change its callers see — a help
row for every positional argument — had been reported only through the signature's narrowed return
annotation. On this repository's history 34 return changes were dropped that way and on
`adaptive-policy-compilation` 26. They are now reported, each joining or forming an
`output_contract_change`, as return changes are wherever no comparison changed beside them, renames
such as `return resumen` becoming `return summary` included. No classification moves. Findings rise
from 1,306 to 1,333 and from 3,014 to 3,033, obligations from 637 to 647 and from 403 to 415, and no
range's highest risk rises. On the 14 real merges four return changes appear — `get_help_record`'s
in both pull requests that carry it, the `textwrap.shorten` rewrite of `_make_default_short_help`,
and `Path.coerce_path_result` — and the findings go from 68 to 69.

The `return annotation signature` golden is regenerated for the new text, assumption, and
confidence; its category, risk, and obligations are unchanged, the other 17 goldens are unchanged,
and precision and recall stay at 100%.

## Output-affecting corrections (2026-10-31, loops)

`SDW-RULE-LOOP` made every changed loop a `retry_timeout_change`. The `for` loop over a command's
parameters in click's `Command.format_arguments`, and the `while i > 0` that dropped words until a
help text fit in `_make_default_short_help`, became retries with obligations to recover before a
retry limit and to stop on a terminal failure; none of the three loop findings in
`docs/real-pr-validation.md` involves a retry.

A changed loop is now a retry only when what it iterates over or stops on, or its symbol's name,
says so: `attempt`, `retry`, `timeout`, `sleep`, `backoff`, or `deadline`. The words come from a
probe of the loop's target and iterable, or of a `while` loop's test, built from the AST like the
other probes and read from the loops that changed. `limit`, a retry term in the other rules, does
not count here: every loop has one, and `while len(payload) > limit` shrinks a payload until it
fits. Any other changed loop is an `unknown_semantic_change` under the new `SDW-RULE-UNKNOWN-LOOP`,
with the unknown condition's 0.55 baseline and assumption. A `while` loop's test was already a
condition too, so its stop condition is still classified as one: a changed `while attempts < 3` is
a retry boundary either way.

`test_complete_taxonomy_rules` classified `range(2)` to `range(3)` as a retry. It now classifies
`for attempt in range(2)` as one and `for item in items` to `for item in rows` as an unknown change.

Measured on every commit against its first parent, against the analyzer with the boundary
correction below. This repository's history holds 54 loop classifications and
`adaptive-policy-compilation`'s 45. Every one was a retry, none of them is one, and every one is
now an unknown change; the last to go, on this repository, was the `while len(...) > limit`
truncation in an old `_evidence_payload`. No other classification moves. Findings fall from 1,353
to 1,306 and from 3,056 to 3,014, obligations from 672 to 637 and from 442 to 403, and no range's
highest risk rises; one falls. On the 14 merges of `docs/real-pr-validation.md` the three loop
findings become unknown changes, and the findings fall from 71 to 68. The corpus's one loop, in
its `retry predicate` case, reads `attempts` and is still a retry, so the 18 goldens are unchanged.

## Output-affecting corrections (2026-10-31, boundary comparisons)

`SDW-RULE-BOUNDARY` made every changed comparison a `boundary_change` without reading its operator,
so identity and membership tests counted: of the 13 boundary findings in the merge-base run of
`docs/real-pr-validation.md`, two were boundaries. The condition rule had read operators from the
AST since 2026-10-05, but it counted every `==` and `!=`, and it asked whether any value its delta
showed compared, changed or not, so an unchanged `len(pending) >= STOP_AFTER_FAILURES_IN_A_ROW` made
a `recorder is not None` added beside it a boundary.

A boundary is what the category's obligations test: a value just below it, at it, and just above
it. An ordering has those, and so does an equality or inequality with a number written in the code,
signed or not, or with a `len()`: `count == 0`, `offset != -1`, `index == len(items)`. An equality
between other values picks one case out of many and orders nothing — `method == 'GET'`,
`ch.type == token.STAR`, `token == expected` — and identity and membership tests never were
boundaries. Both rules now read this from the AST operators and operands of the values the delta
changed. A comparison that is no boundary is classified the way a condition comparing none is: by
its authorization, validation, and retry terms, or as an `unknown_semantic_change` under the new
`SDW-RULE-UNKNOWN-COMPARISON`. A changed `if parent is None` is therefore one finding, where it was an
unknown condition beside a boundary comparison.

Both rules also read their keywords from the changed values and the symbol's name, no longer from
every value shown. That was harmless while the boundary check ran first and caught most changed
conditions; without it, an unchanged `row['valid']` made a `recorder is not None` added beside it a
validation guard, and an unchanged `owner in module.symbols`, where `owner` is the class a method
belongs to, an authorization one. Calls and assignments still read every value their delta shows,
the limit the 2026-10-19 entry records.

Two tests pinned the old reading. `test_a_comparison_redaction_erased_from_the_text_still_counts`
held the 2026-10-05 redaction fix on `token == expected`; it now holds it on `token == 0`, which
redaction displays as `token =[REDACTED] 0`, and `token == expected` is an unknown change. The
quoted-code case of `test_classification_reads_code_not_prose` expected a boundary from
`'boundary' in kinds(...)`, a membership test; it is an unknown change, and the case still pins
what it is for, that the quoted `limit` is no retry. One consequence is deliberate:
`user.role == 'admin'` was a boundary at impact 64, ahead of the rules that read names, and is an
authorization guard at 92. A delta built without a probe keeps the text scan, which counts every
equality.

Measured on every commit against its first parent, with the analyzer of `main` and of this change.
This repository's 111 pairs, one over the changed-line bound either way, hold 1,594 evidence
classifications, and 169 move: 152 from `boundary_change` and 9 from `retry_timeout_change` to
`unknown_semantic_change`; 5 from retry to boundary, where what changed were size limits, a batch
index, and a materiality threshold while the retry words sat in unchanged checks of a `deadline` or
of `attempts`; and 3 to `validation_change`, in functions named for validating or accepting.
`adaptive-policy-compilation`'s 541 pairs hold 3,186, and 86 move: 80 from boundary and 5 from
retry to unknown, and 1 to validation, again by its function's name. Findings fall from 1,434 to
1,353 and from 3,112 to 3,056, obligations from 764 to 672 and from 511 to 442, and no range's
highest risk rises; two fall.

On the 14 merges of `docs/real-pr-validation.md`, 16 of 90 classifications move from boundary to
unknown. The boundary findings fall from 13 to 2, a version gate and the truncation in
`_make_default_short_help`, both boundaries, and the findings from 78 to 71. Their unknown share
rises from 37% to 47%: what was called a boundary is now called what static analysis can tell of
it. The 18 corpus goldens are unchanged, since every comparison in them is an ordering.

## Anthropic requests carry no sampling parameters (2026-10-25)

SDK 2.0 of `anthropic` sends API version 2026-10-21 by default, and on it a Messages request that
carries `temperature`, `top_p`, or `top_k` returns HTTP 400 on every model. The adapter sent
`temperature` 0.1 through `extra_body` to the families that still honored it on 2023-06-01, so
under SDK 2.x every call to them would have failed and collapsed into deterministic fallback, the
failure mode recorded under *Anthropic request shaping is per model family*. CI could not show it:
the extra is absent from the development environment, so no test runs the SDK itself.

The value is no longer sent on any SDK release. Sending it only through releases before 2.0 would
make the same call sample differently depending on which SDK is installed, and pinning
`anthropic-version: 2023-06-01` on those calls would keep a second request shape alive for the
oldest models only, on a version the SDK no longer sends. Those families, Claude 4.6 and earlier,
now sample at their default temperature, 1.0, instead of 0.1. Their output is still
schema-constrained and checked against the evidence, and the default model, `claude-opus-5`, never
received the value.

Two newer families were shaped wrongly for thinking, with the same silent fallback. Claude Opus 5.5
rejects `{"type": "disabled"}` at every effort level, so it is sent no `thinking` parameter, like
Fable and Mythos. Claude Sonnet 5.5 rejects it too and is sent `{"type": "between_tools"}`, which
turns its thinking off and which no other family accepts. Claude Haiku 5.5 rejected only the 0.1
temperature.

The extra's floor rises from 0.40 to 0.77, the first release whose `messages.create` accepts
`output_config`; below it, every call raised `TypeError` before it was sent. All of this was
checked offline against a local stub server with releases 0.76.0, 0.77.0, 1.17.0, and 2.3.0,
recording the version header and request body each one sends. The deterministic analysis never
reaches the adapter, so no golden output, schema, taxonomy value, error code, or evidence ID
changes.

## Output-affecting corrections (2026-10-19, modules that are only a docstring)

An added module was a `symbol_added` finding whenever its diff had a hunk, even with nothing but a
docstring. Every package of `adaptive-policy-compilation` opens with an `__init__.py` that only
says what the package is for, and each was reported as "New behavior becomes reachable", a
medium-risk unknown change, beside the package's real functions. An empty `__init__.py` never was,
since its diff has no hunk.

An added module whose top-level code, without its definitions, is only a docstring, comments, or
nothing is now no change either. Its functions and classes are symbols of their own and are
reported as before. A removed one still is, since what imported it now fails, and so is an added
module that runs anything, an import included.

Measured on every commit against its first parent. On `adaptive-policy-compilation`, 16 findings
go, one per package's `__init__.py`, and no risk score or obligation count moves. Two of its
ranges at the 100-symbol bound each fit one more real symbol, `students/score.py`'s `on_test` and
`blind/score.py`'s `verdicts`, which the bound had cut. This repository's 102 pairs are unchanged,
and so is the 18-case corpus.

## Output-affecting corrections (2026-10-19, the GitHub Action's base revision)

The action's `base-ref` defaulted to `github.event.pull_request.base.sha`, and the analyzer
compares two trees as they are. That commit is the base branch as it stood when the pull request
opened, not where its head branched off, as Ruff found for its own change detection
(astral-sh/ruff#16857). Commits the base branch gained before the pull request opened read as
reverted by it, and once the head merged the base branch, the commits it brought in read as the
pull request's own. The skill passes a merge-base for the same reason; see the Claude Code plugin
entry.

Unless `base-ref` is set, a step now resolves the base as `git merge-base` of the base branch as
checked out, `refs/remotes/origin/<base>`, and the head. `fetch-depth: 0`, which the action
already requires, fetches every branch; if that ref is still missing, the event's base commit
stands in, which covers a base that moved on but not one merged into the head. An explicit
`base-ref` is compared as given, and an event without a pull request still fails asking for one.
`tests/contract/test_github_action.py` runs the step's own script on both histories, the fallback,
an explicit base, and the two failures. The analyzer is unchanged, and so is the 18-case corpus:
what changes is the range an action run reviews.

## Output-affecting corrections (2026-10-19, pooled candidates from several test files)

Behaviors that share an obligation pool their candidate tests, which are cut to five, and among
equal scores the cut went by path. On `adaptive-policy-compilation` `06cb75e..65f79f7`, the
`CODE_ROOTS` change shares its obligation with 37 findings of a new package. Every candidate
scored 0.60, so all five places went to `tests/test_escalations.py`, and the two tests reading
`CODE_ROOTS`, found by name since the entry below, never showed.

Among equal scores the test files now take turns: each file's first test in the old order, then
each file's second, and so on. A lower score still never comes before a higher one, and only
pooled lists are reordered. The range's obligation now shows three escalation tests and both
tests of `CODE_ROOTS`.

Measured on the same pairs as the entry below, against it. On `adaptive-policy-compilation`, 65
of 493 obligations show other tests and 18 only reorder them, and the distinct test files in
those 65 lists go from 100 to 187. On this repository, 184 of 726 show other tests and 37 reorder
them, with test files going from 490 to 723. No finding, score, or coverage status moves, and the
18-case corpus is unchanged.

## Output-affecting corrections (2026-10-19, tests that read a changed module variable)

A change to a module's top-level code has the symbol `<module>`, which no test can name, so its
candidates were only evidence about test files, a mirrored name or an import, shared by every test
in a file and shown as the file. On `adaptive-policy-compilation`, adding `"escalations"` to the
`CODE_ROOTS` tuple in `harness/provenance.py` got `tests/test_provenance.py` as a whole file,
although two of its tests read the tuple, `TestCodeDigest.test_does_not_include_the_tests` and
`TestEveryWriterRecordsEnvironment.test_no_JSON_writer_is_left_without_env`, and
`tests/test_writer_lists.py` holds a third.

The AST stage now records what each assignment writes to: the names it binds or unpacks into, or
the variable whose item or attribute it sets. A changed assignment delta carries the variables of
the assignments that differ, `CODE_ROOTS` alone where the delta shows `REPO`, `CODE_ROOTS`, and
`DIGEST_CHARS`. The mapper looks those variables up as it looks up a symbol's name. A test whose
body uses one as a whole identifier, or whose name spells it, has evidence of its own —
`changed module variable in bounded test body` (0.10) or `changed module variable in test name`
(0.20) — and is listed by name, while the rest of its file still stands as the file. As for a
symbol, a mention only adds to a test the file already ties to the change, so a test reading a
variable of the same name from another module is no candidate.

Measured on every commit against its first parent, comparing each finding's candidates. On
`adaptive-policy-compilation`, 41 module findings named the variables they changed; 31 gained 86
named tests, the three for `CODE_ROOTS` each time a package joined the tuple among them, and
obligation lists changed in 12 of 417 pairs. On this repository, 77 module findings named
variables and 31 gained 55 tests: `__version__` finds
`test_the_declared_version_matches_the_packaging_metadata`, `EXCLUSION_PHRASES` finds
`test_every_exclusion_reason_the_pipeline_emits_has_a_phrase`, and the scoring weights find
`test_every_risk_score_is_the_stated_combination_of_its_axes`. Five risk scores fell, each where a
module change without a candidate gained one, and obligation lists changed in 13 of 100 pairs. No
other finding's candidates moved, and the 18-case corpus is unchanged.

## Output-affecting corrections (2026-10-19, assignments named for state)

`SDW-RULE-STATE` made every changed assignment a `state_transition_change`, whatever it assigned.
On `adaptive-policy-compilation` `06cb75e..65f79f7`, adding `"escalations"` to the `CODE_ROOTS`
tuple in `harness/provenance.py` became a state transition at 86% confidence. The category's
impact of 78 made it the range's overall risk, 51 where every other finding scored 42, and its
three obligations led the brief: verify an allowed transition, reject an invalid one, and repeat
it, none of which a module constant has. The corpus never showed this, since its one assignment
case assigns a local named `state`.

An assignment is now a state transition only when what it writes to, or the symbol it is in, is
named for state: `state`, `status`, or `transition`, singular or plural, as whole words the way
the keyword rules split names, so `order_status` and `currentState` count. Any other is an
`unknown_semantic_change`, "An assigned value changed without enough local contract context",
on the footing of a condition no keyword explains: a 0.55 baseline and the assumption that
whether the value is state, configuration, or data is unavailable to static analysis. The words
come from a probe of the assignment's targets, built from the AST like the other probes, so
neither prose in the value nor a value that merely names state counts: `get_state()` reads state
and `RandomState(1)` makes a random generator, and neither moves one.

Measured on every commit against its first parent. `adaptive-policy-compilation`'s 417 pairs on
`origin/main` held 197 assignment classifications, all state transitions before; 194 are now
unknown changes and 3 stay, each on a word rather than a state machine: a `status` holding
`git status` output, a search's `_prefix_states`, and a verdict label named `state`. This
repository's 98 pairs, one of them over the changed-line bound either way, held 329; 310 move and
19 stay: 7 on the pipeline's `state`, 7 on coverage status, from `coverage_status` to the
`CoverageStatus` enum, 2 on the `status` field of `InterpreterResult`, and 3 on git's
`name_status`. No other classification moved, none of the moved ones was a state machine, and
every risk score that changed fell: in 36 and 43 pairs respectively, with obligation counts
changing in 47 and 50.

`06cb75e..65f79f7` now scores 42, and its four obligations become one. That obligation is the one
every unknown change of the range shares, so `tests/test_provenance.py`, the `CODE_ROOTS`
change's candidate at 0.50, is pooled with the escalation tests at 0.60 and cut by the
five-candidate cap — the pooling the merged-obligation entry below describes, not this rule.

A new corpus case, `module constant`, pins a module-level constant as an unknown change. The
other 17 goldens are unchanged, and precision and recall stay at 100%, now 16 of 16. One limit
remains: the words are the targets of every assignment the delta shows, so an unchanged
`state = ...` beside a changed `count = ...` still makes the change a state transition, as the
condition and call rules read every value they show.

## Output-affecting corrections (2026-10-14, tables of functions and tests that only load)

`_classify_condition` was led by `test_every_condition_site_records_its_probe`, which extracts
symbols and never classifies a delta, ahead of
`test_the_condition_rule_reads_comparisons_from_operators`. Both import `semantic_candidates`,
both share `condition` with the change, and both reached it the same way. `classify_delta` runs
each classifier of `CLASSIFIERS`, a module-level tuple, so no call names `_classify_condition`,
and the call graph reached it only through the module's top-level code, which names it in the
table. Loading the module reached it for every test importing it, and the order fell to names.

Two changes tell them apart. The graph follows a table of functions: code using a module-level
variable uses what the variable's value names without calling it — the items of a tuple, list,
set, or dict, the variables and imports it copies, and the arguments of a call in it, as
`partial(check, strict=True)` hands over `check` — so `classify_delta` reaches each classifier
through a call. What a call in the value calls is left out, because the call ran when the module
loaded: counted, `tuning_repo = JsonTuningRepository(path)` had every handler reading
`tuning_repo` call the class and its `__init__`, and handlers' tests took over the constructor's
list. A variable's annotation is left out too, as it names a type rather than a value. And among
equal scores and equally weighed shared words, a test reaching the symbol through calls — the
graph's callers, which never pass through a module's top-level code — comes before one that only
loads a module naming it, which may never run it.

That key comes after the shared words, not before them. Placed first, it put `meal-manager`'s
`dii_finalize` tests, which reach the `DishRepository` and `FridgeRepository` protocols through
functions annotated with them, ahead of `test_add_dish_dict` and the tests sharing the
protocols' words.

Measured: no score, reason, or risk score moves. `distiller` `main..skeleton` and
`meal-manager`'s `8894749` are unchanged. `v0.2.0..HEAD` over `src/**` changes the five tests
kept in 6 of 122 lists, all repository constructors: `JsonDishRepository.__init__` is led by
`test_dish_repo_restore_adds_back`, `JsonHistoryRepository.__init__` by
`test_history_corruption`, and `JsonFridgeRepository.__init__` keeps
`test_fridge_entries_grammar` and `test_fridge_mutations_preserve_expiry`, which make a
repository, in place of tests using the one the package makes on import. This repository's
`v0.3.0..2f3840a` reorders 13 of 157 lists and changes the five kept in 9 of them:
`_classify_condition` is led by `test_the_condition_rule_reads_comparisons_from_operators` in
each of its four categories, `verify_wheel._installed_script` by
`test_main_installs_only_after_both_archives_pass`, the other checks of `verify_wheel` keep the
tests reaching them through `main` in place of tests calling only another check, and
`_classify_symbol_lifecycle` trades the performance test that only runs the AST stage for tests
that build candidates. The 17-case corpus is unchanged.

## Output-affecting corrections (2026-10-14, weighing the shared words)

The words a test's name shares with a change ordered tests that reach it alike, each counting
once, so one generic word weighed as much as one that singles the change out:
`JsonDishRepository.__init__` was led by `test_atomic_write_json_cleans_up_on_failure`, sharing
`json`, ahead of `test_add_dish_dict`, sharing `dish`.

What makes `json` generic there is the change's neighbours: it is in the name of all five
repositories of `meal-manager`'s `repositories` package, and `dish` in one of them and its
protocol. Counted over the whole repository, the frequencies point the other way: `json` is in 4
test names and 59 symbols, `dish` in 34 and 75, so a frequency over tests or over every symbol
would have weighed `json` more. A shared word now weighs by an inverse document frequency over
the symbols of the modules in the changed file's directory that the call graph read,
`log((1 + symbols) / (1 + symbols naming the word))`: a word every neighbour names weighs
nothing, and without the graph every word still counts once.

Weighed so, a common verb that names a function weighed most, since symbols rarely share it
while test names, written as sentences, often do: `CallGraph._uses` was led by the mapper's tests
whose names say "uses". A function named by one word now adds no word to the subject, as the
name signal holds that such a word turns up in test names about anything; a class named by one,
a noun such as `Dish`, still does.

Measured: no score, reason, or risk score moves. On `meal-manager`'s `8894749` no list changes
which five tests it keeps, and `IngredientSessionStore._sweep_candidates` is led by
`test_dii_store_ttl_and_recovery`. `v0.2.0..HEAD` over `src/**` changes 6 of 122 lists:
`_sweep_candidates` is led by `test_dii_orphan_sweep_takes_the_oldest_backup`,
`JsonDishRepository.__init__` by `test_add_dish_dict`, and the alias, history, and tuning
repositories keep their own tests instead of the atomic-write ones. This repository's
`v0.3.0..2f3840a` changes 17 of 157 lists: `snapshot_symbol` and `SymbolSnapshot` are led by
the test of a snapshot without probes, `class_display` by the test of the class shell, and
`_classify_condition` by `test_every_condition_site_records_its_probe`, while `CallGraph._uses`
keeps the graph's tests. On `distiller` `main..skeleton`, `report.run` stops crediting
`test_evaluate_gets_its_options_as_run_args` for `run`. The 17-case corpus is unchanged.

## Output-affecting corrections (2026-10-14, order among tests reaching a change alike)

Candidates with equal scores are ordered by whether the test's body names the symbol, then by
path and name. Most tests that reach a change only through other calls score alike, an import
and a reach at 0.40, or a reach from another module at 0.35, and none names the symbol, so the
five kept were the first five paths and names among dozens: `meal-manager`'s
`_sweep_stale_temps` was led by `test_alias_repository`, and `DishRepository` by whichever
integration test sorted first. Category words had ordered them until the previous section, and
were measured as an order of their own and left out, because they describe a test's topic: they
put a session test first for `DishRepository`.

A test whose name or file shares words with what changed is likelier about it. The changed
symbol's subject is the words of its class, its function, and its module, a package's own for
an `__init__.py`, split at underscores and capitals, without words of two letters, a short list
of words that say nothing, and dunders or `<module>`: `JsonFridgeRepository.load_entries` in
`json_fridge.py` reads json, fridge, repository, load, and entries. Among equal scores, after a
test naming the symbol in its body, the test sharing more of those words with its name and its
file's comes first; category words break what is left, then path and name. The order changes
alone: no score, reason, or risk score.

Measured: no risk score moves on any range. On `meal-manager`'s `8894749`, 41 of 91 lists change
which five tests they keep and 20 first candidates change: `_apply_target_mode` is led by
`test_atomic_write_preserves_file_mode`, `_sweep_stale_temps` by
`test_atomic_write_sweeps_stale_temps`, `_merge_expiry` by
`test_merge_ingredient_alias_keeps_expiry`, `DataDirLock`'s methods by
`test_data_lock_configure_rejects_while_held`, `JsonTuningRepository.load` by
`test_online_weight_tuning`, and `finalize_session`'s error handling by
`test_dii_finalize_rollback` again. `v0.2.0..HEAD` over `src/**` changes 52 of 122 lists and 31
first candidates, `HistoryRepository` led by `test_list_cooking_history` and
`TuningRepository` by `test_online_weight_tuning`. One shared word still decides alone where
another would have been better: `JsonDishRepository.__init__` gets
`test_atomic_write_json_cleans_up_on_failure`, which shares json, before `test_add_dish_dict`,
which shares dish, and the category's words break that tie. This repository's `v0.3.0..2f3840a`
changes 92 of 157 lists and 62 first candidates, `_group_overflow` led by the test of a grouped
overflow obligation, `_mirrored` by the test of a file naming a module without its underscores,
and `build_test_index` by `test_test_index_batches_reads_and_honors_exclusions`. On `distiller`
`main..skeleton`, `report.run` is led by `test_report_gets_the_record_files`, and
`test_evaluate_gets_its_options_as_run_args` enters the five kept for `evaluate.run`. The
17-case corpus is unchanged.

## Output-affecting corrections (2026-10-14, category terminology and direct tests)

A test whose words match the change's category gains 0.10, "behavior-category terminology". The
words confirm a test tied to the change itself, and a test that reaches the symbol only from
another module had already stopped gaining them, because they describe whatever that test is
about. A test that imports the module and reaches the symbol through other calls still gained
them, and a test calling the symbol without such words could not catch up: a reach replaces a
mention, so a direct call and an indirect reach both score the import and the reach. On
`meal-manager`, the unit tests reaching `atomic_write_json` through a repository's `save`, whose
words were about errors, scored 0.50 in its error-handling list, and its own tests
`test_atomic_write_preserves_file_mode` and `test_atomic_write_sweeps_stale_temps`, at 0.40, fell
out of the five kept.

The words now count for a test tied to the change: named after the symbol or its module, calling
the symbol itself, or tied to it only by its file, as a mirrored or importing test file standing
for all of its tests is. A test calls the symbol itself when the call graph starts it there,
naming it in a module it imports, through a same-file helper too, or when it calls it as a method
on an instance of a class it makes or names itself, or reads from a module-level variable:
`repo = JsonFridgeRepository(path); repo.load_entries()`. A test that reaches the symbol
through other calls is about what it calls and gains nothing from its words.

The mention in a test's body was not used as the call, though it decides ties: it reads the
test's text, strings included, and a message saying "resolve to the same commit" or a path
ending in `__init__.py` kept the words for end-to-end tests over `CallGraph._resolve` and
`CallGraph.__init__`, above the graph's own tests. Calling a method on an instance whose class
the test reaches only deep inside what it calls is no direct call either: `.resolve()` on a path
had made the same tests call `_resolve`. Ordering the indirect tests by their words, without
scoring them, was measured and left out: it kept some first candidates the words had chosen, such
as `test_dii_finalize_rollback` for `finalize_session`'s error handling, and put a session test
before the dish test leading `DishRepository`, for the reason the words are not counted at all.

Measured: no risk score moves on any range, since no candidate crossed 0.60 by its words alone.
On `meal-manager`'s `8894749`, 18 of 91 lists change and 7 first candidates. `atomic_write_json`'s
error-handling list keeps both of its own tests; `load_entries` is still led by
`test_fridge_unreadable_file_degrades_quietly`, which calls it on a repository it makes;
`DataDirLock.__init__` stops being led by `test_calculate_score_basic` and
`update_fridge_inventory`'s `_fmt` by a cooking-history test, and `finalizer.commit` is led by its
unit test instead of an integration test. `v0.2.0..HEAD` over `src/**` changes 17 of 122 lists.
This repository's `v0.3.0..2f3840a` changes 63 of 157 lists and 39 first candidates, mostly to a
test that calls the symbol, as for `compare_symbol`, `score_risk`, `classify_delta`, and
`map_candidate_tests`, and otherwise among tests that reach it indirectly, now in the order of
their paths and names. `distiller` `main..skeleton` and the 17-case corpus are unchanged.

## Output-affecting corrections (2026-10-14, a package's `__init__.py`)

Candidate mapping named a changed file by its path, so a package's `__init__.py` was
`shop.__init__`. No test importing `shop` counted as importing it, a `test_init.py` file mirrored
every `__init__.py` in a matching directory, and the module never named a test, since `__init__`
reads as private. A package's `__init__.py` is now named like the package's own file, `shop.py`,
for the import, the mirrored name, and the module name in a test's name, and the repository's own
`__init__.py` is the root package, `""`.

Named so, the import rule that matches a module and the symbols imported from it,
`imported.startswith(f"{module}.")`, made importing any module of a package an import of its
`__init__.py`: the previous section measured that, and left it out. Python does run a package's
`__init__.py` before any of its modules, as loading a module runs what it imports, which no test
counts. So a test imports a package's `__init__.py` when the call graph locates one of its imports
there: the package itself, as `from shop import total` and the `meal-manager` tests' `.src` load
do, or a name the package binds, re-exports included; `src.repositories.json_fridge` locates in
its own module, and does not. Without a graph nothing imports a package's `__init__.py`, as before.

Measured: on `meal-manager`'s `8894749`, 14 of 91 lists change and 4 risk scores fall.
`test_register_wires_every_tool` is now a strong candidate for the plugin's `register`, at 0.60.
`atomic_write_json`'s own test becomes a strong one, its risk falling from 42 to 38, and the unit
tests that load `src` and write through it replace the dish tests reaching `_apply_target_mode`
from afar. The top-level code of `src`, `src/handlers`, and `src/repositories` gains the test
files that load each package, falling from 57 to 51. The overall falls from 57 to 56.
`v0.2.0..HEAD` over `src/**` changes 15 of 122 lists and also strengthens
`test_data_lock_configure_rejects_while_held` for `repositories.configure`, from 48 to 43. Among
tests that import and reach `atomic_write_json`, those whose words match a category still outrank
its direct tests in that category's list, as they would for any module. This repository's
`v0.3.0..2f3840a` changes one list, `ast_diff/__init__.py`'s top-level code gaining the test files
that import the package, from 57 to 51; `distiller` `main..skeleton` and the 17-case corpus are
unchanged. A first draft named the root `__init__.py` `""` without guarding the path it builds,
and a change to that file failed the analysis; the integration suite now covers it.

## Candidate tests that load their own package (2026-10-13)

`meal-manager`'s tests load the plugin package they live in by their directory's name:
`_PLUGIN_DIR = Path(__file__).resolve().parent`, then
`_pkg = importlib.import_module(_PLUGIN_DIR.name)`, and `test_register_wires_every_tool` calls
`_pkg.register(ctx, data_dir=...)`. The name is known only at run time, so the index dropped the
load, although it already resolved relative loads such as `.src.dish` against the same package.

The index now reads the name of the test file's own directory as the test's own package: the
`.name` or `os.path.basename` of `Path(__file__).parent`, `os.path.dirname(__file__)`, or the same
made absolute or resolved, through module-level variables that hold them, and `__package__`. That
package is the one the call graph would name the directory, `""` for a test at the repository's
root, which is the plugin's own `__init__.py` when it is a package. A module-level name is now a
constant whenever its value reads as one, assigned in order, and forgotten when assigned again
with anything else. The graph reads a dotted name that starts with a dot as relative to that root
package: `.register`, what `_pkg.register` resolves to, is a top-level module of that name if one
exists, and otherwise what the root `__init__.py` binds, here its `register`.

A test that imports a package does not count as importing its `__init__.py`, whose module name
keeps the `__init__`, so `test_register_wires_every_tool` reaches `register` from afar, at 0.55
with its name, rather than through an import, which would make it strong. Naming an
`__init__.py` by its package was measured and left out: importing any module below a package
then counts as importing the package, every test file importing one became a candidate for
changes to the package's top-level code, and integration tests with category terminology
outranked the unit tests of `atomic_write_json`, for four risk scores on `meal-manager`'s
`8894749` and one on this repository.

Measured: taking `meal-manager`'s `register` as changed, its candidate goes from none to
`test_register_wires_every_tool`. `meal-manager`'s `8894749` and `v0.2.0..HEAD` over `src/**`
are unchanged, because that test is the only one to load the package, and it reaches the same
code through `_repos_mod.configure` and `_handlers_pkg.iter_tools`. `distiller` `main..skeleton`,
this repository's `v0.3.0..2f3840a` — the range the previous sections measured, now that `main`
exceeds the 3,000 changed-line bound — and the 17-case corpus are unchanged.

## Output-affecting corrections (2026-10-13, instances a test holds)

A test that reaches a class may hold an instance of it and reaches the methods it calls on one by
name. Reaching a class counted any path, loading a module included, so a module that makes an
instance on import handed one to every test that loads it: once `meal-manager`'s tests related to
its modules, each of the 81 integration tests importing `dii` held the session store that
`dii/__init__.py` makes, and `.get` on a dictionary in `test_add_dish_with_instructions` reached
`IngredientSessionStore.get` and the session parsing behind it.

A test now holds an instance of a class it reaches through calls that load no module, which
`CallGraph.callers` follows, or of a module-level variable it reads, by a name its file binds or a
chain rooted at one: `_dii_mod._store` holds what `dii/__init__.py` assigns it. Production code is
followed as before; a function that calls `_store.get()` still knows its variable. For those chains
the index records each test's attribute chains, with its same-file helpers', and what the file's
`import` statements bind beside what it loads by name, so `_repos_mod.JsonFridgeRepository(...)`
starts the test from the class `src/repositories/__init__.py` re-exports.

Measured: on `meal-manager`'s `8894749`, 19 of 91 lists swap 44 candidates and 2 first candidates
change, with no risk score moving: the session helpers are reached by the `dii` tests instead of
the dish tests, `JsonTuningRepository.load` by the tests that register cooked meals instead of the
`dii` ones, and `tuning.validate_state` by the shopping-list test, whose handler loads the tuning,
instead of `test_edit_dish_empty_rejected`. `v0.2.0..HEAD` over `src/**` swaps 29 candidates in 14
lists. This repository's `v0.3.0..main`, `distiller` `main..skeleton`, and the 17-case corpus are
unchanged.

## Candidate tests that load modules with `importlib` (2026-10-13)

`meal-manager`'s tests run as scripts from the plugin's directory, so they cannot import its
package by name, and load every module with `importlib`:
`_dish_mod = importlib.import_module(".src.dish", _PLUGIN_DIR.name)`, then `Dish = _dish_mod.Dish`,
and `_load_handler("add_dish")`, a helper that loads `f".src.handlers.{module_suffix}"` and returns
its `HANDLER`. The index read only `import` statements, so none of its tests related to any
module, and the graph had no test to follow.

The index now reads `importlib.import_module` calls, written either way, whose name the file
writes out: a literal, a module-level string constant, or an f-string or concatenation of those,
followed 16 levels deep. A same-file function that loads a name built from its parameters is
evaluated at each call that passes them written out, and a name known only when the test runs
loads nothing the index can tell. A relative name resolves against the package the call names,
or, when that too is known only at run time, against the test file's own package, the one
`Path(__file__).parent` names. The file's assignments bind names to what they load:
`dish_mod` to `src.dish`, `Dish = dish_mod.Dish` to `src.dish.Dish`, and `add_dish` to what the
helper returns, `src.handlers.add_dish.HANDLER`. A test that uses such a name starts from its
symbol, as it starts from what it names in a module it imports.

Each test used to import everything its file imports anywhere, so two of `meal-manager`'s 83
integration tests loading `dii.store` and `dii.session` inside their bodies made all 83 import
them, and `.get` on a dictionary in any of them reached `IngredientSessionStore.get`. An import
inside a test function, a statement or a load, now belongs to that test; what the file imports
outside test functions, helpers included, still belongs to every test in it.

Measured: on `meal-manager`'s `8894749`, 83 of 91 candidate lists change and 60 findings gain
their first candidates; 323 candidates are added and 1 removed, displaced from the five kept for
`register_cooked_meal`'s `HANDLER` by the tests named after the handler, which now import and reach
it, at 0.85 instead of 0.45. 83 risk scores fall, most by five or six points and eleven by eleven
or twelve, where a finding with no candidate gains a strong one; the overall falls from 62 to 57,
and three findings go from high to medium. `v0.2.0..HEAD` over `src/**` changes 108 of 122
lists, 83 gaining their first candidates, and 106 risk scores fall, the overall from 62 to 57.
Keeping imports to their test alone accounts for 14 and 21 of those lists, which swap 40 and 67
candidates: `session.from_dict` stops being led by `Dish.from_dict`'s tests. This repository's
`v0.3.0..main` changes 2 lists, which swap 3 candidates among tests that imported `path_policy`
inside other tests' bodies, and no risk score; `distiller` `main..skeleton` and the 17-case corpus
are unchanged.

## Output-affecting corrections (2026-10-13, attributes of `self`)

A class's members know whatever any of them knows, so that `self.cart.total()` in one method
reaches what `self.cart = Cart()` in `__init__` holds, and an attribute any member reads was
looked up on every class so known. Once `from .. import data_lock` resolved, each of
`meal-manager`'s repositories knew the `DataDirLock` it keeps as `self.lock`, and every
`self.path` they read, their own data file, reached the lock's `path` property: 115 symbols
reached it, where 34 had before the lock resolved.

An attribute read directly on a method's own instance or class — its first parameter, `self` or
`cls`, unless it is a static method — names a member of that class or of a class it inherits from,
never of another class it knows: Python finds it there, or in the instance's own attributes, which
are not methods. Module references now record those attributes apart, and the call graph looks
them up only along the class's bases, still following what the methods they reach return, so
`self.key().turn()` reaches what an inherited `key` returns. Every other attribute is looked up as
before: `self.lock.path` reads `path` on whatever `self.lock` holds, the lock included.

Measured over `meal-manager`'s head with every module read, the graph loses those 19 edges, from
each repository method to `DataDirLock.path`, and gains none: the property is reached from 46
symbols, among them the modules that now load the lock, the repositories' `configure`, and the
plugin's `register`. This repository's graph keeps all of its 1,214 edges. Candidate tests and risk scores are unchanged on
`distiller` `main..skeleton`, on `meal-manager` (`8894749`, and `v0.2.0..HEAD` over `src/**`), on
this repository's `v0.3.0..main`, and on the 17-case corpus.

## Output-affecting corrections (2026-10-13, a `src` package)

The call graph names a module as code imports it, and drops a leading `src` or `lib`, the
directory a `src` layout keeps its packages in: `src/distiller/cli.py` is `distiller.cli`.
`meal-manager`'s `src` is a package itself, with an `__init__.py`, which the plugin's own
`__init__.py` imports as `.src`. Its modules were named without `src`, so `src/__init__.py` was
`""`, a name the plugin's `__init__.py` held first, and `from .. import data_lock` in
`src/repositories/__init__.py`, which climbs to `src`, bound `data_lock` to nothing the graph
could find. The lock that `src/filelock.py` makes and `src/__init__.py` re-exports stayed out of
reach, and so did every call on it.

A `src` or `lib` with an `__init__.py` now keeps its name, in the modules' names and in the
packages their relative imports resolve against: `src/dish.py` is `src.dish`. Its modules are also
found by their names without it, after every other name, as code that puts `src` on its path
imports them, so no lookup that resolved before stops resolving. A `src` layout, without an
`__init__.py` in `src`, is named as before.

Measured on `meal-manager`'s head with every module read: the graph gains 40 edges and loses none.
`DataDirLock.configure` is reached from the plugin's `register` and the repositories' `configure`
instead of from nothing, and the lock's locking methods from ten more symbols each. Candidate
tests and risk scores are unchanged on `meal-manager` (`8894749`, and `v0.2.0..HEAD` over
`src/**`), whose tests load modules with `importlib`, on `distiller` `main..skeleton` and this
repository's `v0.3.0..main`, which have no `src` package, and on the 17-case corpus.

## Candidate tests through imported instances (2026-10-13)

A call on an instance was followed through the classes the calling code knows, and code knew an
instance another module holds only by its class. `meal-manager`'s `repositories/__init__.py` makes
one repository of each kind on import, `dish_repo: DishRepository = JsonDishRepository(path)`, and
every handler imports one and calls `dish_repo.load()`. A module-level variable is no symbol, so
neither the import nor the call resolved, and no handler reached a repository method.

Module references now record each module-level variable, to what its assignments put in it and
what its annotation names. What a value is, not every name it mentions: the class or function a
call calls, the name or chain it reads, and the items a container, a conditional, or a
comprehension holds, so `JsonDishRepository(path)` is a repository whatever `path` is, and
`dish_repo.load()` is what `load` returns. Assignments inside a module-level `if`, `try`, or
`with` count. A variable holds the classes such a value makes, what a function it calls is
annotated to return, what another variable it copies holds, and what a method called on one
returns. A symbol knows what the variables it uses hold, its own module's or ones it imports,
through re-exporting packages like any other name, and through chains such as
`stores.pantry.load()`.

This replaces a rule of the previous section: every symbol of a module knew what the module's
top-level code made, whether it used it or not, and now knows only what the variables it uses
hold. An attribute also stopped resolving to a name an import binds, since `order.Cart` reads
`order`, not the `Cart` imported beside it. Neither removed a single edge from the call graphs of
this repository or `meal-manager`.

Measured over `meal-manager`'s head with every module read, methods reached by some symbol go from
69 to 96 of 105, and the graph gains 127 edges and loses none: `JsonDishRepository.load` is reached
from 14 symbols instead of 3, and `JsonHistoryRepository.append_event` from `register_cooked_meal`
instead of from none. Its candidate tests do not change (`8894749`, and `v0.2.0..HEAD` over
`src/**`), because its tests load modules with `importlib`. `distiller` `main..skeleton` and this
repository's `v0.3.0..main` have no module-level instance of their own classes: their candidates,
risk scores, and graph edges are unchanged, and so is the pipeline's time. The 17-case corpus has
no test file and is unchanged.

## Candidate tests through calls on instances (2026-10-13)

The call graph followed a use only through a name it could resolve: one of the module's own
symbols, or one an import binds. `cart = Cart(); cart.total()` resolved `Cart` through the import
and stopped at `cart.total`, since `cart` is a local variable, so a method of a class from another
module was reached only by tests that imported its module and named the method.

The graph now records which symbols are classes, the bases each class names, the names in each
function's return annotation, and which of the names a symbol uses are attributes. A symbol knows
the classes it uses, wherever they live — making one, annotating with it, inheriting from it — and
those the functions it calls are annotated to return. An instance holds what its class inherits
and the instances its class body names, as a dataclass's fields do. A class's members know the
class and whatever any of them knows, since `self.cart = Cart()` in `__init__` holds what
`self.cart.total()` calls in another method, and every symbol of a module knows what the module's
top-level code knows, which covers a module-level instance. An attribute the symbol uses reaches
the method of that name on each class it so knows, and what that method returns is known in turn.
Only attributes count, as a method is called on an instance: a first version read every name, and
local variables named `ordered` reached `LineRange.ordered`.

Overrides are not followed down: a call on an object known as a `Cart` reaches `Cart.total`, not
a subclass's `total`, unless the subclass itself is known. Following every override, as class
hierarchy analysis does, would credit a test of one subclass with all of its siblings. A
`Protocol` is matched by structure rather than inheritance, so a call through one, as
`meal-manager`'s handlers make on their repositories, reaches only the protocol's stub, and the
graph does not see the methods a base class outside the repository calls by name, such as
`ast.NodeVisitor` calling `visit_Call`.

A test is followed the same way, one level deep: a test that reaches a class through its calls —
`api.make_invoice()` makes one — and uses a method's name as an attribute reaches the method, or
the one the class inherits, but what that method returns is not followed further. A test also starts from what it imports through a re-exporting
package, if it uses the name, since every test of the file shares the import: `from shop import
Cart` names the class in `shop/cart.py`. That needed import names as written. The index casefolded
them, and the graph located `shop.Cart` as the module `shop/cart.py`, which Python's
case-sensitive imports never do; both keep the case now, and matching a changed module by name
still folds it.

The classes a symbol knows are computed per symbol, as a closure over what instances hold and what
the methods it calls return. A first version repeated a pass over the whole graph until nothing
changed, one pass per link of a chain of methods each returning the next class: such a chain
across 500 modules, the graph's bound, took 57 seconds, and takes 0.6 now. The performance suite
covers it.

Measured: `distiller` `main..skeleton` and `meal-manager` (`8894749`, and `v0.2.0..HEAD` over
`src/**`) are unchanged: `distiller`'s one class has no methods, and `meal-manager`'s tests load
its modules with `importlib`, which a static graph cannot follow. This repository's `v0.3.0..main` changes 14
of 156 lists and one risk score: `StructuralDelta` falls five points, its first candidate now
`test_extracts_required_structural_delta_classes`, which reaches it through `analyze_ast`
imported from `ast_diff/__init__.py`. Thirteen of the fourteen come from imports followed through
re-exporting packages. The other comes from calls on instances, and is not better: three tests in
`tests/security` that reach `CoverageMap.status_for_lines` through `service` tie at 0.40 with the
map's own tests and precede them by path. Taking each of this repository's 94 methods as changed,
with up to 25 candidates, 70 have candidates instead of 68 — `ChangedFile.as_revision_pair`, which
`service` calls on each file of what `collect_diff` returns, gains its first — and the candidates
grow from 1,187 to 1,424, those reached only from afar from 75 to 227. The pipeline over this
repository takes the same 1.4 seconds. The 17-case corpus has no test file and is unchanged.

## Output-affecting corrections (2026-10-13, direct calls)

A mention of a changed symbol in a test's body and a reach through the test's calls were meant
as one piece of evidence, that the test exercises the symbol: a reach was "worth 0.10 like a body
mention and not added on top of one". Raising a reach from an imported module to 0.15, so that it
ranks above a reach only from afar, left two inversions. A test calling the symbol directly both
names and reaches it, and kept the mention, so it scored below the tests reaching the symbol
through other calls: `test_line_sets_are_judged_like_ranges`, which calls
`CoverageMap.status_for_lines`, was not among its five candidates. And a reach from afar, 0.35,
did add to a mention, so a test that never imports the module could outrank one that does and
calls the symbol. Following calls on instances, which a test makes by naming the method, would
have made that common.

A reach now replaces the mention wherever both hold. Adding the two instead would reward a direct
call more, on weights tuned for evidence that does not stack; measured, it moved 32 risk scores on
this repository's `v0.3.0..main` rather than 15. A direct caller then ties with the tests reaching the
symbol through other calls, and alphabetical order still left it out, so among equal scores a
test whose body names the symbol ranks first. A mention still scores 0.10 for a test the graph
does not show reaching the symbol.

Measured: on `distiller` `main..skeleton`, 5 of 11 lists change. `RunArgs` falls four points, its
named test now 0.60, `cli.main` is led by the test that calls it, and the test that runs
`python -m distiller` no longer leads `evaluate.run` and `report.run`, since the mention it scored
was `subprocess.run`. `meal-manager` (`8894749`, and `v0.2.0..HEAD` over `src/**`) is unchanged.
This repository's `v0.3.0..main` changes 80 of 156 lists and the first candidate of 43, mostly to
a test that calls the symbol: `build_call_graph` is led by a test of `test_call_graph.py` instead
of an end-to-end test of the Claude Code skill, and `CallGraph.resolve` by a test that builds a
graph instead of a `service` test whose message says "resolve to the same commit". 15 risk scores
fall four or five points, each because a test named after the symbol, importing its module, and
calling it became a strong candidate. The 17-case corpus has no test file and is unchanged.

## Candidate tests through other modules' calls (2026-10-13)

Reach stopped at the module a test imported. A test of `distiller`'s `cli.main` reached
`_parser` but not `messages.unexpected_failure`, which `main` calls, and a helper changed beneath
an unchanged module could not count a test reaching it through that module, because only
changed files were read.

`call_graph.py` now reads modules at the head revision: the ones tests import and the changed
ones first, then whatever their imports name, breadth first, until 500 modules, 8 MiB, or five
seconds, each under the AST stage's parse budgets. It keeps, for every symbol, the names and the
attribute chains rooted at a name that its code uses, and for every module what each name its
imports bind stands for, relative imports resolved against the package. A use reaches a symbol
in its own module by name, as before, and one in another module only through an import:
`messages.unexpected_failure` resolves through `from distiller import messages`, and a package
that re-exports a name, as `ast_diff/__init__.py` does, is followed to its definition. A name
that no import binds is not resolved to another module, so `store.get(...)` on some object
never reaches a `get` function the module happens to import. Loading a module loads what it
imports, so their top-level code is reached too, and a test starts from the modules it imports
and the `__main__.py` it runs. The references the previous section had the AST stage record
moved here, which reads changed and unchanged modules alike.

A first version scored a test that reaches a symbol only through other modules 0.35, on top of
the package import and category terminology. On this repository's `v0.3.0..main` that made
end-to-end tests strong candidates for nearly everything — `service.analyze` calls into every
stage, and static reach takes every branch — and moved 70 risk scores, so a test of the MCP
transport became the first candidate for `obligations._group_overflow`. Call distance did not
separate them: integration tests calling `analyze` are two calls from it. What did was weight.
Reaching a module through another is what importing its package could only suggest, so the
package import no longer adds to such a test, and category terminology, which describes what the
distant test is about rather than the change, neither. Such a test scores 0.35, a candidate but
never a strong one alone. Reaching the symbol from a module the test imports now scores 0.15
instead of 0.10, so an import plus that reach, 0.40, ranks above a test that only reaches it from
afar.

The graph's bounds matter twice. A module that does not parse, one past a bound, and a slow
repository leave the graph incomplete, with a warning, and an incomplete graph rules no private
helper untested, since the reach it lacks could be the one that tests it. It never stops a reach
it did find from counting.

Measured: on `distiller` `main..skeleton`, `unexpected_failure` gains every test of `cli.py` at
0.35, its own test reaching 0.55 with its name, and `evaluate.run` and `report.run` gain the test
that runs `python -m distiller`; no risk score changes. `meal-manager` (`8894749`, and
`v0.2.0..HEAD` over `src/**`) is unchanged. This repository's `v0.3.0..main` changes 121 of 156
candidate lists, mostly adding tests that reach a symbol from afar below the ones that reach it
from its module, and two risk scores: `SymbolReferences` gains its first candidates, and
`authorized_roots`, whose tests are named after it and reach it, becomes a strong candidate. The
pipeline over this repository takes 0.2 to 0.4 seconds longer. The 17-case corpus has no test file
and is unchanged.

## Candidate tests through a module's own calls (2026-10-13)

Once file-level evidence stood as the test file, a helper no test names, such as `distiller`'s
`_parser` or `pr_number`, got `tests/test_cli.py` as its candidate, and so did a helper nothing
calls. The test gap could not tell them apart, nor could a reader.

The AST stage now records, for each symbol of a changed file's head revision, the names its code
uses — references rather than calls, because `type=pr_number` hands a function to argparse and
`{"x": _handle_x}` to a dispatcher, which call it later. For every test that file-level evidence
relates to the module — a configured mapping, a mirrored name, a direct import, or a `python -m` run
— the mapper takes the names the test uses, with those of the same file's helpers and fixtures it
names (`run_args_from(...)` calls `cli.main`), and follows them through the module: a test reaches
whatever it names, whatever that names in turn, the protocol methods of a class it reaches, and the
module's top-level code, which loading runs. Reaching a symbol is per-test evidence, "changed symbol
reached through calls", worth 0.10 like a body mention and not added on top of one. Loading a module
is not counted again for its `<module>` symbol, since the import or the run already is.

A private, undecorated helper is called only through its own module. When tests relate to the module
and none reaches or names it, neither their file nor a test named after the module is evidence that
it is tested, and only a configured mapping still counts: such a helper has no candidate. A public
function may be called from elsewhere and a decorator may register a helper with something that
calls it, so both keep the file. Without any test related to the module that way, nothing is ruled
unreached: `meal-manager` loads its handlers with `importlib`, and its tests named after a handler
stay candidates.

Static reach over-approximates: a name shared by unrelated symbols counts for all of them, and
a branch a test never takes counts as reached. It cannot see dynamic dispatch, which is why only
private, undecorated helpers are ever ruled out.

Measured: on `distiller` `main..skeleton`, `_parser`, `_run_command`, and `pr_number` gain the
tests that reach them, at 0.60, and fall four or five points; 7 of 11 lists change and the overall
risk stays 42. On a scratch copy of that branch with an unused `_describe` helper added to
`cli.py`, `_describe` and `_parser` had both scored 40 with `tests/test_cli.py`; now `_describe` has
its own obligation reading "none (no_candidate_found)", at 46, and `_parser` scores 35.
`meal-manager` (`8894749`, and `v0.2.0..HEAD` over `src/**`) is unchanged. This repository's
`v0.3.0..main` changes 92 of 152 lists, and 24 private helpers reached through their module's
public functions, such as `mcp_server._dispatch` through `McpServer.handle`, gain their first
candidate and fall six or seven points. No changed private helper in these ranges is unreached,
so none loses its candidates. The 17-case corpus has no test file and is unchanged.

## Output-affecting corrections (2026-10-13, added and removed symbols)

Every added or removed symbol read "A callable or structural symbol was added without a reliable
semantic match." with "Callers or observable behavior may change; the intended compatibility
contract needs review." That describes a rename or move the matcher could not correlate, which is
what the ambiguous near-match case is. For the rest it was wrong twice: added code, a whole new
file's included, has nothing to match and no earlier callers. On `distiller` `main..skeleton`,
where all eleven findings are new code, it read as eleven failed renames. An added symbol now
reads "A callable or structural symbol was added." with "New behavior becomes reachable; its
intended contract needs characterizing tests.", and a removed one "A callable or structural
symbol was removed." with "Callers that still use it may fail or change behavior; the intended
compatibility contract needs review." The ambiguous case keeps its wording, its two assumptions,
and its rule ID. Each other case keeps one assumption and its 0.58 baseline, so no confidence
moves.

Their evidence showed the snapshot's signature, which is what comparisons read: a callable's
parameters, but `bases(...)` for a class and `module` for a module. A snapshot now also carries a
display text for these two deltas only. A class shows its decorators by name, its bases and
keywords, and up to 20 fields, as `@dataclass class RunArgs: pr: int, head: str, …`, and a module
its first five top-level statements after any docstring, one per line. A callable's display is
its signature, and the signature itself is unchanged.

Measured: no score, confidence, or obligation changes. `distiller` rewords its eleven findings,
and `__main__` and `RunArgs` now show their code. `meal-manager` rewords 14 of 91 findings on
`8894749` and 24 of 122 on `v0.2.0..HEAD` over `src/**`, and this repository 43 of 149 on
`v0.3.0..main`. One, two, and six class excerpts change, as `bases(TimeoutError)` becoming
`class DataLockTimeout(TimeoutError)`. The 17-case corpus has no added or removed symbol and is
unchanged.

## Output-affecting corrections (2026-10-13, running without a model)

The CLI's `--no-llm`, a CLI without a provider, and the Claude Code server run without a model by
design; the server never has one. Every such result still warned "No inference model was
provided; returned deterministic fallback findings." and listed "LLM interpretation was
unavailable; deterministic fallback was used." among its limitations. The interpreter's own
comment already called this "not necessarily a failure", but read in a brief it was one: a
Claude Code session reviewing `distiller` reported that the tool had fallen back to a degraded
mode.

No model being supplied is no longer a warning, and its limitation now reads "No model
interpreted the findings; each comes from a deterministic structural rule." A model that was
called and produced nothing usable is a fallback, and keeps the warning of its failed batches
and the old limitation. The `deterministic_fallback` origin and `deterministic_mode` keep their
values, which the README documents for runs without a provider; only the prose changes. When the
CLI cannot load a provider, it still says why on stderr.

The sixteen evaluation goldens with findings lose the warning and carry the new limitation;
nothing else in them changes, nor does any finding, score, or obligation.

## Output-affecting corrections (2026-10-13, pooled candidate reasons)

An obligation that stands for several findings pools their candidate tests. For a test more than
one of them matched, it kept the best score but the union of every match's reasons, so the
reasons stopped explaining the score. On `distiller` `main..skeleton`,
`test_an_unexpected_failure_is_one_line_that_names_only_its_class` showed 0.60 with five reasons
worth 0.95, drawn from its matches for `cli.main` and for `messages.unexpected_failure`. A pooled
test now keeps its best match whole, reasons included, and on a tie the first one pooled.

Measured: `distiller`'s two such candidates now add up, and `meal-manager` and this repository's
`v0.3.0..main` had none. No candidate list, score, or risk changes.

## Output-affecting corrections (2026-10-13, file-level candidates)

A mirrored file name, an import, a configured mapping, a `python -m` run, and a package import
are evidence about a test file: every test in it has the same. On `distiller` a mirrored name
plus an import scored 0.50 for each of `test_cli.py`'s eight tests and every symbol of `cli.py`,
so a helper that no test names, such as `_parser` or `pr_number`, got the first five of those
tests in alphabetical order, as five pieces of evidence. A function no test reaches would have
got the same five.

Counting those signals once instead of summing them was measured and rejected: `_parser`,
`_run_command`, and `pr_number` lost every candidate, and so did `__main__`, whose mirrored name
and run are both evidence about its file, although `test_cli.py` exercises the helpers through
`main`. Their test gap would have read as no test at all. So the scores stay and the
presentation changes. A test with evidence of its own — the changed symbol or module named in
its name or body — is listed as before. The other tests that qualify are grouped by file. A file
with more than one stands as a single candidate with the symbol `<module>`, the best of their
scores, and that test's reasons, and the brief shows it as the file. A file with one such test
still names it, which keeps `__main__`'s `test_python_m_distiller_exits_with_what_main_returns`.

This does not tell a tested helper from an untested one in the same module: both get the file.
That needs to know which functions the tests reach through the module's own calls, which the
mapper does not compute.

Measured: no score or risk changes anywhere. `distiller` changes 6 of 11 candidate lists, and
`_parser`, `_run_command`, and `pr_number` now have only `tests/test_cli.py`; its one obligation
shows the same five tests, which outrank the file. `meal-manager` is unchanged. In this
repository's `v0.3.0..main` 50 of 147 findings gain a whole-file entry, and two obligations
change: four of the five candidates of the `authorization_change` in
`semantic_candidates._classify_condition` were tests of `test_candidate_mapping.py`, chosen
alphabetically, and it now lists three files and two single tests. The 17-case corpus is
unchanged.

## Output-affecting corrections (2026-10-13, package imports)

Candidate mapping counted a test as importing the changed module when it imported any package
above it: `from distiller import cli` records `distiller`, so the test also imported every other
module of `distiller`, at 0.25 as "direct module or symbol import". A package import reaches one
of its modules only if something along the way imports it, which the rule could not tell. With
category terminology's 0.10 the two reached the threshold: on this repository's `v0.3.0..main`,
`test_the_risk_formula_in_the_skill_reproduces_every_score` was a candidate for twelve symbols
of `mcp_server.py` and for `ast_diff/compare.py`, and other scripts' tests for
`scripts/verify_wheel.py`.

Dropping the rule would have cost `distiller` a real candidate:
`test_an_unexpected_failure_is_one_line_that_names_only_its_class` imports `cli`, which imports
`messages`. A package import is now its own signal, "changed module's package imported", at
0.15 — enough to confirm a test whose name spells the changed symbol (0.35), not enough with
terminology or a body mention alone (0.25) — and it is not added on top of a direct import of
the module.

Measured: `distiller` keeps every candidate, `unexpected_failure`'s at 0.35 instead of 0.45
under the new reason. `meal-manager` (`8894749`, and `v0.2.0..HEAD` over `src/**`) is unchanged.
This repository's `v0.3.0..main` changes 118 of 147 candidate lists. 28 findings lose every
candidate, all of them a package import plus terminology, and score six or seven points higher;
elsewhere the dropped matches make room for tests of the changed module itself, so
`snapshot_symbol` now lists the probe tests of `extract.py` instead of LLM batching and MCP
tests. The 17-case corpus is unchanged.

## Output-affecting corrections (2026-10-13, `__main__` modules)

A package's `__main__.py` has no test that imports it: its tests run the package as a program.
Candidate mapping saw neither. Mirroring compared the file's stem, `__main__`, with a test
file's, `main`, and only imports counted as a structural relation, so on `distiller`
`main..skeleton` the changed `__main__.py` had no candidate and, at 49/100, was the riskiest
finding — while `tests/test_main.py` runs exactly `python -P -m distiller`.

A test file now names a module without the underscores that make it private or special, so
`test_main.py` mirrors `__main__.py` and `test_common.py` mirrors `_common.py`. The test index
also records the modules a test file runs as a program: `"-m"` followed by a module name in a
list or tuple, `-m pkg` inside a string, and `runpy.run_module("pkg")`, collected once per file
as imports are, so a command built at module level counts. A run of `pkg` relates the file's
tests to `pkg/__main__.py` as an import would, for 0.25. A first version related a run of any
module to it, and on this repository's `v0.3.0..main` the end-to-end MCP tests, which run
`python -m semantic_diff_weaver.mcp_server`, rose to 0.50 for every symbol of `mcp_server.py`
and displaced more specific tests in 19 lists. Running a module other than `__main__` is as
coarse as importing it, which is already counted, so only `__main__.py` gets the signal.

Measured: on `distiller`, `__main__` gains `test_python_m_distiller_exits_with_what_main_returns`
at 0.50 and falls from 49 to 42, which is now the overall risk. `meal-manager` (`8894749`, and
`v0.2.0..HEAD` over `src/**`), this repository's `v0.3.0..main`, and the 17-case corpus are
unchanged.

## Output-affecting corrections (2026-10-13, symbol names in tests)

Candidate mapping matched a changed symbol against the single words of a test's name and body:
each identifier was kept together with its underscore-separated words. A compound name was never
among a test name's words, so `pr_number` could not match `test_pr_number_rejects_zero`, nor
`messages.unexpected_failure` the `distiller` test named
`test_an_unexpected_failure_is_one_line_that_names_only_its_class`. A single word matched too much:
`report.run` found `run` in the name and body of `test_evaluate_gets_its_options_as_run_args` and
ranked that test of another module first. The body was read from the whole unparsed function, so
its `def` line put every word of the test's name in its body too, and a name match always scored
the body's 0.10 as well.

A symbol's name now matches a test name as whole words in sequence, as a module's already did:
`RunArgs` and `_run_args` both read as `run_args`. A body is read by whole identifiers, so
`run_args_from` is not `run`, and a test's own name is one identifier rather than its words. A
single word turns up in test names about something else, so it names the symbol only in a test
whose body uses it. Two first versions were wrong. Exact identifiers lost this repository's tests
that call `_serve(...)` and `_analyze(...)`, private wrappers of the changed `serve` and
`analyze`, so a leading or trailing underscore is ignored. Ignoring it everywhere made `__init__`
read as `init`, which matched `test_dii_init_resolves_aliases` to five constructors in
`meal-manager`, so a dunder stays whole and no test name names it. Category terminology still
reads words.

Measured: `distiller` `main..skeleton` changes 5 of 11 candidate lists.
`messages.unexpected_failure` gains the test named after it and falls from 49 to 42; `_run_args`
and `RunArgs` find `test_evaluate_gets_its_options_as_run_args` by name, and `report.run` no
longer proposes it. `meal-manager` `8894749` changes 8 of 91 lists. `atomic_write_json`,
`validate_state`, and `from_dict` gain their first candidates, six risk scores fall by six or
seven points, and `atomic_write_json`'s side-effect finding moves from `high` to `medium`.
`JsonTuningRepository.load` loses its one candidate, a test of another repository's `load`, and
rises from 46 to 52. `v0.2.0..HEAD` over `src/**` moves the same seven scores. This repository's
`v0.3.0..main` changes 16 of 142 lists, 14 of them in their first candidate, mostly to the test
named after the symbol — `test_counts_for_an_unmatched_file_are_zero` for
`CoverageMap.counts_for` — and one score. A generic word still finds unrelated tests:
`mcp_server._error` now ranks tests whose names say `error` and whose bodies read an `"error"`
key, a configuration test among them. The 17-case corpus has no test file and is unchanged.

## Output-affecting corrections (2026-10-13, merged obligations)

Equivalent obligations merged by normalized Given/When/Then, as the plan-conformance closure
below records, but a scenario template names no symbol, so equivalence reduced to "same
category". Every behavior of a category then shared its obligations. Their candidate tests were
pooled and cut to five, and the static status was `candidate_exists_unverified` once any of them
had a candidate. A behavior with no candidate was listed under another's tests, and the brief,
which shows a finding's label but not its test gap, gave no other way to tell. On `distiller`
`main..skeleton`, `__main__` and `messages.unexpected_failure` had no candidate, yet the one
obligation covering them listed `test_an_unexpected_failure_is_one_line_that_names_only_its_class`,
a test matched to `cli.main`. Grounded verdicts already demanded unanimity, and a merge of a
covered and an uncovered behavior fell back to static matching instead of reporting either.

The merge key now includes the behavior's coverage status, so an obligation's status and
candidate tests hold for every behavior it covers, and behaviors without a candidate share one
that says so, at the higher priority their test gap already gave them. A covered and an uncovered
behavior each keep their own verdict instead of losing both. The obligation grouping high-risk
overflow past `max_test_obligations` cannot be split without exceeding the cap, so like its
origin and confidence it reports its weakest link: the status of its least-tested behavior, in
the order uncovered, no candidate found, mapping incomplete, unverified candidate, covered.

Measured: no risk score changes, since obligations do not feed them. `distiller` goes from one
obligation to two. `meal-manager` `8894749` goes from 25 obligations to 42, and `v0.2.0..HEAD`
over `src/**` from 22 to 41. Of their findings, 67 of 91 and 98 of 122 had no candidate yet were
linked only to obligations listing other findings' tests, and each now has an obligation that
says none was found. This repository's `v0.3.0..main` goes from 25 obligations to 28, two
findings no longer under others' tests. The 17-case corpus, in which no obligation merges, is
unchanged.

## Output-affecting corrections (2026-10-13, test files)

Every changed Python file was analyzed, so test code was reviewed as if it were the behavior under
test. On `distiller` (`main..skeleton`, a branch adding a command-line skeleton and its tests), 17
of 28 findings were test functions, helpers, and their nested fakes, each an
`unknown_semantic_change` at 49/100 with no candidate test, so the tests alone set the overall
risk. With the project's coverage report they were also the only findings it could not ground —
its `source = src` measures no test file — which kept the obligation from a grounded verdict and
produced a warning blaming the report's paths. This repository had worked around it in its own
`.semantic-diff-weaver.yaml`.

A changed file is now left out as `test_file` when it is test code. A path settles that for
anything under a `test_roots` entry and for `conftest.py`, and those files are left out before the
collection budgets. A name such as `test_*.py` or `*_test.py` does not: a first version reused
candidate discovery's naming rule, and on this repository's `v0.3.0..main` it hid
`semantic_diff_weaver/test_mapper.py`, which is production code. Such a file is therefore test
code only when candidate discovery's parser finds a test in it, read at the head revision, or the
base one for a deletion; it counts toward the budgets, because it has to be read to be told apart.
`rules.analyze_test_files: true` restores the previous scope.

Measured: `distiller` `main..skeleton` went from 28 findings to 11, the 17 test findings gone. Its
overall risk stays 49 without a coverage report and falls from 49 to 45 with one, whose obligation
is now `covered_by_existing_tests`. `meal-manager` `8894749` went from 108 findings to 91 — its two
root-level test modules, with 17 findings, three of them `high` — at an unchanged overall 62. This
repository's `v0.3.0..main` is unchanged except that 24 files move from `path_filter` to
`test_file`, and so is the 17-case corpus, which changes no test file. `meal-manager`
`v0.2.0..HEAD` still exceeds the default line budget: its 4,068-line `test_unit.py` sits at the
repository root, outside any test root, so it counts until read.

## Output-affecting corrections (2026-10-05, prose in string literals)

The keyword rules read a delta's display text, which keeps string literals verbatim, so the words of
a message counted as code. `WeaverError(..., 'Retry with a narrower diff ...')` was reported as a
`retry_timeout_change`, and a test whose strings quoted `def run(limit=2)` became a retry boundary.

Filtering the display text cannot fix this: it is redacted and cut per value, so literals arrive
unterminated — a call argument stops at 100 characters — and redaction can consume a closing quote,
leaving no reliable boundary between code and string. The probe is computed from the AST at
extraction instead, for the three features the keyword rules read (comparisons, conditions, calls):
identifiers, attribute and keyword names, lambda parameters, and string literals without whitespace.
A literal containing whitespace is prose and contributes nothing; each f-string part is judged on its
own. Literals without whitespace stay because they are often the signal — `headers.get('Authorization')`
and `config.get('retry_limit')` keep their categories.

Measured on this repository's history — every commit against its first parent, 66 analyzable
commits and 1,909 evidence classifications — 10 classifications changed, and in each one every
keyword the old category rested on was inside a prose literal: error messages, obligation scenario
texts, and source code quoted in test strings. Six moved from `validation_change` to
`dependency_interaction_change`, two from `retry_timeout_change` to `dependency_interaction_change`,
and two from `retry_timeout_change` to `boundary_change`. The 17-case corpus is unchanged.

A first version let the probe reach further than the display text, which stops at 1,500 characters
per side. Being denser, it covered calls the text never showed, and changed six more
classifications by finding new keywords there — `service.analyze` became an `authorization_change`
because of a late `RepositoryIdentity(...)` call. That was a new false positive, not a fix, so a probe
now covers exactly the values its display text shows.

One limit remains: a one-word literal still counts, so `log("Retry")` reads as a retry. The
condition rule's comparison check had the same flaw as the keyword rules; it is fixed in the next
section.

## Output-affecting corrections (2026-10-05, tests named after their module)

Candidate-test mapping keyed on the changed symbol, static imports, and mirrored file names. Code
with one module per tool defeats all three: every `src/handlers/*.py` in `meal-manager` exports the
same `HANDLER`, the tests load each one with `importlib`, and they all live in one
`test_integration.py`. Its six `register_cooked_meal` tests were never proposed for a change to
that handler, while the generic token `handler` proposed tests of the `tool_handler` decorator.

What those tests share with the module is its name — `test_register_cooked_meal_rollback` calls
`register_cooked_meal(...)` — so a test whose name spells a changed file's stem as whole words now
scores +0.25, as much as a mirrored file name, and +0.10 more when its body names the module too.
Only multi-word, public stems count: a single word such as `store` turns up in tests about
anything, and `_common` or `__init__` are never what a test is named after. A body mention never
counts on its own. A first version let it, and on this repository's history it moved 167
candidate lists — tests here write `mcp_server.X` in tests of anything, and with the existing
package-import signal that mention alone crossed the threshold, displacing relevant tests.

Measured on `meal-manager` (`v0.2.0..HEAD` and `8894749`, production code): 25 of 47 obligations
went from no candidate to some, 127 candidates were added — every one named after a module its
obligation covers — and the 8 displaced were the generic `tool_handler` and 0.35 matches. Finding
a candidate lowers the test-gap axis from 90 to 65, so 32 risk scores fell by 6 or 7 points, and
2 findings moved from `high` to `medium`. This repository's history and the 17-case corpus are
unchanged.

## Output-affecting corrections (2026-10-05, coverage over changed lines)

Coverage grounding promised "unanimity across the changed lines a finding rests on" and judged
something else: each finding's evidence span, which is its whole symbol — for `<module>`, the whole
file. The summary then summed those spans, so a function's lines were counted again inside its
module's. Analyzing `069ce64..6e89d08` with a current report claimed 411 changed lines in a
366-line file whose diff added 46, of which 185 were covered and 5 not; and the `<module>` finding
got no verdict at all, because the file as a whole mixed covered and uncovered lines.

A finding is now judged on its evidence spans cut down to the head-side lines the diff changed,
read from the `--unified=0` hunks, and the summary counts each changed line once per file. The same
range now reports 46 changed lines, 13 covered and 0 uncovered — of the other 33, 25 continue a
multi-line statement, 6 are comments and 2 are blank, none of which coverage.py records as a line
of its own — and every finding, `<module>` included, is
`covered_by_existing_tests`. A finding with no changed head-side line, such as a pure deletion, is
`unknown`, as an unmatched file always was. Without a coverage report nothing changes, and the
17-case corpus has none.

## Output-affecting corrections (2026-10-05, condition comparisons)

The condition rule calls a changed condition a boundary — or a retry boundary — when it contains a
comparison, and decided that by searching the display text for `<`, `>`, `==`, or `!=`. Text cannot
answer the question, and it went wrong three ways: an operator inside a string literal counted
(`'<' in text`, or test code quoted in strings), a shift counted (`mask & (1 << bit)`), and an
equality that redaction had consumed did not — `token == expected` is displayed as
`token =[REDACTED] expected`, so the very comparisons that guard credentials were missed.

The probe now records whether each value contains an ordering or equality comparison, read from its
AST operators (`Lt`, `LtE`, `Gt`, `GtE`, `Eq`, `NotEq`). Membership and identity tests (`in`, `is`)
do not count, as they never did. The probe already covers exactly the values the display text
shows, so a comparison in a condition the text never reached does not count either. Deltas built
without a probe keep the old text scan.

On this repository's history — 70 commits, 1,989 evidence classifications — one classification
changed: a test whose conditions are membership checks over quoted source code, `'return x < 5'`
among it, moved from `boundary_change` to `unknown_semantic_change`. The history holds no shift or
redacted equality in a changed condition; unit tests pin both. The 17-case corpus is unchanged.

## Output-affecting corrections (2026-07-25)

These change what an existing repository is reported as, so they are recorded here rather than only
in the changelog.

- Conditions are classified by their changed expressions, never by the enclosing symbol name. The
  synthetic `<module>` and `<unparsed>` names were read as containing `<` and `>` comparison
  operators, forcing every module-scope or unparsed condition to `boundary_change` or
  `retry_timeout_change` ahead of the authorization, validation, and retry-guard rules. A
  module-scope authorization guard now reports impact 92 instead of 64, with the obligation
  scenarios and candidate-test terminology that follow from the corrected category.
- PEP 695 type parameters are part of the signature contract for both callables and classes.
  `def f[T]` to `def f[T, U]`, or an added bound such as `[T: int]`, previously fingerprinted
  identically, was labelled `structural_refactor`, and was then dropped under the default
  `emit_low_risk_refactors: false`. Such changes are now `signature_change`.
- A scalar `language:` section is a `configuration_error` with remediation text instead of an
  `AttributeError` surfacing as an opaque `internal_error`.
- The AST analysis deadline bounds matching and comparison as well as parsing, and is reached
  inclusively, so a spent or zero budget stops work on platforms with a coarse monotonic clock.
- The reviewed evaluation goldens required no regeneration: no corpus case contains a module-scope
  condition or PEP 695 syntax. Schema version, taxonomy values, error codes, and evidence IDs are
  unchanged.

## Output-affecting corrections (2026-07-25, statement ordering)

Ordering is now defined as a permutation. This removes findings from existing reports, so it is
recorded here alongside the corrections above.

- **What `statement_order` was comparing, and why it was wrong.** `ast_diff/extract.py` builds
  `statement_order` entries that embed unparsed expression *content*, not only sequence identity:
  `if:<test>`, `raise:<exc>`, `return:<value>`, and `assign:<targets>` all carry the expression
  text, and only `call:<name>` is content-free. `compare.py` then treated any inequality of that
  tuple as an ordering signal, so a pure content edit synthesized a phantom reordering. Adding a
  keyword argument to `return client.fetch(x)` moved nothing, yet reported `ordering_change`.
- **Ordering is now a permutation**, tested by `compare.is_reordering`, mirroring the call-order
  test `_append_call_delta` has always applied: the delta is emitted only when the two tuples are
  unequal *and* sort to the same multiset. The `ORDER_SENSITIVE_KINDS` guard is unchanged, so
  `call_order_change` still suppresses the fallback rather than double-reporting the same move.
  `extract.py` is unchanged — the embedded content is read as a prefix by `match.py` and is useful
  as evidence text.
- **Findings removed, and why none were genuine.** Two corpus cases lost their `ordering_change`.
  The `dependency arguments` case added only a keyword argument, which was a false positive
  outright. The `side effect` case inserted `notify(user)` ahead of a return; an insertion changes
  the multiset rather than permuting it, and the inserted call is already reported as
  `call_change`, which classifies as `side_effect_change` — so the ordering finding was redundant,
  not lost information. A genuine swap (`f(); g()` to `g(); f()`) is still reported, via
  `call_order_change`, and swapped sibling assignments are still reported via `assignment_change`.
- **Before and after, measured on the 17-case corpus.** Material precision rose from 88.24%
  (15 of 17 predicted categories) to 100.00% (15 of 15). Recall is unchanged at 100% (15 of 15),
  as are 100% evidence-anchor correctness, 100% obligation-concept match, and zero fabricated
  evidence references. There are now no surplus predictions in the corpus at all.
- `tests/fixtures/golden/canonical_outputs.json` was regenerated for exactly those two cases and
  reviewed field by field; the other fifteen are byte-identical, and both affected cases retain
  their genuine finding, its risk, its confidence, and their unchanged `risk_score`. The expected
  labels in `evaluation_expected.json` were not touched. Schema version, taxonomy values, error
  codes, and evidence IDs are unchanged.

## Output-affecting corrections (2026-07-26)

Review fixes. `SCHEMA_VERSION` stays `"1.1"`; the only new value any consumer can observe is one
additional omission reason.

- **A module-level type comment no longer makes a file unparseable.** `extract.py` parsed with
  `type_comments=True`, which accepts a strictly *narrower* grammar than the default: a stray
  `# type:` comment outside a function is a `SyntaxError` under the flag and valid Python without
  it. Such a file was reported as `parse_incomplete` and emitted a fabricated
  `unknown_semantic_change` finding at 0.68 baseline confidence — a claim about source that Python
  itself accepts. `parse_module` now falls back to a plain parse, so type comments enrich the
  rendered signature when they parse and never decide parseability. `test_mapper.py` never read
  one and no longer asks for them.
- **Oversized symbols are reported under their own reason.** Omitted LLM batches and symbols too
  large for any single call were summed into one counter published as `llm_batch_limit`, reporting
  a symbol count under a reason named for batches. A symbol whose payload alone exceeds
  `max_model_input_chars_per_call` now carries `model_input_symbol_limit`, with its own warning.
  This is the output difference: a consumer switching on `scope.omitted[].reason` sees a value it
  has not seen before, and a previously inflated `llm_batch_limit` count drops to the batches it
  actually names.
- **A module that still carries a precise delta keeps its changed-symbol count.**
  `_drop_redundant_module_deltas` filtered the changed-symbol key set by *path*, so a file with any
  detailed delta lost its `<module>` key even though only `symbol_added`, `symbol_removed`, and
  `structural_refactor` are dropped — a surviving module-scope condition change was therefore
  missing from `summary.changed_symbols`. The key set is now filtered by what actually survived.
- The reviewed goldens required no regeneration. No corpus case carries a module-level type
  comment, exceeds the model-input symbol bound, or mixes a surviving module-scope delta with a
  detailed one in the same file, so `tests/fixtures/golden/canonical_outputs.json` is
  byte-identical and `docs/evaluation.md` carries its corpus figures forward. Schema version,
  taxonomy values, error codes, and evidence IDs are unchanged.

## Measuring the inference layer with a model (2026-11-06)

`scripts/run_benchmark.py llm` analyzes each development case of the benchmark twice, without a
model and with one behind an OpenAI-compatible endpoint, and compares the two. The inference layer
cannot change a finding's category. It can support a finding, which marks it `llm_supported` and
raises its confidence, or add one, whose category is unknown or one that a deterministic finding on
the same evidence already has; its assumptions can also lower a confidence. So the measurement does
not look for better categories. It counts what the model adds, how it moves confidence and
precision, what it cites without having been shown it, and what each case costs and how long it
takes. Five choices are deliberate:

- **A case counts only if the model answered.** The model was called, and no batch failed. A
  failed batch falls back to the deterministic findings, so counting it would credit the model
  with the fallback; the cases that do not count are listed by why. A case where the analysis kept
  nothing the model said still counts, since its output is what the model's answer left, and the
  report counts such cases apart. The testing plan first asked for a reported `llm_supported`
  finding as well, and a later draft for one kept behavior. Both left out exactly the cases where
  the model rightly added nothing. A rehearsal on the 60 development cases found 12 whose every
  finding is a refactor the report hides; in a live run, 10 cases had nothing kept, 2 of them
  because the analysis discarded the model's claims of a change on a refactor (2026-11-07).
- **The replies are read before the analysis judges them.** The reconciliation discards a behavior
  that cites evidence the model was never shown, so the output cannot show it. The measurement
  counts such behaviors from the replies, by the analysis's own rules in their order. It checks the
  output too: each evidence record of a finding must be one the analysis extracted.
- **Development cases only, and public code only.** No held-out case is ever sent to a model. Every
  repository must be one GitHub serves as public to a request without credentials, checked before
  any of it is read, because its changed code goes to the endpoint.
- **A spending cap is required.** No call is made once the calls so far cost the cap, as the
  provider reports it (OpenRouter always does) or as estimated from tokens at the prices given. A
  reply of unknown cost stops every later call, since the cap can no longer be kept. A credit limit
  on the key itself stays the hard bound.
- **The client stays out of the package.** `scripts/openai_compatible.py` exists to measure models;
  the package's providers remain the host's model under Hermes and the Anthropic adapter. It sends
  the interpreter's schema as `json_schema` without strict mode, which rejects optional properties,
  and asks OpenRouter to route only to providers that honor every parameter sent. It refuses
  redirects, since urllib would carry the key to the new location, and sends `reasoning` only when
  asked, because reasoning shares the reply's token budget.

Each run saves its report, per case and per call, with each case's two analyses, in the scratch
directory, so the model's wording can be read later. Results enter `docs/benchmark.md` by hand, with
the model, the date, and what the run cost. The rehearsal also ran the measurement end to end, the
60 cases in 78 seconds without a cent spent: its run without a model reproduced the published
development figures of 0.17.0, and no evidence in the output went unanchored.

## A batch's retry gets twice the budget (2026-11-09)

A call's output budget and timeout grow with its batch (2026-11-06, below), and a batch whose reply
fails is retried once. The retry had the same budget. A model's thinking shares that budget with its
reply and varies from one call to the next, so the same budget could cut the reply off again. In
the run of the 90 development cases with deepseek-v4-flash at low effort (`docs/benchmark.md`, "Four
models, with 0.19.2"), 10 of 126 calls reached the cap. Of the 8 batches whose first call it cut
off, 6 were answered on the retry. The other 2, both of tenacity, were cut off again and fell back
to the deterministic findings: on tenacity#645's retry, 2,304 of the 3,072 tokens went to reasoning.

A retry now gets twice its first call's output budget and timeout, within the same ceilings of 8,192
tokens and 150 seconds. The retry cannot tell why the first call failed. A host hands back a reply
cut off at its budget as one it cannot read: Hermes as text, like any other, and the Anthropic
adapter as JSON that does not parse. So every retry gets the larger budget, after a timeout too. A
budget is a ceiling, which a reply that needs less does not spend. A model that fills it with a
degenerate reply spends up to twice as much on that one call. The eight calls an analysis may make
still spend at most 20 minutes against a hanging provider. A batch at the default 48,000-character
bound is at both ceilings already, so its retry is unchanged.

Without a model nothing changes. The test suites' fake models never read the budget, so no output,
schema, or golden changes. Recorded replies cannot measure the correction, since a replay answers
each request with what the live run got, whatever its budget. `tests/contract/test_llm_call.py`
reproduces tenacity#645's cut-off with a fake model that reasons.

So deepseek-v4-flash ran the 90 development cases again live the same day, with 0.19.4 and the
options of the run above, for 0.0708 USD. As in that run, 8 first calls were cut off at the cap.
Their retries were answered 7 times, where they had been 6, and 1 case lost a batch, httpx#3699,
where 2 had. Three of the answered retries spent more tokens than their first call's budget allowed,
1.17, 1.41, and 1.51 times as many, on click#3781, rich#4076, and packaging#1457: none of those
replies would have fit the first budget. None of the 0.19.2 run's answered retries had. The retry
cut off again, httpx#3699's, had exactly twice its first call's 2,093 tokens. Which batches a run
cuts off varies, and only two cases, both of tenacity, had a first call cut off in both runs, so the
three retries that needed the larger budget are the measure, more than the one case fewer.

## A call's output budget follows its batch (2026-11-06)

Every structured call allowed 2,000 output tokens and 30 seconds, whatever its batch carried. The
size of the reply was measured through Hermes v0.22.7 on the user's Raspberry Pi, with
gpt-6.1-terra at medium reasoning:

- A reply took about 200 tokens plus one per 21 input characters. Nearly all of it was the JSON
  itself, about 4.7 characters per output token, not reasoning.
- The 722-character batch took 246 tokens, and the 34,326-character batch took 1,801 tokens and 42
  seconds.

**The problem.** A reply reaches 2,000 tokens near 38,000 input characters, below the default
`max_model_input_chars_per_call` of 48,000, and a reply cut off at its budget is not valid JSON.
The call is then retried with the same budget, fails the same way, and its batch falls back to
deterministic findings behind the generic "One structured LLM batch failed" warning. The measured
batch had also run past 30 seconds. Hermes did not enforce that limit, but the Anthropic adapter
hands it to the SDK, where the same reply would have timed out into the same fallback.

**The fix.** `semantic_interpreter.call_budget` sizes both limits from the call's input:

- **Output tokens:** 2,000 plus one per 6 input characters, capped at 8,192. The 2,000 is the old
  budget, kept for what is not the reply, since some model families cannot turn thinking off and
  it counts against `max_tokens`. One token per 6 characters is about three times the measured
  share.
- **Timeout:** 30 seconds plus one per 400 input characters, capped at 150. The default
  48,000-character bound reaches the cap.

8,192 tokens is the ceiling because every current model accepts it, and the Anthropic SDK takes it
without streaming. Raising `max_model_input_chars_per_call` past the default therefore gives a call
more evidence without more room to answer it.

**What else changes.** A small batch's request grows by a few hundred tokens and seconds. The eight
calls an analysis may make could spend 4 minutes against a hanging provider before; at the ceiling
they can now spend 20. No output, schema, or golden changes, because the fake models of the test
suites never read the budget. `tests/contract/test_llm_call.py` now reproduces the cut-off with a
fake model whose reply grows at the measured rate.

## Anthropic request shaping is per model family (2026-07-26)

The optional provider adapter shapes each request to what the named model accepts, matching model
families by prefix so dated snapshots and aliases behave identically:

- families that removed `temperature`/`top_p`/`top_k` are sent none of them; the others get
  `temperature` through `extra_body`, because SDK 1.0 dropped it from the `messages.create`
  signature and the keyword now raises `TypeError` client-side — the same silent collapse into
  deterministic fallback described below;
- families whose thinking is always on are sent no `thinking` parameter at all, because an explicit
  `{"type": "disabled"}` returns HTTP 400 at any effort level. Everywhere the parameter is honored
  it is still sent as disabled, so the interpreter's small `max_tokens` budget bounds response text
  rather than being consumed by thinking before the JSON is emitted.

This is recorded because the failure mode it fixes is close to invisible. Sending a parameter the
family rejects fails *every* call; each failure maps to `ProviderUnavailable` and surfaces only as
the generic "One structured LLM batch failed" warning, and the analysis then collapses into
deterministic fallback — a supported, non-erroring mode. Nothing in the output says the request
shape was at fault. A model override (`--model`, `SEMANTIC_DIFF_WEAVER_MODEL`) therefore has to be
shaped as deliberately as the default, `claude-opus-5`.

The sampling half of this record was superseded on 2026-10-25: no family is sent sampling
parameters any more, and Claude Opus 5.5 and Claude Sonnet 5.5 are shaped for thinking of their
own. See *Anthropic requests carry no sampling parameters*.

## Coverage-artifact grounding (2026-07-25)

### Schema version bumped to 1.1

`CoverageStatus` gains two members, `covered_by_existing_tests` and `changed_lines_uncovered`,
and `AnalysisResult` gains an optional `coverage` object. Every existing member, value, error
code, taxonomy value, and evidence ID is unchanged, and `coverage` is `null` when no report is
supplied — so the addition is backward-compatible in the loose sense.

It is still a bump, because a consumer that exhaustively matches on `coverage_status` now sees
values it has never seen, and would do so with no version signal to key on. `SCHEMA_VERSION` is
therefore `"1.1"`, the `Literal["1.0"]` annotations on `AnalysisResult`, `MarkdownEnvelope`, and
`BothEnvelope` moved with it, and `tests/contract/` plus the canonical goldens were updated
intentionally. The golden diff is exactly 17 `schema_version` lines and 17 additive
`"coverage": null` lines; no finding, risk, confidence, or obligation changed.

`ErrorCode.COVERAGE_UNREADABLE` (`coverage_unreadable`) is new and additive. `coverage_report`
is a new optional tool argument and CLI flag.

### Cobertura and JaCoCo XML are excluded on purpose

Only coverage.py's native JSON and lcov `.info` are supported. Both parse with the standard
library, and neither carries an entity-expansion surface.

Supporting Cobertura or JaCoCo would mean parsing untrusted XML, which leaves two options and
no third: add a `defusedxml` dependency, or accept a billion-laughs surface. Adding a
dependency to the base install to read an optional artifact is a poor trade for a tool whose
selling point is safety when pointed at a hostile repository, and accepting the surface is
simply the thing this project exists not to do. `tests/security/test_coverage_inputs.py`
pins the outcome: an entity-expansion payload is refused as unreadable input, not expanded.

This is recorded so the exclusion is not silently revisited. If XML support is ever wanted, the
decision to revisit is the dependency question, not the parser.

### What a coverage claim is allowed to mean

- A changed file absent from the report is `unknown`, never `uncovered`. The opposite choice
  would make a misconfigured CI path prefix indistinguishable from a repository with no tests,
  which is the single most damaging thing this feature could get wrong. Unmatched files are
  counted in the output and named in a warning.
- A grounded verdict requires unanimity across the changed lines a finding rests on, and a
  merged obligation keeps one only when every behavior it stands for agrees.
- `CandidateTest.verified` stays `Literal[False]`. Coverage says a *line* was executed by the
  suite, not that a specific candidate test asserts the changed behavior. The README's
  "does not claim runtime coverage" wording was revised precisely rather than deleted.
- Scoring is nudged, not driven: the grounded state adjusts the existing test-gap axis by +10
  when uncovered and −15 when covered, leaving behavioral impact and critical-path weight
  untouched. See `docs/architecture.md`.

The no-execute invariant is unchanged. The tool ingests a report the user's own CI already
produced, as untrusted input data, and runs nothing to obtain one. Report entries are lookup
keys; none is ever opened or resolved against the filesystem.

## GitHub Action output format (2026-07-25)

### No SARIF, and no check annotations

The action posts one Markdown pull-request comment and nothing else. This is recorded so the
choice is not silently revisited.

SARIF's model is a flat list of results, each with a `ruleId`, a `level`, and a location. This
tool's whole output shape is the opposite: `scoring.py` produces a risk score and a confidence
score *separately and deliberately*, and `taxonomy.py` exists to keep behavior category,
observable impact, and obligation type distinct from both. Flattening that into a single
`level` per result would discard the distinction the analysis is built to express — a
high-risk/low-confidence finding is presented as a review *question*, not as an error, and
SARIF has nowhere to put that difference. Check annotations have the same problem plus a
narrower one: they anchor to a line, and many findings here are about a symbol's contract
rather than a line.

The Markdown brief from `renderer.py` already carries the obligations, review questions,
evidence anchors, and stated limitations, in the form they were designed to be read in.

### The comment is upserted, never appended

Idempotency is keyed on a hidden `<!-- semantic-diff-weaver:v1 -->` marker as the comment's
first line, not on comment authorship or position. A re-run edits. The marker is versioned so a
future format change can migrate rather than collide.

### The brief also goes to the job summary (2026-11-07)

The fork section of `docs/github-action.md` said the step summary still showed the result when
the comment could not be posted, and nothing wrote one. A field test that reviews each push to a
repository's `main`, where there is no pull request to comment on, found it: its workflow had to
write the summary itself. The action now writes the brief to the job summary on every run, before
the comment step, so that a run whose comment fails still has it. It is not an input: a summary
costs a run nothing and a reader finds it on the run's page. GitHub keeps 1 MiB of it a step, and
the comment's truncation, at a section boundary with a notice, cuts a longer brief to a quarter of
that in characters, which no UTF-8 text can take past 1 MiB. A summary that cannot be written is a
warning, since the analysis, its outputs, and the comment do not depend on it.

### The action is composite, not Docker

No image to publish or keep patched, faster cold start, and the dependency surface stays
readable in `action.yml`. The action contains no analysis logic; it wraps the Stage 3 CLI.

## Release note

The repository is licensed under MIT. Publishing or pushing remains a separately authorized action.

## Evaluation label review (2026-07-17)

The retry-predicate fixture originally listed `state_transition_change` even though its increment
statement was identical at both revisions. The expected label was removed after the required separate
fixture review so evaluation does not reward an unsupported state-change finding.

## Plan-conformance closure (2026-07-19)

- Callable signatures now include return annotations and type comments; decorator evidence retains
  safe names only.
- Symbol inventory distinguishes methods and async methods, always records a module snapshot, and
  preserves overload-style duplicate qualified names.
- Matching now performs a conservative second pass across changed files, while ambiguous near-ties
  remain separate findings with explicit warnings and reduced confidence.
- Equivalent obligations merge by normalized Given/When/Then semantics, union behavior links and
  candidate tests, preserve the strongest priority/confidence, and retain the global candidate cap.
- LLM batching connects same-module evidence and cross-module changes sharing a changed dependency
  call before applying input and call ceilings.
- Candidate-test discovery now has aggregate file and byte safety caps, and the full deterministic
  performance regression ceiling is five seconds as required by the project performance
  specification.
  Performance fixtures pause coverage tracing while timed application code runs, so the ceiling
  consistently measures production execution rather than instrumentation overhead across systems.
- Committed tree metadata and source blobs are collected in bounded Git plumbing batches instead of
  spawning size/read/mode processes per file; literal pathspecs and disabled lazy fetching preserve
  the repository boundary while meeting the cross-platform performance target.
- All 17 evaluation cases now have reviewed, normalized canonical JSON goldens in addition to their
  machine-readable category/evidence/scenario labels.
