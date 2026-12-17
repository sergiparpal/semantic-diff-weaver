"""Test-obligation scenarios written from an API schema finding's own evidence.

A category's scenarios in `taxonomy.py` name no symbol and no value, and they are written for
Python: a changed response status asked that "the changed callable returns" a value, and an
`enum` that lost `"pending"` asked for "an input at the changed validation condition", together
with an input the change made valid where it made none. The evidence holds what a test needs
instead — the operation, where in the document the change is, and the value on each side — so a
finding's scenarios quote it, as `evidence_scenarios.py` quotes a Python finding's.

What a scenario can say follows the side of the wire the change is on, which `schema_diff`
records on every delta: a request is sent and validated, a response is read by a client, and a
standalone JSON Schema validates a document. A reusable component is the case the analysis
cannot place, because a `$ref` is compared as text and never resolved (`docs/decisions.md`,
"API schemas"): its scenario says so, and asks for the test at the operations that use it, on
whichever side they do.

Only what the evidence holds is quoted, already redacted and bounded by `schema_diff.deltas`,
each fragment as a code span. The renderer keeps it one, so a document's text never becomes
Markdown of its own. Where both sides of a change read alike once redacted, a scenario says so,
rather than that one value is now the other. A delta of a kind no scenario here is written from —
a configuration file's, or a document that could not be parsed — keeps its category's scenarios.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .ast_diff import StructuralDelta
from .ast_diff.withheld import REDACTED
from .evidence_scenarios import fitted_scenario, quote, quote_pair, quotes
from .models import BehaviorChange, Evidence, ObligationType
from .schema_diff.deltas import MAX_SHOWN_CHARS
from .semantic_candidates import VALIDATING_CONTEXTS, evidence_id
from .taxonomy import CATEGORY_PROFILES, Scenario

# A reusable schema the document references: which operations reach it, and on which side, is
# unread, so its scenario speaks for both.
UNPLACED_CONTEXT = "component"
# A standalone JSON Schema, which validates whatever document is given to it.
STANDALONE_CONTEXT = "schema"
# What `compare._location` writes where a schema has neither a prefix nor a path within it: the
# schema a document names, compared as a whole.
SCHEMA_PLACEHOLDER = "schema"
# How many of the values an `enum`, or the properties `required`, gained or lost one scenario
# names; `quotes` says how many more there are.
MAX_NAMED_VALUES = 8
# A second scenario of one finding follows the first, as in `evidence_scenarios`.
SECOND_SCENARIO_RELEVANCE_DROP = 10


@dataclass(frozen=True)
class SchemaChange:
    """What one delta of an API schema changed, as the scenarios of its evidence quote it."""

    kind: str
    # Where in the document the change is, as `schema_diff` writes it: `request body
    # application/json: status enum`, `response 404`, or `parameter query limit`.
    location: str
    # Which side of the wire that place is on: `request`, `response`, `schema` for a standalone
    # JSON Schema, or `component` for a reusable schema whose uses are unread.
    context: str
    # The schema keyword compared, where one was, and the path of keys down to it within the
    # schema, `status` or `address.city`: the field a test sends or reads.
    keyword: str = ""
    pointer: str = ""
    # Each side as the delta shows it, redacted and bounded, without the place it repeats, and
    # whether either was cut to that bound.
    old: str = ""
    new: str = ""
    cut: bool = False
    # The values an `enum` gained and lost, when both sides parse as lists of values or the delta
    # tells them, at most `MAX_NAMED_VALUES` of each, and how many of each there are.
    gained: tuple[str, ...] = ()
    lost: tuple[str, ...] = ()
    gained_total: int = 0
    lost_total: int = 0
    # The properties `required` gained and lost, bounded the same way.
    became_required: tuple[str, ...] = ()
    became_optional: tuple[str, ...] = ()
    became_required_total: int = 0
    became_optional_total: int = 0
    # Whether the property or parameter added or removed is one a request must carry.
    required: bool | None = None

    @property
    def place(self) -> str:
        """Where the change is, without the keyword the location repeats, since a scenario says
        the keyword in words; empty where the location is that keyword alone, which is a schema's
        own root, or the placeholder `compare._location` writes for a schema with no place."""
        if self.location == SCHEMA_PLACEHOLDER:
            return ""
        if not self.keyword:
            return self.location
        if self.location == self.keyword:
            return ""
        return self.location.removesuffix(f" {self.keyword}")

    @property
    def within(self) -> str:
        """Where a property added or removed sits: its place without its own name, which the
        location ends with; empty where it is a property of the schema itself."""
        name = self.pointer.rpartition(".")[2]
        if not name or not self.location.endswith(name):
            return self.place
        return self.location[: -len(name)].rstrip(" .:")


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _names(value: object) -> tuple[tuple[str, ...], int]:
    """Document keys, or values, a delta recorded, as many as a scenario names, and how many there
    are: two that read alike, being withheld, are still two."""
    if not isinstance(value, list):
        return (), 0
    names = [item for item in value if isinstance(item, str)]
    return tuple(dict.fromkeys(names))[:MAX_NAMED_VALUES], len(names)


def _side(text: str | None, location: str) -> str:
    """One side of the delta without the place it repeats (see `schema_diff.deltas.shown`)."""
    return (text or "").removeprefix(f"{location}: ")


def _values(text: str) -> tuple[object, ...] | None:
    """The values of a side that holds a JSON list, or None where it holds anything else.

    The text is what the delta shows, so it is already bounded and redacted, and a value cut
    there leaves the list unparseable, which is one of the cases this reports as None.
    """
    if not text or len(text) > MAX_SHOWN_CHARS:
        return None
    try:
        parsed = json.loads(text)
    except ValueError:
        return None
    return tuple(parsed) if isinstance(parsed, list) else None


def _shown(value: object) -> str:
    """One value of a list as a scenario quotes it: the JSON a document would write."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(", ", ": "))


