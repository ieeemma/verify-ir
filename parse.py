import typing
from lark import Lark, ParseTree

import ir

grammar = """
%import common.WS
%ignore WS

UPPER : /[A-Z][a-zA-Z0-9_]*/
LOWER : /[a-z][a-zA-Z0-9_]*/
%import common.SIGNED_INT
%import common.ESCAPED_STRING
QUAL : "forall" | "exists"

_comma{x} : (x ("," x)* ","?)?

start : decl*

?decl : func | data

  func : "fn" LOWER [tvars] "(" params ")" type "{" ensures requires block_rest
    ensures : ("ensures" expr)*
    requires : ("requires" expr)*

  data : "data" UPPER [tvars] "{" variants "}"
    variants: variant*
    variant: UPPER ["(" params ")"]

  tvars : "<" _comma{LOWER} ">"

  params : _comma{param}
    param : LOWER ":" type

?stmt : assert | assume | var | assign | block | if | match | while | return | break

  assert : "assert" expr

  assume : "assume" expr

  var : "let" LOWER ":" type "=" expr

  assign : postfix "=" expr

  block : "{" stmt* "}"
  block_rest : stmt* "}"

  if : "if" expr block ["else" block]

  match : "match" expr "{" cases "}"
    cases : case*
    case : UPPER ["(" matches ")"] "->" stmt
    matches : _comma{LOWER}

  while : "while" expr "{" invariants block_rest
    invariants : ("invariant" expr)*

  return : "return" [expr]

  break : "break"

?expr : qual | or

  qual : QUAL [tvars] params "." expr

  ?or : and ("or" or)?

  ?and : implies ("and" and)?

  ?implies : is ("==>" implies)?

  ?is : compare ("is" UPPER)?

  ?!compare : term (("<" | "<=" | ">" | ">=") compare)?

  ?!term : factor (("+" | "-") term)?

  ?!factor : postfix (("*" | "/") factor)?

  ?postfix : index | attr | atom
    index : postfix "[" expr "]"
    attr : postfix "." LOWER
  
  ?atom : call | _paren | array | map | sym | int | string | bool
    call : LOWER "(" _comma{expr} ")"
    _paren : "(" expr ")"
    array : "[" _comma{expr} "]"
    map : "{" _comma{kv} "}"
      kv : expr ":" expr
    sym : LOWER
    int : SIGNED_INT
    string : ESCAPED_STRING
    !bool : "true" | "false"
  
?type : tcustom | tarray | tmap | tstring | tint | tbool | tvoid | tvar

  tcustom : UPPER ["<" targs ">"]
    targs: _comma{type}

  tarray : "[" type "]"

  tmap : "{" type ":" type "}"

  tvar : LOWER

  tstring: "string"

  tint : "int"

  tbool : "bool"

  tvoid : "void"
"""


@typing.no_type_check
def visit_toplevel(tree: ParseTree) -> list[ir.Decl]:
    return [visit(t) for t in tree.children]


