"""v11: hero stills (owner 2026-11-29). The v8/v10 stills read as roughs because the character is small or turned away,
so a face pass has nothing to work with. Target look = "Hachi at the pier rail" (world gallery ed-hachi-92): the
character fills most of the frame height, face toward the camera. Rule: a hero still's figure is >= 0.9 of the frame
tall (knees or thighs cut off by the frame), set directly instead of from a ruler, on a plate cropped closer so the set
keeps the same scale. Then the usual guides -> Z-Image photo -> pose-checked anime step.
Run from the repo root: .venv/bin/python tools/photo_first/gentle.py tools/photo_first/v11_hero.py guides|run [SHOT ...]"""
import asyncio, json, sys, traceback
from pathlib import Path

from PIL import Image

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v5_guided as v5
import v6_posed_anime as v6
import v1_whole_plate as v1

D = Path("design-data")
v5.OUT = v6.V5 = v6.OUT = OUT = Path(__file__).parent / "out" / "v11"


def crop_plate(src: str, box: tuple) -> Path:
    """A closer camera: crop (x0, y0, x1, y1 as frame fractions, keep the 1216x832 shape) and scale back up."""
    p = D / f"{src}.png"
    out = OUT / "plates" / f"{p.stem}-hero.png"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(p).convert("RGB")
        W, H = im.size
        im.crop((round(box[0] * W), round(box[1] * H), round(box[2] * W), round(box[3] * H))).resize((W, H), Image.LANCZOS).save(out)
    return out


