"""Сверяет вывод примеров между Python-версией и Rust-версией Hyrdon.

    python rust/check_parity.py [--bin путь\\к\\hyrdon.exe]

Печатает OK по каждому примеру и возвращает код 1, если есть расхождения.
"""

import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
NORMALIZE = [
    (re.compile(r"\d{4}-\d{2}-\d{2}"), "дата"),
    (re.compile(r"\d{2}:\d{2}:\d{2}"), "время"),
    (re.compile(r"время расчёта: \S+ с"), "время расчёта: N с"),
    (re.compile(r"за [\d.e-]+ с"), "за N с"),
]


def normalize(text):
    for pattern, replacement in NORMALIZE:
        text = pattern.sub(replacement, text)
    return text.strip()


def run(command):
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    return normalize(result.stdout + result.stderr)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin", default=str(ROOT / "rust/hyrdon-rs/target/release/hyrdon.exe"))
    args = parser.parse_args()

    binary = pathlib.Path(args.bin)
    if not binary.exists():
        print(f"нет сборки Rust: {binary}\nсоберите: cargo build --release")
        return 2

    failed = 0
    for example in sorted((ROOT / "examples").glob("*.hyd")):
        python_out = run([sys.executable, str(ROOT / "run.py"), str(example)])
        rust_out = run([str(binary), str(example)])
        if python_out == rust_out:
            print(f"OK  {example.name}")
            continue
        failed += 1
        print(f"DIF {example.name}")
        for line in python_out.splitlines():
            if line not in rust_out.splitlines():
                print(f"  python: {line}")
        for line in rust_out.splitlines():
            if line not in python_out.splitlines():
                print(f"  rust:   {line}")

    print("всё совпадает" if not failed else f"расхождений: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
