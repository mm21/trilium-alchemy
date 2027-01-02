"""
Test filesystem dump/load functionality.
"""

import logging
import shutil
from pathlib import Path

from pytest import FixtureRequest, LogCaptureFixture, raises

from trilium_alchemy import *
from trilium_alchemy.tools.fs.meta import META_FILENAME
from trilium_alchemy.tools.fs.note import dump_note, load_note
from trilium_alchemy.tools.fs.tree import (
    DumpStats,
    _find_note_dirs,
    _map_note_dir,
    dump_tree,
    load_tree,
    scan_content,
)

from ..conftest import compare_folders
from .fs_utils import (
    NOTE_1_DUMP_PATH,
    NOTE_1_ID,
    TREE_DUMP_PATH,
    check_note_1,
    create_note_1,
    teardown_note_1,
)


def test_dump_note(
    request: FixtureRequest, session: Session, note: Note, tmp_path: Path
):
    """
    Dump a single note and verify output, also verifying overwrite.
    """
    content_txt_path = tmp_path / "content.txt"
    content_bin_path = tmp_path / "content.bin"

    note_1 = create_note_1(session, note)

    dump_note(tmp_path, note_1)
    compare_folders(tmp_path, NOTE_1_DUMP_PATH)

    # change note content and add binary content
    note_1.content = "Changed content"
    content_bin_path.write_bytes(b"Test bytes")

    dump_note(tmp_path, note_1)

    # content should have been updated and binary content removed
    assert content_txt_path.read_text() == "Changed content"
    assert not content_bin_path.exists()

    # change dump content without updating metadata
    content_txt_path.write_text("Changed content 2")

    # dump without checking content hash
    dump_note(tmp_path, note_1)
    assert content_txt_path.read_text() == "Changed content 2"

    # dump and check content hash to update content
    dump_note(tmp_path, note_1, check_content_hash=True)
    assert content_txt_path.read_text() == "Changed content"

    teardown_note_1(request, session)


def test_load_note(request: FixtureRequest, session: Session, note: Note):
    """
    Load a single note and verify it.
    """
    # load and check
    note_1 = load_note(NOTE_1_DUMP_PATH, session)
    check_note_1(note_1, State.CREATE)

    # add parent and create, then check again
    note_1 ^= note
    session.flush()
    check_note_1(note_1, State.CLEAN)

    # modify data
    note_1.title = "New title"
    note_1.labels.set_value("label_1", "new_value")
    note_1.relations.set_target("relation_1", session.root)
    note_1.branches.children[0].prefix = "New prefix"

    assert note_1.state is State.UPDATE
    assert len(session.dirty_map[State.UPDATE]) == 4

    # reload from folder and check again
    note_1_reload = load_note(NOTE_1_DUMP_PATH, session)
    assert note_1 is note_1_reload
    assert session.dirty_count == 0
    check_note_1(note_1, State.CLEAN)

    teardown_note_1(request, session)


def test_dump_tree(
    request: FixtureRequest, session: Session, note: Note, tmp_path: Path
):
    """
    Dump note hierarchy to folder.
    """

    def print_stats(stats: DumpStats):
        print(f"Tree dump stats: {stats}")

    note_1 = create_note_1(session, note)

    # dump with dry run
    stats = dump_tree(tmp_path, [note_1], dry_run=True)
    assert stats.note_count == 2
    assert stats.update_count == 2
    assert stats.prune_count == 0

    # initial dump
    stats = dump_tree(tmp_path, [note_1], recurse=True, prune=False)

    print_stats(stats)
    assert stats.note_count == 2
    assert stats.update_count == 2
    assert stats.prune_count == 0

    # compare tmp_path with expected path
    compare_folders(tmp_path, TREE_DUMP_PATH)

    # add unexpected folders and file
    unexpected_folder = tmp_path / "unexpected-folder"
    unexpected_pruned_folder = tmp_path / "ab"  # should get pruned
    unexpected_file = tmp_path / "unexpected-file.txt"

    unexpected_folder.mkdir()
    unexpected_pruned_folder.mkdir()
    unexpected_file.write_text("")

    # dump with dry run
    stats = dump_tree(tmp_path, [note_1], dry_run=True)
    assert stats.note_count == 2
    assert stats.update_count == 0
    assert stats.prune_count == 1

    # dump with pruning
    stats = dump_tree(tmp_path, [note_1])

    print_stats(stats)
    assert stats.note_count == 2
    assert stats.update_count == 0
    assert stats.prune_count == 1

    assert unexpected_folder.exists()
    assert not unexpected_pruned_folder.exists()
    assert unexpected_file.exists()

    # remove unexpected folder/file and compare again
    unexpected_folder.rmdir()
    unexpected_file.unlink()
    compare_folders(tmp_path, TREE_DUMP_PATH)

    note_1_path = _map_note_dir(note_1)
    content_file = tmp_path / note_1_path / "content.txt"

    orig_content = content_file.read_text()
    updated_content = "Updated content"

    # manually modify content for note 1
    content_file.write_text(updated_content)

    # dump again, content should not be updated since the metadata wasn't updated
    stats = dump_tree(tmp_path, [note_1], recurse=False, prune=False)
    assert stats.note_count == 1
    assert stats.update_count == 0
    assert stats.prune_count == 0
    assert content_file.read_text() == updated_content

    # scan content to update metadata
    scan_content(tmp_path)

    # dump again, content should be updated
    stats = dump_tree(tmp_path, [note_1], recurse=False, prune=False)
    assert stats.note_count == 1
    assert stats.update_count == 1
    assert stats.prune_count == 0
    assert content_file.read_text() == orig_content

    teardown_note_1(request, session)


