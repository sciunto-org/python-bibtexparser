"""Testing the latex de- and encoding middleware.

Note: All encoding/decoding is done using the pylatexenc library.
Thus, we merely test that the middleware is correctly configured."""

import re
from copy import deepcopy

import pytest
from pylatexenc.latex2text import LatexNodes2Text

import bibtexparser
from bibtexparser import Library
from bibtexparser.exceptions import PartialMiddlewareException
from bibtexparser.middlewares.latex_encoding import LatexDecodingMiddleware
from bibtexparser.middlewares.latex_encoding import LatexEncodingMiddleware
from bibtexparser.middlewares.latex_encoding import _PyStringTransformerMiddleware
from bibtexparser.middlewares.names import MergeCoAuthors
from bibtexparser.middlewares.names import MergeNameParts
from bibtexparser.middlewares.names import NameParts
from bibtexparser.middlewares.names import SeparateCoAuthors
from bibtexparser.middlewares.names import SplitNameParts
from bibtexparser.model import Entry
from bibtexparser.model import Field
from bibtexparser.model import MiddlewareErrorBlock
from bibtexparser.model import String
from tests.middleware_tests.middleware_test_util import assert_inplace_is_respected
from tests.middleware_tests.middleware_test_util import assert_nonfield_entry_attributes_unchanged


@pytest.mark.parametrize(
    "latex_string,expected_decoded_string",
    [
        pytest.param(r"some \textbf{bold} text", "some bold text", id=r"\textbf"),
        pytest.param(r"Kristoffer H\o{}gsbro Rose", "Kristoffer Høgsbro Rose", id=r"\o{}"),
        pytest.param(r"Einstein $ e=m_c^2 $", "Einstein $ e=m_c^2 $", id=r"Keep math mode"),
        pytest.param(r"I payed \$10", "I payed $10", id=r"Keep \$"),
        pytest.param("Cats & Dogs", "Cats & Dogs", id="literal ampersand"),
        pytest.param(r"Cats \& Dogs", "Cats & Dogs", id="escaped ampersand"),
        pytest.param("R&D & A&B", "R&D & A&B", id="multiple ampersands"),
        pytest.param(
            r"\textit{Research & Development}", "Research & Development", id="macro ampersand"
        ),
        pytest.param(r"$a & b$", r"$a & b$", id="math ampersand"),
        pytest.param(
            r"\url{https://example.org/?a=1&b=2}",
            "https://example.org/?a=1&b=2",
            id="url ampersand",
        ),
        pytest.param(
            r"{Walther Andreas} Muller",
            "Walther Andreas Muller",
            id=r"Remove braces-wrapping",
        ),
        pytest.param(r"See \url{mweiss.ch}", r"See mweiss.ch", id=r"Remove \url{...}"),
        pytest.param(
            r"See \url{https://human_resources.com",
            r"See https://human_resources.com",
            id="Keep special chars in url",
        ),
        pytest.param(
            r"One Two and Three{\'\i}abc-Four{\'\i}def",
            "One Two and Threeíabc-Fourídef",
            id=r"Remove braces-wrapping",
        ),
    ],
)
def test_latex_special_chars_decoding(latex_string, expected_decoded_string):
    """Test that latex special chars are decoded correctly,

    with default settings (math mode disabled, keep braces)"""
    input_entry = _entry_with_latex_string(latex_string)
    library = Library([input_entry])
    original_copy = deepcopy(input_entry)

    middleware = LatexDecodingMiddleware(allow_inplace_modification=True)
    transformed_library = middleware.transform(library)

    assert len(transformed_library.entries) == 1
    assert len(transformed_library.blocks) == 1

    transformed_entry = transformed_library.entries[0]
    transformed_field = transformed_entry.fields_dict["tested_field"]

    assert transformed_field.value == expected_decoded_string

    # Make sure other attributes are not changed
    assert_nonfield_entry_attributes_unchanged(original_copy, transformed_entry)


