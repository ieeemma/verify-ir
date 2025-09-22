from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal, cast
from type import Type as _Type, Func as _Func


@dataclass
class Pos:
    start_line: int
    start_col: int
    end_line: int
    end_col: int


@dataclass
class Ir:
    pos: Pos = field(kw_only=True, repr=False)


class Decl(Ir): ...


@dataclass
class Func(Decl):
    name: str
    tvars: list[str]
    args: list[tuple[str, Type]]
    ret: Type
    ensures: list[Expr]
    requires: list[Expr]
    body: Stmt
    func: _Func = field(kw_only=True, repr=False, default=cast(_Func, None))


@dataclass
class Data(Decl):
    name: str
    tvars: list[str]
    variants: list[Variant]


@dataclass
class Variant(Ir):
    name: str
    fields: list[tuple[str, Type]]


class Stmt(Ir): ...


@dataclass
class Assert(Stmt):
    cond: Expr


@dataclass
class Assume(Stmt):
    cond: Expr


@dataclass
class Var(Stmt):
    name: str
    type: Type
    value: Expr


@dataclass
class Assign(Stmt):
    target: Expr
    value: Expr


@dataclass
class Block(Stmt):
    stmts: list[Stmt]


@dataclass
class If(Stmt):
    cond: Expr
    true: Stmt
    false: Stmt | None


@dataclass
class Match(Stmt):
    cond: Expr
    cases: list[Case]


@dataclass
class Case(Ir):
    variant: str
    args: list[str]
    body: Stmt
    arg_tys: list[_Type] = field(
        kw_only=True, repr=False, default=cast(list[_Type], None)
    )


@dataclass
class While(Stmt):
    cond: Expr
    invariants: list[Expr]
    body: Stmt


@dataclass
class Return(Stmt):
    value: Expr | None


@dataclass
class Break(Stmt): ...


@dataclass
class Expr(Ir):
    type: _Type = field(kw_only=True, repr=False, default=cast(_Type, None))


@dataclass
class Qual(Expr):
    kind: Literal["forall", "exists"]
    tvars: list[str]
    args: list[tuple[str, Type]]
    cond: Expr


@dataclass
class Op(Expr):
    lhs: Expr
    op: str
    rhs: Expr


@dataclass
class Is(Expr):
    lhs: Expr
    variant: str


@dataclass
class Call(Expr):
    name: str
    args: list[Expr]


@dataclass
class Index(Expr):
    target: Expr
    index: Expr


@dataclass
class Attr(Expr):
    target: Expr
    attr: str


@dataclass
class Sym(Expr):
    name: str


@dataclass
class Array(Expr):
    values: list[Expr]


@dataclass
class Map(Expr):
    values: list[tuple[Expr, Expr]]


@dataclass
class Lit(Expr):
    value: str | int | bool


class Type(Ir): ...


@dataclass
class TCustom(Type):
    name: str
    args: list[Type]


@dataclass
class TArray(Type):
    value: Type


@dataclass
class TMap(Type):
    key: Type
    value: Type


@dataclass
class TVar(Type):
    name: str


@dataclass
class TString(Type): ...


@dataclass
class TInt(Type): ...


@dataclass
class TBool(Type): ...


@dataclass
class TVoid(Type): ...
