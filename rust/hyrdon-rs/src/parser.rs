//! Парсер Hyrdon: рекурсивный спуск по тем же правилам, что и в Python-версии.

use num_bigint::BigInt;

use crate::error::HyError;
use crate::lexer::{tokenize, Kind, NumLit, Token};

#[derive(Clone, Debug)]
pub enum Lit {
    Null,
    Bool(bool),
    Int(BigInt),
    Float(f64),
    Str(String),
}

#[derive(Clone, Debug)]
pub struct Param {
    pub name: String,
    pub default: Option<Expr>,
    pub line: i64,
}

#[derive(Clone, Debug)]
pub enum Expr {
    Lit(Lit, i64),
    Ident(String, i64),
    List(Vec<Expr>, i64),
    Dict(Vec<(Expr, Expr)>, i64),
    Unary(String, Box<Expr>, i64),
    Binary(String, Box<Expr>, Box<Expr>, i64),
    Logical(String, Box<Expr>, Box<Expr>, i64),
    Ternary(Box<Expr>, Box<Expr>, Box<Expr>, i64),
    Call(Box<Expr>, Vec<Expr>, i64),
    Attr(Box<Expr>, String, i64),
    Index(Box<Expr>, Box<Expr>, i64),
    Lambda(Vec<Param>, Vec<Stmt>, i64),
}

#[derive(Clone, Debug)]
pub enum Stmt {
    Let {
        name: String,
        expr: Expr,
        is_const: bool,
        line: i64,
    },
    Assign {
        target: Expr,
        op: String,
        value: Expr,
        line: i64,
    },
    Expr(Expr, i64),
    FnDecl {
        name: String,
        params: Vec<Param>,
        body: Vec<Stmt>,
        line: i64,
    },
    If {
        branches: Vec<(Expr, Vec<Stmt>)>,
        else_body: Option<Vec<Stmt>>,
        line: i64,
    },
    While {
        cond: Expr,
        body: Vec<Stmt>,
        line: i64,
    },
    For {
        name: String,
        iter: Expr,
        body: Vec<Stmt>,
        line: i64,
    },
    Return(Option<Expr>, i64),
    Break(i64),
    Continue(i64),
    Throw(Expr, i64),
    Try {
        body: Vec<Stmt>,
        err_name: String,
        handler: Vec<Stmt>,
        final_body: Vec<Stmt>,
        line: i64,
    },
}

pub struct Program {
    pub statements: Vec<Stmt>,
}

const ASSIGN_OPS: &[&str] = &[
    "=", "+=", "-=", "*=", "/=", "//=", "%=", "**=", "&=", "|=", "^=", "<<=", ">>=",
];

pub fn parse(source: &str, _name: &str) -> Result<Program, HyError> {
    let tokens = tokenize(source)?;
    let mut parser = Parser { tokens, pos: 0 };
    parser.parse_program()
}

struct Parser {
    tokens: Vec<Token>,
    pos: usize,
}

impl Parser {
    fn peek(&self, offset: usize) -> &Token {
        self.tokens
            .get(self.pos + offset)
            .unwrap_or_else(|| self.tokens.last().unwrap())
    }

    fn advance(&mut self) -> Token {
        let token = self.peek(0).clone();
        if self.pos < self.tokens.len() - 1 {
            self.pos += 1;
        }
        token
    }

    fn error<T>(&self, message: impl Into<String>) -> Result<T, HyError> {
        let token = self.peek(0);
        let mut error = HyError::new(message, token.line);
        error.frames.clear();
        Err(error)
    }

    fn check_op(&self, value: &str) -> bool {
        self.peek(0).is_op(value)
    }

    fn check_kw(&self, value: &str) -> bool {
        self.peek(0).is_kw(value)
    }

    fn match_op(&mut self, value: &str) -> bool {
        if self.check_op(value) {
            self.advance();
            true
        } else {
            false
        }
    }

    fn match_kw(&mut self, value: &str) -> bool {
        if self.check_kw(value) {
            self.advance();
            true
        } else {
            false
        }
    }

    fn expect_op(&mut self, value: &str) -> Result<Token, HyError> {
        if self.check_op(value) {
            return Ok(self.advance());
        }
        self.error(format!("ожидался {value:?}, получено {:?}", self.peek(0).text))
    }

    fn expect_kw(&mut self, value: &str) -> Result<Token, HyError> {
        if self.check_kw(value) {
            return Ok(self.advance());
        }
        self.error(format!(
            "ожидалось ключевое слово {value:?}, получено {:?}",
            self.peek(0).text
        ))
    }

