"""
NovaLang - a small general-purpose programming language with strong math support.

Features:
- Variables, functions, conditionals, loops, lists, strings
- Math from basic arithmetic to college-level helpers (algebra, trig, calculus, stats)
- Equation solving for unknowns (nvars) via numeric methods
- Built-in autocorrect system for typos in names/keywords

Run:
  python novalang.py                 # REPL
  python novalang.py examples/math.nova
"""

from __future__ import annotations

import math
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

# -----------------------------
# Autocorrect
# -----------------------------

def levenshtein(a: str, b: str) -> int:
    a, b = a.lower(), b.lower()
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            ins = cur[j - 1] + 1
            dele = prev[j] + 1
            sub = prev[j - 1] + (0 if ca == cb else 1)
            cur.append(min(ins, dele, sub))
        prev = cur
    return prev[-1]


class AutoCorrect:
    def __init__(self) -> None:
        self.enabled = True
        self.notes: List[str] = []

    def suggest(self, name: str, candidates: List[str], limit: int = 3) -> List[str]:
        scored = []
        for c in candidates:
            d = levenshtein(name, c)
            # also boost prefix matches
            prefix_bonus = 0 if c.lower().startswith(name[:1].lower()) else 1
            scored.append((d + prefix_bonus * 0.1, d, c))
        scored.sort(key=lambda x: (x[0], len(x[2])))
        out = []
        for _, d, c in scored:
            # threshold: allow small typos relative to length
            maxd = 1 if len(name) <= 4 else 2 if len(name) <= 7 else 3
            if d <= maxd and c != name:
                out.append(c)
            if len(out) >= limit:
                break
        return out

    def resolve(self, name: str, candidates: List[str]) -> Optional[str]:
        if not self.enabled:
            return None
        suggestions = self.suggest(name, candidates)
        if suggestions:
            chosen = suggestions[0]
            self.notes.append(f"[autocorrect] '{name}' -> '{chosen}'")
            return chosen
        return None


AUTOCORRECT = AutoCorrect()

# -----------------------------
# Lexer
# -----------------------------

@dataclass
class Token:
    type: str
    value: Any
    line: int
    col: int


KEYWORDS = {
    "let", "fn", "return", "if", "else", "while", "for", "in",
    "true", "false", "null", "and", "or", "not", "print", "break", "continue",
    "then", "end",
}

TOKEN_SPEC = [
    ("NUMBER",   r"\d+(?:\.\d+)?"),
    ("STRING",   r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\''),
    ("ID",       r"[A-Za-z_][A-Za-z_0-9]*"),
    ("EQEQ",     r"=="),
    ("NEQ",      r"!="),
    ("LTE",      r"<="),
    ("GTE",      r">="),
    ("ARROW",    r"->"),
    ("DOTDOT",   r"\.\."),
    ("PLUS",     r"\+"),
    ("MINUS",    r"-"),
    ("POW",      r"\^"),
    ("STAR",     r"\*"),
    ("SLASH",    r"/"),
    ("PERCENT",  r"%"),
    ("LPAREN",   r"\("),
    ("RPAREN",   r"\)"),
    ("LBRACE",   r"\{"),
    ("RBRACE",   r"\}"),
    ("LBRACK",   r"\["),
    ("RBRACK",   r"\]"),
    ("COMMA",    r","),
    ("COLON",    r":"),
    ("EQ",       r"="),
    ("LT",       r"<"),
    ("GT",       r">"),
    ("BANG",     r"!"),
    ("NEWLINE",  r"\n"),
    ("SKIP",     r"[ \t\r]+"),
    ("COMMENT",  r"\#[^\n]*"),
    ("MISMATCH", r"."),
]

MASTER_RE = re.compile("|".join(f"(?P<{name}>{pat})" for name, pat in TOKEN_SPEC))


def lex(source: str) -> List[Token]:
    tokens: List[Token] = []
    line = 1
    col = 1
    # autocorrect keywords in raw identifier stream by checking unknown words later;
    # but we can also correct obvious keyword typos here.
    for m in MASTER_RE.finditer(source):
        kind = m.lastgroup
        value = m.group()
        if kind == "NUMBER":
            tok_val: Any = float(value) if "." in value else int(value)
            tokens.append(Token("NUMBER", tok_val, line, col))
        elif kind == "STRING":
            s = bytes(value[1:-1], "utf-8").decode("unicode_escape")
            tokens.append(Token("STRING", s, line, col))
        elif kind == "ID":
            # keyword autocorrect
            if value not in KEYWORDS:
                # Only attempt correction if it looks close to a keyword
                fixed = AUTOCORRECT.resolve(value, list(KEYWORDS)) if _looks_like_keyword(value) else None
                if fixed:
                    value = fixed
            if value in KEYWORDS:
                if value in ("true", "false"):
                    tokens.append(Token("BOOL", value == "true", line, col))
                elif value == "null":
                    tokens.append(Token("NULL", None, line, col))
                elif value in ("and", "or", "not"):
                    tokens.append(Token(value.upper(), value, line, col))
                else:
                    tokens.append(Token(value.upper(), value, line, col))
            else:
                tokens.append(Token("ID", value, line, col))
        elif kind == "NEWLINE":
            tokens.append(Token("NEWLINE", "\n", line, col))
            line += 1
            col = 1
            continue
        elif kind in ("SKIP", "COMMENT"):
            pass
        elif kind == "MISMATCH":
            raise SyntaxError(f"Unexpected character {value!r} at line {line}, col {col}")
        else:
            tokens.append(Token(kind, value, line, col))
        col += len(value)
    tokens.append(Token("EOF", None, line, col))
    return tokens


def _looks_like_keyword(name: str) -> bool:
    # Heuristic: only try to autocorrect to a keyword if it's within edit distance 1-2
    # and not a plausible variable name (short or very close to a keyword).
    for kw in KEYWORDS:
        d = levenshtein(name, kw)
        if d <= 2 and len(name) >= 2:
            # avoid correcting common short var names like 'i', 'n', 'x'
            if len(name) <= 3 and d == 2:
                continue
            return True
    return False

