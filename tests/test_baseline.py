from __future__ import annotations

from pathlib import Path

import sys

from glot.testing.baseline import (
    BaselineRecord,
    BaselineStore,
    CommandCapture,
    SubprocessTestRunner,
    captures_match,
    diff_captures,
)


def test_captures_match():
    a = CommandCapture(exit_code=0, stdout="ok\n")
    b = CommandCapture(exit_code=0, stdout="ok\n")
    assert captures_match(a, b)
    assert not captures_match(a, CommandCapture(exit_code=1, stdout="ok\n"))


def test_diff_captures():
    d = diff_captures(
        CommandCapture(exit_code=0, stdout="a"),
        CommandCapture(exit_code=1, stdout="b"),
    )
    assert "exit_code" in d
    assert "stdout" in d


def test_baseline_store_roundtrip(tmp_path: Path):
    store = BaselineStore(cache_dir=tmp_path)
    rec = BaselineRecord(
        file_path="f.py",
        test_command=["python", "-c", "print(1)"],
        capture=CommandCapture(exit_code=0, stdout="x"),
    )
    store.put(rec)
    store2 = BaselineStore(cache_dir=tmp_path)
    got = store2.get("f.py", ["python", "-c", "print(1)"])
    assert got is not None
    assert got.capture.stdout == "x"


def test_runner_echo(tmp_path: Path):
    runner = SubprocessTestRunner()
    cap = runner.run_command(
        [sys.executable, "-c", "print('hi')"],
        tmp_path,
    )
    assert cap.exit_code == 0
    assert "hi" in cap.stdout
