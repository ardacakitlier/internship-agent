"""Installs InternOS into this folder, also after an update: python install.py

It needs Python 3.12 or newer. The web pages also need Node.js. Nothing outside this folder changes.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROGRAMS = HERE / ".venv" / ("Scripts" if os.name == "nt" else "bin")
PACKAGES = json.loads((HERE / "frontend" / "package.json").read_text(encoding="utf-8"))
NODE = PACKAGES["engines"]["node"].lstrip(">=")


STILL_OPEN = """
InternOS hâlâ açık, bu yüzden kurulum başlamadı ve hiçbir şey değişmedi.
  1. Paneli ve 'internship-agent start' penceresini kapat (Ctrl+C).
  2. Yarım dakika bekle, çünkü günlük arama da çalışıyor olabilir.
  3. Bunu yeniden çalıştır.

InternOS is still open, so nothing was installed and nothing has changed.
  1. Close the dashboard and the window of 'internship-agent start' (Ctrl+C).
  2. Wait half a minute, because the daily search may be running too.
  3. Run this again.

Açık dosya / File in use: """


def file_in_use():
    """A program of the installation that is running now, or None. Windows does not let go of its
    files: pip would take the old version away and then fail to put the new one in its place.
    """
    if os.name != "nt":
        return None
    own = Path(sys.executable).resolve()  # This can be the Python of the installation itself.
    for file in sorted((HERE / ".venv").rglob("*")):
        if file.suffix.lower() not in {".exe", ".pyd", ".dll"} or file.resolve() == own:
            continue
        try:
            # Writes nothing. A file that is marked as read-only refuses too, and is not in use.
            with file.open("r+b"):
                pass
        except PermissionError:
            if os.access(file, os.W_OK):
                return file
    return None


def run(*command):
    print("\n> " + " ".join(str(part) for part in command), flush=True)
    subprocess.run([str(part) for part in command], cwd=HERE, check=True)


def install_program():
    if not (HERE / ".venv").exists():
        run(sys.executable, "-m", "venv", ".venv")
    pip = (PROGRAMS / "python", "-m", "pip", "--disable-pip-version-check")
    run(*pip, "install", "--constraint", "constraints.txt", "--editable", ".")


def numbers(version):
    return [int(number) for number in re.findall("[0-9]+", version)]


def find_npm():
    """None when it is missing, or too old for the packages."""
    npm = shutil.which("npm")  # On Windows this is npm.cmd, which has to be named in full.
    node = shutil.which("node")
    if npm is None or node is None:
        return None
    found = subprocess.run([node, "--version"], capture_output=True, text=True, check=False)
    return npm if numbers(found.stdout) >= numbers(NODE) else None


def build_pages():
    npm = find_npm()
    if npm is None:
        print(f"\nThe web pages were not built. They need Node.js {NODE} or newer:")
        print("https://nodejs.org. Everything else works. Run this again when you have it.")
        return False
    run(npm, "--prefix", "frontend", "ci")
    run(npm, "--prefix", "frontend", "run", "build")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--demo", action="store_true", help="open the demo when it is ready")
    args = parser.parse_args()
    if sys.version_info < (3, 12):  # noqa: UP036, this file also starts with an older one
        sys.exit(f"InternOS needs Python 3.12 or newer. This is {sys.version.split()[0]}.")
    if in_use := file_in_use():
        sys.exit(f"{STILL_OPEN}{in_use.relative_to(HERE)}")
    try:
        install_program()
        has_pages = build_pages()
    except subprocess.CalledProcessError as error:
        sys.exit("\nThis step failed: " + " ".join(error.cmd))
    program = PROGRAMS / "internship-agent"
    name = program.relative_to(HERE)
    print("\nReady. Next, in this folder:")
    print(f"  {name} dashboard --demo    look around, with made-up data")
    print(f"  {name} setup               set up your own")
    if args.demo and has_pages:
        with suppress(KeyboardInterrupt):
            run(program, "dashboard", "--demo")


if __name__ == "__main__":
    main()