# -----------------------------
# Parser / AST
# -----------------------------

class Node:
    pass


@dataclass
class Number(Node):
    value: Any


@dataclass
class String(Node):
    value: str


@dataclass
class Bool(Node):
    value: bool


@dataclass
class Null(Node):
    pass


@dataclass
class Var(Node):
    name: str
    line: int = 0
    col: int = 0


@dataclass
class Assign(Node):
    name: str
    value: Node
    declare: bool = False


@dataclass
class BinOp(Node):
    left: Node
    op: str
    right: Node


@dataclass
class UnaryOp(Node):
    op: str
    expr: Node


@dataclass
class Call(Node):
    func: Node
    args: List[Node]
    line: int = 0
    col: int = 0


@dataclass
class ListLiteral(Node):
    items: List[Node]


@dataclass
class Index(Node):
    target: Node
    index: Node


@dataclass
class DictLiteral(Node):
    pairs: List[Tuple[Node, Node]]


@dataclass
class Block(Node):
    statements: List[Node]


@dataclass
class If(Node):
    cond: Node
    then_block: Block
    else_block: Optional[Block]


@dataclass
class While(Node):
    cond: Node
    body: Block


@dataclass
class For(Node):
    var: str
    iterable: Node
    body: Block


@dataclass
class FnDef(Node):
    name: str
    params: List[str]
    body: Block


@dataclass
class Return(Node):
    value: Optional[Node]


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class Print(Node):
    args: List[Node]


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    def peek(self, offset: int = 0) -> Token:
        i = self.pos + offset
        if i >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[i]

    def at(self, *types: str) -> bool:
        return self.peek().type in types

    def advance(self) -> Token:
        tok = self.peek()
        if tok.type != "EOF":
            self.pos += 1
        return tok

    def eat(self, typ: str) -> Token:
        tok = self.peek()
        if tok.type != typ:
            raise SyntaxError(f"Expected {typ} but got {tok.type} ({tok.value!r}) at line {tok.line}, col {tok.col}")
        return self.advance()

    def skip_newlines(self) -> None:
        while self.at("NEWLINE"):
            self.advance()

    def parse(self) -> Block:
        stmts: List[Node] = []
        self.skip_newlines()
        while not self.at("EOF"):
            stmts.append(self.statement())
            self.skip_newlines()
        return Block(stmts)

    def statement(self) -> Node:
        if self.at("LET"):
            return self.let_stmt()
        if self.at("FN"):
            return self.fn_def()
        if self.at("IF"):
            return self.if_stmt()
        if self.at("WHILE"):
            return self.while_stmt()
        if self.at("FOR"):
            return self.for_stmt()
        if self.at("RETURN"):
            self.advance()
            if self.at("NEWLINE", "EOF", "RBRACE"):
                return Return(None)
            return Return(self.expr())
        if self.at("BREAK"):
            self.advance()
            return Break()
        if self.at("CONTINUE"):
            self.advance()
            return Continue()
        if self.at("PRINT"):
            return self.print_stmt()
        # assignment or expression
        if self.at("ID") and self.peek(1).type == "EQ":
            name = self.advance().value
            self.eat("EQ")
            return Assign(name, self.expr(), declare=False)
        node = self.expr()
        return node

    def let_stmt(self) -> Node:
        self.eat("LET")
        name = self.eat("ID").value
        self.eat("EQ")
        return Assign(name, self.expr(), declare=True)

    def fn_def(self) -> Node:
        self.eat("FN")
        name = self.eat("ID").value
        self.eat("LPAREN")
        params: List[str] = []
        if not self.at("RPAREN"):
            params.append(self.eat("ID").value)
            while self.at("COMMA"):
                self.advance()
                if self.at("RPAREN"):
                    break
                params.append(self.eat("ID").value)
        self.eat("RPAREN")
        body = self.block()
        return FnDef(name, params, body)

    def block(self) -> Block:
        self.skip_newlines()
        self.eat("LBRACE")
        stmts: List[Node] = []
        self.skip_newlines()
        while not self.at("RBRACE", "EOF"):
            stmts.append(self.statement())
            self.skip_newlines()
        self.eat("RBRACE")
        return Block(stmts)

    def if_stmt(self) -> Node:
        self.eat("IF")
        cond = self.expr()
        then_block = self.block()
        self.skip_newlines()
        else_block = None
        if self.at("ELSE"):
            self.advance()
            if self.at("IF"):
                else_block = Block([self.if_stmt()])
            else:
                else_block = self.block()
        return If(cond, then_block, else_block)

    def while_stmt(self) -> Node:
        self.eat("WHILE")
        cond = self.expr()
        body = self.block()
        return While(cond, body)

    def for_stmt(self) -> Node:
        self.eat("FOR")
        var = self.eat("ID").value
        self.eat("IN")
        iterable = self.expr()
        body = self.block()
        return For(var, iterable, body)

    def print_stmt(self) -> Node:
        self.eat("PRINT")
        # support print(x) or print x
        if self.at("LPAREN"):
            # Could be a normal call-style print; parse as call args but return Print node
            self.advance()
            args: List[Node] = []
            if not self.at("RPAREN"):
                args.append(self.expr())
                while self.at("COMMA"):
                    self.advance()
                    if self.at("RPAREN"):
                        break
                    args.append(self.expr())
            self.eat("RPAREN")
            return Print(args)
        # space form
        args = [self.expr()]
        while self.at("COMMA"):
            self.advance()
            args.append(self.expr())
        return Print(args)

    def expr(self) -> Node:
        return self.or_expr()

    def or_expr(self) -> Node:
        node = self.and_expr()
        while self.at("OR"):
            op = self.advance().value
            node = BinOp(node, "or", self.and_expr())
        return node

    def and_expr(self) -> Node:
        node = self.not_expr()
        while self.at("AND"):
            op = self.advance().value
            node = BinOp(node, "and", self.not_expr())
        return node

    def not_expr(self) -> Node:
        if self.at("NOT", "BANG"):
            op = self.advance().type
            return UnaryOp("not", self.not_expr())
        return self.comparison()

    def comparison(self) -> Node:
        node = self.range_expr()
        while self.at("EQEQ", "NEQ", "LT", "GT", "LTE", "GTE"):
            op = self.advance().type
            node = BinOp(node, op, self.range_expr())
        return node

    def range_expr(self) -> Node:
        node = self.additive()
        if self.at("DOTDOT"):
            self.advance()
            node = BinOp(node, "RANGE", self.additive())
        return node

    def additive(self) -> Node:
        node = self.multiplicative()
        while self.at("PLUS", "MINUS"):
            op = self.advance().type
            node = BinOp(node, op, self.multiplicative())
        return node

    def multiplicative(self) -> Node:
        node = self.power()
        while self.at("STAR", "SLASH", "PERCENT"):
            op = self.advance().type
            node = BinOp(node, op, self.power())
        return node

    def power(self) -> Node:
        node = self.unary()
        if self.at("POW"):
            op = self.advance().type
            # right-associative
            node = BinOp(node, op, self.power())
        return node

    def unary(self) -> Node:
        if self.at("MINUS"):
            self.advance()
            return UnaryOp("-", self.unary())
        if self.at("PLUS"):
            self.advance()
            return UnaryOp("+", self.unary())
        return self.postfix()

    def postfix(self) -> Node:
        node = self.primary()
        while True:
            if self.at("LPAREN"):
                self.advance()
                args: List[Node] = []
                if not self.at("RPAREN"):
                    args.append(self.expr())
                    while self.at("COMMA"):
                        self.advance()
                        if self.at("RPAREN"):
                            break
                        args.append(self.expr())
                rp = self.eat("RPAREN")
                node = Call(node, args, line=rp.line, col=rp.col)
            elif self.at("LBRACK"):
                self.advance()
                idx = self.expr()
                self.eat("RBRACK")
                node = Index(node, idx)
            else:
                break
        return node

    def primary(self) -> Node:
        tok = self.peek()
        if self.at("NUMBER"):
            self.advance()
            return Number(tok.value)
        if self.at("STRING"):
            self.advance()
            return String(tok.value)
        if self.at("BOOL"):
            self.advance()
            return Bool(tok.value)
        if self.at("NULL"):
            self.advance()
            return Null()
        if self.at("ID"):
            self.advance()
            return Var(tok.value, line=tok.line, col=tok.col)
        if self.at("LPAREN"):
            self.advance()
            node = self.expr()
            self.eat("RPAREN")
            return node
        if self.at("LBRACK"):
            return self.list_literal()
        if self.at("LBRACE"):
            return self.dict_literal()
        raise SyntaxError(f"Unexpected token {tok.type} ({tok.value!r}) at line {tok.line}, col {tok.col}")

    def list_literal(self) -> Node:
        self.eat("LBRACK")
        items: List[Node] = []
        self.skip_newlines()
        if not self.at("RBRACK"):
            items.append(self.expr())
            self.skip_newlines()
            while self.at("COMMA"):
                self.advance()
                self.skip_newlines()
                if self.at("RBRACK"):
                    break
                items.append(self.expr())
                self.skip_newlines()
        self.eat("RBRACK")
        return ListLiteral(items)

    def dict_literal(self) -> Node:
        self.eat("LBRACE")
        pairs: List[Tuple[Node, Node]] = []
        self.skip_newlines()
        if not self.at("RBRACE"):
            pairs.append(self.dict_pair())
            self.skip_newlines()
            while self.at("COMMA"):
                self.advance()
                self.skip_newlines()
                if self.at("RBRACE"):
                    break
                pairs.append(self.dict_pair())
                self.skip_newlines()
        self.eat("RBRACE")
        return DictLiteral(pairs)

    def dict_pair(self) -> Tuple[Node, Node]:
        # allow key: value where key is ID or string or expr
        if self.at("ID") and self.peek(1).type == "COLON":
            key_tok = self.advance()
            key: Node = String(key_tok.value)
            self.eat("COLON")
            val = self.expr()
            return key, val
        key = self.expr()
        self.eat("COLON")
        val = self.expr()
        return key, val

