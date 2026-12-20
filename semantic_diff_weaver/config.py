"""Safe configuration loading, precedence, normalization, and validation."""

from __future__ import annotations

import re
from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, ClassVar, NamedTuple

import yaml
from pydantic import ValidationError

from .errors import ErrorCode, WeaverError, refused_location
from .models import MAX_PATTERN_CHARS, AnalyzeRequest, WeaverConfig
from .path_policy import ensure_authorized_path, ensure_contained

MAX_CONFIG_BYTES = 256 * 1024
MAX_YAML_EVENTS = 20_000
MAX_YAML_DEPTH = 50
MAX_YAML_ALIASES = 100
# An integer of 4,300 decimal digits, the most Python writes, takes 14,287 characters in binary.
MAX_YAML_INTEGER_CHARS = 20_000
# How many characters the aliases of a document may repeat in all, nearly twice as many as the
# largest file read holds. Two texts take time to compare that grows with their length, at each
# place aliases give them. In 62,189 real documents they repeat 74,556 at most.
MAX_YAML_REPEATED_CHARS = 16_000_000
INTEGER_TAG = "tag:yaml.org,2002:int"
# The values that Python finds in a mapping by a number anyone can work out. That of a string it
# draws anew in each process.
PREDICTABLE_TAGS = frozenset(
    {INTEGER_TAG, "tag:yaml.org,2002:float", "tag:yaml.org,2002:timestamp"}
)
# What reading untrusted YAML raises: PyYAML's own errors, those of running out of room, and
# whatever error a conversion does, of a scalar that is not what its tag says, as in `!!bool maybe`,
# of a date of no calendar, and of an escape past the last character, as `"\UFFFFFFFF"`.
YAML_ERRORS = (
    ArithmeticError,
    AttributeError,
    LookupError,
    MemoryError,
    RecursionError,
    ValueError,
    yaml.YAMLError,
)


def _set_members(loader: yaml.SafeLoader, node: yaml.nodes.MappingNode) -> Iterator[list[Any]]:
    """A set as the list of its members, which it is written with as the keys of a mapping."""
    members: list[Any] = []
    yield members
    members.extend(loader.construct_mapping(node))


class _Held(NamedTuple):
    """What a node holds, itself and all it stands for included."""

    nodes: int
    levels: int
    characters: int


