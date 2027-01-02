"""
Test that lists of entities owned by a note behave like a builtin list.
"""

from collections.abc import Callable, MutableSequence

from pytest import fixture, mark, raises

from trilium_alchemy import *


@fixture(params=["attributes", "branches", "children", "attachments"])
def entities(
    request, session: Session, note: Note
) -> tuple[MutableSequence, Callable[[], MutableSequence]]:
    """
    List with 3 entities, along with a function to get the list from the server.
    """
    kind: str = request.param

    def get_list() -> MutableSequence:
        if kind == "attributes":
            return note.attributes.owned
        if kind == "branches":
            return note.branches.children
        return note.children if kind == "children" else note.attachments

    for i in range(3):
        if kind == "attributes":
            note += Label(f"label{i}", session=session)
        elif kind == "attachments":
            note.attachments.append(
                Attachment(title=f"{i}.png", content=b"test", session=session)
            )
        else:
            note += Note(title=f"Child {i}", session=session)
    session.flush()

    def reload() -> MutableSequence:
        session.flush()
        note.refresh()
        return get_list()

    return get_list(), reload


def test_delete(entities: tuple[MutableSequence, Callable[[], MutableSequence]]):
    items, reload = entities
    a, b, c = items

    del items[-1]
    assert list(items) == [a, b]
    assert items.pop() is b
    assert list(items) == [a]
    assert list(reload()) == [a]


def test_clear(entities: tuple[MutableSequence, Callable[[], MutableSequence]]):
    items, reload = entities
    items.clear()
    assert len(items) == 0
    assert len(reload()) == 0


def test_reverse(entities: tuple[MutableSequence, Callable[[], MutableSequence]]):
    items, reload = entities
    a, b, c = items
    items.reverse()
    assert list(items) == [c, b, a]
    assert list(reload()) == [c, b, a]


def test_index_range(entities: tuple[MutableSequence, Callable[[], MutableSequence]]):
    items, _ = entities
    prev = list(items)

    for index in (3, -4):
        with raises(IndexError):
            del items[index]
        with raises(IndexError):
            items[index] = items[0]
    assert list(items) == prev


@mark.attribute("label1")
@mark.attribute("label2")
def test_set_negative(session: Session, note: Note):
    label1, label2 = note.labels.owned
    label3 = Label("label3", session=session)
    note.attributes.owned[-1] = label3

    assert list(note.attributes.owned) == [label1, label3]
    assert label2.state is State.DELETE