# -----------------------------
# Runtime
# -----------------------------

class ReturnSignal(Exception):
    def __init__(self, value: Any):
        self.value = value


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class Environment:
    def __init__(self, parent: Optional[Environment] = None):
        self.values: Dict[str, Any] = {}
        self.parent = parent

    def get(self, name: str) -> Any:
        if name in self.values:
            return self.values[name]
        if self.parent:
            return self.parent.get(name)
        # autocorrect
        candidates = list(self.all_names())
        fixed = AUTOCORRECT.resolve(name, candidates)
        if fixed and fixed in self.all_names_map():
            return self.all_names_map()[fixed]
        # one more pass: case-insensitive
        for k, v in self.all_names_map().items():
            if k.lower() == name.lower():
                AUTOCORRECT.notes.append(f"[autocorrect] '{name}' -> '{k}'")
                return v
        raise NameError(f"Undefined name '{name}'. {self._suggest_msg(name, candidates)}")

    def _suggest_msg(self, name: str, candidates: List[str]) -> str:
        sugg = AUTOCORRECT.suggest(name, candidates)
        if sugg:
            return "Did you mean: " + ", ".join(sugg) + "?"
        return ""

    def set(self, name: str, value: Any, declare: bool = False) -> None:
        if declare:
            self.values[name] = value
            return
        if name in self.values:
            self.values[name] = value
            return
        if self.parent and self.parent.has(name):
            self.parent.set(name, value, declare=False)
            return
        # autocorrect assignment to existing name
        candidates = list(self.all_names())
        fixed = AUTOCORRECT.resolve(name, candidates)
        if fixed:
            target = self._find_env(fixed)
            if target is not None:
                target.values[fixed] = value
                return
        self.values[name] = value

    def define(self, name: str, value: Any) -> None:
        self.values[name] = value

    def has(self, name: str) -> bool:
        if name in self.values:
            return True
        return self.parent.has(name) if self.parent else False

    def _find_env(self, name: str) -> Optional[Environment]:
        if name in self.values:
            return self
        if self.parent:
            return self.parent._find_env(name)
        return None

    def all_names(self) -> List[str]:
        names = set(self.values.keys())
        if self.parent:
            names.update(self.parent.all_names())
        return list(names)

    def all_names_map(self) -> Dict[str, Any]:
        m: Dict[str, Any] = {}
        if self.parent:
            m.update(self.parent.all_names_map())
        m.update(self.values)
        return m


