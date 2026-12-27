import pytest

from bibtexparser import Library
from bibtexparser import parse_string
from bibtexparser import write_string
from bibtexparser.middlewares import InsertStringReferencesMiddleware
from bibtexparser.middlewares.enclosing import RemoveEnclosingMiddleware
from bibtexparser.middlewares.interpolate import ResolveStringReferencesMiddleware
from bibtexparser.model import Entry
from bibtexparser.model import Field
from bibtexparser.model import String
from bibtexparser.splitter import Splitter

bibtex_string = """
@string{test_note = "This is a test note."}

@article{test_article,
  author  = "Smith, John",
  title   = "A Test Article",
  journal = "Journal of Testing",
  year    = "2022",
  note    = test_note
}

"""


def test_string_interpolation_middleware_interpolates_string():
    original_lib = Splitter(bibtex_string).split()

    # Prerequisite
    assert original_lib.entries_dict["test_article"].fields_dict["note"].value == "test_note"

    # Apply middleware
    m = ResolveStringReferencesMiddleware(allow_inplace_modification=False)
    changed_library = m.transform(original_lib)

    assert original_lib is not changed_library
    assert (
        changed_library.entries_dict["test_article"].fields_dict["note"].value
        == '"This is a test note."'
    )


def test_string_interpolation_is_case_insensitive():
    bibtex = """
    @string{lowercase = "Lower Case Note."}
    @string{UPPERCASE = "Upper Case Note."}

    @article{test_article,
      note    = LOWERCASE,
      comment = uppercase
    }
    """
    library = Splitter(bibtex).split()

    m = ResolveStringReferencesMiddleware()
    library = m.transform(library)

    fields = library.entries_dict["test_article"].fields_dict
    assert fields["note"].value == '"Lower Case Note."'
    assert fields["comment"].value == '"Upper Case Note."'


def test_warning_is_raised_if_enclosings_are_removed():
    original_lib = Splitter(bibtex_string).split()
    m = RemoveEnclosingMiddleware(allow_inplace_modification=False)
    no_enclosing_library = m.transform(original_lib)

    with pytest.warns(UserWarning) as record:
        m = ResolveStringReferencesMiddleware(allow_inplace_modification=False)
        m.transform(no_enclosing_library)

    assert len(record) == 1
    assert "RemoveEnclosing" in record[0].message.args[0]


_EXPORT_BIBTEX = """
@string{jan = "January"}
@string{my_journal = "Journal of Testing"}
@string{unused_str = "Never Referenced"}
@string{ext_str = "External Venue"}

@article{test_article,
  title   = {A Test Article},
  journal = my_journal,
  month   = jan,
  note    = ext_str,
  year    = 2022
}
"""


def test_insert_string_references_all_roundtrip():
    library = parse_string(_EXPORT_BIBTEX)

    written = write_string(library, prepend_middleware=[InsertStringReferencesMiddleware()])

    assert "@string{jan = {January}}" in written
    assert "@string{my_journal = {Journal of Testing}}" in written
    assert "@string{unused_str = {Never Referenced}}" in written
    assert "@string{ext_str = {External Venue}}" in written
    assert "journal = my_journal" in written
    assert "month = jan" in written
    assert "note = ext_str" in written
    assert "title = {A Test Article}" in written

    # Default write_string must not mutate caller library.
    assert library.entries_dict["test_article"]["journal"] == "Journal of Testing"
    assert len(library.strings) == 4

    reparsed = parse_string(written)
    assert reparsed.failed_blocks == []
    assert reparsed.entries_dict["test_article"]["journal"] == "Journal of Testing"
    assert reparsed.entries_dict["test_article"]["month"] == "January"
    assert reparsed.entries_dict["test_article"]["note"] == "External Venue"


def test_insert_string_references_used_only():
    library = parse_string(_EXPORT_BIBTEX)

    written = write_string(
        library, prepend_middleware=[InsertStringReferencesMiddleware(include_strings="used")]
    )

    assert "@string{jan = {January}}" in written
    assert "@string{my_journal = {Journal of Testing}}" in written
    assert "@string{ext_str = {External Venue}}" in written
    assert "unused_str" not in written
    assert "journal = my_journal" in written
    assert "month = jan" in written


def test_insert_string_references_except_common():
    library = parse_string(_EXPORT_BIBTEX)

    written = write_string(
        library,
        prepend_middleware=[InsertStringReferencesMiddleware(include_strings="except_common")],
    )

    assert "@string{jan =" not in written
    assert "@string{my_journal = {Journal of Testing}}" in written
    assert "@string{unused_str = {Never Referenced}}" in written
    assert "@string{ext_str = {External Venue}}" in written
    assert "month = jan" in written
    assert "journal = my_journal" in written


