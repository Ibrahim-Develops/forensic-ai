"""Draws sketches with a pretrained Stable Diffusion model on the graphics card (M4, M5).

One sampler covers all three methods of the SRS:

* generation: the prompt and a seed, drawn from pure noise (FR-GEN-02);
* one changed feature: the same seed with the new prompt, while everything outside the
  area of that feature is taken from the parent sketch (FR-REF-01);
* region edit: the same, with the area marked by the user (FR-REF-02, inpainting).

The last two blend the parent sketch into every step, so the new part grows into its
surroundings. finish.py then puts the parent's own pixels back outside the area.
"""

import gc
import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from diffusers import (
    AutoencoderKL, ControlNetModel, DPMSolverMultistepScheduler, UNet2DConditionModel,
)
from PIL import Image
from torch import nn
from transformers import CLIPTextModel, CLIPTokenizer

from .catalogue import CONTROLNET, IMAGE_MODELS, local_path

log = logging.getLogger("forensic.engine")

GB = 1024**3
# FR-GEN-03: how strictly the outline is followed, and for which part of the steps.
# The last steps are free, so that hair, skin and shading look natural.
GUIDE_STRENGTH, GUIDE_UNTIL = 0.8, 0.7
EMPHASIS = 1.25
CHUNK = 75  # words the text encoder reads at once, without its start and end mark


class EngineError(Exception):
    """Something the user or administrator can act on. The text is shown to them."""


@dataclass(frozen=True)
class Drawing:
    prompt: str
    negative: str
    seed: int
    size: int
    steps: int
    guidance: float
    emphasis: tuple[str, ...] = ()  # phrases of the prompt that must show clearly
    outline: Image.Image | None = None  # front-face guide, white lines on black
    parent: Image.Image | None = None  # the sketch being refined
    mask: Image.Image | None = None  # white = may change, black = stays


