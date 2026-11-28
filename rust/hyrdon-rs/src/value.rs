//! Значения Hyrdon, их печать и сравнение.

use std::cell::RefCell;
use std::rc::Rc;

use indexmap::IndexMap;
use num_bigint::BigInt;
use num_traits::{Signed, ToPrimitive, Zero};

use crate::env::Env;
use crate::parser::{Param, Stmt};

pub struct NativeFunc {
    pub name: String,
    pub func: Box<dyn Fn(&mut crate::interp::Interp, Vec<Value>) -> crate::error::HResult<Value>>,
}

pub struct Function {
    pub name: Option<String>,
    pub params: Vec<Param>,
    pub body: Vec<Stmt>,
    pub closure: Env,
}

#[derive(Clone)]
pub enum Value {
    Null,
    Bool(bool),
    Int(BigInt),
    Float(f64),
    Str(Rc<String>),
    List(Rc<RefCell<Vec<Value>>>),
    Dict(Rc<RefCell<IndexMap<Key, Value>>>),
    Func(Rc<Function>),
    Native(Rc<NativeFunc>),
    Builtin(Rc<String>),
    Bound(Rc<String>, Rc<Value>),
}

impl std::fmt::Debug for Value {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(&repr_value(self))
    }
}

/// Ключ словаря: скаляры сохраняют тип, остальные значения приводятся к строке.
#[derive(Clone, PartialEq, Eq, Hash)]
pub enum Key {
    Null,
    Bool(bool),
    Int(BigInt),
    Float(u64),
    Str(String),
}

impl Value {
    pub fn str(value: impl Into<String>) -> Value {
        Value::Str(Rc::new(value.into()))
    }

    pub fn list(items: Vec<Value>) -> Value {
        Value::List(Rc::new(RefCell::new(items)))
    }

    pub fn dict(items: IndexMap<Key, Value>) -> Value {
        Value::Dict(Rc::new(RefCell::new(items)))
    }

    pub fn native<F>(name: &str, func: F) -> Value
    where
        F: Fn(&mut crate::interp::Interp, Vec<Value>) -> crate::error::HResult<Value> + 'static,
    {
        Value::Native(Rc::new(NativeFunc {
            name: name.to_string(),
            func: Box::new(func),
        }))
    }

    pub fn int(value: impl Into<BigInt>) -> Value {
        Value::Int(value.into())
    }

    pub fn type_name(&self) -> &'static str {
        match self {
            Value::Null => "null",
            Value::Bool(_) => "bool",
            Value::Int(_) => "int",
            Value::Float(_) => "float",
            Value::Str(_) => "string",
            Value::List(_) => "list",
            Value::Dict(_) => "dict",
            Value::Func(_) | Value::Native(_) | Value::Builtin(_) | Value::Bound(..) => "function",
        }
    }

    pub fn as_number(&self) -> Option<f64> {
        match self {
            Value::Int(value) => value.to_f64(),
            Value::Float(value) => Some(*value),
            _ => None,
        }
    }

    pub fn is_number(&self) -> bool {
        matches!(self, Value::Int(_) | Value::Float(_))
    }

    pub fn as_int(&self) -> Option<BigInt> {
        match self {
            Value::Int(value) => Some(value.clone()),
            _ => None,
        }
    }
}

pub fn truthy(value: &Value) -> bool {
    match value {
        Value::Null => false,
        Value::Bool(flag) => *flag,
        Value::Int(number) => !number.is_zero(),
        Value::Float(number) => *number != 0.0,
        Value::Str(text) => !text.is_empty(),
        Value::List(items) => !items.borrow().is_empty(),
        Value::Dict(items) => !items.borrow().is_empty(),
        _ => true,
    }
}

pub fn equals(left: &Value, right: &Value) -> bool {
    match (left, right) {
        (Value::Null, Value::Null) => true,
        (Value::Null, _) | (_, Value::Null) => false,
        (Value::Bool(a), Value::Bool(b)) => a == b,
        (Value::Bool(_), _) | (_, Value::Bool(_)) => false,
        (Value::Int(a), Value::Int(b)) => a == b,
        (Value::Float(a), Value::Float(b)) => a == b,
        (Value::Int(a), Value::Float(b)) | (Value::Float(b), Value::Int(a)) => {
            match a.to_f64() {
                Some(number) => number == *b,
                None => false,
            }
        }
        (Value::Str(a), Value::Str(b)) => a == b,
        (Value::List(a), Value::List(b)) => {
            let a = a.borrow();
            let b = b.borrow();
            a.len() == b.len() && a.iter().zip(b.iter()).all(|(x, y)| equals(x, y))
        }
        (Value::Dict(a), Value::Dict(b)) => {
            let a = a.borrow();
            let b = b.borrow();
            if a.len() != b.len() {
                return false;
            }
            a.iter()
                .all(|(key, value)| b.get(key).map(|other| equals(value, other)).unwrap_or(false))
        }
        (Value::Func(a), Value::Func(b)) => Rc::ptr_eq(a, b),
        (Value::Native(a), Value::Native(b)) => Rc::ptr_eq(a, b),
        (Value::Builtin(a), Value::Builtin(b)) => a == b,
        _ => false,
    }
}

