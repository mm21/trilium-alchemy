"""
Test changes to owned labels/relations of notes which have both, interleaved.

Each operation should have the same result as with a builtin list, and leave attributes
of the other type as they are.
"""

from collections.abc import Callable
from typing import Any

from pytest import fixture, mark, raises

from trilium_alchemy import *
from trilium_alchemy.core.attribute import BaseAttribute


@fixture(params=["labels", "relations"])
def kind(request) -> str:
    return request.param


def create(kind: str, name: str, session: Session) -> BaseAttribute:
    if kind == "labels":
        return Label(name, session=session)
    return Relation(name, session.root, session=session)


def get_names(attributes: Any) -> list[str]:
    return [a.name for a in attributes]


@fixture
def view(kind: str, session: Session, note: Note) -> Any:
    """
    Owned labels or relations named a0-a2, with attributes of the other type named b0-b3
    before, between, and after.
    """
    other = "relations" if kind == "labels" else "labels"
    note.attributes.owned = [
        create(k, name, session)
        for k, name in [
            (other, "b0"),
            (kind, "a0"),
            (other, "b1"),
            (kind, "a1"),
            (other, "b2"),
            (kind, "a2"),
            (other, "b3"),
        ]
    ]
    session.flush()
    return getattr(note, kind).owned


# operation on a list given a function to create items, and expected names of all
# attributes
OPERATIONS: dict[str, tuple[Callable[[Any, Callable], Any], str]] = {
    "del first": (lambda x, new: x.__delitem__(0), "b0 b1 a1 b2 a2 b3"),
    "del last": (lambda x, new: x.__delitem__(-1), "b0 a0 b1 a1 b2 b3"),
    "del slice": (lambda x, new: x.__delitem__(slice(1, None)), "b0 a0 b1 b2 b3"),
    "del step": (
        lambda x, new: x.__delitem__(slice(None, None, 2)),
        "b0 b1 a1 b2 b3",
    ),
    "del empty slice": (
        lambda x, new: x.__delitem__(slice(2, 1)),
        "b0 a0 b1 a1 b2 a2 b3",
    ),
    "set": (lambda x, new: x.__setitem__(1, new("n")), "b0 a0 b1 n b2 a2 b3"),
    "set last": (lambda x, new: x.__setitem__(-1, new("n")), "b0 a0 b1 a1 b2 n b3"),
    "set same": (lambda x, new: x.__setitem__(1, x[1]), "b0 a0 b1 a1 b2 a2 b3"),
    "set slice": (
        lambda x, new: x.__setitem__(slice(0, 2), [new("n0"), new("n1")]),
        "b0 n0 b1 n1 b2 a2 b3",
    ),
    "set slice fewer": (
        lambda x, new: x.__setitem__(slice(0, 2), [new("n")]),
        "b0 n b1 b2 a2 b3",
    ),
    "set slice more": (
        lambda x, new: x.__setitem__(slice(0, 1), (new(n) for n in ("n0", "n1"))),
        "b0 n0 n1 b1 a1 b2 a2 b3",
    ),
    "set slice insert": (
        lambda x, new: x.__setitem__(slice(1, 1), [new("n0"), new("n1")]),
        "b0 a0 b1 n0 n1 a1 b2 a2 b3",
    ),
    "set slice step": (
        lambda x, new: x.__setitem__(slice(None, None, -2), [new("n0"), new("n1")]),
        "b0 n1 b1 a1 b2 n0 b3",
    ),
    "set slice existing": (
        lambda x, new: x.__setitem__(slice(None), [x[2], x[0]]),
        "b0 a2 b1 a0 b2 b3",
    ),
    "insert first": (lambda x, new: x.insert(0, new("n")), "b0 n a0 b1 a1 b2 a2 b3"),
    "insert negative": (
        lambda x, new: x.insert(-1, new("n")),
        "b0 a0 b1 a1 b2 n a2 b3",
    ),
    "insert below range": (
        lambda x, new: x.insert(-10, new("n")),
        "b0 n a0 b1 a1 b2 a2 b3",
    ),
    "insert above range": (
        lambda x, new: x.insert(10, new("n")),
        "b0 a0 b1 a1 b2 a2 b3 n",
    ),
    "append": (lambda x, new: x.append(new("n")), "b0 a0 b1 a1 b2 a2 b3 n"),
    "extend": (
        lambda x, new: x.extend([new("n0"), new("n1")]),
        "b0 a0 b1 a1 b2 a2 b3 n0 n1",
    ),
    "pop": (lambda x, new: x.pop(), "b0 a0 b1 a1 b2 b3"),
    "pop first": (lambda x, new: x.pop(0), "b0 b1 a1 b2 a2 b3"),
    "remove": (lambda x, new: x.remove(x[1]), "b0 a0 b1 b2 a2 b3"),
    "clear": (lambda x, new: x.clear(), "b0 b1 b2 b3"),
    "reverse": (lambda x, new: x.reverse(), "b0 a2 b1 a1 b2 a0 b3"),
}


@mark.parametrize("name", OPERATIONS)
def test_operation(name: str, kind: str, view: Any, session: Session, note: Note):
    operation, expected = OPERATIONS[name]
    reference = list(view)
    others = [a for a in note.attributes.owned if a not in reference]

    # use the same new attributes for both lists
    created: dict[str, BaseAttribute] = {}

    def new(name: str) -> BaseAttribute:
        if name not in created:
            created[name] = create(kind, name, session)
        return created[name]

    prev = list(reference)
    assert operation(view, new) is operation(reference, new)
    assert list(view) == reference
    assert get_names(note.attributes.owned) == expected.split()

    # only removed attributes are deleted
    for attr in prev:
        assert attr._is_delete is (attr not in reference)
    assert [a for a in note.attributes.owned if a in others] == others

    # same result from server
    session.flush()
    note.refresh()
    assert get_names(note.attributes.owned) == expected.split()


def test_errors(kind: str, view: Any, session: Session, note: Note):
    for index in (3, -4):
        with raises(IndexError):
            del view[index]
        with raises(IndexError):
            view[index] = view[0]

    with raises(ValueError, match="extended slice"):
        view[::2] = [view[0]]

    assert get_names(note.attributes.owned) == [
        "b0",
        "a0",
        "b1",
        "a1",
        "b2",
        "a2",
        "b3",
    ]
    assert session.dirty_count == 0


def test_empty(kind: str, session: Session, note: Note):
    """
    Add to an empty list when there are attributes of the other type.
    """
    other = "relations" if kind == "labels" else "labels"
    note += create(other, "b0", session)
    view: Any = getattr(note, kind).owned
    view.insert(0, create(kind, "a0", session))
    assert get_names(view) == ["a0"]
    assert get_names(note.attributes.owned) == ["b0", "a0"]
