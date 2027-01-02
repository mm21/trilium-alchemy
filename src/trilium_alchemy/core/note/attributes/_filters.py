from __future__ import annotations

import itertools
from abc import abstractmethod
from collections.abc import Iterable, Iterator, MutableSequence, Sequence
from typing import (
    TYPE_CHECKING,
    Any,
    overload,
)

from typecraft.inspecting.generics import extract_arg

from ...attribute.attribute import BaseAttribute

if TYPE_CHECKING:
    from ..note import Note


class AttributeListMixin[AttributeT: BaseAttribute]:
    """
    Mixin to enable filtering of attributes.
    """

    _value_name: str
    """
    Name of attribute containing the value, i.e. "value" or "target".
    """

    def __contains__(self, obj: object) -> bool:
        if isinstance(obj, str):
            return self.get(obj) is not None
        # provided by cooperating class via MRO
        return super().__contains__(obj)  # type: ignore

    def get(self, name: str) -> AttributeT | None:
        """
        Get first attribute with provided name, or `None` if none exist.
        """
        for a in self._attr_list:
            if a.name == name:
                return a
        return None

    def get_all(self, name: str) -> list[AttributeT]:
        """
        Get all attributes with provided name.
        """
        return [a for a in self._attr_list if a.name == name]

    @property
    def _writeable_attr_list(self) -> list[AttributeT]:
        """
        Attribute list which can be written to, i.e. owned attributes.
        """
        return self._attr_list

    def _get_writeable(self, name: str) -> AttributeT | None:
        """
        Get first writeable attribute with provided name.
        """
        for a in self._writeable_attr_list:
            if a.name == name:
                return a
        return None

    def _get_all_writeable(self, name: str) -> list[AttributeT]:
        """
        Get all writeable attributes with provided name.
        """
        return [a for a in self._writeable_attr_list if a.name == name]

    def _set_value(self, name: str, val: Any, inheritable: bool):
        attr = self._get_writeable(name)

        if attr is None:
            attr = self._create_attr(name)

        setattr(attr, self._value_name, val)
        attr.inheritable = inheritable

    def _set_values(self, name: str, vals: list[Any], inheritable: bool = False):
        attrs = self._get_all_writeable(name)

        if len(vals) > len(attrs):
            # need to create new attributes
            for _ in range(len(vals) - len(attrs)):
                attrs.append(self._create_attr(name))

        elif len(attrs) > len(vals):
            # need to delete attributes
            for _ in range(len(attrs) - len(vals)):
                # pop from end
                attr = attrs.pop()
                attr.delete()

        for attr, val in zip(attrs, vals, strict=False):
            setattr(attr, self._value_name, val)
            attr.inheritable = inheritable

    def _append_value(self, name: str, val: Any, inheritable: bool):
        attr = self._create_attr(name)
        setattr(attr, self._value_name, val)
        attr.inheritable = inheritable

    @property
    @abstractmethod
    def _attr_list(self) -> list[AttributeT]:
        """
        Overridden by subclass.
        """
        ...

    @property
    @abstractmethod
    def _note_getter(self) -> Note:
        """
        Overridden by subclass.
        """
        ...

    def _create_attr(self, name: str) -> AttributeT:
        """
        Overridden by subclass to create an attribute of the respective type, already
        bound to this note.

        :raises NotImplementedError: If this subclass is a read-only interface
        """
        _ = name
        raise NotImplementedError(
            f"{type(self).__name__} is read-only and does not support _create_attr"
        )


class BaseFilteredAttributes[AttributeT: BaseAttribute](AttributeListMixin[AttributeT]):
    """
    Base class to represent attributes filtered by type, with capability to further
    filter by name.
    """

    _filter_cls: type[AttributeT]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._filter_cls = extract_arg(type(self), AttributeListMixin, "AttributeT")

    def __iter__(self) -> Iterator[AttributeT]:
        return iter(self._attr_list)

    def __len__(self) -> int:
        return len(self._attr_list)

    @overload
    def __getitem__(self, i: int) -> AttributeT: ...

    @overload
    def __getitem__(self, i: slice) -> list[AttributeT]: ...

    def __getitem__(self, i: int | slice) -> AttributeT | list[AttributeT]:
        return self._attr_list[i]

    def _filter_list(self, attrs: Iterable[BaseAttribute]) -> list[AttributeT]:
        return [a for a in attrs if isinstance(a, self._filter_cls)]