SHOTS = {
    "yuki-hero": dict(
        plate=crop_plate("tenjo-heights/plates/rooftop-city-view", (0.2, 0.3, 0.8, 0.9)), who="yuki-shirasagi", state="work",
        cell="over-shoulder-glance/ws-front-eye", height=1.05, feet=(0.46, 1.12),
        lock="platinum blonde bob with blunt bangs, red eyes, cold flat stare, black mechanical legs with orange glow plates",
        photo="RAW photo, fashion editorial, a pale young woman with a platinum blonde bob and blunt bangs standing with her "
              "back to a rooftop railing, body turned three-quarters, looking straight into the camera with a cold flat stare, "
              "long white coat open in the wind, black armoured mechanical legs, a glowing night skyline behind her, blue rim "
              "light on her hair, her face lit softly, 35mm film, realistic",
        pose="standing in front of railing, three-quarter view, looking at viewer, cold stare, coat blowing in wind, night skyline"),
    "rin-hero": dict(
        plate=crop_plate("rins-room/plates/bed-window", (0.25, 0.2, 0.95, 0.9)), who="rin-kageyama", state="offduty",
        cell="sit-ledge/ws-front-eye", height=0.95, feet=(0.42, 1.2), front=False,
        lock="short black pixie undercut with pink tips, black lips, pale grey eyes, silver ear cuff, pale skin, lean frame",
        photo="RAW photo, a young woman with a short black pixie haircut with pink tips sitting on the edge of her bed at night, "
              "facing the camera, holding a glowing phone low in her left hand, she has just looked up from it into the camera, "
              "tired half-smile, black lipstick, the phone light on her chin, magenta lamp glow on one side of her face, a big "
              "window full of city lights behind her, 35mm film, realistic",
        pose="sitting on bed edge, facing viewer, looking up at viewer, phone in left hand, phone glow, night window, magenta lamp"),
    "saeko-hero": dict(
        plate=crop_plate("mama-satos-izakaya/plates/along-counter", (0.35, 0.25, 1.0, 0.9)), who="saeko-kirigaya", state="work",
        cell="chin-on-hand/ws-front-eye", height=1.0, feet=(0.55, 1.25), clip_y=0.7,
        lock="chrome right hand with an amber ring light on the wrist, long straight black hair with blunt bangs, brown eyes",
        photo="RAW photo, a tall young woman with very long straight black hair and blunt bangs sitting at a wooden izakaya "
              "counter facing the camera across the counter, her chin resting on her chrome mechanical right hand with a small "
              "amber light on the wrist, elbow on the counter, half-closed eyes looking into the camera, a small glass of sake "
              "in front of her, warm paper lantern light on her face and hair, bottles glowing behind her, night, 35mm film, realistic",
        pose="sitting at counter, facing viewer, chin on hand, elbow on counter, half-closed eyes, looking at viewer, sake glass, lantern light"),
}
F = ", 35mm film, realistic"
# round 2 (owner 2026-11-29: "do the same to the others"): the overnight shots re-staged as hero stills, same story,
# face toward the camera, never plain frontal standing
SHOTS.update({
    "yuki-hero2": dict(
        plate=crop_plate("tenjo-heights/plates/rooftop-rail-close", (0.15, 0.25, 0.65, 0.75)), who="yuki-shirasagi", state="work",
        cell="lean-rail/ws-profile-eye", height=1.1, feet=(0.5, 1.15),
        lock=SHOTS["yuki-hero"]["lock"],
        photo="RAW photo, fashion editorial, side view of a pale young woman with a platinum blonde bob and blunt bangs leaning "
              "her forearms on a rooftop railing, her head turned to look over her shoulder straight into the camera, cold flat "
              "stare, long white coat moving in the wind, black armoured mechanical legs with small orange lights, a glowing "
              "night city behind, blue rim light on her face" + F,
        pose="side view, leaning on railing, looking back at viewer, cold stare, white coat blowing in wind, night skyline"),
    "ayame-hero": dict(
        plate=crop_plate("ring-line/plates/ticket-gates", (0.25, 0.25, 0.85, 0.85)), who="ayame-tsuda", state="offduty",
        cell="lean-wall/ws-front-eye", height=1.05, feet=(0.33, 1.15),
        lock="long vivid red hair slicked straight back, violet-purple sharp eyes, tall slender woman",
        photo="RAW photo, a tall woman with long red hair slicked back leaning back against a glowing red vending machine in an "
              "empty subway station at 4am, a drink can in one hand, tired hard stare into the camera, magenta glow from the "
              "machine on one side of her face, cold blue station light on the other" + F,
        pose="leaning back on vending machine, holding can, looking at viewer, tired stare, empty station at night"),
    "daichi-hero": dict(
        plate=crop_plate("danchi-block/plates/corridor", (0.15, 0.2, 0.85, 0.9)), who="daichi-tanabe", state="offduty",
        cell="lean-wall/ws-front-eye", height=1.05, feet=(0.36, 1.15),
        lock="black buzz cut, huge muscular man, single chrome mechanical right arm",
        photo="RAW photo, a huge muscular man with a buzz cut and a chrome mechanical right arm leaning back on the railing of a "
              "dim apartment block corridor, a plastic shopping bag hanging from his left hand, tired calm look into the camera, "
              "flickering fluorescent tube light from above, cold blue night" + F,
        pose="leaning back on railing, shopping bag in hand, looking at viewer, apartment corridor, fluorescent light, night"),
    "ide-hero": dict(
        plate=crop_plate("tenjo-heights/plates/rooftop-rail", (0.15, 0.25, 0.75, 0.85)), who="captain-ide", state="offduty",
        cell="over-shoulder-glance/ws-back-eye", height=1.05, feet=(0.45, 1.15),
        lock="short black hair grey at the temples, broad heavy muscular build",
        photo="RAW photo, a broad middle-aged man in a long dark coat standing at a rooftop railing at night, his back to the "
              "camera, turning his head to look back over his shoulder into the camera, cigarette in his mouth, smoke drifting, "
              "a glowing skyline below, cold blue city light on the side of his face" + F,
        pose="from behind, looking back over shoulder at viewer, cigarette, smoke, rooftop railing, city skyline, night"),
    "jun-hero": dict(
        plate=crop_plate("ikebe-low/plates/alley-doorway", (0.15, 0.2, 0.75, 0.8)), who="jun-arakawa", state="work",
        cell="lean-wall/ws-front-eye", height=1.05, feet=(0.42, 1.15),
        lock="black hair slicked back with spiky tufts, pointed goatee, dark tan skin, gold headset with boom mic",
        photo="RAW photo, a tall man with slicked back black hair and a goatee wearing a gold headset with a boom mic, leaning "
              "back against the frame of a glowing pink doorway in a narrow wet alley, hands in his pockets, sly look into the "
              "camera, rain, magenta neon light on his face" + F,
        pose="leaning on doorframe, hands in pockets, looking at viewer, sly smile, pink neon doorway, rain"),
    "kaede-hero": dict(
        plate=crop_plate("hanabira-cho/plates/yakitori-stand", (0.25, 0.25, 0.85, 0.85)), who="kaede-mori", state="offduty",
        cell="stand/ws-profile-eye", height=1.05, feet=(0.5, 1.15),
        lock="very long bright orange hair in a high ponytail with a yellow-lime streak, green eyes, wide grin",
        photo="RAW photo, a young woman with a long bright orange ponytail at a street yakitori stall in the rain, side view, "
              "biting a grilled skewer, her eyes cut sideways to the camera with a wide grin, steam from the grill, red lantern "
              "and neon light on her face, wet street reflections, night" + F,
        pose="from side, eating skewer, looking at viewer, grin, steam, rain, neon, food stall"),
    "rin-desk-hero": dict(
        plate=crop_plate("rins-room/plates/desk-screens", (0.1, 0.15, 0.8, 0.85)), who="rin-kageyama", state="offduty",
        cell="chair-backward/ws-front-eye", height=1.25, feet=(0.5, 1.55), front=False,
        lock="short black pixie undercut with pink tips, black lips, pale grey eyes, silver ear cuff, pale skin, lean frame",
        photo="RAW photo, a young woman with a short black pixie haircut with pink tips sitting backwards on her desk chair in "
              "front of two glowing computer monitors, arms folded on the chair back, chin on her arms, looking into the camera "
              "with a sly half-smile, black lipstick, cold blue monitor glow from behind, magenta desk lamp on her face, dark "
              "room at night" + F,
        pose="sitting backwards on chair, arms on chair back, looking at viewer, monitors behind, monitor glow, desk lamp"),
    "saeko-home-hero": dict(
        plate=crop_plate("danchi-block/plates/flat-room", (0.25, 0.35, 0.85, 0.95)), who="saeko-kirigaya", state="offduty",
        cell="cross-legged-deck/ws-front-eye", height=0.85, feet=(0.52, 1.05), front=False,
        lock=SHOTS["saeko-hero"]["lock"],
        photo="RAW photo, a young woman with long straight black hair and blunt bangs sitting cross-legged on a futon in a dark "
              "small apartment at night, facing the camera, looking up from her chrome mechanical right hand into the camera, "
              "the small amber light on her wrist lighting her face from below, cold blue light from the sliding door behind her" + F,
        pose="sitting cross-legged on futon, looking up at viewer, amber wrist light on face, dark room, night"),
})
# Round 3 restages (owner 2026-11-30: faces off, details must stay true to the character). Medium shots like rin-desk-hero
# (height ~1.5, cut at the thighs) so the face is big; face toward the camera; the outfit written from the design's own
# wardrobe; no small hand props.
SHOTS.update({
    "ide-hero3": dict(
        plate=SHOTS["ide-hero"]["plate"], who="captain-ide", state="offduty",
        cell="arms-crossed/ws-front-eye", height=2.3, feet=(0.45, 2.45),
        lock="short black hair grey at the temples, rectangular glasses, mustache and goatee, broad heavy build",
        photo="RAW photo, a broad middle-aged man with short black hair grey at the temples, rectangular glasses, a mustache "
              "and a goatee, wearing a dark navy zip jacket over a grey sweater, arms crossed, leaning back against a rooftop "
              "railing at night, stern tired look into the camera, glowing city skyline behind him, cold blue city light on "
              "one side of his face" + F,
        pose="arms crossed, leaning on railing, looking at viewer, stern, rooftop, city skyline, night"),
    "ayame-hero3": dict(
        plate=SHOTS["ayame-hero"]["plate"], who="ayame-tsuda", state="offduty",
        cell="arms-crossed/ws-front-eye", height=2.3, feet=(0.36, 2.45),
        lock=SHOTS["ayame-hero"]["lock"],
        photo="RAW photo, a tall woman with long red hair slicked straight back and sharp violet eyes, wearing a black satin "
              "collared shirt with a yellow leopard print collar and gold rings, arms crossed, leaning back against a glowing "
              "red vending machine in an empty subway station at 4am, confident hard stare into the camera, magenta glow from "
              "the machine on one side of her face, cold blue station light on the other" + F,
        pose="arms crossed, leaning on vending machine, looking at viewer, confident, empty station at night"),
    "jun-hero3": dict(
        plate=SHOTS["jun-hero"]["plate"], who="jun-arakawa", state="work",
        cell="lean-wall/ws-front-eye", height=2.3, feet=(0.4, 2.45),
        lock=SHOTS["jun-hero"]["lock"],
        photo="RAW photo, a tall man with slicked back spiky black hair, a goatee and dark tan skin wearing a gold headset with "
              "a boom mic, a black techwear coat with gold trim over a black shirt with an open collar and a loose black "
              "necktie, a gold chain collar, leaning his shoulder against the frame of a glowing pink doorway in a narrow wet "
              "alley, head turned to the camera with a sly grin, rain, magenta neon light on his face" + F,
        pose="leaning on doorframe, looking at viewer, sly grin, pink neon doorway, rain"),
    # saeko-hero's photos gave her two chrome arms or a sleeveless dress; spell out the one chrome hand and her jacket.
    "saeko-hero3": dict(
        plate=SHOTS["saeko-hero"]["plate"], who="saeko-kirigaya", state="work",
        cell="chin-on-hand/ws-front-eye", height=1.0, feet=(0.55, 1.25), clip_y=0.7,
        lock=SHOTS["saeko-hero"]["lock"],
        photo="RAW photo, a tall young woman with very long straight black hair and blunt bangs sitting at a wooden izakaya "
              "counter facing the camera, wearing a cropped navy jacket with thin red trim over a black high-collar bodysuit "
              "zipped up, her chin resting on her single chrome mechanical right hand with a small amber light on the wrist, "
              "her left arm is a normal human arm in a navy sleeve with a black glove, resting flat on the counter, "
              "half-closed eyes looking into the camera, warm paper lantern light on her face, bottles glowing behind her" + F,
        pose="sitting at counter, facing viewer, chin on hand, elbow on counter, half-closed eyes, looking at viewer, lantern light"),
})
# Round 4 (2026-11-30): a strong coloured key light washed out the design colours. Ide went all blue and lost his
# warm skin and heavy jaw; magenta turned Rin's pink tips into pink hair. The face now gets neutral-warm light, and
# the colour stays behind the character.
SHOTS.update({
    "ide-hero4": {**SHOTS["ide-hero3"],
        "photo": "RAW photo, a broad heavy-set middle-aged man with a wide square jaw, short black hair grey at the temples, "
                 "rectangular glasses, a mustache, a goatee and dark stubble, warm tan skin, wearing a dark navy zip jacket over "
                 "a grey sweater, arms crossed, leaning back against a rooftop railing at night, stern tired look into the "
                 "camera, warm yellow light from a rooftop lamp on his face, blue city skyline glowing behind him" + F},
    "rin-hero4": {**SHOTS["rin-hero"],
        "photo": "RAW photo, a lean pale woman in her twenties with a very short black pixie undercut, one side shaved, only "
                 "the tips of her black bangs dyed pink, pale grey eyes, black lipstick, a silver ear cuff, sitting on the "
                 "edge of her bed at night facing the camera, holding a glowing phone low in her left hand, she has just "
                 "looked up from it into the camera, tired half-smile, soft warm white lamp light on her face, a big window "
                 "full of blue city lights behind her, 35mm film, realistic",
        "pose": "sitting on bed edge, facing viewer, looking up at viewer, phone in left hand, warm lamp light, night window"},
    # the rooftop plate is solid blue and tints the photo itself (ide-hero4); off duty at the izakaya has warm lanterns
    "ide-hero5": {**SHOTS["saeko-hero3"], "who": "captain-ide", "state": "offduty",
        "lock": SHOTS["ide-hero3"]["lock"] + ", stubble",
        "photo": "RAW photo, a broad heavy-set middle-aged man with a wide square jaw, short black hair with grey only at the "
                 "temples, rectangular glasses, a mustache, a short goatee and dark stubble, warm tan skin, wearing a dark navy "
                 "zip jacket over a grey sweater, sitting at a wooden izakaya counter at night, chin resting on his fist, "
                 "elbow on the counter, tired stern look into the camera, warm paper lantern light on his face, bottles "
                 "glowing behind him" + F,
        "pose": "sitting at counter, facing viewer, chin on hand, elbow on counter, tired, stern, looking at viewer, lantern light"},
})
# cast refresh step 4 (2026-12-04): the kept stills that show an old design, redone as the same scene with the current
# design. Rin first: ed-rin-kageyama-91 (at her desk) and -92 (by the window), in her signature night look.
RIN = ("a lean pale woman in her twenties with a very short black pixie undercut, one side shaved, only the tips of her "
       "short swept black fringe dyed pink, pale grey eyes, black lipstick, a silver ear cuff, wearing an oversized "
       "white hoodie, black fingerless gloves and black cargo pants")
