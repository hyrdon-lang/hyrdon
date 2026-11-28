//! Исполнитель Hyrdon.

use std::cell::RefCell;
use std::io::Write;
use std::rc::Rc;

use indexmap::IndexMap;
use num_bigint::{BigInt, Sign};
use num_traits::{One, Signed, ToPrimitive, Zero};

use crate::builtins;
use crate::env::{self, new_env, Env};
use crate::error::{fail, HResult, HyError, Signal};
use crate::parser::{Expr, Lit, Stmt};
use crate::value::{
    equals, hashable_key, key_value, to_str, truthy, Function, Key, Value,
};

pub type BuiltinFn = fn(&mut Interp, Vec<Value>, i64) -> HResult<Value>;

pub struct Interp {
    pub globals: Env,
    pub out: Vec<u8>,
    pub write_to_stdout: bool,
}

impl Interp {
    pub fn new() -> Self {
        let globals = new_env(None);
        for name in builtins::table().keys() {
            env::define(&globals, name, Value::Builtin(Rc::new(name.to_string())), true);
        }
        env::define(&globals, "PI", Value::Float(std::f64::consts::PI), true);
        env::define(&globals, "E", Value::Float(std::f64::consts::E), true);
        env::define(
            &globals,
            "TAU",
            Value::Float(std::f64::consts::TAU),
            true,
        );
        env::define(&globals, "INF", Value::Float(f64::INFINITY), true);
        env::define(&globals, "NAN", Value::Float(f64::NAN), true);
        env::define(&globals, "argv", Value::list(Vec::new()), true);
        Self { globals, out: Vec::new(), write_to_stdout: true }
    }

    pub fn emit(&mut self, text: &str) {
        self.out.extend_from_slice(text.as_bytes());
        if self.write_to_stdout {
            let mut stdout = std::io::stdout();
            let _ = stdout.write_all(text.as_bytes());
            let _ = stdout.flush();
        }
    }

    pub fn run_source(&mut self, source: &str, name: &str) -> Result<Value, Signal> {
        let program = crate::parser::parse(source, name).map_err(Signal::Error)?;
        self.run_program(&program.statements, &self.globals.clone())
    }

    pub fn run_program(&mut self, statements: &[Stmt], env: &Env) -> Result<Value, Signal> {
        let mut last = Value::Null;
        for statement in statements {
            let is_expr = matches!(statement, Stmt::Expr(..));
            let value = self.exec(statement, env)?;
            if is_expr {
                last = value;
            }
        }
        Ok(last)
    }

    pub fn exec_block(&mut self, statements: &[Stmt], env: &Env) -> HResult<()> {
        for statement in statements {
            self.exec(statement, env)?;
        }
        Ok(())
    }

    pub fn exec(&mut self, statement: &Stmt, env: &Env) -> HResult<Value> {
        match statement {
            Stmt::Expr(expr, _) => self.eval(expr, env),
            Stmt::Let { name, expr, is_const, .. } => {
                let value = self.eval(expr, env)?;
                env::define(env, name, value, *is_const);
                Ok(Value::Null)
            }
            Stmt::Assign { target, op, value, line } => {
                let new_value = self.eval(value, env)?;
                self.assign(target, op, new_value, env, *line)
            }
            Stmt::FnDecl { name, params, body, .. } => {
                let function = Function {
                    name: Some(name.clone()),
                    params: params.clone(),
                    body: body.clone(),
                    closure: env.clone(),
                };
                env::define(env, name, Value::Func(Rc::new(function)), false);
                Ok(Value::Null)
            }
            Stmt::If { branches, else_body, .. } => {
                for (cond, body) in branches {
                    let value = self.eval(cond, env)?;
                    if truthy(&value) {
                        let scope = new_env(Some(env.clone()));
                        self.exec_block(body, &scope)?;
                        return Ok(Value::Null);
                    }
                }
                if let Some(body) = else_body {
                    let scope = new_env(Some(env.clone()));
                    self.exec_block(body, &scope)?;
                }
                Ok(Value::Null)
            }
            Stmt::While { cond, body, .. } => {
                loop {
                    let value = self.eval(cond, env)?;
                    if !truthy(&value) {
                        break;
                    }
                    let scope = new_env(Some(env.clone()));
                    match self.exec_block(body, &scope) {
                        Ok(()) => {}
                        Err(Signal::Continue) => continue,
                        Err(Signal::Break) => break,
                        Err(other) => return Err(other),
                    }
                }
                Ok(Value::Null)
            }
            Stmt::For { name, iter, body, line } => {
                let iterable = self.eval(iter, env)?;
                for item in self.iterate(&iterable, *line)? {
                    let scope = new_env(Some(env.clone()));
                    env::define(&scope, name, item, false);
                    match self.exec_block(body, &scope) {
                        Ok(()) => {}
                        Err(Signal::Continue) => continue,
                        Err(Signal::Break) => break,
                        Err(other) => return Err(other),
                    }
                }
                Ok(Value::Null)
            }
            Stmt::Return(expr, _) => {
                let value = match expr {
                    Some(expr) => self.eval(expr, env)?,
                    None => Value::Null,
                };
                Err(Signal::Return(value))
            }
            Stmt::Break(_) => Err(Signal::Break),
            Stmt::Continue(_) => Err(Signal::Continue),
            Stmt::Throw(expr, line) => {
                let value = self.eval(expr, env)?;
                Err(Signal::error(to_str(&value), *line))
            }
            Stmt::Try { body, err_name, handler, final_body, .. } => {
                let result = self.exec_block(body, env);
                let result = match result {
                    Err(Signal::Error(error)) => {
                        let scope = new_env(Some(env.clone()));
                        env::define(&scope, err_name, Value::str(error.message.clone()), false);
                        self.exec_block(handler, &scope)
                    }
                    other => other,
                };
                if !final_body.is_empty() {
                    let scope = new_env(Some(env.clone()));
                    let final_result = self.exec_block(final_body, &scope);
                    if final_result.is_err() {
                        return final_result.map(|_| Value::Null);
                    }
                }
                result.map(|_| Value::Null)
            }
        }
    }

