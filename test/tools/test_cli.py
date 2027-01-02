import datetime
import logging
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from pytest import FixtureRequest, skip
from typer.testing import CliRunner

from trilium_alchemy import *
from trilium_alchemy.tools.cli.main import app, run
from trilium_alchemy.tools.config import Config, InstanceConfig
from trilium_alchemy.tools.fs.tree import _map_note_dir

from ..conftest import (
    BACKUP_PATH,
    DB_PATH,
    HOST,
    TOKEN,
    compare_folders,
    create_label,
)
from ..server import wait_initialized
from .fs_utils import NOTE_1_ID, TREE_DUMP_PATH, create_note_1, teardown_note_1

DIVIDER = "=" * 40


class LogHandler(logging.Handler):
    """
    Handler to create a list of logs for testcases to access for verification.
    """

    test_logs: list[str]

    def __init__(self):
        super().__init__()
        self.test_logs = []

    def emit(self, record: logging.LogRecord):
        self.test_logs.append(record.getMessage())


# create and register handler
log_handler = LogHandler()
logging.getLogger("trilium_alchemy").addHandler(log_handler)

runner = CliRunner()


def test_check():
    # use subprocess to verify "trilium-alchemy" is available as a command
    subprocess.check_call(["trilium-alchemy", "check"])


def test_config(request: FixtureRequest, session: Session, tmp_path: Path):
    config_path = tmp_path / "test-config.yaml"
    root_data_dir = tmp_path / "root-data-dir"

    root_data_dir.mkdir()

    test_instance_data_dir = root_data_dir / "test-instance"
    test_instance_data_dir.mkdir()

    # explicitly set this one
    bad_instance_data_dir = root_data_dir / "test-instance-data"
    bad_instance_data_dir.mkdir()

    # generate a config file dynamically with connection info
    config = Config(
        root_data_dir=root_data_dir,
        instances={
            "test-instance": InstanceConfig(host=session.host, token=session._token),
            "bad-instance": InstanceConfig(
                host=session.host,
                token="bad_token",
                data_dir=bad_instance_data_dir,
            ),
        },
    )
    config.dump_yaml(config_path)

    # test connection using config file
    _run(
        request,
        [
            "--instance",
            "test-instance",
            "--config-file",
            config_path,
            "check",
        ],
    )

    # do a dummy database restore to verify data dirs
    dummy_db = tmp_path / "dummy-document.db"
    dummy_db.write_bytes(b"")

    _run(
        request,
        [
            "--instance",
            "test-instance",
            "--config-file",
            config_path,
            "db",
            "restore",
            "-y",
            dummy_db,
        ],
    )
    assert (test_instance_data_dir / "document.db").is_file()

    _run(
        request,
        [
            "--instance",
            "bad-instance",
            "--config-file",
            config_path,
            "db",
            "restore",
            "-y",
            dummy_db,
        ],
    )
    assert (bad_instance_data_dir / "document.db").is_file()

    # missing instance in config file
    _run(
        request,
        [
            "--instance",
            "nonexistent-instance",
            "--config-file",
            config_path,
            "check",
        ],
        2,
    )

    # bad instance in config file (bad token)
    _run(
        request,
        [
            "--instance",
            "bad-instance",
            "--config-file",
            config_path,
            "check",
        ],
        1,
    )

    # nonexistent config file
    _run(
        request,
        [
            "--instance",
            "nonexistent",
            "--config-file",
            "nonexistent.yaml",
            "check",
        ],
        2,
    )

    # invalid config file
    invalid_config_path = tmp_path / "test-invalid-config.yaml"
    invalid_config_path.write_text("")
    _run(
        request,
        [
            "--instance",
            "nonexistent",
            "--config-file",
            invalid_config_path,
            "check",
        ],
        2,
    )


def test_config_invalid(tmp_path: Path):
    with pytest.raises(ValueError, match="either token or password must be provided"):
        InstanceConfig(host=HOST)

    with pytest.raises(ValueError, match="folder does not exist"):
        InstanceConfig(host=HOST, token="token", data_dir=tmp_path / "nonexistent")

    # type errors are reported by pydantic
    with pytest.raises(ValueError, match="not a valid path"):
        InstanceConfig(host=HOST, token="token", data_dir=123)  # type: ignore


