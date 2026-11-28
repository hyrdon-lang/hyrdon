//! Встроенные функции Hyrdon (порт стандартной библиотеки).

use std::collections::HashMap;
use std::io::BufRead;
use std::sync::OnceLock;

use num_bigint::BigInt;
use num_traits::{Signed, ToPrimitive, Zero};

use crate::error::{fail, HResult, Signal};
use crate::interp::{BuiltinFn, Interp};
use crate::value::{
    format_number, hashable_key, key_value, to_str, truthy, Value,
};

pub fn table() -> &'static HashMap<&'static str, BuiltinFn> {
    static TABLE: OnceLock<HashMap<&'static str, BuiltinFn>> = OnceLock::new();
    TABLE.get_or_init(build)
}

macro_rules! entries {
    ($($name:literal => $func:path),* $(,)?) => {{
        let mut map: HashMap<&'static str, BuiltinFn> = HashMap::new();
        $( map.insert($name, $func as BuiltinFn); )*
        map
    }};
}

fn build() -> HashMap<&'static str, BuiltinFn> {
    let mut map = entries! {
        "print" => b_print,
        "write" => b_write,
        "len" => b_len,
        "range" => b_range,
        "push" => b_push,
        "pop" => b_pop,
        "insert" => b_insert,
        "remove" => b_remove,
        "keys" => b_keys,
        "values" => b_values,
        "has" => b_has,
        "has_key" => b_has,
        "get" => b_get,
        "type" => b_type,
        "is_int" => b_is_int,
        "is_number" => b_is_number,
        "is_num" => b_is_number,
        "is_str" => b_is_str,
        "is_string" => b_is_str,
        "is_list" => b_is_list,
        "is_dict" => b_is_dict,
        "int" => b_int,
        "to_int" => b_int,
        "float" => b_float,
        "to_float" => b_float,
        "parse_int" => b_parse_int,
        "parse_float" => b_parse_float,
        "str" => b_str,
        "to_str" => b_str,
        "bool" => b_bool,
        "fmt" => b_fmt,
        "join" => b_join,
        "split" => b_split,
        "strip" => b_strip,
        "trim" => b_strip,
        "lower" => b_lower,
        "upper" => b_upper,
        "replace" => b_replace,
        "find" => b_find,
        "find_index" => b_find_index,
        "contains" => b_contains,
        "starts_with" => b_starts_with,
        "ends_with" => b_ends_with,
        "slice" => b_slice,
        "substr" => b_substr,
        "repeat" => b_repeat,
        "reverse" => b_reverse,
        "sort" => b_sort,
        "sort_by" => b_sort_by,
        "unique" => b_unique,
        "map" => b_map,
        "filter" => b_filter,
        "reduce" => b_reduce,
        "sum" => b_sum,
        "min" => b_min,
        "max" => b_max,
        "abs" => b_abs,
        "round" => b_round,
        "floor" => b_floor,
        "ceil" => b_ceil,
        "sqrt" => b_sqrt,
        "sin" => b_sin,
        "cos" => b_cos,
        "tan" => b_tan,
        "log" => b_log,
        "exp" => b_exp,
        "pow" => b_pow,
        "gcd" => b_gcd,
        "lcm" => b_lcm,
        "mean" => b_mean,
        "median" => b_median,
        "head" => b_head,
        "tail" => b_tail,
        "take" => b_take,
        "drop" => b_drop,
        "zip" => b_zip,
        "all" => b_all,
        "any" => b_any,
        "count" => b_count,
        "words" => b_words,
        "chunk" => b_chunk,
        "flatten" => b_flatten,
        "hex" => b_hex,
        "bin" => b_bin,
        "chr" => b_chr,
        "ord" => b_ord,
        "format_number" => b_format_number,
        "now" => b_now,
        "sleep" => b_sleep,
        "read_line" => b_read_line,
        "exit" => b_exit,
    };
    crate::builtins_extra::register(&mut map);
    crate::builtins_more::register(&mut map);
    map
}

// --- помощники -------------------------------------------------------------

fn arg(args: &[Value], index: usize, line: i64, name: &str) -> HResult<Value> {
    match args.get(index) {
        Some(value) => Ok(value.clone()),
        None => fail(format!("{name}: не хватает аргумента #{}", index + 1), line),
    }
}

fn opt_arg(args: &[Value], index: usize) -> Option<&Value> {
    args.get(index)
}

fn as_str(value: &Value, line: i64, name: &str) -> HResult<String> {
    match value {
        Value::Str(text) => Ok((**text).clone()),
        other => fail(
            format!("{name}: ожидалась строка, получено {}", other.type_name()),
            line,
        ),
    }
}

