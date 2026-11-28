//! Встроенные функции, которых не было в первой версии Rust-порта:
//! файлы и пути, случайные числа, преобразования, углублённая работа со
//! строками, списками и словарями.

use std::cell::RefCell;
use std::collections::HashMap;
use std::fs;
use std::path::Path;
use std::rc::Rc;
use std::time::{SystemTime, UNIX_EPOCH};

use chrono::{Local, TimeZone};
use num_bigint::BigInt;
use num_traits::ToPrimitive;

use crate::builtins_extra::{arg, list_of, opt, text_of};
use crate::error::{fail, HResult, Signal};
use crate::interp::{BuiltinFn, Interp};
use crate::value::{equals, hashable_key, key_value, repr_value, to_str, truthy, Key, Value};

/// Русские имена основных функций: код можно читать по-русски.
pub use crate::builtin_aliases::ALIASES;

pub fn register(map: &mut HashMap<&'static str, BuiltinFn>) {
    map.insert("acos", b_acos);
    map.insert("append_file", b_append_file);
    map.insert("apply", b_apply);
    map.insert("asin", b_asin);
    map.insert("assert", b_assert);
    map.insert("assert_eq", b_assert_eq);
    map.insert("atan", b_atan);
    map.insert("atan2", b_atan2);
    map.insert("basename", b_basename);
    map.insert("between", b_between);
    map.insert("capitalize", b_capitalize);
    map.insert("cbrt", b_cbrt);
    map.insert("char_at", b_char_at);
    map.insert("choice", b_choice);
    map.insert("clamp", b_clamp);
    map.insert("concat", b_concat);
    map.insert("constant", b_constant);
    map.insert("copy", b_copy);
    map.insert("cosh", b_cosh);
    map.insert("count_if", b_count_if);
    map.insert("crc32", b_crc32);
    map.insert("degrees", b_degrees);
    map.insert("delete", b_delete);
    map.insert("difference", b_difference);
    map.insert("dirname", b_dirname);
    map.insert("divisible_by", b_divisible_by);
    map.insert("divmod", b_divmod);
    map.insert("enumerate", b_enumerate);
    map.insert("file_exists", b_file_exists);
    map.insert("file_ext", b_file_ext);
    map.insert("fill", b_fill);
    map.insert("filter_dict", b_filter_dict);
    map.insert("find_first", b_find_first);
    map.insert("flat_map", b_flat_map);
    map.insert("format_time", b_format_time);
    map.insert("from_entries", b_from_entries);
    map.insert("gauss", b_gauss);
    map.insert("help", b_help);
    map.insert("hex_decode", b_hex_decode);
    map.insert("hex_encode", b_hex_encode);
    map.insert("hypot", b_hypot);
    map.insert("identity", b_identity);
    map.insert("index_of", b_index_of);
    map.insert("init", b_init);
    map.insert("intersection", b_intersection);
    map.insert("invert", b_invert);
    map.insert("iota", b_iota);
    map.insert("is_alnum", b_is_alnum);
    map.insert("is_alpha", b_is_alpha);
    map.insert("is_bool", b_is_bool);
    map.insert("is_digit", b_is_digit);
    map.insert("is_empty", b_is_empty);
    map.insert("is_float", b_is_float);
    map.insert("is_function", b_is_function);
    map.insert("is_lower", b_is_lower);
    map.insert("is_null", b_is_null);
    map.insert("is_space", b_is_space);
    map.insert("is_upper", b_is_upper);
    map.insert("isinf", b_isinf);
    map.insert("isnan", b_isnan);
    map.insert("items", b_items);
    map.insert("iterate", b_iterate);
    map.insert("last", b_last);
    map.insert("lerp", b_lerp);
    map.insert("list_dir", b_list_dir);
    map.insert("log10", b_log10);
    map.insert("log2", b_log2);
    map.insert("lstrip", b_lstrip);
    map.insert("map_keys", b_map_keys);
    map.insert("map_values", b_map_values);
    map.insert("merge", b_merge);
    map.insert("mod", b_mod);
    map.insert("none", b_none);
    map.insert("now_ms", b_now_ms);
    map.insert("omit", b_omit);
    map.insert("ones", b_ones);
    map.insert("pad_left", b_pad_left);
    map.insert("pad_right", b_pad_right);
    map.insert("path_join", b_path_join);
    map.insert("permutations", b_permutations);
    map.insert("pick", b_pick);
    map.insert("product", b_product);
    map.insert("radians", b_radians);
    map.insert("randint", b_randint);
    map.insert("random", b_random);
    map.insert("randrange", b_randrange);
    map.insert("read_file", b_read_file);
    map.insert("read_lines", b_read_lines);
    map.insert("remove_at", b_remove_at);
    map.insert("rfind", b_rfind);
    map.insert("rsplit", b_rsplit);
    map.insert("rstrip", b_rstrip);
    map.insert("sample", b_sample);
    map.insert("seed", b_seed);
    map.insert("shuffle", b_shuffle);
    map.insert("sign", b_sign);
    map.insert("sinh", b_sinh);
    map.insert("sorted_keys", b_sorted_keys);
    map.insert("split_lines", b_split_lines);
    map.insert("sum_by", b_sum_by);
    map.insert("swap", b_swap);
    map.insert("swapcase", b_swapcase);
    map.insert("tanh", b_tanh);
    map.insert("time_it", b_time_it);
    map.insert("times", b_times);
    map.insert("timestamp", b_timestamp);
    map.insert("to_bool", b_to_bool);
    map.insert("to_dict", b_to_dict);
    map.insert("to_entries", b_to_entries);
    map.insert("to_list", b_to_list);
    map.insert("trunc", b_trunc);
    map.insert("uniform", b_uniform);
    map.insert("union", b_union);
    map.insert("url_decode", b_url_decode);
    map.insert("url_encode", b_url_encode);
    map.insert("uuid", b_uuid);
    map.insert("write_file", b_write_file);
    map.insert("zeros", b_zeros);
    map.insert("zfill", b_zfill);

    // Английские синонимы, которые в Python-версии тоже есть.
    for (alias, name) in [
        ("append", "push"),
        ("average", "mean"),
        ("avg", "mean"),
        ("find_where", "find_first"),
        ("flat", "flatten"),
        ("fold", "reduce"),
        ("format", "fmt"),
        ("from_json", "json_parse"),
        ("lines", "split_lines"),
        ("println", "print"),
    ] {
        if let Some(func) = map.get(name).copied() {
            map.insert(alias, func);
        }
    }

    // Русские имена ставятся последними: им нужны все английские.
    for (alias, name) in ALIASES {
        if let Some(func) = map.get(name).copied() {
            map.insert(alias, func);
        }
    }
}

