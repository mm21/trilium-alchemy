"""
This module implements ORM access to Trilium and fundamental note capabilities.

See the {ref}`user-guide` for a detailed walkthrough with examples.
"""

__submodules__ = [
    "session",
    "note",
    "branch",
    "attribute",
    "declarative",
    "exceptions",
    "entity",
]
__canonical_children__ = __submodules__

# isort: off
# <AUTOGEN_INIT>
from .session import (
    Session,
)
from .note import (
    Note,
    Attachment,
)
from .branch import (
    Branch,
)
from .attribute import (
    Label,
    Relation,
    BaseAttribute,
)
from .declarative import (
    BaseDeclarativeNote,
    BaseDeclarativeMixin,
    label,
    relation,
    label_def,
    relation_def,
    children,
    child,
)
from .exceptions import (
    ReadOnlyError,
    ValidationError,
)
from .entity import (
    BaseEntity,
    State,
)

__all__ = [
    "Session",
    "Note",
    "Attachment",
    "Branch",
    "Label",
    "Relation",
    "BaseAttribute",
    "BaseDeclarativeNote",
    "BaseDeclarativeMixin",
    "label",
    "relation",
    "label_def",
    "relation_def",
    "children",
    "child",
    "ReadOnlyError",
    "ValidationError",
    "BaseEntity",
    "State",
]
# </AUTOGEN_INIT>