    fn expect_ident(&mut self, what: &str) -> Result<String, HyError> {
        if self.peek(0).kind != Kind::Ident {
            return self.error(format!(
                "ожидался идентификатор ({what}), получено {:?}",
                self.peek(0).text
            ));
        }
        Ok(self.advance().text)
    }

    fn skip_semicolons(&mut self) {
        while self.match_op(";") {}
    }

    fn parse_program(&mut self) -> Result<Program, HyError> {
        let mut statements = Vec::new();
        self.skip_semicolons();
        while self.peek(0).kind != Kind::Eof {
            statements.push(self.statement()?);
            self.skip_semicolons();
        }
        Ok(Program { statements })
    }

    fn block(&mut self) -> Result<Vec<Stmt>, HyError> {
        self.expect_op("{")?;
        let mut body = Vec::new();
        self.skip_semicolons();
        while !self.check_op("}") {
            if self.peek(0).kind == Kind::Eof {
                return self.error("незакрытый блок '{'");
            }
            body.push(self.statement()?);
            self.skip_semicolons();
        }
        self.expect_op("}")?;
        Ok(body)
    }

    fn statement(&mut self) -> Result<Stmt, HyError> {
        let token = self.peek(0).clone();

        if token.kind == Kind::Keyword {
            match token.text.as_str() {
                "let" | "const" => return self.let_statement(),
                "fn" if self.peek(1).kind == Kind::Ident && self.peek(2).is_op("(") => {
                    return self.fn_declaration()
                }
                "if" => return self.if_statement(),
                "while" => return self.while_statement(),
                "for" => return self.for_statement(),
                "return" => return self.return_statement(),
                "break" => {
                    self.advance();
                    return Ok(Stmt::Break(token.line));
                }
                "continue" => {
                    self.advance();
                    return Ok(Stmt::Continue(token.line));
                }
                "throw" => {
                    self.advance();
                    return Ok(Stmt::Throw(self.expression()?, token.line));
                }
                "try" => return self.try_statement(),
                _ => {}
            }
        }

        let expr = self.expression()?;
        if self.peek(0).kind == Kind::Op && ASSIGN_OPS.contains(&self.peek(0).text.as_str()) {
            let op_token = self.advance();
            if !matches!(expr, Expr::Ident(..) | Expr::Index(..) | Expr::Attr(..)) {
                return self.error(
                    "слева от присваивания должна быть переменная, поле или элемент",
                );
            }
            let value = self.expression()?;
            return Ok(Stmt::Assign {
                target: expr,
                op: op_token.text,
                value,
                line: op_token.line,
            });
        }

        Ok(Stmt::Expr(expr, token.line))
    }

    fn let_statement(&mut self) -> Result<Stmt, HyError> {
        let token = self.advance();
        let is_const = token.text == "const";
        let name = self.expect_ident("имя переменной")?;
        self.expect_op("=")?;
        let expr = self.expression()?;
        Ok(Stmt::Let { name, expr, is_const, line: token.line })
    }

    fn fn_declaration(&mut self) -> Result<Stmt, HyError> {
        let token = self.advance();
        let name = self.expect_ident("имя функции")?;
        let params = self.param_list()?;
        let body = self.block()?;
        Ok(Stmt::FnDecl { name, params, body, line: token.line })
    }

    fn param_list(&mut self) -> Result<Vec<Param>, HyError> {
        self.expect_op("(")?;
        let mut params = Vec::new();
        if !self.check_op(")") {
            loop {
                let line = self.peek(0).line;
                let name = self.expect_ident("параметр")?;
                let mut default = None;
                if self.match_op("=") {
                    default = Some(self.expression()?);
                }
                params.push(Param { name, default, line });
                if !self.match_op(",") {
                    break;
                }
                if self.check_op(")") {
                    break;
                }
            }
        }
        self.expect_op(")")?;
        Ok(params)
    }

    fn if_statement(&mut self) -> Result<Stmt, HyError> {
        let token = self.advance();
        let mut branches = Vec::new();
        let cond = self.expression()?;
        branches.push((cond, self.block()?));
        while self.check_kw("elif") {
            self.advance();
            let cond = self.expression()?;
            branches.push((cond, self.block()?));
        }
        let mut else_body = None;
        if self.match_kw("else") {
            else_body = Some(self.block()?);
        }
        Ok(Stmt::If { branches, else_body, line: token.line })
    }

    fn while_statement(&mut self) -> Result<Stmt, HyError> {
        let token = self.advance();
        let cond = self.expression()?;
        let body = self.block()?;
        Ok(Stmt::While { cond, body, line: token.line })
    }

    fn for_statement(&mut self) -> Result<Stmt, HyError> {
        let token = self.advance();
        let name = self.expect_ident("переменная цикла")?;
        self.expect_kw("in")?;
        let iter = self.expression()?;
        let body = self.block()?;
        Ok(Stmt::For { name, iter, body, line: token.line })
    }