pub fn hashable_key(value: &Value) -> Key {
    match value {
        Value::Null => Key::Null,
        Value::Bool(flag) => Key::Bool(*flag),
        Value::Int(number) => Key::Int(number.clone()),
        Value::Float(number) => Key::Float(number.to_bits()),
        Value::Str(text) => Key::Str((**text).clone()),
        other => Key::Str(to_str(other)),
    }
}

pub fn key_value(key: &Key) -> Value {
    match key {
        Key::Null => Value::Null,
        Key::Bool(flag) => Value::Bool(*flag),
        Key::Int(number) => Value::Int(number.clone()),
        Key::Float(bits) => Value::Float(f64::from_bits(*bits)),
        Key::Str(text) => Value::str(text.clone()),
    }
}

pub fn repr_value(value: &Value) -> String {
    match value {
        Value::Null => "null".to_string(),
        Value::Bool(true) => "true".to_string(),
        Value::Bool(false) => "false".to_string(),
        Value::Int(number) => number.to_string(),
        Value::Float(number) => format_float(*number),
        Value::Str(text) => quote(text),
        Value::List(items) => {
            let parts: Vec<String> = items.borrow().iter().map(repr_value).collect();
            format!("[{}]", parts.join(", "))
        }
        Value::Dict(items) => {
            let parts: Vec<String> = items
                .borrow()
                .iter()
                .map(|(key, value)| format!("{}: {}", repr_value(&key_value(key)), repr_value(value)))
                .collect();
            format!("{{{}}}", parts.join(", "))
        }
        Value::Func(function) => match &function.name {
            Some(name) => format!("<function {name}>"),
            None => "<function lambda>".to_string(),
        },
        Value::Native(function) => format!("<function {}>", function.name),
        Value::Builtin(name) => format!("<builtin {name}>"),
        Value::Bound(name, _) => format!("<bound {name}>"),
    }
}

/// Печать для print/str: строки без кавычек.
pub fn to_str(value: &Value) -> String {
    match value {
        Value::Str(text) => (**text).clone(),
        other => repr_value(other),
    }
}

pub fn format_float(number: f64) -> String {
    if number.is_nan() {
        return "nan".to_string();
    }
    if number.is_infinite() {
        return if number > 0.0 { "inf".to_string() } else { "-inf".to_string() };
    }
    let text = format!("{number}");
    if text.contains('.') || text.contains('e') || text.contains('E') {
        text
    } else {
        format!("{text}.0")
    }
}

pub fn quote(text: &str) -> String {
    let mut out = String::with_capacity(text.len() + 2);
    out.push('"');
    for ch in text.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\t' => out.push_str("\\t"),
            '\r' => out.push_str("\\r"),
            other => out.push(other),
        }
    }
    out.push('"');
    out
}

/// Число в читаемом виде: 1000000 → "1 000 000".
pub fn format_number(value: &Value) -> String {
    let text = match value {
        Value::Int(number) => number.to_string(),
        Value::Float(number) => format_float(*number),
        other => return to_str(other),
    };
    let (sign, digits) = match text.strip_prefix('-') {
        Some(rest) => ("-", rest),
        None => ("", text.as_str()),
    };
    let (whole, tail) = match digits.find('.') {
        Some(index) => digits.split_at(index),
        None => (digits, ""),
    };
    let mut grouped = String::new();
    let chars: Vec<char> = whole.chars().collect();
    for (index, ch) in chars.iter().enumerate() {
        if index > 0 && (chars.len() - index) % 3 == 0 {
            grouped.push('\u{2009}');
        }
        grouped.push(*ch);
    }
    format!("{sign}{grouped}{tail}")
}

pub fn abs_int(value: &BigInt) -> BigInt {
    value.abs()
}
