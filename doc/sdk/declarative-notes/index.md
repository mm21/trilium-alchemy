(declarative-notes)=
# Declarative notes: Notes as code

```{toctree}
:maxdepth: 2
:hidden:

template-notes
event-tracker
```

One of the goals of this project is to enable building, maintaining, and sharing complex note hierarchies using Python. This approach is declarative in nature, inspired by SQLAlchemy's [declarative mapping](https://docs.sqlalchemy.org/en/20/orm/mapping_styles.html#orm-declarative-mapping) approach.

The general idea of declarative programming is that you specify the desired end state, not the steps needed to reach it.

For a fully-featured example of a note hierarchy designed using this approach, see {ref}`event-tracker`.

## Note subclasses

The basic technique is to subclass {obj}`BaseDeclarativeNote`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative" show="code" -->
```python
class MyNote(BaseDeclarativeNote):
    pass
```
<!-- pyprojkit-example-end -->

When you subclass {obj}`BaseDeclarativeNote`, you're saying that attributes and child branches will be maintained by the class definition itself. Therefore any existing attributes or children will be deleted or modified to reflect the class.

## Setting fields

Set the corresponding {obj}`Note` fields upon instantiation by setting attributes suffixed with `_`:

- {obj}`BaseDeclarativeNote.title_`
- {obj}`BaseDeclarativeNote.note_type_`
- {obj}`BaseDeclarativeNote.mime_`
- {obj}`BaseDeclarativeNote.content_`

For example:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative_fields" show="code" -->
```python
class MyNote(BaseDeclarativeNote):
    title_ = "My title"
    note_type_ = "text"
    mime_ = "text/html"
    content_ = "<p>Hello, world!</p>"
```
<!-- pyprojkit-example-end -->

## Adding attributes

To add attributes, use the decorators {obj}`label` and {obj}`relation`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative_attributes" show="code" -->
```python
class Root(BaseDeclarativeNote):
    note_id_ = "root"


@label("myLabel")
@relation("myRelation", Root)
class MyNote(BaseDeclarativeNote):
    pass


my_note = MyNote()
```
<!-- pyprojkit-example-end -->

This is equivalent to the following imperative approach:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_imperative_attributes" show="code" -->
```python
my_note = Note(title="MyNote")
my_note += [
    Label("myLabel"),
    Relation("myRelation", Note(note_id="root")),
]
```
<!-- pyprojkit-example-end -->

### Icon helper

To set an icon (label `#iconClass`), simply set the `icon` attribute:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative_icon" show="code" -->
```python
class MyTask(BaseDeclarativeNote):
    icon = "bx bx-task"
```
<!-- pyprojkit-example-end -->

### Promoted attributes

