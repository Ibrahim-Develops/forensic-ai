"""Download the pretrained image models once. They are used offline afterwards.

    python scripts/download_models.py            download everything (about 5 GB)
    python scripts/download_models.py --check    only list what is present
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from app.config import Settings  # noqa: E402
from app.worker.catalogue import CONTROLNET, IMAGE_MODELS, download, local_path  # noqa: E402


def main() -> int:
    models_dir = Settings().models_dir
    models_dir.mkdir(parents=True, exist_ok=True)
    print(f"Models folder: {models_dir}")
    failed = False
    for model in [*IMAGE_MODELS.values(), CONTROLNET]:
        if local_path(model, models_dir):
            print(f"  ready     {model.label}")
        elif "--check" in sys.argv:
            print(f"  missing   {model.label} ({model.download_mb} MB)")
            failed = True
        else:
            print(f"  download  {model.label} ({model.download_mb} MB) from huggingface.co/{model.repo}")
            download(model, models_dir)
            print(f"  ready     {model.label}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