fn as_text(value: &Value) -> String {
    to_str(value)
}

fn as_list(value: &Value, line: i64, name: &str) -> HResult<std::rc::Rc<std::cell::RefCell<Vec<Value>>>> {
    match value {
        Value::List(items) => Ok(items.clone()),
        other => fail(
            format!("{name}: ожидался список, получено {}", other.type_name()),
            line,
        ),
    }
}

fn as_int(value: &Value, line: i64, name: &str) -> HResult<BigInt> {
    if let Value::Int(number) = value {
        return Ok(number.clone());
    }
    fail(
        format!("{name}: ожидалось целое число, получено {}", value.type_name()),
        line,
    )
}

fn as_number(value: &Value, line: i64, name: &str) -> HResult<f64> {
    match value.as_number() {
        Some(number) => Ok(number),
        None => fail(
            format!("{name}: ожидалось число, получено {}", value.type_name()),
            line,
        ),
    }
}

fn to_int_value(value: &Value, line: i64) -> HResult<Value> {
    match value {
        Value::Int(_) => Ok(value.clone()),
        Value::Float(number) => Ok(Value::Int(BigInt::from(*number as i64))),
        Value::Bool(flag) => Ok(Value::Int(BigInt::from(i64::from(*flag)))),
        Value::Str(text) => {
            let trimmed = text.trim();
            match trimmed.parse::<BigInt>() {
                Ok(number) => Ok(Value::Int(number)),
                Err(_) => fail(format!("не число: {trimmed:?}"), line),
            }
        }
        other => fail(
            format!("нельзя преобразовать {} в int", other.type_name()),
            line,
        ),
    }
}

// --- вывод -----------------------------------------------------------------

fn b_print(interp: &mut Interp, args: Vec<Value>, _line: i64) -> HResult<Value> {
    let text: Vec<String> = args.iter().map(as_text).collect();
    interp.emit(&text.join(" "));
    interp.emit("\n");
    Ok(Value::Null)
}

fn b_write(interp: &mut Interp, args: Vec<Value>, _line: i64) -> HResult<Value> {
    let text: Vec<String> = args.iter().map(as_text).collect();
    interp.emit(&text.join(" "));
    Ok(Value::Null)
}

// --- базовое ---------------------------------------------------------------

fn b_len(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "len")?;
    let length = match &value {
        Value::Str(text) => text.chars().count(),
        Value::List(items) => items.borrow().len(),
        Value::Dict(items) => items.borrow().len(),
        other => {
            return fail(
                format!("len: нет длины у типа {}", other.type_name()),
                line,
            )
        }
    };
    Ok(Value::int(length as i64))
}

fn b_range(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let start;
    let stop;
    let step;
    if args.len() == 1 {
        start = BigInt::zero();
        stop = as_int(&arg(&args, 0, line, "range")?, line, "range")?;
        step = BigInt::from(1);
    } else {
        start = as_int(&arg(&args, 0, line, "range")?, line, "range")?;
        stop = as_int(&arg(&args, 1, line, "range")?, line, "range")?;
        step = match opt_arg(&args, 2) {
            Some(value) => as_int(value, line, "range")?,
            None => BigInt::from(1),
        };
    }
    if step.is_zero() {
        return fail("range: шаг не может быть нулём", line);
    }
    let mut items = Vec::new();
    let mut current = start;
    let positive = step.is_positive();
    while (positive && current < stop) || (!positive && current > stop) {
        items.push(Value::Int(current.clone()));
        current += &step;
    }
    Ok(Value::list(items))
}

fn b_push(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let list = as_list(&arg(&args, 0, line, "push")?, line, "push")?;
    let value = arg(&args, 1, line, "push")?;
    list.borrow_mut().push(value);
    Ok(Value::Null)
}

fn b_pop(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let list = as_list(&arg(&args, 0, line, "pop")?, line, "pop")?;
    let index = match opt_arg(&args, 1) {
        Some(value) => as_int(value, line, "pop")?.to_i64().unwrap_or(-1),
        None => -1,
    };
    let mut borrowed = list.borrow_mut();
    if borrowed.is_empty() {
        return fail("pop: список пуст", line);
    }
    let position = if index < 0 {
        (borrowed.len() as i64 + index).max(0) as usize
    } else {
        index as usize
    };
    if position >= borrowed.len() {
        return fail("pop: индекс вне диапазона", line);
    }
    Ok(borrowed.remove(position))
}