// --- помощники -------------------------------------------------------------

fn num_arg(args: &[Value], index: usize, name: &str, line: i64) -> HResult<f64> {
    let value = arg(args, index, name, line)?;
    match value.as_number() {
        Some(number) => Ok(number),
        None => fail(
            format!("{name}: ожидалось число, получено {}", value.type_name()),
            line,
        ),
    }
}

fn int_arg(args: &[Value], index: usize, name: &str, line: i64) -> HResult<i64> {
    let value = arg(args, index, name, line)?;
    match value.as_int() {
        Some(number) => Ok(number.to_i64().unwrap_or(0)),
        None => fail(
            format!("{name}: ожидалось целое число, получено {}", value.type_name()),
            line,
        ),
    }
}

fn opt_num(args: &[Value], index: usize, default: f64) -> f64 {
    opt(args, index)
        .and_then(|value| value.as_number())
        .unwrap_or(default)
}

fn opt_text(args: &[Value], index: usize, name: &str, line: i64) -> HResult<Option<String>> {
    match opt(args, index) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => Ok(Some(text_of(value, name, line)?)),
    }
}

fn as_int(value: f64) -> Value {
    Value::Int(BigInt::from(value as i64))
}

fn all_int(values: &[Value]) -> bool {
    values.iter().all(|value| matches!(value, Value::Int(_)))
}

// Python сохраняет целый тип, если все операнды целые.
fn number_like(sample: &[Value], value: f64) -> Value {
    if all_int(sample) {
        as_int(value)
    } else {
        Value::Float(value)
    }
}

fn numbers_of(value: &Value, name: &str, line: i64) -> HResult<Vec<f64>> {
    let items = list_of(value, name, line)?;
    let snapshot = items.borrow().clone();
    snapshot
        .iter()
        .map(|item| {
            item.as_number()
                .ok_or_else(|| Signal::error(format!("{name}: в списке не число"), line))
        })
        .collect()
}

fn contains(haystack: &[Value], needle: &Value) -> bool {
    haystack.iter().any(|item| equals(item, needle))
}

fn unique_of(items: Vec<Value>) -> Vec<Value> {
    let mut result: Vec<Value> = Vec::new();
    for item in items {
        if !contains(&result, &item) {
            result.push(item);
        }
    }
    result
}

// --- математика ------------------------------------------------------------

fn b_acos(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "acos", line)?.acos()))
}

fn b_asin(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "asin", line)?.asin()))
}

fn b_atan(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "atan", line)?.atan()))
}

fn b_atan2(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(
        num_arg(&args, 0, "atan2", line)?.atan2(num_arg(&args, 1, "atan2", line)?),
    ))
}

fn b_cosh(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "cosh", line)?.cosh()))
}

fn b_sinh(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "sinh", line)?.sinh()))
}

fn b_tanh(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "tanh", line)?.tanh()))
}

fn b_hypot(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = num_arg(&args, 0, "hypot", line)?;
    let right = num_arg(&args, 1, "hypot", line)?;
    Ok(Value::Float(left.hypot(right)))
}

fn b_degrees(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "degrees", line)?.to_degrees()))
}

fn b_radians(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(num_arg(&args, 0, "radians", line)?.to_radians()))
}

fn b_cbrt(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = num_arg(&args, 0, "cbrt", line)?;
    Ok(Value::Float(value.abs().powf(1.0 / 3.0).copysign(value)))
}

fn b_trunc(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(as_int(num_arg(&args, 0, "trunc", line)?.trunc()))
}

fn b_log2(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = num_arg(&args, 0, "log2", line)?;
    if value <= 0.0 {
        return fail("log2: аргумент должен быть больше нуля", line);
    }
    Ok(Value::Float(value.log2()))
}

fn b_log10(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = num_arg(&args, 0, "log10", line)?;
    if value <= 0.0 {
        return fail("log10: аргумент должен быть больше нуля", line);
    }
    Ok(Value::Float(value.log10()))
}

fn b_between(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = num_arg(&args, 0, "between", line)?;
    let low = num_arg(&args, 1, "between", line)?;
    let high = num_arg(&args, 2, "between", line)?;
    Ok(Value::Bool(low <= value && value <= high))
}

fn b_clamp(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = num_arg(&args, 0, "clamp", line)?;
    let low = num_arg(&args, 1, "clamp", line)?;
    let high = num_arg(&args, 2, "clamp", line)?;
    if low > high {
        return fail("clamp: нижняя граница больше верхней", line);
    }
    if value < low {
        return Ok(args[1].clone());
    }
    if value > high {
        return Ok(args[2].clone());
    }
    Ok(args[0].clone())
}

fn b_lerp(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let start = num_arg(&args, 0, "lerp", line)?;
    let end = num_arg(&args, 1, "lerp", line)?;
    let t = num_arg(&args, 2, "lerp", line)?;
    Ok(number_like(&args[..3], start + (end - start) * t))
}

fn b_sign(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = num_arg(&args, 0, "sign", line)?;
    let sign = if value > 0.0 {
        1
    } else if value < 0.0 {
        -1
    } else {
        0
    };
    Ok(as_int(sign as f64))
}

fn b_isnan(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(num_arg(&args, 0, "isnan", line)?.is_nan()))
}

fn b_isinf(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(num_arg(&args, 0, "isinf", line)?.is_infinite()))
}

fn b_divisible_by(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = int_arg(&args, 0, "divisible_by", line)?;
    let right = int_arg(&args, 1, "divisible_by", line)?;
    if right == 0 {
        return fail("divisible_by: деление на ноль", line);
    }
    Ok(Value::Bool(left % right == 0))
}

fn b_mod(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = num_arg(&args, 0, "mod", line)?;
    let right = num_arg(&args, 1, "mod", line)?;
    if right == 0.0 {
        return fail("mod: деление на ноль", line);
    }
    // Python берёт знак делителя, у Rust-оператора % знак делимого.
    let result = left - right * (left / right).floor();
    Ok(number_like(&args[..2], result))
}

fn b_divmod(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = num_arg(&args, 0, "divmod", line)?;
    let right = num_arg(&args, 1, "divmod", line)?;
    if right == 0.0 {
        return fail("divmod: деление на ноль", line);
    }
    let quotient = (left / right).floor();
    let remainder = left - right * quotient;
    Ok(Value::list(vec![
        number_like(&args[..2], quotient),
        number_like(&args[..2], remainder),
    ]))
}

fn b_product(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let source = arg(&args, 0, "product", line)?;
    let items = list_of(&source, "product", line)?;
    let snapshot = items.borrow().clone();
    let values = numbers_of(&source, "product", line)?;
    Ok(number_like(&snapshot, values.iter().product()))
}

// --- числа, диапазоны ------------------------------------------------------

