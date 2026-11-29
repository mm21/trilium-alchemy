"""
Implementation of session functionality.
"""

from __future__ import annotations

import datetime
import json
import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from graphlib import TopologicalSorter
from logging import Logger
from typing import TYPE_CHECKING, Generator, Iterable, Literal, cast

import requests
from alchemizer import BaseSession
from alchemizer import SessionContainer as _SessionContainer
from alchemizer import State
from trilium_client.api.default_api import DefaultApi
from trilium_client.api_client import ApiClient
from trilium_client.configuration import Configuration
from trilium_client.exceptions import ApiException, NotFoundException
from trilium_client.models.app_info import AppInfo
from trilium_client.models.login201_response import Login201Response
from trilium_client.models.login_request import LoginRequest
from trilium_client.models.note import Note as EtapiNoteModel

from . import flush

if TYPE_CHECKING:
    from .attribute.attribute import BaseAttribute
    from .branch.branch import Branch
    from .entity.entity import BaseEntity
    from .note.attachments import Attachment
    from .note.note import Note

__all__ = ["Session"]


REQUEST_TIMEOUT = 10.0
"""
Timeout for initial request to get app info.
"""


class Session(BaseSession["BaseEntity"]):
    """
    Interface to Trilium and context in which to store changes to entities.

    Changes to entities are tracked as they're made by the user. The user must then
    invoke {obj}`Session.flush` to commit them.

    For details and example usage, see {ref}`sessions` in the user guide.
    """

    _tolerated_flush_errors = (NotFoundException, ApiException)

    _host: str
    """
    Host as configured by user.
    """

    _token: str
    """
    Token as passed by user, or returned by Trilium if a `password` was provided by
    user.
    """

    _api: DefaultApi | None
    """
    ETAPI client object.
    """

    _trilium_version: str
    """
    Trilium version as received from server.
    """

    _trilium_version_tuple: tuple[int, int, int]
    """
    Trilium version tuple.
    """

    _etapi_headers: dict[str, str]
    """
    Common ETAPI HTTP headers for manual requests.
    """

    _logout_pending: bool = False
    """
    Indicates if this session was created using a password rather than API token.

    In that case, the Session will automatically logout when exiting a context, and
    logout() will invoke the logout API.
    """

    _root: Note
    """
    Root note.
    """

    def __init__(
        self,
        host: str,
        token: str | None = None,
        *,
        password: str | None = None,
        default: bool = True,
        logger: Logger | None = None,
    ):
        """
        Either `token` or `password` is required; if both are provided, `token` takes
        precedence.

        :param host: Hostname of Trilium server
        :param token: ETAPI token
        :param password: Trilium password, if no token provided
        :param default: Register this as the default session; in this case, `session`
            may be omitted from entity constructors
        :param logger: Logger to use, or `None` to use default logger
        """
        from .note.note import Note

        # set early since used in repr
        self._host = host

        super().__init__(default=default, logger=logger or logging.getLogger())

        if token is None:
            # get token from password
            assert (
                password is not None
            ), "Either token or password is required to connect to Trilium"

            # get token from password
            token = Session.login(host, password)

            # set flag to enable logging out later
            self._logout_pending = True

        self._token = token
        self._etapi_headers = {"Authorization": self._token}

        # create ETAPI client config
        config = Configuration(host=self._base_path, api_key={"EtapiTokenAuth": token})

        # create api
        self._api = DefaultApi(ApiClient(config))

        # test connection to trilium server
        # TODO: hangs if DNS resolution fails; implement timeout manually
        try:
            app_info: AppInfo = self.api.get_app_info(_request_timeout=REQUEST_TIMEOUT)
        except Exception as e:
            err = (
                f"status={e.status}, reason={e.reason}"
                if isinstance(e, ApiException)
                else str(e)
            )
            self._logger.error(
                f"Failed to connect to Trilium host='{host}' using token='{self._token}': {err}"
            )
            raise
        else:
            self._logger.debug(
                f"Connected to Trilium host '{host}', version {app_info.app_version}"
            )
            assert isinstance(app_info.app_version, str)

            # remove non-numeric characters in case of "-beta" suffix, etc
            def parse_digit(val: str) -> int:
                return int("".join([c for c in val if c.isdigit()]))

            version_split = app_info.app_version.split(".")
            assert len(version_split) == 3

            self._trilium_version = app_info.app_version
            self._trilium_version_tuple = (
                parse_digit(version_split[0]),
                parse_digit(version_split[1]),
                parse_digit(version_split[2]),
            )

        # set root note
        self._root = Note(note_id="root", session=self)

    def __repr__(self) -> str:
        entity_counts = flush.count_entities(
            cast("Iterable[BaseEntity]", self._cache.entity_map.values())
        )
        dirty_counts = flush.count_entities(self.dirty_set)
        counts = ", ".join(
            f"{name}={count} ({dirty_counts[name]} dirty)"
            for name, count in entity_counts.items()
        )
        return (
            f"{type(self).__name__}(host={self._host!r}, {counts}, "
            f"default={self._is_default})"
        )

    @property
    def trilium_version(self) -> str:
        """
        Trilium version received from server upon session creation.
        """
        return self._trilium_version

    def flush(
        self,
        entities: Iterable[BaseEntity] | None = None,
    ):
        """
        Commits pending changes to Trilium via ETAPI.

        If `entities`{l=python} passed, only flushes those entities and their
        dependencies.

        If `entities = None`{l=python}, flushes all dirty entities.

        ```{note}
        You may equivalently invoke {obj}`Entity.flush` to flush a {obj}`BaseEntity`
        along with its dependencies.
        ```

        :param entities: Entities for which to commit changes, internally processed as a {obj}`set` and sorted according to dependencies
        """
        super().flush(entities)

    def search(
        self,
        query: str,
        order_by: str | None = None,
        order_direction: Literal["asc", "desc"] | None = None,
        limit: int | None = None,
        fast_search: bool = False,
        include_archived_notes: bool = False,
        ancestor_note: Note | None = None,
        ancestor_depth: int | None = None,
        debug: bool = False,
    ) -> list[Note]:
        """
        Perform note search using query string as described at:
        <https://docs.triliumnotes.org/user-guide/concepts/navigation/search>

        :param query: Query string
        :param order_by: Name of the property/label to order search results by
        :param order_direction: Ascending (`"asc"`) or descending (`"desc"`), ascending by default
        :param limit: Limit the number of results to receive
        :param fast_search: Enable fast search (doesn't search content)
        :param include_archived_notes: Include archived notes
        :param ancestor_note: Search only in subtree of provided note
        :param ancestor_depth: Define how deep in the tree should the notes be searched
        :param debug: Get debug information in the response (search query parsing)

        :returns: List of notes
        """
        from .note.note import Note

        ancestor_note_id = ancestor_note.note_id if ancestor_note is not None else None

        # take int in interface and convert to str
        ancestor_depth_ = str(ancestor_depth) if ancestor_depth is not None else None

        response = self.api.search_notes(
            query,
            order_by=order_by,
            order_direction=order_direction,
            limit=limit,
            fast_search=fast_search,
            include_archived_notes=include_archived_notes,
            ancestor_note_id=ancestor_note_id,
            ancestor_depth=ancestor_depth_,
            debug=debug,
        )

        # print debug info, if any
        if response.debug_info:
            self._logger.debug(f"Got search debug: {response.debug_info}")

        return [Note._from_model(model, session=self) for model in response.results]

    def backup(self, name: str):
        """
        Create backup with provided name, e.g. `now` will write `backup-now.db`.

        :param name: Name of backup to write
        """
        self.api.create_backup(name)

    def get_today_note(self) -> Note:
        """
        Returns today's day note.

        Gets created if doesn't exist.
        """
        return self.get_day_note(datetime.date.today())

    def get_day_note(self, date: datetime.date) -> Note:
        """
        Returns a day note for a given date.

        Gets created if doesn't exist.

        :param date: Date object, e.g. `datetime.date(2023, 7, 5)`{l=python}
        """
        return self._get_note_from_model(self.api.get_day_note(date))

    def get_week_note(self, week: str) -> Note:
        """
        Returns a week note for a given date.

        Gets created if doesn't exist.

        :param date: Week as ISO 8601 week identifier `YYYY-Www`, e.g. `2023-W10`
        """
        return self._get_note_from_model(self.api.get_week_note(week))

    def get_month_note(self, month: str) -> Note:
        """
        Returns a month note for a given date.

        Gets created if doesn't exist.

        :param month: Month in the form `yyyy-mm`, e.g. `2023-07`
        """
        return self._get_note_from_model(self.api.get_month_note(month))

    def get_year_note(self, year: str) -> Note:
        """
        Returns a year note for a given date.

        Gets created if doesn't exist.

        :param year: Year as string
        """
        return self._get_note_from_model(self.api.get_year_note(year))

    def get_inbox_note(self, date: datetime.date) -> Note:
        """
        Returns an "inbox" note into which note can be created.

        Date will be used depending on whether the inbox is a fixed note (identified
        with `#inbox` label) or a day note in a journal.

        :param date: Date object, e.g. `datetime.date(2023, 7, 5)`{l=python}
        """
        return self._get_note_from_model(self.api.get_inbox_note(date))

    def get_app_info(self) -> AppInfo:
        """
        Returns app info.

        See <https://github.com/mm21/trilium-client/blob/main/docs/AppInfo.md> for its
        definition.
        """
        app_info: AppInfo = self.api.get_app_info()
        return app_info

    def refresh_note_ordering(self, note: Note):
        """
        Refresh ordering of provided note's children for any connected clients.

        ```{note}
        This API is automatically invoked after any child branch positions are
        adjusted. It should rarely be required, but is provided for completeness.
        ```
        """
        from .note.note import Note

        assert isinstance(note, Note)
        assert note.note_id
        self.api.post_refresh_note_ordering(note.note_id)

    @classmethod
    def login(cls, host: str, password: str) -> str:
        """
        Login using a password and get an ETAPI token.

        ```{note}
        You can implicitly login by passing `password` when creating a
        {obj}`Session`. This API should rarely be required, but is provided for
        completeness.
        ```

        :param host: Hostname of Trilium server
        :param password: Trilium password
        :returns: ETAPI token
        """
        # avoid creating an api object, but use generated models

        request_model = LoginRequest(password=password)

        response: requests.models.Response = requests.post(
            f"{host}/etapi/auth/login",
            headers={"Content-Type": "application/json"},
            data=request_model.model_dump_json(),
        )

        assert (
            response.status_code == 201
        ), f"Login attempt returned status code {response.status_code}"

        response_model = Login201Response.model_validate(json.loads(response.text))

        assert isinstance(response_model.auth_token, str)
        token: str = cast(str, response_model.auth_token)

        return token

    def logout(self):
        """
        Deletes the currently active API token, if this `Session` was created with a
        `password` rather than `token`.

        ```{warning}
        Subsequent attempts to invoke ETAPI methods using this `Session`,
        such as those invoked by {meth}`flush <Session.flush>`, will fail.
        ```

        If this {obj}`Session` was instead created with a token, a warning will be
        generated and no action will be taken. For token-based sessions there's no
        corresponding login.
        """
        if self._logout_pending:
            if self.dirty_count:
                self._logger.warning(
                    f"Logging out with {self.dirty_count} dirty entities"
                )

            self.api.logout()
            self._logout_pending = False

            # cleanup as we can't use api object anymore
            # TODO: cleanup cache? but should be garbage collected
            # once there are no more refs to this Session
            self._api = None

    def deregister_default(self):
        """
        If this session was registered as default, deregister it.

        No-op otherwise.
        """
        super().deregister_default()

    @property
    def root(self) -> Note:
        """
        Helper to lookup root note.
        """
        return self._root

    @root.setter
    def root(self, note: Note):
        """
        Needed to enable operations like:

        session.root += my_note
        """
        assert note is self._root

    @property
    def dirty_count(self) -> int:
        """
        Number of dirty {obj}`BaseEntity` objects.
        """
        return super().dirty_count

    @property
    def dirty_set(self) -> set[BaseEntity]:
        """
        Copy of all dirty {obj}`BaseEntity` objects.
        """
        return super().dirty_set

    @property
    def dirty_map(
        self,
    ) -> dict[
        State,
        set[BaseEntity],
    ]:
        """
        Mapping of state to dirty {obj}`BaseEntity` objects in that state.

        Example usage:
        ```
        create_entities = my_session.dirty_map[State.CREATE]
        ```
        """
        return super().dirty_map

    def get_dirty_summary(self, *, rich: bool = False) -> str:
        """
        Get a summary of entities with pending changes, grouped by note and sorted by
        title.

        :param rich: Include [Rich](https://github.com/Textualize/rich) console markup \
        for colorized output
        """
        from .attribute.attribute import BaseAttribute
        from .branch.branch import Branch
        from .note.attachments import Attachment
        from .note.note import Note

        # mapping of note's id() to its state
        # - use id() since note_id may not be set
        note_states: dict[int, NoteState] = {}

        def add_note(note: Note):
            """
            Add a note to the notes dict.
            """
            if not id(note) in note_states:
                note_states[id(note)] = NoteState(note)

        def get_note_state(note: Note) -> NoteState:
            """
            Get the note state for this note, creating it if needed.
            """
            add_note(note)
            note_state = note_states.get(id(note))
            assert note_state
            return note_state

        # traverse all dirty entities
        # - use private note getters since public ones raise if not assigned
        for entity in self.dirty_set:
            if isinstance(entity, Note):
                add_note(entity)
            elif isinstance(entity, BaseAttribute):
                if not (note := entity._note):
                    self._logger.warning(f"Attribute has no note: {entity.summary()}")
                    continue

                get_note_state(note).attributes.append(entity)
            elif isinstance(entity, Attachment):
                if not (note := entity._note):
                    self._logger.warning(f"Attachment has no note: {entity.summary()}")
                    continue

                get_note_state(note).attachments.append(entity)
            else:
                assert isinstance(entity, Branch)

                if not (parent := entity._parent):
                    self._logger.warning(
                        f"Branch has no parent note: {entity.summary()}"
                    )
                    continue

                get_note_state(parent).child_branches.append(entity)

        note_summaries: list[str] = []

        # generate summaries of notes
        for note_state in sorted(note_states.values(), key=lambda n: n.note.title):
            note_summaries.append(note_state.summary(rich=rich))

        return "\n".join(note_summaries)

    @property
    def host(self) -> str:
        """
        Host as configured by user.
        """
        return self._host

    @property
    def api(self) -> DefaultApi:
        """
        ETAPI client object.

        Used internally and exposed for manual low-level operations. For its
        documentation, see: <https://github.com/mm21/trilium-client>
        """
        assert self._api is not None
        return self._api

    @property
    def _base_path(self) -> str:
        """
        Return API base path from config.

        This is the host appended with `/etapi`.
        """
        return f"{self.host}/etapi"

    def _close(self):
        # logout if the user provided a password
        if self._logout_pending:
            self.logout()

    @contextmanager
    def _flush_scope(
        self,
        entities: set[BaseEntity],
        sorter: TopologicalSorter[BaseEntity],
    ) -> Generator[None, None, None]:
        flush.add_branch_dependencies(entities, sorter)

        # get notes with changed child branch positions
        refresh_ordering_notes = flush.check_refresh_ordering(entities)

        # get notes with changed templates/parent branches
        refresh_notes = flush.check_refresh_notes(entities)

        # flush entities
        yield

        # refresh ordering for changed branch positions
        for note in refresh_ordering_notes:
            if note._model.exists:
                self.refresh_note_ordering(note)

        # refresh notes
        for note in refresh_notes:
            if note._model.exists:
                note.refresh()

    def _get_summary(self, entities: Iterable[BaseEntity] | None = None) -> str:
        return flush.get_summary(entities if entities is not None else self.dirty_set)

    def _get_note_from_model(self, model: EtapiNoteModel) -> Note:
        from .note.note import Note

        return Note._from_model(model, session=self)


class SessionContainer(_SessionContainer[Session]):
    """
    Indicates that an object is associated with a Session.
    """


@dataclass
class NoteState:
    """
    Encapsulates a note and its attributes/child branches with pending changes.
    """

    note: Note
    attributes: list[BaseAttribute] = field(default_factory=list)
    child_branches: list[Branch] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)

    def summary(self, *, rich: bool = False) -> str:
        """
        Get summary of this note's changes.
        """
        lines: list[str] = [self.note.summary(rich=rich)]
        indent = " " * 4

        for attribute in sorted(self.attributes, key=lambda a: a.position):
            lines.append(_indent_str(attribute.summary(rich=rich), indent))
        for branch in sorted(self.child_branches, key=lambda b: b.position):
            lines.append(_indent_str(branch.summary(rich=rich), indent))
        for attachment in sorted(self.attachments, key=lambda a: a.position):
            lines.append(_indent_str(attachment.summary(rich=rich), indent))

        return "\n".join(lines)


def normalize_session(session: Session | None) -> Session:
    """
    Interface to get default Session if none provided.
    """
    return Session._normalize(session)


def _indent_str(value: str, indent: str) -> str:
    return "\n".join([f"{indent}{line}" for line in value.split("\n")])
