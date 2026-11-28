//! Ошибки и управляющие сигналы Hyrdon.

use crate::value::Value;

#[derive(Debug, Clone)]
pub struct HyError {
    pub message: String,
    pub line: i64,
    pub frames: Vec<(String, i64)>,
}

impl HyError {
    pub fn new(message: impl Into<String>, line: i64) -> Self {
        Self {
            message: message.into(),
            line,
            frames: Vec::new(),
        }
    }
}

#[derive(Debug)]
pub enum Signal {
    Error(HyError),
    Return(Value),
    Break,
    Continue,
    Exit(i32),
}

impl Signal {
    pub fn error(message: impl Into<String>, line: i64) -> Self {
        Signal::Error(HyError::new(message, line))
    }
}

pub type HResult<T> = Result<T, Signal>;

pub fn fail<T>(message: impl Into<String>, line: i64) -> HResult<T> {
    Err(Signal::error(message, line))
}
