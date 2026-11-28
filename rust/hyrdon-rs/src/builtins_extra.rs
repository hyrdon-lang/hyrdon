//! Дополнительные встроенные функции: строки, списки, функции, JSON, время, хеши.

use std::cell::RefCell;
use std::collections::HashMap;
use std::rc::Rc;

use base64::Engine;
use md5::Md5;
use num_traits::ToPrimitive;
use regex::Regex;
use sha2::{Digest, Sha256};

use crate::error::{fail, HResult, Signal};
use crate::interp::{BuiltinFn, Interp};
use crate::value::{hashable_key, key_value, to_str, truthy, Value};

macro_rules! reg {
    ($map:expr, $($name:literal => $func:path),* $(,)?) => {{
        $( $map.insert($name, $func as BuiltinFn); )*
    }};
}

pub fn register(map: &mut HashMap<&'static str, BuiltinFn>) {
    reg! {
        map,
        "group_by" => b_group_by,
        "partition" => b_partition,
        "transpose" => b_transpose,
        "rotate" => b_rotate,
        "compose" => b_compose,
        "pipe" => b_pipe,
        "partial" => b_partial,
        "memoize" => b_memoize,
        "title" => b_title,
        "camel_case" => b_camel_case,
        "snake_case" => b_snake_case,
        "kebab_case" => b_kebab_case,
        "pascal_case" => b_pascal_case,
        "escape" => b_escape,
        "unescape" => b_unescape,
        "format_number" => b_format_number,
        "print_table" => b_print_table,
        "json_stringify" => b_json_stringify,
        "to_json" => b_json_stringify,
        "json_parse" => b_json_parse,
        "base64_encode" => b_base64_encode,
        "base64_decode" => b_base64_decode,
        "md5" => b_md5,
        "sha256" => b_sha256,
        "sha1" => b_sha1,
        "date_str" => b_date_str,
        "time_str" => b_time_str,
        "datetime_str" => b_datetime_str,
        "re_match" => b_re_match,
        "re_search" => b_re_search,
        "re_find_all" => b_re_find_all,
        "re_replace" => b_re_replace,
        "re_split" => b_re_split,
        "oct" => b_oct,
        "combinations" => b_combinations,
        "center" => b_center,
        "factorial" => b_factorial,
        "max_by" => b_max_by,
        "min_by" => b_min_by,
        "for_each" => b_for_each,
        "is_prime" => b_is_prime,
        "set" => b_set,
        "update" => b_update,
        "mode" => b_mode,
        "variance" => b_variance,
        "stddev" => b_stddev,
        "percentile" => b_percentile,
        "hex" => b_hex_str,
        "bin" => b_bin_str,
    }
}

// --- помощники -------------------------------------------------------------

pub(crate) fn arg(args: &[Value], index: usize, name: &str, line: i64) -> HResult<Value> {
    match args.get(index) {
        Some(value) => Ok(value.clone()),
        None => fail(format!("{name}: не хватает аргумента #{}", index + 1), line),
    }
}

pub(crate) fn opt(args: &[Value], index: usize) -> Option<&Value> {
    args.get(index)
}

pub(crate) fn text_of(value: &Value, name: &str, line: i64) -> HResult<String> {
    match value {
        Value::Str(text) => Ok((**text).clone()),
        other => fail(
            format!("{name}: ожидалась строка, получено {}", other.type_name()),
            line,
        ),
    }
}

pub(crate) fn list_of(
    value: &Value,
    name: &str,
    line: i64,
) -> HResult<Rc<RefCell<Vec<Value>>>> {
    match value {
        Value::List(items) => Ok(items.clone()),
        other => fail(
            format!("{name}: ожидался список, получено {}", other.type_name()),
            line,
        ),
    }
}

// --- списки ----------------------------------------------------------------

fn b_group_by(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "group_by", line)?, "group_by", line)?;
    let key_function = arg(&args, 1, "group_by", line)?;
    let snapshot = items.borrow().clone();
    let mut groups: indexmap::IndexMap<crate::value::Key, Value> = indexmap::IndexMap::new();
    for item in snapshot {
        let key = interp.call_value(key_function.clone(), vec![item.clone()], line)?;
        let key = hashable_key(&key);
        match groups.get_mut(&key) {
            Some(Value::List(bucket)) => bucket.borrow_mut().push(item),
            _ => {
                groups.insert(key, Value::list(vec![item]));
            }
        }
    }
    Ok(Value::dict(groups))
}