fn b_fill(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let count = int_arg(&args, 0, "fill", line)?;
    if count < 0 {
        return fail("fill: отрицательная длина", line);
    }
    let value = arg(&args, 1, "fill", line)?;
    Ok(Value::list(vec![value; count as usize]))
}

fn b_ones(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let count = int_arg(&args, 0, "ones", line)?.max(0);
    Ok(Value::list(vec![Value::Int(BigInt::from(1)); count as usize]))
}

fn b_zeros(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let count = int_arg(&args, 0, "zeros", line)?.max(0);
    Ok(Value::list(vec![Value::Int(BigInt::from(0)); count as usize]))
}

fn b_iota(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let count = int_arg(&args, 0, "iota", line)?.max(0);
    let start = opt_num(&args, 1, 0.0);
    let step = opt_num(&args, 2, 1.0);
    let sample = &args[..args.len().min(3)];
    Ok(Value::list(
        (0..count)
            .map(|index| number_like(sample, start + step * index as f64))
            .collect(),
    ))
}

fn b_enumerate(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let start = opt_num(&args, 1, 0.0) as i64;
    let source = arg(&args, 0, "enumerate", line)?;
    let items: Vec<Value> = match &source {
        Value::Str(text) => text.chars().map(|ch| Value::str(ch.to_string())).collect(),
        Value::List(items) => items.borrow().clone(),
        other => {
            return fail(
                format!("enumerate: ожидается список или строка, получено {}", other.type_name()),
                line,
            )
        }
    };
    Ok(Value::list(
        items
            .into_iter()
            .enumerate()
            .map(|(index, item)| Value::list(vec![as_int((start + index as i64) as f64), item]))
            .collect(),
    ))
}

fn b_swap(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::list(vec![
        arg(&args, 1, "swap", line)?,
        arg(&args, 0, "swap", line)?,
    ]))
}

fn b_identity(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    arg(&args, 0, "identity", line)
}

// --- списки ----------------------------------------------------------------

fn b_concat(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let mut result = Vec::new();
    for (index, value) in args.iter().enumerate() {
        let name = format!("concat #{}", index + 1);
        let items = list_of(value, &name, line)?;
        result.extend(items.borrow().iter().cloned());
    }
    Ok(Value::list(result))
}

fn b_difference(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = list_of(&arg(&args, 0, "difference", line)?, "difference", line)?;
    let right = list_of(&arg(&args, 1, "difference", line)?, "difference", line)?;
    let right_items = right.borrow().clone();
    let left_items = left.borrow().clone();
    Ok(Value::list(
        left_items
            .into_iter()
            .filter(|item| !contains(&right_items, item))
            .collect(),
    ))
}

fn b_intersection(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = list_of(&arg(&args, 0, "intersection", line)?, "intersection", line)?;
    let right = list_of(&arg(&args, 1, "intersection", line)?, "intersection", line)?;
    let right_items = right.borrow().clone();
    let mut result: Vec<Value> = Vec::new();
    for item in left.borrow().iter() {
        if contains(&right_items, item) && !contains(&result, item) {
            result.push(item.clone());
        }
    }
    Ok(Value::list(result))
}

fn b_union(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = list_of(&arg(&args, 0, "union", line)?, "union", line)?;
    let right = list_of(&arg(&args, 1, "union", line)?, "union", line)?;
    let mut joined = left.borrow().clone();
    joined.extend(right.borrow().iter().cloned());
    Ok(Value::list(unique_of(joined)))
}

fn b_permutations(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "permutations", line)?, "permutations", line)?;
    let values = items.borrow().clone();
    let mut result = Vec::new();
    let mut used = vec![false; values.len()];
    let mut current = Vec::new();
    permutations_of(&values, &mut used, &mut current, &mut result);
    Ok(Value::list(result))
}

// Порядок как у itertools.permutations: перебор по исходным индексам.
fn permutations_of(
    values: &[Value],
    used: &mut Vec<bool>,
    current: &mut Vec<Value>,
    out: &mut Vec<Value>,
) {
    if current.len() == values.len() {
        out.push(Value::list(current.clone()));
        return;
    }
    for index in 0..values.len() {
        if used[index] {
            continue;
        }
        used[index] = true;
        current.push(values[index].clone());
        permutations_of(values, used, current, out);
        current.pop();
        used[index] = false;
    }
}

fn b_last(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    match arg(&args, 0, "last", line)? {
        Value::List(items) => match items.borrow().last() {
            Some(value) => Ok(value.clone()),
            None => fail("last: пустая последовательность", line),
        },
        Value::Str(text) => match text.chars().last() {
            Some(ch) => Ok(Value::str(ch.to_string())),
            None => fail("last: пустая последовательность", line),
        },
        other => fail(
            format!("last: ожидается список или строка, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_init(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    match arg(&args, 0, "init", line)? {
        Value::List(items) => {
            let mut copy = items.borrow().clone();
            copy.pop();
            Ok(Value::list(copy))
        }
        Value::Str(text) => {
            let mut chars: Vec<char> = text.chars().collect();
            chars.pop();
            Ok(Value::str(chars.into_iter().collect::<String>()))
        }
        other => fail(
            format!("init: ожидается список или строка, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_remove_at(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "remove_at", line)?, "remove_at", line)?;
    let index = int_arg(&args, 1, "remove_at", line)?;
    let mut borrowed = items.borrow_mut();
    let length = borrowed.len() as i64;
    let position = if index < 0 { length + index } else { index };
    if position < 0 || position >= length {
        return fail("remove_at: индекс вне диапазона", line);
    }
    Ok(borrowed.remove(position as usize))
}

fn b_copy(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    match arg(&args, 0, "copy", line)? {
        Value::List(items) => Ok(Value::list(items.borrow().clone())),
        Value::Dict(items) => Ok(Value::dict(items.borrow().clone())),
        other => Ok(other),
    }
}

// --- строки ----------------------------------------------------------------

fn b_capitalize(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "capitalize", line)?, "capitalize", line)?;
    let mut chars = text.chars();
    let result = match chars.next() {
        None => String::new(),
        Some(first) => {
            let mut result: String = first.to_uppercase().collect();
            result.extend(chars.flat_map(|ch| ch.to_lowercase()));
            result
        }
    };
    Ok(Value::str(result))
}

fn b_swapcase(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "swapcase", line)?, "swapcase", line)?;
    let result: String = text
        .chars()
        .flat_map(|ch| {
            if ch.is_uppercase() {
                ch.to_lowercase().collect::<Vec<char>>()
            } else {
                ch.to_uppercase().collect::<Vec<char>>()
            }
        })
        .collect();
    Ok(Value::str(result))
}

fn b_zfill(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "zfill", line)?, "zfill", line)?;
    let width = int_arg(&args, 1, "zfill", line)?.max(0) as usize;
    let length = text.chars().count();
    if width <= length {
        return Ok(Value::str(text));
    }
    let padding = width - length;
    let (sign, rest) = match text.strip_prefix('-') {
        Some(rest) => ("-", rest),
        None => ("", text.as_str()),
    };
    Ok(Value::str(format!("{sign}{}{rest}", "0".repeat(padding))))
}