def test_insert_string_references_except_excluded_case_insensitive():
    library = parse_string(_EXPORT_BIBTEX)

    written = write_string(
        library,
        prepend_middleware=[
            InsertStringReferencesMiddleware(
                include_strings="except_excluded", excluded_strings=["EXT_STR", "unused_str"]
            )
        ],
    )

    assert "@string{jan = {January}}" in written
    assert "@string{my_journal = {Journal of Testing}}" in written
    assert "@string{ext_str =" not in written
    assert "@string{unused_str =" not in written
    assert "note = ext_str" in written


def test_insert_string_references_preserves_existing_and_transitive_refs():
    library = Library(
        blocks=[
            String(key="base", value="Proc."),
            String(key="combo", value='base # " Conf"', enclosing="no-enclosing"),
            String(key="other", value="Other"),
            String(key="unused", value="Unused"),
            Entry(
                entry_type="inproceedings",
                key="p1",
                fields=[
                    Field(key="booktitle", value="combo", enclosing="no-enclosing"),
                    Field(key="note", value="Other"),
                    Field(key="series", value='base # " Conf"'),
                ],
            ),
        ]
    )

    result = InsertStringReferencesMiddleware(
        include_strings="used", allow_inplace_modification=False
    ).transform(library)

    # Original library is untouched when allow_inplace_modification=False.
    assert library.entries_dict["p1"]["note"] == "Other"
    assert len(library.strings) == 4

    assert sorted(s.key for s in result.strings) == ["base", "combo", "other"]
    p1 = result.entries_dict["p1"]
    assert p1.fields_dict["booktitle"].value == "combo"
    assert p1.fields_dict["booktitle"].enclosing == "no-enclosing"
    assert p1.fields_dict["note"].value == "other"
    assert p1.fields_dict["note"].enclosing == "no-enclosing"
    assert p1.fields_dict["series"].value == 'base # " Conf"'
    assert p1.fields_dict["series"].enclosing is None
    assert p1.parser_metadata["InsertStringReferences"] == ["note"]


def test_insert_string_references_handles_cyclic_strings_and_ignores_quoted_tokens():
    library = Library(
        blocks=[
            String(key="a", value="b", enclosing="no-enclosing"),
            String(key="b", value="a", enclosing="no-enclosing"),
            String(key="secret", value="Secret"),
            Entry(
                entry_type="misc",
                key="m1",
                fields=[
                    Field(key="note", value='a # " secret" # {secret}', enclosing="no-enclosing"),
                ],
            ),
        ]
    )

    result = InsertStringReferencesMiddleware(
        include_strings="used", allow_inplace_modification=False
    ).transform(library)

    assert sorted(s.key for s in result.strings) == ["a", "b"]


def test_insert_string_references_shadowed_key_and_duplicate_values():
    library = Library(
        blocks=[
            String(key="first", value="Shared"),
            String(key="second", value="Shared"),
            String(key="dup", value="Old"),
            String(key="DUP", value="New"),
            Entry(
                entry_type="misc",
                key="m1",
                fields=[
                    Field(key="a", value="Shared"),
                    Field(key="b", value="Old"),
                    Field(key="c", value="New"),
                ],
            ),
        ]
    )

    result = InsertStringReferencesMiddleware(allow_inplace_modification=False).transform(library)
    fields = result.entries_dict["m1"].fields_dict
    assert fields["a"].value == "first"
    assert fields["a"].enclosing == "no-enclosing"
    assert fields["b"].value == "Old"
    assert fields["b"].enclosing is None
    assert fields["c"].value == "DUP"
    assert fields["c"].enclosing == "no-enclosing"


@pytest.mark.parametrize(
    "kwargs, exc_type",
    [
        ({"include_strings": "invalid"}, ValueError),
        ({"include_strings": "except_excluded"}, ValueError),
        ({"include_strings": "all", "excluded_strings": ["jan"]}, ValueError),
        ({"include_strings": "used", "excluded_strings": ["jan"]}, ValueError),
        ({"include_strings": "except_common", "excluded_strings": ["jan"]}, ValueError),
        ({"include_strings": "except_excluded", "excluded_strings": "jan"}, TypeError),
    ],
)
def test_insert_string_references_invalid_arguments(kwargs, exc_type):
    with pytest.raises(exc_type):
        InsertStringReferencesMiddleware(**kwargs)


