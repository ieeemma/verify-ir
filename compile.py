from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Iterable, cast

import doc
import ir
import type


def compile(decls: list[ir.Decl]) -> str:
    return doc.VSep([compile_decl(d) for d in decls]).render()


def compile_decl(decl: ir.Decl) -> doc.Doc:
    match decl:
        case ir.Func(name, tvars, args, ret, ensures, requires, ir.Block(stmts)):
            pure = (
                len(ensures) == 0
                and len(requires) == 0
                and len(decl.func.modifies) == 0
            )

            cf = CompileFn(0, None, {}, [])

            ret = compile_type(ret)
            if pure:
                ret = ": " + ret
            else:
                cf.ret = cf.gensym(decl.func.ret)
                ret = " returns " + parens(cf.ret + ": " + ret) + ";"

            base = (
                ("function" if pure else "procedure")
                + " "
                + name
                + compile_tvars(tvars)
                + compile_args(args, parens)
            )

            es = ["ensures " + cf.compile_expr(e) + ";" for e in ensures]
            rs = ["requires " + cf.compile_expr(r) + ";" for r in requires]
            ms = ["modifies " + doc.Atom(m) + ";" for m in decl.func.modifies]
            with cf.block() as body:
                for stmt in stmts:
                    cf.compile_stmt(stmt)
            vars: list[doc.Doc] = [
                "let " + name + ": " + compile_type_raw(ty) + ";"
                for name, ty in cf.vars.items()
            ]
            body = doc.Indent(doc.VSep(vars + body))

            return (
                base + ret
                | doc.Indent(doc.VSep(es + rs + ms))
                | "{"
                | body
                | "}" + "\n"
            )

        case ir.Data(name, tvars, variants):
            return (
                "datatype"
                + compile_tvars(tvars)
                + " "
                + block(v.name + compile_args(v.fields, parens) + "," for v in variants)
                + "\n"
            )
        case _:
            raise NotImplementedError(decl)


@dataclass
class CompileFn:
    gs: int
    ret: doc.Doc | None
    vars: dict[str, type.Type]
    stmts: list[list[doc.Doc]]

    def emit(self, *docs: doc.Doc):
        self.stmts[-1].extend(docs)

    def gensym(self, ty: type.Type) -> doc.Doc:
        self.gs += 1
        s = f"_{self.gs}"
        self.vars[s] = ty
        return doc.Atom(s)

    @contextmanager
    def block(self):
        blk: list[doc.Doc] = []
        self.stmts.append(blk)
        yield blk
        self.stmts.pop()

    def compile_stmt(self, stmt: ir.Stmt):
        match stmt:
            case ir.Assert(cond):
                self.emit("assert " + self.compile_expr(cond) + ";")
            case ir.Assume(cond):
                self.emit("assume " + self.compile_expr(cond) + ";")
            case ir.Var(name, _, value):
                self.vars[name] = value.type
                self.emit(name + " := " + self.compile_expr(value) + ";")
            case ir.Assign(target, value):
                self.emit(
                    self.compile_expr(target) + " := " + self.compile_expr(value) + ";"
                )
            case ir.Block(stmts):
                self.emit(doc.Atom("{"))
                with self.block() as blk:
                    for stmt in stmts:
                        self.compile_stmt(stmt)
                self.emit(doc.Indent(doc.VSep(blk)), doc.Atom("}"))
            case ir.If(cond, true, false):
                self.emit("if " + parens(self.compile_expr(cond)))
                self.compile_stmt(true)
                if false:
                    self.emit(doc.Atom("else"))
                    self.compile_stmt(false)
            case ir.Match(cond, cases):
                gs = self.gensym(cond.type)
                self.emit(gs + " := " + self.compile_expr(cond))
                self.compile_case(cases[0], gs, False)
                for case in cases[1:]:
                    self.compile_case(case, gs, True)
            case ir.While(cond, invariants, ir.Block(stmts)):
                self.emit("while " + parens(self.compile_expr(cond)) + " {")
                with self.block() as blk:
                    for i in invariants:
                        self.emit("invariant " + self.compile_expr(i) + ";")
                    for stmt in stmts:
                        self.compile_stmt(stmt)
                self.emit(doc.Indent(doc.VSep(blk)), doc.Atom("}"))
            case ir.Return(value):
                if self.ret is None:
                    self.emit(
                        "return "
                        + (self.compile_expr(value) if value else doc.Atom(""))
                        + ";"
                    )
                else:
                    if value is not None:
                        self.emit(self.ret + " := " + self.compile_expr(value) + ";")
                    self.emit(doc.Atom("return;"))
            case ir.Break():
                self.emit(doc.Atom("break;"))
            case _:
                raise NotImplementedError(stmt)

    def compile_case(self, case: ir.Case, gs: doc.Doc, els: bool):
        self.vars |= dict(zip(case.args, case.arg_tys))
        self.emit(
            doc.Atom("else " if els else "")
            + "if "
            + parens(gs + " is " + case.variant)
        )
        body = (
            case.body
            if isinstance(case.body, ir.Block)
            else ir.Block([case.body], pos=cast(ir.Pos, None))
        )
        self.compile_stmt(body)

    def compile_expr(self, expr: ir.Expr) -> doc.Doc:
        match expr:
            case ir.Qual(kind, tvars, args, cond):
                return (
                    kind
                    + " "
                    + compile_tvars(tvars)
                    + compile_args(args, lambda x: x)
                    + " :: "
                    + self.compile_expr(cond)
                )
            case ir.Op(lhs, op, rhs):
                op = {"and": "&&", "or": "||"}.get(op, op)
                return self.compile_expr(lhs) + " " + op + " " + self.compile_expr(rhs)
            case ir.Is(lhs, variant):
                return self.compile_expr(lhs) + " is " + variant
            case ir.Call(name, args):
                gs = self.gensym(expr.type)
                self.emit(
                    "call"
                    + gs
                    + " := "
                    + name
                    + parens(comma_sep(map(self.compile_expr, args)))
                    + ";"
                )
                return gs
            case ir.Index(target, index):
                return self.compile_expr(target) + squares(self.compile_expr(index))
            case ir.Attr(target, attr):
                return self.compile_expr(target) + "." + attr
            case ir.Sym(name):
                return doc.Atom(name)
            case ir.Array(_):
                raise NotImplementedError
            case ir.Map(_):
                raise NotImplementedError
            case ir.Lit(str(value)):
                raise NotImplementedError
            case ir.Lit(int(value)):
                return doc.Atom(repr(value))
            case ir.Lit(bool(value)):
                return doc.Atom("true" if value else "false")
            case _:
                raise NotImplementedError(expr)


