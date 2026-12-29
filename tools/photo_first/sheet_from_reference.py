"""Sheet figures from the character's main reference (design main_reference): pier-style words, the reference figure as the late guide and its face steering the face pass, the old character model kept light (CHAR_W).
2x upscale, lifted blacks) on plain grey, aiming at the pier look. Step 3 of docs/character-pipeline.md.
sheet_from_reference.py who:outfit:view seed ... -> turn-1216/<who>/<outfit>/v13sheet/"""
import asyncio, io, sys; from pathlib import Path; sys.path.insert(0,"."); sys.path.insert(0,"tools/photo_first")
from PIL import Image
from finish import add_lora
from narrator import design_sheets as ds; from narrator.designs import load_designs
C=Path("~/.cache/nightwire-heads-2026-12-05/turn-1216").expanduser(); D=load_designs(); DD=Path("design-data")
VIEW={"front":"standing, full body, front view, facing viewer, looking at viewer, arms at sides, straight-on",
      "back":"standing, full body, (from behind:1.3), (back view:1.3), (facing away:1.3), back of head, head facing forward, arms at sides",
      "side":"standing, full body, from side, profile, arms at sides",
      "tqf":"standing, full body, three-quarter view, body turned slightly to the side, looking at viewer, arms at sides",
      "tqb":"standing, full body, (from behind:1.3), three-quarter view from behind, (facing away:1.3), back of head, head facing forward, face not visible, arms at sides"}
BACK_NEG="(looking back:1.4), (looking over shoulder:1.4), looking at viewer, face, eyes, nose"
EXTRA={"jun-arakawa":"one thick gold chain over the shirt","old-hara":"(thin old man:1.2), (slightly hunched:1.2), narrow shoulders, frail, fine knit, smooth cardigan","hachi:offduty":"(knee-length cardigan:1.4), long open cardigan, (cream cardigan:1.3), off-white knit, (cardigan hem at mid-thigh:1.3), long coat-like cardigan"}
EXTRA_NEG={"jun-arakawa":"(long necklace:1.3), (multiple necklaces:1.3), layered necklaces, chain on chest, pendant","hachi:offduty":"(green sweater:1.3), (teal sweater:1.3), aqua sweater, green clothes, (pullover:1.3), sweater, hip-length, short cardigan, cropped cardigan, buttoned cardigan, (skirt:1.3), dress, latex, leather, shiny clothes, glossy clothes, black jacket, necktie","old-hara":"chunky knit, bulky, broad shoulders, muscular"}
import os
V=os.environ.get("V","p")
CW=float(os.environ.get("CHAR_W","0.3"))
FW=float(os.environ.get("FACE_W","0.7"))
FD=os.environ.get("FACE_D")
BACK_EARLY=os.environ.get("BACK_EARLY")=="1"  # face repaint strength override (default design_sheets._FACE_DENOISE)  # pier face reference strength in the face pass  # the old character model carries the old design (joints); keep it light
LOOK="anime screenshot, anime coloring, cel shading, thin lineart, soft shading, gentle gradient shadows, muted colors, detailed clothes"
STUDIO="plain light grey background, simple background, empty background, soft key light on face, soft studio light, gentle shadows"
NEG_EXTRA="thick outlines, flat color, vector art, chibi, scenery, room, floor, neon lights, dark background, black background, multiple views, character sheet"
if V=="p":  # pier: the pier picture is the main reference
    STUDIO="(dark teal background:1.2), simple background, dim lighting, soft light on face, soft shadows, muted colors, night"
    LOOK="anime screenshot, anime coloring, soft cel shading, (thin lineart:1.2), soft edges, (low contrast:1.1), muted colors, pupils, glossy hair"
    NEG_EXTRA="thick outlines, bold lineart, high contrast, bloom, flat color, chibi, scenery, room, multiple views, character sheet, (white background:1.3), blank eyes, glowing eyes"
if V=="b":
    STUDIO="(mid grey background:1.3), simple background, soft key light from the side, soft shadows on face and clothes, gentle rim light, calm"
    LOOK=LOOK+", detailed eyes, pupils, glossy hair, subtle gradients"
    NEG_EXTRA=NEG_EXTRA+", (white background:1.4), blank eyes, glowing eyes, empty eyes, hard shadows, high contrast"
