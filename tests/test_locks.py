"""One program at a time, whichever way the other one ends."""

import subprocess
import sys
from pathlib import Path

from internship_agent.locks import only_one

SRC = Path(__file__).parents[1] / "src"
_HOLD = """
import sys, time
from pathlib import Path
from internship_agent.locks import only_one
with only_one(Path(sys.argv[1])) as is_only:
    print(is_only, flush=True)
    time.sleep(60)
"""


def test_the_second_one_is_told(tmp_path: Path) -> None:
    file = tmp_path / "run" / "a.lock"
    with only_one(file) as first, only_one(file) as second, only_one(tmp_path / "b") as other:
        assert (first, second, other) == (True, False, True)
    with only_one(file) as again:
        assert again


def test_an_error_lets_go_of_it(tmp_path: Path) -> None:
    try:
        with only_one(tmp_path / "a"):
            raise ZeroDivisionError
    except ZeroDivisionError:
        pass
    with only_one(tmp_path / "a") as is_only:
        assert is_only


def test_a_killed_program_lets_go_of_it(tmp_path: Path) -> None:
    file = tmp_path / "a"
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLD, str(file)], cwd=SRC, stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "True"
        with only_one(file) as is_only:
            assert not is_only
    finally:
        holder.kill()
        holder.communicate()
    with only_one(file) as is_only:
        assert is_only