    fn assign(
        &mut self,
        target: &Expr,
        op: &str,
        value: Value,
        env: &Env,
        line: i64,
    ) -> HResult<Value> {
        match target {
            Expr::Ident(name, _) => {
                let value = if op == "=" {
                    value
                } else {
                    let current = env::get(env, name, line)?;
                    self.binop(&op[..op.len() - 1], current, value, line)?
                };
                env::assign(env, name, value.clone(), line)?;
                Ok(value)
            }
            Expr::Index(obj, index, _) => {
                let container = self.eval(obj, env)?;
                let key = self.eval(index, env)?;
                let value = if op == "=" {
                    value
                } else {
                    let current = self.index_get(&container, &key, line)?;
                    self.binop(&op[..op.len() - 1], current, value, line)?
                };
                self.index_set(&container, &key, value.clone(), line)?;
                Ok(value)
            }
            Expr::Attr(obj, name, _) => {
                let container = self.eval(obj, env)?;
                let dict = match &container {
                    Value::Dict(items) => items.clone(),
                    _ => return fail("поле можно задать только у словаря", line),
                };
                let key = Key::Str(name.clone());
                let value = if op == "=" {
                    value
                } else {
                    let current = {
                        let borrowed = dict.borrow();
                        match borrowed.get(&key) {
                            Some(value) => value.clone(),
                            None => {
                                return fail(
                                    format!("поле '{name}' отсутствует в словаре"),
                                    line,
                                )
                            }
                        }
                    };
                    self.binop(&op[..op.len() - 1], current, value, line)?
                };
                dict.borrow_mut().insert(key, value.clone());
                Ok(value)
            }
            _ => fail("недопустимая цель присваивания", line),
        }
    }

    pub fn iterate(&mut self, value: &Value, line: i64) -> HResult<Vec<Value>> {
        match value {
            Value::List(items) => Ok(items.borrow().clone()),
            Value::Str(text) => Ok(text.chars().map(|ch| Value::str(ch.to_string())).collect()),
            Value::Dict(items) => Ok(items
                .borrow()
                .keys()
                .map(key_value)
                .collect()),
            Value::Int(number) => {
                if number.is_negative() {
                    return Ok(Vec::new());
                }
                let limit = number.to_i64().unwrap_or(i64::MAX);
                Ok((0..limit).map(|index| Value::int(index)).collect())
            }
            other => fail(
                format!("нельзя перебирать значение типа {}", other.type_name()),
                line,
            ),
        }
    }

