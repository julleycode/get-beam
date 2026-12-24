"""CI runs `pytest tests/integration/ -m integration`: unmarked files never run."""

import re
from pathlib import Path

INTEGRATION = Path(__file__).resolve().parents[1] / "integration"


def test_every_integration_file_has_the_module_marker():
    files = sorted(INTEGRATION.rglob("test_*.py"))
    assert files
    unmarked = [
        str(path.relative_to(INTEGRATION))
        for path in files
        if not re.search(
            r"^pytestmark\s*=.*\bpytest\.mark\.integration\b", path.read_text(), re.M
        )
    ]
    assert not unmarked, (
        f"CI skips these files in tests/integration: {', '.join(unmarked)}. "
        "Add `pytestmark = pytest.mark.integration` below the imports."
    )