    fn return_statement(&mut self) -> Result<Stmt, HyError> {
        let token = self.advance();
        if self.check_op("}") || self.check_op(";") || self.peek(0).kind == Kind::Eof {
            return Ok(Stmt::Return(None, token.line));
        }
        for word in ["elif", "else", "catch", "finally"] {
            if self.check_kw(word) {
                return Ok(Stmt::Return(None, token.line));
            }
        }
        let expr = self.expression()?;
        Ok(Stmt::Return(Some(expr), token.line))
    }

    fn try_statement(&mut self) -> Result<Stmt, HyError> {
        let token = self.advance();
        let body = self.block()?;
        let mut err_name = "err".to_string();
        let mut handler = Vec::new();
        let mut final_body = Vec::new();
        if self.check_kw("catch") {
            self.advance();
            if self.peek(0).kind == Kind::Ident {
                err_name = self.advance().text;
            }
            handler = self.block()?;
        }
        if self.check_kw("finally") {
            self.advance();
            final_body = self.block()?;
        }
        if handler.is_empty() && final_body.is_empty() {
            return self.error("после try нужен catch или finally");
        }
        Ok(Stmt::Try { body, err_name, handler, final_body, line: token.line })
    }

    fn expression(&mut self) -> Result<Expr, HyError> {
        self.ternary()
    }

    fn ternary(&mut self) -> Result<Expr, HyError> {
        let cond = self.or_expr()?;
        if self.check_op("?") {
            let token = self.advance();
            let then = self.expression()?;
            self.expect_op(":")?;
            let otherwise = self.expression()?;
            return Ok(Expr::Ternary(
                Box::new(cond),
                Box::new(then),
                Box::new(otherwise),
                token.line,
            ));
        }
        Ok(cond)
    }