    pub fn eval(&mut self, expr: &Expr, env: &Env) -> HResult<Value> {
        match expr {
            Expr::Lit(literal, _) => Ok(match literal {
                Lit::Null => Value::Null,
                Lit::Bool(flag) => Value::Bool(*flag),
                Lit::Int(number) => Value::Int(number.clone()),
                Lit::Float(number) => Value::Float(*number),
                Lit::Str(text) => Value::str(text.clone()),
            }),
            Expr::Ident(name, line) => env::get(env, name, *line),
            Expr::List(items, _) => {
                let mut values = Vec::with_capacity(items.len());
                for item in items {
                    values.push(self.eval(item, env)?);
                }
                Ok(Value::list(values))
            }
            Expr::Dict(pairs, _) => {
                let mut map: IndexMap<Key, Value> = IndexMap::new();
                for (key, value) in pairs {
                    let key = self.eval(key, env)?;
                    let value = self.eval(value, env)?;
                    map.insert(hashable_key(&key), value);
                }
                Ok(Value::dict(map))
            }
            Expr::Unary(op, operand, line) => {
                let value = self.eval(operand, env)?;
                match op.as_str() {
                    "-" => match value {
                        Value::Int(number) => Ok(Value::Int(-number)),
                        Value::Float(number) => Ok(Value::Float(-number)),
                        other => fail(
                            format!(
                                "операция - требует число, получено {}",
                                other.type_name()
                            ),
                            *line,
                        ),
                    },
                    "+" => match value {
                        Value::Int(_) | Value::Float(_) => Ok(value),
                        other => fail(
                            format!(
                                "операция + требует число, получено {}",
                                other.type_name()
                            ),
                            *line,
                        ),
                    },
                    "!" | "not" => Ok(Value::Bool(!truthy(&value))),
                    "~" => match value {
                        Value::Int(number) => Ok(Value::Int(!number)),
                        _ => fail("операция ~ требует целое число", *line),
                    },
                    _ => fail(format!("неизвестная унарная операция {op:?}"), *line),
                }
            }
            Expr::Logical(op, left, right, _) => {
                let left_value = self.eval(left, env)?;
                if op == "and" {
                    if !truthy(&left_value) {
                        return Ok(left_value);
                    }
                    return self.eval(right, env);
                }
                if truthy(&left_value) {
                    return Ok(left_value);
                }
                self.eval(right, env)
            }
            Expr::Binary(op, left, right, line) => {
                let left_value = self.eval(left, env)?;
                let right_value = self.eval(right, env)?;
                self.binop(op, left_value, right_value, *line)
            }
            Expr::Ternary(cond, then, otherwise, _) => {
                let value = self.eval(cond, env)?;
                if truthy(&value) {
                    self.eval(then, env)
                } else {
                    self.eval(otherwise, env)
                }
            }
            Expr::Call(callee, args, line) => {
                let callee = self.eval(callee, env)?;
                let mut values = Vec::with_capacity(args.len());
                for arg in args {
                    values.push(self.eval(arg, env)?);
                }
                self.call_value(callee, values, *line)
            }
            Expr::Attr(obj, name, line) => {
                let value = self.eval(obj, env)?;
                match &value {
                    Value::Dict(items) => {
                        let borrowed = items.borrow();
                        if let Some(found) = borrowed.get(&Key::Str(name.clone())) {
                            return Ok(found.clone());
                        }
                    }
                    _ => {}
                }
                if builtins::table().contains_key(name.as_str()) {
                    return Ok(Value::Bound(Rc::new(name.clone()), Rc::new(value)));
                }
                match &value {
                    Value::Dict(_) => fail(format!("поле '{name}' отсутствует в словаре"), *line),
                    other => fail(
                        format!("у типа {} нет поля '{name}'", other.type_name()),
                        *line,
                    ),
                }
            }
            Expr::Index(obj, index, line) => {
                let container = self.eval(obj, env)?;
                let key = self.eval(index, env)?;
                self.index_get(&container, &key, *line)
            }
            Expr::Lambda(params, body, _) => Ok(Value::Func(Rc::new(Function {
                name: None,
                params: params.clone(),
                body: body.clone(),
                closure: env.clone(),
            }))),
        }
    }

    pub fn index_get(&mut self, obj: &Value, index: &Value, line: i64) -> HResult<Value> {
        match obj {
            Value::List(items) => {
                let position = self.position(index, items.borrow().len(), line)?;
                Ok(items.borrow()[position].clone())
            }
            Value::Str(text) => {
                let chars: Vec<char> = text.chars().collect();
                let position = self.position(index, chars.len(), line)?;
                Ok(Value::str(chars[position].to_string()))
            }
            Value::Dict(items) => {
                let key = hashable_key(index);
                let borrowed = items.borrow();
                match borrowed.get(&key) {
                    Some(value) => Ok(value.clone()),
                    None => fail(
                        format!("ключ {} отсутствует в словаре", crate::value::repr_value(index)),
                        line,
                    ),
                }
            }
            other => fail(
                format!("индексация недоступна для типа {}", other.type_name()),
                line,
            ),
        }
    }

