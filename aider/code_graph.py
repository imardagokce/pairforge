"""Read-only access to a graphify knowledge graph built for a project.

This module only queries an existing graph. It never builds or extracts one.
"""

import os
import shutil
import subprocess
import sysconfig
from pathlib import Path

GRAPHIFY = "graphify"
TIMEOUT_SECONDS = 60


def graph_path(root):
    return Path(root) / "graphify-out" / "graph.json"


def executable():
    """graphify from pairforge's own environment (the graph extra), else from PATH."""
    path = os.pathsep.join([sysconfig.get_path("scripts"), os.environ.get("PATH", "")])
    return shutil.which(GRAPHIFY, path=path)


def is_available(root):
    return executable() is not None and graph_path(root).is_file()


def _run(root, args):
    if not is_available(root):
        return None

    exe = executable()
    try:
        proc = subprocess.run(
            [exe, *args],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    if proc.returncode != 0:
        return None

    output = (proc.stdout or "").strip()
    return output or None


def query(root, question, budget=1500):
    if question.startswith("-"):
        return None
    return _run(root, ["query", question, "--budget", str(budget)])


def explain(root, name):
    if name.startswith("-"):
        return None
    return _run(root, ["explain", name])