fn pad(text: &str, width: i64, fill: &str, left: bool) -> String {
    let length = text.chars().count() as i64;
    if width <= length {
        return text.to_string();
    }
    let filler: String = fill.chars().cycle().take((width - length) as usize).collect();
    if left {
        format!("{filler}{text}")
    } else {
        format!("{text}{filler}")
    }
}

fn b_pad_left(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "pad_left", line)?, "pad_left", line)?;
    let width = int_arg(&args, 1, "pad_left", line)?;
    let fill = opt_text(&args, 2, "pad_left", line)?.unwrap_or_else(|| " ".to_string());
    Ok(Value::str(pad(&text, width, &fill, true)))
}

fn b_pad_right(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "pad_right", line)?, "pad_right", line)?;
    let width = int_arg(&args, 1, "pad_right", line)?;
    let fill = opt_text(&args, 2, "pad_right", line)?.unwrap_or_else(|| " ".to_string());
    Ok(Value::str(pad(&text, width, &fill, false)))
}

fn b_lstrip(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "lstrip", line)?, "lstrip", line)?;
    let result = match opt_text(&args, 1, "lstrip", line)? {
        None => text.trim_start().to_string(),
        Some(chars) => text
            .trim_start_matches(|ch| chars.contains(ch))
            .to_string(),
    };
    Ok(Value::str(result))
}

fn b_rstrip(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "rstrip", line)?, "rstrip", line)?;
    let result = match opt_text(&args, 1, "rstrip", line)? {
        None => text.trim_end().to_string(),
        Some(chars) => text
            .trim_end_matches(|ch| chars.contains(ch))
            .to_string(),
    };
    Ok(Value::str(result))
}

fn b_rsplit(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "rsplit", line)?, "rsplit", line)?;
    let separator = opt_text(&args, 1, "rsplit", line)?;
    let limit = match opt(&args, 2) {
        Some(value) => value.as_number().map(|number| number as i64).unwrap_or(-1),
        None => -1,
    };
    let parts: Vec<Value> = match separator {
        None => text
            .split_whitespace()
            .map(|part| Value::str(part.to_string()))
            .collect(),
        Some(separator) => {
            let pieces: Vec<String> = text
                .split(separator.as_str())
                .map(|part| part.to_string())
                .collect();
            if limit < 0 || (pieces.len() as i64) <= limit + 1 {
                pieces.into_iter().map(Value::str).collect()
            } else {
                // rsplit отрезает справа: последние limit кусков без склейки,
                // всё левее склеивается в один.
                let keep = limit as usize;
                let head = pieces[..pieces.len() - keep].join(separator.as_str());
                let mut result = vec![Value::str(head)];
                result.extend(
                    pieces[pieces.len() - keep..]
                        .iter()
                        .map(|part| Value::str(part.clone())),
                );
                result
            }
        }
    };
    Ok(Value::list(parts))
}

fn b_split_lines(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "split_lines", line)?, "split_lines", line)?;
    Ok(Value::list(
        text.lines().map(|line| Value::str(line.to_string())).collect(),
    ))
}

fn b_rfind(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "rfind", line)?, "rfind", line)?;
    let needle = text_of(&arg(&args, 1, "rfind", line)?, "rfind", line)?;
    let index = match text.rfind(needle.as_str()) {
        Some(byte_index) => text[..byte_index].chars().count() as i64,
        None => -1,
    };
    Ok(as_int(index as f64))
}

fn b_char_at(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "char_at", line)?, "char_at", line)?;
    let index = int_arg(&args, 1, "char_at", line)?;
    let chars: Vec<char> = text.chars().collect();
    let length = chars.len() as i64;
    let position = if index < 0 { length + index } else { index };
    if position < 0 || position >= length {
        return fail("char_at: индекс вне диапазона", line);
    }
    Ok(Value::str(chars[position as usize].to_string()))
}

fn b_index_of(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let source = arg(&args, 0, "index_of", line)?;
    let target = arg(&args, 1, "index_of", line)?;
    match &source {
        Value::Str(text) => {
            let needle = to_str(&target);
            let index = match text.find(needle.as_str()) {
                Some(byte_index) => text[..byte_index].chars().count() as i64,
                None => -1,
            };
            Ok(as_int(index as f64))
        }
        Value::List(items) => {
            let index = items
                .borrow()
                .iter()
                .position(|item| equals(item, &target))
                .map(|position| position as i64)
                .unwrap_or(-1);
            Ok(as_int(index as f64))
        }
        other => fail(
            format!("index_of: ожидается строка или список, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_is_alpha(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "is_alpha", line)?, "is_alpha", line)?;
    Ok(Value::Bool(!text.is_empty() && text.chars().all(|ch| ch.is_alphabetic())))
}

fn b_is_alnum(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "is_alnum", line)?, "is_alnum", line)?;
    Ok(Value::Bool(!text.is_empty() && text.chars().all(|ch| ch.is_alphanumeric())))
}

fn b_is_digit(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "is_digit", line)?, "is_digit", line)?;
    Ok(Value::Bool(!text.is_empty() && text.chars().all(|ch| ch.is_numeric())))
}

fn b_is_space(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "is_space", line)?, "is_space", line)?;
    Ok(Value::Bool(!text.is_empty() && text.chars().all(|ch| ch.is_whitespace())))
}

fn b_is_lower(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "is_lower", line)?, "is_lower", line)?;
    let has_case = text.chars().any(|ch| ch.is_alphabetic());
    Ok(Value::Bool(
        has_case && text.chars().all(|ch| !ch.is_uppercase()),
    ))
}

fn b_is_upper(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "is_upper", line)?, "is_upper", line)?;
    let has_case = text.chars().any(|ch| ch.is_alphabetic());
    Ok(Value::Bool(
        has_case && text.chars().all(|ch| !ch.is_lowercase()),
    ))
}

// --- проверки типов --------------------------------------------------------

fn b_is_null(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(matches!(
        arg(&args, 0, "is_null", line)?,
        Value::Null
    )))
}

fn b_is_bool(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(matches!(
        arg(&args, 0, "is_bool", line)?,
        Value::Bool(_)
    )))
}

fn b_is_float(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(matches!(
        arg(&args, 0, "is_float", line)?,
        Value::Float(_)
    )))
}