SHOTS.update({
    "rin-desk-hero2": {**SHOTS["rin-desk-hero"], "state": "signature",
        "photo": f"RAW photo, {RIN}, sitting backwards on her desk chair in front of two glowing computer monitors, arms "
                 "folded on the chair back, chin on her arms, looking into the camera with a sly half-smile, soft warm "
                 "white desk lamp light on her face, cold blue monitor glow only behind her, dark room at night" + F,
        "pose": "sitting backwards on chair, arms on chair back, looking at viewer, monitors behind, warm lamp light"},
    "rin-window-hero": {**SHOTS["rin-hero"], "state": "signature", "cell": "seated-legs-crossed/ws-front-eye",
        "photo": f"RAW photo, {RIN}, sitting back with her legs crossed by a big window at night, a small black cyberdeck "
                 "open on her lap, her left hand resting on its keys, she has just looked up from it into the camera, "
                 "tired sharp look, soft warm white lamp light on her face, a big window full of blue city lights behind "
                 "her" + F,
        "pose": "sitting, crossed legs, facing viewer, looking at viewer, laptop on lap, warm lamp light, night window"},
})
# Night off (owner 2026-12-13: "generate more"): first hero stills with the LoRAs retrained on 10 December. Everyday moments,
# warm or neutral light on the face, neon only behind, hands simple. Asuka, Tomo, Ryo and Goro have no kept still yet.
SHOTS.update({
    "nagi-train": dict(
        plate=crop_plate("ring-line/plates/carriage-interior", (0.0, 0.25, 0.7, 0.95)), who="nagi-sumida", state="offduty",
        cell="sit-bench/ws-front-eye", height=1.3, feet=(0.27, 1.36), front=False,
        lock="black hair in a low bun, loose strands, red lips, pale grey half-closed eyes, pale skin, slender",
        photo="RAW photo, a slender pale woman in her thirties with black hair in a low bun, red lipstick and tired half-closed "
              "grey eyes, wearing a plain grey wool sweater over a white lace collar and dark trousers, sitting alone on the "
              "bench seat of an empty last train at night, hands folded in her lap, shoulders relaxed, a small calm smile, "
              "looking into the camera, soft neutral white ceiling light on her face, blue and purple neon passing in the "
              "windows behind her" + F,
        pose="sitting on train seat, hands in lap, looking at viewer, calm, small smile, empty train interior, night, window"),
    "asuka-corridor": dict(
        plate=crop_plate("danchi-block/plates/corridor", (0.15, 0.15, 0.85, 0.85)), who="asuka-mibu", state="offduty",
        cell="lean-wall/ws-front-eye", height=1.7, feet=(0.4, 1.85),
        lock="dark brown skin, black cornrows, long braided ponytail, orange eyes, both forearms chrome mechanical",
        photo="RAW photo, a tall athletic dark-skinned woman with black cornrows and a long braided ponytail, amber eyes, both "
              "forearms are silver chrome mechanical prosthetics, wearing a dark grey sleeveless hoodie with the hood down, "
              "leaning back against a concrete pillar in an apartment block corridor after a night shift, chrome arms loosely "
              "crossed, level tired look into the camera, warm white lamp light on her face, long dim blue corridor with tube "
              "lights behind her" + F,
        pose="leaning against wall, crossed arms, looking at viewer, tired, hood down, apartment corridor, fluorescent light, night"),
    "tomo-platform": dict(
        plate=crop_plate("ring-line/plates/platform-edge", (0.15, 0.2, 0.85, 0.9)), who="tomo-kashiwagi", state="signature",
        cell="hands-in-pockets/ws-front-eye", height=1.6, feet=(0.4, 1.75),
        lock="short grey hair, long side-swept fringe over one eye, shaved side, green eyes, lean, androgynous",
        photo="RAW photo, a lean androgynous adult with short silver-grey hair, a long side-swept fringe and a shaved side, green "
              "eyes, wearing a long open black coat with a high collar over a black turtleneck, standing on an empty subway "
              "platform at 1am waiting for the last train, hands in the coat pockets, head turned to the camera with a wary "
              "sideways look, soft neutral white light on the face, vending machines and shop lights glowing pink and cyan far "
              "behind" + F,
        pose="standing, hands in pockets, head turned, looking at viewer, wary, open coat, subway platform, vending machine, night"),
    "ryo-street": dict(
        plate=crop_plate("hanabira-cho/plates/street-vanishing", (0.15, 0.2, 0.85, 0.9)), who="ryo-hanazawa", state="signature",
        cell="walk/ws-front-eye", height=1.6, feet=(0.46, 1.7),
        lock="light brown and blonde mullet slicked back, brown eyes, slim man, gold tooth, gold chain",
        photo="RAW photo, a slim man in his late twenties with a slicked back light brown and blonde mullet, brown eyes and a gold "
              "chain, wearing an open white track jacket with a high collar and sleeves pushed up over a black tank top, walking "
              "toward the camera down a wet neon street after closing time, easy grin with one gold tooth, arms loose, soft warm "
              "white light from a shop front on his face, pink and cyan signs glowing in the mist behind him" + F,
        pose="walking towards viewer, looking at viewer, grin, open white jacket, wet street, neon signs, mist, night"),
    "goro-bar": dict(
        plate=crop_plate("mama-satos-izakaya/plates/along-counter", (0.35, 0.25, 1.0, 0.9)), who="goro-bessho", state="offduty",
        cell="chin-on-hand/ws-front-eye", height=1.45, feet=(0.52, 1.58), clip_y=0.74,
        lock="grey buzz cut, grey stubble, yellow welding goggles on forehead, single dark gunmetal mechanical right arm, huge broad man",
        photo="RAW photo, a huge broad man in his fifties with a grey buzz cut, grey stubble, a heavy brow and yellow-rimmed "
              "welding goggles pushed up on his forehead, wearing a dark grey zip hoodie with the right sleeve pushed up, his right "
              "forearm is a gunmetal mechanical prosthetic, his left arm is a normal human arm, sitting behind a wooden izakaya "
              "counter at the end of the day, chin resting on his fist, tired but content look into the camera, warm paper "
              "lantern light on his face, bottles glowing behind him" + F,
        pose="sitting at counter, facing viewer, chin on hand, elbow on counter, tired, looking at viewer, lantern light, night"),
    "akira-lantern": dict(
        plate=crop_plate("ikebe-low/plates/alley-corner", (0.25, 0.3, 0.95, 1.0)), who="akira-sendo", state="offduty",
        cell="crouch-street/ws-front-eye", height=1.05, feet=(0.68, 1.15), front=False,
        lock="long silver-grey hair in a low ponytail, long loose fringe, violet eyes, tall slender man, calm",
        photo="RAW photo, a tall slender man in his thirties with long silver-grey hair in a low ponytail, loose strands over his "
              "face and violet eyes, wearing a black jacket with thin yellow trim over a black turtleneck, loose black pants and "
              "black boots, crouching beside a glowing paper lantern in a narrow wet alley to wait out the rain, forearms "
              "resting on his knees, calm look into the camera, warm orange lantern light on one side of his face, dark blue "
              "rain and a small green sign behind him" + F,
        pose="squatting, forearms on knees, looking at viewer, calm, lantern beside him, warm light, rain, alley, night"),
})
v5.SHOTS.update(SHOTS)
v6.SHOTS = v5.SHOTS


