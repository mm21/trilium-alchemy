"""
Examples shown in `README.md` and documentation pages by `doit examples`.

Changes are only flushed where the example is about doing so; otherwise they're dropped
along with the session.
"""

from pathlib import Path

from pytest import Config, fixture, mark
from typer.testing import CliRunner

from trilium_alchemy import *
from trilium_alchemy.tools.cli.main import app

from ..conftest import HOST, TOKEN

pytestmark = [mark.default_session, mark.example]


@fixture
def images():
    """
    Create images in the directory in which the example runs.
    """

    def create():
        for i in range(1, 4):
            Path(f"image{i}.png").write_bytes(f"image {i}".encode())
        Path("image.png").write_bytes(b"image")

    return create


# ------------------------------------------------------------------------------
# Sessions
# ------------------------------------------------------------------------------


def test_context():
    with Session(HOST, token=TOKEN) as session:
        # create a new note under root
        note = Note(title="My note", parents=session.root)

        # session.flush() will be invoked automatically

    # example: off
    assert note in session.root.children
    assert session.dirty_count == 0

    note.delete()
    session.flush()


def test_day_note():
    with Session(HOST, token=TOKEN) as session:
        # get today's day note
        today = session.get_today_note()

        # create a new note under today
        note = Note(title="New note about today", parents=today)

        # add some content
        note.content = "<p>Hello, world!</p>"

    # example: off
    assert note in today.children
    _delete_calendar(session)


def test_task(session: Session):
    # example: off
    template = Note(title="Task", parents=session.root)
    template += [Label("template"), Label("task")]
    session.flush()
    session.deregister_default()
    # example: on
    with Session(HOST, token=TOKEN) as session:
        # lookup task template
        task_template = session.search("#template #task")[0]

        # create a new high priority task
        task = Note(title="Buy cookies", template=task_template)
        task.content = "<p>Chocolate chip</p>"
        task["priority"] = "10"

        # place it under today's day note
        today = session.get_today_note()
        today += task

    # example: off
    assert task in today.children
    assert task.relations.get_target("template") is task_template

    task_template.delete()
    _delete_calendar(session)


def test_clone_todo(session: Session):
    # example: off
    todo = Note(title="My todo", parents=session.root)
    todo += Label("todo")
    session.flush()

    # example: on
    # example: part search
    todo_list = session.search("#todo")

    # example: part clone
    today = session.get_today_note()

    today += todo_list

    # example: part flush
    session.flush()

    # example: off
    assert todo_list == [todo]
    assert todo in today.children

    todo.delete()
    _delete_calendar(session)


# ------------------------------------------------------------------------------
# Notes
# ------------------------------------------------------------------------------


def test_create(session: Session):
    # example: part title
    note = Note(title="My note")

    assert note.title == "My note"

    # example: part parents
    note = Note(parents=session.root)

    # example: off
    assert note in session.root.children


def test_label_accessor(note: Note):
    note["myLabel"] = "myValue"
    assert note["myLabel"] == "myValue"


def test_bind_label(note: Note):
    note += Label("myLabel")
    assert note.labels.get_value("myLabel") == ""


def test_bind_relation(session: Session, note: Note):
    note += Relation("myRelation", session.root)
    assert note.relations.get_target("myRelation") is session.root


def test_bind_child(note: Note):
    note += Note(title="Child note")
    assert note.children[0].title == "Child note"


def test_bind_child_prefix(note: Note):
    note += (Note(title="Child note"), "My prefix")
    assert note.children[0].title == "Child note"


def test_bind_child_branch(note: Note):
    child = Note(title="Child note")
    note += Branch(child=child, prefix="My prefix")

    assert note.branches.children[0].prefix == "My prefix"
    assert note.children[0] is child


def test_bind_parent_branch(session: Session):
    # example: off
    note = Note()
    # example: on
    note += Branch(parent=session.root, prefix="My prefix")
    assert note.branches.parents[0].prefix == "My prefix"


def test_clone(session: Session, note: Note):
    # example: part clone
    # get today's day note
    today = session.get_today_note()

    # clone to today
    note ^= today

    assert note in today.children
    assert today in note.parents

    # example: off
    note = Note()
    # example: on
    # example: part prefix
    note ^= (today, "My prefix")

    # example: off
    assert note.branches.parents[0].prefix == "My prefix"
    note.delete()
    _delete_calendar(session)


def test_content(session: Session):
    # example: part content
    note = Note()
    note.content = "<p>Hello, world!</p>"

    assert note.content == "<p>Hello, world!</p>"

    # example: part content_str
    note = Note()
    note.content_str = "<p>Hello, world!</p>"

    assert note.content_str == "<p>Hello, world!</p>"


