from __future__ import annotations

from abc import ABC, abstractmethod
from bisect import bisect_right
from collections.abc import Iterable, Iterator, MutableSequence, MutableSet, Sequence
from collections.abc import Set as AbstractSet
from pprint import pformat
from typing import (
    TYPE_CHECKING,
    Any,
    overload,
)

from alchemizer import Extension, StatefulExtension
from trilium_client.models.note import Note as EtapiNoteModel
from typecraft import validate

from ..entity.entity import BaseEntity, OrderedEntity

if TYPE_CHECKING:
    from .note import Note


_POSITION_STEP = 10
"""
Interval between newly allocated positions.
"""


class NoteExtension(Extension):
    """
    Provides ._note as an alias for ._entity.
    """

    @property
    def _note(self) -> Note:
        from .note import Note

        assert isinstance(self._entity, Note)
        return self._entity


class NoteStatefulExtension(StatefulExtension[EtapiNoteModel], NoteExtension):
    pass


class BaseEntityCollection[EntityT: BaseEntity](NoteStatefulExtension, ABC):
    """
    Used for all entity collection types defined for Note extensions:
    - Owned attributes
    - Parent branches
    - Child branches

    This is agnostic of whether or not there is a concept of position.
    """

    # class of element of this collection
    _child_cls: type[EntityT]

    # name of attribute to associate with owner of collection
    # should be 'note_id' (attrs) or 'parent_note_id' (child branches)
    _owner_field: str

    @abstractmethod
    def _contains(self, entity: EntityT) -> bool:
        """
        Returns True if provided entity is present in this collection.
        """
        ...

    @abstractmethod
    def _validate(self):
        """
        Ensure container is in a valid state, e.g. with no duplicates.
        """
        ...

    def _bind_entity(self, entity: EntityT, /):
        """
        Associate provided entity with this note.
        """
        assert not entity._is_delete

        # ensure already in collection
        assert self._contains(entity)

        # ensure not bound to another note
        note = getattr(entity, self._owner_field)

        assert note in {
            self._note,
            None,
        }, (
            f"Entity {entity} attempted to bind to {self._note} but was already bound to {note}"
        )

        # assign note if not set
        if note is None:
            setattr(entity, self._owner_field, self._note)

    def _unbind_entity(self, entity: EntityT):
        """
        Remove provided entity from note.
        """
        # ensure not in collection
        assert not self._contains(entity)

        if not entity._is_delete:
            entity.delete()

    def _resolve_changes(self, prev: set[EntityT], new: set[EntityT]):
        """
        Compare entity collections and ensure changed entities are in correct state.
        """
        # get sets of created/deleted entities
        created = new - prev
        deleted = prev - new

        # process new entities
        for entity in created:
            self._bind_entity(entity)

        # ensure removed entities are in delete state
        for entity in deleted:
            self._unbind_entity(entity)

    def _invoke_normalize(self, value: Any) -> EntityT:
        if not isinstance(value, self._child_cls):
            value = self._normalize(value)
            assert isinstance(value, self._child_cls), (
                f"{value} is not an instance of {self._child_cls}"
            )
        return value

    def _normalize(self, obj: Any, /) -> EntityT:
        """
        Default normalizer to be overridden if necessary.

        Invoked if an entity whose class doesn't match self._child_cls is bound.
        """
        raise NotImplementedError(
            f"No normalizer defined for {type(self)}, but required to handle {obj}"
        )