    fn position(&self, index: &Value, length: usize, line: i64) -> HResult<usize> {
        let number = match index {
            Value::Int(number) => number,
            _ => return fail("индекс должен быть целым числом", line),
        };
        let raw = match number.to_i64() {
            Some(value) => value,
            None => return fail("индекс слишком большой", line),
        };
        let position = if raw < 0 { raw + length as i64 } else { raw };
        if position < 0 || position >= length as i64 {
            return fail(
                format!("индекс {raw} вне диапазона (длина {length})"),
                line,
            );
        }
        Ok(position as usize)
    }

    pub fn index_set(
        &mut self,
        obj: &Value,
        index: &Value,
        value: Value,
        line: i64,
    ) -> HResult<()> {
        match obj {
            Value::List(items) => {
                let length = items.borrow().len();
                let position = self.position(index, length, line)?;
                items.borrow_mut()[position] = value;
                Ok(())
            }
            Value::Dict(items) => {
                items.borrow_mut().insert(hashable_key(index), value);
                Ok(())
            }
            other => fail(
                format!("нельзя изменить элемент типа {}", other.type_name()),
                line,
            ),
        }
    }

    pub fn call_value(&mut self, callee: Value, args: Vec<Value>, line: i64) -> HResult<Value> {
        match callee {
            Value::Func(function) => self.call_hyrdon(&function, args, line),
            Value::Native(function) => match (function.func)(self, args) {
                Ok(value) => Ok(value),
                Err(Signal::Error(mut error)) => {
                    if error.line == 0 {
                        error.line = line;
                    }
                    Err(Signal::Error(error))
                }
                Err(other) => Err(other),
            },
            Value::Builtin(name) => {
                let function = builtins::table().get(name.as_str()).copied();
                match function {
                    Some(function) => function(self, args, line),
                    None => fail(format!("неизвестная функция '{name}'"), line),
                }
            }
            Value::Bound(name, receiver) => {
                let function = builtins::table().get(name.as_str()).copied();
                match function {
                    Some(function) => {
                        let mut values = Vec::with_capacity(args.len() + 1);
                        values.push((*receiver).clone());
                        values.extend(args);
                        function(self, values, line)
                    }
                    None => fail(format!("неизвестная функция '{name}'"), line),
                }
            }
            other => fail(
                format!("значение типа {} нельзя вызвать", other.type_name()),
                line,
            ),
        }
    }

    pub fn call_hyrdon(
        &mut self,
        function: &Rc<Function>,
        args: Vec<Value>,
        line: i64,
    ) -> HResult<Value> {
        let params = &function.params;
        if args.len() > params.len() {
            return fail(
                format!(
                    "функция {} ожидает не более {} аргументов, передано {}",
                    function.name.clone().unwrap_or_else(|| "lambda".to_string()),
                    params.len(),
                    args.len()
                ),
                line,
            );
        }
        let required = params.iter().filter(|param| param.default.is_none()).count();
        if args.len() < required {
            return fail(
                format!(
                    "функция {} ожидает минимум {} аргументов, передано {}",
                    function.name.clone().unwrap_or_else(|| "lambda".to_string()),
                    required,
                    args.len()
                ),
                line,
            );
        }

        let scope = new_env(Some(function.closure.clone()));
        for (index, param) in params.iter().enumerate() {
            if index < args.len() {
                env::define(&scope, &param.name, args[index].clone(), false);
            } else if let Some(default) = &param.default {
                let value = self.eval(default, &scope)?;
                env::define(&scope, &param.name, value, false);
            }
        }

        match self.run_block_collect(&function.body, &scope) {
            Ok(value) => Ok(value),
            Err(Signal::Return(value)) => Ok(value),
            Err(Signal::Error(mut error)) => {
                error
                    .frames
                    .push((function.name.clone().unwrap_or_else(|| "lambda".to_string()), line));
                Err(Signal::Error(error))
            }
            Err(other) => Err(other),
        }
    }

    fn run_block_collect(&mut self, body: &[Stmt], env: &Env) -> HResult<Value> {
        let mut last = Value::Null;
        for statement in body {
            last = self.exec(statement, env)?;
        }
        Ok(last)
    }

