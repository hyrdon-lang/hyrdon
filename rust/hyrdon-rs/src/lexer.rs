//! Лексер Hyrdon.

use num_bigint::BigInt;

use crate::error::HyError;

pub const KEYWORDS: &[&str] = &[
    "let", "const", "fn", "return", "if", "elif", "else", "while", "for", "in", "break",
    "continue", "true", "false", "null", "and", "or", "not", "try", "catch", "finally", "throw",
];

/// Русские написания тех же ключевых слов.
pub fn keyword_alias(word: &str) -> &str {
    match word {
        "функция" => "fn",
        "пусть" => "let",
        "константа" => "const",
        "вернуть" => "return",
        "если" => "if",
        "иначе_если" => "elif",
        "иначе" => "else",
        "пока" => "while",
        "для" => "for",
        "в" => "in",
        "прервать" => "break",
        "дальше" => "continue",
        "истина" => "true",
        "ложь" => "false",
        "ничего" => "null",
        "и" => "and",
        "или" => "or",
        "не" => "not",
        "попробовать" => "try",
        "поймать" => "catch",
        "наконец" => "finally",
        "выбросить" => "throw",
        other => other,
    }
}

const OPS3: &[&str] = &["//=", "**=", "<<=", ">>="];
const OPS2: &[&str] = &[
    "**", "//", "==", "!=", "<=", ">=", "&&", "||", "<<", ">>", "+=", "-=", "*=", "/=", "%=",
    "^=", "&=", "|=", "->",
];
const OPS1: &[&str] = &[
    "+", "-", "*", "/", "%", "<", ">", "=", "!", "&", "|", "^", "~", "?", ":", ".", ",", ";",
    "(", ")", "[", "]", "{", "}",
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Num,
    Str,
    Ident,
    Keyword,
    Op,
    Eof,
}

#[derive(Clone, Debug)]
pub enum NumLit {
    Int(BigInt),
    Float(f64),
}

#[derive(Clone, Debug)]
pub struct Token {
    pub kind: Kind,
    pub text: String,
    pub num: Option<NumLit>,
    pub line: i64,
    pub col: i64,
}

impl Token {
    pub fn is_op(&self, value: &str) -> bool {
        self.kind == Kind::Op && self.text == value
    }

    pub fn is_kw(&self, value: &str) -> bool {
        self.kind == Kind::Keyword && self.text == value
    }
}

struct Lexer {
    chars: Vec<char>,
    pos: usize,
    line: i64,
    col: i64,
    tokens: Vec<Token>,
}

pub fn tokenize(source: &str) -> Result<Vec<Token>, HyError> {
    let source = source.strip_prefix('\u{feff}').unwrap_or(source);
    let mut lexer = Lexer {
        chars: source.chars().collect(),
        pos: 0,
        line: 1,
        col: 1,
        tokens: Vec::new(),
    };
    lexer.run()?;
    Ok(lexer.tokens)
}

impl Lexer {
    fn len(&self) -> usize {
        self.chars.len()
    }

    fn peek(&self, offset: usize) -> Option<char> {
        self.chars.get(self.pos + offset).copied()
    }

    fn take(&mut self) -> Option<char> {
        let ch = self.peek(0)?;
        self.pos += 1;
        if ch == '\n' {
            self.line += 1;
            self.col = 1;
        } else {
            self.col += 1;
        }
        Some(ch)
    }

    fn push(&mut self, kind: Kind, text: String, num: Option<NumLit>, line: i64, col: i64) {
        self.tokens.push(Token { kind, text, num, line, col });
    }

    fn error(&self, message: impl Into<String>) -> HyError {
        HyError::new(message, self.line)
    }

