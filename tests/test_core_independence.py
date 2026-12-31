import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_core_package_imports_without_loading_flask():
    code = (
        "import sys; "
        "import datalens.core; "
        "assert 'flask' not in sys.modules, "
        "'Importing datalens.core unexpectedly loaded Flask'; "
        "print('core import is Flask-free')"
    )

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "core import is Flask-free" in result.stdout