def test_prune_all(note: Note, tmp_path: Path):
    """
    Prefix folders are pruned along with the last note in them, but not the destination.
    """
    dump_tree(tmp_path, [note])
    assert len(list(tmp_path.iterdir())) == 1

    stats = dump_tree(tmp_path, [])
    assert stats.prune_count == 1
    assert tmp_path.is_dir()
    assert list(tmp_path.iterdir()) == []


def test_load_tree(request: FixtureRequest, session: Session, note: Note):
    """
    Load note hierarchy from folder.
    """
    notes = load_tree(TREE_DUMP_PATH, session, parent_note=note)

    # find and check note 1
    note_1 = next(n for n in notes if n.note_id == NOTE_1_ID)
    check_note_1(note_1, State.CREATE)

    assert len(note.children)
    assert note.children[0] is note_1

    teardown_note_1(request, session)


def test_dump_note_unexpected(note: Note, tmp_path: Path):
    """
    Don't dump to a folder with unrelated files.
    """
    (tmp_path / "other.txt").write_text("")
    with raises(Exception, match="Unexpected files in export destination"):
        dump_note(tmp_path, note)
    assert [p.name for p in tmp_path.iterdir()] == ["other.txt"]


def test_dump_note_dry_run(note: Note, tmp_path: Path, caplog: LogCaptureFixture):
    """
    Dry run logs each change without making it.
    """
    obsolete = tmp_path / "content.bin"
    obsolete.write_bytes(b"")

    with caplog.at_level(logging.INFO, logger="trilium_alchemy"):
        assert dump_note(tmp_path, note, dry_run=True)

    assert "Would write metadata" in caplog.text
    assert "Would write content" in caplog.text
    assert f"Would delete obsolete content file for {note.repr(brief=True)}" in (
        caplog.text
    )
    assert list(tmp_path.iterdir()) == [obsolete]


def test_binary(session: Session, note: Note, tmp_path: Path):
    """
    Dump and load a note with binary content, including repeated attribute names.
    """
    content = bytes(range(256))
    child = Note(
        title="Binary",
        note_type="file",
        mime="application/octet-stream",
        content=content,
        parents=note,
        session=session,
    )
    child.labels.append_value("label1", "value1")
    child.labels.append_value("label1", "value2")
    session.flush()
    labels = list(child.labels.owned)

    dump_note(tmp_path, child)
    assert (tmp_path / "content.bin").read_bytes() == content

    child.content = b"changed"
    child.labels.owned[1].value = "changed"
    session.flush()

    # existing labels are updated, in order
    assert load_note(tmp_path, session) is child
    assert child.content == content
    assert list(child.labels.owned) == labels
    assert child.labels.get_values("label1") == ["value1", "value2"]


def test_dump_check_content_hash(note: Note, tmp_path: Path):
    """
    Check content hash when there's no existing content.
    """
    stats = dump_tree(tmp_path, [note], check_content_hash=True)
    assert stats.update_count == 1
    assert (tmp_path / _map_note_dir(note) / "content.txt").is_file()


def test_load_tree_errors(
    request: FixtureRequest, session: Session, note: Note, tmp_path: Path
):
    with raises(ValidationError, match="does not contain any notes"):
        load_tree(tmp_path, session)

    # notes without a parent
    with raises(ValidationError, match="as it has no parents"):
        load_tree(TREE_DUMP_PATH, session)
    session._cache.dirty_set.clear()

    # placing a note under itself
    dump_tree(tmp_path, [note])
    with raises(ValidationError, match="would create a cycle"):
        load_tree(tmp_path, session, parent_note=note)


def test_find_note_dirs(tmp_path: Path, caplog: LogCaptureFixture):
    """
    Warn about unexpected contents of a dump and ignore them.
    """
    shutil.copytree(TREE_DUMP_PATH, tmp_path, dirs_exist_ok=True)
    note_dirs = set(_find_note_dirs(tmp_path))
    assert len(note_dirs) == 2
    assert not caplog.records

    # not the length of a prefix
    bad_prefix = tmp_path / "abc"

    # valid prefixes, but not valid note folders
    bad_suffix = tmp_path / "ab" / "cd" / "ef"
    no_meta = tmp_path / "ab" / "cd" / ("0" * 28)
    no_content = tmp_path / "ab" / "cd" / ("1" * 28)

    for path in (bad_prefix, bad_suffix, no_meta, no_content):
        path.mkdir(parents=True)
    (no_content / META_FILENAME).write_text("")

    assert set(_find_note_dirs(tmp_path)) == note_dirs

    messages = {record.getMessage() for record in caplog.records}
    assert messages == {
        f"Unexpected folder: '{bad_prefix}'",
        f"Unexpected folder: '{bad_suffix}'",
        f"Note folder '{no_meta}' does not contain metadata file",
        f"Note folder '{no_content}' contains ambiguous or missing content file: set()",
    }
