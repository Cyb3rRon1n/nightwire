# Research: group scenes and MiniMax-H3 (2026-12-02)

Owner asked for more research while the LoRA retrain runs, and for a view on MiniMax-H3. One researcher pass each.
[V] means seen in a source; [I] means inference. Nothing here is built; group-scene tests need the owner's yes.

## Group scenes: 2-4 cast members in one image, heights to scale
- **Why it bleeds:** most regional-prompt nodes mask only the prompt, while every loaded LoRA still acts on the whole
  image, so hair colour and outfits swap between characters [V] (https://civitai.com/models/2691585,
  https://comfy.icu/node/RegionalCharacterLora).
- **Layout guides on v-pred:** NoobAI ControlNets exist (depth, normal, canny, tile, OpenPose), with `eps-`/`v-`
  filename prefixes; the OpenPose one is reported to work poorly on v-pred [V]
  (https://civarchive.com/models/962537/noobai-xl-controlnet-openpose). Laxhar lists depth/normal/canny as released [V]
  (https://huggingface.co/Laxhar/noobai-XL-Vpred-0.6/blob/main/README.md).
- **Heights:** no source covers it. Draw silhouettes or a depth layout on a shared floor line at a fixed cm-to-pixel
  ratio (158 vs 185 cm is about 0.85), then measure the result (house rule: measure, never guess) [I].
- **Edit models:** Qwen-Image-Edit-2511 Q4 GGUF is about 13 GB (offload on 12 GB) and handles 2-3 references, often
  dropping one [V] (https://huggingface.co/unsloth/Qwen-Image-Edit-2511-GGUF, https://arxiv.org/pdf/2602.14186).
  Neither Qwen nor Flux Kontext controls relative height [I].
- **Ranked tests for the 4070:**
  1. Compose, then inpaint: one pass with no character LoRA and a height-scaled depth/silhouette layout, then one masked
     inpaint per character with only its own LoRA. Bleeding is impossible by construction [I].
  2. One-pass LoRA gating per region (Nougan "Regional Character LoRA" gates the LoRA inside the forward pass, but is
     documented for Flux 2; SDXL unconfirmed, no licence stated) [V/I].
  3. Qwen-Image-Edit-2511 as an identity/outfit repair on the composed image, 2 references at a time [I].

## MiniMax-H3 (https://huggingface.co/MiniMaxAI/MiniMax-H3)
- **What it is:** a 33B omni-modal *video* generator (text/image/video/audio in; 4-15 s video with stereo audio, up to
  2K out). Not an LLM [V] (model card; https://minimax.io/blog/minimax-h3).
- **Licence:** "MiniMax H3 Community License"; per one report the territory excludes the US, EU, UK and South Korea
  (application form needed there) and products over $20M revenue need a separate deal [V, single source]
  (https://rits.shanghai.nyu.edu/ai/minimax-ships-h3-weights-with-the-us-and-eu-excluded/).
- **Hardware:** 42.5 GB at the smallest variants; SGLang on 4 GPUs recommended; ComfyUI claims 12 GB with offload, no
  timings [V]. With 32 GB RAM, too slow for batch loops [I].
- **Verdict:** skip. Not a narrator; Wan 2.2 stays the local video plan. Revisit if a lighter build ships or a 24 GB
  card arrives and the licence clears. A paid API exists (prices unpublished).