fn b_insert(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let list = as_list(&arg(&args, 0, line, "insert")?, line, "insert")?;
    let index = as_int(&arg(&args, 1, line, "insert")?, line, "insert")?;
    let value = arg(&args, 2, line, "insert")?;
    let mut borrowed = list.borrow_mut();
    let position = index.to_i64().unwrap_or(0).max(0) as usize;
    let position = position.min(borrowed.len());
    borrowed.insert(position, value);
    Ok(Value::Null)
}

fn b_remove(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let list = as_list(&arg(&args, 0, line, "remove")?, line, "remove")?;
    let value = arg(&args, 1, line, "remove")?;
    let mut borrowed = list.borrow_mut();
    let position = borrowed
        .iter()
        .position(|item| crate::value::equals(item, &value));
    match position {
        Some(index) => Ok(borrowed.remove(index)),
        None => fail("remove: элемента нет в списке", line),
    }
}

// --- словари ---------------------------------------------------------------

fn b_keys(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "keys")?;
    match &value {
        Value::Dict(items) => Ok(Value::list(
            items.borrow().keys().map(key_value).collect(),
        )),
        other => fail(
            format!("keys: ожидался словарь, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_values(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "values")?;
    match &value {
        Value::Dict(items) => Ok(Value::list(items.borrow().values().cloned().collect())),
        other => fail(
            format!("values: ожидался словарь, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_has(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "has")?;
    let key = arg(&args, 1, line, "has")?;
    match &value {
        Value::Dict(items) => Ok(Value::Bool(
            items.borrow().contains_key(&hashable_key(&key)),
        )),
        Value::List(items) => Ok(Value::Bool(
            items
                .borrow()
                .iter()
                .any(|item| crate::value::equals(item, &key)),
        )),
        Value::Str(text) => {
            let needle = as_str(&key, line, "has")?;
            Ok(Value::Bool(text.contains(&needle)))
        }
        other => fail(
            format!("has: ожидался словарь, список или строка, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_get(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "get")?;
    let key = arg(&args, 1, line, "get")?;
    let default = opt_arg(&args, 2).cloned().unwrap_or(Value::Null);
    match &value {
        Value::Dict(items) => Ok(items
            .borrow()
            .get(&hashable_key(&key))
            .cloned()
            .unwrap_or(default)),
        other => fail(
            format!("get: ожидался словарь, получено {}", other.type_name()),
            line,
        ),
    }
}

// --- типы и преобразования --------------------------------------------------

fn b_type(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::str(arg(&args, 0, line, "type")?.type_name()))
}

fn b_is_int(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "is_int")?;
    Ok(Value::Bool(matches!(value, Value::Int(_))))
}

fn b_is_number(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(arg(&args, 0, line, "is_number")?.is_number()))
}

fn b_is_str(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(matches!(
        arg(&args, 0, line, "is_str")?,
        Value::Str(_)
    )))
}

fn b_is_list(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(matches!(
        arg(&args, 0, line, "is_list")?,
        Value::List(_)
    )))
}

fn b_is_dict(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(matches!(
        arg(&args, 0, line, "is_dict")?,
        Value::Dict(_)
    )))
}

fn b_int(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    to_int_value(&arg(&args, 0, line, "int")?, line)
}

fn b_float(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "float")?;
    match &value {
        Value::Int(number) => Ok(Value::Float(number.to_f64().unwrap_or(0.0))),
        Value::Float(_) => Ok(value),
        Value::Bool(flag) => Ok(Value::Float(if *flag { 1.0 } else { 0.0 })),
        Value::Str(text) => match text.trim().parse::<f64>() {
            Ok(number) => Ok(Value::Float(number)),
            Err(_) => fail(format!("не число: {text:?}"), line),
        },
        other => fail(
            format!("нельзя преобразовать {} в float", other.type_name()),
            line,
        ),
    }
}

fn b_parse_int(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "parse_int")?, line, "parse_int")?;
    let base = match opt_arg(&args, 1) {
        Some(value) => as_int(value, line, "parse_int")?.to_u32().unwrap_or(10),
        None => 10,
    };
    match BigInt::parse_bytes(text.trim().as_bytes(), base) {
        Some(number) => Ok(Value::Int(number)),
        None => fail(format!("parse_int: {text:?} не является числом"), line),
    }
}

fn b_parse_float(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "parse_float")?, line, "parse_float")?;
    match text.trim().parse::<f64>() {
        Ok(number) => Ok(Value::Float(number)),
        Err(_) => fail(format!("parse_float: {text:?} не является числом"), line),
    }
}

fn b_str(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::str(to_str(&arg(&args, 0, line, "str")?)))
}

fn b_bool(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(truthy(&arg(&args, 0, line, "bool")?)))
}

// --- строки ----------------------------------------------------------------