def _enum_sides(old: str, new: str) -> tuple[tuple[str, ...], int, tuple[str, ...], int]:
    """The values an `enum` gained and lost, in the order the document writes them, as many as a
    scenario names, and how many of each there are."""
    before, after = _values(old), _values(new)
    if before is None or after is None:
        return (), 0, (), 0
    gained = [_shown(item) for item in after if item not in before]
    lost = [_shown(item) for item in before if item not in after]
    return (
        tuple(gained[:MAX_NAMED_VALUES]),
        len(gained),
        tuple(lost[:MAX_NAMED_VALUES]),
        len(lost),
    )


def describe_schema_change(delta: StructuralDelta) -> SchemaChange | None:
    """What one delta of an API schema changed, or None for a delta no scenario here is written
    from: a configuration file's, a document that could not be parsed, or a kind added since."""
    if delta.kind not in SCENARIO_KINDS:
        return None
    location = _text(delta.metadata.get("location"))
    old, new = _side(delta.old, location), _side(delta.new, location)
    enum = _enum_sides(old, new) if delta.kind == "schema_enum_change" else ((), 0, (), 0)
    if "gained" in delta.metadata:
        # Values withheld from both sides read alike there, and the delta tells them apart.
        enum = (*_names(delta.metadata["gained"]), *_names(delta.metadata.get("lost")))
    gained, gained_total, lost, lost_total = enum
    now_required, now_required_total = _names(delta.metadata.get("became_required"))
    now_optional, now_optional_total = _names(delta.metadata.get("became_optional"))
    required = delta.metadata.get("required")
    return SchemaChange(
        kind=delta.kind,
        location=location,
        context=_text(delta.metadata.get("context")),
        keyword=_text(delta.metadata.get("keyword")),
        pointer=_text(delta.metadata.get("pointer")),
        old=old,
        new=new,
        cut=any(len(side or "") >= MAX_SHOWN_CHARS for side in (delta.old, delta.new)),
        gained=gained,
        lost=lost,
        gained_total=gained_total,
        lost_total=lost_total,
        became_required=now_required,
        became_optional=now_optional,
        became_required_total=now_required_total,
        became_optional_total=now_optional_total,
        required=required if isinstance(required, bool) else None,
    )


def schema_changes_by_evidence(deltas: Sequence[StructuralDelta]) -> dict[str, SchemaChange]:
    """What each API schema delta changed, by the ID of the evidence `build_candidates` makes of
    it, as `changes_by_evidence` does for Python."""
    return {
        evidence_id(position): change
        for position, delta in enumerate(deltas, start=1)
        if (change := describe_schema_change(delta)) is not None
    }


