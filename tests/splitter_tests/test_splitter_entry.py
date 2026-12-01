"""Tests the parsing of entries, e.g. `@article{...}` blocks."""

from textwrap import dedent

import pytest as pytest

from bibtexparser.library import Library
from bibtexparser.model import DuplicateFieldKeyBlock
from bibtexparser.model import Field
from bibtexparser.splitter import Splitter
from tests.resources import EDGE_CASE_VALUES
from tests.resources import ENCLOSINGS


@pytest.mark.parametrize(
    "field_key,value,line",
    [
        ("year", "2019", 1),
        ("month", "1", 2),
        ("author", '"John Doe"', 3),
        ("journal", "someJournalReference", 4),
    ],
)
def test_field_enclosings(field_key: str, value: str, line: int):
    """Test that the enclosings of the fields are correctly parsed.

    Valid enclosings are:
    - double quotes
    - curly braces
    - no enclosings (for integers or String references)
    """
    bibtex_str = """@article{test,
    year = 2019,
    month = 1,
    author = "John Doe",
    journal = someJournalReference
    }"""
    library: Library = Splitter(bibtex_str).split()

    assert len(library.failed_blocks) == 0
    assert len(library.entries) == 1
    assert len(library.entries[0].fields) == 4

    tested_field: Field = library.entries[0].fields_dict[field_key]
    assert tested_field.key == field_key
    assert tested_field.value == value
    assert tested_field.start_line == line


@pytest.mark.parametrize(
    "declared_block_type,expected",
    [
        ("@article", "article"),
        ("@ARTICLE", "article"),
        ("@Article", "article"),
        ("@book", "book"),
        ("@BOOK", "book"),
        ("@Book", "book"),
        ("@inbook", "inbook"),
        ("@INBOOK", "inbook"),
        ("@Inbook", "inbook"),
        ("@incollection", "incollection"),
        ("@INCOLLECTION", "incollection"),
        ("@Incollection", "incollection"),
        ("@inproceedings", "inproceedings"),
        ("@INPROCEEDINGS", "inproceedings"),
        ("@InprocEEdings", "inproceedings"),
    ],
)
def test_entry_type(declared_block_type, expected):
    """Test that the entry type is case insensitive."""
    bibtex_str = """@article{test,
    author = "John Doe"
    }"""
    bibtex_str = bibtex_str.replace("@article", declared_block_type)
    library: Library = Splitter(bibtex_str).split()

    assert len(library.failed_blocks) == 0
    assert len(library.entries) == 1
    assert library.entries[0].entry_type == expected


@pytest.mark.parametrize("field_value", EDGE_CASE_VALUES)
@pytest.mark.parametrize("enclosing", ENCLOSINGS)
def test_field_value(field_value: str, enclosing: str):
    """Test that the field values are correctly parsed.

    The primarily tested edge-cases here are special chars,
    such as curly braces, backslashes, etc. in the field values.

    We test all of them for both enclosings (double quotes and curly braces).
    """
    expected = enclosing.format(field_value)
    bibtex_str = f"""@article{{test,
    firstfield = {expected},.
    otherfield = "otherValue"
    }}"""
    library: Library = Splitter(bibtex_str).split()
    assert len(library.failed_blocks) == 0
    assert len(library.entries) == 1
    assert len(library.entries[0].fields) == 2
    assert library.entries[0].fields_dict["firstfield"].value == expected


@pytest.mark.parametrize(
    "enclosing",
    ENCLOSINGS
    + [
        pytest.param("{0}", id="no enclosing"),
    ],
)
def test_trailing_comma(enclosing: str):
    """Test that a trailing comma is correctly parsed (i.e., ignored)."""
    value_before_trailing_comma = enclosing.format("valueBeforeTrailingComma")
    bibtex_str = dedent(f"""\
    @article{{test,
        firstfield = {{some value}},
        fieldBeforeTrailingComma = {value_before_trailing_comma},
    }}

    @string{{someString = "some value"}}""")
    library: Library = Splitter(bibtex_str).split()
    assert len(library.failed_blocks) == 0
    assert len(library.entries) == 1
    assert len(library.entries[0].fields) == 2
    assert library.entries[0].fields_dict["firstfield"].value == "{some value}"
    assert (
        library.entries[0].fields_dict["fieldBeforeTrailingComma"].value
        == value_before_trailing_comma
    )

    # Make sure that subsequent blocks are still parsed correctly
    assert len(library.strings) == 1
    assert library.strings[0].value == '"some value"'
    assert library.strings[0].key == "someString"
    assert library.strings[0].start_line == 5


