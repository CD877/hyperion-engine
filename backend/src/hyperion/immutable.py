"""Defensive JSON-container snapshots and their existing Pydantic wire adapter.

Mappings become private read-only copies; JSON arrays become tuples. Unsupported
objects fail closed rather than retaining an unknown mutable caller alias.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated, TypeVar, cast

from pydantic import PlainSerializer

K = TypeVar("K")
V = TypeVar("V")


def freeze_value(value: object) -> object:
    if isinstance(value, Mapping):
        return freeze_mapping(value)
    if isinstance(value, (list, tuple)):
        return tuple(freeze_value(item) for item in value)
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError(f"Unsupported immutable JSON value: {type(value).__name__}")


def freeze_mapping[K, V](value: Mapping[K, V]) -> Mapping[K, V]:
    return MappingProxyType({key: cast(V, freeze_value(item)) for key, item in value.items()})


def plain_containers(value: object) -> object:
    """Return fresh JSON containers; leaves retain their declared type serializers."""
    if isinstance(value, Mapping):
        return {key: plain_containers(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [plain_containers(item) for item in value]
    return value


ImmutableMapping = Annotated[Mapping[K, V], PlainSerializer(plain_containers)]