@dataclass(frozen=True)
class _Found:
    """What every scenario of one API schema finding draws on."""

    evidence: Evidence
    change: SchemaChange
    relevance: int

    @property
    def named(self) -> bool:
        """Whether the finding is on a key a test names — an operation, `POST /orders`, or a
        schema the document names, `Order` — rather than on the document as a whole: a synthetic
        key, `<security>`, `<servers>`, or the root of a standalone schema, is none."""
        symbol = self.evidence.symbol or ""
        return bool(symbol) and not symbol.startswith("<")

    @property
    def subject(self) -> str:
        """The key the finding is on, or the document's path where that key is synthetic."""
        symbol = self.evidence.symbol or ""
        return quote(symbol if self.named else self.evidence.path)

    @property
    def place(self) -> str:
        """Where in the document the change is, or the subject for a change to its own root."""
        return quote(self.change.place) if self.change.place else self.subject

    @property
    def within(self) -> str:
        """Where a property added or removed sits, quoted, or empty for one of the schema
        itself."""
        return quote(self.change.within) if self.change.within else ""

    @property
    def field(self) -> str:
        """What a test sends or reads: the path of keys down to the change within the schema,
        `status` or `address.city`, or the place of a change to the schema itself."""
        return quote(self.change.pointer) if self.change.pointer else self.place

    @property
    def validating(self) -> bool:
        return self.change.context in VALIDATING_CONTEXTS

    @property
    def unplaced(self) -> bool:
        return self.change.context == UNPLACED_CONTEXT

    @property
    def sends(self) -> bool:
        """Whether a scenario speaks of a value carried into the operation, which the input side
        and a reusable schema's unknown side share: the carrier says which it is."""
        return self.validating or self.unplaced

    @property
    def takes(self) -> str:
        """How this side holds a value: a request's schema accepts it, a response's returns it,
        and a reusable schema's, whose side is unread, takes it."""
        if self.unplaced:
            return "takes"
        return "accepts" if self.validating else "returns"

    @property
    def actor(self) -> str:
        """What turns a value away or acts on it: the operation, or the validator a document is
        given to where the schema stands alone."""
        return "the validator" if self.change.context == STANDALONE_CONTEXT else "the operation"

    @property
    def carrier(self) -> str:
        """What meets the change: the request sent to the operation, the response a client
        reads, the document a standalone schema validates, or, for a reusable schema, either
        side of the operations that use it."""
        if self.unplaced:
            return f"a request or response of an operation that uses {self.subject}"
        if self.change.context == STANDALONE_CONTEXT:
            return f"a document validated against {self.subject}"
        if self.validating:
            return f"a request to {self.subject}"
        return f"a response of {self.subject}"

    def given(self, text: str) -> str:
        """What changed, and for a reusable schema the caveat that its uses are unread."""
        if not self.unplaced:
            return text
        return (
            f"{text}. Which operations use {self.subject}, and on which side, is unread: a "
            "reference is compared as text and never resolved"
        )

    @property
    def apart(self) -> str:
        """Where two sides that read alike differ, which no quote of them says, or empty for two
        that read apart. Each is shown redacted, and only so far (`deltas.MAX_SHOWN_CHARS`)."""
        if self.change.old != self.change.new:
            return ""
        if REDACTED not in self.change.new:
            return "only past the part shown"
        past = " or past the part shown" if self.change.cut else ""
        return f"only in what is redacted{past}"

    def reads(self, what: str, *, plural: bool = False) -> str:
        """`what` now reads one value where it read another, without naming the subject, for a
        Given that has named it already."""
        old, new = quote_pair(self.change.old, self.change.new)
        reads, it = ("read", "they") if plural else ("reads", "it")
        if self.change.old and self.change.new:
            if self.apart:
                return f"{what} {reads} {new}, which differs from what {it} read {self.apart}"
            return f"{what} now {reads} {new} where {it} read {old}"
        if self.change.new:
            return f"{what} {reads} {new}, where there was none"
        return f"{what} is gone; {it} read {old}"

    def changed(self, what: str, *, plural: bool = False) -> str:
        """`what` at this place now reads one value where it read another."""
        return f"In {self.subject}, {self.reads(what, plural=plural)}"

    def asserted(self, validating: str, returning: str) -> str:
        """What a test asserts: the input side, the output side, or, where the place is a
        reusable schema whose uses are unread, each side where it applies."""
        if self.unplaced:
            return (
                f"{validating}, where the operations using {self.subject} validate it; "
                f"{returning}, where they return it"
            )
        return validating if self.validating else returning

    def scenario(
        self,
        kind: ObligationType,
        title: str,
        given: str,
        when: str,
        then: str,
        *,
        second: bool = False,
    ) -> Scenario:
        drop = SECOND_SCENARIO_RELEVANCE_DROP if second else 0
        return fitted_scenario(
            kind, title, self.given(given), when, then, max(0, self.relevance - drop)
        )


def _redacted(text: str) -> bool:
    """Whether a value is shown as the mark alone, which is no value for a test to send."""
    return text.strip('"') == REDACTED


def _valued(values: Sequence[str], total: int, how: str) -> str:
    """The values an `enum` gained or lost, quoted, or how many there are where none can be."""
    told = [value for value in values if not _redacted(value)]
    if told:
        return quotes(told, total)
    return f"the redacted value it {how}" if total == 1 else f"the {total} redacted values it {how}"