def test_missing_options():
    """
    Connection info must come from options or the environment.
    """
    env: dict[str, str | None] = {
        name: None for name in os.environ if name.startswith("TRILIUM_ALCHEMY_")
    }

    result = runner.invoke(app, ["check"], env=env)
    assert result.exit_code == 2
    assert "either --host/--instance must be passed" in _normalize_output(result.output)

    result = runner.invoke(app, ["--host", HOST, "check"], env=env)
    assert result.exit_code == 2
    assert "either --token/--password must be passed" in _normalize_output(
        result.output
    )


def test_run(monkeypatch: pytest.MonkeyPatch):
    """
    Entry point of the installed command.
    """
    monkeypatch.setattr(sys, "argv", ["trilium-alchemy", "check"])

    with pytest.raises(SystemExit) as exc_info:
        run()

    assert exc_info.value.code == 0
    assert log_handler.test_logs[-1].startswith(f"Connected to Trilium host '{HOST}'")


def test_db_errors(
    request: FixtureRequest,
    session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    config_path = tmp_path / "test-config.yaml"
    config = Config(
        instances={"test": InstanceConfig(host=session.host, token=session._token)}
    )
    config.dump_yaml(config_path)
    src = tmp_path / "src.db"
    src.write_bytes(b"backup")
    data_dir = tmp_path / "data"
    (data_dir / "backup").mkdir(parents=True)

    # don't access the database of the instance used for testing
    monkeypatch.delenv("TRILIUM_ALCHEMY_DATA_DIR")

    # data dir passed as option rather than in config file
    from_config: list[str | Path] = ["--instance", "test", "--config-file", config_path]
    _run(request, [*from_config, "db", "--data-dir", data_dir, "backup"], 2)

    # data dir required, but not passed
    _run(request, ["db", "backup", "--verify"], 2)
    _run(request, ["db", "restore", src], 2)

    db: list[str | Path] = ["db", "--data-dir", data_dir]
    dest = data_dir / "document.db"

    # confirm before restoring
    for response, restored in (("n", False), ("y", True)):
        result = runner.invoke(
            app, [str(arg) for arg in (*db, "restore", src)], input=response
        )
        assert result.exit_code == 0
        assert dest.exists() is restored
    assert dest.read_bytes() == b"backup"

    # backup isn't found in this data dir
    _run(request, [*db, "backup", "--name", "test-errors", "--verify"], 1)

    # invalid name is rejected by Trilium
    def fail(self: Session, name: str):
        raise ValueError(f"invalid name: {name}")

    with monkeypatch.context() as m:
        m.setattr(Session, "backup", fail)
        _run(request, [*db, "backup"], 1)


@pytest.mark.parametrize("age", [60, 24 * 60 * 60 + 1])
def test_db_stale_backup(
    request: FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    age: int,
):
    """
    Verification fails if there's only a backup written previously.
    """
    monkeypatch.delenv("TRILIUM_ALCHEMY_DATA_DIR")
    backup_path = tmp_path / "backup" / "backup-now.db"
    backup_path.parent.mkdir()
    backup_path.write_bytes(b"")
    mod_time = time.time() - age
    os.utime(backup_path, (mod_time, mod_time))

    _run(request, ["db", "--data-dir", tmp_path, "backup", "--verify"], 1)


@pytest.mark.slow
def test_db(
    request: FixtureRequest,
    session: Session,
    tmp_path: Path,
    skip_teardown: bool,
):
    if skip_teardown:
        skip("Expects an empty tree")

    # create a test note
    assert len(session.root.children) == 0
    session.root += Note("test note", session=session)
    session.flush()

    # backup with specific name and verify
    now = (
        str(datetime.datetime.now())
        .replace(" ", "_")
        .replace(":", "-")
        .replace(".", "-")
    )
    now_path = BACKUP_PATH / f"backup-{now}.db"
    assert not now_path.is_file()

    _run(request, ["db", "backup", "--name", now, "--verify"])
    assert now_path.is_file()
    now_path.unlink()

    # backup with auto-name
    _run(request, ["db", "backup", "--auto-name"])

    # get generated name from logs
    auto_name_log = log_handler.test_logs[-1]
    match = re.search(r"Wrote backup: '(.*)'", auto_name_log)
    assert match
    assert len(match.groups()) == 1

    backup_name = str(match.group(1))
    backup_path = BACKUP_PATH / backup_name

    print(f"Got --auto-name backup path: {backup_path}")
    assert backup_path.is_file()

    # backup to folder w/file having unique name
    _run(request, ["db", "backup", "--dest", tmp_path])

    # destination implies verification
    assert any("seconds ago" in log for log in log_handler.test_logs[-2:])

    # backup to specific file
    backup_path = tmp_path / "test.db"
    _run(request, ["db", "backup", "--dest", backup_path])

    # attempt to backup to same file
    _run(request, ["db", "backup", "--dest", backup_path], 2)

    # backup to same file, overwriting it
    _run(request, ["db", "backup", "--dest", backup_path, "--overwrite"])

    # attempt to backup to nonexistent folder
    _run(
        request,
        [
            "db",
            "backup",
            "--dest",
            tmp_path / "nonexistent_dir" / "nonexistent.db",
        ],
        2,
    )

    # add another note to root
    session.root += Note("test note 2", session=session)
    session.flush()

    def restore():
        assert DB_PATH.is_file()
        DB_PATH.unlink()
        assert not DB_PATH.exists()

        # test dry run
        _run(request, ["db", "restore", "--dry-run", backup_path])
        assert not DB_PATH.exists()

        # actually restore
        _run(request, ["db", "restore", "-y", backup_path])
        assert DB_PATH.is_file()

    _restart_trilium(restore)

    # ensure trilium started up again and database is restored with only 1 note
    session2 = Session(host=HOST, token=TOKEN, default=False)
    assert len(session2.root.children) == 1
    assert session2.root.children[0].title == "test note"

    # attempt to restore a nonexistent file
    _run(request, ["db", "restore", tmp_path / "nonexistent.db"], 2)

    # cleanup
    session2.root.children[0].delete()
    session2.flush()


def test_tree_export_import(
    request: FixtureRequest,
    session: Session,
    tmp_path: Path,
    skip_teardown: bool,
):
    if skip_teardown:
        skip("Expects an empty tree")

    # create a test note
    assert len(session.root.children) == 0
    note = Note("test note", session=session)
    note.labels.set_value("testLabel", "testValue")
    note ^= session.root
    note += Note("test note 2", session=session)

    session.flush()
    assert len(session.root.children) == 1

    # export root
    root_path = tmp_path / "root.zip"
    _run(request, ["tree", "export", root_path])
    assert root_path.is_file()

    # export by label
    label_path = tmp_path / "label.zip"
    _run(request, ["tree", "--search", "#testLabel", "export", label_path])
    assert label_path.is_file()

    # attempt to export to same file
    _run(request, ["tree", "export", root_path], 2)

    # export to same file, overwriting it
    _run(request, ["tree", "export", "--overwrite", root_path])

    # delete note
    note.delete()
    session.flush()
    assert len(session.root.children) == 0

    # import root
    _run(request, ["tree", "import", root_path])

    session.root.refresh()
    assert len(session.root.children) == 1
    note = session.root.children[0]

    assert note.title == "test note"
    assert note.labels.get_value("testLabel") == "testValue"
    assert len(note.children) == 1
    assert note.children[0].title == "test note 2"
    note.children[0].delete()
    session.flush()
    assert len(note.children) == 0

    # import by label
    _run(request, ["tree", "--search", "#testLabel", "import", label_path])

    note.refresh()
    assert len(note.children) == 1
    assert len(note.children[0].children)
    assert note.children[0].title == "test note"
    assert note.children[0].children[0].title == "test note 2"

    # attempt to import by label with multiple labels
    _run(request, ["tree", "--search", "#testLabel", "import", label_path], 2)

    # attempt to import a nonexistent file
    _run(request, ["tree", "import", tmp_path / "nonexistent.zip"], 2)

    # cleanup
    note.delete()
    session.flush()
    assert len(session.root.children) == 0


def test_tree_push(
    request: FixtureRequest, session: Session, note: Note, tmp_path: Path
):
    assert note.note_id
    sys.path.append(f"{os.getcwd()}/examples/event-tracker")

    # push declarative tree
    _run(
        request,
        [
            "tree",
            "--note-id",
            note.note_id,
            "push",
            "-y",
            "event_tracker.root.Root",
        ],
    )

    # FQCN from config file
    config_path = tmp_path / "test-config.yaml"
    config = Config(
        instances={
            "test-instance": InstanceConfig(
                host=session.host,
                token=session._token,
                root_note_fqcn="event_tracker.root.Root",
            ),
        },
    )
    config.dump_yaml(config_path)

    _run(
        request,
        [
            "--instance",
            "test-instance",
            "--config-file",
            config_path,
            "tree",
            "--note-id",
            note.note_id,
            "push",
            "-y",
        ],
        1,
    )

    # missing FQCN
    _run(request, ["tree", "--note-id", note.note_id, "push", "-y"], 2)

    # invalid FQCNs
    _run(
        request,
        ["tree", "--note-id", note.note_id, "push", "-y", "invalid_pkg"],
        1,
    )
    _run(
        request,
        [
            "tree",
            "--note-id",
            note.note_id,
            "push",
            "-y",
            "invalid_pkg.invalid_mod",
        ],
        1,
    )

    # importable, but not declarative note
    _run(
        request,
        [
            "tree",
            "--note-id",
            note.note_id,
            "push",
            "-y",
            "trilium_alchemy.core.session.Session",
        ],
        1,
    )


def test_export_invalid_dest(request: FixtureRequest, tmp_path: Path):
    _run(request, ["tree", "export", tmp_path / "nonexistent" / "root.zip"], 2)


def test_commit_prompt(request: FixtureRequest, session: Session, note: Note):
    """
    Changes aren't committed for a dry run or if declined.
    """
    create_label(session.api, note, "label1", "", 1)
    create_label(session.api, note, "label2", "", 2)
    assert note.note_id
    cmd = ["tree", "--note-id", note.note_id, "cleanup-positions"]

    def get_positions() -> list[int]:
        note.refresh()
        return [label.position for label in note.labels.owned]

    _run(request, [*cmd, "--dry-run"])
    assert get_positions() == [1, 2]

    for response, positions in (("n", [1, 2]), ("y", [10, 20])):
        result = runner.invoke(app, cmd, input=response)
        assert result.exit_code == 0
        assert "Proceed with committing changes?" in result.output
        assert get_positions() == positions


def test_tree_cleanup_positions(request: FixtureRequest, session: Session, note: Note):
    # create child note to verify recursion
    child = Note("Test child", session=session)
    child ^= note
    session.flush()

    create_label(session.api, note, "label1", "value1", 1)
    create_label(session.api, note, "label2", "value2", 3)
    create_label(session.api, note, "label3", "value3", 10)

    create_label(session.api, child, "child_label1", "value1", 1)
    create_label(session.api, child, "child_label2", "value2", 2)
    create_label(session.api, child, "child_label3", "value3", 3)

    note.refresh()
    child.refresh()
    assert session.dirty_count == 0

    label1, label2, label3 = note.labels.owned
    child_label1, child_label2, child_label3 = child.labels.owned

    assert label1.position == 1
    assert label2.position == 3
    assert label3.position == 10
    assert child_label1.position == 1
    assert child_label2.position == 2
    assert child_label3.position == 3

    # run command to cleanup positions
    _run(request, ["tree", "--search", "#label1", "cleanup-positions", "-y"])

    # refresh notes and check
    note.refresh()
    child.refresh()
    assert session.dirty_count == 0

    assert label1.position == 10
    assert label2.position == 20
    assert label3.position == 30
    assert child_label1.position == 10
    assert child_label2.position == 20
    assert child_label3.position == 30


def test_tree_show(request: FixtureRequest, session: Session, note: Note):
    parent1 = Note("Parent 1", session=session)
    parent2 = Note("Parent 2", session=session)
    target = Note("Target [bold] :smile:", session=session)
    target["showTarget"] = ""
    child1 = Note("Child 1", session=session)
    child2 = Note("Child 2", session=session)
    grandchild = Note("Grandchild", session=session)

    # place target under multiple parents
    note += [parent1, parent2]
    parent1 += target
    parent2 += target
    target += [child1, child2]
    child1 += grandchild
    session.flush()
    assert target.note_id

    expected = f"""\
root (root)
└── {note.title} ({note.note_id})
    ├── Parent 1 ({parent1.note_id})
    │   └── * {target.title} ({target.note_id})
    │       ├── Child 1 ({child1.note_id})
    │       └── Child 2 ({child2.note_id})
    └── Parent 2 ({parent2.note_id})
        └── * {target.title} ({target.note_id})
            ├── Child 1 ({child1.note_id})
            └── Child 2 ({child2.note_id})
"""

    # show by note id and by search
    assert _run(request, ["tree", "--note-id", target.note_id, "show"]) == expected
    assert _run(request, ["tree", "--search", "#showTarget", "show"]) == expected

    # show root by default
    assert _run(request, ["tree", "show"]) == (
        f"* root (root)\n└── {note.title} ({note.note_id})\n"
    )

    # nonexistent note
    _run(request, ["tree", "--note-id", "nonexistent_id", "show"], 2)
    _run(request, ["tree", "--search", "#nonexistent_label", "show"], 2)


def test_fs(request: FixtureRequest, session: Session, note: Note, tmp_path: Path):
    # add a label to parent note so we can search for it later
    note["note1_parent"] = ""

    note_1 = create_note_1(session, note)
    session.flush()

    # dump with dry run
    _run(request, ["fs", "dump", "--note-id", NOTE_1_ID, "--dry-run", tmp_path])
    assert next(tmp_path.iterdir(), None) is None

    # dump and compare
    _run(request, ["fs", "dump", "--note-id", NOTE_1_ID, tmp_path])
    compare_folders(tmp_path, TREE_DUMP_PATH)

    # load and ensure no changes were made
    _run(request, ["fs", "load", tmp_path])
    assert log_handler.test_logs[-1] == "No changes to commit"

    # delete and then load
    note_1.delete()
    session.flush()

    # ensure load with no parents fails
    _run(request, ["fs", "load", "-y", tmp_path], 1)

    # load with parent
    _run(
        request,
        ["fs", "load", "--parent-search", "#note1_parent", "-y", tmp_path],
    )

    # load again and ensure no changes were made
    _run(request, ["fs", "load", tmp_path])
    assert log_handler.test_logs[-1] == "No changes to commit"

    note_1_path = _map_note_dir(note_1)
    content_file = tmp_path / note_1_path / "content.txt"

    orig_content = content_file.read_text()
    updated_content = "Updated content"

    # manually modify content for note 1
    content_file.write_text(updated_content)

    # scan content to update metadata, dry run first
    _run(request, ["fs", "scan", "--dry-run", tmp_path])
    assert content_file.read_text() == updated_content

    _run(request, ["fs", "scan", tmp_path])

    # dump again, content should be updated
    _run(request, ["fs", "dump", "--note-id", NOTE_1_ID, tmp_path])
    assert content_file.read_text() == orig_content
    compare_folders(tmp_path, TREE_DUMP_PATH)

    teardown_note_1(request, session)


def test_note_sync_template(request: FixtureRequest, session: Session, note: Note):
    def modify_template(template: Note):
        """
        Add a child note to this template.
        """
        template += Note(
            f"{template.title} - Child {len(template.children) + 1}",
            session=session,
        )
        session.flush()

    def check_instance(instance: Note, template: Note, same: bool = True):
        """
        Ensure instance is in sync with template.
        """
        # pick up changes from CLI
        instance.refresh()

        if same:
            assert len(instance.children) == len(template.children)
            for instance_child, template_child in zip(
                iter(instance.children), iter(template.children), strict=False
            ):
                assert instance_child.title == template_child.title
        else:
            assert len(instance.children) != len(template.children)

    # create templates
    template1 = Note("Test template", session=session)
    assert template1.note_id is None
    template1["template"] = ""
    template1["template1"] = ""

    template2 = Note("Test workspace template", session=session)
    assert template2.note_id is None
    template2["workspaceTemplate"] = ""
    template2["template2"] = ""

    template3 = Note("Test template 3", session=session)
    assert template3.note_id is None
    template3["template"] = ""

    note += [template1, template2, template3]
    session.flush()

    # test no notes matching any template
    _run(request, ["note", "sync-template", "-y"])

    # create template instances
    inst1 = Note("Instance 1", template=template1, session=session)
    inst1["inst1"] = ""

    inst2 = Note("Instance 2", template=template2, session=session)
    inst2["inst2"] = ""

    note += [inst1, inst2]
    session.flush()

    def modify_templates():
        modify_template(template1)
        modify_template(template2)

    def check_instances(same_inst1: bool = True, same_inst2: bool = True):
        check_instance(inst1, template1, same=same_inst1)
        check_instance(inst2, template2, same=same_inst2)

    # sync notes matching any template
    modify_templates()
    _run(request, ["note", "sync-template", "-y"])
    check_instances()

    # sync template1 by template search
    modify_templates()
    _run(
        request,
        [
            "note",
            "sync-template",
            "--template-search",
            "#template #template1",
            "-y",
        ],
    )
    check_instances(True, False)

    # sync inst2 by note search
    modify_templates()
    _run(request, ["note", "--search", "#inst2", "sync-template", "-y"])
    check_instances(False, True)

    # sync both instances again
    _run(request, ["note", "sync-template", "-y"])
    check_instances()

    # attempt to sync inst1 with template2
    assert inst1.note_id
    assert template2.note_id
    _run(
        request,
        [
            "note",
            "--note-id",
            inst1.note_id,
            "sync-template",
            "--template-note-id",
            template2.note_id,
            "-y",
        ],
    )

    # sync note which does not have any template
    assert note.note_id
    _run(
        request,
        ["note", "--note-id", note.note_id, "sync-template", "-y"],
    )

    # sync template without any instances
    assert template3.note_id
    _run(
        request,
        [
            "note",
            "sync-template",
            "--template-note-id",
            template3.note_id,
            "-y",
        ],
    )

    # sync invalid template
    _run(
        request,
        ["note", "sync-template", "--template-note-id", inst1.note_id, "-y"],
        1,
    )

    # sync nonexistent template
    _run(
        request,
        ["note", "sync-template", "--template-note-id", "nonexistent_id", "-y"],
        2,
    )
    _run(
        request,
        [
            "note",
            "sync-template",
            "--template-search",
            "#nonexistent_label",
            "-y",
        ],
        2,
    )

    # sync nonexistent note
    _run(
        request,
        ["note", "--note-id", "nonexistent_id", "sync-template", "-y"],
        2,
    )
    _run(
        request,
        ["note", "--search", "#nonexistent_label", "sync-template", "-y"],
        2,
    )


def test_note_show(request: FixtureRequest, session: Session, note: Note):
    note["showLabel"] = ""
    note.labels.append_value("showInheritable", "value", inheritable=True)
    child = Note("Show child", session=session)
    child.relations.append_target("showRelation", note)
    note += child
    session.flush()
    assert note.note_id
    assert child.note_id

    # show by note id and by search
    _run(request, ["note", "--note-id", note.note_id, "show"])
    _run(request, ["note", "--search", "#showLabel", "show"])

    # show note with owned relation and inherited label
    _run(request, ["note", "--note-id", child.note_id, "show"])

    # no note selected
    _run(request, ["note", "show"], 2)

    # nonexistent note
    _run(request, ["note", "--note-id", "nonexistent_id", "show"], 2)
    _run(request, ["note", "--search", "#nonexistent_label", "show"], 2)


def _restart_trilium(callable: Callable[[], None]):
    """
    Restart Trilium using docker, invoking the provided callback while shutdown.
    """
    # shutdown trilium
    subprocess.check_call(["docker", "compose", "down"])

    # invoke callable
    callable()

    # start trilium
    subprocess.check_call(["docker", "compose", "up", "-d"])

    # wait for trilium to startup
    wait_initialized(HOST)


def _run(
    request: FixtureRequest,
    cmd: list[str | Path],
    exit_code: int = 0,
) -> str:
    """
    Run command and verify exit code, returning its stdout.
    """
    cmd_norm = _normalize_cmd(cmd)
    print_stdout = bool(request.config.getoption("--cli-stdout"))

    if print_stdout:
        print(DIVIDER)
        print(f"$ trilium-alchemy {_get_shell_cmd(cmd_norm)}")

    # invoke command
    result = runner.invoke(app, args=cmd_norm, catch_exceptions=False)

    if print_stdout:
        print(result.stdout.strip())
        print(DIVIDER)

    assert result.exit_code == exit_code
    return result.stdout


def _normalize_output(output: str) -> str:
    """
    Undo formatting of error messages, which are wrapped in a box and may have colors.
    """
    text = re.sub(r"\x1b\[[0-9;]*m", "", output)
    return " ".join(re.sub(r"[│╭╮╰╯─]", " ", text).split())


def _normalize_cmd(cmd: list[str | Path]) -> list[str]:
    return [str(c) for c in cmd]


def _get_shell_cmd(cmd: list[str]) -> str:
    """
    Get command in the form it could be run in a shell, including required quotes.
    """
    return " ".join(f'"{c}"' if " " in c else c for c in cmd)