fn b_fmt(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let template = as_str(&arg(&args, 0, line, "fmt")?, line, "fmt")?;
    let mut result = String::new();
    let mut next = 1;
    let mut chars = template.chars().peekable();
    while let Some(ch) = chars.next() {
        if ch == '{' && chars.peek() == Some(&'}') {
            chars.next();
            if next < args.len() {
                result.push_str(&as_text(&args[next]));
                next += 1;
            } else {
                result.push_str("{}");
            }
        } else {
            result.push(ch);
        }
    }
    Ok(Value::str(result))
}

fn b_join(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "join")?, line, "join")?;
    let separator = match opt_arg(&args, 1) {
        Some(value) => as_str(value, line, "join")?,
        None => String::new(),
    };
    let parts: Vec<String> = items.borrow().iter().map(as_text).collect();
    Ok(Value::str(parts.join(&separator)))
}

fn b_split(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "split")?, line, "split")?;
    let parts: Vec<Value> = match opt_arg(&args, 1) {
        Some(value) => match value {
            Value::Null => text.split_whitespace().map(Value::str).collect(),
            other => {
                let separator = as_str(other, line, "split")?;
                if separator.is_empty() {
                    text.chars().map(|ch| Value::str(ch.to_string())).collect()
                } else {
                    text.split(separator.as_str()).map(Value::str).collect()
                }
            }
        },
        None => text.split_whitespace().map(Value::str).collect(),
    };
    Ok(Value::list(parts))
}

fn b_strip(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "strip")?, line, "strip")?;
    let trimmed = match opt_arg(&args, 1) {
        Some(value) => match value {
            Value::Null => text.trim().to_string(),
            other => {
                let chars: Vec<char> = as_str(other, line, "strip")?.chars().collect();
                text.trim_matches(|ch| chars.contains(&ch)).to_string()
            }
        },
        None => text.trim().to_string(),
    };
    Ok(Value::str(trimmed))
}

fn b_lower(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "lower")?, line, "lower")?;
    Ok(Value::str(text.to_lowercase()))
}

fn b_upper(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "upper")?, line, "upper")?;
    Ok(Value::str(text.to_uppercase()))
}

fn b_replace(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "replace")?, line, "replace")?;
    let old = as_str(&arg(&args, 1, line, "replace")?, line, "replace")?;
    let new = as_str(&arg(&args, 2, line, "replace")?, line, "replace")?;
    Ok(Value::str(text.replace(&old, &new)))
}

fn b_find(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "find")?, line, "find")?;
    let needle = as_str(&arg(&args, 1, line, "find")?, line, "find")?;
    match text.find(&needle) {
        Some(byte_index) => {
            let char_index = text[..byte_index].chars().count();
            Ok(Value::int(char_index as i64))
        }
        None => Ok(Value::int(-1i64)),
    }
}

fn b_find_index(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "find_index")?, line, "find_index")?;
    let predicate = arg(&args, 1, line, "find_index")?;
    let snapshot = items.borrow().clone();
    for (index, item) in snapshot.into_iter().enumerate() {
        let matched = interp.call_value(predicate.clone(), vec![item], line)?;
        if truthy(&matched) {
            return Ok(Value::int(index as i64));
        }
    }
    Ok(Value::int(-1i64))
}

fn b_contains(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let container = arg(&args, 0, line, "contains")?;
    let value = arg(&args, 1, line, "contains")?;
    interp.binop("in", value, container, line).map(|found| match found {
        Value::Bool(flag) => Value::Bool(flag),
        _ => Value::Bool(false),
    })
}

fn b_starts_with(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "starts_with")?, line, "starts_with")?;
    let prefix = as_str(&arg(&args, 1, line, "starts_with")?, line, "starts_with")?;
    Ok(Value::Bool(text.starts_with(&prefix)))
}

fn b_ends_with(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "ends_with")?, line, "ends_with")?;
    let suffix = as_str(&arg(&args, 1, line, "ends_with")?, line, "ends_with")?;
    Ok(Value::Bool(text.ends_with(&suffix)))
}

