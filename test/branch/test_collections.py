"""
Test interfaces to collections of branches and the corresponding notes.
"""

from pytest import LogCaptureFixture, MonkeyPatch, raises
from trilium_client.exceptions import ServiceException
from trilium_client.models.branch import Branch as EtapiBranchModel

from trilium_alchemy import *
from trilium_alchemy.core.note.branches import BranchLookupMixin, NoteLookupMixin


def test_unassigned(session: Session):
    with raises(ValueError, match="has no child note"):
        _ = Branch(parent=session.root, session=session).child


def test_model(session: Session, branch: Branch):
    assert branch.utc_date_modified is not None

    # models are only given by id when fetching notes
    with raises(NotImplementedError):
        Branch._from_model(EtapiBranchModel())


def test_root_dependencies(session: Session):
    """
    Branch of the root note doesn't have a parent on which to depend.
    """
    branch = Branch(child=session.root, session=session)
    assert branch._dependencies == {session.root}


def test_delete_failure(
    session: Session,
    branch: Branch,
    monkeypatch: MonkeyPatch,
    caplog: LogCaptureFixture,
):
    def fail(branch_id: str):
        raise ServiceException(status=500, reason=f"failed: {branch_id}")

    branch.delete()
    with monkeypatch.context() as m:
        m.setattr(session.api, "delete_branch_by_id", fail)
        session.flush()

    assert f"failed: {branch.branch_id}" in caplog.text


def test_lookup(session: Session, note: Note):
    """
    Lookup requires a collection which can be iterated.
    """
    with raises(NotImplementedError):
        BranchLookupMixin().lookup_branch(note)

    with raises(NotImplementedError):
        NoteLookupMixin().lookup_note("title")


def test_branches(note1: Note, note2: Note, branch: Branch):
    parent = note1.branches.parents[0]
    assert note1.branches[0] is parent
    assert note1.branches[1] is branch
    assert note1.branches[:] == [parent, branch]

    assert branch in note2.branches.parents
    assert parent not in note2.branches.parents

    assert repr(branch) in repr(note1.branches.children)
    assert repr(note1.branches.parents) == f"Set: {{{parent!r}}}"

    with raises(AttributeError, match="Ambiguous assignment"):
        note1.branches._setattr([])


def test_parents(session: Session, note1: Note, note2: Note):
    root = session.root

    # return a new set without changing the note
    assert note2.parents + note1 == {root, note1}
    assert note2.parents[:] == [root]

    note2.parents.add(note1)
    assert set(note2.parents) == {root, note1}
    branch = note2.branches.lookup_branch(note1)
    assert branch and branch._is_create

    note2.parents.discard(note1)
    assert note2.parents[:] == [root]
    assert note2 not in note1.children


def test_parent_branch(session: Session, note: Note):
    """
    Pass a branch as the parent of a new note.
    """
    branch = Branch(parent=note, prefix="My prefix", session=session)
    child = Note(title="Child", parents=branch, session=session)

    assert child.branches.parents[0] is branch
    assert branch.child is child
    assert list(note.children) == [child]


def test_children(session: Session, note: Note):
    child1, child2, child3 = (
        Note(title=f"Child {i}", session=session) for i in range(1, 4)
    )

    # return a new list without changing the note
    assert note.children + child1 == [child1]
    assert len(note.children) == 0

    note.children = [child1, child2]
    branch2 = note.branches.children[1]

    # replace first child, keeping the branch of the second
    note.children[0:1] = [child3]
    assert list(note.children) == [child3, child2]
    assert note.branches.children[1] is branch2

    # existing children keep their branch, updated with a prefix if given
    note.branches.children = [(child2, "My prefix"), child3]  # type: ignore
    assert list(note.children) == [child2, child3]
    assert note.branches.children[0] is branch2
    assert branch2.prefix == "My prefix"