@typing.no_type_check
def visit(tree: ParseTree) -> ir.Ir:
    pos = ir.Pos(
        tree.meta.line, tree.meta.column, tree.meta.end_line, tree.meta.end_column
    )
    match tree.data, tree.children:
        case "func", [name, tvars, params, ret, ensures, requires, body]:
            return ir.Func(
                str(name),
                [str(t) for t in tvars.children] if tvars else [],
                visit_params(params),
                visit(ret),
                [visit(e) for e in ensures.children] if ensures else [],
                [visit(e) for e in requires.children] if requires else [],
                visit(body),
                pos=pos,
            )
        case "data", [name, tvars, variants]:
            return ir.Data(
                str(name),
                [str(t) for t in tvars.children] if tvars else [],
                [visit(v) for v in variants.children],
                pos=pos,
            )
        case "variant", [name, params]:
            return ir.Variant(
                str(name),
                visit_params(params) if params else [],
                pos=pos,
            )

        case "assert", [cond]:
            return ir.Assert(visit(cond), pos=pos)
        case "assume", [cond]:
            return ir.Assume(visit(cond), pos=pos)
        case "var", [name, ty, value]:
            return ir.Var(str(name), visit(ty), visit(value), pos=pos)
        case "assign", [target, value]:
            return ir.Assign(visit(target), visit(value), pos=pos)
        case ("block" | "block_rest"), stmts:
            return ir.Block([visit(s) for s in stmts], pos=pos)
        case "if", [cond, true, false]:
            return ir.If(
                visit(cond),
                visit(true),
                visit(false) if false else None,
                pos=pos,
            )
        case "match", [cond, cases]:
            return ir.Match(
                visit(cond),
                [visit(c) for c in cases.children],
                pos=pos,
            )
        case "case", [variant, matches, body]:
            return ir.Case(
                str(variant),
                [str(m) for m in matches.children] if matches else [],
                visit(body),
                pos=pos,
            )
        case "while", [cond, invariants, body]:
            return ir.While(
                visit(cond),
                [visit(i) for i in invariants.children] if invariants else [],
                visit(body),
                pos=pos,
            )
        case "return", [value]:
            return ir.Return(visit(value) if value else None, pos=pos)
        case "break", []:
            return ir.Break(pos=pos)

        case "qual", [kind, tvars, params, cond]:
            return ir.Qual(
                str(kind),
                [str(t) for t in tvars.children] if tvars else [],
                visit_params(params),
                visit(cond),
                pos=pos,
            )
        # Operators
        case "or", [lhs, rhs]:
            return ir.Op(visit(lhs), "or", visit(rhs), pos=pos)
        case "and", [lhs, rhs]:
            return ir.Op(visit(lhs), "and", visit(rhs), pos=pos)
        case "implies", [lhs, rhs]:
            return ir.Op(visit(lhs), "==>", visit(rhs), pos=pos)
        case "is", [lhs, variant]:
            return ir.Is(visit(lhs), str(variant))
        case "compare", [lhs, op, rhs]:
            return ir.Op(visit(lhs), str(op), visit(rhs), pos=pos)
        case "term", [lhs, op, rhs]:
            return ir.Op(visit(lhs), str(op), visit(rhs), pos=pos)
        case "factor", [lhs, op, rhs]:
            return ir.Op(visit(lhs), str(op), visit(rhs), pos=pos)
        case "index", [target, index]:
            return ir.Index(visit(target), visit(index), pos=pos)
        case "attr", [target, attr]:
            return ir.Attr(visit(target), str(attr), pos=pos)
        case "call", [target, args]:
            return ir.Call(str(target), [visit(a) for a in args.children], pos=pos)
        case "sym", [name]:
            return ir.Sym(str(name), pos=pos)
        case "array", values:
            return ir.Array([visit(v) for v in values], pos=pos)
        case "map", kvs:
            return ir.Map(
                [(visit(kv.children[0]), visit(kv.children[1])) for kv in kvs],
                pos=pos,
            )
        case "int", [value]:
            return ir.Lit(int(value), pos=pos)
        case "string", [value]:
            return ir.Lit(str(value)[1:-1], pos=pos)
        case "bool", [value]:
            return ir.Lit(value == "true", pos=pos)

        case "tcustom", [name, args]:
            return ir.TCustom(
                str(name),
                [visit(a) for a in args.children] if args else [],
                pos=pos,
            )
        case "tarray", [value]:
            return ir.TArray(visit(value), pos=pos)
        case "tmap", [key, value]:
            return ir.TMap(visit(key), visit(value), pos=pos)
        case "tvar", [name]:
            return ir.TVar(str(name), pos=pos)
        case "tstring", []:
            return ir.TString(pos=pos)
        case "tint", []:
            return ir.TInt(pos=pos)
        case "tbool", []:
            return ir.TBool(pos=pos)
        case "tvoid", []:
            return ir.TVoid(pos=pos)

        case _, _:
            raise NotImplementedError(tree.data, tree.children)


@typing.no_type_check
def visit_params(tree: ParseTree) -> list[tuple[str, ir.Ir]]:
    return [(str(t.children[0]), visit(t.children[1])) for t in tree.children]


parser = Lark(grammar, propagate_positions=True)


def parse(src: str) -> list[ir.Decl]:
    return visit_toplevel(parser.parse(src))
