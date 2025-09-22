from contextlib import contextmanager
from dataclasses import dataclass
from typing import cast
import ir
import type


@dataclass
class TypeError(Exception):
    msg: str
    pos: ir.Pos

    def pretty(self, src: str) -> str:
        line = src.split("\n")[self.pos.start_line - 1]
        gap = " " * (self.pos.start_col + 1)
        arrow = "^" * (self.pos.end_col - self.pos.start_col)
        return f"error: {self.msg}\n\n> {line}\n{gap}{arrow}"


@dataclass
class Check:
    funcs: dict[str, type.Func]
    datas: dict[str, type.Data]
    subst: dict[int, type.Type]

    tv: int
    tvars: dict[str, type.Type]
    vars: dict[str, type.Type]
    ret: type.Type

    expr_only: bool
    assign_only: bool

    @staticmethod
    def check(decls: list[ir.Decl]):
        c = Check({}, {}, {}, 0, {}, {}, type.Void, False, False)  # type:ignore
        c.visit_decls(decls)
        for d in decls:
            c.check_decl(d)

    def fresh(self) -> type.Type:
        self.tv += 1
        return type.Var(self.tv, self.tvars)

    def force(self, ty: type.Type) -> type.Type:
        return self.apply(self.subst, ty)

    @contextmanager
    def local_tvars(self, tvars: dict[str, type.Type]):
        old = self.tvars
        self.tvars = self.tvars | tvars
        yield
        self.tvars = old

    @contextmanager
    def local_vars(self, vars: dict[str, type.Type]):
        old = self.vars
        self.vars = self.vars | vars
        yield
        self.vars = old

    @contextmanager
    def local_expr_only(self):
        self.expr_only = True
        yield
        self.expr_only = False

    @contextmanager
    def local_assign_only(self, value: bool):
        old = self.assign_only
        self.assign_only = value
        yield
        self.assign_only = old

    def expr_has_type(self, expr: ir.Expr, ty: type.Type) -> type.Type:
        ty2 = self.check_expr(expr)
        if not self.unify(ty, ty2):
            raise TypeError(f"Expected type {ty} but found {ty2}", expr.pos)
        return self.force(ty2)

    def visit_decls(self, decls: list[ir.Decl]):
        for decl in decls:
            match decl:
                case ir.Func(name, tvars, args, ret, _, _, body):
                    if name in self.funcs:
                        raise TypeError("Function already defined", decl.pos)
                    tvars = {tv: self.fresh() for tv in tvars}
                    with self.local_tvars(tvars):
                        f = type.Func(
                            [cast(type.Var, tv).tv for tv in tvars.values()],
                            tvars,
                            [(name, self.check_type(ty)) for name, ty in args],
                            self.check_type(ret),
                            self.find_modifies([name for name, _ in args], body),
                        )
                        self.funcs[name] = f
                        decl.func = f
                case ir.Data(name, tvars, variants):
                    if name in self.datas:
                        raise TypeError("Type already defined", decl.pos)
                    tvars = {tv: self.fresh() for tv in tvars}
                    tvar_nums = [cast(type.Var, tv).tv for tv in tvars.values()]
                    with self.local_tvars(tvars):
                        vs: dict[str, type.Variant] = {}
                        for v in variants:
                            if v.name in self.funcs:
                                raise TypeError("Variant already defined", v.pos)
                            fs = [(name, self.check_type(ty)) for name, ty in v.fields]
                            self.funcs[name] = type.Func(
                                tvar_nums,
                                tvars,
                                fs,
                                type.Custom(name, list(tvars.values())),
                                set(),
                            )
                            vs[v.name] = type.Variant(dict(fs))
                        self.datas[name] = type.Data(tvar_nums, vs)
                case _:
                    raise NotImplementedError(decl)

    def find_modifies(self, args: list[str], stmt: ir.Stmt) -> set[str]:
        match stmt:
            case ir.Assign(target, _):
                while True:
                    match target:
                        case ir.Index(t, _):
                            target = t
                        case ir.Attr(t, _):
                            target = t
                        case ir.Sym(name) if name in args:
                            return {name}
                        case _:
                            break
                return set()
            case ir.Block(stmts):
                ms = [self.find_modifies(args, stmt) for stmt in stmts]
                return set().union(*ms)  # type:ignore
            case ir.If(_, true, false):
                f = self.find_modifies(args, false or ir.Break(pos=stmt.pos))
                return self.find_modifies(args, true) | f
            case ir.Match(_, cases):
                out: set[str] = set()
                for case in cases:
                    out |= self.find_modifies(args, case.body)
                return out
            case ir.While(_, _, body):
                return self.find_modifies(args, body)
            case ir.Assert(_) | ir.Assume(_) | ir.Var(_) | ir.Return(_) | ir.Break():
                return set()
            case _:
                raise NotImplementedError(stmt)

    def check_decl(self, decl: ir.Decl):
        match decl:
            case ir.Func(name, _, _, _, ensures, requires, body):
                func = self.funcs[name]
                with self.local_tvars(func.tvar_mapping):
                    self.ret = func.ret
                    with self.local_vars(dict(func.args) | {name: func.ret}):
                        with self.local_expr_only():
                            for x in ensures + requires:
                                self.expr_has_type(x, type.Bool())
                        self.check_stmt(body)
            case ir.Data(_, _, _):
                ...
            case _:
                raise NotImplementedError(decl)

    def check_stmt(self, stmt: ir.Stmt):
        match stmt:
            case ir.Assert(cond):
                self.expr_has_type(cond, type.Bool())
            case ir.Assume(cond):
                self.expr_has_type(cond, type.Bool())
            case ir.Var(name, ty, value):
                if name in self.vars:
                    raise TypeError("Variable already defined", stmt.pos)
                self.vars[name] = self.expr_has_type(value, self.check_type(ty))
            case ir.Assign(target, value):
                with self.local_assign_only(True):
                    ty = self.check_assign_target(target)
                self.expr_has_type(value, ty)
            case ir.Block(stmts):
                for s in stmts:
                    self.check_stmt(s)
            case ir.If(cond, true, false):
                self.expr_has_type(cond, type.Bool())
                self.check_stmt(true)
                if false:
                    self.check_stmt(false)
            case ir.Match(cond, cases):
                ty = self.force(self.check_expr(cond))
                if isinstance(ty, type.Custom):
                    data = self.datas[ty.name]
                    for case in cases:
                        if case.variant not in data.variants:
                            raise TypeError(
                                f"Match variant {case.variant} does not exist on type {ty}",
                                case.pos,
                            )
                        variant = data.variants[case.variant]
                        args = list(variant.fields.values())
                        if len(args) != len(case.args):
                            raise TypeError(
                                f"Match variant {case.variant} has {len(args)} fields",
                                case.pos,
                            )
                        for arg in case.args:
                            if arg != "_" and arg in self.vars:
                                raise TypeError(
                                    f"Variable '{arg}' already defined", case.pos
                                )
                        subst = dict(zip(data.tvars, ty.args))
                        vars = dict(
                            zip(
                                case.args,
                                [self.apply(subst, arg) for arg in args],
                            )
                        )
                        with self.local_vars(vars):
                            self.check_stmt(case.body)
                else:
                    raise TypeError(f"Cannot variant match on type {ty}", cond.pos)
            case ir.While(cond, invariants, body):
                with self.local_expr_only():
                    self.expr_has_type(cond, type.Bool())
                    for i in invariants:
                        self.expr_has_type(i, type.Bool())
                self.check_stmt(body)
            case ir.Return(value):
                if value:
                    self.expr_has_type(value, self.ret)
                elif self.ret != type.Void():
                    raise TypeError(
                        f"Expected return value of type {self.ret}",
                        stmt.pos,
                    )
            case ir.Break():
                ...
            case _:
                raise NotImplementedError(stmt)

    def check_assign_target(self, expr: ir.Expr) -> type.Type:
        match expr:
            case ir.Index(_, _):
                return self.check_index(expr)
            case ir.Attr(_, _):
                return self.check_attr(expr)
            case ir.Sym(_):
                return self.check_sym(expr)
            case _:
                raise TypeError("Invalid assignment target", expr.pos)

    def check_expr(self, expr: ir.Expr) -> type.Type:
        ty = (self.check_assign_target if self.assign_only else self._check_expr)(expr)
        expr.type = self.force(ty)
        return ty

    def _check_expr(self, expr: ir.Expr) -> type.Type:
        match expr:
            case ir.Qual(_, tvars, args, cond):
                with self.local_tvars({tv: self.fresh() for tv in tvars}):
                    with self.local_vars({n: self.check_type(ty) for n, ty in args}):
                        return self.expr_has_type(cond, type.Bool())
            case ir.Op(lhs, op, rhs):
                match self.check_expr(lhs), op, self.check_expr(rhs):
                    case type.Int(), ("+" | "-" | "*" | "/"), type.Int():
                        return type.Int()
                    case type.Int(), ("<" | "<=" | ">" | ">="), type.Int():
                        return type.Bool()
                    case type.Bool(), ("and" | "or" | "==>"), type.Bool():
                        return type.Bool()
                    case type.Array(v), "+", _:
                        self.expr_has_type(rhs, v)
                        return type.Array(v)
                    case l, op, r:
                        raise TypeError(f"No operator {l} {op} {r}", expr.pos)
            case ir.Is(lhs, variant):
                ty = self.force(self.check_expr(lhs))
                if isinstance(ty, type.Custom):
                    data = self.datas[ty.name]
                    if variant not in data.variants:
                        raise TypeError(
                            f"Match variant {variant} does not exist on type {ty}",
                            lhs.pos,
                        )
                    return type.Bool()
                else:
                    raise TypeError(f"Cannot variant match on type {ty}", lhs.pos)
            case ir.Call(name, args):
                if name not in self.funcs:
                    raise TypeError(f"Unbound function '{name}'", expr.pos)
                func = self.funcs[name]
                tvars = {tv: self.fresh() for tv in func.tvars}
                f_args = [self.apply(tvars, ty) for _, ty in func.args]
                for arg, f_arg in zip(args, f_args):
                    self.expr_has_type(arg, f_arg)
                return self.apply(tvars, func.ret)
            case ir.Index(_, _):
                return self.check_index(expr)
            case ir.Attr(_, _):
                return self.check_attr(expr)
            case ir.Sym(_):
                return self.check_sym(expr)
            case ir.Array(values):
                v = self.fresh()
                for value in values:
                    self.expr_has_type(value, v)
                return type.Array(v)
            case ir.Map(values):
                k = self.fresh()
                v = self.fresh()
                for key, value in values:
                    self.expr_has_type(key, k)
                    self.expr_has_type(value, v)
                return type.Map(k, v)
            case ir.Lit(str(_)):
                return type.String()
            case ir.Lit(int(_)):
                return type.Int()
            case ir.Lit(bool(_)):
                return type.Bool()
            case _:
                raise NotImplementedError(expr)

    def check_index(self, expr: ir.Index) -> type.Type:
        match self.force(self.check_expr(expr.target)):
            case type.Array(value):
                with self.local_assign_only(False):
                    self.expr_has_type(expr.index, type.Int())
                return value
            case type.Map(key, value):
                self.expr_has_type(expr.index, key)
                return value
            case ty:
                raise TypeError(f"Cannot index type {ty}", expr.target.pos)

    def check_attr(self, expr: ir.Attr) -> type.Type:
        ty = self.force(self.check_expr(expr.target))
        match ty:
            case type.Custom(name, args):
                data = self.datas[name]
                tv = self.fresh()
                all_variants = True
                for v in data.variants.values():
                    all_variants = (
                        all_variants
                        and expr.attr in dict(v.fields)
                        and self.unify(tv, v.fields[expr.attr])
                    )
                if all_variants:
                    return self.apply(dict(zip(data.tvars, args)), self.force(tv))
            case type.Array(_) if expr.attr == "len":
                return type.Int()
            case _:
                ...
        raise TypeError(f"Type {ty} has no attribute '{expr.attr}'", expr.target.pos)

    def check_sym(self, expr: ir.Sym) -> type.Type:
        if expr.name not in self.vars:
            raise TypeError(f"Unbound symbol '{expr.name}'", expr.pos)
        return self.vars[expr.name]

    def check_type(self, ty: ir.Type) -> type.Type:
        match ty:
            case ir.TCustom(name, args):
                if name not in self.datas:
                    raise TypeError(f"Unbound type '{name}'", ty.pos)
                data = self.datas[name]
                if len(args) != len(data.tvars):
                    raise TypeError(
                        f"Type '{name}' expected {len(data.tvars)} type arguments but got {len(args)}",
                        ty.pos,
                    )
                return type.Custom(name, [self.check_type(a) for a in args])
            case ir.TArray(value):
                return type.Array(self.check_type(value))
            case ir.TMap(key, value):
                return type.Map(self.check_type(key), self.check_type(value))
            case ir.TVar(name):
                if name not in self.tvars:
                    raise TypeError(f"Unbound type var '{name}'", ty.pos)
                return self.tvars[name]
            case ir.TString():
                return type.String()
            case ir.TInt():
                return type.Int()
            case ir.TBool():
                return type.Bool()
            case ir.TVoid():
                return type.Void()
            case _:
                raise NotImplementedError(ty)

    def apply(self, subst: dict[int, type.Type], ty: type.Type) -> type.Type:
        match ty:
            case type.Custom(name, args):
                return type.Custom(name, [self.apply(subst, a) for a in args])
            case type.Array(value):
                return type.Array(self.apply(subst, value))
            case type.Map(key, value):
                return type.Map(self.apply(subst, key), self.apply(subst, value))
            case type.Var(tv):
                return subst.get(tv, ty)
            case type.String() | type.Int() | type.Bool() | type.Void():
                return ty
            case _:
                raise NotImplementedError(ty)

    def occurs(self, ty: type.Type, tv: int) -> bool:
        match ty:
            case type.Custom(_, args):
                return any(self.occurs(a, tv) for a in args)
            case type.Array(value):
                return self.occurs(value, tv)
            case type.Map(key, value):
                return self.occurs(key, tv) or self.occurs(value, tv)
            case type.Var(tv2):
                return tv == tv2
            case type.String() | type.Int() | type.Bool() | type.Void():
                return False
            case _:
                raise NotImplementedError(ty)

    def unify(self, a: type.Type, b: type.Type) -> bool:
        match a, b:
            case _, _ if a == b:
                return True
            case type.Custom(name1, args1), type.Custom(name2, args2) if name1 == name2:
                return all(self.unify(a, b) for a, b in zip(args1, args2))
            case type.Array(value1), type.Array(value2):
                return self.unify(value1, value2)
            case type.Map(key1, value1), type.Map(key2, value2):
                return self.unify(key1, key2) and self.unify(value1, value2)
            case (type.Var(tv), t) | (t, type.Var(tv)):
                if self.occurs(t, tv):
                    return False
                old = self.unify(t, self.subst[tv]) if tv in self.subst else True
                self.subst[tv] = t
                return old
            case _:
                return False
