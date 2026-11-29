import logging

from pytest import LogCaptureFixture
from rich.text import Text

from trilium_alchemy import Attachment, Branch, Label, Note, Relation, Session


def test_repr(session: Session, note: Note):
    # __repr__ is safe: doesn't fetch note from Trilium
    note.invalidate()
    assert repr(note) == f"Note(note_id='{note.note_id}', obj_id={id(note)})"
    assert note.repr(safe=True, brief=True) == repr(note)
    assert not note._model.setup_done

    # unsafe by default: fetches note
    assert (
        note.repr(brief=True) == f"Note(title={note.title!r}, note_id='{note.note_id}')"
    )
    assert note._model.setup_done
    assert repr(note) == (
        f"Note(title={note.title!r}, note_id='{note.note_id}', type='text', "
        "mime='text/html')"
    )

    child = Note(title="Child", session=session)
    branch = Branch(parent=note, child=child, prefix="My prefix", session=session)
    label = Label("label1", "value1", session=session)
    relation = Relation("relation1", child, session=session)

    child_brief = "Note(title='Child', note_id=None)"
    assert branch.repr(brief=True) == (
        f"Branch(parent={note.repr(brief=True)}, child={child_brief}, "
        "prefix='My prefix')"
    )
    assert label.repr(brief=True) == "Label(name='label1', attribute_id=None)"
    assert repr(label) == (
        "Label(name='label1', attribute_id=None, value='value1', "
        "is_inheritable=False, position=10)"
    )
    assert relation.repr(brief=True) == (
        f"Relation(name='relation1', target={child_brief}, attribute_id=None)"
    )

    assert child.summary().split("\n    ")[:2] == [child_brief, "[CREATE]"]


def test_repr_rich(session: Session):
    title = "child:child:[bold]"
    note = Note(title=title, session=session)
    label = Label("child:child", session=session)
    note += label

    # rendered text matches plain text, without emoji/markup interpretation
    for entity in (note, label):
        for brief in (False, True):
            plain = entity.repr(brief=brief)
            rich = entity.repr(brief=brief, rich=True)
            assert rich != plain
            assert Text.from_markup(rich, emoji=True).plain == plain

    summary = note.summary(rich=True)
    assert Text.from_markup(summary, emoji=True).plain == note.summary()

    dirty_summary = session.get_dirty_summary(rich=True)
    assert Text.from_markup(dirty_summary, emoji=True).plain == (
        session.get_dirty_summary()
    )
    assert title in Text.from_markup(dirty_summary, emoji=True).plain


def test_dirty_summary_unassigned(
    session: Session, note: Note, caplog: LogCaptureFixture
):
    """
    Entities not assigned to a note are skipped with a warning, and attachments are
    included under their note.
    """
    label = Label("unassigned", session=session)
    branch = Branch(child=note, session=session)
    attachment = Attachment(title="unassigned.png", content=_IMG, session=session)

    note.attachments.append(
        Attachment(title="assigned.png", content=_IMG, session=session)
    )

    with caplog.at_level(logging.WARNING):
        summary = session.get_dirty_summary()

    assert sorted(r.getMessage().split(":")[0] for r in caplog.records) == [
        "Attachment has no note",
        "Attribute has no note",
        "Branch has no parent note",
    ]

    assert "Attachment(title='assigned.png', attachment_id=None)" in summary
    assert all(
        entity.repr(brief=True) not in summary for entity in (label, branch, attachment)
    )


_IMG = b"\x89PNG\r\n\x1a\n" + b"image payload" * 4
