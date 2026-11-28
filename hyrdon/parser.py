"""Парсер Hyrdon: рекурсивный спуск с приоритетами."""

from dataclasses import dataclass, field

from .errors import HyrdonSyntaxError
from .lexer import Lexer


# --------------------------------------------------------------------------
# AST
# --------------------------------------------------------------------------


@dataclass
class Program:
    statements: list
    line: int = 0


@dataclass
class Let:
    name: str
    expr: object
    const: bool
    line: int = 0


@dataclass
class Assign:
    target: object
    op: str
    expr: object
    line: int = 0


@dataclass
class ExprStmt:
    expr: object
    line: int = 0


@dataclass
class If:
    branches: list
    else_body: list
    line: int = 0


@dataclass
class While:
    cond: object
    body: list
    line: int = 0


@dataclass
class For:
    name: str
    iterable: object
    body: list
    line: int = 0


@dataclass
class FnDecl:
    name: str
    params: list
    body: list
    line: int = 0


@dataclass
class Return:
    expr: object
    line: int = 0


@dataclass
class Break:
    line: int = 0


@dataclass
class Continue:
    line: int = 0


@dataclass
class Throw:
    expr: object
    line: int = 0


@dataclass
class Try:
    body: list
    err_name: str
    handler: list
    final: list
    line: int = 0


@dataclass
class Param:
    name: str
    default: object = None
    line: int = 0


@dataclass
class Literal:
    value: object
    line: int = 0


@dataclass
class ListLit:
    items: list
    line: int = 0


@dataclass
class DictLit:
    pairs: list
    line: int = 0


@dataclass
class Ident:
    name: str
    line: int = 0


@dataclass
class Unary:
    op: str
    operand: object
    line: int = 0


@dataclass
class Binary:
    op: str
    left: object
    right: object
    line: int = 0


@dataclass
class Logical:
    op: str
    left: object
    right: object
    line: int = 0


@dataclass
class Ternary:
    cond: object
    then: object
    otherwise: object
    line: int = 0


@dataclass
class Call:
    callee: object
    args: list
    line: int = 0


@dataclass
class Attr:
    obj: object
    name: str
    line: int = 0


@dataclass
class Index:
    obj: object
    index: object
    line: int = 0


@dataclass
class Lambda:
    params: list
    body: list
    line: int = 0


# --------------------------------------------------------------------------
# Парсер
# --------------------------------------------------------------------------

ASSIGN_OPS = ("=", "+=", "-=", "*=", "/=", "//=", "%=", "**=", "&=", "|=", "^=", "<<=", ">>=")


