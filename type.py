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
    variants: dict[str, Variant]


@dataclass
class Variant:
    fields: dict[str, Type]


class Type: ...


@dataclass(repr=False)
class Custom(Type):
    name: str
    args: list[Type]

    def __repr__(self):
        return f"{self.name}({', '.join(map(repr, self.args))})"


@dataclass(repr=False)
class Narrowed(Type):
    name: str
    variant_name: str
    variant: Variant
    args: list[Type]

    def __repr__(self):
        return f"{self.name}({', '.join(map(repr, self.args))}).{self.variant_name}"


@dataclass(repr=False)
class Array(Type):
    value: Type

    def __repr__(self):
        return f"[{self.value}]"


@dataclass(repr=False)
class Map(Type):
    key: Type
    value: Type

    def __repr__(self):
        return f"{{{self.key}: {self.value}}}"


@dataclass(repr=False)
class Var(Type):
    tv: int
    tvars: dict[str, Type]

    def __repr__(self) -> str:
        return next(k for k, v in self.tvars.items() if v is self)


@dataclass(repr=False)
class String(Type):
    def __repr__(self):
        return "string"


@dataclass(repr=False)
class Int(Type):
    def __repr__(self):
        return "int"


@dataclass(repr=False)
class Bool(Type):
    def __repr__(self):
        return "bool"


@dataclass(repr=False)
class Void(Type):
    def __repr__(self):
        return "void"