fn b_is_function(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(matches!(
        arg(&args, 0, "is_function", line)?,
        Value::Func(_) | Value::Native(_) | Value::Builtin(_) | Value::Bound(..)
    )))
}

fn b_is_empty(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let empty = match arg(&args, 0, "is_empty", line)? {
        Value::Str(text) => text.is_empty(),
        Value::List(items) => items.borrow().is_empty(),
        Value::Dict(items) => items.borrow().is_empty(),
        Value::Null => true,
        _ => false,
    };
    Ok(Value::Bool(empty))
}

fn b_to_bool(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Bool(truthy(&arg(&args, 0, "to_bool", line)?)))
}

fn b_to_list(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    match arg(&args, 0, "to_list", line)? {
        Value::List(items) => Ok(Value::list(items.borrow().clone())),
        Value::Str(text) => Ok(Value::list(
            text.chars().map(|ch| Value::str(ch.to_string())).collect(),
        )),
        Value::Dict(items) => Ok(Value::list(
            items
                .borrow()
                .iter()
                .map(|(key, value)| Value::list(vec![key_value(key), value.clone()]))
                .collect(),
        )),
        Value::Null => Ok(Value::list(Vec::new())),
        other => fail(
            format!("to_list: нельзя преобразовать {}", other.type_name()),
            line,
        ),
    }
}

// --- словари ---------------------------------------------------------------

fn dict_arg(args: &[Value], index: usize, name: &str, line: i64) -> HResult<Rc<RefCell<indexmap::IndexMap<Key, Value>>>> {
    match arg(args, index, name, line)? {
        Value::Dict(items) => Ok(items),
        other => fail(
            format!("{name}: ожидался словарь, получено {}", other.type_name()),
            line,
        ),
    }
}

fn entries_of(items: &Rc<RefCell<indexmap::IndexMap<Key, Value>>>) -> Vec<(Key, Value)> {
    items.borrow().iter().map(|(key, value)| (key.clone(), value.clone())).collect()
}

fn b_items(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "items", line)?;
    Ok(Value::list(
        entries_of(&items)
            .into_iter()
            .map(|(key, value)| Value::list(vec![key_value(&key), value]))
            .collect(),
    ))
}

fn b_to_entries(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "to_entries", line)?;
    Ok(Value::list(
        entries_of(&items)
            .into_iter()
            .map(|(key, value)| Value::list(vec![key_value(&key), value]))
            .collect(),
    ))
}

fn b_from_entries(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let pairs = list_of(&arg(&args, 0, "from_entries", line)?, "from_entries", line)?;
    let mut result = indexmap::IndexMap::new();
    for pair in pairs.borrow().iter() {
        match pair {
            Value::List(items) if items.borrow().len() == 2 => {
                let borrowed = items.borrow();
                result.insert(hashable_key(&borrowed[0]), borrowed[1].clone());
            }
            _ => {
                return fail(
                    "from_entries: каждая пара должна быть списком из 2 элементов",
                    line,
                )
            }
        }
    }
    Ok(Value::dict(result))
}

fn b_to_dict(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    match arg(&args, 0, "to_dict", line)? {
        Value::Dict(items) => Ok(Value::dict(items.borrow().clone())),
        value @ Value::List(_) => {
            let pairs = list_of(&value, "to_dict", line)?;
            let mut result = indexmap::IndexMap::new();
            for pair in pairs.borrow().iter() {
                match pair {
                    Value::List(items) if items.borrow().len() == 2 => {
                        let borrowed = items.borrow();
                        result.insert(hashable_key(&borrowed[0]), borrowed[1].clone());
                    }
                    _ => {
                        return fail(
                            "to_dict: каждая пара должна быть списком из 2 элементов",
                            line,
                        )
                    }
                }
            }
            Ok(Value::dict(result))
        }
        other => fail(
            format!("to_dict: нельзя преобразовать {}", other.type_name()),
            line,
        ),
    }
}

fn b_delete(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "delete", line)?;
    let key = hashable_key(&arg(&args, 1, "delete", line)?);
    let removed = items.borrow_mut().shift_remove(&key).is_some();
    Ok(Value::Bool(removed))
}

fn b_invert(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "invert", line)?;
    let mut result: indexmap::IndexMap<Key, Value> = indexmap::IndexMap::new();
    for (key, value) in entries_of(&items) {
        result.insert(hashable_key(&value), key_value(&key));
    }
    Ok(Value::dict(result))
}

fn b_merge(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = dict_arg(&args, 0, "merge", line)?;
    let right = dict_arg(&args, 1, "merge", line)?;
    let mut result = left.borrow().clone();
    for (key, value) in entries_of(&right) {
        result.insert(key, value);
    }
    Ok(Value::dict(result))
}

fn b_omit(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "omit", line)?;
    let unwanted_list = list_of(&arg(&args, 1, "omit", line)?, "omit", line)?;
    let unwanted: Vec<Key> = unwanted_list
        .borrow()
        .iter()
        .map(hashable_key)
        .collect();
    let mut result: indexmap::IndexMap<Key, Value> = indexmap::IndexMap::new();
    for (key, value) in entries_of(&items) {
        if !unwanted.contains(&key) {
            result.insert(key, value);
        }
    }
    Ok(Value::dict(result))
}

fn b_pick(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "pick", line)?;
    let wanted = list_of(&arg(&args, 1, "pick", line)?, "pick", line)?;
    let mut result: indexmap::IndexMap<Key, Value> = indexmap::IndexMap::new();
    let borrowed = items.borrow();
    for key in wanted.borrow().iter() {
        let key = hashable_key(key);
        if let Some(value) = borrowed.get(&key) {
            result.insert(key, value.clone());
        }
    }
    Ok(Value::dict(result))
}

fn b_map_keys(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "map_keys", line)?;
    let function = arg(&args, 1, "map_keys", line)?;
    let mut result: indexmap::IndexMap<Key, Value> = indexmap::IndexMap::new();
    for (key, value) in entries_of(&items) {
        let mapped = interp.call_value(function.clone(), vec![key_value(&key)], line)?;
        result.insert(hashable_key(&mapped), value);
    }
    Ok(Value::dict(result))
}

fn b_map_values(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "map_values", line)?;
    let function = arg(&args, 1, "map_values", line)?;
    let mut result: indexmap::IndexMap<Key, Value> = indexmap::IndexMap::new();
    for (key, value) in entries_of(&items) {
        let mapped = interp.call_value(function.clone(), vec![value], line)?;
        result.insert(key, mapped);
    }
    Ok(Value::dict(result))
}