def _enum_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """The values a field takes, which the delta holds on both sides: a test sends or reads one
    the enumeration lost, and one it gained."""
    change = found.change
    lists = found.reads("its `enum`")
    if not (change.gained or change.lost):
        # A side was cut or redacted past parsing, so the lists stand for the values.
        return (
            found.scenario(
                ObligationType.REGRESSION,
                f"Verify the values {found.subject} {found.takes} at {found.field}",
                found.changed(f"the `enum` of {found.field}"),
                f"{found.carrier} carries {found.field} as a value the two lists differ by",
                found.asserted(
                    "it is accepted or rejected as the new list says",
                    "only the values the new list holds arrive, and the client reads them",
                ),
            ),
        )
    scenarios: list[Scenario] = []
    if change.lost:
        lost = _valued(change.lost, change.lost_total, "lost")
        scenarios.append(
            found.scenario(
                ObligationType.NEGATIVE,
                f"Verify {found.subject} no longer {found.takes} {lost} at {found.field}",
                f"In {found.subject}, {found.field} no longer {found.takes} {lost}: {lists}",
                f"{found.carrier} carries {found.field} as {lost}",
                found.asserted(
                    f"it is rejected, and the error {found.actor} reports is asserted",
                    "the value no longer arrives, and what the client does without it is asserted",
                ),
            )
        )
    if change.gained:
        gained = _valued(change.gained, change.gained_total, "gained")
        scenarios.append(
            found.scenario(
                ObligationType.POSITIVE,
                f"Verify {found.subject} now {found.takes} {gained} at {found.field}",
                f"In {found.subject}, {found.field} now {found.takes} {gained}: {lists}",
                f"{found.carrier} carries {found.field} as {gained}",
                found.asserted(
                    f"it is accepted, and what {found.actor} does with the new value is asserted",
                    "the client handles the value the schema gained rather than one it knows",
                ),
                second=bool(scenarios),
            )
        )
    return tuple(scenarios)


def _required_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """Which properties a schema demands, which the delta holds as the two lists' difference."""
    change = found.change
    scenarios: list[Scenario] = []
    if change.became_required:
        gained = quotes(change.became_required, change.became_required_total)
        scenarios.append(
            found.scenario(
                ObligationType.NEGATIVE,
                f"Verify {found.subject} now requires {gained}",
                f"In {found.subject}, {found.place} now requires {gained}",
                f"{found.carrier} omits {gained}",
                found.asserted(
                    "it is rejected, and the error names the property it lacks",
                    "every response carries the property, so a client may rely on it",
                ),
            )
        )
    if change.became_optional:
        lost = quotes(change.became_optional, change.became_optional_total)
        scenarios.append(
            found.scenario(
                ObligationType.POSITIVE,
                f"Verify {found.subject} no longer requires {lost}",
                f"In {found.subject}, {found.place} no longer requires {lost}",
                f"{found.carrier} omits {lost}",
                found.asserted(
                    f"it is accepted, and what {found.actor} does without the property is asserted",
                    "the client handles a response that lacks the property",
                ),
                second=bool(scenarios),
            )
        )
    if scenarios:
        return tuple(scenarios)
    return (
        found.scenario(
            ObligationType.REGRESSION,
            f"Verify which properties {found.subject} requires",
            found.changed(f"the properties {found.place} requires", plural=True),
            f"{found.carrier} omits a property the two lists differ by",
            found.asserted(
                "it is accepted or rejected as the new list says",
                "a client reads only the properties the new list promises",
            ),
        ),
    )


def _type_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """The type a field takes, with the former one a test sends or parses."""
    told = found.changed(f"the type of {found.field}")
    if not found.change.old or not found.change.new:
        return (
            found.scenario(
                ObligationType.REGRESSION,
                f"Verify the type of {found.field} in {found.subject}",
                told,
                f"{found.carrier} carries {found.field}",
                found.asserted(
                    "a value of the declared type is accepted, and one of another type rejected",
                    "the client parses the value as the schema now declares it",
                ),
            ),
        )
    old, new = quote_pair(found.change.old, found.change.new)
    former = found.scenario(
        ObligationType.NEGATIVE,
        f"Verify {found.field} of the former type {old} in {found.subject}",
        told,
        f"{found.carrier} carries {found.field} as a value of the former type {old}",
        found.asserted(
            "it is rejected, where the former type passed",
            f"a client that parsed {old} meets a value the new type shapes",
        ),
    )
    current = found.scenario(
        ObligationType.POSITIVE,
        f"Verify {found.field} of the type {new} in {found.subject}",
        told,
        f"{found.carrier} carries {found.field} as a value of the type {new}",
        found.asserted(
            f"it is accepted, and what {found.actor} does with it is asserted",
            f"the client parses it as {new} and asserts what it reads",
        ),
        second=True,
    )
    return (former, current)


def _bound_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """Either side of a changed numeric or length bound, with the keyword that sets it."""
    keyword = quote(found.change.keyword or "bound")
    told = found.changed(f"the {keyword} of {found.field}")
    new = quote(found.change.new) if found.change.new else "the new bound"
    at = found.scenario(
        ObligationType.BOUNDARY,
        f"Exercise {found.field} exactly at the new {keyword}, {new}",
        told,
        f"{found.carrier} carries {found.field} exactly at {new}",
        found.asserted(
            "whether the value at the bound is accepted is asserted, inclusive or exclusive",
            "whether the value at the bound arrives is asserted, inclusive or exclusive",
        ),
    )
    past = found.scenario(
        ObligationType.BOUNDARY,
        f"Exercise {found.field} just past the new {keyword}, {new}",
        told,
        f"{found.carrier} carries {found.field} just past {new}",
        found.asserted(
            f"it is rejected, and the error {found.actor} reports is asserted",
            "no response carries a value past the bound",
        ),
        second=True,
    )
    return (at, past)