def test_multiple_identical_field_keys():
    bibtex_str = dedent("""\
        @article{test,
            title = {The first title},
            author = {The first author},
            title = {The second title},
            title = {The third title},
            author = {The second author},
            journal = {Some journal}
        }""")
    library: Library = Splitter(bibtex_str).split()

    assert len(library.blocks) == 1
    assert len(library.failed_blocks) == 1

    block = library.failed_blocks[0]
    assert isinstance(block, DuplicateFieldKeyBlock)

    assert "author, title" in str(block.error)
    assert "ignore_error_block" in str(block.error)

    assert block.duplicate_keys == {"author", "title"}

    assert block.ignore_error_block is not None

    title_fields = [f for f in block.ignore_error_block.fields if f.key == "title"]
    assert len(title_fields) == 3
    assert title_fields[0].value == "{The first title}"
    assert title_fields[1].value == "{The second title}"
    assert title_fields[2].value == "{The third title}"

    author_fields = [f for f in block.ignore_error_block.fields if f.key == "author"]
    assert len(author_fields) == 2
    assert author_fields[0].value == "{The first author}"
    assert author_fields[1].value == "{The second author}"

    journal_field = [f for f in block.ignore_error_block.fields if f.key == "journal"]
    assert len(journal_field) == 1
    assert journal_field[0].value == "{Some journal}"


@pytest.mark.parametrize(
    "entry_without_fields",
    [
        # common in revtex, see issue #384
        pytest.param("@article{articleTestKey}", id="without comma"),
        pytest.param("@article{articleTestKey,}", id="with comma"),
    ],
)
def test_entry_without_fields(entry_without_fields: str):
    """For motivation why we need this, please see issue #384"""
    subsequent_article = "@Article{subsequentArticle, title = {Some title}}"
    full_bibtex = f"{entry_without_fields}\n\n{subsequent_article}"
    library: Library = Splitter(full_bibtex).split()
    assert len(library.entries) == 2
    assert len(library.failed_blocks) == 0

    assert library.entries[0].key == "articleTestKey"
    assert len(library.entries[0].fields) == 0

    assert library.entries[1].key == "subsequentArticle"
    assert len(library.entries[1].fields) == 1


@pytest.mark.parametrize(
    "entry, expected",
    [
        # See issue #396
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = 10 # "~" # jan}',
            r'10 # "~" # jan',
            id="inner quotes",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = 10 # "~" # jan,}',
            r'10 # "~" # jan',
            id="inner quotes + comma",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = 10 # "~" # jan, author = "Paul"}',
            r'10 # "~" # jan',
            id="inner quotes + other field",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = "~" # jan}',
            r'"~" # jan',
            id=r"starting quotes",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = "~" # jan, }',
            r'"~" # jan',
            id=r"starting quotes + comma",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = "~" # jan, author = "Paul"}',
            r'"~" # jan',
            id="starting quotes + other field",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = jan # "~"}',
            r'jan # "~"',
            id=r"ending quotes",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = jan # "~",}',
            r'jan # "~"',
            id=r"ending quotes + comma",
        ),
        pytest.param(
            r'@INBOOK{inbook-full, relevant_field = jan # "~", author = "Paul"}',
            r'jan # "~"',
            id="ending quotes + other field",
        ),
    ],
)
def test_entry_with_concatenated_field(entry, expected):
    """For motivation why we need this, please see issue #384"""
    library: Library = Splitter(entry).split()
    assert len(library.entries) == 1
    assert len(library.failed_blocks) == 0
    assert library.entries[0]["relevant_field"] == expected


@pytest.mark.parametrize(
    "entry",
    [
        # common in revtex, see issue #384
        pytest.param("@Article {articleTestKey, title = {Some title}}", id="single whitespace"),
        pytest.param("@Article  {articleTestKey, title = {Some title}}", id="double whitespace"),
        pytest.param("@Article\t{articleTestKey, title = {Some title}}", id="tab"),
        pytest.param(
            "@Article \t {articleTestKey, title = {Some title}}",
            id="tab and whitespaces",
        ),
    ],
)
def test_entry_with_space_before_bracket(entry: str):
    """For motivation why we need this, please see issue #391"""
    some_previous_entry = (
        "@article{normal_entry, title = {The first title}, author = {The first author} }"
    )

    full_bibtex = f"{some_previous_entry}\n\n{entry}\n\n"
    library: Library = Splitter(full_bibtex).split()
    assert len(library.blocks) == 2
    assert len(library.entries) == 2
    assert len(library.failed_blocks) == 0

    assert library.entries[0].key == "normal_entry"
    assert len(library.entries[0].fields) == 2

    assert library.entries[1].entry_type == "article"
    assert library.entries[1].key == "articleTestKey"
    assert len(library.entries[1].fields) == 1