fn b_partition(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "partition", line)?, "partition", line)?;
    let predicate = arg(&args, 1, "partition", line)?;
    let snapshot = items.borrow().clone();
    let mut yes = Vec::new();
    let mut no = Vec::new();
    for item in snapshot {
        let keep = interp.call_value(predicate.clone(), vec![item.clone()], line)?;
        if truthy(&keep) {
            yes.push(item);
        } else {
            no.push(item);
        }
    }
    Ok(Value::list(vec![Value::list(yes), Value::list(no)]))
}

fn b_rotate(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "rotate", line)?, "rotate", line)?;
    let shift = match &arg(&args, 1, "rotate", line)? {
        Value::Int(number) => number.to_i64().unwrap_or(0),
        other => {
            return fail(
                format!("rotate: ожидалось целое число, получено {}", other.type_name()),
                line,
            )
        }
    };
    let snapshot = items.borrow().clone();
    if snapshot.is_empty() {
        return Ok(Value::list(snapshot));
    }
    let size = snapshot.len() as i64;
    let shift = ((shift % size) + size) % size;
    if shift == 0 {
        return Ok(Value::list(snapshot));
    }
    let split = (size - shift) as usize;
    let mut rotated = Vec::with_capacity(snapshot.len());
    rotated.extend_from_slice(&snapshot[split..]);
    rotated.extend_from_slice(&snapshot[..split]);
    Ok(Value::list(rotated))
}

fn b_transpose(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let matrix = list_of(&arg(&args, 0, "transpose", line)?, "transpose", line)?;
    let rows = matrix.borrow().clone();
    for row in &rows {
        if !matches!(row, Value::List(_)) {
            return fail("transpose: строки матрицы должны быть списками", line);
        }
    }
    if rows.is_empty() {
        return Ok(Value::list(Vec::new()));
    }
    let width = match &rows[0] {
        Value::List(items) => items.borrow().len(),
        _ => 0,
    };
    for row in &rows {
        if let Value::List(items) = row {
            if items.borrow().len() != width {
                return fail("transpose: строки разной длины", line);
            }
        }
    }
    let mut columns = Vec::with_capacity(width);
    for column in 0..width {
        let mut values = Vec::with_capacity(rows.len());
        for row in &rows {
            if let Value::List(items) = row {
                values.push(items.borrow()[column].clone());
            }
        }
        columns.push(Value::list(values));
    }
    Ok(Value::list(columns))
}

// --- функции высшего порядка ------------------------------------------------

fn b_compose(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    if args.is_empty() {
        return fail("compose: нужна хотя бы одна функция", line);
    }
    Ok(Value::native("compose", move |interp: &mut Interp, values: Vec<Value>| {
        if values.is_empty() {
            return Err(Signal::error("compose: нужен хотя бы один аргумент", 0));
        }
        let last = args.last().unwrap().clone();
        let mut result = interp.call_value(last, values, 0)?;
        for function in args[..args.len() - 1].iter().rev() {
            result = interp.call_value(function.clone(), vec![result], 0)?;
        }
        Ok(result)
    }))
}

fn b_pipe(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::native("pipe", move |interp: &mut Interp, values: Vec<Value>| {
        if values.is_empty() {
            return Err(Signal::error("pipe: нужен хотя бы один аргумент", 0));
        }
        let mut result = interp.call_value(args[0].clone(), values, 0)?;
        for function in args[1..].iter() {
            result = interp.call_value(function.clone(), vec![result], 0)?;
        }
        Ok(result)
    }))
}

fn b_partial(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let function = arg(&args, 0, "partial", line)?;
    let bound: Vec<Value> = args[1..].to_vec();
    Ok(Value::native("partial", move |interp: &mut Interp, values: Vec<Value>| {
        let mut all = bound.clone();
        all.extend(values);
        interp.call_value(function.clone(), all, 0)
    }))
}