    fn run(&mut self) -> Result<(), HyError> {
        while let Some(ch) = self.peek(0) {
            match ch {
                ' ' | '\t' | '\r' => {
                    self.take();
                }
                '\n' => {
                    self.take();
                }
                '#' => {
                    while let Some(current) = self.peek(0) {
                        if current == '\n' {
                            break;
                        }
                        self.take();
                    }
                }
                '0'..='9' => self.number()?,
                '.' if self.peek(1).map(|next| next.is_ascii_digit()).unwrap_or(false) => {
                    self.number()?
                }
                '"' | '\'' => self.string()?,
                _ if ch.is_alphabetic() || ch == '_' => {
                    let line = self.line;
                    let col = self.col;
                    let mut text = String::new();
                    while let Some(current) = self.peek(0) {
                        if current.is_alphanumeric() || current == '_' {
                            text.push(current);
                            self.take();
                        } else {
                            break;
                        }
                    }
                    let text = keyword_alias(&text).to_string();
                    let kind = if KEYWORDS.contains(&text.as_str()) {
                        Kind::Keyword
                    } else {
                        Kind::Ident
                    };
                    self.push(kind, text, None, line, col);
                }
                _ => {
                    let line = self.line;
                    let col = self.col;
                    let rest: String = self.chars[self.pos..].iter().take(4).collect();
                    let mut matched: Option<&str> = None;
                    for op in OPS3.iter().chain(OPS2.iter()) {
                        if rest.starts_with(op) {
                            matched = Some(op);
                            break;
                        }
                    }
                    if let Some(op) = matched {
                        for _ in 0..op.chars().count() {
                            self.take();
                        }
                        self.push(Kind::Op, op.to_string(), None, line, col);
                        continue;
                    }
                    let single = ch.to_string();
                    if OPS1.contains(&single.as_str()) {
                        self.take();
                        self.push(Kind::Op, single, None, line, col);
                        continue;
                    }
                    return Err(self.error(format!("неизвестный символ {ch:?}")));
                }
            }
        }
        let line = self.line;
        let col = self.col;
        self.push(Kind::Eof, String::new(), None, line, col);
        Ok(())
    }

    fn number(&mut self) -> Result<(), HyError> {
        let line = self.line;
        let col = self.col;
        let mut text = String::new();

        if self.peek(0) == Some('0') {
            if let Some(prefix) = self.peek(1) {
                let base = match prefix {
                    'x' | 'X' => Some(16),
                    'b' | 'B' => Some(2),
                    'o' | 'O' => Some(8),
                    _ => None,
                };
                if let Some(base) = base {
                    self.take();
                    self.take();
                    let mut digits = String::new();
                    while let Some(current) = self.peek(0) {
                        if current == '_' {
                            self.take();
                            continue;
                        }
                        if (base == 16 && current.is_ascii_hexdigit())
                            || (base == 2 && (current == '0' || current == '1'))
                            || (base == 8 && ('0'..='7').contains(&current))
                        {
                            digits.push(current);
                            self.take();
                        } else {
                            break;
                        }
                    }
                    if digits.is_empty() {
                        return Err(self.error("некорректное число"));
                    }
                    let parsed = BigInt::parse_bytes(digits.as_bytes(), base)
                        .ok_or_else(|| self.error("некорректное число"))?;
                    self.push(Kind::Num, digits, Some(NumLit::Int(parsed)), line, col);
                    return Ok(());
                }
            }
        }

        let mut is_float = false;
        while let Some(current) = self.peek(0) {
            if current.is_ascii_digit() {
                text.push(current);
                self.take();
            } else if current == '_' {
                self.take();
            } else {
                break;
            }
        }

        if self.peek(0) == Some('.')
            && self.peek(1).map(|next| next.is_ascii_digit()).unwrap_or(false)
        {
            is_float = true;
            text.push('.');
            self.take();
            while let Some(current) = self.peek(0) {
                if current.is_ascii_digit() {
                    text.push(current);
                    self.take();
                } else if current == '_' {
                    self.take();
                } else {
                    break;
                }
            }
        }

        if let Some(current) = self.peek(0) {
            if current == 'e' || current == 'E' {
                let mut offset = 1;
                if let Some(sign) = self.peek(1) {
                    if sign == '+' || sign == '-' {
                        offset = 2;
                    }
                }
                if self.peek(offset).map(|next| next.is_ascii_digit()).unwrap_or(false) {
                    is_float = true;
                    text.push('e');
                    self.take();
                    if let Some(sign) = self.peek(0) {
                        if sign == '+' || sign == '-' {
                            text.push(sign);
                            self.take();
                        }
                    }
                    while let Some(current) = self.peek(0) {
                        if current.is_ascii_digit() {
                            text.push(current);
                            self.take();
                        } else {
                            break;
                        }
                    }
                }
            }
        }

        if text.is_empty() {
            return Err(self.error("некорректное число"));
        }

        if is_float {
            let parsed: f64 = text
                .parse()
                .map_err(|_| self.error("некорректное дробное число"))?;
            self.push(Kind::Num, text, Some(NumLit::Float(parsed)), line, col);
        } else {
            let parsed = BigInt::parse_bytes(text.as_bytes(), 10)
                .ok_or_else(|| self.error("некорректное целое число"))?;
            self.push(Kind::Num, text, Some(NumLit::Int(parsed)), line, col);
        }
        Ok(())
    }