def guides(name):
    dp = v5.plate_camera.depth_path(SHOTS[name]["plate"])
    if not dp.exists():  # saved once so v5.guides and the leg clip use the same depth
        v5.plate_camera.depth_map(SHOTS[name]["plate"]).save(dp)
    v5.guides(name)
    cy = SHOTS[name].get("clip_y")
    if cy:  # hidden behind the counter: the depth cut-out misses the counter's dark front, so drop the legs by hand
        import numpy as np
        d = OUT / name
        plate = np.asarray(Image.open(dp).convert("L").resize((1216, 832)))
        for f, fill in (("board.pose.png", 0), ("depth-guide.png", None)):
            a = np.array(Image.open(d / f))
            y = round(cy * a.shape[0])
            a[y:] = fill if fill is not None else plate[y:]
            Image.fromarray(a).save(d / f)


def run(name):
    guides(name)
    asyncio.run(v5.photos(name, [11, 22, 33]))
    scores = {seed: v6.check(name, OUT / name / f"photo-{seed}.png") for seed in (11, 22, 33)}
    for k, bad in scores.items():
        print(name, "photo", k, "PASS" if not bad else "FAIL: " + "; ".join(bad), flush=True)
    best = min(scores, key=lambda k: len(scores[k]))
    asyncio.run(v6.main(name, best, [5, 6, 7, 8]))
    return {"photo_checks": scores, "photo": best}


if __name__ == "__main__":
    cmd, names = sys.argv[1], sys.argv[2:] or list(SHOTS)
    if cmd == "guides":
        for n in names:
            guides(n)
        sys.exit()
    log = OUT / "batch.json"
    done = json.loads(log.read_text()) if log.exists() else {}
    try:
        for n in names:
            if n in done and "error" not in done[n]:
                continue
            try:
                done[n] = run(n)
            except Exception as e:
                traceback.print_exc()
                done[n] = {"error": repr(e)[:400]}
            log.write_text(json.dumps(done, indent=1))
    finally:
        v1.comfy_free()