fn b_memoize(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let function = arg(&args, 0, "memoize", line)?;
    let cache: Rc<RefCell<HashMap<String, Value>>> = Rc::new(RefCell::new(HashMap::new()));
    Ok(Value::native("memoize", move |interp: &mut Interp, values: Vec<Value>| {
        let key = values
            .iter()
            .map(crate::value::repr_value)
            .collect::<Vec<_>>()
            .join(",");
        if let Some(found) = cache.borrow().get(&key) {
            return Ok(found.clone());
        }
        let value = interp.call_value(function.clone(), values, 0)?;
        cache.borrow_mut().insert(key, value.clone());
        Ok(value)
    }))
}

// --- строки ----------------------------------------------------------------

fn b_title(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "title", line)?, "title", line)?;
    let mut result = String::new();
    let mut new_word = true;
    for ch in text.chars() {
        if ch.is_alphabetic() {
            if new_word {
                result.extend(ch.to_uppercase());
            } else {
                result.extend(ch.to_lowercase());
            }
            new_word = false;
        } else {
            result.push(ch);
            new_word = true;
        }
    }
    Ok(Value::str(result))
}

fn split_words(text: &str) -> Vec<String> {
    text.split(|ch: char| !(ch.is_alphanumeric()))
        .filter(|part| !part.is_empty())
        .map(|part| part.to_string())
        .collect()
}

fn camel_case(text: &str) -> String {
    let parts = split_words(text);
    if parts.is_empty() {
        return String::new();
    }
    let mut result = String::new();
    let first: Vec<char> = parts[0].chars().collect();
    result.extend(first[0].to_lowercase());
    result.extend(first[1..].iter().map(|ch| ch.to_ascii_lowercase()));
    for part in &parts[1..] {
        let chars: Vec<char> = part.chars().collect();
        result.extend(chars[0].to_uppercase());
        result.extend(chars[1..].iter().map(|ch| ch.to_ascii_lowercase()));
    }
    result
}

fn b_camel_case(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "camel_case", line)?, "camel_case", line)?;
    Ok(Value::str(camel_case(&text)))
}

fn snake_case(text: &str) -> String {
    let mut with_breaks = String::new();
    let chars: Vec<char> = text.chars().collect();
    for (index, ch) in chars.iter().enumerate() {
        if index > 0 && ch.is_uppercase() && chars[index - 1].is_lowercase() {
            with_breaks.push('_');
        }
        with_breaks.push(*ch);
    }
    split_words(&with_breaks)
        .iter()
        .map(|part| part.to_lowercase())
        .collect::<Vec<_>>()
        .join("_")
}

fn b_snake_case(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "snake_case", line)?, "snake_case", line)?;
    Ok(Value::str(snake_case(&text)))
}

fn b_kebab_case(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "kebab_case", line)?, "kebab_case", line)?;
    Ok(Value::str(snake_case(&text).replace('_', "-")))
}

fn b_pascal_case(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "pascal_case", line)?, "pascal_case", line)?;
    let camel = camel_case(&text);
    if camel.is_empty() {
        return Ok(Value::str(String::new()));
    }
    let mut chars = camel.chars();
    let first = chars.next().unwrap().to_uppercase().to_string();
    Ok(Value::str(first + chars.as_str()))
}

fn b_escape(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "escape", line)?, "escape", line)?;
    let escaped = text
        .replace('\\', "\\\\")
        .replace('\n', "\\n")
        .replace('\t', "\\t")
        .replace('\r', "\\r")
        .replace('"', "\\\"");
    Ok(Value::str(escaped))
}

fn b_unescape(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "unescape", line)?, "unescape", line)?;
    let chars: Vec<char> = text.chars().collect();
    let mut result = String::new();
    let mut index = 0;
    while index < chars.len() {
        let ch = chars[index];
        if ch == '\\' && index + 1 < chars.len() {
            let next = chars[index + 1];
            result.push(match next {
                'n' => '\n',
                't' => '\t',
                'r' => '\r',
                '\\' => '\\',
                '"' => '"',
                other => other,
            });
            index += 2;
            continue;
        }
        result.push(ch);
        index += 1;
    }
    Ok(Value::str(result))
}

