"""private-web-origin-check.sh fails on a missing or different API origin baked into the web bundle."""

from pathlib import Path
import subprocess
import tempfile

SCRIPT = Path(__file__).resolve().parents[1] / "private-web-origin-check.sh"
WANT = "http://localhost:8000"


def check(bundle: str) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "chunk.js").write_text(bundle)
        return subprocess.run(["sh", str(SCRIPT), tmp, WANT], capture_output=True).returncode


def main():
    assert check('fetch("http://localhost:8000/x")') == 0
    assert check('fetch("http://127.0.0.1:8000/x")') == 1
    assert check('a("http://localhost:8000");b("http://127.0.0.1:8000")') == 1
    assert check("no origin here") == 1
    print("test_web_origin_check: PASS")


if __name__ == "__main__":
    main()
