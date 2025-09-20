from __future__ import annotations
from dataclasses import dataclass


@dataclass
class Func:
    tvars: list[int]
    tvar_mapping: dict[str, Type]
    args: list[tuple[str, Type]]
    ret: Type
    modifies: set[str]


@dataclass
class Data:
    tvars: list[int]
    fields: dict[str, Type]


class Type: ...


@dataclass
class Custom(Type):
    name: str
    args: list[Type]


@dataclass
class Array(Type):
    value: Type


@dataclass
class Map(Type):
    key: Type
    value: Type


@dataclass
class Var(Type):
    tv: int


@dataclass
class String(Type): ...


@dataclass
class Int(Type): ...


@dataclass
class Bool(Type): ...


@dataclass
class Void(Type): ...