@dataclass
class NovaFunction:
    name: str
    params: List[str]
    body: Block
    closure: Environment

    def __repr__(self) -> str:
        return f"<fn {self.name}({', '.join(self.params)})>"


class Interpreter:
    def __init__(self):
        self.global_env = Environment()
        self.autocorrect = AUTOCORRECT
        self._install_builtins()

    def _install_builtins(self) -> None:
        g = self.global_env
        # constants
        g.define("pi", math.pi)
        g.define("PI", math.pi)
        g.define("e", math.e)
        g.define("E", math.e)
        g.define("tau", math.tau)
        g.define("inf", math.inf)

        # basic
        def _num(x: Any) -> float:
            if isinstance(x, bool):
                return float(int(x))
            if isinstance(x, (int, float)):
                return float(x)
            raise TypeError(f"Expected a number, got {type(x).__name__}")

        def _wrap1(fn: Callable[[float], float]) -> Callable:
            def inner(x: Any) -> Any:
                r = fn(_num(x))
                return int(r) if isinstance(r, float) and r.is_integer() else r
            return inner

        def _wrap2(fn: Callable[[float, float], float]) -> Callable:
            def inner(x: Any, y: Any) -> Any:
                r = fn(_num(x), _num(y))
                return int(r) if isinstance(r, float) and r.is_integer() else r
            return inner

        g.define("abs", _wrap1(abs))
        g.define("sqrt", _wrap1(math.sqrt))
        g.define("cbrt", _wrap1(lambda x: x ** (1 / 3) if x >= 0 else -((-x) ** (1 / 3))))
        g.define("sin", _wrap1(math.sin))
        g.define("cos", _wrap1(math.cos))
        g.define("tan", _wrap1(math.tan))
        g.define("asin", _wrap1(math.asin))
        g.define("acos", _wrap1(math.acos))
        g.define("atan", _wrap1(math.atan))
        g.define("atan2", _wrap2(math.atan2))
        g.define("sinh", _wrap1(math.sinh))
        g.define("cosh", _wrap1(math.cosh))
        g.define("tanh", _wrap1(math.tanh))
        g.define("ln", _wrap1(math.log))
        g.define("log2", _wrap1(math.log2))
        g.define("log10", _wrap1(math.log10))
        g.define("log", lambda x, base=10: math.log(_num(x), _num(base)))
        g.define("exp", _wrap1(math.exp))
        g.define("floor", _wrap1(math.floor))
        g.define("ceil", _wrap1(math.ceil))
        g.define("round", lambda x, n=0: round(_num(x), int(n)))
        g.define("trunc", _wrap1(math.trunc))
        g.define("degrees", _wrap1(math.degrees))
        g.define("radians", _wrap1(math.radians))
        g.define("sign", _wrap1(lambda x: (1 if x > 0 else -1 if x < 0 else 0)))
        g.define("pow", _wrap2(math.pow))
        g.define("min", lambda *args: min(_flatten_args(args)))
        g.define("max", lambda *args: max(_flatten_args(args)))
        g.define("sum", lambda *args: sum(_flatten_args(args)))
        g.define("len", lambda x: len(x))
        g.define("type", lambda x: type(x).__name__)
        g.define("str", lambda x: _stringify(x))
        g.define("num", lambda x: float(x) if "." in str(x) else int(float(x)))
        g.define("bool", lambda x: bool(x))
        g.define("push", _builtin_push)
        g.define("pop", lambda xs: xs.pop())
        g.define("range", lambda *a: list(range(*[int(x) for x in a])))
        g.define("map", lambda fn, xs: [self._call(fn, [x]) for x in xs])
        g.define("filter", lambda fn, xs: [x for x in xs if self._call(fn, [x])])
        g.define("join", lambda xs, sep="": str(sep).join(_stringify(x) for x in xs))
        g.define("split", lambda s, sep=None: str(s).split(sep))
        g.define("keys", lambda d: list(d.keys()))
        g.define("values", lambda d: list(d.values()))

        # 1st grade to college math helpers
        g.define("factorial", lambda n: math.factorial(int(n)))
        g.define("gcd", lambda a, b: math.gcd(int(a), int(b)))
        g.define("lcm", lambda a, b: abs(int(a) * int(b)) // math.gcd(int(a), int(b)) if a or b else 0)
        g.define("nCr", lambda n, r: math.comb(int(n), int(r)))
        g.define("nPr", lambda n, r: math.perm(int(n), int(r)))
        g.define("mean", lambda *args: _mean(_flatten_args(args)))
        g.define("average", lambda *args: _mean(_flatten_args(args)))
        g.define("median", lambda *args: _median(_flatten_args(args)))
        g.define("stddev", lambda *args: _stddev(_flatten_args(args)))
        g.define("variance", lambda *args: _variance(_flatten_args(args)))
        g.define("hypot", lambda a, b: math.hypot(_num(a), _num(b)))
        g.define("distance", lambda x1, y1, x2, y2: math.hypot(_num(x2) - _num(x1), _num(y2) - _num(y1)))
        g.define("quadratic", _quadratic)
        g.define("slope", lambda x1, y1, x2, y2: (_num(y2) - _num(y1)) / (_num(x2) - _num(x1)))
        g.define("area_circle", lambda r: math.pi * _num(r) ** 2)
        g.define("area_rect", lambda w, h: _num(w) * _num(h))
        g.define("area_triangle", lambda b, h: 0.5 * _num(b) * _num(h))
        g.define("perimeter_rect", lambda w, h: 2 * (_num(w) + _num(h)))
        g.define("circumference", lambda r: 2 * math.pi * _num(r))
        g.define("pythag", lambda a, b: math.hypot(_num(a), _num(b)))
        g.define("percent", lambda part, whole: (_num(part) / _num(whole)) * 100)
        g.define("clamp", lambda x, lo, hi: max(_num(lo), min(_num(hi), _num(x))))

        # equation / calculus / nvars
        g.define("solve", _solve_equation)
        g.define("solve_system", _solve_system)
        g.define("calc", _calc_expression)
        g.define("derivative", _derivative)
        g.define("integral", _integral)
        g.define("simplify_num", lambda expr, vars=None: _calc_expression(expr, vars or {}))
        g.define("linspace", lambda start, stop, n=10: _linspace(_num(start), _num(stop), int(n)))

    # ---- evaluation ----

    def run(self, source: str, filename: str = "<input>") -> Any:
        tokens = lex(source)
        parser = Parser(tokens)
        tree = parser.parse()
        result = self.eval_block(tree, self.global_env)
        return result

    def eval(self, node: Node, env: Environment) -> Any:
        if isinstance(node, Number):
            return node.value
        if isinstance(node, String):
            return node.value
        if isinstance(node, Bool):
            return node.value
        if isinstance(node, Null):
            return None
        if isinstance(node, Var):
            return env.get(node.name)
        if isinstance(node, Assign):
            val = self.eval(node.value, env)
            env.set(node.name, val, declare=node.declare)
            return val
        if isinstance(node, BinOp):
            return self.eval_binop(node, env)
        if isinstance(node, UnaryOp):
            return self.eval_unary(node, env)
        if isinstance(node, ListLiteral):
            return [self.eval(x, env) for x in node.items]
        if isinstance(node, DictLiteral):
            return {self.eval(k, env): self.eval(v, env) for k, v in node.pairs}
        if isinstance(node, Index):
            target = self.eval(node.target, env)
            idx = self.eval(node.index, env)
            if isinstance(target, (list, str)):
                return target[int(idx)]
            if isinstance(target, dict):
                return target[idx]
            raise TypeError(f"Cannot index {type(target).__name__}")
        if isinstance(node, Call):
            func = self.eval(node.func, env)
            args = [self.eval(a, env) for a in node.args]
            return self._call(func, args)
        if isinstance(node, Block):
            return self.eval_block(node, Environment(env))
        if isinstance(node, If):
            cond = self.eval(node.cond, env)
            if _truthy(cond):
                return self.eval_block(node.then_block, Environment(env))
            elif node.else_block:
                return self.eval_block(node.else_block, Environment(env))
            return None
        if isinstance(node, While):
            result = None
            while _truthy(self.eval(node.cond, env)):
                try:
                    result = self.eval_block(node.body, Environment(env))
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
            return result
        if isinstance(node, For):
            iterable = self.eval(node.iterable, env)
            result = None
            for item in iterable:
                loop_env = Environment(env)
                loop_env.define(node.var, item)
                try:
                    result = self.eval_block(node.body, loop_env)
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
            return result
        if isinstance(node, FnDef):
            fn = NovaFunction(node.name, node.params, node.body, env)
            env.define(node.name, fn)
            return fn
        if isinstance(node, Return):
            value = self.eval(node.value, env) if node.value is not None else None
            raise ReturnSignal(value)
        if isinstance(node, Break):
            raise BreakSignal()
        if isinstance(node, Continue):
            raise ContinueSignal()
        if isinstance(node, Print):
            vals = [self.eval(a, env) for a in node.args]
            print(*[_stringify(v) for v in vals])
            return None
        raise RuntimeError(f"Unknown node type: {type(node).__name__}")

    def eval_block(self, block: Block, env: Environment) -> Any:
        result = None
        for stmt in block.statements:
            result = self.eval(stmt, env)
        return result

    def eval_binop(self, node: BinOp, env: Environment) -> Any:
        op = node.op
        if op == "or":
            left = self.eval(node.left, env)
            return left if _truthy(left) else self.eval(node.right, env)
        if op == "and":
            left = self.eval(node.left, env)
            return self.eval(node.right, env) if _truthy(left) else left
        left = self.eval(node.left, env)
        right = self.eval(node.right, env)
        if op == "PLUS":
            if isinstance(left, str) or isinstance(right, str):
                return _stringify(left) + _stringify(right)
            return left + right
        if op == "MINUS":
            return left - right
        if op == "STAR":
            return left * right
        if op == "SLASH":
            return left / right
        if op == "PERCENT":
            return left % right
        if op == "POW":
            return left ** right
        if op == "EQEQ":
            return left == right
        if op == "NEQ":
            return left != right
        if op == "LT":
            return left < right
        if op == "GT":
            return left > right
        if op == "LTE":
            return left <= right
        if op == "GTE":
            return left >= right
        if op == "RANGE":
            return list(range(int(left), int(right) + 1))
        raise RuntimeError(f"Unknown operator {op}")

    def eval_unary(self, node: UnaryOp, env: Environment) -> Any:
        val = self.eval(node.expr, env)
        if node.op == "-":
            return -val
        if node.op == "+":
            return +val
        if node.op == "not":
            return not _truthy(val)
        raise RuntimeError(f"Unknown unary operator {node.op}")

    def _call(self, func: Any, args: List[Any]) -> Any:
        if isinstance(func, NovaFunction):
            if len(args) != len(func.params):
                raise TypeError(f"{func.name}() expects {len(func.params)} args, got {len(args)}")
            local = Environment(func.closure)
            for name, val in zip(func.params, args):
                local.define(name, val)
            try:
                self.eval_block(func.body, local)
            except ReturnSignal as rs:
                return rs.value
            return None
        if callable(func):
            return func(*args)
        raise TypeError(f"'{func}' is not callable")


# -----------------------------
# Helpers & math solvers
# -----------------------------

def _truthy(v: Any) -> bool:
    if v is None or v is False:
        return False
    if v == 0 or v == "" or v == [] or v == {}:
        return False
    return True


def _stringify(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_stringify(x) for x in v) + "]"
    if isinstance(v, dict):
        items = ", ".join(f"{_stringify(k)}: {_stringify(val)}" for k, val in v.items())
        return "{" + items + "}"
    return str(v)


def _flatten_args(args: Tuple[Any, ...]) -> List[float]:
    out: List[float] = []
    for a in args:
        if isinstance(a, list):
            out.extend(float(x) for x in a)
        else:
            out.append(float(a))
    return out


def _builtin_push(xs: list, val: Any) -> list:
    xs.append(val)
    return xs


def _mean(xs: List[float]) -> float:
    if not xs:
        raise ValueError("mean() needs at least one value")
    return sum(xs) / len(xs)


def _median(xs: List[float]) -> float:
    if not xs:
        raise ValueError("median() needs at least one value")
    s = sorted(xs)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return (s[mid - 1] + s[mid]) / 2


def _variance(xs: List[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    return sum((x - m) ** 2 for x in xs) / (len(xs) - 1)


def _stddev(xs: List[float]) -> float:
    return math.sqrt(_variance(xs))


def _quadratic(a: float, b: float, c: float) -> Any:
    a, b, c = float(a), float(b), float(c)
    if a == 0:
        if b == 0:
            return None
        return [-c / b]
    disc = b * b - 4 * a * c
    if disc > 0:
        r1 = (-b + math.sqrt(disc)) / (2 * a)
        r2 = (-b - math.sqrt(disc)) / (2 * a)
        return [r1, r2]
    if disc == 0:
        return [-b / (2 * a)]
    real = -b / (2 * a)
    imag = math.sqrt(-disc) / (2 * a)
    return [complex(real, imag), complex(real, -imag)]


def _linspace(start: float, stop: float, n: int) -> List[float]:
    if n <= 1:
        return [start]
    step = (stop - start) / (n - 1)
    return [start + i * step for i in range(n)]


# ---- Safe math expression evaluator for solve/calc/derivative/integral ----

_SAFE_MATH_NAMES = {
    "abs": abs, "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan, "atan2": math.atan2,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "ln": math.log, "log": math.log, "log2": math.log2, "log10": math.log10,
    "exp": math.exp, "floor": math.floor, "ceil": math.ceil, "round": round,
    "pi": math.pi, "e": math.e, "E": math.e, "tau": math.tau,
    "pow": pow, "min": min, "max": max, "factorial": math.factorial,
}

_EXPR_TOKEN_RE = re.compile(
    r"\d+(?:\.\d+)?|[A-Za-z_][A-Za-z_0-9]*|\*\*|==|!=|<=|>=|[+\-*/^%(),=<>]"
)


def _normalize_expr(expr: str) -> str:
    # allow ^ for power
    expr = expr.replace("^", "**")
    # allow common implicit notations like 2x -> 2*x (only when safe)
    # handle number followed by letter/paren
    expr = re.sub(r"(\d)([A-Za-z_(])", r"\1*\2", expr)
    # handle )(
    expr = re.sub(r"\)(\()", r")*\1", expr)
    # handle )letter
    expr = re.sub(r"\)([A-Za-z_])", r")*\1", expr)
    return expr


def _safe_eval_expr(expr: str, variables: Dict[str, float]) -> float:
    expr = _normalize_expr(expr)
    tokens = _EXPR_TOKEN_RE.findall(expr)
    rebuilt = "".join(tokens)
    # Validate identifiers
    names = re.findall(r"[A-Za-z_][A-Za-z_0-9]*", rebuilt)
    allowed = set(_SAFE_MATH_NAMES.keys()) | set(variables.keys())
    for name in names:
        if name not in allowed:
            # try autocorrect
            fixed = AUTOCORRECT.resolve(name, list(allowed))
            if fixed:
                rebuilt = re.sub(rf"\b{re.escape(name)}\b", fixed, rebuilt)
                continue
            raise NameError(f"Unknown name '{name}' in expression. Allowed: variables + math functions.")
    env = dict(_SAFE_MATH_NAMES)
    env.update({k: float(v) for k, v in variables.items()})
    # no builtins
    try:
        val = eval(rebuilt, {"__builtins__": {}}, env)  # noqa: S307 - controlled input
    except ZeroDivisionError:
        return float("inf")
    except Exception as ex:
        raise ValueError(f"Could not evaluate expression '{expr}': {ex}") from ex
    if isinstance(val, complex):
        return val
    return float(val)


def _calc_expression(expr: str, vars_map: Any = None) -> Any:
    """Evaluate a math expression with named variables.
    calc("a^2 + b^2", {a: 3, b: 4}) -> 25
    """
    if vars_map is None:
        vars_map = {}
    if not isinstance(vars_map, dict):
        raise TypeError("calc(expr, vars) expects vars as a dict/map, e.g. {x: 2, y: 3}")
    variables = {str(k): float(v) for k, v in vars_map.items()}
    result = _safe_eval_expr(str(expr), variables)
    if isinstance(result, float) and result.is_integer():
        return int(result)
    return result


def _solve_equation(equation: str, var: str = "x", guess: float = 1.0, lo: float = -1000.0, hi: float = 1000.0, vars_map: Any = None) -> Any:
    """Solve an equation for a variable.
    Supports forms like:
      "2*x + 7 = 19"
      "x^2 - 5*x + 6 = 0"
      "2*x + 3*y = 10" with vars_map {"y": 2}  (nvars: provide known values)
    For single-variable equations uses numeric solving (Newton then bisection fallback).
    """
    eq = str(equation).strip()
    if "=" in eq:
        left, right = eq.split("=", 1)
    else:
        # treat as expr = 0
        left, right = eq, "0"
    var = str(var).strip()
    known: Dict[str, float] = {}
    if isinstance(vars_map, dict):
        known = {str(k): float(v) for k, v in vars_map.items()}

    def f(x: float) -> float:
        try:
            env = dict(known)
            env[var] = x
            lv = _safe_eval_expr(left, env)
            rv = _safe_eval_expr(right, env)
            val = float(lv) - float(rv)
            return val
        except Exception:
            return float("nan")

    # Newton-Raphson
    x = float(guess)
    for _ in range(80):
        fx = f(x)
        if math.isnan(fx) or math.isinf(fx):
            break
        if abs(fx) < 1e-9:
            return _clean_num(x)
        # derivative
        h = 1e-6
        d = (f(x + h) - f(x - h)) / (2 * h)
        if d == 0 or math.isnan(d):
            break
        x2 = x - fx / d
        if abs(x2 - x) < 1e-10:
            return _clean_num(x2)
        x = x2

    # Bisection fallback: scan for sign change
    # try to find bracket
    brackets = []
    points = _linspace(float(lo), float(hi), 400)
    prev_x = points[0]
    prev_f = f(prev_x)
    for px in points[1:]:
        fx = f(px)
        if not math.isnan(prev_f) and not math.isnan(fx):
            if prev_f == 0:
                return _clean_num(prev_x)
            if prev_f * fx < 0:
                brackets.append((prev_x, px))
        prev_x, prev_f = px, fx

    if not brackets:
        # try common guesses
        for g0 in [0, 1, -1, 2, -2, 10, -10, 0.5, -0.5]:
            x = float(g0)
            ok = True
            for _ in range(80):
                fx = f(x)
                if math.isnan(fx) or math.isinf(fx):
                    ok = False
                    break
                if abs(fx) < 1e-9:
                    return _clean_num(x)
                h = 1e-6
                d = (f(x + h) - f(x - h)) / (2 * h)
                if d == 0 or math.isnan(d):
                    ok = False
                    break
                x2 = x - fx / d
                if abs(x2 - x) < 1e-10:
                    return _clean_num(x2)
                x = x2
        raise ValueError(f"Could not solve equation for '{var}'. Try a different guess or bounds.")

    # solve all brackets (unique roots)
    roots: List[float] = []
    for a, b in brackets:
        root = _bisection(f, a, b)
        if root is not None:
            if not any(abs(root - r) < 1e-5 for r in roots):
                roots.append(root)
    if not roots:
        raise ValueError(f"Could not solve equation for '{var}'.")
    roots = [_clean_num(r) for r in roots]
    if len(roots) == 1:
        return roots[0]
    return roots


def _bisection(f: Callable[[float], float], a: float, b: float) -> Optional[float]:
    fa, fb = f(a), f(b)
    if math.isnan(fa) or math.isnan(fb):
        return None
    if fa == 0:
        return a
    if fb == 0:
        return b
    if fa * fb > 0:
        return None
    for _ in range(120):
        mid = (a + b) / 2
        fm = f(mid)
        if math.isnan(fm):
            return None
        if abs(fm) < 1e-10 or (b - a) / 2 < 1e-10:
            return mid
        if fa * fm < 0:
            b, fb = mid, fm
        else:
            a, fa = mid, fm
    return (a + b) / 2


def _clean_num(x: float) -> Any:
    if isinstance(x, complex):
        return x
    if isinstance(x, float):
        # snap near-integers
        r = round(x)
        if abs(x - r) < 1e-9:
            return int(r)
        return round(x, 10)
    return x


def _derivative(expr: str, var: str = "x", at: float = 0.0, h: float = 1e-5) -> float:
    """Numeric derivative of expression with respect to var at a point."""
    var = str(var)
    at = float(at)

    def f(x: float) -> float:
        return float(_safe_eval_expr(str(expr), {var: x}))

    # central difference
    val = (f(at + h) - f(at - h)) / (2 * h)
    # improve with smaller h
    h2 = h / 10
    val2 = (f(at + h2) - f(at - h2)) / (2 * h2)
    result = (4 * val2 - val) / 3  # Richardson extrapolation
    return _clean_num(result)


def _integral(expr: str, var: str = "x", a: float = 0.0, b: float = 1.0, n: int = 1000) -> float:
    """Numeric definite integral using Simpson's rule."""
    var = str(var)
    a, b = float(a), float(b)
    n = int(n)
    if n % 2 == 1:
        n += 1

    def f(x: float) -> float:
        return float(_safe_eval_expr(str(expr), {var: x}))

    h = (b - a) / n
    s = f(a) + f(b)
    for i in range(1, n):
        x = a + i * h
        s += (4 if i % 2 == 1 else 2) * f(x)
    result = s * h / 3
    return _clean_num(result)


def _solve_system(equations: Any, vars_list: Any, guesses: Any = None) -> Any:
    """Solve a system of equations for n variables numerically (Newton's method).
    solve_system(["2*x + y = 10", "x - y = 1"], ["x", "y"]) -> {x: ..., y: ...}
    """
    if not isinstance(equations, list) or not isinstance(vars_list, list):
        raise TypeError("solve_system(equations, vars) expects two lists")
    eqs = [str(e) for e in equations]
    names = [str(v) for v in vars_list]
    n = len(names)
    if len(eqs) != n:
        raise ValueError("Number of equations must match number of variables")
    if guesses is None:
        x = [0.0] * n
    else:
        x = [float(g) for g in guesses]
        if len(x) != n:
            raise ValueError("guesses must match number of variables")

    def residual(xv: List[float]) -> List[float]:
        env = {names[i]: xv[i] for i in range(n)}
        res = []
        for eq in eqs:
            if "=" in eq:
                left, right = eq.split("=", 1)
            else:
                left, right = eq, "0"
            res.append(float(_safe_eval_expr(left, env)) - float(_safe_eval_expr(right, env)))
        return res

    # Newton with numeric Jacobian
    for _ in range(120):
        r = residual(x)
        if max(abs(v) for v in r) < 1e-9:
            return {names[i]: _clean_num(x[i]) for i in range(n)}
        # Jacobian
        J = [[0.0] * n for _ in range(n)]
        eps = 1e-6
        for j in range(n):
            x1 = list(x)
            x2 = list(x)
            x1[j] += eps
            x2[j] -= eps
            r1 = residual(x1)
            r2 = residual(x2)
            for i in range(n):
                J[i][j] = (r1[i] - r2[i]) / (2 * eps)
        # solve J * delta = -r (Gaussian elimination)
        delta = _gauss_solve(J, [-v for v in r])
        if delta is None:
            break
        x = [x[i] + delta[i] for i in range(n)]
        if max(abs(d) for d in delta) < 1e-10:
            return {names[i]: _clean_num(x[i]) for i in range(n)}
    # final check
    r = residual(x)
    if max(abs(v) for v in r) < 1e-6:
        return {names[i]: _clean_num(x[i]) for i in range(n)}
    raise ValueError("Could not solve system. Try different initial guesses.")


def _gauss_solve(A: List[List[float]], b: List[float]) -> Optional[List[float]]:
    n = len(b)
    # augment
    M = [A[i][:] + [b[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[pivot][col]) < 1e-12:
            return None
        M[col], M[pivot] = M[pivot], M[col]
        for row in range(n):
            if row == col:
                continue
            factor = M[row][col] / M[col][col]
            if factor == 0:
                continue
            for k in range(col, n + 1):
                M[row][k] -= factor * M[col][k]
    return [M[i][n] / M[i][i] for i in range(n)]
# -----------------------------
# CLI / REPL
# -----------------------------

BANNER = r"""
NovaLang (nova) - a tiny language for math + general coding
Type 'help' for help, 'examples' for demos, 'exit' to quit.
Autocorrect: ON (typos in names/keywords are auto-fixed when possible)
""".strip()


HELP_TEXT = r"""
NovaLang quick guide
--------------------
Values:     numbers, strings "hi", true/false, null, [lists], {maps}
Vars:       x = 10        or   let x = 10
Math:       + - * / % ^ (power)   and parentheses
Compare:    == != < > <= >=   Logic: and or not
Print:      print("hello", x)
If:         if x > 0 { print("pos") } else { print("nope") }
While:      while x > 0 { x = x - 1 }
For:        for i in 1..10 { print(i) }
Function:   fn add(a,b) { return a + b }

Math built-ins:
  sqrt cbrt abs pow sin cos tan asin acos atan ln log log10 exp
  floor ceil round min max sum mean median stddev variance
  factorial gcd lcm nCr nPr hypot distance slope quadratic(a,b,c)
  area_circle(r) area_rect(w,h) area_triangle(b,h) pythag(a,b) percent(part,whole)

College / nvars:
  solve("2*x + 7 = 19", "x")                -> 6
  solve("x^2 - 5*x + 6 = 0", "x")            -> [2, 3]
  solve("2*x + y = 10", "x", 1, -1000, 1000, {y: 2})  -> solve with known vars
  solve_system(["2*x + y = 10", "x - y = 1"], ["x","y"]) -> {x: ..., y: ...}
  calc("a^2 + b^2", {a: 3, b: 4})            -> 25
  derivative("x^2 + 3*x", "x", 2)            -> 7
  integral("x^2", "x", 0, 3)                 -> 9

Autocorrect:
  If you mistype a name/keyword (e.g. 'prnt', 'sqt', 'whlie'), NovaLang
  suggests/corrects it automatically when confidence is high.
""".strip()


EXAMPLES_TEXT = r"""
Examples:
  print(2 + 3 * 4)
  x = 10
  y = x^2 + 5
  print(y)

  fn hyp(a,b) { return sqrt(a^2 + b^2) }
  print(hyp(3,4))

  print(solve("2*x + 7 = 19", "x"))
  print(solve("x^2 - 5*x + 6 = 0", "x"))
  print(calc("3*x + 2*y - z", {x: 2, y: 5, z: 1}))
  print(derivative("x^3", "x", 2))
  print(integral("sin(x)", "x", 0, pi))
""".strip()


def _print_autocorrect_notes() -> None:
    if AUTOCORRECT.notes:
        for note in AUTOCORRECT.notes:
            print(note)
        AUTOCORRECT.notes.clear()


def run_file(path: str) -> int:
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
    interp = Interpreter()
    try:
        interp.run(source, filename=path)
        _print_autocorrect_notes()
    except Exception as e:
        _print_autocorrect_notes()
        print(f"Error: {e}")
        return 1
    return 0


def repl() -> None:
    print(BANNER)
    interp = Interpreter()
    buf: List[str] = []
    balance = 0
    while True:
        try:
            prompt = "... " if buf else "nova> "
            line = input(prompt)
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            buf = []
            balance = 0
            continue

        stripped = line.strip()
        if not buf:
            if stripped == "":
                continue
            if stripped.lower() in {"exit", "quit"}:
                break
            if stripped.lower() == "help":
                print(HELP_TEXT)
                continue
            if stripped.lower() == "examples":
                print(EXAMPLES_TEXT)
                continue
            if stripped.lower() == "autocorrect off":
                AUTOCORRECT.enabled = False
                print("Autocorrect: OFF")
                continue
            if stripped.lower() == "autocorrect on":
                AUTOCORRECT.enabled = True
                print("Autocorrect: ON")
                continue

        buf.append(line)
        balance += line.count("{") - line.count("}")
        balance += line.count("(") - line.count(")")
        balance += line.count("[") - line.count("]")
        if balance > 0:
            continue

        source = "\n".join(buf)
        buf = []
        balance = 0
        try:
            result = interp.run(source, filename="<repl>")
            _print_autocorrect_notes()
            # print expression result for convenience (like a calculator)
            if result is not None:
                # avoid double-print when it was an explicit print statement returning None
                # Heuristic: show if it's a simple expression (not assignment/fn/if/while/for/print)
                st = stripped
                if not re.match(r"^(let\s|fn\s|if\s|while\s|for\s|print\b|return\b|break\b|continue\b)", st) and "=" not in st.split("(")[0]:
                    print(_stringify(result))
        except Exception as e:
            _print_autocorrect_notes()
            print(f"Error: {e}")


def main(argv: List[str]) -> int:
    if len(argv) > 1:
        path = argv[1]
        if not os.path.isabs(path):
            path = os.path.abspath(path)
        return run_file(path)
    repl()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