def _pattern_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """A value the former `pattern` or `format` accepted, and one the new one does."""
    keyword = quote(found.change.keyword or "pattern")
    told = found.changed(f"the {keyword} of {found.field}")
    old, new = quote_pair(found.change.old, found.change.new)
    former = found.scenario(
        ObligationType.NEGATIVE,
        f"Verify {found.field} against the former {keyword} {old} in {found.subject}",
        told,
        f"{found.carrier} carries {found.field} as a value {old} accepted and {new} does not",
        found.asserted(
            "it is rejected, where it passed before",
            "no response carries a value the new one rejects",
        ),
    )
    current = found.scenario(
        ObligationType.POSITIVE,
        f"Verify {found.field} against the {keyword} {new} in {found.subject}",
        told,
        f"{found.carrier} carries {found.field} as a value {new} accepts",
        found.asserted(
            f"it is accepted, and what {found.actor} does with it is asserted",
            "the client parses the shape the new one declares",
        ),
        second=True,
    )
    return (former, current)


def _default_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """What a request that omits the field gets, and the former default passed explicitly."""
    old, new = quote_pair(found.change.old, found.change.new)
    current, former = f"the default {new}", f"the former default {old}"
    if found.apart or _redacted(found.change.new):
        new = current = "the new default"
    if found.apart or _redacted(found.change.old):
        old = former = "the former default"
    told = found.changed(f"the default of {found.field}")
    omitted = found.scenario(
        ObligationType.REGRESSION,
        f"Verify what {found.subject} does when {found.field} is omitted",
        told,
        f"{found.carrier} omits {found.field}",
        found.asserted(
            f"the outcome is the one {current} gives, not {old}",
            f"the client reads {new} where the schema promised {old}",
        ),
    )
    if not found.change.old:
        return (omitted,)
    explicit = found.scenario(
        ObligationType.POSITIVE,
        f"Verify {found.subject} with {found.field} as {former}",
        told,
        f"{found.carrier} carries {found.field} as {old}, what omitting it gave before",
        "The outcome is the one the former default gave, asserted independently of the default",
        second=True,
    )
    return (omitted, explicit)


def _property_added_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """A property the schema gained: one a request must now carry, or one it may."""
    within = found.within
    gained = (
        f"In {found.subject}, {within} gained {found.field}"
        if within
        else f"{found.subject} gained {found.field}"
    )
    if found.change.required and found.validating:
        return (
            found.scenario(
                ObligationType.NEGATIVE,
                f"Verify {found.subject} now requires {found.field}",
                f"{gained}, which a request must carry",
                f"{found.carrier} omits {found.field}",
                "It is rejected, and the error names the property it lacks",
            ),
        )
    if found.sends:
        omitted = found.scenario(
            ObligationType.REGRESSION,
            f"Verify {found.subject} without the added {found.field}",
            gained,
            f"{found.carrier} omits {found.field}, as every client written before it does",
            found.asserted(
                "it is accepted, and the outcome is the one it gave before the property existed",
                "a client that does not read the added property is unaffected",
            ),
        )
        carried = found.scenario(
            ObligationType.POSITIVE,
            f"Verify {found.subject} with the added {found.field}",
            gained,
            f"{found.carrier} carries {found.field}",
            found.asserted(
                "it is accepted, its value validated, and what it changes asserted",
                "the client reads the added property and asserts its value",
            ),
            second=True,
        )
        return (omitted, carried)
    return (
        found.scenario(
            ObligationType.REGRESSION,
            f"Verify {found.subject} now returns {found.field}",
            gained,
            f"a client reads {found.carrier}",
            f"{found.field} is there, shaped as the schema declares it",
        ),
    )


def _property_removed_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """A property the schema lost: one a request may still send, or one a client still reads."""
    return (
        found.scenario(
            ObligationType.NEGATIVE,
            f"Verify {found.subject} without {found.field}",
            f"In {found.subject}, {found.within} lost {found.field}"
            if found.within
            else f"{found.subject} lost {found.field}",
            f"{found.carrier} still carries {found.field}, as clients written before do"
            if found.sends
            else f"a client that read {found.field} reads {found.carrier}",
            found.asserted(
                "whether it is rejected or ignored is asserted, not left to chance",
                "it is absent, and what the client does without it is asserted",
            ),
        ),
    )