def compile_type(ty: ir.Type) -> doc.Doc:
    match ty:
        case ir.TCustom(name, args):
            return name + angles(comma_sep(map(compile_type, args)))
        case ir.TArray(value):
            return "Vec" + angles(compile_type(value))
        case ir.TMap(key, value):
            return "Map" + angles(comma_sep((compile_type(key), compile_type(value))))
        case ir.TVar(name):
            return doc.Atom(name.upper())
        case ir.TString():
            raise NotImplementedError
        case ir.TInt():
            return doc.Atom("int")
        case ir.TBool():
            return doc.Atom("bool")
        case ir.TVoid():
            return doc.Atom("void")
        case _:
            raise NotImplementedError(ty)


def compile_type_raw(ty: type.Type) -> doc.Doc:
    match ty:
        case type.Custom(name, args):
            return name + angles(comma_sep(map(compile_type_raw, args)))
        case type.Array(value):
            return "Vec" + angles(compile_type_raw(value))
        case type.Map(key, value):
            return "Map" + angles(
                comma_sep((compile_type_raw(key), compile_type_raw(value)))
            )
        case type.Var(_):
            return doc.Atom(repr(ty).upper())
        case type.String():
            raise NotImplementedError
        case type.Int():
            return doc.Atom("int")
        case type.Bool():
            return doc.Atom("bool")
        case type.Void():
            return doc.Atom("void")
        case _:
            raise NotImplementedError(ty)


def compile_tvars(tvars: list[str]) -> doc.Doc:
    return (
        angles(comma_sep([doc.Atom(tv.upper()) for tv in tvars]))
        if tvars
        else doc.Atom("")
    )


def compile_args(
    args: list[tuple[str, ir.Type]], f: Callable[[doc.Doc], doc.Doc]
) -> doc.Doc:
    return f(comma_sep(name + ": " + compile_type(ty) for name, ty in args))


def block(docs: Iterable[doc.Doc]) -> doc.Doc:
    return "{" | (doc.Indent(doc.VSep(list(docs))) | "}")


def parens(d: doc.Doc) -> doc.Doc:
    return "(" + d + ")"


def squares(d: doc.Doc) -> doc.Doc:
    return "[" + d + "]"


def curlies(d: doc.Doc) -> doc.Doc:
    return "{" + d + "}"


def angles(d: doc.Doc) -> doc.Doc:
    return "<" + d + ">"


def comma_sep(docs: Iterable[doc.Doc]) -> doc.Doc:
    docs = list(docs)
    if docs:
        return doc.HSep([docs[0]] + [", " + d for d in docs[1:]])  # type:ignore
    else:
        return doc.Atom("")
