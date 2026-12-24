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