@pytest.mark.parametrize(
    "human_string ,expected_latex_string",
    [
        pytest.param("Kristoffer Høgsbro Rose", r"Kristoffer H{\o}gsbro Rose", id=r"\o{}"),
        pytest.param(r"Einstein $ e=m_c^2 $", r"Einstein $ e=m_c^2 $", id=r"Keep math mode"),
        pytest.param(
            r"$x_1$ 50% & café $y_2$",
            r"$x_1$ 50\% \& caf\'e $y_2$",
            id="Encode prose between inline formulas",
        ),
        pytest.param(
            r"$$x_1$$ 50% $$y_2$$",
            r"$$x_1$$ 50\% $$y_2$$",
            id="Encode prose between display formulas",
        ),
        pytest.param(
            r"$x = \$5 + y_1$ & $z$",
            r"$x = \$5 + y_1$ \& $z$",
            id="Ignore escaped dollars within formulas",
        ),
        pytest.param(r"I payed $10", r"I payed \$10", id=r"Escape $"),
        pytest.param(
            r"See https://mweiss.ch",
            r"See \url{https://mweiss.ch}",
            id=r"\url{...} for https",
        ),
        pytest.param(
            r"See http://mweiss.ch",
            r"See \url{http://mweiss.ch}",
            id=r"\url{...} for http",
        ),
        pytest.param(r"See www.mweiss.ch", r"See \url{www.mweiss.ch}", id=r"\url{...} for www."),
        pytest.param(
            r"See https://www.mweiss.ch",
            r"See \url{https://www.mweiss.ch}",
            id=r"\url{...} for https://www.",
        ),
    ],
)
def test_latex_special_chars_encoding(human_string, expected_latex_string):
    """Test that latex special chars are encoded correctly,

    with default settings (math mode disabled, keep braces)"""
    input_entry = _entry_with_latex_string(human_string)
    library = Library([input_entry])
    original_copy = deepcopy(input_entry)

    middleware = LatexEncodingMiddleware(allow_inplace_modification=True)
    transformed_library = middleware.transform(library)

    assert len(transformed_library.entries) == 1
    assert len(transformed_library.blocks) == 1

    transformed_entry = transformed_library.entries[0]
    transformed_field = transformed_entry.fields_dict["tested_field"]

    assert transformed_field.value == expected_latex_string

    # Make sure other attributes are not changed
    assert_nonfield_entry_attributes_unchanged(original_copy, transformed_entry)


@pytest.mark.parametrize(
    "middleware_class,input_value,expected_value",
    [
        pytest.param(LatexDecodingMiddleware, r"M{\"u}ller", "Müller", id="decoding"),
        pytest.param(LatexEncodingMiddleware, "Müller", r"M\"uller", id="encoding"),
    ],
)
def test_string_block_value_transformation(middleware_class, input_value, expected_value):
    """String block values must be transformed like field values (issue #529)."""
    library = Library([String(key="me", value=input_value, start_line=1, raw="irrelevant")])

    transformed_library = middleware_class(allow_inplace_modification=True).transform(library)

    transformed_value = transformed_library.strings[0].value
    assert isinstance(transformed_value, str)
    assert transformed_value == expected_value


@pytest.mark.parametrize("enclosing", ["{}", '""'])
@pytest.mark.parametrize("inplace", [True, False])
def test_ampersands_survive_parse_encode_decode_roundtrip(enclosing, inplace):
    """Unescaped ampersands in imported fields and string definitions must not lose data."""
    value = f"{enclosing[0]}Cats & Dogs{enclosing[1]}"
    bibtex = f"@string{{publisher = {value}}}\n@article{{k, title = {value}}}"
    decoded = bibtexparser.parse_string(
        bibtex,
        append_middleware=[LatexDecodingMiddleware(allow_inplace_modification=inplace)],
    )
    assert not decoded.failed_blocks
    assert decoded.entries[0]["title"] == "Cats & Dogs"
    assert decoded.strings[0].value == "Cats & Dogs"

    encoded = bibtexparser.write_string(
        decoded, prepend_middleware=[LatexEncodingMiddleware(allow_inplace_modification=False)]
    )
    assert encoded.count(r"Cats \& Dogs") == 2
    reparsed = bibtexparser.parse_string(encoded, append_middleware=[LatexDecodingMiddleware()])
    assert not reparsed.failed_blocks
    assert reparsed.entries[0]["title"] == "Cats & Dogs"
    assert reparsed.strings[0].value == "Cats & Dogs"


def test_custom_decoder_controls_ampersands():
    """A supplied decoder retains its own rules, independently of middleware defaults."""
    decoder = LatexNodes2Text()
    middleware = LatexDecodingMiddleware(decoder=decoder)
    # Constructing a default middleware must not change pylatexenc's global context either.
    LatexDecodingMiddleware()
    library = middleware.transform(Library([_entry_with_latex_string("Cats & Dogs")]))
    assert library.entries[0]["tested_field"] == "Cats     Dogs"
    assert LatexNodes2Text().latex_to_text("Cats & Dogs") == "Cats     Dogs"


def test_failing_string_transformation_becomes_error_block():
    """Transformation errors on String blocks must not be swallowed (issue #529)."""

    class _FailingMiddleware(_PyStringTransformerMiddleware):
        """Test dummy that fails on every value."""

        # docstr-coverage: inherited
        @classmethod
        def metadata_key(cls) -> str:
            return "failing_test_middleware"

        # docstr-coverage: inherited
        def _transform_python_value_string(self, python_string: str) -> tuple[str, str]:
            return python_string, "some error"

    library = Library([String(key="me", value="some value", start_line=1, raw="irrelevant")])

    transformed_library = _FailingMiddleware(allow_inplace_modification=True).transform(library)

    assert len(transformed_library.failed_blocks) == 1
    error_block = transformed_library.failed_blocks[0]
    assert isinstance(error_block, MiddlewareErrorBlock)
    assert isinstance(error_block.error, PartialMiddlewareException)


