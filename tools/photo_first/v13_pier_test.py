"""v13 with pier-matching style words (test): v13pier.py SHOT SEED [EYES=1 swaps Hachi's blank eyes for pupils] -> out/v13-pier/"""
import asyncio, os, sys; from pathlib import Path
sys.path.insert(0,"."); sys.path.insert(0,"tools/photo_first")
import v13_library as v
from narrator import design_sheets as ds
PIER_STYLE="anime screenshot, anime coloring, soft cel shading, (thin lineart:1.2), soft edges, (low contrast:1.2), dim lighting, muted colors, hazy atmosphere, dark teal ambient light, film grain, night"
PIER_NEG="(thick outlines:1.3), bold lineart, (high contrast:1.3), bloom, chromatic aberration, glossy, shiny skin, bright highlights, overexposed"
EYES=[("(blank eyes:1.25)","(blue eyes:1.2), detailed eyes, pupils"),("pale blue eyes with an empty, unblinking look","pale blue eyes with a calm, distant look")]
v.STYLE=PIER_STYLE
op=v.prompts
def prompts(d,s,what):
    p,n=op(d,s,what)
    for a,b in EYES if os.environ.get("EYES")=="1" else []: p=p.replace(a,b)
    p=ds._join(os.environ.get("POS_EXTRA",""),p)  # identity words up front: at INIT 0.6 negatives barely move the picture (Akira, 2026-12-21)
    return p.replace("thick outlines, ",""), ds._join(n,PIER_NEG,"glowing eyes, blank eyes" if os.environ.get("EYES")=="1" else "",os.environ.get("NEG_EXTRA",""))
v.prompts=prompts
opp=ds.portrait_prompt
def pp(d,s):
    p,n=opp(d,s)
    for a,b in EYES if os.environ.get("EYES")=="1" else []: p=p.replace(a,b)
    return p.replace("thick outlines, ","").replace("thick outlines",""), ds._join(n,PIER_NEG)
ds.portrait_prompt=pp
REF=os.environ.get("REF")  # pier: the pier picture's figure as the late style reference instead of the turnaround
if REF=="pier":
    import io
    from PIL import Image
    from imgutils.detect import detect_person
    im=Image.open("design-data/lab-archive/2026-11-06/world-page/ed-hachi-92-full.jpg").convert("RGB")
    a,b,c,d=map(int,sorted(detect_person(im),key=lambda z:-z[2])[0][0]); w=c-a; h=d-b
    crop=im.crop((max(0,a-w//6),max(0,b-h//20),min(im.width,c+w//6),min(im.height,d+h//20))); buf=io.BytesIO(); crop.save(buf,"PNG")
    v.ds.front_figure=lambda *_a, **_k: crop
if os.environ.get("CHAR_W"): v.W=float(os.environ["CHAR_W"])
v.OUT=Path("tools/photo_first/out/v13-pier")/("-".join(x for x in ("eyes" if os.environ.get("EYES")=="1" else "style", f"ref{REF}" if REF else "", f"c{os.environ.get('CHAR_W','')}" if os.environ.get("CHAR_W") else "") if x))
asyncio.run(v.main(sys.argv[1],[int(sys.argv[2])]))
# pier grade: move the light halfway to the pier picture's (L channel only; matching colour turned her hair green)
import numpy as np
from PIL import Image
from skimage import color, exposure
_pier = color.rgb2lab(np.asarray(Image.open("design-data/lab-archive/2026-11-06/world-page/ed-hachi-92-full.jpg").convert("RGB")) / 255)
for f in (v.OUT / sys.argv[1]).glob(f"{sys.argv[2]}-w*.png"):
    if "-g" in f.stem: continue
    lab = color.rgb2lab(np.asarray(Image.open(f).convert("RGB")) / 255)
    lab[..., 0] = 0.5 * exposure.match_histograms(lab[..., 0], _pier[..., 0]) + 0.5 * lab[..., 0]
    Image.fromarray((np.clip(color.lab2rgb(lab), 0, 1) * 255).astype("uint8")).save(f.with_name(f.stem + "-g50.png"))