fn b_slice(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "slice")?;
    let start = as_int(&arg(&args, 1, line, "slice")?, line, "slice")?
        .to_i64()
        .unwrap_or(0);
    let count_of = |value: &Value| match value {
        Value::Str(text) => text.chars().count() as i64,
        Value::List(items) => items.borrow().len() as i64,
        _ => 0,
    };
    let total = count_of(&value);
    let end = match opt_arg(&args, 2) {
        Some(item) => as_int(item, line, "slice")?.to_i64().unwrap_or(total),
        None => total,
    };
    let from = if start < 0 { (total + start).max(0) } else { start.min(total) };
    let to = if end < 0 { (total + end).max(0) } else { end.min(total) };
    let to = to.max(from);
    match &value {
        Value::Str(text) => {
            let piece: String = text
                .chars()
                .skip(from as usize)
                .take((to - from) as usize)
                .collect();
            Ok(Value::str(piece))
        }
        Value::List(items) => Ok(Value::list(
            items.borrow()[from as usize..to as usize].to_vec(),
        )),
        other => fail(
            format!("slice: нельзя резать {}", other.type_name()),
            line,
        ),
    }
}

fn b_substr(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "substr")?, line, "substr")?;
    let start = as_int(&arg(&args, 1, line, "substr")?, line, "substr")?
        .to_i64()
        .unwrap_or(0);
    let chars: Vec<char> = text.chars().collect();
    let from = if start < 0 {
        (chars.len() as i64 + start).max(0)
    } else {
        start.min(chars.len() as i64)
    } as usize;
    let length = match opt_arg(&args, 2) {
        Some(value) => as_int(value, line, "substr")?.to_i64().unwrap_or(0).max(0) as usize,
        None => chars.len().saturating_sub(from),
    };
    let piece: String = chars.into_iter().skip(from).take(length).collect();
    Ok(Value::str(piece))
}

fn b_repeat(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "repeat")?, line, "repeat")?;
    let count = as_int(&arg(&args, 1, line, "repeat")?, line, "repeat")?
        .to_i64()
        .unwrap_or(0)
        .max(0) as usize;
    Ok(Value::str(text.repeat(count)))
}

fn b_reverse(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "reverse")?;
    match &value {
        Value::Str(text) => Ok(Value::str(text.chars().rev().collect::<String>())),
        Value::List(items) => {
            let mut copy = items.borrow().clone();
            copy.reverse();
            Ok(Value::list(copy))
        }
        other => fail(
            format!("reverse: не поддерживает {}", other.type_name()),
            line,
        ),
    }
}

// --- списки и функциональное ------------------------------------------------

fn b_sort(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "sort")?, line, "sort")?;
    let mut copy = items.borrow().clone();
    copy.sort_by(compare_values);
    Ok(Value::list(copy))
}

pub(crate) fn compare_values(a: &Value, b: &Value) -> std::cmp::Ordering {
    match (a, b) {
        (Value::Int(x), Value::Int(y)) => x.cmp(y),
        (Value::Float(x), Value::Float(y)) => x.partial_cmp(y).unwrap_or(std::cmp::Ordering::Equal),
        (Value::Int(x), Value::Float(y)) => x
            .to_f64()
            .unwrap_or(0.0)
            .partial_cmp(y)
            .unwrap_or(std::cmp::Ordering::Equal),
        (Value::Float(x), Value::Int(y)) => x
            .partial_cmp(&y.to_f64().unwrap_or(0.0))
            .unwrap_or(std::cmp::Ordering::Equal),
        (Value::Str(x), Value::Str(y)) => x.cmp(y),
        _ => to_str(a).cmp(&to_str(b)),
    }
}

fn b_sort_by(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "sort_by")?, line, "sort_by")?;
    let function = arg(&args, 1, line, "sort_by")?;
    let descending = match opt_arg(&args, 2) {
        Some(value) => truthy(value),
        None => false,
    };
    let snapshot = items.borrow().clone();
    let mut keys: Vec<(Value, Value)> = Vec::with_capacity(snapshot.len());
    for item in snapshot {
        let key = interp.call_value(function.clone(), vec![item.clone()], line)?;
        keys.push((key, item));
    }
    keys.sort_by(|a, b| compare_values(&a.0, &b.0));
    if descending {
        keys.reverse();
    }
    Ok(Value::list(keys.into_iter().map(|(_, item)| item).collect()))
}

fn b_unique(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "unique")?, line, "unique")?;
    let mut result: Vec<Value> = Vec::new();
    for item in items.borrow().iter() {
        if !result.iter().any(|seen| crate::value::equals(seen, item)) {
            result.push(item.clone());
        }
    }
    Ok(Value::list(result))
}

fn b_map(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "map")?, line, "map")?;
    let function = arg(&args, 1, line, "map")?;
    let snapshot = items.borrow().clone();
    let mut result = Vec::with_capacity(snapshot.len());
    for item in snapshot {
        result.push(interp.call_value(function.clone(), vec![item], line)?);
    }
    Ok(Value::list(result))
}