fn b_filter_dict(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "filter_dict", line)?;
    let function = arg(&args, 1, "filter_dict", line)?;
    let mut result: indexmap::IndexMap<Key, Value> = indexmap::IndexMap::new();
    for (key, value) in entries_of(&items) {
        let keep = interp.call_value(
            function.clone(),
            vec![key_value(&key), value.clone()],
            line,
        )?;
        if truthy(&keep) {
            result.insert(key, value);
        }
    }
    Ok(Value::dict(result))
}

fn b_sorted_keys(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = dict_arg(&args, 0, "sorted_keys", line)?;
    let desc = opt(&args, 1).map(truthy).unwrap_or(false);
    let mut keys: Vec<Value> = entries_of(&items)
        .into_iter()
        .map(|(key, _)| key_value(&key))
        .collect();
    keys.sort_by(|left, right| match (left.as_number(), right.as_number()) {
        (Some(a), Some(b)) => a.partial_cmp(&b).unwrap_or(std::cmp::Ordering::Equal),
        _ => to_str(left).cmp(&to_str(right)),
    });
    if desc {
        keys.reverse();
    }
    Ok(Value::list(keys))
}

// --- функциональные помощники ---------------------------------------------

fn b_apply(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let function = arg(&args, 0, "apply", line)?;
    let values = list_of(&arg(&args, 1, "apply", line)?, "apply", line)?;
    let arguments = values.borrow().clone();
    interp.call_value(function, arguments, line)
}

fn b_constant(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "constant", line)?;
    Ok(Value::native("constant", move |_interp, _args| {
        Ok(value.clone())
    }))
}

fn b_count_if(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let values = list_of(&arg(&args, 0, "count_if", line)?, "count_if", line)?;
    let function = arg(&args, 1, "count_if", line)?;
    let snapshot = values.borrow().clone();
    let mut count = 0i64;
    for item in snapshot {
        let passed = interp.call_value(function.clone(), vec![item], line)?;
        if truthy(&passed) {
            count += 1;
        }
    }
    Ok(as_int(count as f64))
}

fn b_find_first(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let values = list_of(&arg(&args, 0, "find_first", line)?, "find_first", line)?;
    let function = arg(&args, 1, "find_first", line)?;
    let snapshot = values.borrow().clone();
    for item in snapshot {
        let passed = interp.call_value(function.clone(), vec![item.clone()], line)?;
        if truthy(&passed) {
            return Ok(item);
        }
    }
    Ok(Value::Null)
}

fn b_flat_map(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let values = list_of(&arg(&args, 0, "flat_map", line)?, "flat_map", line)?;
    let function = arg(&args, 1, "flat_map", line)?;
    let snapshot = values.borrow().clone();
    let mut result: Vec<Value> = Vec::new();
    for item in snapshot {
        let mapped = interp.call_value(function.clone(), vec![item], line)?;
        match mapped {
            Value::List(items) => result.extend(items.borrow().iter().cloned()),
            other => result.push(other),
        }
    }
    Ok(Value::list(result))
}

fn b_sum_by(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let values = list_of(&arg(&args, 0, "sum_by", line)?, "sum_by", line)?;
    let function = arg(&args, 1, "sum_by", line)?;
    let snapshot = values.borrow().clone();
    let mut total = 0.0;
    let mut all_int = true;
    for item in snapshot {
        let mapped = interp.call_value(function.clone(), vec![item], line)?;
        match mapped.as_number() {
            Some(number) => {
                if !matches!(mapped, Value::Int(_)) {
                    all_int = false;
                }
                total += number;
            }
            None => return fail("sum_by: функция должна вернуть число", line),
        }
    }
    if all_int {
        Ok(Value::Int(BigInt::from(total as i64)))
    } else {
        Ok(Value::Float(total))
    }
}

fn b_times(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let count = int_arg(&args, 0, "times", line)?.max(0);
    let function = arg(&args, 1, "times", line)?;
    let mut result = Vec::new();
    for index in 0..count {
        result.push(interp.call_value(function.clone(), vec![as_int(index as f64)], line)?);
    }
    Ok(Value::list(result))
}

fn b_iterate(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let function = arg(&args, 0, "iterate", line)?;
    let mut value = arg(&args, 1, "iterate", line)?;
    let count = int_arg(&args, 2, "iterate", line)?.max(0);
    let mut result = vec![value.clone()];
    for _ in 0..count {
        value = interp.call_value(function.clone(), vec![value.clone()], line)?;
        result.push(value.clone());
    }
    Ok(Value::list(result))
}

fn b_time_it(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let function = arg(&args, 0, "time_it", line)?;
    let extra: Vec<Value> = args.iter().skip(1).cloned().collect();
    let start = std::time::Instant::now();
    let result = interp.call_value(function, extra, line)?;
    let elapsed = start.elapsed().as_secs_f64();
    Ok(Value::list(vec![result, Value::Float(elapsed)]))
}

fn b_none(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let values = list_of(&arg(&args, 0, "none", line)?, "none", line)?;
    let function = arg(&args, 1, "none", line)?;
    let snapshot = values.borrow().clone();
    for item in snapshot {
        let passed = interp.call_value(function.clone(), vec![item], line)?;
        if truthy(&passed) {
            return Ok(Value::Bool(false));
        }
    }
    Ok(Value::Bool(true))
}

// --- утверждения -----------------------------------------------------------

fn b_assert(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let condition = truthy(&arg(&args, 0, "assert", line)?);
    if !condition {
        let message = match opt(&args, 1) {
            Some(value) => to_str(value),
            None => "утверждение не выполнено".to_string(),
        };
        return fail(message, line);
    }
    Ok(Value::Bool(true))
}

fn b_assert_eq(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let left = arg(&args, 0, "assert_eq", line)?;
    let right = arg(&args, 1, "assert_eq", line)?;
    if !equals(&left, &right) {
        let message = match opt(&args, 2) {
            Some(value) => to_str(value),
            None => format!(
                "ожидалось {}, получено {}",
                repr_value(&right),
                repr_value(&left)
            ),
        };
        return fail(message, line);
    }
    Ok(Value::Bool(true))
}

// --- случайные числа -------------------------------------------------------

thread_local! {
    static RNG: RefCell<u64> = const { RefCell::new(0) };
}

fn next_u64() -> u64 {
    RNG.with(|state| {
        let mut value = state.borrow_mut();
        if *value == 0 {
            *value = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map(|elapsed| elapsed.as_nanos() as u64)
                .unwrap_or(0x9E37_79B9_7F4A_7C15)
                | 1;
        }
        let mut z = value.wrapping_add(0x9E37_79B9_7F4A_7C15);
        *value = z;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    })
}

fn random_float() -> f64 {
    (next_u64() >> 11) as f64 / (1u64 << 53) as f64
}

fn random_below(bound: u64) -> u64 {
    if bound == 0 {
        return 0;
    }
    next_u64() % bound
}