fn b_format_number(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "format_number", line)?;
    let number = match value.as_number() {
        Some(number) => number,
        None => {
            return fail(
                format!("format_number: ожидалось число, получено {}", value.type_name()),
                line,
            )
        }
    };
    let decimals = match opt(&args, 1) {
        Some(Value::Int(count)) => count.to_i64().unwrap_or(0).max(0),
        Some(other) => {
            return fail(
                format!("format_number: ожидалось целое число, получено {}", other.type_name()),
                line,
            )
        }
        None => 2,
    };
    let separator = match opt(&args, 2) {
        Some(value) => text_of(value, "format_number", line)?,
        None => " ".to_string(),
    };
    let digits = decimals as usize;
    let plain = format!("{number:.digits$}");
    let (sign, rest) = match plain.strip_prefix('-') {
        Some(rest) => ("-", rest),
        None => ("", plain.as_str()),
    };
    let (whole, tail) = match rest.find('.') {
        Some(index) => rest.split_at(index),
        None => (rest, ""),
    };
    let mut grouped = String::new();
    let chars: Vec<char> = whole.chars().collect();
    for (index, ch) in chars.iter().enumerate() {
        if index > 0 && (chars.len() - index) % 3 == 0 {
            grouped.push_str(&separator);
        }
        grouped.push(*ch);
    }
    Ok(Value::str(format!("{sign}{grouped}{tail}")))
}

// --- таблица ---------------------------------------------------------------

fn b_print_table(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let rows = list_of(&arg(&args, 0, "print_table", line)?, "print_table", line)?;
    let snapshot = rows.borrow().clone();
    if snapshot.is_empty() {
        interp.emit("\n");
        return Ok(Value::Null);
    }
    let mut columns: Vec<crate::value::Key> = Vec::new();
    for row in &snapshot {
        let dict = match row {
            Value::Dict(items) => items,
            _ => return fail("print_table: строки должны быть словарями", line),
        };
        let borrowed = dict.borrow();
        for key in borrowed.keys() {
            if !columns.contains(key) {
                columns.push(key.clone());
            }
        }
    }
    let mut widths: Vec<usize> = columns
        .iter()
        .map(|column| to_str(&key_value(column)).chars().count())
        .collect();

    let cell = |row: &Value, column: &crate::value::Key| -> String {
        match row {
            Value::Dict(items) => items
                .borrow()
                .get(column)
                .map(to_str)
                .unwrap_or_default(),
            _ => String::new(),
        }
    };

    for row in &snapshot {
        for (index, column) in columns.iter().enumerate() {
            widths[index] = widths[index].max(cell(row, column).chars().count());
        }
    }

    let pad = |text: &str, width: usize| -> String {
        let mut result = text.to_string();
        let length = text.chars().count();
        if length < width {
            result.push_str(&" ".repeat(width - length));
        }
        result
    };

    let header: Vec<String> = columns
        .iter()
        .enumerate()
        .map(|(index, column)| pad(&to_str(&key_value(column)), widths[index]))
        .collect();
    interp.emit(&header.join("  "));
    interp.emit("\n");

    let dashes: Vec<String> = widths.iter().map(|width| "-".repeat(*width)).collect();
    interp.emit(&dashes.join("  "));
    interp.emit("\n");

    for row in &snapshot {
        let cells: Vec<String> = columns
            .iter()
            .enumerate()
            .map(|(index, column)| pad(&cell(row, column), widths[index]))
            .collect();
        interp.emit(&cells.join("  "));
        interp.emit("\n");
    }
    Ok(Value::Null)
}

// --- JSON ------------------------------------------------------------------

fn to_json(value: &Value) -> serde_json::Value {
    match value {
        Value::Null => serde_json::Value::Null,
        Value::Bool(flag) => serde_json::Value::Bool(*flag),
        Value::Int(number) => match number.to_i64() {
            Some(value) => serde_json::Value::Number(value.into()),
            None => serde_json::Value::String(number.to_string()),
        },
        Value::Float(number) => match serde_json::Number::from_f64(*number) {
            Some(value) => serde_json::Value::Number(value),
            None => serde_json::Value::Null,
        },
        Value::Str(text) => serde_json::Value::String((**text).clone()),
        Value::List(items) => {
            serde_json::Value::Array(items.borrow().iter().map(to_json).collect())
        }
        Value::Dict(items) => {
            let mut map = serde_json::Map::new();
            for (key, item) in items.borrow().iter() {
                map.insert(to_str(&key_value(key)), to_json(item));
            }
            serde_json::Value::Object(map)
        }
        other => serde_json::Value::String(to_str(other)),
    }
}

