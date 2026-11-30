"""
Operations on one or more notes, not necessarily within the same subtree.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from rich.markup import escape
from typer import BadParameter, Context, Exit, Option

from ...core import Label, Note, Relation, Session
from ...core.attribute.attribute import BaseAttribute
from ..utils import commit_changes
from ._utils import (
    MainTyper,
    get_notes,
    get_root_context,
    lookup_param_hint,
)

if TYPE_CHECKING:
    from .main import RootContext

app = MainTyper(
    "note",
    help="Operations on one or more notes, not necessarily in the same subtree",
)

_logger = logging.getLogger(__name__)


@app.callback()
def main(
    ctx: Context,
    note_id: str | None = Option(
        None,
        help="Note id on which to perform operation",
    ),
    search: str | None = Option(
        None,
        help="Search string to identify note(s) on which to perform operation, e.g. '#myProjectRoot'",
    ),
):
    root_context = get_root_context(ctx)
    session = root_context.create_session()

    note_context = NoteContext(
        root_context=root_context,
        session=session,
        note_id=note_id,
        search=search,
    )

    # replace with new context
    ctx.obj = note_context


@app.command()
def sync_template(
    ctx: Context,
    template_note_id: str | None = Option(
        None,
        help="Template note id",
    ),
    template_search: str | None = Option(
        None,
        help="Search string to identify template note, e.g. '#template #task'",
    ),
    dry_run: bool = Option(
        False,
        "--dry-run",
        help="Only log pending changes",
    ),
    yes: bool = Option(
        False,
        "-y",
        "--yes",
        help="Don't ask for confirmation before committing changes",
    ),
):
    """
    Sync notes with specified template, or first ~template relation if no template
    provided; select all applicable notes if none passed.
    """
    note_context = _get_note_context(ctx)

    notes: list[Note] | None = None
    template: Note | None = None

    # select template if provided
    if template_note_id or template_search:
        templates = get_notes(
            ctx,
            note_context.session,
            note_id=template_note_id,
            search=template_search,
            note_id_hint=lookup_param_hint(ctx, "template_note_id"),
            search_hint=lookup_param_hint(ctx, "template_search"),
            exactly_one=True,
        )
        assert len(templates) == 1
        template = templates[0]

        if not (
            "template" in template.labels or "workspaceTemplate" in template.labels
        ):
            _logger.error(
                f"Template note does not have '#template' or '#workspaceTemplate' label: {template.repr(brief=True, rich=True)}",
                extra={"markup": True},
            )
            raise Exit(1)

    # select notes if provided
    if note_context.note_id or note_context.search:
        notes = _get_selected_notes(ctx)

    # dispatch operation now that inputs have been validated
    _sync_template(note_context.session, notes=notes, template=template)

    commit_changes(
        note_context.session,
        note_context.root_context.console,
        dry_run=dry_run,
        yes=yes,
    )


@app.command()
def show(ctx: Context):
    """
    Show info about the selected note(s): title, type, MIME, paths, blob id, and owned
    and inherited attributes.
    """
    note_context = _get_note_context(ctx)

    if not (note_context.note_id or note_context.search):
        parent_ctx = cast(Context, ctx.parent)
        raise BadParameter(
            "must provide note id or search string",
            ctx=parent_ctx,
            param_hint=" / ".join(
                lookup_param_hint(parent_ctx, name) for name in ("note_id", "search")
            ),
        )

    console = note_context.root_context.console
    for note in _get_selected_notes(ctx):
        console.print(_show_note(note))


@dataclass(kw_only=True)
class NoteContext:
    root_context: RootContext
    session: Session
    note_id: str | None
    search: str | None


def _get_note_context(ctx: Context) -> NoteContext:
    note_context = ctx.obj
    assert isinstance(note_context, NoteContext)
    return note_context


def _get_selected_notes(ctx: Context) -> list[Note]:
    """
    Get notes selected by note id or search string passed to the `note` command.
    """
    note_context = _get_note_context(ctx)
    assert note_context.note_id or note_context.search

    # typer's Context inherits from click's Context whose `parent` field is of
    # type click's Context, so cast required
    assert ctx.parent
    parent_ctx = cast(Context, ctx.parent)

    notes = get_notes(
        parent_ctx,
        note_context.session,
        note_id=note_context.note_id,
        search=note_context.search,
        note_id_hint=lookup_param_hint(parent_ctx, "note_id"),
        search_hint=lookup_param_hint(parent_ctx, "search"),
    )
    assert len(notes)

    return notes


def _show_note(note: Note) -> str:
    """
    Get a multi-line description of the note including its attributes, with rich markup.
    """
    indent = " " * 4
    lines: list[str] = [note.summary(rich=True)]

    owned = list(note.attributes.owned)
    inherited = list(note.attributes.inherited)

    lines.append(f"{indent}Owned attributes:{'' if owned else ' None'}")
    lines += [f"{indent * 2}{_format_attribute(attr)}" for attr in owned]

    lines.append(f"{indent}Inherited attributes:{'' if inherited else ' None'}")
    lines += [
        f"{indent * 2}{_format_attribute(attr)} (from {attr.note.repr(brief=True, rich=True)})"
        for attr in inherited
    ]

    return "\n".join(lines)


def _format_attribute(attr: BaseAttribute) -> str:
    """
    Format attribute using Trilium's attribute syntax, e.g. `#name=value` or
    `~name=<target>`, with rich markup.
    """
    if isinstance(attr, Label):
        value = f"={escape(attr.value)}" if attr.value else ""
        return f"[cyan]#{escape(attr.name)}[/cyan]{value}"

    assert isinstance(attr, Relation)
    target = attr.target.repr(brief=True, rich=True)
    return f"[magenta]~{escape(attr.name)}[/magenta]={target}"


def _sync_template(
    session: Session,
    *,
    notes: list[Note] | None = None,
    template: Note | None = None,
):
    """
    Invoke template sync operation after validating input.
    """
    notes_norm: list[Note]

    # if no notes passed, look them up from the template (if any)
    if notes is None:
        if template:
            assert template.note_id

            # find all notes with selected template
            notes_norm = session.search(f"~template.noteId={template.note_id}")
        else:
            # find all notes with any template
            notes_norm = session.search("~template")

        # ensure some notes were found
        if not len(notes_norm):
            template_desc = (
                f"~template={template.repr(brief=True, rich=True)}"
                if template
                else "any ~template"
            )
            _logger.warning(
                f"No notes found with {template_desc}", extra={"markup": True}
            )
    else:
        notes_norm = notes
        assert len(notes_norm)

    # now we have notes to sync, but possibly not a template
    for note in notes_norm:
        selected_template: Note

        # select template
        if template:
            # ensure this note has a ~template relation to this template
            if not template in note.relations.get_targets("template"):
                _logger.warning(
                    f"Note {note.repr(brief=True, rich=True)} does not have ~template={template.repr(brief=True, rich=True)}",
                    extra={"markup": True},
                )
                continue

            selected_template = template
        else:
            # select first ~template relation
            target = note.relations.get_target("template")
            if not target:
                _logger.warning(
                    f"Note {note.repr(brief=True, rich=True)} does not have a ~template",
                    extra={"markup": True},
                )
                continue
            selected_template = target

        # sync this note with this template
        note.sync_template(selected_template)
