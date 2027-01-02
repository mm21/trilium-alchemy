"""
Test note fields and their validation.
"""

from pathlib import Path

from pytest import LogCaptureFixture, raises

from trilium_alchemy import *
from trilium_alchemy.core.flush import count_entities
from trilium_alchemy.core.note.note import id_hash_legacy


def test_mime_fixed(session: Session):
    """
    MIME type is set automatically for note types for which it's fixed.
    """
    note = Note(title="Diagram", note_type="mermaid", session=session)
    assert note.mime == "text/plain"

    with raises(AssertionError, match="Got invalid mime"):
        Note(note_type="mermaid", mime="text/html", session=session)


def test_unknown_type(session: Session, caplog: LogCaptureFixture):
    note = Note(note_type="futureType", session=session)
    assert note.note_type == "futureType"
    assert "Unknown note_type: futureType" in caplog.text


def test_server_fields(note: Note):
    assert note.is_protected is False


def test_template_with_attributes(session: Session):
    """
    Template is added to attributes passed by user.
    """
    template = Note(title="Template", session=session)
    note = Note(
        attributes=[Label("label1", session=session)],
        template=template,
        session=session,
    )
    assert [a.name for a in note.attributes.owned] == ["label1", "template"]
    assert note.relations.get_target("template") is template


def test_content_type(session: Session):
    """
    Content must match the type expected for the note.
    """
    text = Note(session=session)
    binary = Note(note_type="file", mime="application/octet-stream", session=session)
    assert text.content == ""

    with raises(ValueError, match="Got binary content for string note"):
        text.content = b"binary"
    with raises(ValueError, match="Got string content for binary note"):
        binary.content = "text"

    binary.content = b"binary"
    with raises(ValueError, match="Invalid content type"):
        _ = text.content_bin
    with raises(ValueError, match="Invalid content type"):
        _ = binary.content_str

    # content is set by its own setter
    with raises(NotImplementedError):
        text._content._setattr("text")


def test_new_binary(session: Session, note: Note):
    """
    New binary note has empty binary content, even though its type is set after
    creation.
    """
    child = Note(title="Child", parents=note, session=session)
    child.note_type = "file"
    child.mime = "application/octet-stream"
    assert child.content == b""
    assert child.content_bin == b""

    session.flush()
    child.invalidate()
    assert child.content_bin == b""


def test_export_exists(note: Note, tmp_path: Path):
    dest = tmp_path / "export.zip"
    dest.write_text("existing")

    with raises(ValueError, match="exists and overwrite=False"):
        note.export_zip(dest)
    assert dest.read_text() == "existing"


def test_delete_dirty(session: Session, note: Note):
    """
    Delete a note with changes to its attributes and children.
    """
    child = Note(title="Child", session=session)
    note += [Label("label1", "value1", session=session), child]
    session.flush()
    note_id = child.note_id
    assert note_id

    child += [
        Label("label2", session=session),
        Note(title="Grandchild", session=session),
    ]
    child.delete()
    session.flush()

    assert session.dirty_count == 0
    assert not Note._exists(session, note_id)


def test_id_hash_legacy():
    # first 128 bits of SHA-256 encoded as base64, e.g.:
    # printf seed | openssl dgst -sha256 -binary | head -c 16 | base64
    assert id_hash_legacy("trilium") == "VuweNMDce1II63NiB1JSsA"
    # with "+" and "/" replaced
    assert id_hash_legacy("seed4") == "EaXICiy3WUUVE9gPeUTxbQ"


def test_count_invalid():
    with raises(TypeError, match="Unexpected entity type"):
        count_entities([object()])  # type: ignore
