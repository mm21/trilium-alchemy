"""
Test flushing a single note along with its attributes.
"""

from pathlib import Path

from pytest import LogCaptureFixture, MonkeyPatch, fixture, mark

from trilium_alchemy import *

from ..conftest import create_session


@fixture
def deleted_ids(session: Session, monkeypatch: MonkeyPatch) -> list[str]:
    """
    Ids of attributes for which deletion was sent to Trilium.
    """
    ids: list[str] = []
    delete = session.api.delete_attribute_by_id

    def delete_attribute_by_id(attribute_id: str):
        ids.append(attribute_id)
        return delete(attribute_id)

    monkeypatch.setattr(session.api, "delete_attribute_by_id", delete_attribute_by_id)
    return ids


def get_labels(note: Note) -> list[tuple[str, str]]:
    """
    Get names and values of labels from Trilium, using a separate session.
    """
    assert note.note_id
    with create_session() as session:
        labels = Note(note_id=note.note_id, session=session).labels.owned
        return [(label.name, label.value) for label in labels]


@mark.attribute("label1")
@mark.attribute("label2")
@mark.attribute("label3")
def test_removed(session: Session, note: Note, deleted_ids: list[str]):
    label1, label2, label3 = note.labels.owned
    ids = {label1.attribute_id, label2.attribute_id}

    # remove from list and delete directly
    del note.labels.owned[0]
    label2.delete()
    note.flush()

    assert session.dirty_count == 0
    assert get_labels(note) == [("label3", "")]
    assert len(deleted_ids) == 2
    assert set(deleted_ids) == ids

    # not sent again
    note.flush()
    session.flush()
    assert len(deleted_ids) == 2
    assert list(note.labels.owned) == [label3]


@mark.attribute("label1", "old")
@mark.attribute("label2")
def test_replaced(session: Session, note: Note, deleted_ids: list[str]):
    """
    Replace an attribute by one with the same name.
    """
    old = note.labels.owned[0]
    old_id = old.attribute_id
    note.labels.owned[0] = Label("label1", "new", session=session)
    note.flush()

    assert session.dirty_count == 0
    assert deleted_ids == [old_id]
    assert get_labels(note) == [("label1", "new"), ("label2", "")]


def test_never_created(session: Session, note: Note, deleted_ids: list[str]):
    """
    Remove an attribute which was added since the last flush.
    """
    note += Label("label1", session=session)
    note.labels.owned.clear()
    note.flush()

    assert session.dirty_count == 0
    assert deleted_ids == []
    assert get_labels(note) == []


@mark.attribute("label1", fixture="note1")
@mark.attribute("label1", fixture="note2")
def test_other_note(session: Session, note1: Note, note2: Note, deleted_ids: list[str]):
    """
    Attributes removed from other notes are still pending.
    """
    label1 = note1.labels.owned.pop()
    label2 = note2.labels.owned.pop()
    note1.flush()

    assert deleted_ids == [label1.attribute_id]
    assert session.dirty_set == {label2}
    assert get_labels(note2) == [("label1", "")]


@mark.parametrize("flush_all", [False, True])
def test_deleted_note(
    session: Session,
    note: Note,
    deleted_ids: list[str],
    caplog: LogCaptureFixture,
    flush_all: bool,
):
    """
    Attributes are deleted along with their note, rather than separately.
    """
    child = Note(title="Child", parents=note, session=session)
    child += [Label("label1", session=session), Label("label2", session=session)]
    session.flush()
    child_id = child.note_id
    assert child_id

    removed = child.labels.owned.pop()
    child.delete()

    if flush_all:
        session.flush()
        assert session.dirty_count == 0
    else:
        child.flush()

    assert not Note._exists(session, child_id)
    assert removed.state is State.CLEAN
    assert deleted_ids == []
    assert not caplog.records

    session.flush()
    assert session.dirty_count == 0


@mark.attribute("label1")
def test_import(session: Session, note: Note, tmp_path: Path):
    """
    Importing flushes and refreshes the note, which shouldn't restore attributes.
    """
    child = Note(title="Child", parents=note, session=session)
    session.flush()
    zip_path = tmp_path / "child.zip"
    child.export_zip(zip_path)

    note.labels.owned.clear()
    note.import_zip(zip_path)

    assert len(note.children) == 2
    assert len(note.labels.owned) == 0
    assert get_labels(note) == []
