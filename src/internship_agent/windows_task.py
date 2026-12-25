"""The task with which Windows starts the daily run.

It belongs to the student's own account: no administrator, no password, no service. It starts
`daily.py` every half hour and after signing in. That program looks whether something is due and
ends, almost always at once. So the time in Poland is right wherever the computer is and when the
clocks change, a day that was slept through is caught up, and nothing runs in between.
"""

import os
import subprocess
import sys
import tempfile
from datetime import datetime, time
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree

from .agenda import WARSAW
from .startup import SetupProblem

NAME = "InternOS daily search"
State = Literal["on", "paused", "off"]

_NAMESPACE = "http://schemas.microsoft.com/windows/2004/02/mit/task"
_WINDOWS_ONLY = "Yalnızca Windows'ta var / Only on Windows: docs/running.md"


def definition(python: Path, home: Path, run_at: str, now: datetime, user: str) -> bytes:
    """The task as Windows reads it. `python` is the one without a window."""
    hour, minute = map(int, run_at.split(":"))
    in_poland = datetime.combine(now.astimezone(WARSAW).date(), time(hour, minute), WARSAW)
    # Without an offset, Windows keeps to the clock on the wall, also when that changes.
    start = in_poland.astimezone(now.tzinfo).replace(tzinfo=None)
    task = ElementTree.Element("Task", version="1.2", xmlns=_NAMESPACE)

    def add(parent: ElementTree.Element, **values: str) -> None:
        for name, value in values.items():
            ElementTree.SubElement(parent, name).text = value

    about = ElementTree.SubElement(task, "RegistrationInfo")
    add(about, Description="InternOS: internship-agent daily on / off / status")

    triggers = ElementTree.SubElement(task, "Triggers")
    clock = ElementTree.SubElement(triggers, "TimeTrigger")
    # The order is part of the format. Without a duration, it goes on for ever.
    add(ElementTree.SubElement(clock, "Repetition"), Interval="PT30M")
    add(clock, StartBoundary=start.isoformat(timespec="seconds"), Enabled="true")
    sign_in = ElementTree.SubElement(triggers, "LogonTrigger")
    # The user has to be named: only an administrator may make a task that everybody starts.
    add(sign_in, Enabled="true", UserId=user, Delay="PT1M")

    principals = ElementTree.SubElement(task, "Principals")
    student = ElementTree.SubElement(principals, "Principal", id="Author")
    add(student, UserId=user, LogonType="InteractiveToken", RunLevel="LeastPrivilege")

    add(
        ElementTree.SubElement(task, "Settings"),
        MultipleInstancesPolicy="IgnoreNew",
        DisallowStartIfOnBatteries="false",
        StopIfGoingOnBatteries="false",
        StartWhenAvailable="true",
        Enabled="true",
        WakeToRun="false",
        ExecutionTimeLimit="PT30M",
        Priority="7",  # below what the student is doing
    )
    actions = ElementTree.SubElement(task, "Actions", Context="Author")
    add(
        ElementTree.SubElement(actions, "Exec"),
        Command=str(python),
        Arguments="-m internship_agent.daily",
        WorkingDirectory=str(home),
    )
    return bytes(ElementTree.tostring(task, encoding="utf-16", xml_declaration=True))


def switch_on(home: Path, run_at: str, now: datetime) -> None:
    """Replaces a task of the same name, so there is never a second one."""
    _windows_only()
    python = Path(sys.executable).with_name("pythonw.exe")
    if not python.is_file():
        raise SetupProblem(f"{python} yok / not found")
    user = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "task.xml"
        file.write_bytes(definition(python, home.resolve(), run_at, now.astimezone(), user))
        done = _schtasks("/Create", "/TN", NAME, "/XML", str(file), "/F")
    if done.returncode:
        raise SetupProblem(f"Windows görevi almadı / did not take the task: {_said(done)}")


def switch_off() -> bool:
    """Also ends a run that is under way. False when there was nothing to switch off."""
    if state() == "off":
        return False
    _schtasks("/End", "/TN", NAME)
    done = _schtasks("/Delete", "/TN", NAME, "/F")
    if done.returncode:
        raise SetupProblem(f"Windows görevi silmedi / did not remove the task: {_said(done)}")
    return True


def state() -> State:
    """What Windows itself says, because the student can also change the task there."""
    _windows_only()
    found = _schtasks("/Query", "/TN", NAME, "/XML")
    if found.returncode:
        return "off"
    # In what `definition` writes, nothing is switched off.
    return "paused" if "<Enabled>false</Enabled>" in found.stdout else "on"


def _windows_only() -> None:
    if sys.platform != "win32":
        raise SetupProblem(_WINDOWS_ONLY)


def _schtasks(*arguments: str) -> subprocess.CompletedProcess[str]:
    program = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "schtasks.exe"
    return subprocess.run(
        [str(program), *arguments], capture_output=True, encoding="oem", errors="replace"
    )


def _said(done: subprocess.CompletedProcess[str]) -> str:
    return " ".join((done.stderr or done.stdout).split())