@pytest.mark.parametrize(
    "split_middlewares, expected_names",
    [
        ([SeparateCoAuthors()], ["Émile Zola", "Simon and Schuster"]),
        (
            [SeparateCoAuthors(), SplitNameParts()],
            [NameParts(first=["Émile"], last=["Zola"]), NameParts(last=["Simon and Schuster"])],
        ),
    ],
    ids=["separated", "split_into_parts"],
)
def test_split_names_are_decoded(split_middlewares, expected_names):
    """Names must be split before decoding, which drops the braces protecting an `and`."""
    library = bibtexparser.parse_string(
        r"@book{key, author = {{\'E}mile Zola and {Simon and Schuster}}}",
        append_middleware=[*split_middlewares, LatexDecodingMiddleware()],
    )
    assert library.entries[0]["author"] == expected_names


@pytest.mark.parametrize(
    "names, merge_middlewares",
    [
        (["Zola, Émile", "Gödel, Kurt"], [MergeCoAuthors()]),
        (
            [
                NameParts(first=["Émile"], last=["Zola"]),
                NameParts(first=["Kurt"], last=["Gödel"]),
            ],
            [MergeNameParts(), MergeCoAuthors()],
        ),
    ],
    ids=["separated", "split_into_parts"],
)
def test_split_names_are_encoded(names, merge_middlewares):
    """Names may still be split when they are encoded."""
    library = Library([Entry("book", "key", [Field("author", names)])])
    written = bibtexparser.write_string(
        library, prepend_middleware=[LatexEncodingMiddleware(), *merge_middlewares]
    )
    assert r"author = {Zola, \'Emile and G\"odel, Kurt}" in written


@pytest.mark.parametrize("inplace", [True, False])
@pytest.mark.parametrize("middleware_class", [LatexEncodingMiddleware, LatexDecodingMiddleware])
def test_inplace(inplace: bool, middleware_class):
    """Make sure that inplace conversion is done iff inplace is True"""
    input_entry = _entry_with_latex_string("Some string")
    library = Library([input_entry])

    middleware = middleware_class(allow_inplace_modification=inplace)
    transformed_library = middleware.transform(library)

    assert len(transformed_library.entries) == 1
    assert len(transformed_library.blocks) == 1

    # Assert `allow_inplace_modification` is respected
    assert_inplace_is_respected(inplace, input_entry, transformed_library.entries[0])


@pytest.mark.parametrize("middleware_class", [LatexEncodingMiddleware, LatexDecodingMiddleware])
@pytest.mark.parametrize("enclosing", ["no-enclosing", "{", '"'])
def test_enclosing_demand_survives_field_transformation(middleware_class, enclosing):
    """Latex de-/encoding changes the representation of a value, not its kind.

    Thus, the enclosing demand (which the `Field.value` setter resets) must be restored."""
    input_entry = _entry_with_latex_string("jan", enclosing=enclosing)

    transformed_library = middleware_class(allow_inplace_modification=True).transform(
        Library([input_entry])
    )

    transformed_field = transformed_library.entries[0].fields_dict["tested_field"]
    assert transformed_field.value == "jan"
    assert transformed_field.enclosing == enclosing


@pytest.mark.parametrize("middleware_class", [LatexEncodingMiddleware, LatexDecodingMiddleware])
@pytest.mark.parametrize("enclosing", ["no-enclosing", "{", '"'])
def test_enclosing_demand_survives_string_transformation(middleware_class, enclosing):
    """Same as `test_enclosing_demand_survives_field_transformation`, for String blocks."""
    input_string = String(
        key="me", value="jan", start_line=1, raw="irrelevant", enclosing=enclosing
    )

    transformed_library = middleware_class(allow_inplace_modification=True).transform(
        Library([input_string])
    )

    transformed_string = transformed_library.strings[0]
    assert transformed_string.value == "jan"
    assert transformed_string.enclosing == enclosing


@pytest.mark.parametrize("middleware_class", [LatexEncodingMiddleware, LatexDecodingMiddleware])
@pytest.mark.parametrize(
    "bibtex",
    [
        pytest.param("@article{someEntry,\n\tmonth = jan\n}", id="entry_string_reference"),
        pytest.param("@string{intro = tro}", id="string_block_reference"),
    ],
)
def test_unenclosed_values_are_written_verbatim(middleware_class, bibtex):
    """Unenclosed values must not be enclosed on write, even with a de-/encoder in the stack."""
    library = bibtexparser.parse_string(
        bibtex, append_middleware=[middleware_class(allow_inplace_modification=True)]
    )
    assert bibtexparser.write_string(library).strip() == bibtex.strip()