    fn or_expr(&mut self) -> Result<Expr, HyError> {
        let mut left = self.and_expr()?;
        while self.check_op("||") || self.check_kw("or") {
            let token = self.advance();
            let right = self.and_expr()?;
            left = Expr::Logical("or".to_string(), Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn and_expr(&mut self) -> Result<Expr, HyError> {
        let mut left = self.comparison()?;
        while self.check_op("&&") || self.check_kw("and") {
            let token = self.advance();
            let right = self.comparison()?;
            left = Expr::Logical("and".to_string(), Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn comparison(&mut self) -> Result<Expr, HyError> {
        let mut left = self.bit_or()?;
        loop {
            let token = self.peek(0).clone();
            if token.kind == Kind::Op
                && ["==", "!=", "<", "<=", ">", ">="].contains(&token.text.as_str())
            {
                self.advance();
                let right = self.bit_or()?;
                left = Expr::Binary(token.text, Box::new(left), Box::new(right), token.line);
            } else if token.is_kw("in") {
                self.advance();
                let right = self.bit_or()?;
                left = Expr::Binary("in".to_string(), Box::new(left), Box::new(right), token.line);
            } else if token.is_kw("not") && self.peek(1).is_kw("in") {
                self.advance();
                self.advance();
                let right = self.bit_or()?;
                left = Expr::Binary(
                    "not in".to_string(),
                    Box::new(left),
                    Box::new(right),
                    token.line,
                );
            } else {
                return Ok(left);
            }
        }
    }

    fn bit_or(&mut self) -> Result<Expr, HyError> {
        let mut left = self.bit_xor()?;
        while self.check_op("|") {
            let token = self.advance();
            let right = self.bit_xor()?;
            left = Expr::Binary("|".to_string(), Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn bit_xor(&mut self) -> Result<Expr, HyError> {
        let mut left = self.bit_and()?;
        while self.check_op("^") {
            let token = self.advance();
            let right = self.bit_and()?;
            left = Expr::Binary("^".to_string(), Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn bit_and(&mut self) -> Result<Expr, HyError> {
        let mut left = self.shift()?;
        while self.check_op("&") {
            let token = self.advance();
            let right = self.shift()?;
            left = Expr::Binary("&".to_string(), Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn shift(&mut self) -> Result<Expr, HyError> {
        let mut left = self.additive()?;
        while self.check_op("<<") || self.check_op(">>") {
            let token = self.advance();
            let right = self.additive()?;
            left = Expr::Binary(token.text, Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn additive(&mut self) -> Result<Expr, HyError> {
        let mut left = self.multiplicative()?;
        while self.check_op("+") || self.check_op("-") {
            let token = self.advance();
            let right = self.multiplicative()?;
            left = Expr::Binary(token.text, Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn multiplicative(&mut self) -> Result<Expr, HyError> {
        let mut left = self.unary()?;
        while self.check_op("*") || self.check_op("/") || self.check_op("//") || self.check_op("%")
        {
            let token = self.advance();
            let right = self.unary()?;
            left = Expr::Binary(token.text, Box::new(left), Box::new(right), token.line);
        }
        Ok(left)
    }

    fn unary(&mut self) -> Result<Expr, HyError> {
        let token = self.peek(0).clone();
        if token.kind == Kind::Op && ["-", "+", "!", "~"].contains(&token.text.as_str()) {
            self.advance();
            let operand = self.unary()?;
            return Ok(Expr::Unary(token.text, Box::new(operand), token.line));
        }
        if token.is_kw("not") {
            self.advance();
            let operand = self.unary()?;
            return Ok(Expr::Unary("not".to_string(), Box::new(operand), token.line));
        }
        self.power()
    }

    fn power(&mut self) -> Result<Expr, HyError> {
        let base = self.postfix()?;
        if self.check_op("**") {
            let token = self.advance();
            let exponent = self.unary()?;
            return Ok(Expr::Binary(
                "**".to_string(),
                Box::new(base),
                Box::new(exponent),
                token.line,
            ));
        }
        Ok(base)
    }

    fn postfix(&mut self) -> Result<Expr, HyError> {
        let mut expr = self.primary()?;
        loop {
            let token = self.peek(0).clone();
            if token.is_op("(") {
                self.advance();
                let mut args = Vec::new();
                if !self.check_op(")") {
                    loop {
                        args.push(self.expression()?);
                        if !self.match_op(",") {
                            break;
                        }
                        if self.check_op(")") {
                            break;
                        }
                    }
                }
                self.expect_op(")")?;
                expr = Expr::Call(Box::new(expr), args, token.line);
            } else if token.is_op("[") {
                self.advance();
                let index = self.expression()?;
                self.expect_op("]")?;
                expr = Expr::Index(Box::new(expr), Box::new(index), token.line);
            } else if token.is_op(".") {
                self.advance();
                let name = self.expect_ident("имя поля")?;
                expr = Expr::Attr(Box::new(expr), name, token.line);
            } else {
                return Ok(expr);
            }
        }
    }

    fn primary(&mut self) -> Result<Expr, HyError> {
        let token = self.peek(0).clone();

        if token.kind == Kind::Num || token.kind == Kind::Str {
            self.advance();
            let literal = match token.kind {
                Kind::Str => Lit::Str(token.text),
                _ => match token.num {
                    Some(NumLit::Int(value)) => Lit::Int(value),
                    Some(NumLit::Float(value)) => Lit::Float(value),
                    None => Lit::Null,
                },
            };
            return Ok(Expr::Lit(literal, token.line));
        }

        if token.kind == Kind::Ident {
            self.advance();
            return Ok(Expr::Ident(token.text, token.line));
        }

        if token.kind == Kind::Keyword {
            match token.text.as_str() {
                "true" => {
                    self.advance();
                    return Ok(Expr::Lit(Lit::Bool(true), token.line));
                }
                "false" => {
                    self.advance();
                    return Ok(Expr::Lit(Lit::Bool(false), token.line));
                }
                "null" => {
                    self.advance();
                    return Ok(Expr::Lit(Lit::Null, token.line));
                }
                "fn" => {
                    self.advance();
                    let params = self.param_list()?;
                    let body = self.block()?;
                    return Ok(Expr::Lambda(params, body, token.line));
                }
                _ => {}
            }
        }

        if token.kind == Kind::Op {
            match token.text.as_str() {
                "(" => {
                    self.advance();
                    let expr = self.expression()?;
                    self.expect_op(")")?;
                    return Ok(expr);
                }
                "[" => {
                    self.advance();
                    let mut items = Vec::new();
                    if !self.check_op("]") {
                        loop {
                            items.push(self.expression()?);
                            if !self.match_op(",") {
                                break;
                            }
                            if self.check_op("]") {
                                break;
                            }
                        }
                    }
                    self.expect_op("]")?;
                    return Ok(Expr::List(items, token.line));
                }
                "{" => {
                    self.advance();
                    let mut pairs = Vec::new();
                    if !self.check_op("}") {
                        loop {
                            let key = self.expression()?;
                            self.expect_op(":")?;
                            let value = self.expression()?;
                            pairs.push((key, value));
                            if !self.match_op(",") {
                                break;
                            }
                            if self.check_op("}") {
                                break;
                            }
                        }
                    }
                    self.expect_op("}")?;
                    return Ok(Expr::Dict(pairs, token.line));
                }
                _ => {}
            }
        }

        self.error(format!("неожиданный элемент {:?}", token.text))
    }
}