def _ref_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A reference that now names another schema, whose two sides are unread."""
    old, new = quote_pair(found.change.old, found.change.new)
    return (
        found.scenario(
            ObligationType.REVIEW,
            f"Characterize the schema {found.place} now follows in {found.subject}",
            f"In {found.subject}, {found.place} now follows {new} where it followed {old}; a "
            "reference is compared as text, so what the two schemas differ by is unread",
            f"{found.carrier} is one the former schema fit",
            found.asserted(
                "it is accepted or rejected as the new schema says, and the difference the "
                "change makes is characterized",
                "the client reads the shape the new schema declares, and the difference the "
                "change makes is characterized",
            ),
        ),
    )


def _schema_added_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A place that had no schema and now has one."""
    whole = not found.change.place
    return (
        found.scenario(
            ObligationType.REGRESSION,
            f"Verify the schema {found.subject} now declares"
            if whole
            else f"Verify the schema {found.subject} now declares at {found.place}",
            found.changed("its schema" if whole else f"the schema of {found.place}"),
            f"{found.carrier} carries a value the new schema does not fit",
            found.asserted(
                "it is rejected, where nothing constrained it before",
                "the value a client reads fits the shape now declared",
            ),
        ),
    )


def _schema_removed_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A place whose schema is gone, so nothing declares what belongs there."""
    old = quote(found.change.old)
    whole = not found.change.place
    return (
        found.scenario(
            ObligationType.NEGATIVE,
            f"Verify what is left where {found.subject} was"
            if whole
            else f"Verify {found.subject} with the schema of {found.place} gone",
            f"{found.subject} is gone; it was {old}"
            if whole
            else f"In {found.subject}, {found.place} no longer has a schema; it was {old}",
            f"{found.carrier} carries a value the former schema rejected",
            found.asserted(
                f"what {found.actor} does with a value nothing rejects now is asserted",
                "what a client gets where no shape is declared is asserted",
            ),
        ),
    )


def _keyword_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A keyword no rule names, told by what it reads on each side."""
    keyword = quote(found.change.keyword or "keyword")
    told = found.changed(f"the {keyword} of {found.place}")
    return (
        found.scenario(
            ObligationType.REVIEW,
            f"Clarify what the changed {keyword} of {found.place} does in {found.subject}",
            f"{told}, and no rule names what it changes",
            f"{found.carrier} meets {found.place}",
            found.asserted(
                "what the keyword accepts or rejects is clarified and characterized",
                "what the keyword promises a client is clarified and characterized",
            ),
        ),
    )


def _parameter_added_scenarios(found: _Found) -> tuple[Scenario, ...]:
    """A parameter the operation gained: one every request must pass, or one it may."""
    gained = f"{found.subject} gained {found.place}"
    if found.change.required:
        return (
            found.scenario(
                ObligationType.NEGATIVE,
                f"Verify {found.subject} now requires {found.place}",
                f"{gained}, which every request must pass",
                f"a request to {found.subject} omits it",
                "It is rejected, and the error names the parameter it lacks",
            ),
        )
    omitted = found.scenario(
        ObligationType.REGRESSION,
        f"Verify {found.subject} without the added {found.place}",
        gained,
        f"a request to {found.subject} omits it, as every client written before it does",
        "The outcome is the one the operation gave before the parameter existed",
    )
    passed = found.scenario(
        ObligationType.POSITIVE,
        f"Verify {found.subject} with the added {found.place}",
        gained,
        f"a request to {found.subject} passes it",
        "What the parameter changes in the operation's answer is asserted",
        second=True,
    )
    return (omitted, passed)


def _parameter_removed_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A parameter the operation lost, which clients may still pass."""
    return (
        found.scenario(
            ObligationType.NEGATIVE,
            f"Verify {found.subject} without {found.place}",
            f"{found.subject} lost {found.place}",
            f"a request to {found.subject} still passes it, as clients written before do",
            "Whether it is rejected or ignored is asserted, and the answer is the intended one",
        ),
    )


def _parameter_required_scenario(found: _Found) -> tuple[Scenario, ...]:
    """Whether a parameter must be passed, which the delta holds on both sides."""
    now_required = found.change.required is True
    return (
        found.scenario(
            ObligationType.NEGATIVE if now_required else ObligationType.POSITIVE,
            f"Verify {found.subject} when {found.place} is omitted",
            f"In {found.subject}, {found.place} is "
            f"{'now required' if now_required else 'no longer required'}",
            f"a request to {found.subject} omits it",
            "It is rejected, and the error names the parameter it lacks"
            if now_required
            else "It is accepted, and what the operation does without the parameter is asserted",
        ),
    )


def _request_body_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A request body added or removed as a whole."""
    return (
        found.scenario(
            ObligationType.REGRESSION,
            f"Verify the request body of {found.subject}",
            found.changed("the request body"),
            f"a request to {found.subject} carries the body clients sent before",
            "It is accepted or rejected as the new declaration says, and the answer is asserted",
        ),
    )