A special type of label is one which defines a [promoted attribute](https://docs.triliumnotes.org/user-guide/advanced-usage/attributes/promoted-attributes). Decorators {obj}`label_def` and {obj}`relation_def` are provided for convenience.

The following creates a workspace template with an icon and a few promoted attributes:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_promoted_attributes" show="code" -->
```python
@label("person")
@label_def("altName", multi=True)
@label_def("birthday", value_type="date")
@relation_def("livesAt")
@relation_def("livedAt", multi=True)
class Person(BaseWorkspaceTemplateNote):
    icon = "bx bxs-user-circle"
```
<!-- pyprojkit-example-end -->

![Screenshot](images/template-screenshot.png)

Use `alias` to show a friendlier name in the UI, e.g. `@label_def("altName", alias="Alternative name")`.

## Adding children

Use {obj}`children` or {obj}`child` to add children:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative_children" show="code" -->
```python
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
```
<!-- pyprojkit-example-end -->

This is equivalent to the following imperative approach:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_imperative_children" show="code" -->
```python
my_note = Note(title="Parent")
my_note += [
    Note(title="Child1"),
    (Note(title="Child2"), "My prefix"),
    Branch(child=Note(title="Child3"), prefix="My prefix", expanded=True),
]
```
<!-- pyprojkit-example-end -->

## Mixin subclasses

Sometimes you want to logically group and reuse attributes and/or children, but don't need a fully-featured {obj}`BaseDeclarativeNote`. In those cases you can use a {obj}`BaseDeclarativeMixin`.

The basic technique is to subclass {obj}`BaseDeclarativeMixin`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_mixin" part="mixin" show="code" -->
```python
@label("sorted")
class SortedMixin(BaseDeclarativeMixin):
    pass
```
<!-- pyprojkit-example-end -->

Now you can simply inherit from this mixin if you want a note's children to be sorted:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_mixin" part="note" show="code" -->
```python
class MySortedNote(BaseDeclarativeNote, SortedMixin):
    pass
```
<!-- pyprojkit-example-end -->

## Setting content from file

Set note content from a file by setting {obj}`BaseDeclarativeNote.content_file`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_content_file" show="code" -->
```python
class MyFrontendScript(BaseDeclarativeNote):
    note_type_ = "code"
    mime_ = "application/javascript;env=frontend"
    content_file = "assets/myFrontendScript.js"
```
<!-- pyprojkit-example-end -->

The filename is relative to the package or subpackage the class is defined in. Currently accessing parent paths (`".."`) is not supported.

```{note}
If you use [uv](https://docs.astral.sh/uv/) and want to publish a Python note hierarchy with content from a file, no additional steps are needed to package these files if they reside within your package. If you use setuptools, you'll need to use `package_data` or `data_files` to include them (however using setuptools for this is currently untested).
```

## Singleton notes

In some cases it's important to generate the same {obj}`Note.note_id` every time the class is instantiated. Templates, for example, should have only one instance and be automatically updated as changes are made to the code. This behavior can be accomplished in a number of ways.

```{warning}
Without setting {obj}`BaseDeclarativeNote.leaf`, TriliumAlchemy assumes that you want to explicitly specify the note's children in the class itself. Therefore it will delete any existing children which aren't declaratively added. See {ref}`leaf-notes` to learn more.
```

### Setting `singleton`

When {obj}`BaseDeclarativeNote.singleton` is set, the note's `note_id` is generated based on the fully qualified class name, i.e. the class name including its modpath.

The following creates a template note for a task:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_singleton" show="code" -->
```python
@label("template")
@label("iconClass", "bx bx-task")
class Task(BaseDeclarativeNote):
    singleton = True
```
<!-- pyprojkit-example-end -->

### Setting `idempotent`

When {obj}`BaseDeclarativeNote.idempotent` is set, the class name (not fully qualified) is hashed to generate `note_id`.

It uses the same hash algorithm used by {obj}`BaseDeclarativeNote.singleton`.

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_idempotent" show="code" -->
```python
# note_id won't change if we move the class to a different module
@label("template")
@label("iconClass", "bx bx-task")
class Task(BaseDeclarativeNote):
    idempotent = True
```
<!-- pyprojkit-example-end -->

### Setting `note_id_seed`

When {obj}`BaseDeclarativeNote.note_id_seed` is set, the provided value is hashed to generate `note_id`.

It uses the same hash algorithm used by {obj}`BaseDeclarativeNote.singleton` and {obj}`BaseDeclarativeNote.idempotent`.

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_note_id_seed" show="code" -->
```python
# note_id won't change if we rename the class or move it to a different module
@label("template")
@label("iconClass", "bx bx-task")
class Task(BaseDeclarativeNote):
    note_id_seed = "Task"
```
<!-- pyprojkit-example-end -->

### Setting `note_id`

When {obj}`BaseDeclarativeNote.note_id_` is set, the provided value is used as {obj}`Note.note_id` directly.

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_note_id" show="code" -->
```python
class MyNote(BaseDeclarativeNote):
    note_id_ = "my_note_id"
```
<!-- pyprojkit-example-end -->

### Passing `note_id`

When `note_id` is passed in the constructor of a {obj}`BaseDeclarativeNote` subclass, it's similarly considered a singleton.

### Child of singleton

Every child of a singleton note is required to also have a deterministic `note_id`. Therefore a `note_id` is generated for children of singletons, even if they don't satisfy any of the above criteria. 

This is recursive, so an entire note tree specified by {obj}`BaseDeclarativeNote` subclasses will be instantiated with a deterministic `note_id` if the root satisfies any of the above criteria.

## Adding relations

You can declaratively add a relation to another note, as long as the target note is a singleton.

For example, to create a `~template` relation:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative_relation" part="declare" show="code" -->
```python
@relation("template", Task)
class TaskInstance(BaseDeclarativeNote):
    pass
```
<!-- pyprojkit-example-end -->

Now you can create a task by simply instantiating `TaskInstance`, and it will automatically have `~template=Task`.

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative_relation" part="create" show="code" -->
```python
my_task = TaskInstance()

assert my_task.relations.get_target("template") is Task()
```
<!-- pyprojkit-example-end -->

## Custom initializer to add attributes and children

Implement {obj}`BaseDeclarativeMixin.init` to add attributes and children dynamically. Use the following APIs to add attributes and children:

- {obj}`BaseDeclarativeMixin.create_declarative_label`
- {obj}`BaseDeclarativeMixin.create_declarative_relation`
- {obj}`BaseDeclarativeMixin.create_declarative_child`

These APIs are required for singleton notes to generate a deterministic id for attributes and children, generating the same subtree every time the {obj}`BaseDeclarativeNote` subclass is instantiated.

For example, a mixin which provides a convenient way to set an attribute `#myLabel` to a given value:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_custom_init" show="code" -->
```python
class MyMixin(BaseDeclarativeMixin):
    my_label: str | None = None
    """
        If set, add label `myLabel` with provided value.
        """

    def init(self, attributes: list[BaseAttribute], children: list[Branch]):
        if self.my_label is not None:
            attributes.append(self.create_declarative_label("myLabel", self.my_label))


class MyNote(BaseDeclarativeNote, MyMixin):
    """
    This note will automatically have the label `#myLabel=my-label-value`.
    """

    my_label = "my-label-value"


my_note = MyNote()
assert my_note["myLabel"] == "my-label-value"
```
<!-- pyprojkit-example-end -->

(leaf-notes)=
## Leaf notes

If you design a note hierarchy using this approach, you might want to designate some "folder" notes to hold notes maintained in the UI. Set {obj}`BaseDeclarativeNote.leaf` to indicate this, in which case existing children are kept intact and using {obj}`children` or {obj}`child` will raise an exception.

For example, this would be necessary for a list of contacts:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_leaf" show="code" -->
```python
@label("sorted")
class Contacts(BaseDeclarativeNote):
    icon = "bx bx-group"
    singleton = True
    leaf = True
```
<!-- pyprojkit-example-end -->

Now, assuming it has been placed in your hierarchy, you can access your contact list by simply instantiating `Contacts`.

If `leaf is False`{l=python} and `note_id` is deterministically generated (e.g. it's a singleton or child of a singleton), a label `#cssClass=triliumAlchemyDeclarative` is added by TriliumAlchemy. This enables hiding of the "Add child note" button in Trilium's UI via the {obj}`AppCss` note added by {obj}`BaseRootSystemNote`.
