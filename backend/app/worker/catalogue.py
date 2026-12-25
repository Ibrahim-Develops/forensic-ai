"""The pretrained models this system is allowed to use.

SRS 2.5 and 4.5 permit only pretrained models whose licence allows this use, so the
administrator chooses from this list instead of typing any model name. Each entry is
pinned to an exact revision: the same seed then keeps giving the same sketch even if
the model's authors upload a new version.
"""

from dataclasses import dataclass
from pathlib import Path

import huggingface_hub


@dataclass(frozen=True)
class ModelInfo:
    repo: str
    revision: str
    label: str
    licence: str
    note: str
    files: tuple[str, ...]
    download_mb: int


_PIPELINE_FILES = (
    "model_index.json",
    "scheduler/*",
    "tokenizer/*",
    "text_encoder/config.json",
    "text_encoder/model.fp16.safetensors",
    "unet/config.json",
    "unet/diffusion_pytorch_model.fp16.safetensors",
    "vae/config.json",
    "vae/diffusion_pytorch_model.fp16.safetensors",
)

# The first one is used until an administrator chooses another
IMAGE_MODELS: dict[str, ModelInfo] = {
    m.repo: m
    for m in (
        ModelInfo(
            repo="Lykon/dreamshaper-8",
            revision="a7e52b98680b1ba8ff7bce97c7f9f2e2e5337917",
            label="DreamShaper 8",
            licence="CreativeML Open RAIL-M",
            note="Recommended. A version of Stable Diffusion 1.5 that draws clearer faces and stronger shading.",
            files=_PIPELINE_FILES,
            download_mb=2135,
        ),
        ModelInfo(
            repo="stable-diffusion-v1-5/stable-diffusion-v1-5",
            revision="451f4fe16113bff5a5d2269ed5ad43b0592e9a14",
            label="Stable Diffusion 1.5",
            licence="CreativeML Open RAIL-M",
            note="The original model cited in the SRS.",
            files=_PIPELINE_FILES,
            download_mb=2135,
        ),
    )
}

# FR-GEN-03: keeps every face centred and looking straight ahead
CONTROLNET = ModelInfo(
    repo="lllyasviel/control_v11p_sd15_scribble",
    revision="3564ec7b87dd706d5fc760d21c9e90bb160d1e9f",
    label="ControlNet 1.1 Scribble",
    licence="OpenRAIL",
    note="Front-face guidance.",
    files=("config.json", "diffusion_pytorch_model.fp16.safetensors"),
    download_mb=723,
)


def local_path(model: ModelInfo, models_dir: Path) -> Path | None:
    """Folder of an already downloaded model, or None. Never goes online."""
    try:
        path = Path(huggingface_hub.snapshot_download(
            model.repo, revision=model.revision, cache_dir=models_dir,
            allow_patterns=list(model.files), local_files_only=True))
    except (huggingface_hub.errors.LocalEntryNotFoundError, FileNotFoundError):
        return None
    # A download that was interrupted leaves a folder without all of its weights
    needed = [f for f in model.files if f.endswith((".safetensors", ".json"))]
    return path if all((path / f).exists() for f in needed) else None


def download(model: ModelInfo, models_dir: Path) -> Path:
    return Path(huggingface_hub.snapshot_download(
        model.repo, revision=model.revision, cache_dir=models_dir,
        allow_patterns=list(model.files)))
