"""v8: an overnight batch of new cinematic stills on the v7 measured recipe (owner 2026-11-29: "more unique cinematic
stills like those in the library"). Each shot tells one small story, uses a non-frontal camera and sizes the figure
from a measured thing in the plate (ruler). Per shot: guides -> 3 photos -> the photo with fewest pose problems ->
4 anime repaints, each pose-checked. A failed shot is logged and the batch moves on.
Run from the repo root: .venv/bin/python tools/photo_first/gentle.py tools/photo_first/v8_overnight.py [SHOT ...]"""
import asyncio, json, sys, traceback
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
import v5_guided as v5
import v6_posed_anime as v6
import v1_whole_plate as v1

D = Path("design-data")
v5.OUT = v6.V5 = v6.OUT = OUT = Path(__file__).parent / "out" / "v8"
P = lambda s: D / f"{s}.png"  # noqa: E731
# ruler: two points (fractions of the frame) on a thing of known size at the figure's distance, and its length in m
SHOTS = {
    "ayame-vending": dict(
        plate=P("ring-line/plates/ticket-gates"), who="ayame-tsuda", state="offduty", cell="lean-wall/ws-front-eye",
        ruler=((0.428, 0.455), (0.428, 0.755), 1.83), feet=(0.552, 0.775),  # red vending machine, 1.83 m tall
        lock="long vivid red hair slicked straight back, violet-purple sharp eyes, tall slender woman",
        photo="RAW photo, a tall woman with long red hair slicked back, leaning her shoulder on a glowing red vending machine "
              "in an empty subway station at 4am, holding a drink can, tired hard stare toward the camera, three-quarter view, "
              "cold blue station light, magenta glow from the machine on her face, 35mm film, realistic",
        pose="leaning on vending machine, holding can, three-quarter view, tired stare, empty station at night"),
    "ide-rooftop": dict(
        plate=P("tenjo-heights/plates/rooftop-rail"), who="captain-ide", state="offduty", cell="rail-overlook/ws-back-eye",
        ruler=((0.50, 0.60), (0.50, 0.785), 1.10), feet=(0.42, 0.81),  # rooftop railing, 1.1 m
        lock="short black hair grey at the temples, broad heavy muscular build",
        photo="RAW photo, a broad middle-aged man in a long dark coat standing alone at a rooftop railing, seen from behind, "
              "both hands on the rail, looking out over a glowing night skyline, cigarette smoke drifting, cold blue city light "
              "rimming his shoulders, 35mm film, realistic",
        pose="standing at railing, from behind, hands on rail, looking at city skyline, cigarette smoke, night"),
    "kaede-yakitori": dict(
        plate=P("hanabira-cho/plates/yakitori-stand"), who="kaede-mori", state="offduty", cell="stand/ws-profile-eye",
        ruler=((0.49, 0.51), (0.49, 0.69), 0.95), feet=(0.548, 0.735),  # stall counter, 0.95 m
        lock="very long bright orange hair in a high ponytail with a yellow-lime streak, green eyes, wide grin",
        photo="RAW photo, a young woman with a long bright orange ponytail standing at a street yakitori stall in the rain, "
              "side view, biting a grilled skewer and grinning, steam rising from the grill, red lantern and neon light, wet "
              "street reflections, night, 35mm film, realistic",
        pose="standing at food stall, from side, eating skewer, grin, steam, rain, neon"),
    "jun-doorway": dict(
        plate=P("ikebe-low/plates/alley-doorway"), who="jun-arakawa", state="work", cell="hands-in-pockets/ws-profile-eye",
        ruler=((0.335, 0.25), (0.335, 0.70), 1.90), feet=(0.43, 0.73),  # lit doorway, 1.9 m
        lock="black hair slicked back with spiky tufts, pointed goatee, dark tan skin, gold headset with boom mic",
        photo="RAW photo, a tall man with slicked back black hair and a goatee wearing a gold headset with a boom mic, "
              "standing outside a glowing pink doorway in a narrow wet alley, hands in his pockets, side view, watching the "
              "alley, rain, magenta neon light on his face, night, 35mm film, realistic",
        pose="standing in alley, hands in pockets, from side, watchful, pink neon doorway, rain"),
    "daichi-corridor": dict(
        plate=P("danchi-block/plates/corridor"), who="daichi-tanabe", state="offduty", cell="walk-away/ws-back-eye",
        ruler=((0.46, 0.545), (0.46, 0.725), 1.10), feet=(0.575, 0.76),  # corridor railing, 1.1 m
        lock="black buzz cut, huge muscular man, single chrome mechanical right arm",
        photo="RAW photo, a huge muscular man with a buzz cut and a chrome mechanical right arm walking away down a dim "
              "apartment block corridor, seen from behind, carrying a plastic shopping bag in his left hand, flickering "
              "fluorescent tubes, cold blue light, night, 35mm film, realistic",
        pose="walking away, from behind, carrying shopping bag, apartment corridor, fluorescent light, night"),
    "yuki-skyline": dict(
        plate=P("tenjo-heights/plates/rooftop-city-view"), who="yuki-shirasagi", state="work", cell="lean-rail/ws-front-eye",
        ruler=((0.45, 0.59), (0.45, 0.78), 1.10), feet=(0.56, 0.82),  # rooftop railing, 1.1 m
        lock="platinum blonde bob with blunt bangs, red eyes, cold flat stare, black mechanical legs with orange glow plates",
        photo="RAW photo, a pale young woman with a platinum blonde bob and blunt bangs leaning back against a rooftop "
              "railing, elbows on the rail, cold stare at the camera, black armoured mechanical legs, a glowing night skyline "
              "behind her, wind in her hair, blue city light, 35mm film, realistic, fashion editorial",
        pose="leaning back on railing, elbows on rail, cold stare, city skyline behind, wind, night"),
    "rin-bed-phone": dict(
        plate=P("rins-room/plates/bed-window"), who="rin-kageyama", state="offduty", cell="sit-bed-edge-head-down/ws-front-eye",
        ruler=((0.75, 0.70), (0.75, 0.93), 0.55), feet=(0.60, 0.97),  # bed edge, 0.55 m
        lock="short black pixie undercut with pink tips, black lips, pale grey eyes, silver ear cuff, pale skin, lean frame",
        photo="RAW photo, a young woman with a short black pixie haircut sitting on the edge of her bed at night, head bowed, "
              "looking at a phone in her left hand, the phone screen lighting her face, a big window full of city lights "
              "behind her, magenta lamp glow, 35mm film, realistic",
        pose="sitting on bed edge, head down, looking at phone in left hand, phone glow on face, night window"),
    # restaged 2026-11-29 (owner): the first take put her centred, frontal and tiny. Closer crop of the angled-rail
    # plate (rooftop-rail-c01, 0.25-1.0 of both axes), her off-centre in profile against the lit city
    "yuki-rail-profile": dict(
        plate=P("tenjo-heights/plates/rooftop-rail-close"), who="yuki-shirasagi", state="work", cell="lean-rail/ws-profile-eye",
        ruler=((0.41, 0.493), (0.41, 0.733), 1.10), feet=(0.42, 0.75),  # rail top to floor at her spot, 1.1 m
        lock="platinum blonde bob with blunt bangs, red eyes, cold flat stare, black mechanical legs with orange glow plates",
        photo="RAW photo, side view of a pale young woman with a platinum blonde bob and blunt bangs leaning on a rooftop "
              "railing, long white coat open and moving in the wind, black armoured mechanical legs with small orange lights, "
              "cold flat stare out over a glowing night city, blue rim light from the skyline on her face, 35mm film, "
              "realistic, fashion editorial",
        pose="side view, leaning on railing, white coat blowing in wind, cold stare at city, night skyline"),
}
v5.SHOTS.update(SHOTS)
v6.SHOTS = v5.SHOTS


def run(name):
    v5.guides(name)
    asyncio.run(v5.photos(name, [11, 22, 33]))
    scores = {}
    for seed in (11, 22, 33):
        bad = v6.check(name, OUT / name / f"photo-{seed}.png")
        scores[seed] = bad
        print(name, "photo", seed, "PASS" if not bad else "FAIL: " + "; ".join(bad), flush=True)
    best = min(scores, key=lambda k: len(scores[k]))
    asyncio.run(v6.main(name, best, [5, 6, 7, 8]))
    return {"photo_checks": scores, "photo": best}


if __name__ == "__main__":
    log = OUT / "batch.json"
    OUT.mkdir(parents=True, exist_ok=True)
    done = json.loads(log.read_text()) if log.exists() else {}
    try:
        for n in (sys.argv[1:] or SHOTS):
            if n in done and "error" not in done[n]:
                continue
            try:
                done[n] = run(n)
            except Exception as e:  # keep the night going; the shot is reported as failed
                traceback.print_exc()
                done[n] = {"error": repr(e)[:400]}
            log.write_text(json.dumps(done, indent=1))
    finally:
        v1.comfy_free()