fn b_filter(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "filter")?, line, "filter")?;
    let function = arg(&args, 1, line, "filter")?;
    let snapshot = items.borrow().clone();
    let mut result = Vec::new();
    for item in snapshot {
        let keep = interp.call_value(function.clone(), vec![item.clone()], line)?;
        if truthy(&keep) {
            result.push(item);
        }
    }
    Ok(Value::list(result))
}

fn b_reduce(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "reduce")?, line, "reduce")?;
    let function = arg(&args, 1, line, "reduce")?;
    let snapshot = items.borrow().clone();
    let mut accumulator = match opt_arg(&args, 2) {
        Some(value) => value.clone(),
        None => match snapshot.first() {
            Some(value) => value.clone(),
            None => return fail("reduce: пустой список без начального значения", line),
        },
    };
    let start = if args.len() >= 3 { 0 } else { 1 };
    for item in snapshot.into_iter().skip(start) {
        accumulator = interp.call_value(
            function.clone(),
            vec![accumulator, item],
            line,
        )?;
    }
    Ok(accumulator)
}

fn b_sum(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "sum")?, line, "sum")?;
    let mut total_int = BigInt::zero();
    let mut total_float = 0.0;
    let mut has_float = false;
    for item in items.borrow().iter() {
        match item {
            Value::Int(number) => total_int += number,
            Value::Float(number) => {
                has_float = true;
                total_float += number;
            }
            other => {
                return fail(
                    format!("sum: в списке не число ({})", other.type_name()),
                    line,
                )
            }
        }
    }
    if has_float {
        Ok(Value::Float(total_int.to_f64().unwrap_or(0.0) + total_float))
    } else {
        Ok(Value::Int(total_int))
    }
}

fn numeric_seq(items: &Value, line: i64, name: &str) -> HResult<Vec<f64>> {
    let list = as_list(items, line, name)?;
    let borrowed = list.borrow();
    let mut numbers = Vec::with_capacity(borrowed.len());
    for item in borrowed.iter() {
        match item.as_number() {
            Some(number) => numbers.push(number),
            None => return fail(format!("{name}: в списке не число"), line),
        }
    }
    Ok(numbers)
}

fn b_min(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    pick_extreme(interp, args, line, true)
}

fn b_max(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    pick_extreme(interp, args, line, false)
}

fn pick_extreme(
    _interp: &mut Interp,
    args: Vec<Value>,
    line: i64,
    want_min: bool,
) -> HResult<Value> {
    let candidates: Vec<Value> = if args.len() == 1 {
        let items = as_list(&arg(&args, 0, line, "min")?, line, "min")?;
        let snapshot = items.borrow().clone();
        snapshot
    } else {
        args
    };
    let mut best: Option<Value> = None;
    for value in candidates {
        best = Some(match best {
            None => value,
            Some(current) => {
                let ordering = compare_values(&value, &current);
                let choose = if want_min {
                    ordering == std::cmp::Ordering::Less
                } else {
                    ordering == std::cmp::Ordering::Greater
                };
                if choose {
                    value
                } else {
                    current
                }
            }
        });
    }
    match best {
        Some(value) => Ok(value),
        None => fail("пустой список", line),
    }
}