class BaseDerivedFilteredAttributes[AttributeT: BaseAttribute](
    BaseFilteredAttributes[AttributeT]
):
    _note: Note

    def __init__(self, note: Note):
        super().__init__()
        self._note = note

    @property
    def _note_getter(self) -> Note:
        return self._note


class BaseOwnedFilteredAttributes[AttributeT: BaseAttribute](
    BaseDerivedFilteredAttributes[AttributeT],
    MutableSequence[AttributeT],
):
    @property
    def _attr_list(self) -> list[AttributeT]:
        return self._filter_list(self._note_getter.attributes.owned)

    @overload
    def __setitem__(self, index: int, value: AttributeT) -> None: ...
    @overload
    def __setitem__(self, index: slice, value: Iterable[AttributeT]) -> None: ...
    def __setitem__(
        self, index: int | slice, value: AttributeT | Iterable[AttributeT]
    ) -> None:
        if isinstance(index, slice):
            assert not isinstance(value, BaseAttribute)
            self._replace(index, list(value))
        else:
            assert isinstance(value, BaseAttribute)
            self._replace(index, [value])

    @overload
    def __delitem__(self, index: int) -> None: ...
    @overload
    def __delitem__(self, index: slice) -> None: ...
    def __delitem__(self, index: int | slice) -> None:
        self._replace(index, [], delete=True)

    def insert(self, index: int, value: AttributeT) -> None:
        self._replace(slice(index, index), [value])

    def reverse(self) -> None:
        # replace all at once since an attribute can't be in the list twice, as it would
        # be temporarily when swapping one by one
        self[:] = self[::-1]

    def _replace(
        self, index: int | slice, values: list[AttributeT], *, delete: bool = False
    ) -> None:
        """
        Replace attributes at index in this filtered list, keeping the other owned
        attributes in place.

        Each value takes the place of the attribute it replaces. Any additional values
        go after the last replaced attribute or, if there's none, before the attribute
        currently at the index.
        """
        owned = self._note_getter.attributes.owned

        # indexes into owned attributes of the ones in this filtered list
        indexes = [i for i, a in enumerate(owned) if isinstance(a, self._filter_cls)]

        if isinstance(index, slice):
            replaced = indexes[index]
            extended = index.step not in {None, 1}
            if extended and not delete and len(values) != len(replaced):
                raise ValueError(
                    f"attempt to assign sequence of size {len(values)} to extended "
                    f"slice of size {len(replaced)}"
                )
        else:
            replaced = [indexes[index]]

        # map each owned attribute to the attributes to put in its place, with an
        # additional item for the end of the list
        new_attrs: list[list[BaseAttribute]] = [[a] for a in owned] + [[]]

        for i, owned_index in enumerate(replaced):
            new_attrs[owned_index] = list(values[i : i + 1])

        if extra := values[len(replaced) :]:
            if replaced:
                new_attrs[replaced[-1]] += extra
            else:
                assert isinstance(index, slice)
                start = index.indices(len(indexes))[0]
                owned_index = indexes[start] if start < len(indexes) else len(owned)
                new_attrs[owned_index][:0] = extra

        owned[:] = itertools.chain.from_iterable(new_attrs)


class BaseInheritedFilteredAttributes[AttributeT: BaseAttribute](
    BaseDerivedFilteredAttributes[AttributeT],
    Sequence[AttributeT],
):
    @property
    def _attr_list(self) -> list[AttributeT]:
        return self._filter_list(self._note_getter.attributes.inherited)


class BaseCombinedFilteredAttributes[AttributeT: BaseAttribute](
    BaseDerivedFilteredAttributes[AttributeT], Sequence[AttributeT]
):
    @property
    def _attr_list(self) -> list[AttributeT]:
        return self._filter_list(
            itertools.chain(
                self._note_getter.attributes.owned,
                self._note_getter.attributes.inherited,
            )
        )

    @property
    def _writeable_attr_list(self) -> list[AttributeT]:
        return self._filter_list(self._note_getter.attributes.owned)