fn b_random(_i: &mut Interp, _args: Vec<Value>, _line: i64) -> HResult<Value> {
    Ok(Value::Float(random_float()))
}

fn b_seed(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "seed", line)?;
    let seed = match &value {
        Value::Int(number) => number.to_u64().unwrap_or(0),
        other => {
            let mut hash: u64 = 0xCBF2_9CE4_8422_2325;
            for byte in to_str(other).bytes() {
                hash ^= byte as u64;
                hash = hash.wrapping_mul(0x100_0000_01b3);
            }
            hash
        }
    };
    RNG.with(|state| *state.borrow_mut() = seed | 1);
    Ok(Value::Null)
}

fn b_randint(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let low = int_arg(&args, 0, "randint", line)?;
    let high = int_arg(&args, 1, "randint", line)?;
    if low > high {
        return fail("randint: нижняя граница больше верхней", line);
    }
    let span = (high - low + 1) as u64;
    Ok(as_int((low + random_below(span) as i64) as f64))
}

fn b_randrange(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let (start, stop, step) = match args.len() {
        1 => (0, int_arg(&args, 0, "randrange", line)?, 1),
        2 => (
            int_arg(&args, 0, "randrange", line)?,
            int_arg(&args, 1, "randrange", line)?,
            1,
        ),
        _ => (
            int_arg(&args, 0, "randrange", line)?,
            int_arg(&args, 1, "randrange", line)?,
            int_arg(&args, 2, "randrange", line)?,
        ),
    };
    if step == 0 {
        return fail("randrange: шаг не может быть нулём", line);
    }
    let count = if step > 0 {
        (stop - start + step - 1) / step
    } else {
        (start - stop - step - 1) / -step
    };
    if count <= 0 {
        return fail("randrange: пустой диапазон", line);
    }
    Ok(as_int((start + step * random_below(count as u64) as i64) as f64))
}

fn b_uniform(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let low = num_arg(&args, 0, "uniform", line)?;
    let high = num_arg(&args, 1, "uniform", line)?;
    Ok(Value::Float(low + (high - low) * random_float()))
}

fn b_gauss(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let mean = opt_num(&args, 0, 0.0);
    let sigma = opt_num(&args, 1, 1.0);
    let first = random_float().max(f64::MIN_POSITIVE);
    let second = random_float();
    let standard = (-2.0 * first.ln()).sqrt() * (2.0 * std::f64::consts::PI * second).cos();
    Ok(Value::Float(mean + sigma * standard))
}

fn b_choice(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let source = arg(&args, 0, "choice", line)?;
    let items: Vec<Value> = match &source {
        Value::List(items) => items.borrow().clone(),
        Value::Str(text) => text.chars().map(|ch| Value::str(ch.to_string())).collect(),
        other => {
            return fail(
                format!("choice: ожидается список или строка, получено {}", other.type_name()),
                line,
            )
        }
    };
    if items.is_empty() {
        return fail("choice: пустая последовательность", line);
    }
    let index = random_below(items.len() as u64) as usize;
    Ok(items[index].clone())
}

fn b_sample(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "sample", line)?, "sample", line)?;
    let count = int_arg(&args, 1, "sample", line)?;
    let mut pool = items.borrow().clone();
    if count < 0 || count as usize > pool.len() {
        return fail("sample: недопустимый размер выборки", line);
    }
    for index in 0..count as usize {
        let pick = index + random_below((pool.len() - index) as u64) as usize;
        pool.swap(index, pick);
    }
    pool.truncate(count as usize);
    Ok(Value::list(pool))
}

fn b_shuffle(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "shuffle", line)?, "shuffle", line)?;
    let mut borrowed = items.borrow_mut();
    for index in (1..borrowed.len()).rev() {
        let pick = random_below((index + 1) as u64) as usize;
        borrowed.swap(index, pick);
    }
    let result = borrowed.clone();
    Ok(Value::list(result))
}

// --- файлы и пути ----------------------------------------------------------

fn b_read_file(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "read_file", line)?, "read_file", line)?;
    match fs::read(&path) {
        Ok(bytes) => Ok(Value::str(String::from_utf8_lossy(&bytes).to_string())),
        Err(error) => fail(format!("read_file: {error}"), line),
    }
}

fn b_read_lines(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "read_lines", line)?, "read_lines", line)?;
    let text = match fs::read(&path) {
        Ok(bytes) => String::from_utf8_lossy(&bytes).to_string(),
        Err(error) => return fail(format!("read_file: {error}"), line),
    };
    Ok(Value::list(
        text.lines().map(|line| Value::str(line.to_string())).collect(),
    ))
}

fn b_write_file(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "write_file", line)?, "write_file", line)?;
    let content = to_str(&arg(&args, 1, "write_file", line)?);
    match fs::write(&path, content) {
        Ok(_) => Ok(Value::Bool(true)),
        Err(error) => fail(format!("write_file: {error}"), line),
    }
}

fn b_append_file(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "append_file", line)?, "append_file", line)?;
    let content = to_str(&arg(&args, 1, "append_file", line)?);
    use std::io::Write;
    let result = fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&path)
        .and_then(|mut file| file.write_all(content.as_bytes()));
    match result {
        Ok(_) => Ok(Value::Bool(true)),
        Err(error) => fail(format!("append_file: {error}"), line),
    }
}

fn b_file_exists(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "file_exists", line)?, "file_exists", line)?;
    Ok(Value::Bool(Path::new(&path).exists()))
}

fn b_list_dir(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = opt_text(&args, 0, "list_dir", line)?.unwrap_or_else(|| ".".to_string());
    let entries = match fs::read_dir(&path) {
        Ok(entries) => entries,
        Err(error) => return fail(format!("list_dir: {error}"), line),
    };
    let mut names: Vec<String> = Vec::new();
    for entry in entries.flatten() {
        names.push(entry.file_name().to_string_lossy().to_string());
    }
    names.sort();
    Ok(Value::list(names.into_iter().map(Value::str).collect()))
}

fn b_basename(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "basename", line)?, "basename", line)?;
    let name = Path::new(&path)
        .file_name()
        .map(|name| name.to_string_lossy().to_string())
        .unwrap_or_default();
    Ok(Value::str(name))
}

fn b_dirname(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "dirname", line)?, "dirname", line)?;
    let parent = Path::new(&path)
        .parent()
        .map(|parent| parent.to_string_lossy().to_string())
        .unwrap_or_default();
    Ok(Value::str(parent))
}

fn b_file_ext(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let path = text_of(&arg(&args, 0, "file_ext", line)?, "file_ext", line)?;
    let extension = Path::new(&path)
        .extension()
        .map(|extension| format!(".{}", extension.to_string_lossy()))
        .unwrap_or_default();
    Ok(Value::str(extension))
}