class BoundedSafeLoader(yaml.SafeLoader):
    """A ``SafeLoader`` that enforces the node, depth, and alias budgets while composing.

    The budgets used to be measured by a separate ``yaml.parse`` pass before ``safe_load``,
    which parsed every configuration file twice. Composing is the single point every node
    passes through, so counting here bounds the same untrusted input in one pass.

    An alias counts as all the nodes it stands for, as deep as they go, and as all their text, since
    whatever walks the document walks them again there. PyYAML up to 6.0.3 does so itself, before it
    gives anyone the document: it copies the pairs of a mapping at each merge key that names it, so
    a few levels of `<<: [*base, *base]` made a few hundred characters take gigabytes.

    A key that is a number or a date is read as its text. Python looks for one in a mapping at a
    place that its value alone decides, and then at others that follow from it, so keys chosen to
    meet there took time that grows with the square of their number.

    A subclass reading other untrusted YAML sets its own budgets, the noun its messages name,
    and the error a spent budget raises; these are the configuration's.
    """

    max_nodes: ClassVar[int] = MAX_YAML_EVENTS
    max_depth: ClassVar[int] = MAX_YAML_DEPTH
    max_aliases: ClassVar[int] = MAX_YAML_ALIASES
    noun: ClassVar[str] = "YAML configuration"
    # An ordered map and a list of pairs are read as the list of mappings they are written as, and a
    # set as the list of its members. PyYAML makes tuples and a Python set of them, which are no
    # plain data: a document's reader can only write them as text, where no name is one that
    # redaction reads, and the configuration's takes a set for a list, whose patterns it checks only
    # where they are one.
    yaml_constructors: ClassVar[dict[str | None, Any]] = {
        **yaml.SafeLoader.yaml_constructors,
        "tag:yaml.org,2002:omap": yaml.SafeLoader.construct_yaml_seq,
        "tag:yaml.org,2002:pairs": yaml.SafeLoader.construct_yaml_seq,
        "tag:yaml.org,2002:set": _set_members,
    }

    def __init__(self, stream: str) -> None:
        super().__init__(stream)
        self._depth = 0
        self._deepest = 0
        self._nodes = 0
        self._aliases = 0
        # How many characters the nodes hold, and how many of them aliases repeat.
        self._characters = 0
        self._repeated = 0
        # What each node with an anchor holds.
        self._anchored: dict[yaml.nodes.Node, _Held] = {}

    def budget_error(self, message: str) -> Exception:
        return _configuration_error(message)

    def _count(self, nodes: int, levels: int) -> None:
        self._nodes += nodes
        if self._nodes > self.max_nodes:
            raise self.budget_error(f"The {self.noun} exceeds its event limit.")
        self._deepest = max(self._deepest, self._depth + levels)
        if self._deepest > self.max_depth:
            raise self.budget_error(f"The {self.noun} exceeds its depth limit.")

    def compose_node(self, parent: yaml.nodes.Node | None, index: object) -> yaml.nodes.Node:
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent):
            return self._compose_alias(parent, index)
        nodes, deepest, characters = self._nodes, self._deepest, self._characters
        self._count(1, 1)
        self._depth += 1
        self._deepest = self._depth
        try:
            node = super().compose_node(parent, index)
        finally:
            self._depth -= 1
        if isinstance(node, yaml.ScalarNode):
            self._characters += len(node.value)
        if event.anchor is not None:
            self._anchored[node] = _Held(
                self._nodes - nodes, self._deepest - self._depth, self._characters - characters
            )
        self._deepest = max(self._deepest, deepest)
        # An integer in base 60, as `1:30:45`, takes time quadratic in its length to read.
        if node.tag == INTEGER_TAG and len(node.value) > MAX_YAML_INTEGER_CHARS:
            raise self.budget_error(f"The {self.noun} exceeds its integer length limit.")
        # The composer gives a key no index, as it gives the document's root no parent.
        if node.tag in PREDICTABLE_TAGS and parent is not None and index is None:
            text = str(self.construct_object(node))
            return yaml.ScalarNode(self.DEFAULT_SCALAR_TAG, text, node.start_mark, node.end_mark)
        return node

    def _compose_alias(self, parent: yaml.nodes.Node | None, index: object) -> yaml.nodes.Node:
        self._aliases += 1
        if self._aliases > self.max_aliases:
            raise self.budget_error(f"The {self.noun} exceeds its alias limit.")
        node = super().compose_node(parent, index)
        held = self._anchored.get(node)
        if held is None:
            # The alias is within the node it names, which then has no end.
            raise self.budget_error(f"The {self.noun} holds a node within itself.")
        self._count(held.nodes, held.levels)
        self._characters += held.characters
        self._repeated += held.characters
        if self._repeated > MAX_YAML_REPEATED_CHARS:
            raise self.budget_error(f"The {self.noun} exceeds its limit of repeated text.")
        return node


def _configuration_error(message: str) -> WeaverError:
    return WeaverError(
        ErrorCode.CONFIGURATION_ERROR,
        message,
        "Correct the YAML configuration or remove the invalid override and retry.",
    )


