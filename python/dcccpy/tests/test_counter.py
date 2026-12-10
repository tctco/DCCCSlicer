from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import dcccpy


def _fake_executable(tmp_path: Path) -> Path:
    executable = tmp_path / "DCCCcore"
    executable.write_text("placeholder", encoding="utf-8")
    return executable


def _mock_process(monkeypatch: pytest.MonkeyPatch, returncode: int = 0) -> None:
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=returncode,
            stdout="fake DCCCcore output",
            stderr="",
        )

    monkeypatch.setattr("dcccpy.core.subprocess.run", fake_run)


def _events():
    return dcccpy.get_usage_events(limit=100)


def test_api_and_execution_are_counted_once_for_wrapped_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = _fake_executable(tmp_path)
    monkeypatch.setenv("DCCCPY_COUNTER_DB", str(tmp_path / "usage.sqlite3"))
    monkeypatch.setenv("DCCCPY_COUNTER_ENABLED", "1")
    monkeypatch.setenv("DCCCPY_DCCCCORE", str(exe))
    _mock_process(monkeypatch)

    result = dcccpy.centiloid("input.nii", output=tmp_path / "out.nii")
    assert result.returncode == 0
    rows = list(reversed(_events()))
    assert sorted(
        (r["event_type"], r["api_name"]) for r in rows
    ) == sorted([
        ("api_call", "centiloid"),
        ("execution", "centiloid"),
    ])
def test_direct_run_counts_as_api_and_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = _fake_executable(tmp_path)
    monkeypatch.setenv("DCCCPY_COUNTER_DB", str(tmp_path / "usage.sqlite3"))
    monkeypatch.setenv("DCCCPY_DCCCCORE", str(exe))
    _mock_process(monkeypatch)

    result = dcccpy.run(["--help"], check=False)

    assert result.returncode == 0
    rows = list(reversed(_events()))
    assert sorted(
        (r["event_type"], r["api_name"]) for r in rows
    ) == sorted([
        ("api_call", "run"),
        ("execution", "--help"),
    ])

def test_api_call_is_counted_when_validation_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DCCCPY_COUNTER_DB", str(tmp_path / "usage.sqlite3"))

    with pytest.raises(TypeError):
        dcccpy.centiloid()

    rows = _events()
    assert len(rows) == 1
    assert rows[0]["event_type"] == "api_call"
    assert rows[0]["api_name"] == "centiloid"


def test_nonzero_process_return_is_still_an_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = _fake_executable(tmp_path)
    monkeypatch.setenv("DCCCPY_COUNTER_DB", str(tmp_path / "usage.sqlite3"))
    monkeypatch.setenv("DCCCPY_DCCCCORE", str(exe))
    _mock_process(monkeypatch, returncode=2)

    result = dcccpy.run(["centiloid"], check=False)

    assert result.returncode == 2
    rows = list(reversed(_events()))
    execution_rows = [
        r for r in rows if r["event_type"] == "execution"
    ]
    assert len(execution_rows) == 1
    assert execution_rows[0]["api_name"] == "centiloid"
    assert execution_rows[0]["returncode"] == 2


def test_counter_can_be_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = _fake_executable(tmp_path)
    monkeypatch.setenv("DCCCPY_COUNTER_DB", str(tmp_path / "usage.sqlite3"))
    monkeypatch.setenv("DCCCPY_COUNTER_ENABLED", "0")
    monkeypatch.setenv("DCCCPY_DCCCCORE", str(exe))
    _mock_process(monkeypatch)

    dcccpy.run(["--help"], check=False)

    assert not (tmp_path / "usage.sqlite3").exists()
    assert dcccpy.get_usage_stats() == []
