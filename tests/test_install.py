"""`install.py` on Windows, where a running program keeps its files (nothing is installed here)."""

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "install.py"


@pytest.fixture
def installer(tmp_path: Path, monkeypatch):
    spec = importlib.util.spec_from_file_location("installer", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "HERE", tmp_path)
    monkeypatch.setattr(module, "PROGRAMS", tmp_path / ".venv" / "Scripts")
    monkeypatch.setattr(sys, "argv", ["install.py"])
    module.steps = []
    monkeypatch.setattr(module, "install_program", lambda: module.steps.append("program"))
    monkeypatch.setattr(module, "build_pages", lambda: module.steps.append("pages"))
    (tmp_path / ".venv" / "Scripts").mkdir(parents=True)
    return module


@pytest.mark.skipif(os.name != "nt", reason="only Windows keeps the files of a running program")
def test_an_open_program_stops_the_update_before_it_begins(installer, tmp_path: Path) -> None:
    program = tmp_path / ".venv" / "Scripts" / "internship-agent.exe"
    shutil.copy(os.environ["COMSPEC"], program)
    before = program.read_bytes()
    running = subprocess.Popen([program, "/c", "pause"], stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL)  # fmt: skip
    try:
        with pytest.raises(SystemExit) as stop:
            installer.main()
    finally:
        running.communicate(b"\n", timeout=10)
    said = str(stop.value)
    assert installer.steps == [], "neither pip nor npm was started"
    assert "hâlâ açık" in said and "still open" in said and "internship-agent.exe" in said
    installer.main()
    assert installer.steps == ["program", "pages"], "after closing it, the same command works"
    assert program.read_bytes() == before


def test_files_that_nobody_uses_stop_nothing(installer, tmp_path: Path, monkeypatch) -> None:
    scripts = tmp_path / ".venv" / "Scripts"
    for name in ("internship-agent.exe", "part.pyd", "own.exe", "readme.txt"):
        (scripts / name).write_bytes(b"content")
    (scripts / "part.pyd").chmod(0o444)
    try:
        assert installer.file_in_use() is None, "a read-only file is not a running program"
    finally:
        (scripts / "part.pyd").chmod(0o644)
    assert (scripts / "part.pyd").read_bytes() == b"content"


def test_a_first_installation_has_nothing_to_close(installer, tmp_path: Path) -> None:
    shutil.rmtree(tmp_path / ".venv")
    assert installer.file_in_use() is None