    pub fn binop(&mut self, op: &str, left: Value, right: Value, line: i64) -> HResult<Value> {
        match op {
            "==" => return Ok(Value::Bool(equals(&left, &right))),
            "!=" => return Ok(Value::Bool(!equals(&left, &right))),
            "in" => return self.contains(&right, &left, line).map(Value::Bool),
            "not in" => return self.contains(&right, &left, line).map(|found| Value::Bool(!found)),
            _ => {}
        }

        if let (Value::Int(a), Value::Int(b)) = (&left, &right) {
            match op {
                "+" => return Ok(Value::Int(a + b)),
                "-" => return Ok(Value::Int(a - b)),
                "*" => return Ok(Value::Int(a * b)),
                "//" => {
                    if b.is_zero() {
                        return fail("деление на ноль", line);
                    }
                    return Ok(Value::Int(a / b));
                }
                "%" => {
                    if b.is_zero() {
                        return fail("остаток от деления на ноль", line);
                    }
                    return Ok(Value::Int(a % b));
                }
                "**" => {
                    if b.is_negative() {
                        let base = a.to_f64().unwrap_or(0.0);
                        let exponent = b.to_f64().unwrap_or(0.0);
                        return Ok(Value::Float(base.powf(exponent)));
                    }
                    let exponent = match b.to_u32() {
                        Some(value) => value,
                        None => return fail("слишком большая степень", line),
                    };
                    return Ok(Value::Int(a.pow(exponent)));
                }
                "&" => return Ok(Value::Int(a & b)),
                "|" => return Ok(Value::Int(a | b)),
                "^" => return Ok(Value::Int(a ^ b)),
                "<<" => {
                    let shift = b.to_u32().unwrap_or(0);
                    return Ok(Value::Int(a << shift));
                }
                ">>" => {
                    let shift = b.to_u32().unwrap_or(0);
                    return Ok(Value::Int(a >> shift));
                }
                "<" => return Ok(Value::Bool(a < b)),
                "<=" => return Ok(Value::Bool(a <= b)),
                ">" => return Ok(Value::Bool(a > b)),
                ">=" => return Ok(Value::Bool(a >= b)),
                _ => {}
            }
        }

        if left.is_number() && right.is_number() {
            let a = left.as_number().unwrap_or(0.0);
            let b = right.as_number().unwrap_or(0.0);
            return match op {
                "+" => Ok(Value::Float(a + b)),
                "-" => Ok(Value::Float(a - b)),
                "*" => Ok(Value::Float(a * b)),
                "/" => {
                    if b == 0.0 {
                        fail("деление на ноль", line)
                    } else {
                        Ok(Value::Float(a / b))
                    }
                }
                "//" => {
                    if b == 0.0 {
                        fail("деление на ноль", line)
                    } else {
                        Ok(Value::Float((a / b).floor()))
                    }
                }
                "%" => {
                    if b == 0.0 {
                        fail("остаток от деления на ноль", line)
                    } else {
                        Ok(Value::Float(a % b))
                    }
                }
                "**" => Ok(Value::Float(a.powf(b))),
                "<" => Ok(Value::Bool(a < b)),
                "<=" => Ok(Value::Bool(a <= b)),
                ">" => Ok(Value::Bool(a > b)),
                ">=" => Ok(Value::Bool(a >= b)),
                _ => fail(format!("неизвестная операция {op:?}"), line),
            };
        }

        match op {
            "+" => match (&left, &right) {
                (Value::Str(a), Value::Str(b)) => {
                    Ok(Value::str(format!("{}{}", a, b)))
                }
                (Value::List(a), Value::List(b)) => {
                    let mut items = a.borrow().clone();
                    items.extend(b.borrow().iter().cloned());
                    Ok(Value::list(items))
                }
                (Value::Dict(a), Value::Dict(b)) => {
                    let mut merged = a.borrow().clone();
                    for (key, value) in b.borrow().iter() {
                        merged.insert(key.clone(), value.clone());
                    }
                    Ok(Value::dict(merged))
                }
                _ => fail(
                    format!(
                        "нельзя сложить {} и {}",
                        left.type_name(),
                        right.type_name()
                    ),
                    line,
                ),
            },
            "*" => match (&left, &right) {
                (Value::Str(text), Value::Int(count)) => {
                    Ok(Value::str(repeat_text(text, count, line)?))
                }
                (Value::Int(count), Value::Str(text)) => {
                    Ok(Value::str(repeat_text(text, count, line)?))
                }
                (Value::List(items), Value::Int(count)) => {
                    let count = count.to_i64().unwrap_or(0).max(0) as usize;
                    let mut result = Vec::new();
                    for _ in 0..count {
                        result.extend(items.borrow().iter().cloned());
                    }
                    Ok(Value::list(result))
                }
                (Value::Int(count), Value::List(items)) => {
                    let count = count.to_i64().unwrap_or(0).max(0) as usize;
                    let mut result = Vec::new();
                    for _ in 0..count {
                        result.extend(items.borrow().iter().cloned());
                    }
                    Ok(Value::list(result))
                }
                _ => fail(
                    format!(
                        "нельзя умножить {} на {}",
                        left.type_name(),
                        right.type_name()
                    ),
                    line,
                ),
            },
            "/" => {
                if !left.is_number() && !right.is_number() {
                    fail(
                        format!(
                            "операция / требует число, получено {}",
                            left.type_name()
                        ),
                        line,
                    )
                } else {
                    let a = left.as_number().unwrap_or(0.0);
                    let b = right.as_number().unwrap_or(0.0);
                    if b == 0.0 {
                        fail("деление на ноль", line)
                    } else {
                        Ok(Value::Float(a / b))
                    }
                }
            }
            "<" | "<=" | ">" | ">=" => match (&left, &right) {
                (Value::Str(a), Value::Str(b)) => {
                    let result = match op {
                        "<" => a < b,
                        "<=" => a <= b,
                        ">" => a > b,
                        _ => a >= b,
                    };
                    Ok(Value::Bool(result))
                }
                _ => fail(
                    format!(
                        "нельзя сравнить {} и {}",
                        left.type_name(),
                        right.type_name()
                    ),
                    line,
                ),
            },
            _ => fail(format!("неизвестная операция {op:?}"), line),
        }
    }

