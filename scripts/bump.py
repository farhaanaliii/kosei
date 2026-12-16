import re
import subprocess
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        print("usage: python scripts/bump.py <version>  (example: python scripts/bump.py 0.2.0)")
        return 1

    version = sys.argv[1]
    constants = Path(__file__).parent.parent / "src" / "kosei" / "constants.py"
    text = constants.read_text(encoding="utf-8")
    text, count = re.subn(r'__version__ = "[^"]+"', f'__version__ = "{version}"', text, count=1)
    if count != 1:
        print("[x] __version__ not found in src/kosei/constants.py")
        return 1
    constants.write_text(text, encoding="utf-8")

    subprocess.run(["uv", "lock"], cwd=Path(__file__).parent.parent, check=False)

    print(f"[*] version set to {version}")
    print(f"[*] next: commit, then git tag v{version} and push both")
    return 0


if __name__ == "__main__":
    sys.exit(main())
