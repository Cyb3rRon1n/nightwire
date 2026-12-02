# Research: colour bleed between tags (2026-12-02)

**Why this pass:** three sheets kept failing the same way. Hachi's light-blue hair turned her magenta tie cyan. A
(green scrub top:1.3) weight turned Old Hara's hair and skin green. Black hair, lips and turtleneck pulled Rin's white
hoodie dark. One researcher pass; [V] means seen in a source, [I] means inference.

## Findings, cheapest first
1. **Prompt and weights.** Keep the colour on one compound tag ("magenta necktie"). Keep weights modest, because a
   strong colour weight in a close-up spreads to the face [I]. A guide warns that NoobAI 1.1 bands colour above CFG 8
   [V], so a lower CFG may help [I].
   - Our result: (magenta necktie:1.4) fixed Hachi's head angles (all five panels magenta, outfit check clean).
   - Our result: (green scrub top:1.3) bled into Old Hara's skin, so it's now 1.2 with green hair and skin in the
     negative.
2. **Inpaint the item afterwards** (mask it; prompt only the item; denoise 0.5-0.7).
   - The fluffscaler NoobAI guide's author uses inpainting for bleed and avoids regional prompting as "too finnicky"
     [V] (https://rentry.org/fluffscaler-noob, https://rentry.org/fluffscaler-duos).
   - This is what `tools/fix_area.py` already does, so it's the fallback before more re-rolls (owner rule: fix only
     the area).
3. **Mask-based attention couple** for a region in one pass.
   - asagi4/comfyui-prompt-control (GPL-3.0, SDXL) has attention couple and Cutoff syntax built in [V]
     (https://github.com/asagi4/comfyui-prompt-control).
   - It needs a mask per framing [I].
4. **ComfyUI_Cutoff** (BlenderNeko): built for exactly this ("blue" bound to hair, not shoes) [V]. It's stale (last
   update about May 2024) and unproven on v-pred [V/I]. Try it only after options 1-3.
5. **Not worth it here.**
   - SynGen, Attend-and-Excite and Structured Diffusion Guidance: SynGen binds well (94.8 vs 59.1 for SD), but the code
     is SD 1.4 only and there's no ComfyUI SDXL port [V] (https://arxiv.org/html/2306.08877v3).
   - Our own notes say IP-Adapter Plus failed on v-pred.

## What we do now
- **First try:** a modest weight on the item's compound colour tag.
- **If it still bleeds:** `fix_area` on that item rather than re-rolling the sheet.
- **Only if one item fails across many sheets:** try comfyui-prompt-control's couple. Ask the owner first, because it
  adds a custom node.
