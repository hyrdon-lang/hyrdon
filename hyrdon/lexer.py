"""Лексер Hyrdon."""

from .errors import HyrdonSyntaxError

KEYWORDS = {
    "let",
    "const",
    "fn",
    "return",
    "if",
    "elif",
    "else",
    "while",
    "for",
    "in",
    "break",
    "continue",
    "true",
    "false",
    "null",
    "and",
    "or",
    "not",
    "try",
    "catch",
    "finally",
    "throw",
}

# Русские написания тех же ключевых слов: программа может быть на русском.
KEYWORD_ALIASES = {
    "функция": "fn",
    "пусть": "let",
    "константа": "const",
    "вернуть": "return",
    "если": "if",
    "иначе_если": "elif",
    "иначе": "else",
    "пока": "while",
    "для": "for",
    "в": "in",
    "прервать": "break",
    "дальше": "continue",
    "истина": "true",
    "ложь": "false",
    "ничего": "null",
    "и": "and",
    "или": "or",
    "не": "not",
    "попробовать": "try",
    "поймать": "catch",
    "наконец": "finally",
    "выбросить": "throw",
}

OPS3 = ("//=", "**=", "<<=", ">>=")
OPS2 = (
    "**",
    "//",
    "==",
    "!=",
    "<=",
    ">=",
    "&&",
    "||",
    "<<",
    ">>",
    "+=",
    "-=",
    "*=",
    "/=",
    "%=",
    "^=",
    "&=",
    "|=",
    "->",
)
OPS1 = "+-*/%<>=!&|^~?:.,;()[]{}"

ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "\\": "\\",
    '"': '"',
    "'": "'",
    "0": "\0",
    "b": "\b",
    "f": "\f",
    "/": "/",
}


class Token:
    __slots__ = ("kind", "value", "line", "col")

    def __init__(self, kind, value, line, col):
        self.kind = kind
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self):
        return "Token(%s, %r, %d:%d)" % (self.kind, self.value, self.line, self.col)


class Lexer:
    def __init__(self, source, source_name="<hyrdon>"):
        if source.startswith("\ufeff"):
            source = source[1:]
        self.source = source
        self.source_name = source_name

    def tokenize(self):
        src = self.source
        total = len(src)
        i = 0
        line = 1
        col = 1
        tokens = []

        while i < total:
            ch = src[i]

            if ch in " \t\r":
                i += 1
                col += 1
                continue

            if ch == "\n":
                i += 1
                line += 1
                col = 1
                continue

            if ch == "#":
                while i < total and src[i] != "\n":
                    i += 1
                continue

            if ch.isdigit() or (ch == "." and i + 1 < total and src[i + 1].isdigit()):
                token, i, col = self._number(i, line, col)
                tokens.append(token)
                continue

            if ch in "\"'":
                token, i, line, col = self._string(i, line, col)
                tokens.append(token)
                continue

            if ch.isalpha() or ch == "_":
                start = i
                while i < total and (src[i].isalnum() or src[i] == "_"):
                    i += 1
                word = src[start:i]
                col += i - start
                word = KEYWORD_ALIASES.get(word, word)
                if word in KEYWORDS:
                    tokens.append(Token("KEYWORD", word, line, col))
                else:
                    tokens.append(Token("IDENT", word, line, col))
                continue

            matched = None
            for op in OPS3 + OPS2:
                if src.startswith(op, i):
                    matched = op
                    break
            if matched:
                tokens.append(Token("OP", matched, line, col))
                i += len(matched)
                col += len(matched)
                continue

            if ch in OPS1:
                tokens.append(Token("OP", ch, line, col))
                i += 1
                col += 1
                continue

            raise HyrdonSyntaxError(
                "неизвестный символ %r" % ch, line=line, col=col
            )

        tokens.append(Token("EOF", None, line, col))
        return tokens

    def _number(self, i, line, col):
        src = self.source
        total = len(src)
        start = i
        is_float = False

        if src[i] == "0" and i + 1 < total and src[i + 1] in "xXbBoO":
            prefix = src[i + 1].lower()
            i += 2
            digits = "0123456789abcdefABCDEF" if prefix == "x" else "01" if prefix == "b" else "01234567"
            begin = i
            while i < total and (src[i] in digits or src[i] == "_"):
                i += 1
            if i == begin:
                raise HyrdonSyntaxError("некорректное число", line=line, col=col)
            text = src[begin:i].replace("_", "")
            base = {"x": 16, "b": 2, "o": 8}[prefix]
            value = int(text, base)
            return Token("NUMBER", value, line, col), i, col + (i - start)

        while i < total and (src[i].isdigit() or src[i] == "_"):
            i += 1

        if i < total and src[i] == "." and i + 1 < total and src[i + 1].isdigit():
            is_float = True
            i += 1
            while i < total and (src[i].isdigit() or src[i] == "_"):
                i += 1

        if i < total and src[i] in "eE":
            j = i + 1
            if j < total and src[j] in "+-":
                j += 1
            if j < total and src[j].isdigit():
                is_float = True
                i = j
                while i < total and src[i].isdigit():
                    i += 1

        text = src[start:i].replace("_", "")
        value = float(text) if is_float else int(text)
        return Token("NUMBER", value, line, col), i, col + (i - start)

    def _string(self, i, line, col):
        src = self.source
        total = len(src)
        quote = src[i]
        triple = src.startswith(quote * 3, i)
        start_line, start_col = line, col

        if triple:
            i += 3
            col += 3
        else:
            i += 1
            col += 1

        buffer = []
        while i < total:
            ch = src[i]

            if triple:
                if src.startswith(quote * 3, i):
                    i += 3
                    col += 3
                    return Token("STRING", "".join(buffer), start_line, start_col), i, line, col
            else:
                if ch == quote:
                    i += 1
                    col += 1
                    return Token("STRING", "".join(buffer), start_line, start_col), i, line, col

            if ch == "\\":
                if i + 1 >= total:
                    break
                nxt = src[i + 1]
                if nxt == "u" and i + 5 < total:
                    hexpart = src[i + 2 : i + 6]
                    try:
                        buffer.append(chr(int(hexpart, 16)))
                        i += 6
                        col += 6
                        continue
                    except ValueError:
                        pass
                if nxt == "x" and i + 3 < total:
                    try:
                        buffer.append(chr(int(src[i + 2 : i + 4], 16)))
                        i += 4
                        col += 4
                        continue
                    except ValueError:
                        pass
                buffer.append(ESCAPES.get(nxt, "\\" + nxt))
                i += 2
                col += 2
                continue

            if ch == "\n":
                buffer.append(ch)
                i += 1
                line += 1
                col = 1
                continue

            buffer.append(ch)
            i += 1
            col += 1

        raise HyrdonSyntaxError(
            "незакрытая строка", line=start_line, col=start_col
        )