def _validate_relative_pattern(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _configuration_error(f"{label} must contain non-empty relative patterns.")
    if len(value) > MAX_PATTERN_CHARS:
        raise _configuration_error(
            f"{label} contains a pattern longer than {MAX_PATTERN_CHARS} characters."
        )
    normalized = value.replace("\\", "/")
    windows = PureWindowsPath(value)
    posix = PurePosixPath(normalized)
    if "\x00" in value or windows.is_absolute() or posix.is_absolute() or windows.drive:
        raise _configuration_error(f"{label} contains an absolute or invalid pattern.")
    if ".." in posix.parts or re.match(r"^[A-Za-z]:", value):
        raise _configuration_error(f"{label} may not contain parent traversal or a drive path.")
    return normalized


def _items(value: Any) -> list[Any]:
    """A section's items where it is a list. What is no list is left for the model to refuse."""
    return value if isinstance(value, list) else []


def _validate_config_paths(data: dict[str, Any]) -> None:
    paths = data.get("paths", {})
    if isinstance(paths, dict):
        for field in ("include", "exclude", "test_roots", "config_files"):
            if field not in paths:
                continue
            values = paths[field] or []
            if isinstance(values, list):
                paths[field] = [
                    _validate_relative_pattern(value, f"paths.{field}") for value in values
                ]
    selection = data.get("selection", {})
    if isinstance(selection, dict) and isinstance(selection.get("ignore"), list):
        selection["ignore"] = [
            _validate_relative_pattern(value, "selection.ignore") for value in selection["ignore"]
        ]
    for item in _items(data.get("critical_paths")):
        if isinstance(item, dict) and "pattern" in item:
            item["pattern"] = _validate_relative_pattern(item["pattern"], "critical_paths.pattern")
    for item in _items(data.get("mapping")):
        if not isinstance(item, dict):
            continue
        if "source" in item:
            item["source"] = _validate_relative_pattern(item["source"], "mapping.source")
        tests = item.get("tests", []) or []
        if isinstance(tests, list):
            item["tests"] = [_validate_relative_pattern(value, "mapping.tests") for value in tests]


def _read_yaml(path: Path, *, containment_root: Path | None = None) -> dict[str, Any]:
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise _configuration_error(
            "The configuration file does not exist or is inaccessible."
        ) from exc
    if containment_root is not None:
        resolved = ensure_contained(containment_root, resolved)
    if resolved.suffix.lower() not in {".yaml", ".yml"} or not resolved.is_file():
        raise _configuration_error("Configuration must be a regular .yaml or .yml file.")
    if resolved.stat().st_size > MAX_CONFIG_BYTES:
        raise _configuration_error("The configuration file exceeds the 262144-byte limit.")
    try:
        content = resolved.read_text(encoding="utf-8")
        # Bounded subclass of SafeLoader: it adds budget enforcement and no constructor beyond
        # the safe ones, so it cannot instantiate arbitrary objects.
        loaded = yaml.load(content, Loader=BoundedSafeLoader)  # noqa: S506
    except WeaverError:
        raise
    except (OSError, *YAML_ERRORS) as exc:
        raise _configuration_error("The configuration file is not valid safe UTF-8 YAML.") from exc
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise _configuration_error("The configuration root must be a mapping.")
    _validate_config_paths(loaded)
    return loaded


def _merge(lower: dict[str, Any], upper: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(lower)
    for key, value in upper.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def _merge_request(data: dict[str, Any], request: AnalyzeRequest) -> dict[str, Any]:
    """Lay the request's profile, path overrides, and coverage files over `data`."""
    if request.risk_profile:
        data = _merge(data, _read_yaml(ensure_authorized_path(Path(request.risk_profile))))
    request_override: dict[str, Any] = {"paths": {}}
    if request.include is not None:
        request_override["paths"]["include"] = [
            _validate_relative_pattern(value, "include") for value in request.include
        ]
    if request.exclude is not None:
        request_override["paths"]["exclude"] = [
            _validate_relative_pattern(value, "exclude") for value in request.exclude
        ]
    if request_override["paths"]:
        data = _merge(data, request_override)
    if request.coverage_report:
        data = _merge(data, {"coverage": {"report_path": request.coverage_report}})
    if request.coverage_data:
        data = _merge(data, {"coverage": {"data_path": request.coverage_data}})
    return data


def load_config(
    repo_root: Path, request: AnalyzeRequest | None = None
) -> tuple[WeaverConfig, list[str]]:
    """Load built-ins, repository config, explicit profile, and request overrides.

    Without a request — as test skeletons, which analyze nothing, load it — there is no profile
    and no override: the repository's own configuration over the built-ins.
    """
    warnings: list[str] = []
    data = WeaverConfig().model_dump(mode="python")
    hermes_path = repo_root / ".hermes" / "semantic-diff-weaver.yaml"
    local_path = repo_root / ".semantic-diff-weaver.yaml"
    if hermes_path.is_file():
        data = _merge(data, _read_yaml(hermes_path, containment_root=repo_root))
        if local_path.is_file():
            warnings.append(
                "Ignored .semantic-diff-weaver.yaml because the .hermes configuration has precedence."
            )
    elif local_path.is_file():
        data = _merge(data, _read_yaml(local_path, containment_root=repo_root))
    if request is not None:
        data = _merge_request(data, request)
    language = data.get("language", {})
    if not isinstance(language, dict):
        raise _configuration_error("The language section must be a mapping.")
    if language.get("primary") != "python":
        raise WeaverError(
            ErrorCode.UNSUPPORTED_LANGUAGE,
            "The configured primary language is not supported by this MVP.",
            "Set language.primary to python or remove the unsupported language override.",
        )
    try:
        return WeaverConfig.model_validate(data), warnings
    except ValidationError as exc:
        location = refused_location(exc, "configuration")
        raise _configuration_error(f"Invalid configuration value at {location}.") from exc