fn from_json(value: &serde_json::Value) -> Value {
    match value {
        serde_json::Value::Null => Value::Null,
        serde_json::Value::Bool(flag) => Value::Bool(*flag),
        serde_json::Value::Number(number) => {
            if let Some(integer) = number.as_i64() {
                Value::int(integer)
            } else if let Some(float) = number.as_f64() {
                Value::Float(float)
            } else {
                Value::Null
            }
        }
        serde_json::Value::String(text) => Value::str(text.clone()),
        serde_json::Value::Array(items) => Value::list(items.iter().map(from_json).collect()),
        serde_json::Value::Object(map) => {
            let mut result = indexmap::IndexMap::new();
            for (key, item) in map {
                result.insert(
                    crate::value::Key::Str(key.clone()),
                    from_json(item),
                );
            }
            Value::dict(result)
        }
    }
}

fn b_json_stringify(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "json_stringify", line)?;
    let indent = match opt(&args, 1) {
        Some(Value::Int(number)) => number.to_i64().unwrap_or(0).max(0) as usize,
        _ => 0,
    };
    let json = to_json(&value);
    let text = if indent > 0 {
        serde_json::to_string_pretty(&json).unwrap_or_else(|_| "null".to_string())
    } else {
        serde_json::to_string(&json).unwrap_or_else(|_| "null".to_string())
    };
    Ok(Value::str(text))
}

fn b_json_parse(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "json_parse", line)?, "json_parse", line)?;
    match serde_json::from_str::<serde_json::Value>(&text) {
        Ok(value) => Ok(from_json(&value)),
        Err(error) => fail(format!("json_parse: {error}"), line),
    }
}

// --- кодирование и хеши ------------------------------------------------------

fn b_base64_encode(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "base64_encode", line)?, "base64_encode", line)?;
    let encoded = base64::engine::general_purpose::STANDARD.encode(text.as_bytes());
    Ok(Value::str(encoded))
}

fn b_base64_decode(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "base64_decode", line)?, "base64_decode", line)?;
    match base64::engine::general_purpose::STANDARD.decode(text.as_bytes()) {
        Ok(bytes) => Ok(Value::str(String::from_utf8_lossy(&bytes).to_string())),
        Err(_) => fail("base64_decode: некорректная строка base64", line),
    }
}

fn hex_of(bytes: &[u8]) -> String {
    let mut text = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        text.push_str(&format!("{byte:02x}"));
    }
    text
}

fn b_md5(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = to_str(&arg(&args, 0, "md5", line)?);
    let digest = Md5::digest(text.as_bytes());
    Ok(Value::str(hex_of(&digest)))
}

fn b_sha1(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = to_str(&arg(&args, 0, "sha1", line)?);
    use sha1::Sha1;
    let digest = Sha1::digest(text.as_bytes());
    Ok(Value::str(hex_of(&digest)))
}

fn b_sha256(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = to_str(&arg(&args, 0, "sha256", line)?);
    let digest = Sha256::digest(text.as_bytes());
    Ok(Value::str(hex_of(&digest)))
}

fn b_oct(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "oct", line)?;
    match value {
        Value::Int(number) => Ok(Value::str(format!("0o{number:o}"))),
        other => fail(
            format!("oct: ожидалось целое число, получено {}", other.type_name()),
            line,
        ),
    }
}

// --- регулярные выражения ---------------------------------------------------

fn compile(pattern: &str, name: &str, line: i64) -> HResult<Regex> {
    match Regex::new(pattern) {
        Ok(regex) => Ok(regex),
        Err(error) => fail(format!("{name}: {error}"), line),
    }
}

fn b_re_match(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let pattern = text_of(&arg(&args, 0, "re_match", line)?, "re_match", line)?;
    let text = text_of(&arg(&args, 1, "re_match", line)?, "re_match", line)?;
    let regex = compile(&pattern, "re_match", line)?;
    Ok(Value::Bool(match regex.find(&text) {
        Some(found) => found.start() == 0 && found.end() == text.len(),
        None => false,
    }))
}

