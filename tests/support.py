import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TempDirMixin:
    def setUp(self) -> None:  # noqa: D401 - unittest hook
        self._tmp = tempfile.mkdtemp(prefix="notary-test-")
        self.tmp = Path(self._tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self._tmp, ignore_errors=True)


def openssl_available() -> bool:
    if shutil.which("openssl") is None:
        return False
    try:
        return subprocess.run(["openssl", "version"], capture_output=True).returncode == 0
    except OSError:
        # A sandbox that refuses to spawn a process cannot run the cross-check; skip it
        # instead of failing discovery for the whole suite.
        return False


__all__ = ["TempDirMixin", "openssl_available", "ROOT", "json", "os"]
