import hashlib
import shutil
import urllib.request
from pathlib import Path

from .constants import TOOLCHAIN, TOOLCHAIN_VERSION, DEPENDENCIES, BUFFER_SIZE, DALVIK_VM

RELEASE_URL = f"https://github.com/farhaanaliii/kosei-toolchain/releases/download/{TOOLCHAIN_VERSION}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(BUFFER_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, destination: Path, label: str) -> bool:
    # No newline at the end, the caller appends " verified" to this
    # line once the checksum passes.
    print(f"\r{label} [{'------------'}] 0%", end="", flush=True)
    try:
        # Timeout is a stall limit per read, not a total download
        # limit, so slow but progressing downloads still finish.
        with urllib.request.urlopen(url, timeout=30) as resp, destination.open("wb") as out:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            while True:
                chunk = resp.read(BUFFER_SIZE)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    percent = int(downloaded * 100 / total)
                    filled = percent * 12 // 100
                    bar = "#" * filled + "-" * (12 - filled)
                    print(f"\r{label} [{bar}] {percent}%", end="", flush=True)
        return True
    except Exception as e:
        print(f"\n[-] download failed: {e}")
        if destination.exists():
            destination.unlink()
        return False


def fetch_checksums() -> dict:
    try:
        with urllib.request.urlopen(f"{RELEASE_URL}/checksums.sha256", timeout=30) as resp:
            content = resp.read().decode("utf-8")
        checksums = {}
        for line in content.splitlines():
            parts = line.strip().split(maxsplit=1)
            if len(parts) == 2:
                checksums[Path(parts[1].strip()).name] = parts[0]
        return checksums
    except Exception as e:
        print(f"[-] failed to fetch checksums: {e}")
    return {}


def setup_toolchain(force: bool = False) -> bool:
    missing = list(DEPENDENCIES) if force else [name for name in DEPENDENCIES if not (TOOLCHAIN / name).exists()]
    if not missing:
        print(f"[*] toolchain already installed in {TOOLCHAIN}")
        return True

    checksums = fetch_checksums()
    if not checksums:
        return False

    TOOLCHAIN.mkdir(parents=True, exist_ok=True)
    print(f"[*] downloading toolchain ({len(missing)} files)")

    for index, filename in enumerate(missing, 1):
        expected_hash = checksums.get(filename)
        if not expected_hash:
            print(f"[-] checksum for {filename} unavailable")
            return False

        # Download beside the target and replace only after the checksum
        # passes, so a bad download never destroys a working file.
        target_path = TOOLCHAIN / filename
        temp_target = TOOLCHAIN / f".{filename}.tmp"

        if not download_file(f"{RELEASE_URL}/{filename}", temp_target, f"[{index}/{len(missing)}] {filename}"):
            return False

        if sha256(temp_target) != expected_hash:
            print(f"\n[-] checksum mismatch for {filename}")
            if temp_target.exists():
                temp_target.unlink()
            return False

        temp_target.replace(target_path)
        print(" verified")

    print(f"[*] toolchain ready: {len(missing)} files downloaded in {TOOLCHAIN}")
    return True


def ensure_dependencies() -> bool:
    missing = [name for name in DEPENDENCIES if not (TOOLCHAIN / name).exists()]
    if missing:
        print(f"[*] missing toolchain in {TOOLCHAIN}: {', '.join(missing)}")
        print("[*] run 'kosei setup' to install the toolchain")
        return False

    missing_tools = [name for name in ("aapt2", "zipalign") if not shutil.which(name)]
    if not Path(DALVIK_VM).exists():
        missing_tools.append("dalvikvm")
    if missing_tools:
        print(f"[*] missing tools: {', '.join(missing_tools)}")
        print("[*] install them or check your PATH, then try again")
        return False
    return True
