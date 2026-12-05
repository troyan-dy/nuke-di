import hashlib
from pathlib import Path


def fingerprint(package: Path) -> str:
    digest = hashlib.sha256()
    for module in sorted(package.glob("*.py")):
        digest.update(module.name.encode())
        digest.update(module.read_bytes())
    return digest.hexdigest()


version = fingerprint(Path(__file__).parent)
