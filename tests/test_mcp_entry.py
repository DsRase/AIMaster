import os
import subprocess
import sys

import pytest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('language', ['en', 'ru'])
def test_stdio_client_reconnects(tmp_path, language):
    env = dict(os.environ, AIMASTER_DB=str(tmp_path / 'mcp.sqlite3'))
    result = subprocess.run([sys.executable, str(ROOT / 'examples/reference_client.py'), '--local', '--language', language], cwd=ROOT, env=env, check=False, timeout=30, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