fn b_abs(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "abs")?;
    match value {
        Value::Int(number) => Ok(Value::Int(number.abs())),
        Value::Float(number) => Ok(Value::Float(number.abs())),
        other => fail(
            format!("abs: ожидалось число, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_round(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "round")?;
    let digits = match opt_arg(&args, 1) {
        Some(item) => as_int(item, line, "round")?.to_i64().unwrap_or(0),
        None => 0,
    };
    match value {
        Value::Int(_) => Ok(value),
        Value::Float(number) => {
            if digits <= 0 {
                Ok(Value::Int(BigInt::from(number.round() as i64)))
            } else {
                let factor = 10f64.powi(digits as i32);
                Ok(Value::Float((number * factor).round() / factor))
            }
        }
        other => fail(
            format!("round: ожидалось число, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_floor(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let number = as_number(&arg(&args, 0, line, "floor")?, line, "floor")?;
    Ok(Value::Int(BigInt::from(number.floor() as i64)))
}

fn b_ceil(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let number = as_number(&arg(&args, 0, line, "ceil")?, line, "ceil")?;
    Ok(Value::Int(BigInt::from(number.ceil() as i64)))
}

fn unary_math(
    args: Vec<Value>,
    line: i64,
    name: &str,
    function: fn(f64) -> f64,
) -> HResult<Value> {
    let number = as_number(&arg(&args, 0, line, name)?, line, name)?;
    Ok(Value::Float(function(number)))
}

fn b_sqrt(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let _ = interp;
    unary_math(args, line, "sqrt", f64::sqrt)
}

fn b_sin(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let _ = interp;
    unary_math(args, line, "sin", f64::sin)
}

fn b_cos(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let _ = interp;
    unary_math(args, line, "cos", f64::cos)
}

fn b_tan(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let _ = interp;
    unary_math(args, line, "tan", f64::tan)
}

fn b_exp(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let _ = interp;
    unary_math(args, line, "exp", f64::exp)
}

fn b_log(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let number = as_number(&arg(&args, 0, line, "log")?, line, "log")?;
    let result = match opt_arg(&args, 1) {
        Some(value) => {
            let base = as_number(value, line, "log")?;
            number.log(base)
        }
        None => number.ln(),
    };
    Ok(Value::Float(result))
}

fn b_pow(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let base = arg(&args, 0, line, "pow")?;
    let exponent = arg(&args, 1, line, "pow")?;
    interp.binop("**", base, exponent, line)
}

fn b_gcd(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let mut a = as_int(&arg(&args, 0, line, "gcd")?, line, "gcd")?.abs();
    let mut b = as_int(&arg(&args, 1, line, "gcd")?, line, "gcd")?.abs();
    while !b.is_zero() {
        let remainder = &a % &b;
        a = b;
        b = remainder;
    }
    Ok(Value::Int(a))
}

fn b_lcm(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let a = as_int(&arg(&args, 0, line, "lcm")?, line, "lcm")?.abs();
    let b = as_int(&arg(&args, 1, line, "lcm")?, line, "lcm")?.abs();
    if a.is_zero() || b.is_zero() {
        return Ok(Value::int(0i64));
    }
    let mut x = a.clone();
    let mut y = b.clone();
    while !y.is_zero() {
        let remainder = &x % &y;
        x = y;
        y = remainder;
    }
    Ok(Value::Int((a / x) * b))
}

fn b_mean(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let numbers = numeric_seq(&arg(&args, 0, line, "mean")?, line, "mean")?;
    if numbers.is_empty() {
        return fail("mean: пустой список", line);
    }
    let total: f64 = numbers.iter().sum();
    Ok(Value::Float(total / numbers.len() as f64))
}

fn b_median(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "median")?, line, "median")?;
    let mut values = items.borrow().clone();
    if values.is_empty() {
        return fail("median: пустой список", line);
    }
    values.sort_by(compare_values);
    let middle = values.len() / 2;
    if values.len() % 2 == 1 {
        return Ok(values[middle].clone());
    }
    let left = values[middle - 1].as_number().unwrap_or(0.0);
    let right = values[middle].as_number().unwrap_or(0.0);
    Ok(Value::Float((left + right) / 2.0))
}

fn b_head(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "head")?;
    match &value {
        Value::List(items) => {
            let first = items.borrow().first().cloned();
            Ok(first.unwrap_or(Value::Null))
        }
        Value::Str(text) => match text.chars().next() {
            Some(ch) => Ok(Value::str(ch.to_string())),
            None => Ok(Value::Null),
        },
        other => fail(format!("head: не поддерживает {}", other.type_name()), line),
    }
}

fn b_tail(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, line, "tail")?;
    match &value {
        Value::List(items) => {
            let rest: Vec<Value> = items.borrow().iter().skip(1).cloned().collect();
            Ok(Value::list(rest))
        }
        Value::Str(text) => Ok(Value::str(text.chars().skip(1).collect::<String>())),
        other => fail(format!("tail: не поддерживает {}", other.type_name()), line),
    }
}

fn b_take(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "take")?, line, "take")?;
    let count = as_int(&arg(&args, 1, line, "take")?, line, "take")?
        .to_i64()
        .unwrap_or(0)
        .max(0) as usize;
    let snapshot: Vec<Value> = items.borrow().iter().take(count).cloned().collect();
    Ok(Value::list(snapshot))
}

fn b_drop(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "drop")?, line, "drop")?;
    let count = as_int(&arg(&args, 1, line, "drop")?, line, "drop")?
        .to_i64()
        .unwrap_or(0)
        .max(0) as usize;
    let snapshot: Vec<Value> = items.borrow().iter().skip(count).cloned().collect();
    Ok(Value::list(snapshot))
}

fn b_zip(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let first = as_list(&arg(&args, 0, line, "zip")?, line, "zip")?;
    let second = as_list(&arg(&args, 1, line, "zip")?, line, "zip")?;
    let a = first.borrow().clone();
    let b = second.borrow().clone();
    let size = a.len().min(b.len());
    let mut pairs = Vec::with_capacity(size);
    for index in 0..size {
        pairs.push(Value::list(vec![a[index].clone(), b[index].clone()]));
    }
    Ok(Value::list(pairs))
}

