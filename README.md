<p align="center">
  <img src="./doc/_static/logo-light.svg#gh-light-mode-only" alt="Logo" />
  <img src="./doc/_static/logo-dark.svg#gh-dark-mode-only" alt="Logo" />
</p>

# TriliumAlchemy

<!-- pyprojkit-description-start -->
Python SDK and CLI toolkit for Trilium Notes
<!-- pyprojkit-description-end -->

[![Downloads](https://static.pepy.tech/badge/trilium-alchemy)](https://pepy.tech/project/trilium-alchemy) <!-- pyprojkit-badges-start -->
[![Python versions](https://img.shields.io/pypi/pyversions/trilium-alchemy.svg)](https://pypi.org/project/trilium-alchemy)
[![PyPI](https://img.shields.io/pypi/v/trilium-alchemy?color=%2334D058&label=pypi%20package)](https://pypi.org/project/trilium-alchemy)
[![Coverage](./badges/cov.svg?dummy=8484744)]()
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Preflight](https://github.com/mm21/trilium-alchemy/actions/workflows/pyprojkit-preflight.yml/badge.svg?branch=main)](https://github.com/mm21/trilium-alchemy/actions/workflows/pyprojkit-preflight.yml)
[![Release](https://github.com/mm21/trilium-alchemy/actions/workflows/pyprojkit-release.yml/badge.svg)](https://github.com/mm21/trilium-alchemy/actions/workflows/pyprojkit-release.yml)
[![Docs](https://github.com/mm21/trilium-alchemy/actions/workflows/pyprojkit-docs.yml/badge.svg)](https://github.com/mm21/trilium-alchemy/actions/workflows/pyprojkit-docs.yml) <!-- pyprojkit-badges-end -->

<!-- pyprojkit-documentation-start -->
View the full documentation here: <https://mm21.github.io/trilium-alchemy/>
<!-- pyprojkit-documentation-end -->

<!-- pyprojkit-toc-start min=2 max=4 -->
- [Getting started](#getting-started)
- [CLI](#cli)
- [Working with notes](#working-with-notes)
- [Pythonic note interfaces](#pythonic-note-interfaces)
  - [Single-valued label accessor](#single-valued-label-accessor)
  - [Entity bind operator: `+=`](#entity-bind-operator-)
  - [Clone operator: `^=`](#clone-operator-)
  - [Content](#content)
  - [Attachments](#attachments)
  - [Custom attribute accessors](#custom-attribute-accessors)
- [Declarative notes: Notes as code](#declarative-notes-notes-as-code)
  - [Note subclasses](#note-subclasses)
  - [Setting fields](#setting-fields)
  - [Adding attributes](#adding-attributes)
    - [Icon helper](#icon-helper)
    - [Promoted attributes](#promoted-attributes)
  - [Adding children](#adding-children)
  - [Mixin subclasses](#mixin-subclasses)
  - [Setting content from file](#setting-content-from-file)
  - [Leaf notes](#leaf-notes)
<!-- pyprojkit-toc-end -->

## Getting started

This guide assumes you have some familiarity with [Trilium](https://github.com/TriliumNext/Trilium) itself; namely the basic concepts of [notes](https://docs.triliumnotes.org/user-guide/concepts/notes), [attributes](https://docs.triliumnotes.org/user-guide/advanced-usage/attributes), and [branches](https://docs.triliumnotes.org/user-guide/concepts/navigation/tree-concepts#branch).

Install from PyPI:

```bash
pip install trilium-alchemy
```

To connect to a Trilium server, you need to supply either an ETAPI token or password. A token is the recommended mechanism; create a new token in Trilium's UI from Options &rarr; ETAPI. If you provide a password, a temporary token is created for you.

In TriliumAlchemy, the `Session` class is the fundamental interface to interact with Trilium. It implements a [unit of work](https://martinfowler.com/eaaCatalog/unitOfWork.html) pattern, much like [SQLAlchemy's `Session`](https://docs.sqlalchemy.org/en/20/orm/session.html). (In fact, the design for this project was based heavily on SQLAlchemy and therefore inspired its name as well.)

As you make changes to Trilium objects, their state is maintained in the `Session` to which they belong. When you're done making changes and invoke `Session.flush()`, the unit of work dependency solver determines the order in which to commit changes to Trilium and commits them. For example, new notes need to be created before their attributes.

Below is an example of how to create a `Session`:

```python
from trilium_alchemy import Session

# your host here
HOST = "http://localhost:8080"

# your token here
TOKEN = "my-token"

session = Session(HOST, token=TOKEN)
```

Once you're done making changes, simply commit them to Trilium using `Session.flush()`:

```python
session.flush()
```

The `Session` implements a context manager which automatically invokes `flush()` upon exit. For example:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_context" show="code" -->
```python
with Session(HOST, token=TOKEN) as session:
    # create a new note under root
    note = Note(title="My note", parents=session.root)

    # session.flush() will be invoked automatically
```
<!-- pyprojkit-example-end -->

## CLI

Upon installation, you can use the `trilium-alchemy` CLI tool to manage Trilium. See the documentation for details: [CLI](https://mm21.github.io/trilium-alchemy/tools/index.html)

## Working with notes

See the full documentation here: <https://mm21.github.io/trilium-alchemy/sdk/working-with-notes/index.html>

There are 3 kinds of objects in Trilium, represented in TriliumAlchemy as the following classes:

- `Note`
- `BaseAttribute` base class, with concrete classes `Label` and `Relation`
- `Branch`, linking a parent and child note

Once you have a `Session`, you can begin to interact with Trilium. The first `Session` created is registered as the default for any subsequent Trilium objects created.

The following shows an example of creating a new note under today's [day note](https://docs.triliumnotes.org/user-guide/advanced-usage/advanced-showcases/day-notes):

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_day_note" show="code" -->
```python
with Session(HOST, token=TOKEN) as session:
    # get today's day note
    today = session.get_today_note()

    # create a new note under today
    note = Note(title="New note about today", parents=today)

    # add some content
    note.content = "<p>Hello, world!</p>"
```
<!-- pyprojkit-example-end -->

## Pythonic note interfaces

This project implements idiomatic interfaces for working with notes.

### Single-valued label accessor

Values of single-valued attributes can be accessed by indexing into the note itself. For example:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_label_accessor" show="code" -->
```python
note["myLabel"] = "myValue"
assert note["myLabel"] == "myValue"
```
<!-- pyprojkit-example-end -->

This creates the label `myLabel` if it doesn't already exist.

### Entity bind operator: `+=`

Use `+=` to add a `Label`, `Relation`, `Branch` (parent or child), or child `Note`.

Add a label:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_bind_label" show="code" -->
```python
note += Label("myLabel")
assert note.labels.get_value("myLabel") == ""
```
<!-- pyprojkit-example-end -->

Add a relation:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_bind_relation" show="code" -->
```python
note += Relation("myRelation", session.root)
assert note.relations.get_target("myRelation") is session.root
```
<!-- pyprojkit-example-end -->

Add a child branch implicitly with empty prefix:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_bind_child" show="code" -->
```python
note += Note(title="Child note")
assert note.children[0].title == "Child note"
```
<!-- pyprojkit-example-end -->

Add a child branch implicitly with prefix specified as `tuple[Note, str]`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_bind_child_prefix" show="code" -->
```python
note += (Note(title="Child note"), "My prefix")
assert note.children[0].title == "Child note"
```
<!-- pyprojkit-example-end -->

Or equivalently, explicitly create a child branch:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_bind_child_branch" show="code" -->
```python
child = Note(title="Child note")
note += Branch(child=child, prefix="My prefix")

assert note.branches.children[0].prefix == "My prefix"
assert note.children[0] is child
```
<!-- pyprojkit-example-end -->

Similarly, explicitly create a parent branch:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_bind_parent_branch" show="code" -->
```python
note += Branch(parent=session.root, prefix="My prefix")
assert note.branches.parents[0].prefix == "My prefix"
```
<!-- pyprojkit-example-end -->

### Clone operator: `^=`

Use `^=` to add another note as a parent, cloning it:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_clone" part="clone" show="code" -->
```python
# get today's day note
today = session.get_today_note()

# clone to today
note ^= today

assert note in today.children
assert today in note.parents
```
<!-- pyprojkit-example-end -->

Specify a branch prefix by passing a `tuple[Note, str]`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_clone" part="prefix" show="code" -->
```python
note ^= (today, "My prefix")
```
<!-- pyprojkit-example-end -->

### Content

To access note content, get or set `Note.content`. Content type should be `str` if `Note.is_string` is `True`, and `bytes` otherwise.

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_content" part="content" show="code" -->
```python
note = Note()
note.content = "<p>Hello, world!</p>"

assert note.content == "<p>Hello, world!</p>"
```
<!-- pyprojkit-example-end -->

For type-safe access, use `Note.content_str` or `Note.content_bin`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_content" part="content_str" show="code" -->
```python
note = Note()
note.content_str = "<p>Hello, world!</p>"

assert note.content_str == "<p>Hello, world!</p>"
```
<!-- pyprojkit-example-end -->

Type-safe accessors will raise `ValueError` if the content is not of the expected type as determined by `Note.is_string`.

### Attachments

A note can have any number of attachments, accessed as a list via `Note.attachments`. Trilium only supports image attachments.

Assign a list of attachments, replacing the existing list, or modify individual items by index or slice. Each item may be an `Attachment`, a `Path`, or a binary file handle with a `.name`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_attachments" part="list" show="code" -->
```python
from pathlib import Path

note.attachments = [
    Attachment(title="image1.png", content=b"..."),
    Path("image2.png"),
    open("image3.png", "rb"),
]

assert len(note.attachments) == 3
```
<!-- pyprojkit-example-end -->

When a `Path` or file handle is provided, the title and MIME type are derived from the filename. Raw `bytes` is not accepted in the list since a title can't be derived; construct an `Attachment` explicitly with a title instead:

```python
# raises ValueError: no title can be derived
note.attachments = [b"..."]
```

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_attachments" part="title" show="code" -->
```python
# ok: title supplied explicitly
note.attachments = [Attachment(title="image.png", content=b"...")]
```
<!-- pyprojkit-example-end -->

Attachments can also be passed when creating a note:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_attachments" part="create" show="code" -->
```python
note = Note(title="My note", attachments=[Path("image.png")])
```
<!-- pyprojkit-example-end -->

Access an attachment's content as `bytes`, along with its `role`, `mime`, and `title`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_attachments" part="access" show="code" -->
```python
attachment = note.attachments[0]

assert attachment.content == Path("image.png").read_bytes()
assert attachment.role == "image"
```
<!-- pyprojkit-example-end -->

Save an attachment's content to a file using `Attachment.save`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_attachments" part="save" show="code" -->
```python
note.attachments[0].save("image_copy.png")
```
<!-- pyprojkit-example-end -->

### Custom attribute accessors

Use a `Note` subclass to implement custom interfaces, for example attribute accessors:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_custom_accessor" show="code" -->
```python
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
```
<!-- pyprojkit-example-end -->

## Declarative notes: Notes as code

One of the goals of this project is to enable building, maintaining, and sharing complex note hierarchies using Python. This approach is declarative in nature, inspired by SQLAlchemy's [declarative mapping](https://docs.sqlalchemy.org/en/20/orm/mapping_styles.html#orm-declarative-mapping) approach.

The general idea of declarative programming is that you specify the desired end state, not the steps needed to reach it.

For a fully-featured example of a note hierarchy designed using this approach, see [Event tracker](https://mm21.github.io/trilium-alchemy/sdk/declarative-notes/event-tracker.html).

### Note subclasses

The basic technique is to subclass `BaseDeclarativeNote`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative" show="code" -->
```python
class MyNote(BaseDeclarativeNote):
    pass
```
<!-- pyprojkit-example-end -->

When you subclass `BaseDeclarativeNote`, you're saying that attributes and child branches will be maintained by the class definition itself. Therefore any existing attributes or children will be deleted or modified to reflect the class.

### Setting fields

Set the corresponding `Note` fields upon instantiation by setting attributes suffixed with `_`:

- `title_`
- `note_type_`
- `mime_`
- `content_`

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

### Adding attributes

To add attributes, use the decorators `label` and `relation`:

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

#### Icon helper

To set an icon (label `#iconClass`), simply set the `icon` attribute:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_declarative_icon" show="code" -->
```python
class MyTask(BaseDeclarativeNote):
    icon = "bx bx-task"
```
<!-- pyprojkit-example-end -->

#### Promoted attributes

A special type of label is one which defines a [promoted attribute](https://docs.triliumnotes.org/user-guide/advanced-usage/attributes/promoted-attributes). Decorators `label_def` and `relation_def` are provided for convenience.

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

![Screenshot](doc/sdk/declarative-notes/images/template-screenshot.png)

Use `alias` to show a friendlier name in the UI, e.g. `@label_def("altName", alias="Alternative name")`.

### Adding children

Use `children` or `child` to add children:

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

### Mixin subclasses

Sometimes you want to logically group and reuse attributes and/or children, but don't need a fully-featured `BaseDeclarativeNote`. In those cases you can use a `BaseDeclarativeMixin`.

The basic technique is to subclass `BaseDeclarativeMixin`:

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

### Setting content from file

Set note content from a file by setting `content_file`:

<!-- pyprojkit-example-start test="test/examples/test_docs.py::test_content_file" show="code" -->
```python
class MyFrontendScript(BaseDeclarativeNote):
    note_type_ = "code"
    mime_ = "application/javascript;env=frontend"
    content_file = "assets/myFrontendScript.js"
```
<!-- pyprojkit-example-end -->

The filename is relative to the package or subpackage the class is defined in. Currently accessing parent paths (`".."`) is not supported.

### Leaf notes

If you design a note hierarchy using this approach, you might want to designate some "folder" notes to hold notes maintained in the UI. Set `BaseDeclarativeNote.leaf` to indicate this, in which case existing children are kept intact and using `children` or `child` will raise an exception.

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
