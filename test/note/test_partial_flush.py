"""
Test flushing some entities of a note which has a pending template.

The note is refreshed afterwards to get children from its template, which shouldn't
affect changes which weren't flushed.
"""

from collections.abc import Callable, Iterable

from pytest import fixture, mark

from trilium_alchemy import *
from trilium_alchemy.core.entity import BaseEntity

from ..conftest import create_session

IMG = b"\x89PNG\r\n\x1a\n"


@fixture
def template(session: Session, note: Note) -> Note:
    """
    Template with a child and an inheritable label.
    """
    template = Note(title="Template", parents=note, session=session)
    template += [
        Label("template", session=session),
        Label("inherited", "value", inheritable=True, session=session),
        Note(title="Template child", session=session),
    ]
    session.flush()
    return template


@fixture
def target(session: Session, note: Note, template: Note) -> Note:
    """
    Note with one change of each kind.
    """
    target = Note(title="Target", parents=note, session=session)
    target += [Label("changed", session=session), Label("removed", session=session)]
    target.attachments = [
        Attachment(title=f"{title}.png", content=IMG, session=session)
        for title in ("changed", "removed")
    ]
    session.flush()

    change(target, template)
    return target


def change(target: Note, template: Note):
    target.title = "New title"
    target.relations.set_target("template", template)
    target.labels.set_value("changed", "value")
    target.labels.set_value("added", "value")
    del target.labels.owned[target.labels.owned.index(get_label(target, "removed"))]

    target.attachments[0].title = "renamed.png"
    target.attachments[1].delete()
    target.attachments.append(
        Attachment(title="added.png", content=IMG, session=target.session)
    )


def get_label(note: Note, name: str) -> Label:
    label = note.labels.owned.get(name)
    assert label
    return label


def check(target: Note, template: Note):
    """
    Check that the note has all changes.
    """
    assert target.title == "New title"
    assert {label.name: label.value for label in target.labels.owned} == {
        "changed": "value",
        "added": "value",
    }
    relation = target.relations.owned.get("template")
    assert relation and relation.target.note_id == template.note_id
    assert [a.title for a in target.attachments] == ["renamed.png", "added.png"]


SELECTIONS: dict[str, Callable[[Note], Iterable[BaseEntity]]] = {
    "note": lambda target: [target],
    "template": lambda target: [
        a for a in target.relations.owned if a.name == "template"
    ],
    "label": lambda target: [get_label(target, "added")],
    "removed label": lambda target: target._get_removed_attributes(),
    "attachment": lambda target: [target.attachments[1]],
    "new child": lambda target: [
        Note(title="New child", parents=target, session=target.session)
    ],
    "all": lambda target: target.session.dirty_set,
}


@mark.parametrize("name", SELECTIONS)
def test_partial_flush(session: Session, template: Note, target: Note, name: str):
    selected = set(SELECTIONS[name](target))
    session.flush(selected)

    # selected entities were flushed, and local state still has all changes
    assert all(entity._is_clean for entity in selected)
    check(target, template)

    # remaining changes are flushed
    session.flush()
    assert session.dirty_count == 0
    check(target, template)

    target.refresh()
    check(target, template)
    assert target.note_id and template.note_id
    with create_session() as session2:
        check(
            Note(note_id=target.note_id, session=session2),
            Note(note_id=template.note_id, session=session2),
        )


def test_other_note(session: Session, note: Note, template: Note, target: Note):
    """
    Changes to other notes, including those with the same template, are still pending.
    """
    other = Note(title="Other", parents=note, session=session)
    other.relations.set_target("template", template)
    pending = {other, *other.attributes.owned, *other.branches.parents}

    target.flush()
    assert session.dirty_set == pending


def test_template_applied(session: Session, template: Note, target: Note):
    """
    The note still gets children and attributes from its template if it has other
    changes pending.
    """
    relation = target.relations.owned.get("template")
    assert relation
    session.flush([target, relation])

    assert session.dirty_count > 0
    assert [child.title for child in target.children] == ["Template child"]
    assert target.labels.inherited.get_value("inherited") == "value"
    check(target, template)