class BaseEntityList[EntityT: OrderedEntity](
    BaseEntityCollection[EntityT], MutableSequence[EntityT]
):
    """
    Maintain list of entities bound to a note.

    Used for OwnedAttributes and ChildBranches.
    """

    _entity_list: list[EntityT] | None = None
    """
    Working list of entity objects, or None if not currently setup.
    """

    def __repr__(self) -> str:
        return (
            f"List: {None if self._entity_list is None else pformat(self._entity_list)}"
        )

    def __len__(self) -> int:
        return len(self._norm_entity_list)

    def __add__(self, entities: Iterable[EntityT]) -> list[EntityT]:
        """
        Return a new list of these entities followed by the given entities, without
        modifying the note.

        Also lets mypy check e.g. `note.attributes.owned += [...]`; see
        {obj}`ParentNotes.__add__`.
        """
        return list(self) + list(entities)

    @overload
    def __getitem__(self, i: int) -> EntityT: ...

    @overload
    def __getitem__(self, i: slice) -> list[EntityT]: ...

    def __getitem__(self, i: int | slice) -> EntityT | list[EntityT]:
        return self._norm_entity_list[i]

    @overload
    def __setitem__(self, i: int, value: EntityT): ...

    @overload
    def __setitem__(self, i: slice, value: Iterable[EntityT]): ...

    def __setitem__(self, i: int | slice, value: EntityT | Iterable[EntityT]):
        s: slice
        v: Iterable[EntityT]

        if isinstance(i, int):
            s = self._get_slice(i)
            v = [validate(value, self._child_cls)]
        else:
            assert isinstance(value, Iterable)
            s = i
            v = [validate(v, self._child_cls) for v in value]

        # get previous entities at slice and set new ones
        prev_entity_list = self._norm_entity_list[s]
        self._norm_entity_list[s] = v

        self._resolve_changes(set(prev_entity_list), set(v))
        self._set_positions()
        self._validate()

    @overload
    def __delitem__(self, i: int): ...

    @overload
    def __delitem__(self, i: slice): ...

    def __delitem__(self, i: int | slice):
        s = i if isinstance(i, slice) else self._get_slice(i)

        del_entities = self._norm_entity_list[s]
        del self._norm_entity_list[s]

        for entity in del_entities:
            self._unbind_entity(entity)
        self._set_positions()
        self._validate()

    def __iter__(self) -> Iterator[EntityT]:
        return iter(self._norm_entity_list)

    def insert(self, index: int, value: EntityT):
        _ = validate(value, self._child_cls)
        self._norm_entity_list.insert(index, value)
        self._bind_entity(value)
        self._set_positions()
        self._validate()

    def reverse(self):
        # replace all at once since an entity can't be in the list twice, as it would be
        # temporarily when swapping one by one
        self[:] = self[::-1]

    def _get_slice(self, i: int) -> slice:
        """
        Get slice containing only the entity at this index, which may be negative.

        :raises IndexError: If index is out of range
        """
        index = range(len(self))[i]
        return slice(index, index + 1)

    @property
    def _norm_entity_list(self) -> list[EntityT]:
        """
        Accessor for entity list, ensuring it was initialized.
        """
        assert self._entity_list is not None
        return self._entity_list

    def _contains(self, entity: EntityT) -> bool:
        return entity in self._norm_entity_list

    def _validate(self):
        """
        Ensure list is in a valid state.
        """
        entity_set: set[EntityT] = set()
        entity: EntityT
        prev_position: int = -1
        for entity in self._norm_entity_list:
            # ensure entity hasn't been seen before
            assert entity not in entity_set, (
                f"Entity {entity} has multiple occurrences in list owned by {self._note}"
            )

            # ensure positions are consistent
            assert entity._position > prev_position, (
                f"Entity {entity} has position {entity._position} <= previous entity {prev_position}; possibly already placed in list owned by {self._note}"
            )

            entity_set.add(entity)
            prev_position = entity._position

    def _setattr(self, obj: Sequence[EntityT]):
        """
        Invoked when set by user.
        """
        if self is obj:
            return

        new_list = list(obj)
        prev_entity_list = self._norm_entity_list
        self._entity_list = new_list

        self._resolve_changes(set(prev_entity_list), set(new_list))
        self._set_positions()
        self._validate()

    def _teardown(self):
        self._entity_list = None

    def _set_positions(self, cleanup: bool = False):
        """
        Assign positions such that they're strictly increasing.

        If cleanup is requested or the note is declarative, all positions are
        re-allocated at intervals of 10. Otherwise, as many existing entities as
        possible keep their current position and only the remaining ones are assigned
        new positions, minimizing changes for e.g. a single insertion.
        """
        entity_list = self._norm_entity_list

        if cleanup or self._note._force_position_cleanup:
            for i, entity in enumerate(entity_list):
                entity._position = (i + 1) * _POSITION_STEP
            return

        # get indexes of entities which keep their current position
        anchors: list[int | None] = list(_get_anchors(entity_list))

        # assign positions to runs of entities between anchors
        prev_anchor: int | None = None
        for anchor in anchors + [None]:
            start = 0 if prev_anchor is None else prev_anchor + 1
            stop = len(entity_list) if anchor is None else anchor

            if stop > start:
                lower = 0 if prev_anchor is None else entity_list[prev_anchor]._position
                upper = None if anchor is None else entity_list[anchor]._position
                _fill_positions(entity_list[start:stop], lower, upper)

            prev_anchor = anchor