fn b_re_search(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let pattern = text_of(&arg(&args, 0, "re_search", line)?, "re_search", line)?;
    let text = text_of(&arg(&args, 1, "re_search", line)?, "re_search", line)?;
    let regex = compile(&pattern, "re_search", line)?;
    Ok(Value::Bool(regex.is_match(&text)))
}

fn b_re_find_all(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let pattern = text_of(&arg(&args, 0, "re_find_all", line)?, "re_find_all", line)?;
    let text = text_of(&arg(&args, 1, "re_find_all", line)?, "re_find_all", line)?;
    let regex = compile(&pattern, "re_find_all", line)?;
    Ok(Value::list(
        regex
            .find_iter(&text)
            .map(|found| Value::str(found.as_str().to_string()))
            .collect(),
    ))
}

fn b_re_replace(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let pattern = text_of(&arg(&args, 0, "re_replace", line)?, "re_replace", line)?;
    let replacement = text_of(&arg(&args, 1, "re_replace", line)?, "re_replace", line)?;
    let text = text_of(&arg(&args, 2, "re_replace", line)?, "re_replace", line)?;
    let regex = compile(&pattern, "re_replace", line)?;
    Ok(Value::str(
        regex.replace_all(&text, replacement.as_str()).to_string(),
    ))
}

fn b_re_split(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let pattern = text_of(&arg(&args, 0, "re_split", line)?, "re_split", line)?;
    let text = text_of(&arg(&args, 1, "re_split", line)?, "re_split", line)?;
    let regex = compile(&pattern, "re_split", line)?;
    Ok(Value::list(
        regex
            .split(&text)
            .map(|part| Value::str(part.to_string()))
            .collect(),
    ))
}

// --- комбинаторика ----------------------------------------------------------

fn combinations_of(items: &[Value], count: usize) -> Vec<Vec<Value>> {
    if count == 0 {
        return vec![Vec::new()];
    }
    if items.len() < count {
        return Vec::new();
    }
    let mut result = Vec::new();
    for index in 0..=items.len() - count {
        for mut tail in combinations_of(&items[index + 1..], count - 1) {
            let mut combination = Vec::with_capacity(count);
            combination.push(items[index].clone());
            combination.append(&mut tail);
            result.push(combination);
        }
    }
    result
}

fn b_combinations(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "combinations", line)?, "combinations", line)?;
    let count = match &arg(&args, 1, "combinations", line)? {
        Value::Int(number) => number.to_i64().unwrap_or(0).max(0) as usize,
        other => {
            return fail(
                format!("combinations: ожидалось целое число, получено {}", other.type_name()),
                line,
            )
        }
    };
    let snapshot = items.borrow().clone();
    Ok(Value::list(
        combinations_of(&snapshot, count)
            .into_iter()
            .map(Value::list)
            .collect(),
    ))
}

fn b_center(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let text = text_of(&arg(&args, 0, "center", line)?, "center", line)?;
    let width = match &arg(&args, 1, "center", line)? {
        Value::Int(number) => number.to_i64().unwrap_or(0).max(0) as usize,
        other => {
            return fail(
                format!("center: ожидалось целое число, получено {}", other.type_name()),
                line,
            )
        }
    };
    let fill = match opt(&args, 2) {
        Some(value) => text_of(value, "center", line)?,
        None => " ".to_string(),
    };
    let fill_char = fill.chars().next().unwrap_or(' ');
    let length = text.chars().count();
    if length >= width {
        return Ok(Value::str(text));
    }
    let extra = width - length;
    let left = extra / 2;
    let right = extra - left;
    let mut result = String::new();
    result.extend(std::iter::repeat(fill_char).take(left));
    result.push_str(&text);
    result.extend(std::iter::repeat(fill_char).take(right));
    Ok(Value::str(result))
}