    fn string(&mut self) -> Result<(), HyError> {
        let line = self.line;
        let col = self.col;
        let quote = self.take().unwrap();
        let triple = self.peek(0) == Some(quote) && self.peek(1) == Some(quote);
        if triple {
            self.take();
            self.take();
        }

        let mut buffer = String::new();
        loop {
            let current = match self.peek(0) {
                Some(value) => value,
                None => return Err(self.error("незакрытая строка")),
            };

            if triple {
                if current == quote && self.peek(1) == Some(quote) && self.peek(2) == Some(quote) {
                    self.take();
                    self.take();
                    self.take();
                    self.push(Kind::Str, String::new(), None, 0, 0);
                    if let Some(last) = self.tokens.last_mut() {
                        last.text = buffer;
                        last.line = line;
                        last.col = col;
                    }
                    return Ok(());
                }
            } else if current == quote {
                self.take();
                self.push(Kind::Str, buffer, None, line, col);
                return Ok(());
            }

            if current == '\\' {
                self.take();
                let escape = match self.peek(0) {
                    Some(value) => value,
                    None => return Err(self.error("незакрытая строка")),
                };
                if escape == 'u' {
                    let mut digits = String::new();
                    for offset in 1..=4 {
                        if let Some(ch) = self.peek(offset) {
                            digits.push(ch);
                        }
                    }
                    if digits.len() == 4 {
                        if let Ok(code) = u32::from_str_radix(&digits, 16) {
                            if let Some(ch) = char::from_u32(code) {
                                buffer.push(ch);
                                for _ in 0..5 {
                                    self.take();
                                }
                                continue;
                            }
                        }
                    }
                }
                if escape == 'x' {
                    let mut digits = String::new();
                    for offset in 1..=2 {
                        if let Some(ch) = self.peek(offset) {
                            digits.push(ch);
                        }
                    }
                    if digits.len() == 2 {
                        if let Ok(code) = u8::from_str_radix(&digits, 16) {
                            buffer.push(code as char);
                            for _ in 0..3 {
                                self.take();
                            }
                            continue;
                        }
                    }
                }
                self.take();
                buffer.push(match escape {
                    'n' => '\n',
                    't' => '\t',
                    'r' => '\r',
                    '\\' => '\\',
                    '"' => '"',
                    '\'' => '\'',
                    '0' => '\0',
                    'b' => '\u{8}',
                    'f' => '\u{c}',
                    '/' => '/',
                    other => other,
                });
                continue;
            }

            buffer.push(current);
            self.take();
        }
    }
}