    fn contains(&mut self, container: &Value, item: &Value, line: i64) -> HResult<bool> {
        match container {
            Value::List(items) => Ok(items.borrow().iter().any(|value| equals(value, item))),
            Value::Str(text) => match item {
                Value::Str(needle) => Ok(text.contains(&***needle)),
                _ => fail("в строке можно искать только строку", line),
            },
            Value::Dict(items) => Ok(items.borrow().contains_key(&hashable_key(item))),
            other => fail(
                format!("операция 'in' не работает с типом {}", other.type_name()),
                line,
            ),
        }
    }

    pub fn as_text(&self, value: &Value, line: i64) -> HResult<String> {
        match value {
            Value::Str(text) => Ok((**text).clone()),
            other => fail(
                format!("строка ожидалась, получено {}", other.type_name()),
                line,
            ),
        }
    }

    pub fn to_number(&self, value: &Value, line: i64) -> HResult<Value> {
        match value {
            Value::Int(_) | Value::Float(_) => Ok(value.clone()),
            Value::Str(text) => {
                let trimmed = text.trim();
                if let Ok(number) = trimmed.parse::<BigInt>() {
                    return Ok(Value::Int(number));
                }
                if let Ok(number) = trimmed.parse::<f64>() {
                    return Ok(Value::Float(number));
                }
                fail(format!("строка {text:?} не является числом"), line)
            }
            other => fail(
                format!("нельзя преобразовать {}", other.type_name()),
                line,
            ),
        }
    }
}

fn repeat_text(text: &str, count: &BigInt, line: i64) -> HResult<String> {
    if count.is_negative() {
        return Ok(String::new());
    }
    match count.to_usize() {
        Some(times) => Ok(text.repeat(times)),
        None => fail("слишком большое число повторений", line),
    }
}

pub fn error_to_string(error: &HyError, source_name: &str, lines: &[&str]) -> String {
    let mut parts = Vec::new();
    let where_text = if error.line > 0 {
        format!("{source_name}, строка {}", error.line)
    } else {
        source_name.to_string()
    };
    parts.push(format!("Ошибка выполнения ({where_text}): {}", error.message));
    if error.line > 0 {
        let index = (error.line - 1) as usize;
        if let Some(text) = lines.get(index) {
            parts.push(format!("  {:>4} | {}", error.line, text));
            let indent = text.chars().take_while(|ch| ch.is_whitespace()).count();
            let width = text.chars().count().saturating_sub(indent).clamp(1, 60);
            parts.push(format!(
                "{}{}",
                " ".repeat(9 + indent),
                "^".repeat(width)
            ));
        }
    }
    for (name, line) in &error.frames {
        parts.push(format!("  вызов: {name} (строка {line})"));
    }
    parts.join("\n")
}

#[allow(dead_code)]
fn _unused(_: Sign, _: BigInt) {}