if V=="c":
    STUDIO="(dark grey background:1.3), simple background, dim lighting, soft key light on face, soft shadows, muted colors, gentle rim light"
    LOOK=LOOK+", detailed eyes, pupils, glossy hair, subtle gradients"
    NEG_EXTRA=NEG_EXTRA+", (white background:1.4), blank eyes, glowing eyes, empty eyes, high contrast"
INIT=os.environ.get("INIT","")  # folder of <view>.png edit-model views to start from (img2img)
INIT_D=float(os.environ.get("INIT_D","0.6"))
HOUSE=os.environ.get("HOUSE","")  # "file@weight": the house-style LoRA chained after the character's
def house(wf):
    if not HOUSE: return wf
    f,w=HOUSE.split("@")
    for n in wf.values():
        for k,v in n["inputs"].items():
            if v==["80",0]: n["inputs"][k]=["81",0]
            elif v==["80",1]: n["inputs"][k]=["81",1]
    wf["81"]={"class_type":"LoraLoader","inputs":{"model":["80",0],"clip":["80",1],"lora_name":f,"strength_model":float(w),"strength_clip":float(w)}}
    return wf
def prompts(d,s,view):
    pos=ds._join("nw_house" if HOUSE else "",f"nw_{d.slug.split('-')[0]}",VIEW[view],STUDIO,ds.CHARACTER_QUALITY,LOOK,"mature, adult, solo",ds.subject_for(d),ds._identity(d,s),EXTRA.get(d.slug,""),EXTRA.get(f"{d.slug}:{s}",""),ds._outfit(d,s))
    neg=ds._join(ds._styled_negative(d,ds._PORTRAIT_GUARD,scene=True),ds._covered_negative(d,s),NEG_EXTRA)
    neg=ds._join(neg,EXTRA_NEG.get(d.slug,""),EXTRA_NEG.get(f"{d.slug}:{s}",""),BACK_NEG if view in ("back","tqb") else "")
    # 2026-12-21: the casting-shot references are thigh-up, and the reference guide copies that framing on some seeds
    pos=ds._join(pos,"(full body:1.3), (shoes:1.1), feet on the floor, head to toe")
    neg=ds._join(neg,"(cowboy shot:1.3), (upper body:1.2), cropped legs, feet out of frame, close-up")
    return pos,neg