class Engine:
    def __init__(self, models_dir: Path):
        self.models_dir = models_dir
        self.model: str | None = None
        self.controlnet: ControlNetModel | None = None
        self.cuda = torch.cuda.is_available()
        self.device = torch.device("cuda" if self.cuda else "cpu")
        self.device_name = "Processor only (very slow)"
        self.memory = math.inf
        if self.cuda:
            free, self.memory = torch.cuda.mem_get_info()
            # Without this limit Windows moves the overflow to normal memory, which is many times slower
            torch.cuda.set_per_process_memory_fraction(min(0.97, free / self.memory))
            self.device_name = f"{torch.cuda.get_device_name()}, {round(self.memory / GB)} GB"

    # -- loading ---------------------------------------------------------------
    @property
    def is_loaded(self) -> bool:
        return self.model is not None

    def has(self, model: str, front_face_guide: bool) -> bool:
        return self.model == model and (self.controlnet is not None or not front_face_guide)

    def unload(self) -> None:
        self.model = self.controlnet = None
        self.tokenizer = self.text_encoder = self.unet = self.vae = None
        self._free_memory()

    def load(self, model: str, front_face_guide: bool) -> None:
        """Read the model from disk, unless it is the one that is already loaded."""
        if self.model != model:
            self.unload()
            log.info("Loading %s", model)
            folder = self._folder(IMAGE_MODELS.get(model))
            self.tokenizer = CLIPTokenizer.from_pretrained(folder / "tokenizer")
            # The text encoder runs once per drawing, which the processor does fast enough
            self.text_encoder = CLIPTextModel.from_pretrained(
                folder / "text_encoder", variant="fp16", dtype=torch.float32).eval()
            self.scheduler_config = DPMSolverMultistepScheduler.load_config(folder / "scheduler")
            self.unet = self._read(UNet2DConditionModel, folder / "unet")
            self.vae = full_precision(self._read(AutoencoderKL, folder / "vae"))
            self.half_precision = self.cuda and self._half_precision_works()
            if not self.half_precision:
                full_precision(self.unet)
            self.model = model
            log.info("Ready on %s, %s arithmetic", self.device_name, "16-bit" if self.half_precision else "32-bit")
        if front_face_guide and self.controlnet is None:
            controlnet = self._read(ControlNetModel, self._folder(CONTROLNET))
            self.controlnet = controlnet if self.half_precision else full_precision(controlnet)

    def _folder(self, info) -> Path:
        folder = info and local_path(info, self.models_dir)
        if not folder:
            name = info.label if info else "This image model"
            raise EngineError(f"{name} is not installed on the server. Ask your administrator to download it "
                              "(scripts/download_models.py).")
        return folder

    def _read(self, kind, folder: Path) -> nn.Module:
        dtype = torch.float16 if self.cuda else torch.float32
        return kind.from_pretrained(folder, variant="fp16", torch_dtype=dtype).eval().requires_grad_(False)

    @torch.no_grad()
    def _half_precision_works(self) -> bool:
        """Some cards (GTX 16 series, Quadro T1000) return broken numbers in 16-bit arithmetic."""
        self._use(self.unet)
        sample = torch.randn(1, 4, 32, 32, generator=torch.Generator().manual_seed(0)).to(self.device, torch.float16)
        words = torch.zeros(1, CHUNK + 2, self.unet.config.cross_attention_dim, device=self.device, dtype=torch.float16)
        return bool(self.unet(sample, 500, encoder_hidden_states=words).sample.isfinite().all())

    # -- memory ----------------------------------------------------------------
    def _free_memory(self) -> None:
        gc.collect()
        if self.cuda:
            torch.cuda.empty_cache()

    def _use(self, *wanted: nn.Module) -> None:
        """Put the parts that are needed next on the graphics card, and the others off it if it is small."""
        if not self.cuda:
            return
        if self.memory < 7 * GB:
            for part in (self.unet, self.vae, self.controlnet):
                if part is not None and all(part is not w for w in wanted):
                    part.to("cpu")
            torch.cuda.empty_cache()
        for part in wanted:
            part.to(self.device)

    # -- drawing ---------------------------------------------------------------
    @torch.no_grad()
    def draw(self, d: Drawing, on_step: Callable[[int, int], None] = lambda step, steps: None) -> Image.Image:
        """One sketch. The same drawing request always gives the same picture on the same machine."""
        try:
            return self._draw(d, on_step)
        except torch.cuda.OutOfMemoryError as error:
            self.unload()
            raise EngineError(
                "The graphics card ran out of memory. Close other programs that use it and try again, "
                "or ask your administrator to choose 512 x 512 pictures.") from error

    def _draw(self, d: Drawing, on_step: Callable[[int, int], None]) -> Image.Image:
        words = self._read_prompt(d)
        noise = torch.randn(1, 4, d.size // 8, d.size // 8, generator=torch.Generator().manual_seed(d.seed)).to(self.device)
        parent = changes = None
        if d.parent and d.mask:
            parent = self._encode_picture(d.parent, d.size)
            # Marks the small squares of the model's own grid that touch the area
            grid = np.asarray(d.mask.convert("L").resize((d.size // 8, d.size // 8), Image.Resampling.BOX))
            changes = torch.from_numpy((grid > 6).astype(np.float32)).to(self.device)

        return self._decode_picture(self._denoise(d, words, noise, parent, changes, on_step), d.size)

    def _denoise(self, d: Drawing, words: torch.Tensor, noise: torch.Tensor, parent: torch.Tensor | None,
                 changes: torch.Tensor | None, on_step: Callable[[int, int], None]) -> torch.Tensor:
        scheduler = DPMSolverMultistepScheduler.from_config(
            self.scheduler_config, algorithm_type="dpmsolver++", use_karras_sigmas=True)
        scheduler.set_timesteps(d.steps, device=self.device)

        def parent_at(step: int) -> torch.Tensor:
            """The parent sketch with the amount of noise that belongs to this step."""
            sigma = float(scheduler.sigmas[step])
            return (parent + sigma * noise) / math.sqrt(1 + sigma**2)

        x = noise * scheduler.init_noise_sigma
        guide = None
        if d.outline and self.controlnet is not None:
            guide = torch.from_numpy(np.array(d.outline.convert("RGB"), dtype=np.float32) / 255)
            guide = guide.permute(2, 0, 1)[None].to(self.device)
        dtype = torch.float16 if self.half_precision else torch.float32
        words, guide = words.to(self.device, dtype), guide if guide is None else guide.to(dtype)

        for step, t in enumerate(scheduler.timesteps):
            on_step(step, d.steps)
            guided = guide is not None and step < GUIDE_UNTIL * d.steps
            self._use(self.unet, *([self.controlnet] if guided else []))
            plain, prompted = self._predict(x.to(dtype), t, words, guide if guided else None, d.size)
            x = scheduler.step(plain + d.guidance * (prompted - plain), t, x).prev_sample
            if changes is not None:
                x = changes * x + (1 - changes) * parent_at(step + 1)
        return x

    def _predict(self, x: torch.Tensor, t: torch.Tensor, words: torch.Tensor, guide: torch.Tensor | None,
                 size: int) -> tuple[torch.Tensor, torch.Tensor]:
        """What the model sees as noise, without and with the prompt."""
        def run(x: torch.Tensor, words: torch.Tensor) -> torch.Tensor:
            extra = {}
            if guide is not None:
                down, middle = self.controlnet(
                    x, t, encoder_hidden_states=words, controlnet_cond=guide.expand(len(x), -1, -1, -1),
                    conditioning_scale=GUIDE_STRENGTH, return_dict=False)
                extra = {"down_block_additional_residuals": down, "mid_block_additional_residual": middle}
            return self.unet(x, t, encoder_hidden_states=words, **extra).sample.float()

        if size > 512 and self.memory < 7 * GB:  # one after the other needs half the memory
            return run(x, words[:1]), run(x, words[1:])
        return run(x.expand(2, -1, -1, -1), words).chunk(2)

    # -- text --------------------------------------------------------------------
    def _read_prompt(self, d: Drawing) -> torch.Tensor:
        """[negative, prompt]. Longer texts than the model's limit are read in parts, so nothing is cut off."""
        parts = [self._tokens(d.negative, ()), self._tokens(d.prompt, d.emphasis)]
        chunks = max(math.ceil(len(p) / CHUNK) for p in parts)
        return torch.cat([self._encode_tokens(p, chunks) for p in parts])

    def _tokens(self, text: str, emphasis: tuple[str, ...]) -> list[tuple[int, float]]:
        pieces = re.split("(" + "|".join(map(re.escape, emphasis)) + ")", text) if emphasis else [text]
        return [(token, EMPHASIS if piece in emphasis else 1.0) for piece in pieces if piece.strip()
                for token in self.tokenizer(piece, add_special_tokens=False, verbose=False).input_ids]

    def _encode_tokens(self, tokens: list[tuple[int, float]], chunks: int) -> torch.Tensor:
        start, end = self.tokenizer.bos_token_id, self.tokenizer.eos_token_id
        out = []
        for i in range(chunks):
            part = tokens[i * CHUNK:(i + 1) * CHUNK]
            fill = CHUNK + 1 - len(part)
            ids = torch.tensor([[start, *(t for t, _ in part), *[end] * fill]])
            weights = torch.tensor([1.0, *(w for _, w in part), *[1.0] * fill])[None, :, None]
            plain = self.text_encoder(ids).last_hidden_state
            strong = plain * weights
            out.append(strong * (plain.mean() / strong.mean()))  # same overall level as without emphasis
        return torch.cat(out, dim=1)

    # -- pictures ------------------------------------------------------------------
    def _encode_picture(self, picture: Image.Image, size: int) -> torch.Tensor:
        pixels = np.array(picture.convert("RGB").resize((size, size)), dtype=np.float32) / 127.5 - 1
        device = self._vae_device(size)
        x = torch.from_numpy(pixels).permute(2, 0, 1)[None].to(device)
        return (self.vae.encode(x).latent_dist.mode() * self.vae.config.scaling_factor).to(self.device)

    def _decode_picture(self, x: torch.Tensor, size: int) -> Image.Image:
        device = self._vae_device(size)
        picture = self.vae.decode(x.to(device) / self.vae.config.scaling_factor).sample[0]
        pixels = ((picture / 2 + 0.5).clamp(0, 1) * 255).round().byte().permute(1, 2, 0).cpu().numpy()
        return Image.fromarray(pixels).convert("L")  # graphite only: no colour, as the SRS asks

    def _vae_device(self, size: int) -> torch.device:
        """The picture decoder needs about 2.6 GB for 512 x 512 and more than twice that for 768 x 768."""
        if self.cuda and 2.8 * GB * (size / 512) ** 2 < self.memory - 0.7 * GB:
            self._use(self.vae)
            return self.device
        self.vae.to("cpu")
        return torch.device("cpu")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _conv(layer: nn.Conv2d, x: torch.Tensor) -> torch.Tensor:
    bias = None if layer.bias is None else layer.bias.float()
    return F.conv2d(x.float(), layer.weight.float(), bias, layer.stride, layer.padding, layer.dilation, layer.groups)


def _linear(layer: nn.Linear, x: torch.Tensor) -> torch.Tensor:
    return F.linear(x.float(), layer.weight.float(), None if layer.bias is None else layer.bias.float())


def full_precision(model: nn.Module) -> nn.Module:
    """Calculate in 32 bits but keep the weights in 16, which halves the memory they need."""
    for layer in model.modules():
        if isinstance(layer, nn.Conv2d):
            layer.forward = partial(_conv, layer)
        elif isinstance(layer, nn.Linear):
            layer.forward = partial(_linear, layer)
        elif not list(layer.children()):
            layer.float()
    return model
