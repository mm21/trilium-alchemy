"""
Test handling of attributes added to declarative notes more than once.
"""

from trilium_alchemy import *

from ..conftest import create_session


def test_accumulate(session: Session):
    """
    Attributes with the same name get different ids, which are the same each time.
    """

    @label("label1", "value2", accumulate=True)
    @label("label1", "value1", accumulate=True)
    class MyNote(BaseDeclarativeNote):
        note_id_ = "myNote"

    def get_labels(session: Session) -> dict[str, str | None]:
        labels = MyNote(session=session).labels.owned.get_all("label1")
        return {label.value: label.attribute_id for label in labels}

    labels = get_labels(session)
    assert labels.keys() == {"value1", "value2"}
    assert None not in labels.values()
    assert len(set(labels.values())) == 2

    with create_session() as session2:
        assert get_labels(session2) == labels
        session2._cache.dirty_set.clear()


def test_no_accumulate(session: Session):
    """
    By default, a label isn't added if there's one with the same name.
    """

    @label("label1", "base")
    class Base(BaseDeclarativeNote):
        pass

    @label("label1", "derived")
    class Derived(Base):
        pass

    assert Derived(session=session).labels.get_values("label1") == ["derived"]


def test_hide_new_note(session: Session):
    class MyNote(BaseDeclarativeNote):
        note_id_ = "myNote"
        leaf = True
        hide_new_note = True

    assert MyNote(session=session).labels.get_values("cssClass") == [
        "triliumAlchemyHideNewNote"
    ]


def test_new_instance(session: Session):
    class Task(BaseTemplateNote):
        pass

    task = Task.new_instance(title="My task", session=session)
    assert type(task) is Note
    assert task.title == "My task"
    assert task.relations.get_target("template") is Task(session=session)