@pytest.mark.parametrize(
    "bibtex_str, expected_title",
    [
        # Issue #487: {"} escape sequence for quotes in double-quoted fields
        pytest.param(
            '@inproceedings{test, title = "Comments on {"}Filenames and Fonts{"}"}',
            '"Comments on {"}Filenames and Fonts{"}"',
            id="escaped quotes in title",
        ),
        pytest.param(
            '@article{test, title = "The {"}LaTeX{"} Project"}',
            '"The {"}LaTeX{"} Project"',
            id="escaped quotes around word",
        ),
        pytest.param(
            '@article{test, title = "Single {"} quote"}',
            '"Single {"} quote"',
            id="single escaped quote",
        ),
        # Ensure brace-delimited fields still work correctly
        pytest.param(
            '@article{test, title = {Contains "quotes" inside}}',
            '{Contains "quotes" inside}',
            id="quotes in brace-delimited field",
        ),
        # Ensure {"} as complete field value works (brace-delimited)
        pytest.param(
            '@article{test, title = {"}}',
            '{"}',
            id="just a quote in braces",
        ),
    ],
)
def test_escaped_quotes_in_field_value(bibtex_str: str, expected_title: str):
    """Test parsing of {"} escape sequence in double-quoted fields.

    Per ttb_en.pdf page 20, {"} is used to include a literal
    double quote character within a double-quoted field value.

    See: https://github.com/sciunto-org/python-bibtexparser/issues/487
    """
    library: Library = Splitter(bibtex_str).split()
    assert len(library.failed_blocks) == 0
    assert len(library.entries) == 1
    assert library.entries[0].fields_dict["title"].value == expected_title


@pytest.mark.parametrize(
    "entry, dangling_key",
    [
        pytest.param(
            "@article{test, title = {Some title}, year}",
            "year",
            id="dangling key after regular field",
        ),
        pytest.param(
            "@article{test, title = {Some title},\n    year\n}",
            "year",
            id="dangling key on its own line",
        ),
        pytest.param("@article{test, title}", "title", id="entry with only a dangling key"),
    ],
)
def test_entry_with_dangling_key(entry: str, dangling_key: str):
    """A key without a `=` and value must not be silently dropped.

    Such an entry is malformed and must end up in the failed blocks,
    instead of being reported as a successfully parsed (but incomplete) entry.
    """
    subsequent_article = "@Article{subsequentArticle, title = {Some title}}"
    full_bibtex = f"{entry}\n\n{subsequent_article}"
    library: Library = Splitter(full_bibtex).split()

    assert len(library.failed_blocks) == 1
    assert dangling_key in library.failed_blocks[0].error.abort_reason
    assert library.failed_blocks[0].raw == entry

    assert len(library.entries) == 1
    assert library.entries[0].key == "subsequentArticle"
    assert len(library.entries[0].fields) == 1


@pytest.mark.parametrize(
    "entry",
    [
        pytest.param("@article{test, title = {Some title}}", id="regular last field"),
        pytest.param("@article{test, title = {Some title}, }", id="trailing comma"),
        pytest.param("@article{test, title = {Some title},\n}", id="trailing comma and newline"),
        pytest.param('@article{test, title = "Some title", }', id="quoted, trailing comma"),
        pytest.param("@article{test, title = SomeString, }", id="unenclosed, trailing comma"),
        pytest.param("@article{test, title = {Some {nested} title}}", id="nested braces"),
    ],
)
def test_entry_without_dangling_key_is_not_aborted(entry: str):
    """Entries legally ending in `}` (with or without trailing comma) still parse cleanly."""
    library: Library = Splitter(entry).split()
    assert len(library.failed_blocks) == 0
    assert len(library.entries) == 1
    assert len(library.entries[0].fields) == 1
    assert library.entries[0].fields[0].key == "title"


@pytest.mark.parametrize("opening, closing", [("{", "}"), ("(", ")")])
def test_a_quote_inside_a_brace_group_does_not_end_the_value(opening: str, closing: str):
    title = '"A survey of {"a}-marked vowels"'
    source = f"@article{opening}quoted, title = {title}, year = {{2024}}{closing}"

    library = Splitter(source).split()

    assert len(library.blocks) == 1
    assert library.failed_blocks == []
    assert library.entries[0]["title"] == title
    assert library.entries[0]["year"] == "{2024}"