def _request_body_required_scenario(found: _Found) -> tuple[Scenario, ...]:
    """Whether the operation needs a body at all."""
    now_required = found.change.new.strip().casefold() == "true"
    return (
        found.scenario(
            ObligationType.NEGATIVE if now_required else ObligationType.POSITIVE,
            f"Verify {found.subject} without a request body",
            f"{found.subject} "
            f"{'now needs a request body' if now_required else 'no longer needs a request body'}",
            f"a request to {found.subject} carries none",
            "It is rejected, and the rejection the operation declares is asserted"
            if now_required
            else "It is accepted, and what the operation does without a body is asserted",
        ),
    )


def _response_added_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A response the operation declares that it did not."""
    return (
        found.scenario(
            ObligationType.REGRESSION,
            f"Verify a client of {found.subject} handles {found.place}",
            f"{found.subject} now declares {found.place}, which clients did not meet",
            f"a client calls {found.subject} under the conditions that give it",
            "The client handles the added response rather than treating it as unknown",
        ),
    )


def _response_removed_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A response the operation no longer declares, which clients may still handle."""
    return (
        found.scenario(
            ObligationType.NEGATIVE,
            f"Verify what {found.subject} answers in place of {found.place}",
            f"{found.subject} no longer declares {found.place}",
            f"a client that handled it calls {found.subject}",
            "What arrives instead is asserted, and the client handles it",
        ),
    )


def _operation_added_scenario(found: _Found) -> tuple[Scenario, ...]:
    """An operation the document gained."""
    return (
        found.scenario(
            ObligationType.REGRESSION,
            f"Verify the added operation {found.subject}",
            f"The document declares {found.subject}, which it did not",
            f"a client calls {found.subject}",
            "It answers as declared, and each response it declares is asserted",
        ),
    )


def _operation_removed_scenario(found: _Found) -> tuple[Scenario, ...]:
    """An operation the document lost, which clients may still call."""
    return (
        found.scenario(
            ObligationType.NEGATIVE,
            f"Verify what answers a client that still calls {found.subject}",
            f"The document no longer declares {found.subject}",
            f"a client calls {found.subject} as it did before",
            "The failure is explicit, and clients handle it rather than hanging on it",
        ),
    )


