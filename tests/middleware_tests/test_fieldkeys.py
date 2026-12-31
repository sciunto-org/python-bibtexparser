import re

import pytest

from bibtexparser import Library
from bibtexparser import parse_string
from bibtexparser import write_string
from bibtexparser.middlewares.fieldkeys import NormalizeFieldKeys
from bibtexparser.model import Entry
from bibtexparser.model import Field

entries = {
    "article": {
        "author": '"Smith, J."',
        "title": '"A Test Article"',
        "journal": '"J. of Testing"',
        "month": '"jan"',
        "year": '"2022"',
    },
    "book": {
        "author": '"Doe, J."',
        "title": '"A Test Book"',
        "publisher": '"Test Pub."',
        "year": '"2021"',
        "month": "apr",
    },
    "inproceedings": {
        "author": '"Jones, R."',
        "title": '"A Test Conf. Paper"',
        "booktitle": '"Proc. of the Intl. Test Conf."',
        "year": '"2023"',
        "month": "8",
    },
}

ref = Library()
for i, (entry_type, fields) in enumerate(entries.items()):
    f = [Field(key=k, value=v) for k, v in fields.items()]
    ref.add(Entry(entry_type=entry_type, key=f"entry{i}", fields=f))


def test_normalize_fieldkeys():
    """
    Check library with lowercase field keys.
    """

    lib = Library()
    for i, (entry_type, fields) in enumerate(entries.items()):
        f = [Field(key=k, value=v) for k, v in fields.items()]
        lib.add(Entry(entry_type=entry_type, key=f"entry{i}", fields=f))

    lib = NormalizeFieldKeys().transform(lib)

    for key in lib.entries_dict:
        assert lib.entries_dict[key] == ref.entries_dict[key]


def test_normalize_fieldkeys_force_last(caplog):
    """
    Check library with uppercase field keys and duplicate normalized keys.
    """
    lib = Library()
    for i, (entry_type, fields) in enumerate(entries.items()):
        f = [Field(key=k.lower(), value="dummyvalue") for k in fields]
        f += [Field(key=k.upper(), value=v) for k, v in fields.items()]
        lib.add(Entry(entry_type=entry_type, key=f"entry{i}", fields=f))

    lib = NormalizeFieldKeys().transform(lib)
    assert re.match(
        r"(WARNING\s*)([\w\.]*\:\w*\.py\:[0-9]*\s*)(NormalizeFieldKeys)(.*)", caplog.text
    )

    for key in lib.entries_dict:
        assert lib.entries_dict[key] == ref.entries_dict[key]


@pytest.mark.parametrize("policy", ["first", "last"])
@pytest.mark.parametrize("inplace", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_normalize_fieldkeys_collision_policy(policy, inplace, reverse, caplog):
    collisions = [("Title", "Alpha"), ("title", "Beta"), ("TITLE", "Gamma")]
    if reverse:
        collisions.reverse()
    original_fields = [collisions[0], ("Year", "2026"), collisions[1], ("note", "N"), collisions[2]]
    entry = Entry("Article", "ExampleKey", [Field(key, value) for key, value in original_fields])
    library = Library(blocks=[entry])

    middleware = NormalizeFieldKeys(inplace, collision_policy=policy)
    result = middleware.transform(library).entries[0]

    winner = collisions[0 if policy == "first" else -1][1]
    expected_fields = [("title", winner), ("year", "2026"), ("note", "N")]
    assert [(field.key, field.value) for field in result.fields] == expected_fields
    assert (result.entry_type, result.key) == ("Article", "ExampleKey")
    assert (result is entry) == inplace
    if not inplace:
        assert [(field.key, field.value) for field in entry.fields] == original_fields

    action = "keeping previous value" if policy == "first" else "overriding previous value"
    assert caplog.messages == [
        f"NormalizeFieldKeys: in entry 'ExampleKey': duplicate normalized key 'title' "
        f"(original '{key}'); {action}"
        for key, _ in collisions[1:]
    ]

    caplog.clear()
    reapplied = middleware.transform(Library(blocks=[result])).entries[0]
    assert [(field.key, field.value) for field in reapplied.fields] == expected_fields
    assert not caplog.messages


@pytest.mark.parametrize("policy, title", [("first", "Alpha"), ("last", "Beta")])
def test_normalize_fieldkeys_round_trip(policy, title):
    library = parse_string(
        "@article{ExampleKey, Title={Alpha}, title={Beta}, Year={2026}}",
        append_middleware=[NormalizeFieldKeys(collision_policy=policy)],
    )

    entry = parse_string(write_string(library)).entries_dict["ExampleKey"]
    assert {field.key: field.value for field in entry.fields} == {"title": title, "year": "2026"}


def test_normalize_fieldkeys_invalid_collision_policy():
    with pytest.raises(ValueError, match="collision_policy"):
        NormalizeFieldKeys(collision_policy="unknown")


def test_normalize_fieldkeys_first_policy_accepts_empty_entry(caplog):
    library = Library(blocks=[Entry("misc", "Empty", [])])
    result = NormalizeFieldKeys(collision_policy="first").transform(library)
    assert result.entries_dict["Empty"].fields == []
    assert not caplog.messages