class Parser:
    def __init__(self, tokens, source_name="<hyrdon>"):
        self.tokens = tokens
        self.pos = 0
        self.source_name = source_name

    # -- служебное ---------------------------------------------------------

    def peek(self, offset=0):
        idx = self.pos + offset
        if idx >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[idx]

    def advance(self):
        token = self.peek()
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return token

    def check_op(self, *values):
        token = self.peek()
        return token.kind == "OP" and token.value in values

    def check_kw(self, *values):
        token = self.peek()
        return token.kind == "KEYWORD" and token.value in values

    def match_op(self, value):
        if self.check_op(value):
            self.advance()
            return True
        return False

    def match_kw(self, value):
        if self.check_kw(value):
            self.advance()
            return True
        return False

    def expect_op(self, value):
        if self.check_op(value):
            return self.advance()
        token = self.peek()
        raise HyrdonSyntaxError(
            "ожидался %r, получено %r" % (value, token.value), line=token.line, col=token.col
        )

    def expect_kw(self, value):
        if self.check_kw(value):
            return self.advance()
        token = self.peek()
        raise HyrdonSyntaxError(
            "ожидалось ключевое слово %r, получено %r" % (value, token.value),
            line=token.line,
            col=token.col,
        )

    def expect_ident(self, what="имя"):
        token = self.peek()
        if token.kind != "IDENT":
            raise HyrdonSyntaxError(
                "ожидался идентификатор (%s), получено %r" % (what, token.value),
                line=token.line,
                col=token.col,
            )
        self.advance()
        return token.value

    def skip_semicolons(self):
        while self.match_op(";"):
            pass

    # -- программа ---------------------------------------------------------

    def parse(self):
        statements = []
        self.skip_semicolons()
        while self.peek().kind != "EOF":
            statements.append(self.statement())
            self.skip_semicolons()
        return Program(statements)

    def block(self):
        self.expect_op("{")
        body = []
        self.skip_semicolons()
        while not self.check_op("}"):
            if self.peek().kind == "EOF":
                token = self.peek()
                raise HyrdonSyntaxError("незакрытый блок '{'", line=token.line, col=token.col)
            body.append(self.statement())
            self.skip_semicolons()
        self.expect_op("}")
        return body

    # -- инструкции --------------------------------------------------------

    def statement(self):
        token = self.peek()

        if token.kind == "KEYWORD":
            word = token.value
            if word in ("let", "const"):
                return self.let_statement()
            if word == "fn" and self.peek(1).kind == "IDENT" and self.peek(2).kind == "OP" and self.peek(2).value == "(":
                return self.fn_declaration()
            if word == "if":
                return self.if_statement()
            if word == "while":
                return self.while_statement()
            if word == "for":
                return self.for_statement()
            if word == "return":
                return self.return_statement()
            if word == "break":
                self.advance()
                return Break(token.line)
            if word == "continue":
                self.advance()
                return Continue(token.line)
            if word == "throw":
                self.advance()
                return Throw(self.expression(), token.line)
            if word == "try":
                return self.try_statement()

        expr = self.expression()

        if self.peek().kind == "OP" and self.peek().value in ASSIGN_OPS:
            op_token = self.advance()
            if not isinstance(expr, (Ident, Index, Attr)):
                raise HyrdonSyntaxError(
                    "слева от присваивания должна быть переменная, поле или элемент",
                    line=op_token.line,
                    col=op_token.col,
                )
            value = self.expression()
            return Assign(expr, op_token.value, value, op_token.line)

        return ExprStmt(expr, token.line)

    def let_statement(self):
        token = self.advance()
        const = token.value == "const"
        name = self.expect_ident("имя переменной")
        self.expect_op("=")
        expr = self.expression()
        return Let(name, expr, const, token.line)

    def fn_declaration(self):
        token = self.advance()
        name = self.expect_ident("имя функции")
        params = self.param_list()
        body = self.block()
        return FnDecl(name, params, body, token.line)

    def param_list(self):
        self.expect_op("(")
        params = []
        if not self.check_op(")"):
            while True:
                line = self.peek().line
                name = self.expect_ident("параметр")
                default = None
                if self.match_op("="):
                    default = self.expression()
                params.append(Param(name, default, line))
                if not self.match_op(","):
                    break
                if self.check_op(")"):
                    break
        self.expect_op(")")
        return params

    def if_statement(self):
        token = self.advance()
        branches = []
        cond = self.expression()
        branches.append((cond, self.block()))
        while self.check_kw("elif"):
            self.advance()
            cond = self.expression()
            branches.append((cond, self.block()))
        else_body = None
        if self.match_kw("else"):
            else_body = self.block()
        return If(branches, else_body, token.line)

    def while_statement(self):
        token = self.advance()
        cond = self.expression()
        body = self.block()
        return While(cond, body, token.line)

    def for_statement(self):
        token = self.advance()
        name = self.expect_ident("переменная цикла")
        self.expect_kw("in")
        iterable = self.expression()
        body = self.block()
        return For(name, iterable, body, token.line)

    def return_statement(self):
        token = self.advance()
        if self.check_op("}", ";"):
            return Return(None, token.line)
        if self.peek().kind == "EOF":
            return Return(None, token.line)
        if self.check_kw("elif", "else", "catch", "finally"):
            return Return(None, token.line)
        return Return(self.expression(), token.line)

    def try_statement(self):
        token = self.advance()
        body = self.block()
        err_name = "err"
        handler = []
        final = []
        if self.check_kw("catch"):
            self.advance()
            if self.peek().kind == "IDENT":
                err_name = self.advance().value
            handler = self.block()
        if self.check_kw("finally"):
            self.advance()
            final = self.block()
        if not handler and not final:
            raise HyrdonSyntaxError(
                "после try нужен catch или finally", line=token.line, col=token.col
            )
        return Try(body, err_name, handler, final, token.line)

    # -- выражения ---------------------------------------------------------

    def expression(self):
        return self.ternary()

    def ternary(self):
        cond = self.or_expr()
        if self.check_op("?"):
            token = self.advance()
            then = self.expression()
            self.expect_op(":")
            otherwise = self.expression()
            return Ternary(cond, then, otherwise, token.line)
        return cond

    def or_expr(self):
        left = self.and_expr()
        while self.check_op("||") or self.check_kw("or"):
            token = self.advance()
            right = self.and_expr()
            left = Logical("or", left, right, token.line)
        return left

    def and_expr(self):
        left = self.comparison()
        while self.check_op("&&") or self.check_kw("and"):
            token = self.advance()
            right = self.comparison()
            left = Logical("and", left, right, token.line)
        return left

    def comparison(self):
        left = self.bit_or()
        while True:
            token = self.peek()
            if token.kind == "OP" and token.value in ("==", "!=", "<", "<=", ">", ">="):
                self.advance()
                right = self.bit_or()
                left = Binary(token.value, left, right, token.line)
            elif token.kind == "KEYWORD" and token.value == "in":
                self.advance()
                right = self.bit_or()
                left = Binary("in", left, right, token.line)
            elif (
                token.kind == "KEYWORD"
                and token.value == "not"
                and self.peek(1).kind == "KEYWORD"
                and self.peek(1).value == "in"
            ):
                self.advance()
                self.advance()
                right = self.bit_or()
                left = Binary("not in", left, right, token.line)
            else:
                return left

    def bit_or(self):
        left = self.bit_xor()
        while self.check_op("|"):
            token = self.advance()
            right = self.bit_xor()
            left = Binary("|", left, right, token.line)
        return left

    def bit_xor(self):
        left = self.bit_and()
        while self.check_op("^"):
            token = self.advance()
            right = self.bit_and()
            left = Binary("^", left, right, token.line)
        return left

    def bit_and(self):
        left = self.shift()
        while self.check_op("&"):
            token = self.advance()
            right = self.shift()
            left = Binary("&", left, right, token.line)
        return left

    def shift(self):
        left = self.additive()
        while self.check_op("<<", ">>"):
            token = self.advance()
            right = self.additive()
            left = Binary(token.value, left, right, token.line)
        return left

    def additive(self):
        left = self.multiplicative()
        while self.check_op("+", "-"):
            token = self.advance()
            right = self.multiplicative()
            left = Binary(token.value, left, right, token.line)
        return left

    def multiplicative(self):
        left = self.unary()
        while self.check_op("*", "/", "//", "%"):
            token = self.advance()
            right = self.unary()
            left = Binary(token.value, left, right, token.line)
        return left

    def unary(self):
        token = self.peek()
        if token.kind == "OP" and token.value in ("-", "+", "!", "~"):
            self.advance()
            return Unary(token.value, self.unary(), token.line)
        if token.kind == "KEYWORD" and token.value == "not":
            self.advance()
            return Unary("not", self.unary(), token.line)
        return self.power()

    def power(self):
        base = self.postfix()
        if self.check_op("**"):
            token = self.advance()
            exponent = self.unary()
            return Binary("**", base, exponent, token.line)
        return base

    def postfix(self):
        expr = self.primary()
        while True:
            token = self.peek()
            if token.kind == "OP" and token.value == "(":
                self.advance()
                args = []
                if not self.check_op(")"):
                    while True:
                        args.append(self.expression())
                        if not self.match_op(","):
                            break
                        if self.check_op(")"):
                            break
                self.expect_op(")")
                expr = Call(expr, args, token.line)
            elif token.kind == "OP" and token.value == "[":
                self.advance()
                index = self.expression()
                self.expect_op("]")
                expr = Index(expr, index, token.line)
            elif token.kind == "OP" and token.value == ".":
                self.advance()
                name = self.expect_ident("имя поля")
                expr = Attr(expr, name, token.line)
            else:
                return expr

    def primary(self):
        token = self.peek()

        if token.kind == "NUMBER" or token.kind == "STRING":
            self.advance()
            return Literal(token.value, token.line)

        if token.kind == "IDENT":
            self.advance()
            return Ident(token.value, token.line)

        if token.kind == "KEYWORD":
            word = token.value
            if word == "true":
                self.advance()
                return Literal(True, token.line)
            if word == "false":
                self.advance()
                return Literal(False, token.line)
            if word == "null":
                self.advance()
                return Literal(None, token.line)
            if word == "fn":
                self.advance()
                params = self.param_list()
                body = self.block()
                return Lambda(params, body, token.line)

        if token.kind == "OP":
            if token.value == "(":
                self.advance()
                expr = self.expression()
                self.expect_op(")")
                return expr
            if token.value == "[":
                self.advance()
                items = []
                if not self.check_op("]"):
                    while True:
                        items.append(self.expression())
                        if not self.match_op(","):
                            break
                        if self.check_op("]"):
                            break
                self.expect_op("]")
                return ListLit(items, token.line)
            if token.value == "{":
                self.advance()
                pairs = []
                if not self.check_op("}"):
                    while True:
                        key = self.expression()
                        self.expect_op(":")
                        value = self.expression()
                        pairs.append((key, value))
                        if not self.match_op(","):
                            break
                        if self.check_op("}"):
                            break
                self.expect_op("}")
                return DictLit(pairs, token.line)

        raise HyrdonSyntaxError(
            "неожиданный элемент %r" % (token.value,), line=token.line, col=token.col
        )


def parse(source, source_name="<hyrdon>"):
    tokens = Lexer(source, source_name).tokenize()
    return Parser(tokens, source_name).parse()
