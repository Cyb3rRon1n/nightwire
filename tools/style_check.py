"""Same artist? A style score between pictures, from CSD (Somepalli et al. 2024, "Measuring Style Similarity in Diffusion
Models", weights tomg-group-umd/CSD-ViT-L, CC BY 4.0; code idea MIT, github.com/learn2phoenix/CSD). Owner 2026-12-19:
everything must look drawn by one artist, target = "Hachi at the pier". CPU only, plain torch, no extra packages.

    .venv/bin/python -m tools.style_check REF.png IMG.png [IMG.png ...]   cosine style similarity of each IMG to REF

Weights: the downloaded checkpoint's model_state_dict saved as a plain state dict (NIGHTWIRE_CSD, default
~/models/csd/csd_vit_l_state.pt). Higher = closer style; compare scores against each other, not against a fixed bar."""
import os
import sys
from pathlib import Path

import torch
from torch import nn

WEIGHTS = Path(os.environ.get("NIGHTWIRE_CSD", "~/models/csd/csd_vit_l_state.pt")).expanduser()
MEAN, STD = (0.48145466, 0.4578275, 0.40821073), (0.26862954, 0.26130258, 0.27577711)  # CLIP's


class _Block(nn.Module):
    def __init__(self, w: int, heads: int):
        super().__init__()
        self.ln_1, self.ln_2 = nn.LayerNorm(w), nn.LayerNorm(w)
        self.attn = nn.MultiheadAttention(w, heads)
        self.mlp = nn.Sequential()
        self.mlp.add_module("c_fc", nn.Linear(w, 4 * w))
        self.mlp.add_module("gelu", _QuickGELU())
        self.mlp.add_module("c_proj", nn.Linear(4 * w, w))

    def forward(self, x):
        y = self.ln_1(x)
        x = x + self.attn(y, y, y, need_weights=False)[0]
        return x + self.mlp(self.ln_2(x))


class _QuickGELU(nn.Module):
    def forward(self, x):
        return x * torch.sigmoid(1.702 * x)


class CSD(nn.Module):
    """OpenAI CLIP ViT-L/14 image tower; CSD's style head replaces CLIP's projection."""

    def __init__(self, w: int = 1024, layers: int = 24, heads: int = 16, patch: int = 14, size: int = 224):
        super().__init__()
        self.conv1 = nn.Conv2d(3, w, patch, patch, bias=False)
        self.class_embedding = nn.Parameter(torch.zeros(w))
        self.positional_embedding = nn.Parameter(torch.zeros((size // patch) ** 2 + 1, w))
        self.ln_pre, self.ln_post = nn.LayerNorm(w), nn.LayerNorm(w)
        self.transformer = nn.Module()
        self.transformer.resblocks = nn.Sequential(*[_Block(w, heads) for _ in range(layers)])
        self.last_layer_style = nn.Parameter(torch.zeros(w, 768))

    def forward(self, x):
        x = self.conv1(x).flatten(2).transpose(1, 2)
        x = torch.cat([self.class_embedding.expand(x.shape[0], 1, -1), x], 1) + self.positional_embedding
        x = self.transformer.resblocks(self.ln_pre(x).transpose(0, 1)).transpose(0, 1)
        return nn.functional.normalize(self.ln_post(x[:, 0]) @ self.last_layer_style, dim=-1)


def load(path: Path = WEIGHTS) -> CSD:
    sd = torch.load(path, map_location="cpu", weights_only=True)
    sd = {k.removeprefix("module.").removeprefix("backbone."): v for k, v in sd.items()}
    sd = {k: v for k, v in sd.items() if k not in ("proj", "last_layer_content")}
    m = CSD()
    m.load_state_dict(sd)
    return m.eval()


def tensor(img) -> torch.Tensor:
    """CSD's eval transform: bicubic resize of the short side to 224, centre crop, CLIP normalisation."""
    from PIL import Image
    im = img if isinstance(img, Image.Image) else Image.open(img)
    im = im.convert("RGB")
    s = 224 / min(im.size)
    im = im.resize((max(224, round(im.width * s)), max(224, round(im.height * s))), Image.BICUBIC)
    l, t = (im.width - 224) // 2, (im.height - 224) // 2
    x = torch.tensor(list(im.crop((l, t, l + 224, t + 224)).getdata()), dtype=torch.float32).view(224, 224, 3) / 255
    return ((x - torch.tensor(MEAN)) / torch.tensor(STD)).permute(2, 0, 1)


@torch.no_grad()
def embed(m: CSD, imgs) -> torch.Tensor:
    return m(torch.stack([tensor(i) for i in imgs]))


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    m = load()
    e = embed(m, argv)
    for p, s in zip(argv[1:], (e[1:] @ e[0]).tolist()):
        print(f"{s:.3f}  {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