class BaseEntitySet[EntityT: BaseEntity](
    BaseEntityCollection[EntityT], MutableSet[EntityT]
):
    """
    Maintain set of entities bound to a note.

    Used for ParentBranches. Since sets aren't ordered, it emphasizes the fact that
    there are no position values to maintain.
    """

    _entity_set: set[EntityT] | None = None
    """
    Working set of entity objects, or None if not currently setup.
    """

    def __repr__(self) -> str:
        return f"Set: {None if self._entity_set is None else pformat(self._entity_set)}"

    def __contains__(self, entity: object) -> bool:
        return entity in self._norm_entity_set

    def __iter__(self) -> Iterator[EntityT]:
        return iter(self._norm_entity_set)

    def __len__(self) -> int:
        return len(self._norm_entity_set)

    def add(self, value: EntityT):
        _ = validate(value, self._child_cls)
        self._norm_entity_set.add(value)
        self._bind_entity(value)

    def discard(self, value: EntityT):
        self._norm_entity_set.discard(value)
        self._unbind_entity(value)

    @property
    def _norm_entity_set(self) -> set[EntityT]:
        assert self._entity_set is not None
        return self._entity_set

    def _contains(self, entity: EntityT) -> bool:
        return entity in self._norm_entity_set

    def _validate(self):
        """
        Ensure set is in a valid state.
        """

    def _setattr(self, obj: AbstractSet[EntityT]):
        """
        Invoked when set by user.
        """
        if self is obj:
            return

        new_set = set(obj)
        prev_entity_set = self._norm_entity_set
        self._entity_set = new_set

        # resolve changes
        self._resolve_changes(prev_entity_set, new_set)

    def _teardown(self):
        self._entity_set = None


def _get_anchors(entity_list: Sequence[OrderedEntity]) -> list[int]:
    """
    Get indexes of entities which can keep their current position.

    This is a longest subsequence of existing entities whose positions are increasing
    such that each gap between anchors has room for the entities in between. For anchors
    at indexes i < j this requires pos[j] - pos[i] > j - i - 1, i.e. (pos - index) is
    non-decreasing. The first anchor additionally requires room for the entities before
    it: pos[i] > i.
    """
    # newly created entities are free to be assigned any position
    candidates = [i for i, entity in enumerate(entity_list) if not entity._is_create]
    keys = [entity_list[i]._position - i for i in candidates]

    # longest non-decreasing subsequence via patience sorting: O(n log n)
    tails: list[int] = []  # smallest tail key for each subsequence length
    tail_idx: list[int] = []  # index into candidates of each tail
    prev: list[int | None] = [None] * len(candidates)

    for c, key in enumerate(keys):
        if key <= 0:
            # no room before this entity for the preceding ones
            continue

        k = bisect_right(tails, key)
        prev[c] = tail_idx[k - 1] if k > 0 else None

        if k == len(tails):
            tails.append(key)
            tail_idx.append(c)
        else:
            tails[k] = key
            tail_idx[k] = c

    anchors: list[int] = []
    c_: int | None = tail_idx[-1] if tail_idx else None
    while c_ is not None:
        anchors.append(candidates[c_])
        c_ = prev[c_]

    anchors.reverse()
    return anchors


def _fill_positions(entities: Sequence[OrderedEntity], lower: int, upper: int | None):
    """
    Assign strictly increasing positions to entities, exclusive of the given bounds. If
    the entities' current positions already fit, they're left as-is.
    """
    count = len(entities)
    positions = [e._position for e in entities]

    if (
        positions[0] > lower
        and all(a < b for a, b in zip(positions, positions[1:], strict=False))
        and (upper is None or positions[-1] < upper)
    ):
        return

    if upper is None:
        # open-ended: allocate at regular intervals
        new_positions = [lower + (i + 1) * _POSITION_STEP for i in range(count)]
    else:
        # bounded: spread evenly within gap
        gap = upper - lower
        assert gap > count, f"No room for {count} entities in ({lower}, {upper})"
        new_positions = [lower + (gap * (i + 1)) // (count + 1) for i in range(count)]

    for entity, position in zip(entities, new_positions, strict=False):
        if entity._position != position:
            entity._position = position
