from __future__ import annotations
from dataclasses import dataclass


class Doc:
    def __add__(self, other: Doc | str) -> Doc:
        other = Doc.from_string(other)
        match self, other:
            case HSep(d1), HSep(d2):
                return HSep(d1 + d2)
            case HSep(d1), d2:
                return HSep(d1 + [d2])
            case d1, HSep(d2):
                return HSep([d1] + d2)
            case d1, d2:
                return HSep([d1, d2])

    def __radd__(self, other: Doc | str) -> Doc:
        return Doc.__add__(Doc.from_string(other), self)

    def __or__(self, other: Doc | str) -> Doc:
        other = Doc.from_string(other)
        match self, other:
            case VSep(d1), VSep(d2):
                return VSep(d1 + d2)
            case VSep(d1), d2:
                return VSep(d1 + [d2])
            case d1, VSep(d2):
                return VSep([d1] + d2)
            case d1, d2:
                return VSep([d1, d2])

    def __ror__(self, other: Doc | str) -> Doc:
        return Doc.__or__(Doc.from_string(other), self)

    @staticmethod
    def from_string(doc: Doc | str):
        return doc if isinstance(doc, Doc) else Atom(doc)

    def render(self) -> str:
        out: list[str] = []
        self._render(out, 0)
        return "".join(out)

    def _render(self, out: list[str], indent: int): ...


@dataclass
class Atom(Doc):
    data: str

    def _render(self, out: list[str], indent: int):
        out.append(self.data)


@dataclass
class Indent(Doc):
    inner: Doc

    def _render(self, out: list[str], indent: int):
        out.append("    ")
        self.inner._render(out, indent + 1)


@dataclass
class HSep(Doc):
    docs: list[Doc]

    def _render(self, out: list[str], indent: int):
        for doc in self.docs:
            doc._render(out, indent)


@dataclass
class VSep(Doc):
    docs: list[Doc]

    def _render(self, out: list[str], indent: int):
        if self.docs:
            self.docs[0]._render(out, indent)
            for doc in self.docs[1:]:
                out.append("\n")
                out.append("    " * indent)
                doc._render(out, indent)
