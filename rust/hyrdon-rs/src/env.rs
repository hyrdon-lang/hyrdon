//! Области видимости Hyrdon.

use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

use crate::error::{fail, HResult};
use crate::value::Value;

pub struct Scope {
    pub vars: HashMap<String, Value>,
    pub consts: HashSet<String>,
    pub parent: Option<Env>,
}

pub type Env = Rc<RefCell<Scope>>;

pub fn new_env(parent: Option<Env>) -> Env {
    Rc::new(RefCell::new(Scope {
        vars: HashMap::new(),
        consts: HashSet::new(),
        parent,
    }))
}

pub fn define(env: &Env, name: &str, value: Value, is_const: bool) {
    let mut scope = env.borrow_mut();
    scope.vars.insert(name.to_string(), value);
    if is_const {
        scope.consts.insert(name.to_string());
    } else if !scope.consts.is_empty() {
        scope.consts.remove(name);
    }
}

pub fn get(env: &Env, name: &str, line: i64) -> HResult<Value> {
    let mut current = Some(env.clone());
    while let Some(scope) = current {
        let borrowed = scope.borrow();
        if let Some(value) = borrowed.vars.get(name) {
            return Ok(value.clone());
        }
        current = borrowed.parent.clone();
    }
    fail(format!("переменная '{name}' не определена"), line)
}

pub fn assign(env: &Env, name: &str, value: Value, line: i64) -> HResult<()> {
    let mut current = Some(env.clone());
    while let Some(scope) = current {
        let mut borrowed = scope.borrow_mut();
        if borrowed.vars.contains_key(name) {
            if borrowed.consts.contains(name) {
                return fail(format!("нельзя изменить константу '{name}'"), line);
            }
            borrowed.vars.insert(name.to_string(), value);
            return Ok(());
        }
        let parent = borrowed.parent.clone();
        drop(borrowed);
        current = parent;
    }
    fail(format!("переменная '{name}' не определена"), line)
}

pub fn contains(env: &Env, name: &str) -> bool {
    let mut current = Some(env.clone());
    while let Some(scope) = current {
        let borrowed = scope.borrow();
        if borrowed.vars.contains_key(name) {
            return true;
        }
        current = borrowed.parent.clone();
    }
    false
}
