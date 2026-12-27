import re
import warnings
from collections.abc import Collection
from copy import deepcopy
from typing import Any

from bibtexparser.library import Library
from bibtexparser.model import Entry
from bibtexparser.model import Field
from bibtexparser.model import String

from .enclosing import REMOVED_ENCLOSING_KEY
from .enclosing import _unescaped
from .middleware import LibraryMiddleware
from .month import _MONTH_ABBREV_TO_FULL

_STRING_DEFINITION_STRATEGIES = ("all", "used", "except_common", "except_excluded")
_REFERENCE_TOKEN = re.compile(r"[^\s#{}\",=]+")
_UNENCLOSED_DELIMS = re.compile(r"\\[\\{}\"]|[{}\"]")


def _value_is_nonstring_or_enclosed(value: Any) -> bool:
    """Check if value is an int or enclosed in curly braces."""
    if not isinstance(value, str):
        return True
    if value.startswith('"') and value.endswith('"'):
        return True
    if value.startswith("{") and value.endswith("}"):
        return True
    return False


class ResolveStringReferencesMiddleware(LibraryMiddleware):
    """Replace strings references with their values."""

    # docstr-coverage: inherited
    def __init__(self, allow_inplace_modification: bool = True):
        super().__init__(allow_inplace_modification)

    # docstr-coverage: inherited
    @classmethod
    def metadata_key(cls) -> str:
        return "ResolveStringReferences"

    # docstr-coverage: inherited
    def transform(self, library: Library) -> Library:
        if not self.allow_inplace_modification:
            library = deepcopy(library)

        # BibTeX string keys are case-insensitive; later definitions win.
        string_values = {key.lower(): s.value for key, s in library.strings_dict.items()}

        entry: Entry
        raised_enclosing_warning = False
        for entry in library.entries:
            resolved_fields = list()
            if not raised_enclosing_warning and REMOVED_ENCLOSING_KEY in entry.parser_metadata:
                raised_enclosing_warning = True
                warnings.warn(
                    (
                        "The RemoveEnclosingMiddleware must not run before "
                        "the ResolveStringReferencesMiddleware. "
                        "We continue, but string interpolation is likely to fail, "
                        "or to be too aggressive (i.e., replace too many strings)."
                    ),
                    UserWarning,
                )

            field: Field
            for field in entry.fields:
                if _value_is_nonstring_or_enclosed(field.value):
                    continue
                try:
                    field.value = string_values[field.value.lower()]
                except KeyError:
                    continue
                resolved_fields.append(field.key)

            if resolved_fields:
                entry.parser_metadata[self.metadata_key()] = resolved_fields

        return library


def _extract_references(value: str) -> set[str]:
    """Extract lower-cased string reference tokens outside braces and quotes."""
    refs: set[str] = set()
    depth = 0
    in_quotes = False
    segment_start = 0

    for match in _unescaped(_UNENCLOSED_DELIMS, value):
        char = match.group()
        if char == "{":
            if depth == 0 and not in_quotes:
                refs.update(
                    t.lower()
                    for t in _REFERENCE_TOKEN.findall(value[segment_start : match.start()])
                )
            depth += 1
        elif char == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and not in_quotes:
                    segment_start = match.end()
        elif char == '"' and depth == 0:
            if not in_quotes:
                refs.update(
                    t.lower()
                    for t in _REFERENCE_TOKEN.findall(value[segment_start : match.start()])
                )
                in_quotes = True
            else:
                in_quotes = False
                segment_start = match.end()

    if depth == 0 and not in_quotes:
        refs.update(t.lower() for t in _REFERENCE_TOKEN.findall(value[segment_start:]))
    return refs


def _is_valid_string_key(key: str) -> bool:
    """Whether ``key`` can be written as a bare BibTeX string reference."""
    if not _REFERENCE_TOKEN.fullmatch(key) or key.isdigit():
        return False
    # An odd trailing backslash run escapes the delimiter following the key.
    return (len(key) - len(key.rstrip("\\"))) % 2 == 0


def _common_string_keys(library: Library) -> set[str]:
    """Month abbreviations whose ``@string`` definitions, if any, all hold the standard value."""
    custom = {
        string.key.lower()
        for string in library.strings
        if string.enclosing == "no-enclosing"
        or string.value != _MONTH_ABBREV_TO_FULL.get(string.key.lower())
    }
    return set(_MONTH_ABBREV_TO_FULL) - custom


def _collect_used_string_keys(library: Library, effective_strings: dict[str, String]) -> set[str]:
    """Collect lower-cased ``@string`` keys referenced by entries and preambles.

    References in the values of the collected strings are followed.
    """
    pending: set[str] = set()
    for preamble in library.preambles:
        if isinstance(preamble.value, str):
            pending.update(_extract_references(preamble.value))
    for entry in library.entries:
        for field in entry.fields:
            if isinstance(field.value, str) and field.enclosing == "no-enclosing":
                pending.update(_extract_references(field.value))

    used: set[str] = set()
    while pending:
        key = pending.pop()
        if key in used or key not in effective_strings:
            continue
        used.add(key)
        string = effective_strings[key]
        if isinstance(string.value, str) and string.enclosing == "no-enclosing":
            pending.update(_extract_references(string.value))
    return used


