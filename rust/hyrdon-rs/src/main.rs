//! Hyrdon на Rust: командная строка.

mod builtin_aliases;
mod builtin_docs;
mod builtins;
mod builtins_extra;
mod builtins_more;
mod env;
mod error;
mod interp;
mod lexer;
mod parser;
mod value;

use std::io::{BufRead, Write};

use interp::{error_to_string, Interp};
use value::Value;

const VERSION: &str = "1.0.0";

fn main() {
    std::process::exit(run());
}

fn run() -> i32 {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.is_empty() {
        return repl();
    }
    match args[0].as_str() {
        "-h" | "--help" | "-?" => {
            print!("{}", usage());
            0
        }
        "-v" | "--version" => {
            println!("Hyrdon {VERSION} (Rust)");
            0
        }
        "-e" => {
            if args.len() < 2 {
                eprintln!("Не указан код после -e");
                return 2;
            }
            run_source(&args[1], "<код>", Vec::new())
        }
        other if other.starts_with('-') => {
            eprintln!("Неизвестная опция {other}\n");
            print!("{}", usage());
            2
        }
        path => {
            let source = match std::fs::read_to_string(path) {
                Ok(text) => text,
                Err(error) => {
                    eprintln!("Не удалось прочитать файл: {error}");
                    return 2;
                }
            };
            let name = std::path::Path::new(path)
                .file_name()
                .map(|value| value.to_string_lossy().to_string())
                .unwrap_or_else(|| path.to_string());
            run_source(&source, &name, args[1..].to_vec())
        }
    }
}

fn run_source(source: &str, name: &str, script_args: Vec<String>) -> i32 {
    let mut interpreter = Interp::new();
    let argv = Value::list(script_args.into_iter().map(Value::str).collect());
    env::define(&interpreter.globals, "argv", argv, true);

    match interpreter.run_source(source, name) {
        Ok(_) => 0,
        Err(error::Signal::Exit(code)) => code,
        Err(error::Signal::Error(mut failure)) => {
            if failure.line == 0 {
                failure.line = 1;
            }
            let lines: Vec<&str> = source.lines().collect();
            eprintln!("{}", error_to_string(&failure, name, &lines));
            1
        }
        Err(other) => {
            eprintln!("Ошибка выполнения: {other:?}");
            1
        }
    }
}

fn repl() -> i32 {
    let mut interpreter = Interp::new();
    println!(
        "Hyrdon {VERSION} (Rust) — язык программирования\n\
         Введите код и нажмите Enter. Пустая строка завершает REPL."
    );
    let stdin = std::io::stdin();
    loop {
        print!("hyd> ");
        let _ = std::io::stdout().flush();
        let mut line = String::new();
        match stdin.lock().read_line(&mut line) {
            Ok(0) => break,
            Ok(_) => {}
            Err(_) => break,
        }
        if line.trim().is_empty() {
            break;
        }
        if line.trim() == "exit" || line.trim() == "quit" {
            break;
        }
        match interpreter.run_source(&line, "<repl>") {
            Ok(Value::Null) => {}
            Ok(value) => println!("{}", value::repr_value(&value)),
            Err(error::Signal::Error(failure)) => {
                eprintln!("Ошибка: {}", failure.message);
            }
            Err(error::Signal::Exit(code)) => return code,
            Err(_) => {}
        }
    }
    0
}

fn usage() -> String {
    format!(
        "Hyrdon {VERSION} (Rust)\n\n\
         Использование:\n\
         \x20 hyrdon                     запустить REPL\n\
         \x20 hyrdon <файл.hyd> [args]   выполнить файл\n\
         \x20 hyrdon -e \"<код>\"          выполнить код из строки\n\
         \x20 hyrdon --version           версия\n\
         \x20 hyrdon --help              эта справка\n"
    )
}