async def main():
    from narrator.comfyui_backend import ComfyUIBackend
    from tools.scene_images import face_box, paste_face, square_on_blur
    be=ComfyUIBackend(base_url="http://192.168.10.41:8188",profile="noobai",timeout=1800.0)
    who,s,view=sys.argv[1].split(":"); seeds=[int(x) for x in sys.argv[2:]]; d=D[who]; lora=f"nw_{who}.safetensors"; O=C/who/s/"v13sheet"; O.mkdir(parents=True,exist_ok=True)
    pos,neg=prompts(d,s,view)
    tb=(DD/who/"wardrobe"/s/"turnaround.png").read_bytes()
    if view in ("back","tqb"):  # the back pose as the late guide: a front guide turned the head to the camera
        from PIL import ImageOps
        t=ImageOps.mirror(Image.open(io.BytesIO(tb)).convert("RGB")); bb=io.BytesIO(); t.save(bb,"PNG"); tb=bb.getvalue()
    if V=="p" and not d.main_reference: raise SystemExit(f"{who}: no main_reference in the design yet (owner picks one first)")
    if V=="p" and view not in ("back","tqb"):
        from imgutils.detect import detect_person
        im=Image.open(d.main_reference).convert("RGB")
        a,b_,c,d_=map(int,sorted(detect_person(im),key=lambda z:-z[2])[0][0]); w=c-a; h=d_-b_
        fig=im.crop((max(0,a-w//6),max(0,b_-h//20),min(im.width,c+w//6),min(im.height,d_+h//20)))
    else: fig=ds.front_figure(tb)
    ref=await be.upload_image(f"s13-ref-{who}-{s}-{view}-{V}.png",square_on_blur(fig))
    if V=="p":
        from imgutils.detect import detect_heads
        pim=Image.open(d.main_reference).convert("RGB")
        x0,y0,x1,y1=map(int,sorted(detect_heads(pim),key=lambda z:-z[2])[0][0]); m=int((x1-x0)*.35)
        fb=io.BytesIO(); pim.crop((x0-m,y0-m,x1+m,y1+m)).resize((1024,1024),Image.LANCZOS).save(fb,"PNG")
        pier_face=await be.upload_image("s13-pier-face.png",fb.getvalue())
    INIT_P=Path(INIT)/f"{view}.png" if INIT else None
    if INIT:
        ib=io.BytesIO(); Image.open(INIT_P).convert("RGB").resize((896,1344),Image.LANCZOS).save(ib,"PNG")
        init=await be.upload_image(f"s13-init-{who}-{s}-{view}.png",ib.getvalue())
    for seed in seeds:
        f=O/((f"{view}-{V}{CW}f{FW}{('d'+FD) if FD else ''}-{seed}" if V!="a" else f"{view}-{seed}")+(f"-h{HOUSE.split('@')[1]}" if HOUSE else "")+("-be" if BACK_EARLY and view in ("back","tqb") else "")+(f"-i{INIT_D}" if INIT else "")+".png")
        if f.exists(): continue
        wf=house(add_lora(ds.natural_scene_workflow(pos,neg,seed,ref,None),lora,CW))
        if BACK_EARLY and view in ("back","tqb") and "63" in wf:  # the old sheet's back figure guides the silhouette from the start
            wf["63"]["inputs"].update(weight=float(os.environ.get("BACK_W","0.85")),start_at=0.0,end_at=float(os.environ.get("BACK_END","0.6")))
        if "5" in wf: wf["5"]["inputs"].update(width=896,height=1344)
        if INIT:  # 2026-12-21: start from the edit-model view (shape and clothes from the picture), redraw it in the house recipe
            del wf["5"]
            wf["70"]={"class_type":"LoadImage","inputs":{"image":init}}
            wf["71"]={"class_type":"VAEEncodeTiled","inputs":{"pixels":["70",0],"vae":["4",2],**ds._TILED}}
            wf["3"]["inputs"].update(latent_image=["71",0],denoise=INIT_D)
        png=await be.run_workflow(wf)
        b=face_box(png) if view not in ("back","tqb") else None
        if b:
            buf=io.BytesIO(); Image.open(io.BytesIO(png)).convert("RGB").crop(b).resize((1024,1024),Image.LANCZOS).save(buf,"PNG")
            fp,fn=ds.portrait_prompt(d,s); crop=await be.upload_image(f"s13-face-{who}.png",buf.getvalue())
            fwf=house(add_lora(ds.face_workflow(ds._join(f"nw_{who.split('-')[0]}",fp,STUDIO),fn,seed,crop),lora,CW))
            if V=="p":  # the pier face steers the repaint (words alone swing the eyes between shut and staring)
                fwf["72"]={"class_type":"IPAdapterModelLoader","inputs":{"ipadapter_file":"noobIPAMARK1_mark1.safetensors"}}
                fwf["73"]={"class_type":"CLIPVisionLoader","inputs":{"clip_name":"clip-vision_vit-g.safetensors"}}
                fwf["74"]={"class_type":"LoadImage","inputs":{"image":pier_face}}
                fwf["75"]={"class_type":"IPAdapterAdvanced","inputs":{"model":fwf["3"]["inputs"]["model"],"ipadapter":["72",0],"image":["74",0],"clip_vision":["73",0],"weight":FW,"weight_type":"linear","combine_embeds":"concat","start_at":0.0,"end_at":0.8,"embeds_scaling":"V only"}}
                fwf["3"]["inputs"]["model"]=["75",0]
                if FD: fwf["3"]["inputs"]["denoise"]=float(FD)
            png=paste_face(png,await be.run_workflow(fwf),b)
        up=await be.run_workflow(ds.upscale_workflow(await be.upload_image(f"s13-up-{who}.png",png)))
        f.write_bytes(up); print(who,s,view,seed,Image.open(f).size,"face" if b else "no face",flush=True)
asyncio.run(main())