def test_insert_string_references_skips_non_string_and_invalid_keys():
    library = Library(
        blocks=[
            String(key="bad key", value="Bad"),
            String(key="foo\\", value="OddSlash"),
            String(key="foo\\\\", value="EvenSlash"),
            String(key="123", value="NumericKey"),
            String(key="valid", value="12"),
            Entry(
                entry_type="misc",
                key="m1",
                fields=[
                    Field(key="month", value=12),
                    Field(key="note", value="Bad"),
                    Field(key="title", value="OddSlash"),
                    Field(key="booktitle", value="EvenSlash"),
                    Field(key="journal", value="NumericKey"),
                    Field(key="volume", value="12"),
                    Field(key="year", value="2022"),
                ],
            ),
        ]
    )

    result = InsertStringReferencesMiddleware(allow_inplace_modification=False).transform(library)
    fields = result.entries_dict["m1"].fields_dict
    assert fields["month"].value == 12
    assert fields["note"].value == "Bad"
    assert fields["note"].enclosing is None
    assert fields["title"].value == "OddSlash"
    assert fields["title"].enclosing is None
    assert fields["booktitle"].value == "foo\\\\"
    assert fields["booktitle"].enclosing == "no-enclosing"
    assert fields["journal"].value == "NumericKey"
    assert fields["journal"].enclosing is None
    assert fields["volume"].value == "valid"
    assert fields["volume"].enclosing == "no-enclosing"

    written = write_string(result)
    reparsed = parse_string(written)
    assert reparsed.failed_blocks == []
    assert reparsed.entries_dict["m1"]["title"] == "OddSlash"
    assert reparsed.entries_dict["m1"]["booktitle"] == "EvenSlash"
    assert reparsed.entries_dict["m1"]["journal"] == "NumericKey"
    assert reparsed.entries_dict["m1"]["year"] == "2022"


def test_insert_string_references_used_drops_shadowed_string_with_unused_dep():
    bibtex = (
        '@string{dep = "UnusedDep"}\n'
        '@string{dup = dep # " Old"}\n'
        '@string{DUP = "New"}\n'
        "@misc{m1, note = {New}}"
    )
    library = parse_string(bibtex)
    assert library.failed_blocks == []

    written = write_string(
        library, prepend_middleware=[InsertStringReferencesMiddleware(include_strings="used")]
    )

    assert "@string{dep =" not in written
    assert "@string{dup =" not in written
    assert "@string{DUP = {New}}" in written
    assert "note = DUP" in written

    reparsed = parse_string(written)
    assert reparsed.failed_blocks == []
    assert reparsed.entries_dict["m1"]["note"] == "New"


def test_insert_string_references_first_active_definition_order():
    bibtex = (
        '@string{a = "Old"}\n'
        '@string{b = "Shared"}\n'
        '@string{A = "Shared"}\n'
        "@misc{m1, note = {Shared}}"
    )
    library = parse_string(bibtex)
    assert library.failed_blocks == []

    written = write_string(
        library, prepend_middleware=[InsertStringReferencesMiddleware(include_strings="used")]
    )

    assert "note = b" in written
    assert "@string{b = {Shared}}" in written
    assert "@string{a =" not in written
    assert "@string{A =" not in written


def test_insert_string_references_needs_the_definition_above_the_entry():
    bibtex = (
        "@misc{above, note = {Shared}}\n"
        '@string{shared = "Shared"}\n'
        "@misc{below, note = {Shared}}"
    )

    written = write_string(
        parse_string(bibtex), prepend_middleware=[InsertStringReferencesMiddleware()]
    )

    above, below = written.split("@string{shared = {Shared}}")
    assert "note = {Shared}" in above
    assert "note = shared" in below


def test_insert_string_references_used_keeps_strings_of_preambles():
    bibtex = (
        '@string{base = "\\newcommand"}\n'
        '@string{pre = base # "{\\noop}[1]{}"}\n'
        '@string{unused = "Unused"}\n'
        '@preamble{"unused" # pre}\n'
        "@misc{m1, note = {Note}}"
    )

    written = write_string(
        parse_string(bibtex),
        prepend_middleware=[InsertStringReferencesMiddleware(include_strings="used")],
    )

    assert "@string{base = " in written
    assert "@string{pre = " in written
    assert "@string{unused" not in written


def test_insert_string_references_except_common_keeps_months_with_another_value():
    bibtex = (
        '@string{jan = "Janvier"}\n'
        '@string{feb = "February"}\n'
        '@string{MAR = "March"}\n'
        '@string{mar = "Mars"}\n'
        "@misc{m1, month = {Janvier}}\n"
        "@misc{m2, month = {February}}"
    )

    written = write_string(
        parse_string(bibtex),
        prepend_middleware=[InsertStringReferencesMiddleware(include_strings="except_common")],
    )

    assert "@string{jan = {Janvier}}" in written
    assert "month = jan" in written
    assert "@string{feb" not in written
    assert "month = feb" in written
    # A style only knows the standard value, so both definitions of the key stay.
    assert "@string{MAR = {March}}" in written
    assert "@string{mar = {Mars}}" in written