def test_concatenation_roundtrips_with_latex_decoding():
    """Concatenation expressions must survive a parse-transform-write roundtrip.

    Note: Only decoding is tested here, as the encoder (correctly, for regular values)
    escapes the `#` of the concatenation itself."""
    bibtex = "@article{someEntry,\n\tpages = intro # outro\n}"
    library = bibtexparser.parse_string(
        bibtex, append_middleware=[LatexDecodingMiddleware(allow_inplace_modification=True)]
    )
    assert bibtexparser.write_string(library).strip() == bibtex.strip()


def _entry_with_latex_string(latex_string, enclosing=None):
    return Entry(
        start_line=1,
        raw="Not relevant for this test",
        entry_type="article",
        key="someEntry",
        fields=[
            Field(
                start_line=1,
                key="tested_field",
                value=latex_string,
                enclosing=enclosing,
            )
        ],
    )


@pytest.mark.parametrize(
    "human_string, expected_latex_string",
    [
        pytest.param("http://localhost", "http://localhost", id="http without dot"),
        pytest.param("www.localhost", "www.localhost", id="www without second dot"),
        pytest.param("wwwa.b", r"\url{wwwa.b}", id="any char after www"),
        pytest.param("www\na.b", "www\na.b", id="no newline after www"),
        pytest.param("http://a b.c", "http://a b.c", id="dot after whitespace"),
        pytest.param("http://http://a.b c", r"\url{http://http://a.b} c", id="repeated prefix"),
        pytest.param("http://www a.b", r"http://\url{www a.b}", id="www after dot-free http"),
        pytest.param("(see https://a.b)", r"(see \url{https://a.b)}", id="up to next whitespace"),
    ],
)
def test_url_enclosing_edge_cases(human_string, expected_latex_string):
    """The url detection behaves like the `https?://\\S*\\.\\S*` and `www.\\S*\\.\\S*` patterns."""
    library = Library([_entry_with_latex_string(human_string)])
    transformed = LatexEncodingMiddleware(allow_inplace_modification=True).transform(library)
    assert transformed.entries[0]["tested_field"] == expected_latex_string


def test_url_enclosing_scans_dot_free_run_only_once(monkeypatch):
    """Regression test: values with many url prefixes but no dot took quadratic time."""
    from bibtexparser.middlewares import latex_encoding

    searches = []

    class _CountingWhitespace:
        @staticmethod
        def search(string, pos):
            searches.append(pos)
            return re.compile(r"\s").search(string, pos)

    monkeypatch.setattr(latex_encoding, "_WHITESPACE", _CountingWhitespace)

    value = "www" * 100 + " " + "http://" * 100
    library = Library([_entry_with_latex_string(value)])
    transformed = LatexEncodingMiddleware(allow_inplace_modification=True).transform(library)

    assert transformed.entries[0]["tested_field"] == value
    assert len(searches) == 2  # One per whitespace-free run


def test_nested_accents_do_not_blow_up_decoding():
    """Regression test: nested accent macros doubled the decoded text with every level.

    pylatexenc accents every character of an accent macro's argument, including the
    combining marks of nested accents. 24 levels yielded 16M characters (exhausting the
    memory a few levels later). See the temporary guard in the latex_encoding module.
    """
    depth = 24
    library = bibtexparser.parse_string(
        "@article{a, title = {" + "\\'{" * depth + "xq" + "}" * depth + "}}",
        append_middleware=[LatexDecodingMiddleware()],
    )
    assert library.failed_blocks == []
    # One combining acute accent per level on each of the two characters
    assert library.entries[0]["title"] == "x" + "\u0301" * depth + "q" + "\u0301" * depth


@pytest.mark.parametrize(
    "latex_string, expected_decoded_string",
    [
        pytest.param(r"\'{e}", "é", id="braced argument"),
        pytest.param(r"\'e", "é", id="unbraced argument"),
        pytest.param(r"\'{\i}", "í", id="dotless i"),
        pytest.param(r"\'{ab}", "áb\u0301", id="several characters"),
        pytest.param(r"\'{\"{u}}", "ǘ", id="nested, composable"),
        pytest.param(r"\c{\'{c}}", "ḉ", id="nested, different accents"),
        pytest.param(r"\'{}", "", id="empty argument"),
        pytest.param(r"\vec{x}", "x\u20d7", id="math accent"),
    ],
)
def test_accent_decoding(latex_string, expected_decoded_string):
    """The accent macros keep decoding as with plain pylatexenc."""
    library = Library([_entry_with_latex_string(latex_string)])
    transformed = LatexDecodingMiddleware(allow_inplace_modification=True).transform(library)
    assert transformed.entries[0]["tested_field"] == expected_decoded_string
