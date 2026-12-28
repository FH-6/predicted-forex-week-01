"""Export the submitted receipt unchanged, without network access."""

import os
from pathlib import Path
from shutil import copyfile


def main():
    root = Path(os.getenv("MAKEFUN_BOT_DIR", Path(__file__).resolve().parent))
    destination = Path(os.getenv("MAKEFUN_OUTPUT_DIR", "/output"))
    destination.mkdir(parents=True, exist_ok=True)
    receipt = root / "PREDICTED.json"
    copyfile(receipt, destination / receipt.name)


if __name__ == "__main__":
    main()