def test_attachments(note: Note, images):
    # example: off
    images()
    # example: on
    # example: part list
    from pathlib import Path

    note.attachments = [
        Attachment(title="image1.png", content=b"..."),
        Path("image2.png"),
        open("image3.png", "rb"),
    ]

    assert len(note.attachments) == 3

    # example: part title
    # ok: title supplied explicitly
    note.attachments = [Attachment(title="image.png", content=b"...")]

    # example: part create
    note = Note(title="My note", attachments=[Path("image.png")])

    # example: part access
    attachment = note.attachments[0]

    assert attachment.content == Path("image.png").read_bytes()
    assert attachment.role == "image"

    # example: part save
    note.attachments[0].save("image_copy.png")

    # example: off
    assert Path("image_copy.png").read_bytes() == Path("image.png").read_bytes()


def test_custom_accessor(session: Session):
    class MyNote(Note):
        @property
        def my_label(self) -> str | None:
            return self.labels.get_value("myLabel")

        @my_label.setter
        def my_label(self, val: str):
            self.labels.set_value("myLabel", val)

    note = MyNote(title="My note")

    note.my_label = "my_value"
    assert note.my_label == "my_value"


# ------------------------------------------------------------------------------
# Attributes
# ------------------------------------------------------------------------------


def test_attributes(session: Session, note: Note):
    # example: off
    other_note = session.root
    # example: on
    # example: part bind
    note += Label("myLabel")
    note += [Label("myLabel2", "myValue2"), Relation("myRelation", other_note)]

    # example: off
    assert len(note.attributes.owned) == 3
    note.attributes.owned = []
    # example: on
    # example: part index
    assert "priority" not in note

    note["priority"] = "10"

    assert "priority" in note
    assert note["priority"] == "10"

    # example: part label
    assert "myLabel" not in note.labels
    assert note.labels.get_value("myLabel") is None

    note.labels.set_value("myLabel", "myValue1")

    assert "myLabel" in note.labels
    assert note.labels.get_value("myLabel") == "myValue1"

    # example: part labels
    assert len(note.labels.get_all("myLabel")) == 1
    assert note.labels.get_values("myLabel") == ["myValue1"]

    # example: part relation
    assert "myRelation" not in note.relations
    assert note.relations.get_target("myRelation") is None

    note.relations.set_target("myRelation", other_note)

    assert "myRelation" in note.relations
    assert note.relations.get_target("myRelation") is other_note

    # example: part relations
    assert len(note.relations.get_all("myRelation")) == 1
    assert note.relations.get_targets("myRelation") == [other_note]


# ------------------------------------------------------------------------------
# Declarative notes
# ------------------------------------------------------------------------------


def test_declarative(session: Session):
    class MyNote(BaseDeclarativeNote):
        pass

    # example: off
    assert MyNote().title == "MyNote"


def test_declarative_fields(session: Session):
    class MyNote(BaseDeclarativeNote):
        title_ = "My title"
        note_type_ = "text"
        mime_ = "text/html"
        content_ = "<p>Hello, world!</p>"

    # example: off
    note = MyNote()
    assert note.title == "My title"
    assert note.content == "<p>Hello, world!</p>"


def test_declarative_attributes(session: Session):
    class Root(BaseDeclarativeNote):
        note_id_ = "root"

    @label("myLabel")
    @relation("myRelation", Root)
    class MyNote(BaseDeclarativeNote):
        pass

    my_note = MyNote()

    # example: off
    _check_attributes(my_note, session)


def test_imperative_attributes(session: Session):
    my_note = Note(title="MyNote")
    my_note += [
        Label("myLabel"),
        Relation("myRelation", Note(note_id="root")),
    ]

    # example: off
    _check_attributes(my_note, session)


def test_declarative_icon(session: Session):
    class MyTask(BaseDeclarativeNote):
        icon = "bx bx-task"

    # example: off
    assert MyTask()["iconClass"] == "bx bx-task"


def test_promoted_attributes(session: Session):
    @label("person")
    @label_def("altName", multi=True)
    @label_def("birthday", value_type="date")
    @relation_def("livesAt")
    @relation_def("livedAt", multi=True)
    class Person(BaseWorkspaceTemplateNote):
        icon = "bx bxs-user-circle"

    # example: off
    person = Person()
    for name in ("label:altName", "label:birthday"):
        assert name in person
    for name in ("relation:livesAt", "relation:livedAt"):
        assert name in person


def test_declarative_children(session: Session):
    class Child1(BaseDeclarativeNote):
        pass

    class Child2(BaseDeclarativeNote):
        pass

    class Child3(BaseDeclarativeNote):
        pass

    @children(  # implicit branch prefix
        Child1,
        (Child2, "My prefix"),
    )
    @child(Child3, prefix="My prefix", expanded=True)  # explicit branch params
    class Parent(BaseDeclarativeNote):
        pass

    my_note = Parent()

    # example: off
    _check_children(my_note)


