"""
Test discarding of pending changes upon refreshing a note.
"""

from collections.abc import Callable
from pathlib import Path

from pytest import fixture, mark, raises

from trilium_alchemy import *
from trilium_alchemy.core.exceptions import ValidationError

from ..conftest import create_session


@fixture
def child_notes(session: Session, note: Note) -> list[Note]:
    """
    Populate note with labels and children.
    """
    child_notes = [Note(title=f"Child {i}", session=session) for i in range(3)]
    note += [Label(f"label{i}", session=session) for i in range(3)]
    note += child_notes
    session.flush()
    return child_notes


def check_unchanged(session: Session, note: Note, child_notes: list[Note]):
    """
    Ensure there's nothing left to flush, and flushing doesn't change the note.
    """
    names = ["label0", "label1", "label2"]

    def check():
        assert session.dirty_count == 0
        assert [label.name for label in note.labels.owned] == names
        assert list(note.children) == child_notes
        assert all(note in child.parents for child in child_notes)

    check()
    session.flush()
    check()

    assert note.note_id
    with create_session() as session2:
        note2 = Note(note_id=note.note_id, session=session2)
        assert [label.name for label in note2.labels.owned] == names
        assert [c.note_id for c in note2.children] == [c.note_id for c in child_notes]


REMOVALS: dict[str, Callable[[Note], object]] = {
    "attribute": lambda note: note.labels.owned.pop(),
    "attribute delete": lambda note: note.labels.owned[0].delete(),
    "attribute replaced": lambda note: note.labels.owned.__setitem__(
        0, Label("new", session=note.session)
    ),
    "attributes": lambda note: note.attributes.owned.clear(),
    "child": lambda note: note.children.pop(),
    "branch delete": lambda note: note.branches.children[0].delete(),
    "children": lambda note: note.children.clear(),
}


@mark.parametrize("method", ["refresh", "invalidate"])
@mark.parametrize("name", REMOVALS)
def test_removed(
    session: Session, note: Note, child_notes: list[Note], name: str, method: str
):
    REMOVALS[name](note)
    assert session.dirty_count > 0

    getattr(note, method)()
    check_unchanged(session, note, child_notes)

    # restored entities can be changed
    note.labels.owned[0].value = "value"
    note.branches.children[0].prefix = "prefix"
    session.flush()
    note.refresh()
    assert note.labels.owned[0].value == "value"
    assert note.branches.children[0].prefix == "prefix"


def test_removed_from_parent(session: Session, note: Note, child_notes: list[Note]):
    """
    Refresh a child which was removed from one of its parents.
    """
    child = child_notes[0]
    child.parents.add(child_notes[1])
    session.flush()

    child.parents.discard(note)
    assert child not in note.children
    child.refresh()

    assert set(child.parents) == {note, child_notes[1]}
    check_unchanged(session, note, child_notes)


def test_deleted(session: Session, note: Note, child_notes: list[Note]):
    """
    Refresh a note which was pending delete.
    """
    child_notes[1].delete()
    child_notes[1].refresh()
    check_unchanged(session, note, child_notes)


def test_child_deleted(session: Session, note: Note, child_notes: list[Note]):
    """
    Refreshing a note doesn't discard deletion of its child.
    """
    child_notes[0].delete()
    note.refresh()
    assert child_notes[0].state is State.DELETE

    session.flush()
    note.refresh()
    assert list(note.children) == child_notes[1:]


def test_never_created(session: Session, note: Note, child_notes: list[Note]):
    """
    Refresh after removing a child branch which was never created.
    """
    child_notes[0].children.append(child_notes[1])
    child_notes[0].children.clear()
    child_notes[0].refresh()

    assert len(child_notes[0].children) == 0
    session.flush()
    child_notes[0].refresh()
    assert len(child_notes[0].children) == 0
    assert session.dirty_count == 0


def test_removed_other_note(session: Session, note: Note, child_notes: list[Note]):
    """
    Changes to other notes are still pending.
    """
    child_notes[0] += Label("label1", session=session)
    session.flush()
    label = child_notes[0].labels.owned.pop()
    note.refresh()
    assert session.dirty_set == {label}


def test_flush(session: Session, note: Note, child_notes: list[Note]):
    """
    Refresh after flushing a note, e.g. to get children from a template, doesn't discard
    removal of a child which wasn't flushed.
    """
    template = Note(title="Template", parents=session.root, session=session)
    session.flush()

    note.children.pop()
    note.title = "New title"
    note.relations.set_target("template", template)
    note.flush()

    session.flush()
    note.refresh()
    assert list(note.children) == child_notes[:-1]

    template.delete()
    session.flush()


def test_import(session: Session, note: Note, child_notes: list[Note], tmp_path: Path):
    """
    Same when importing, which flushes and refreshes.
    """
    zip_path = tmp_path / "child.zip"
    child_notes[0].export_zip(zip_path)

    note.children.pop()
    imported = note.import_zip(zip_path)

    session.flush()
    note.refresh()
    assert list(note.children) == [*child_notes[:-1], imported]


@mark.parametrize("method", ["refresh", "invalidate"])
def test_added_new(session: Session, note: Note, child_notes: list[Note], method: str):
    """
    A new child isn't discarded along with its branch, but needs another parent.
    """
    child = Note(title="New", session=session)
    child += Label("label1", session=session)
    note += child

    getattr(note, method)()
    assert list(note.children) == child_notes
    assert len(child.parents) == 0
    assert child.state is State.CREATE

    with raises(ValidationError, match="Note has no parents"):
        session.flush()

    # can be added again, including to the same parent
    note += child
    session.flush()
    note.refresh()
    assert list(note.children) == [*child_notes, child]
    assert child.labels.get_value("label1") == ""


@mark.parametrize("method", ["refresh", "invalidate"])
@mark.parametrize("from_child", [False, True])
def test_added_clone(
    session: Session,
    note: Note,
    child_notes: list[Note],
    method: str,
    from_child: bool,
):
    """
    Neither note has the discarded branch, whichever is refreshed.
    """
    parent, child, _ = child_notes
    if from_child:
        child.parents.add(parent)
    else:
        parent.children.append(child)
    branch = child.branches.lookup_branch(parent)
    assert branch

    getattr(child if from_child else parent, method)()

    # check directly for the branch since the order of parents isn't deterministic
    assert branch not in child.branches.parents
    assert branch not in parent.branches.children
    assert set(child.parents) == {note}
    assert len(parent.children) == 0
    check_unchanged(session, note, child_notes)

    # can be added again
    parent += child
    session.flush()
    child.refresh()
    assert set(child.parents) == {note, parent}


def test_import_added(
    session: Session, note: Note, child_notes: list[Note], tmp_path: Path
):
    """
    Importing doesn't discard changes to parents and children which weren't flushed.
    """
    zip_path = tmp_path / "child.zip"
    child_notes[2].export_zip(zip_path)

    parent, clone, other = child_notes
    existing = Note(title="Existing", parents=parent, session=session)
    session.flush()

    parent.branches.children[0].prefix = "prefix"
    new = Note(title="New", session=session)
    parent.children = [new, existing, clone]
    parent.parents.add(other)
    imported = parent.import_zip(zip_path)

    session.flush()
    parent.refresh()
    assert set(parent.children) == {new, existing, clone, imported}
    assert [c for c in parent.children if c is not imported] == [new, existing, clone]
    branch = parent.branches.children.lookup_branch(existing)
    assert branch and branch.prefix == "prefix"
    assert set(parent.parents) == {note, other}
    assert session.dirty_count == 0