fn b_factorial(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = match &arg(&args, 0, "factorial", line)? {
        Value::Int(number) => number.clone(),
        other => {
            return fail(
                format!("factorial: ожидалось целое число, получено {}", other.type_name()),
                line,
            )
        }
    };
    if value.sign() == num_bigint::Sign::Minus {
        return fail("factorial: нужно неотрицательное число", line);
    }
    let mut limit = match value.to_i64() {
        Some(number) => number,
        None => return fail("factorial: слишком большое число", line),
    };
    let mut result = num_bigint::BigInt::from(1);
    while limit > 1 {
        result *= limit;
        limit -= 1;
    }
    Ok(Value::Int(result))
}

fn extreme_by(
    interp: &mut Interp,
    args: Vec<Value>,
    line: i64,
    want_max: bool,
    name: &str,
) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, name, line)?, name, line)?;
    let key_function = arg(&args, 1, name, line)?;
    let snapshot = items.borrow().clone();
    if snapshot.is_empty() {
        return fail(format!("{name}: пустой список"), line);
    }
    let mut best: Option<(Value, Value)> = None;
    for item in snapshot {
        let key = interp.call_value(key_function.clone(), vec![item.clone()], line)?;
        best = Some(match best {
            None => (key, item),
            Some((best_key, best_item)) => {
                let ordering = crate::builtins::compare_values(&key, &best_key);
                let better = if want_max {
                    ordering == std::cmp::Ordering::Greater
                } else {
                    ordering == std::cmp::Ordering::Less
                };
                if better {
                    (key, item)
                } else {
                    (best_key, best_item)
                }
            }
        });
    }
    Ok(best.map(|(_, item)| item).unwrap_or(Value::Null))
}

fn b_max_by(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    extreme_by(interp, args, line, true, "max_by")
}

fn b_min_by(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    extreme_by(interp, args, line, false, "min_by")
}

fn b_for_each(interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "for_each", line)?, "for_each", line)?;
    let function = arg(&args, 1, "for_each", line)?;
    let snapshot = items.borrow().clone();
    for item in snapshot {
        interp.call_value(function.clone(), vec![item], line)?;
    }
    Ok(Value::Null)
}

fn b_is_prime(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let number = match &arg(&args, 0, "is_prime", line)? {
        Value::Int(number) => number.clone(),
        other => {
            return fail(
                format!("is_prime: ожидалось целое число, получено {}", other.type_name()),
                line,
            )
        }
    };
    use num_bigint::BigInt;
    if number < BigInt::from(2) {
        return Ok(Value::Bool(false));
    }
    let two = BigInt::from(2);
    let three = BigInt::from(3);
    if &number % &two == BigInt::from(0) {
        return Ok(Value::Bool(number == two));
    }
    let mut divisor = three;
    let limit = BigInt::from(number.to_f64().unwrap_or(f64::MAX).sqrt() as i64);
    while &divisor <= &limit {
        if &number % &divisor == BigInt::from(0) {
            return Ok(Value::Bool(false));
        }
        divisor += BigInt::from(2);
    }
    Ok(Value::Bool(true))
}

fn b_mode(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let items = list_of(&arg(&args, 0, "mode", line)?, "mode", line)?;
    let snapshot = items.borrow().clone();
    if snapshot.is_empty() {
        return fail("mode: пустой список", line);
    }
    let mut best: Option<(Value, usize)> = None;
    for (index, item) in snapshot.iter().enumerate() {
        let count = snapshot.iter().filter(|other| crate::value::equals(other, item)).count();
        let better = match &best {
            None => true,
            Some((_, best_count)) => count > *best_count,
        };
        if better {
            best = Some((snapshot[index].clone(), count));
        }
    }
    Ok(best.map(|(value, _)| value).unwrap_or(Value::Null))
}

