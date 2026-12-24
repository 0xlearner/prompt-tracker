"""Run SQL files through the Databricks CLI: python3 -m prompt_tracker.sql FILE [key=value ...]"""
import re
import string
import subprocess
import sys
from pathlib import Path


def statements(text):
    text = re.sub(r"(?m)^\s*--.*$", "", text)  # a leading "--" would reach the CLI as a flag
    return [s.strip() for s in re.split(r";[ \t]*(?:\n|$)", text) if s.strip()]


def main():
    text = Path(sys.argv[1]).read_text()
    if len(sys.argv) > 2:
        text = string.Template(text).substitute(dict(a.split("=", 1) for a in sys.argv[2:]))
    for s in statements(text):
        r = subprocess.run(["databricks", "experimental", "aitools", "tools", "query", s, "--profile", "prompt-tracker"],
                           capture_output=True, text=True)
        print((r.stdout + r.stderr).strip()[-1500:])
        if r.returncode:
            sys.exit(r.returncode)


if __name__ == "__main__":
    main()