def _media_type_added_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A media type the operation now accepts or returns."""
    return (
        found.scenario(
            ObligationType.POSITIVE,
            f"Verify {found.subject} with {found.place}",
            f"{found.subject} now declares {found.place}, which it did not",
            f"{found.carrier} uses it",
            found.asserted(
                f"it is accepted, and what {found.actor} does with that form is asserted",
                "a client that asks for that form gets it, parsed as declared",
            ),
        ),
    )


def _media_type_removed_scenario(found: _Found) -> tuple[Scenario, ...]:
    """A media type the operation no longer accepts or returns."""
    return (
        found.scenario(
            ObligationType.NEGATIVE,
            f"Verify {found.subject} without {found.place}",
            f"{found.subject} no longer declares {found.place}",
            f"{found.carrier} uses it, as clients written before do",
            found.asserted(
                "it is rejected explicitly, and the rejection is asserted",
                "what a client asking for that form gets instead is asserted",
            ),
        ),
    )


def _security_scenario(found: _Found) -> tuple[Scenario, ...]:
    """What credentials the operation, or the document, requires."""
    old, new = quote_pair(found.change.old, found.change.new)
    return (
        found.scenario(
            ObligationType.NEGATIVE,
            f"Verify who {found.subject} now admits and who it denies",
            found.changed(f"what {found.place} requires")
            if found.apart
            else f"In {found.subject}, {found.place} now requires {new} where it required {old}",
            f"a request to {found.subject} carries the former credentials, and another none"
            if found.named
            else "a request carries the former credentials, and another none",
            "Each is admitted or denied as intended, and a denial is explicit",
        ),
    )


def _server_scenario(found: _Found) -> tuple[Scenario, ...]:
    """Where the API is served from, which moves every operation for its clients."""
    old, new = quote_pair(found.change.old, found.change.new)
    return (
        found.scenario(
            ObligationType.REGRESSION,
            f"Verify clients of {found.subject} reach the API at {new}",
            found.changed("where the API is served from")
            if found.apart
            else f"In {found.subject}, where the API is served from now reads {new} where it read "
            f"{old}",
            "a client built from the document calls an operation",
            "It reaches the API at the new address, and a client built for the former one is "
            "migrated deliberately",
        ),
    )


_BUILDERS = {
    "schema_enum_change": _enum_scenarios,
    "schema_required_change": _required_scenarios,
    "schema_type_change": _type_scenarios,
    "schema_bound_change": _bound_scenarios,
    "schema_pattern_change": _pattern_scenarios,
    "schema_default_change": _default_scenarios,
    "schema_property_added": _property_added_scenarios,
    "schema_property_removed": _property_removed_scenarios,
    "schema_ref_change": _ref_scenario,
    "schema_added": _schema_added_scenario,
    "schema_removed": _schema_removed_scenario,
    "schema_keyword_change": _keyword_scenario,
    "api_parameter_added": _parameter_added_scenarios,
    "api_parameter_removed": _parameter_removed_scenario,
    "api_parameter_required_change": _parameter_required_scenario,
    "api_request_body_change": _request_body_scenario,
    "api_request_body_required_change": _request_body_required_scenario,
    "api_response_added": _response_added_scenario,
    "api_response_removed": _response_removed_scenario,
    "api_operation_added": _operation_added_scenario,
    "api_operation_removed": _operation_removed_scenario,
    "api_media_type_added": _media_type_added_scenario,
    "api_media_type_removed": _media_type_removed_scenario,
    "api_security_change": _security_scenario,
    "api_server_change": _server_scenario,
}
# The kinds of API schema delta a scenario is written from. A kind `schema_diff` makes that is
# not here keeps its category's scenarios, so one added there is still reported, if generically,
# until it is written for.
SCENARIO_KINDS = frozenset(_BUILDERS)
# How much each kind says about what to test, first to last, for a finding whose evidence holds
# several: the values a field takes before the field's own shape, and the document's last.
_ORDER = (
    "schema_enum_change",
    "schema_required_change",
    "schema_bound_change",
    "schema_pattern_change",
    "schema_type_change",
    "schema_default_change",
    "api_parameter_required_change",
    "api_request_body_required_change",
    "schema_property_added",
    "schema_property_removed",
    "api_parameter_added",
    "api_parameter_removed",
    "api_security_change",
    "api_response_added",
    "api_response_removed",
    "api_media_type_added",
    "api_media_type_removed",
    "api_request_body_change",
    "api_operation_added",
    "api_operation_removed",
    "schema_added",
    "schema_removed",
    "schema_ref_change",
    "api_server_change",
    "schema_keyword_change",
)
if set(_ORDER) != SCENARIO_KINDS:  # pragma: no cover - guards an edit, not a runtime input
    raise RuntimeError(f"Kinds out of step: {sorted(set(_ORDER) ^ SCENARIO_KINDS)}")


# The kinds that come in pairs. A finding whose evidence holds both sides says both: a response
# removed beside one added asks what arrives in its place, which the added one's scenario does
# not. The second follows the first, as a second scenario of one finding does.
_PAIRED = {
    "api_operation_added": "api_operation_removed",
    "api_media_type_added": "api_media_type_removed",
    "api_parameter_added": "api_parameter_removed",
    "api_response_added": "api_response_removed",
    "schema_added": "schema_removed",
    "schema_property_added": "schema_property_removed",
}
_PAIRED.update({removed: added for added, removed in tuple(_PAIRED.items())})


def _primary(
    behavior: BehaviorChange, changes: Mapping[str, SchemaChange]
) -> tuple[Evidence, SchemaChange] | None:
    """The evidence that best says what the finding is about, with what its delta changed.

    Evidence on the finding's own place comes first, then the kind that says most about what to
    test; among equals, the one the document writes first, as `_ORDER` and the evidence's own
    order decide.
    """
    described = [(item, changes[item.id]) for item in behavior.evidence if item.id in changes]
    if not described:
        return None
    own = (behavior.evidence[0].path, behavior.evidence[0].symbol)
    return min(
        described,
        key=lambda pair: ((pair[0].path, pair[0].symbol) != own, _ORDER.index(pair[1].kind)),
    )


def _paired(
    behavior: BehaviorChange,
    changes: Mapping[str, SchemaChange],
    evidence: Evidence,
    change: SchemaChange,
) -> tuple[Evidence, SchemaChange] | None:
    """The other side of the same family at the same place, where the finding's evidence holds
    it: the response removed beside one added, the property removed beside one added."""
    wanted = _PAIRED.get(change.kind)
    if wanted is None:
        return None
    return next(
        (
            (item, changes[item.id])
            for item in behavior.evidence
            if item.id in changes
            and changes[item.id].kind == wanted
            and (item.path, item.symbol) == (evidence.path, evidence.symbol)
        ),
        None,
    )


def schema_scenarios(
    behavior: BehaviorChange, changes: Mapping[str, SchemaChange]
) -> tuple[Scenario, ...]:
    """The scenarios an API schema finding's evidence supports, and none where no delta of a kind
    written for here describes it."""
    picked = _primary(behavior, changes)
    if picked is None:
        return ()
    evidence, change = picked
    relevance = CATEGORY_PROFILES[behavior.category].scenarios[0].relevance
    scenarios = _BUILDERS[change.kind](_Found(evidence, change, relevance))
    beside = _paired(behavior, changes, evidence, change)
    if beside is None:
        return scenarios
    found = _Found(*beside, max(0, relevance - SECOND_SCENARIO_RELEVANCE_DROP))
    return (*scenarios, *_BUILDERS[found.change.kind](found)[:1])