def test_imperative_children(session: Session):
    my_note = Note(title="Parent")
    my_note += [
        Note(title="Child1"),
        (Note(title="Child2"), "My prefix"),
        Branch(child=Note(title="Child3"), prefix="My prefix", expanded=True),
    ]

    # example: off
    _check_children(my_note)


def test_mixin(session: Session):
    # example: part mixin
    @label("sorted")
    class SortedMixin(BaseDeclarativeMixin):
        pass

    # example: part note
    class MySortedNote(BaseDeclarativeNote, SortedMixin):
        pass

    # example: off
    assert "sorted" in MySortedNote()


def test_content_file(session: Session, pytestconfig: Config):
    class MyFrontendScript(BaseDeclarativeNote):
        note_type_ = "code"
        mime_ = "application/javascript;env=frontend"
        content_file = "assets/myFrontendScript.js"

    # example: off
    path = pytestconfig.rootpath / "test/examples/assets/myFrontendScript.js"
    assert MyFrontendScript().content == path.read_text()


def test_leaf(session: Session):
    @label("sorted")
    class Contacts(BaseDeclarativeNote):
        icon = "bx bx-group"
        singleton = True
        leaf = True

    # example: off
    assert Contacts() is Contacts()


def test_singleton(session: Session):
    @label("template")
    @label("iconClass", "bx bx-task")
    class Task(BaseDeclarativeNote):
        singleton = True

    # example: off
    assert Task() is Task()


def test_idempotent(session: Session):
    # note_id won't change if we move the class to a different module
    @label("template")
    @label("iconClass", "bx bx-task")
    class Task(BaseDeclarativeNote):
        idempotent = True

    # example: off
    assert Task() is Task()


def test_note_id_seed(session: Session):
    # note_id won't change if we rename the class or move it to a different module
    @label("template")
    @label("iconClass", "bx bx-task")
    class Task(BaseDeclarativeNote):
        note_id_seed = "Task"

    # example: off
    assert Task() is Task()


def test_note_id(session: Session):
    class MyNote(BaseDeclarativeNote):
        note_id_ = "my_note_id"

    # example: off
    assert MyNote().note_id == "my_note_id"


def test_declarative_relation(session: Session):
    # example: off
    class Task(BaseTemplateNote):
        pass

    # example: on
    # example: part declare
    @relation("template", Task)
    class TaskInstance(BaseDeclarativeNote):
        pass

    # example: part create
    my_task = TaskInstance()

    assert my_task.relations.get_target("template") is Task()


def test_custom_init(session: Session):
    class MyMixin(BaseDeclarativeMixin):
        my_label: str | None = None
        """
        If set, add label `myLabel` with provided value.
        """

        def init(self, attributes: list[BaseAttribute], children: list[Branch]):
            if self.my_label is not None:
                attributes.append(
                    self.create_declarative_label("myLabel", self.my_label)
                )

    class MyNote(BaseDeclarativeNote, MyMixin):
        """
        This note will automatically have the label `#myLabel=my-label-value`.
        """

        my_label = "my-label-value"

    my_note = MyNote()
    assert my_note["myLabel"] == "my-label-value"


def test_template(session: Session):
    class Task(BaseTemplateNote):
        icon = "bx bx-task"

    # example: off
    _check_task(Task())


def test_template_equivalent(session: Session):
    @label("template")
    @label("iconClass", "bx bx-task")
    class Task(BaseDeclarativeNote):
        pass

    # example: off
    _check_task(Task())


# ------------------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------------------


def test_tree_show(session: Session):
    """
    Only the output is shown, as from `trilium-alchemy tree --search ... show`.
    """
    projects = Note(title="Projects", note_id="sD5bZtMbkjVv", parents=session.root)
    project = Note(title="My cool project", note_id="oG3kVb2rXDms", parents=projects)
    project += [
        Label("myCoolProject"),
        Note(title="Design", note_id="TRJq0fWc1BzF"),
        Note(title="Tasks", note_id="Hki8uYp4nARe"),
    ]
    session.flush()

    result = CliRunner().invoke(app, ["tree", "--search", "#myCoolProject", "show"])
    assert result.exit_code == 0
    print(result.stdout, end="")

    projects.delete()
    session.flush()


def _delete_calendar(session: Session):
    session.search("#calendarRoot")[0].delete()
    session.flush()


def _check_attributes(note: Note, session: Session):
    assert note.title == "MyNote"
    assert note["myLabel"] == ""
    assert note.relations.get_target("myRelation") is session.root


def _check_children(note: Note):
    assert note.title == "Parent"
    assert [(b.child.title, b.prefix, b.expanded) for b in note.branches.children] == [
        ("Child1", "", False),
        ("Child2", "My prefix", False),
        ("Child3", "My prefix", True),
    ]


def _check_task(note: Note):
    assert note["template"] == ""
    assert note["iconClass"] == "bx bx-task"