fn b_hex_str(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "hex", line)?;
    match value {
        Value::Int(number) => Ok(Value::str(format!("0x{number:x}"))),
        Value::Str(text) => {
            let encoded: String = text.as_bytes().iter().map(|byte| format!("{byte:02x}")).collect();
            Ok(Value::str(encoded))
        }
        other => fail(
            format!("hex: ожидалось число или строка, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_bin_str(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "bin", line)?;
    match value {
        Value::Int(number) => Ok(Value::str(format!("0b{number:b}"))),
        other => fail(
            format!("bin: ожидалось целое число, получено {}", other.type_name()),
            line,
        ),
    }
}

fn variance_of(args: &[Value], name: &str, line: i64) -> HResult<f64> {
    let items = list_of(&arg(args, 0, name, line)?, name, line)?;
    let snapshot = items.borrow().clone();
    if snapshot.is_empty() {
        return fail(format!("{name}: пустой список"), line);
    }
    let numbers: Vec<f64> = snapshot
        .iter()
        .map(|item| {
            item.as_number()
                .ok_or_else(|| Signal::error(format!("{name}: в списке не число"), line))
        })
        .collect::<Result<Vec<f64>, Signal>>()?;
    let average = numbers.iter().sum::<f64>() / numbers.len() as f64;
    let total: f64 = numbers.iter().map(|value| (value - average).powi(2)).sum();
    Ok(total / numbers.len() as f64)
}

fn b_variance(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(variance_of(&args, "variance", line)?))
}

fn b_stddev(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    Ok(Value::Float(variance_of(&args, "stddev", line)?.sqrt()))
}

fn b_percentile(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let mut numbers = list_of(&arg(&args, 0, "percentile", line)?, "percentile", line)?
        .borrow()
        .iter()
        .map(|item| {
            item.as_number()
                .ok_or_else(|| Signal::error("percentile: в списке не число", line))
        })
        .collect::<Result<Vec<f64>, Signal>>()?;
    numbers.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let percent = match &arg(&args, 1, "percentile", line)? {
        value => value.as_number().unwrap_or(0.0),
    };
    if !(0.0..=100.0).contains(&percent) {
        return fail("percentile: процент должен быть от 0 до 100", line);
    }
    if numbers.len() == 1 {
        return Ok(Value::Float(numbers[0]));
    }
    let position = (numbers.len() - 1) as f64 * percent / 100.0;
    let lower = position.floor() as usize;
    let upper = position.ceil() as usize;
    if lower == upper {
        return Ok(Value::Float(numbers[lower]));
    }
    let weight = position - lower as f64;
    Ok(Value::Float(
        numbers[lower] * (1.0 - weight) + numbers[upper] * weight,
    ))
}

fn b_set(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "set", line)?;
    let key = arg(&args, 1, "set", line)?;
    let item = arg(&args, 2, "set", line)?;
    match &value {
        Value::Dict(items) => {
            items.borrow_mut().insert(hashable_key(&key), item);
            Ok(value)
        }
        other => fail(
            format!("set: ожидался словарь, получено {}", other.type_name()),
            line,
        ),
    }
}

fn b_update(_interp: &mut Interp, args: Vec<Value>, line: i64) -> HResult<Value> {
    let value = arg(&args, 0, "update", line)?;
    let source = arg(&args, 1, "update", line)?;
    let result = value.clone();
    match (&value, &source) {
        (Value::Dict(target), Value::Dict(source_items)) => {
            let pairs: Vec<(crate::value::Key, Value)> = source_items
                .borrow()
                .iter()
                .map(|(key, item)| (key.clone(), item.clone()))
                .collect();
            let mut borrowed = target.borrow_mut();
            for (key, item) in pairs {
                borrowed.insert(key, item);
            }
            Ok(result)
        }
        (Value::Dict(_), other) => fail(
            format!("update: ожидался словарь, получено {}", other.type_name()),
            line,
        ),
        (other, _) => fail(
            format!("update: ожидался словарь, получено {}", other.type_name()),
            line,
        ),
    }
}

// --- время -----------------------------------------------------------------

fn b_date_str(_interp: &mut Interp, _args: Vec<Value>, _line: i64) -> HResult<Value> {
    let now = chrono::Local::now();
    Ok(Value::str(now.format("%Y-%m-%d").to_string()))
}

fn b_time_str(_interp: &mut Interp, _args: Vec<Value>, _line: i64) -> HResult<Value> {
    let now = chrono::Local::now();
    Ok(Value::str(now.format("%H:%M:%S").to_string()))
}

fn b_datetime_str(_interp: &mut Interp, _args: Vec<Value>, _line: i64) -> HResult<Value> {
    let now = chrono::Local::now();
    Ok(Value::str(now.format("%Y-%m-%d %H:%M:%S").to_string()))
}