fn b_path_join(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    if args.is_empty() {
        return fail("path_join: нужен хотя бы один аргумент", line);
    }
    let mut buffer = std::path::PathBuf::new();
    for value in &args {
        buffer.push(text_of(value, "path_join", line)?);
    }
    Ok(Value::str(buffer.to_string_lossy().to_string()))
}

// --- время -----------------------------------------------------------------

fn b_now_ms(_i: &mut Interp, _args: Vec<Value>, _line: i64) -> HResult<Value> {
    let millis = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|elapsed| elapsed.as_millis() as i64)
        .unwrap_or(0);
    Ok(as_int(millis as f64))
}

fn b_format_time(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let stamp = num_arg(&args, 0, "format_time", line)?;
    let pattern = opt_text(&args, 1, "format_time", line)?
        .unwrap_or_else(|| "%Y-%m-%d %H:%M:%S".to_string());
    let seconds = stamp.trunc() as i64;
    let nanos = ((stamp - stamp.trunc()) * 1_000_000_000.0) as u32;
    match Local.timestamp_opt(seconds, nanos) {
        chrono::LocalResult::Single(moment) => Ok(Value::str(moment.format(&pattern).to_string())),
        _ => fail("format_time: некорректная метка времени", line),
    }
}

fn b_timestamp(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let year = int_arg(&args, 0, "timestamp", line)? as i32;
    let month = int_arg(&args, 1, "timestamp", line)? as u32;
    let day = int_arg(&args, 2, "timestamp", line)? as u32;
    let hour = opt_num(&args, 3, 0.0) as u32;
    let minute = opt_num(&args, 4, 0.0) as u32;
    let second = opt_num(&args, 5, 0.0) as u32;
    match Local
        .with_ymd_and_hms(year, month, day, hour, minute, second)
        .single()
    {
        Some(moment) => Ok(Value::Float(moment.timestamp() as f64)),
        None => fail("timestamp: некорректная дата", line),
    }
}

// --- кодирование -----------------------------------------------------------

fn b_hex_encode(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "hex_encode", line)?;
    match &value {
        Value::Str(text) => {
            let encoded: String = text.as_bytes().iter().map(|byte| format!("{byte:02x}")).collect();
            Ok(Value::str(encoded))
        }
        Value::Int(number) => Ok(Value::str(format!("{number:x}"))),
        Value::List(items) => {
            let mut bytes = Vec::new();
            for item in items.borrow().iter() {
                match item.as_int().and_then(|number| number.to_u8()) {
                    Some(byte) => bytes.push(byte),
                    None => {
                        return fail("hex_encode: элементы списка должны быть от 0 до 255", line)
                    }
                }
            }
            Ok(Value::str(bytes.iter().map(|byte| format!("{byte:02x}")).collect::<String>()))
        }
        other => fail(
            format!(
                "hex_encode: ожидается строка, число или список байтов, получено {}",
                other.type_name()
            ),
            line,
        ),
    }
}

fn b_hex_decode(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "hex_decode", line)?, "hex_decode", line)?;
    let cleaned: String = text.chars().filter(|ch| !ch.is_whitespace()).collect();
    if cleaned.len() % 2 != 0 {
        return fail("hex_decode: некорректная hex-строка", line);
    }
    let mut bytes = Vec::new();
    let chars: Vec<char> = cleaned.chars().collect();
    for pair in chars.chunks(2) {
        let chunk: String = pair.iter().collect();
        match u8::from_str_radix(&chunk, 16) {
            Ok(byte) => bytes.push(byte),
            Err(_) => return fail("hex_decode: некорректная hex-строка", line),
        }
    }
    match String::from_utf8(bytes.clone()) {
        Ok(text) => Ok(Value::str(text)),
        Err(_) => Ok(Value::list(
            bytes.into_iter().map(|byte| as_int(byte as f64)).collect(),
        )),
    }
}

fn b_crc32(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = to_str(&arg(&args, 0, "crc32", line)?);
    let mut crc: u32 = 0xFFFF_FFFF;
    for byte in text.bytes() {
        crc ^= byte as u32;
        for _ in 0..8 {
            let mask = if crc & 1 == 1 { 0xEDB8_8320 } else { 0 };
            crc = (crc >> 1) ^ mask;
        }
    }
    Ok(as_int((crc ^ 0xFFFF_FFFF) as f64))
}

fn percent_encode(text: &str) -> String {
    let mut result = String::new();
    for byte in text.bytes() {
        let plain = byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'_' | b'.' | b'~');
        if plain {
            result.push(byte as char);
        } else {
            result.push_str(&format!("%{byte:02X}"));
        }
    }
    result
}

fn b_url_encode(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "url_encode", line)?, "url_encode", line)?;
    Ok(Value::str(percent_encode(&text)))
}

fn b_url_decode(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "url_decode", line)?, "url_decode", line)?;
    let bytes = text.as_bytes();
    let mut result: Vec<u8> = Vec::new();
    let mut index = 0;
    while index < bytes.len() {
        if bytes[index] == b'%' && index + 2 < bytes.len() {
            let chunk = String::from_utf8_lossy(&bytes[index + 1..index + 3]).to_string();
            if let Ok(byte) = u8::from_str_radix(&chunk, 16) {
                result.push(byte);
                index += 3;
                continue;
            }
        }
        result.push(if bytes[index] == b'+' { b' ' } else { bytes[index] });
        index += 1;
    }
    Ok(Value::str(String::from_utf8_lossy(&result).to_string()))
}

fn b_uuid(_i: &mut Interp, _args: Vec<Value>, _line: i64) -> HResult<Value> {
    let mut bytes = [0u8; 16];
    for chunk in bytes.chunks_mut(8) {
        let value = next_u64().to_be_bytes();
        chunk.copy_from_slice(&value[..chunk.len()]);
    }
    bytes[6] = (bytes[6] & 0x0F) | 0x40;
    bytes[8] = (bytes[8] & 0x3F) | 0x80;
    let hex: String = bytes.iter().map(|byte| format!("{byte:02x}")).collect();
    Ok(Value::str(format!(
        "{}-{}-{}-{}-{}",
        &hex[0..8],
        &hex[8..12],
        &hex[12..16],
        &hex[16..20],
        &hex[20..32]
    )))
}

// --- справка ---------------------------------------------------------------

fn b_help(_i: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    match opt(&args, 0) {
        None | Some(Value::Null) => Ok(Value::str(crate::builtin_docs::catalog())),
        Some(value) => {
            let name = text_of(value, "help", line)?;
            Ok(Value::str(crate::builtin_docs::describe(&name)))
        }
    }
}