fn b_all(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    collect_truth(interp, args, line, true)
}

fn b_any(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    collect_truth(interp, args, line, false)
}

fn collect_truth(
    interp: &mut Interp,
    args: Vec<Value>,
    line: i64,
    want_all: bool,
) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "all")?, line, "all")?;
    let function = opt_arg(&args, 1).cloned();
    let snapshot = items.borrow().clone();
    let mut result = want_all;
    for item in snapshot {
        let value = match &function {
            Some(function) => interp.call_value(function.clone(), vec![item], line)?,
            None => item,
        };
        if want_all && !truthy(&value) {
            result = false;
            break;
        }
        if !want_all && truthy(&value) {
            result = true;
            break;
        }
    }
    Ok(Value::Bool(result))
}

fn b_count(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "count")?, line, "count")?;
    let value = arg(&args, 1, line, "count")?;
    let total = items
        .borrow()
        .iter()
        .filter(|item| crate::value::equals(item, &value))
        .count();
    Ok(Value::int(total as i64))
}

fn b_words(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "words")?, line, "words")?;
    let pattern = match regex::Regex::new(r"\w+") {
        Ok(pattern) => pattern,
        Err(_) => return fail("words: не удалось разобрать шаблон", line),
    };
    Ok(Value::list(
        pattern
            .find_iter(&text)
            .map(|found| Value::str(found.as_str().to_string()))
            .collect(),
    ))
}

fn b_chunk(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "chunk")?, line, "chunk")?;
    let size = as_int(&arg(&args, 1, line, "chunk")?, line, "chunk")?
        .to_i64()
        .unwrap_or(1)
        .max(1) as usize;
    let snapshot = items.borrow().clone();
    let mut result = Vec::new();
    for piece in snapshot.chunks(size) {
        result.push(Value::list(piece.to_vec()));
    }
    Ok(Value::list(result))
}

fn b_flatten(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = as_list(&arg(&args, 0, line, "flatten")?, line, "flatten")?;
    let mut result = Vec::new();
    for item in items.borrow().iter() {
        match item {
            Value::List(inner) => result.extend(inner.borrow().iter().cloned()),
            other => result.push(other.clone()),
        }
    }
    Ok(Value::list(result))
}

fn b_hex(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let number = as_int(&arg(&args, 0, line, "hex")?, line, "hex")?;
    Ok(Value::str(format!("{number:x}")))
}

fn b_bin(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let number = as_int(&arg(&args, 0, line, "bin")?, line, "bin")?;
    Ok(Value::str(format!("{number:b}")))
}

fn b_chr(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let code = as_int(&arg(&args, 0, line, "chr")?, line, "chr")?
        .to_u32()
        .unwrap_or(0);
    match char::from_u32(code) {
        Some(ch) => Ok(Value::str(ch.to_string())),
        None => fail("chr: некорректный код символа", line),
    }
}

fn b_ord(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = as_str(&arg(&args, 0, line, "ord")?, line, "ord")?;
    match text.chars().next() {
        Some(ch) => Ok(Value::int(ch as u32 as i64)),
        None => fail("ord: пустая строка", line),
    }
}

fn b_format_number(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::str(format_number(&arg(&args, 0, line, "format_number")?)))
}

// --- время и ввод -----------------------------------------------------------

fn b_now(_interp: &mut Interp, _args: Vec<Value>, _line: i64) -> HResult<Value> {
    let seconds = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|duration| duration.as_secs_f64())
        .unwrap_or(0.0);
    Ok(Value::Float(seconds))
}

fn b_sleep(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let seconds = as_number(&arg(&args, 0, line, "sleep")?, line, "sleep")?;
    if seconds > 0.0 {
        std::thread::sleep(std::time::Duration::from_secs_f64(seconds));
    }
    Ok(Value::Null)
}

fn b_read_line(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    if let Some(prompt) = opt_arg(&args, 0) {
        let text = as_str(prompt, line, "read_line")?;
        interp.emit(&text);
    }
    let mut buffer = String::new();
    match std::io::stdin().lock().read_line(&mut buffer) {
        Ok(0) => Ok(Value::Null),
        Ok(_) => {
            while buffer.ends_with('\n') || buffer.ends_with('\r') {
                buffer.pop();
            }
            Ok(Value::str(buffer))
        }
        Err(_) => Ok(Value::Null),
    }
}

fn b_exit(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let code = match opt_arg(&args, 0) {
        Some(value) => as_int(value, line, "exit")?.to_i32().unwrap_or(0),
        None => 0,
    };
    Err(Signal::Exit(code))
}
