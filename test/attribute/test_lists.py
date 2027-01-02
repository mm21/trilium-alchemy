"""
Test interfaces to lists of attributes.
"""

from pytest import mark, raises

from trilium_alchemy import *

from ..conftest import create_label


def test_repr(session: Session, note: Note):
    assert str(note.attributes.owned) == "None"

    label1 = Label("label1", session=session)
    label2 = Label("label2", session=session)
    note += [label1, label2]
    assert str(note.attributes.owned) == f"{label1}\n{label2}"


def test_add(session: Session, note: Note):
    """
    `+` returns a new list without changing the note.
    """
    label1 = Label("label1", session=session)
    label2 = Label("label2", session=session)
    note += label1

    assert note.attributes.owned + [label2] == [label1, label2]
    assert list(note.attributes.owned) == [label1]


def test_invalid_entity(session: Session, note: Note):
    """
    Only attributes can be assigned as there's no way to normalize other types.
    """
    with raises(NotImplementedError, match="No normalizer defined"):
        note.attributes.owned._invoke_normalize(note)


@mark.attribute("label1", "value1")
@mark.attribute("label2", "value2")
def test_set_slice(session: Session, note: Note):
    label1, label2 = note.labels.owned
    label3 = Label("label3", session=session)
    label4 = Label("label4", session=session)

    note.labels.owned[0:1] = [label3, label4]

    assert list(note.labels.owned) == [label3, label4, label2]
    assert label1.state is State.DELETE

    session.flush()
    note.invalidate()
    assert [label.name for label in note.labels.owned] == ["label3", "label4", "label2"]


def test_augmented_assign(session: Session, note: Note):
    note.relations.owned += [Relation("relation1", session.root, session=session)]
    assert note.relations.owned.get_target("relation1") is session.root

    # only the same object can be assigned
    with raises(AssertionError):
        note.relations.owned = Note(session=session).relations.owned


@mark.attribute("label1")
def test_read_only(session: Session, note: Note):
    with raises(ReadOnlyError, match="attributes"):
        note.attributes._setattr([])

    with raises(ReadOnlyError, match="attributes.inherited"):
        note.attributes.inherited._setattr([])

    with raises(NotImplementedError, match="InheritedLabels is read-only"):
        note.labels.inherited._create_attr("label2")

    for attributes in (note.attributes, note.attributes.inherited):
        assert attributes._note_getter is note
    assert [a.name for a in note.attributes] == ["label1"]


def test_positions_without_room(session: Session, note: Note):
    """
    An attribute at position 0 can't keep its position if another is inserted before it.
    """
    assert note.note_id
    for name in ("label1", "label2"):
        create_label(session.api, note, name, "", 0)
    note.refresh()
    assert [label.position for label in note.labels.owned] == [0, 0]

    note.labels.owned.insert(0, Label("label0", session=session))

    positions = [label.position for label in note.labels.owned]
    assert [label.name for label in note.labels.owned][0] == "label0"
    assert 0 < positions[0] < positions[1] < positions[2]