class InsertStringReferencesMiddleware(LibraryMiddleware):
    """Replace field values with references to ``@string`` definitions.

    This is the counterpart to :class:`ResolveStringReferencesMiddleware`.
    When an entry field value matches the value of an active ``@string`` block,
    it is replaced with that string's key and marked with
    ``field.enclosing = "no-enclosing"`` so that :class:`AddEnclosingMiddleware`
    writes it as a bare BibTeX string reference.

    BibTeX only knows the strings defined above an entry. A field is thus only
    replaced if the ``@string`` block comes before the entry in the library.

    When multiple active ``@string`` definitions share the same value, the first
    definition in the library wins. When multiple definitions share the same key
    (case-insensitively), the later definition wins, matching
    :class:`ResolveStringReferencesMiddleware`.

    The ``include_strings`` parameter selects which ``@string`` definitions are
    retained in the transformed library (this does not change which strings are
    eligible for substitution in entry fields):

    - ``"all"``: keep all ``@string`` definitions (default).
    - ``"used"``: keep only ``@string`` definitions referenced by entries or
      preambles (including pre-existing unenclosed references and transitive
      references from kept ``@string`` blocks).
    - ``"except_common"``: keep all ``@string`` definitions except the BibTeX
      month abbreviations (``jan`` through ``dec``) with their standard value,
      e.g. ``January``.
    - ``"except_excluded"``: keep all ``@string`` definitions except the keys
      passed in ``excluded_strings``.

    Keys in ``excluded_strings`` are compared case-insensitively.
    """

    def __init__(
        self,
        include_strings: str = "all",
        excluded_strings: Collection[str] | None = None,
        allow_inplace_modification: bool = True,
    ):
        """
        :param include_strings: Strategy selecting which ``@string`` definitions
            to retain: ``"all"``, ``"used"``, ``"except_common"``, or
            ``"except_excluded"``.
        :param excluded_strings: Collection of ``@string`` keys to omit when
            ``include_strings="except_excluded"`` (case-insensitive).
        :param allow_inplace_modification: Whether the middleware may modify the
            passed library in place.
        """
        super().__init__(allow_inplace_modification)

        if include_strings not in _STRING_DEFINITION_STRATEGIES:
            raise ValueError(
                f"include_strings must be one of {_STRING_DEFINITION_STRATEGIES}, "
                f"not {include_strings!r}"
            )
        if include_strings == "except_excluded" and excluded_strings is None:
            raise ValueError(
                "excluded_strings must be provided when include_strings='except_excluded'."
            )
        if include_strings != "except_excluded" and excluded_strings is not None:
            raise ValueError(
                "excluded_strings can only be used when include_strings='except_excluded'."
            )
        if isinstance(excluded_strings, str):
            raise TypeError("excluded_strings must be a collection of string keys, not str.")

        self._include_strings = include_strings
        self._excluded_strings = (
            frozenset(key.lower() for key in excluded_strings)
            if excluded_strings is not None
            else frozenset()
        )

    # docstr-coverage: inherited
    @classmethod
    def metadata_key(cls) -> str:
        return "InsertStringReferences"

    # docstr-coverage: inherited
    def transform(self, library: Library) -> Library:
        if not self.allow_inplace_modification:
            library = deepcopy(library)

        # BibTeX string keys are case-insensitive; later definitions win.
        effective_strings: dict[str, String] = {
            block.key.lower(): block for block in library.blocks if isinstance(block, String)
        }

        # BibTeX reads a file from top to bottom, so an entry can only refer to
        # the strings above it.
        value_to_key: dict[str, str] = {}
        for block in library.blocks:
            if isinstance(block, String):
                if (
                    block is effective_strings[block.key.lower()]
                    and isinstance(block.value, str)
                    and block.enclosing != "no-enclosing"
                    and _is_valid_string_key(block.key)
                ):
                    value_to_key.setdefault(block.value, block.key)
            elif isinstance(block, Entry):
                self._insert_references(block, value_to_key)

        return self._drop_strings(library, effective_strings)

    def _insert_references(self, entry: Entry, value_to_key: dict[str, str]) -> None:
        """Replace the field values of an entry that equal the value of a string."""
        replaced_fields: list[str] = []
        for field in entry.fields:
            if not isinstance(field.value, str) or field.enclosing == "no-enclosing":
                continue
            key = value_to_key.get(field.value)
            if key is None:
                continue
            field.value = key
            field.enclosing = "no-enclosing"
            replaced_fields.append(field.key)

        if replaced_fields:
            entry.parser_metadata[self.metadata_key()] = replaced_fields

    def _drop_strings(self, library: Library, effective_strings: dict[str, String]) -> Library:
        """The library without the strings that ``include_strings`` excludes."""
        if self._include_strings == "all":
            return library
        if self._include_strings == "used":
            used_keys = _collect_used_string_keys(library, effective_strings)
            keep = {id(effective_strings[key]) for key in used_keys}
            drop = {id(string) for string in library.strings} - keep
        else:
            excluded_keys = (
                _common_string_keys(library)
                if self._include_strings == "except_common"
                else self._excluded_strings
            )
            drop = {id(s) for s in library.strings if s.key.lower() in excluded_keys}
        if not drop:
            return library
        # Building a new library is linear, removing blocks one by one is not.
        blocks = [block for block in library.blocks if id(block) not in drop]
        return Library(blocks=blocks, fail_on_duplicate_key=False)


# TODO Middleware to resolve Crossref
