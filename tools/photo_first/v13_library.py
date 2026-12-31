"""v13: finished scenes the way the library stills were made (owner 2026-12-13: "finished scenes like those in library").
The library recipe (design_studio scene: start from the empty place at 0.8, the turnaround as a late reference, refine,
face pass, 2x upscale, medium-dark words) plus one new thing: the character's retrained LoRA at 0.55, which kept a night
scene's own light in the 9 December pilot (0.8 gave flat white sheet faces). No photo step, so the pose follows the action.
Run from the repo root:
    .venv/bin/python tools/photo_first/gentle.py tools/photo_first/v13_library.py SHOT [SEED ...]
LORA_W=0.55 by default; DRAFT=1 makes the takes only, the same command without it finishes them."""
import asyncio, io, os, sys
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, str(Path(__file__).parent))
from finish import HOUSE_NIGHT, add_house, add_lora
from narrator import design_sheets as ds
from narrator.designs import load_designs
from narrator.image_prompt import STYLE

URL, OUT, D = "http://192.168.10.41:8188", Path(__file__).parent / "out" / "v13", Path("design-data")
W = float(os.environ.get("LORA_W", 0.55))
HOUSE_W = float(os.environ.get("HOUSE_W", 0.6))  # house-style LoRA (owner kept 2026-12-19); HOUSE_W=0 = the old v13 look
INIT = os.environ.get("INIT", "")  # folder of <view>.png edit-model views (sheet: shots only)
INIT_D = float(os.environ.get("INIT_D", "0.6"))
LINE_CN = float(os.environ.get("LINE_CN", "0"))  # with INIT: lineart ControlNet strength from the start picture (0 = off)
SHEET_VIEW = {"front": "standing, full body, front view, facing viewer, looking at viewer, arms at sides",
              "tqf": "standing, full body, three-quarter view, looking to the side, arms at sides",
              "side": "standing, full body, from side, profile, arms at sides",
              "tqb": "standing, full body, (from behind:1.3), three-quarter view from behind, (facing away:1.3), arms at sides",
              "back": "standing, full body, (from behind:1.3), (back view:1.3), (facing away:1.3), back of head, arms at sides"}
SHEET_GROUND = "(dark teal background:1.2), simple background, dim lighting, soft light on face, night, film still"
# Owner 2026-12-22 (Rin's sheet): props are added per scene and never belong on a sheet; a back view shows no cheek.
SHEET_HANDS = "(empty hands:1.2), relaxed hands"
SHEET_NEG = ("(cigarette:1.4), smoking, smoke, (holding object:1.3), phone, cup, can, bag, weapon, lighter, "
             "(cheek visible from behind:1.2)")
DRAFT = os.environ.get("DRAFT") == "1"  # 1824x1272 takes only; run again without it to finish the chosen seeds
# shot: who, outfit, empty place to start from (frame fractions to crop, or None), the action and camera in tags
SHOTS = {
    "nagi-train": ("nagi-sumida", "offduty", "ring-line/plates/carriage-interior", (0, 0.2, 0.75, 0.95),
        "sitting on train seat, leaning against window, head tilt, looking out window, tired, hands in own lap, from side, "
        "cowboy shot, empty train interior, night train, soft light on face, passing lights in window"),
    "asuka-corridor": ("asuka-mibu", "offduty", "danchi-block/plates/corridor", (0.1, 0.05, 0.9, 0.85),
        "leaning back against railing, crossed arms, looking at viewer, tired, from below, cowboy shot, hood down, "
        "mechanical arms, long apartment corridor, fluorescent light overhead, light on face, night"),
    "tomo-platform": ("tomo-kashiwagi", "signature", "ring-line/plates/platform-edge", (0.1, 0.1, 0.9, 0.9),
        "standing on subway platform, hands in pockets, open coat blowing in wind, looking to the side, wary, from below, "
        "cowboy shot, empty underground station, vending machine glow behind, backlighting, late night"),
    "ryo-street": ("ryo-hanazawa", "signature", "hanabira-cho/plates/street-vanishing", (0.1, 0.1, 0.9, 0.9),
        "walking towards viewer, grin, looking at viewer, from below, dutch angle, cowboy shot, open jacket, wet street, "
        "neon signs behind, mist, puddle reflections, night"),
    "goro-bar": ("goro-bessho", "offduty", "mama-satos-izakaya/plates/toward-far-end", (0, 0.1, 0.8, 0.9),
        "sitting at bar counter, leaning forward, elbow on counter, holding cup, looking down at cup, tired, from side, "
        "upper body, izakaya, warm paper lantern light on face, bottles on shelves, dark room, night"),
    "akira-lantern": ("akira-sendo", "offduty", "ikebe-low/plates/alley-corner", (0.2, 0.2, 1.0, 1.0),
        "squatting, forearms on knees, looking at viewer, calm, glowing paper lantern beside him, warm light on face, "
        "from above, full body, narrow alley, rain, wet ground, reflections, night"),
}

# the rest of the cast: each alone, doing one everyday thing at night. None = no empty place to start from.
SHOTS.update({
    "mei-backstage": ("mei-lan", "offduty", None, None,
        "sitting at dressing table, backstage dressing room, vanity mirror with warm light bulbs, removing earring, hand on own ear, "
        "looking at mirror, tired, from side, upper body, warm light on face, dark room, pink neon through doorway"),
    "mitsu-vending": ("mitsu", "offduty", None, None,
        "sitting on curb, knees up, hugging own legs, glowing vending machine behind, empty street at 3am, looking up at viewer, "
        "soft smile, from above, full body, vending machine light on face, wet asphalt, night"),
    "kenji-guardrail": ("kenji-moro", "offduty", "the-loop/plates/offramp-arcade", (0, 0.1, 0.85, 0.95),
        "sitting on guardrail, elbows on knees, hood down, looking at viewer, grin, from below, dutch angle, elevated highway, "
        "city lights behind, rain, night"),
    "shinji-railing": ("shinji-okubo", "offduty", "the-loop/plates/offramp-arcade", (0.1, 0.0, 1.0, 0.9),
        "leaning on railing, forearms on railing, smoking, cigarette in mouth, smoke, looking away, tired, from side, upper body, "
        "rain, city lights behind, backlighting, night"),
    "wataru-lantern": ("wataru-ono", "signature", "ikebe-low/plates/alley-corner", (0.2, 0.15, 1.0, 1.0),
        "walking, holding glowing paper lantern at chest, warm lantern light on face, looking at viewer, calm, from below, "
        "cowboy shot, narrow alley, rain, wet ground, night"),
    "hachi-laundromat": ("hachi", "offduty", None, None,
        "sitting on bench, hands in own lap, laundromat, row of washing machines behind, glowing round machine doors, looking at "
        "viewer, expressionless, from side, cowboy shot, cyan light, empty shop at night, neon sign in window"),
    "rei-yatai": ("hoshikawa-rei", "slumming", "hanabira-cho/plates/yakitori-stand", (0.05, 0.05, 0.85, 0.9)
        , "leaning on food stall counter, chin on hand, looking at viewer, half-closed eyes, faint smile, from side, cowboy shot, "
        "warm red lantern light on face, steam, rain, street food stall, night"),
    "tadamori-window": ("hoshikawa-tadamori", "offduty", None, None,
        "standing at floor-to-ceiling window, hands in sleeves, looking out window, from side, cowboy shot, dark penthouse, city "
        "skyline far below, reflection in glass, cold light on face, single warm lamp behind, night"),
    "daichi-train": ("daichi-tanabe", "offduty", "ring-line/plates/carriage-interior", (0, 0.2, 0.75, 0.95),
        "sitting on train seat, arms crossed, eyes closed, sleeping, head down, from side, cowboy shot, empty train interior, "
        "night train, light on face, passing lights in window"),
    "jun-car": ("jun-arakawa", "signature", None, None,
        "sitting in driver's seat, hand on steering wheel, looking at viewer, smirk, inside car, from outside, through car window, "
        "rain on window, pink neon reflections on glass, dashboard light on face, night"),
    "kaede-roof": ("kaede-mori", "offduty", "tenjo-heights/plates/rooftop-rail", (0.05, 0.1, 0.9, 0.95),
        "sitting on rooftop ledge, legs dangling, leaning back on hands, looking back at viewer, grin, wind, hair blowing, from "
        "behind, from side, city skyline below, city lights, night"),
    "ayame-bar": ("ayame-tsuda", "offduty", None, None,
        "sitting on leather sofa, legs crossed, arm on backrest, holding whiskey glass, looking at viewer, smirk, from below, "
        "dark lounge, teal light, single warm lamp on face, smoke, night"),
    "ide-vending": ("captain-ide", "offduty", "ring-line/plates/ticket-gates", (0.1, 0.1, 0.9, 0.9),
        "standing beside vending machine, holding coffee can, looking down, tired, from side, cowboy shot, empty station at night, "
        "vending machine light on face, long shadows"),
    "yuki-snow": ("yuki-shirasagi", "offduty", "tenjo-heights/plates/rooftop-city-view", (0.05, 0.1, 0.9, 0.95),
        "standing on rooftop, hands in coat pockets, light snow falling, visible breath, looking at viewer, expressionless, from "
        "side, cowboy shot, city skyline behind, soft light on face, night"),
    "saeko-stairs": ("saeko-kirigaya", "offduty", None, None,
        "sitting on outdoor metal stairs, elbows on knees, looking down at own mechanical hand, red wrist light, open coat, from "
        "below, full body, apartment stairwell, single wall lamp, light on face, rain, neon alley behind, night"),
    "rin-store": ("rin-kageyama", "offduty", None, None,
        "leaning against convenience store window, hands in pockets, looking away, tired, from side, cowboy shot, bright store "
        "light behind, light on face, wet street, puddle reflections, neon sign, 3am, night"),
    "hara-closing": ("old-hara", "offduty", None, None,
        "sitting at cluttered workbench, holding tea cup, desk lamp light on face, tired, from side, upper body, small back-alley "
        "clinic at night, medicine bottles on shelves, green neon through window, dark room"),
})
# Cinematic set (owner 2026-12-14: "generate more cinematic stills"). The first takes came out plain blue because their empty
# places are: these start from warm, green or two-colour places, with one key light on the face and a low, high or tilted camera.
CINE = "cinematic composition, dramatic lighting, strong key light on face, deep shadows, blurry foreground"
SHOTS.update({k: (*v[:4], f"{v[4]}, {CINE}") for k, v in {
    "cine-wataru": ("wataru-ono", "signature", "ikebe-low/plates/alley-from-doorway", (0.1, 0.1, 0.95, 0.95),
        "walking towards viewer, holding glowing paper lantern in front of chest, orange lantern light on face from below, looking at "
        "viewer, calm, from below, cowboy shot, narrow wooden alley, rain, wet ground reflections, night"),
    "cine-rei": ("hoshikawa-rei", "slumming", "hanabira-cho/plates/yakitori-stand", (0.1, 0.1, 0.8, 0.8),
        "leaning on street food stall counter, chin on hand, looking back at viewer, half-closed eyes, faint smile, from side, "
        "upper body, warm red lantern light on face, steam, rain, wet street, night"),
    "cine-mei": ("mei-lan", "offduty", None, None,
        "sitting at dressing table, backstage dressing room after the show, removing earring, hand on own ear, looking at mirror, "
        "reflection, tired, from behind, from side, upper body, golden vanity light bulbs, warm light on face, dark room"),
    "cine-jun": ("jun-arakawa", "signature", None, None,
        "sitting in driver's seat of parked car, arm resting on open car window, looking at viewer, smirk, from outside, close-up, "
        "dutch angle, rain, water drops on car, magenta neon light on one side of face, amber dashboard light, night"),
    "cine-ide": ("captain-ide", "offduty", "yomi-line/establishing", (0.1, 0.05, 0.95, 0.95),
        "sitting on station bench, leaning forward, elbows on knees, holding coffee can, looking down, tired, from below, cowboy "
        "shot, abandoned subway station, green fluorescent light, warm light on face, long shadows, night"),
    "cine-saeko": ("saeko-kirigaya", "offduty", "jun-arakawas-karaoke-box/establishing", (0.15, 0.1, 0.95, 0.95),
        "sitting on stone stairs, elbow on knee, looking at own mechanical hand, open coat, from below, full body, narrow "
        "stairway alley, amber sign light on face, pink neon behind, rain, wet steps, night"),
    "cine-hara": ("old-hara", "offduty", None, None,
        "sitting at cluttered workbench, leaning forward, holding small mechanical part up to desk lamp, examining it, from side, "
        "close-up, desk lamp light on face, back-alley clinic, medicine bottles on shelves, green neon through window, dark room, night"),
    "cine-shinji": ("shinji-okubo", "offduty", "kuroshio-docks/establishing", (0.1, 0.1, 0.95, 0.95),
        "leaning on railing, forearms on railing, smoking, cigarette in mouth, smoke, looking to the side, from side, upper body, "
        "harbor docks at night, orange lighter glow on face, teal fog, cranes in distance, water reflections, rain"),
}.items()})
# Day to day (owner 2026-12-14: "i want to feel and see day to day"): off-duty clothes, home or errand, one ordinary thing each.
# No posing at the camera; the place is lived in and one practical lamp or shop light falls on the face.
LIFE = "slice of life, candid, lived-in, everyday clutter, soft light on face, film still"
SHOTS.update({k: (*v[:4], f"{v[4]}, {LIFE}") for k, v in {
    "life-saeko-laundry": ("saeko-kirigaya", "offduty", None, None,
        "hanging laundry on pole, holding wet shirt, arms up, looking at laundry, from side, cowboy shot, apartment balcony, public "
        "housing, warm light from open door, potted plants, air conditioner, city lights behind, evening, night"),
    "life-shinji-noodles": ("shinji-okubo", "offduty", None, None,
        "sitting on floor at low table, eating cup noodles, holding chopsticks, steam, looking down, tired, from side, upper body, "
        "small messy apartment, single hanging lamp, case files on tatami, ashtray, window, night"),
    "life-daichi-train": ("daichi-tanabe", "offduty", None, None,
        "sitting on train seat, sleeping, closed eyes, head tilted against window, arms crossed, convenience store bag on lap, from "
        "side, upper body, empty train interior, hanging straps, warm ceiling light, city lights passing in window, night"),
    "life-rin-store": ("rin-kageyama", "offduty", None, None,
        "standing in convenience store aisle, holding open refrigerator door, reaching for canned drink, looking at drinks, sleepy, "
        "from side, cowboy shot, bright refrigerator light on face, colorful shelves, rain on shop window, 3am, night"),
    "life-mitsu-curb": ("mitsu", "offduty", None, None,
        "sitting on curb, drinking canned drink with both hands, knees together, looking up at sky, relaxed, no makeup, from side, "
        "full body, glowing vending machine beside her, warm vending machine light on face, quiet back street, bicycle, night"),
    "life-kenji-ramen": ("kenji-moro", "offduty", None, None,
        "sitting at ramen stall counter, eating ramen, slurping noodles, holding chopsticks, steam, happy, from side, upper body, "
        "street food cart, red lantern, warm light on face, noren curtain, motorcycle helmet on counter, rain behind, night"),
    "life-kaede-bike": ("kaede-mori", "offduty", None, None,
        "squatting beside motorcycle, repairing motorcycle, holding wrench, grease on cheek, smile, looking at engine, from side, "
        "full body, small garage, open shutter, work lamp on floor, tools, takeout box, wet street outside, night"),
    "life-hachi-laundromat": ("hachi", "offduty", None, None,
        "sitting on bench, hands in own lap, watching washing machine spin, expressionless, from side, cowboy shot, small "
        "laundromat, row of front-loading washing machines, laundry basket, warm ceiling light, rain on window, night"),
    "life-yuki-cat": ("yuki-shirasagi", "offduty", None, None,
        "squatting, feeding stray cat, holding out hand, black cat, gentle smile, looking at cat, from side, full body, stairs "
        "behind apartment tower, warm doorway light on face, light snow, night"),
    "life-nagi-crossing": ("nagi-sumida", "offduty", None, None,
        "standing at crosswalk, holding transparent umbrella, carrying grocery bag, waiting, looking to the side, from side, cowboy "
        "shot, rain, small shopping street, warm shop light on face, shuttered shops, bicycle, wet road reflections, night"),
}.items()})
# Second tries (2026-12-16) of the scenes whose takes all failed: two women or no seat (Rei), the action missing (Saeko, Wataru),
# too far away or too blue (Ryo, Nagi). One plain action each, close camera, no empty place under it (the places pulled the pose).
SHOTS.update({k: (*v[:4], f"{v[4]}, {CINE if k.startswith('cine') else LIFE}") for k, v in {
    "cine-rei-2": ("hoshikawa-rei", "slumming", None, None,
        "sitting on stool at street food stall counter, elbow on counter, head rest on own hand, holding sake cup, looking at viewer, "
        "bored, faint smile, from side, upper body, close-up, red paper lanterns, warm lantern light on face, steam, rain behind, neon alley, night"),
    "cine-saeko-2": ("saeko-kirigaya", "offduty", None, None,
        "sitting on concrete stairs, elbow on knee, raising own black mechanical right hand in front of chest, looking at own hand, looking down, "
        "red light from wrist, from side, upper body, close-up, stairwell, warm wall lamp light on face, pink neon sign behind, rain, night"),
    "cine-wataru-2": ("wataru-ono", "signature", None, None,
        "(holding lantern:1.4), holding one small paper lantern by its handle, raised arm, lantern beside own face, orange lantern light on face, looking to the side, searching, "
        "profile, from side, upper body, close-up, narrow dark alley, cyan neon sign behind, rain, night"),
    "life-saeko-laundry-2": ("saeko-kirigaya", "offduty", None, None,
        "(hanging laundry:1.4), (clothesline:1.3), arms up, pinning white shirt to clothesline, white bedsheets, white shirts on line, clothespin, looking up, "
        "from side, (upper body:1.2), close-up, apartment balcony, warm orange window light on face and laundry, city lights and neon signs behind, night"),
    "life-nagi-train-2": ("nagi-sumida", "offduty", None, None,
        "(train interior:1.3), sitting on train seat, (hand strap:1.2), row of train windows behind, resting cheek on own hand, looking out window, tired, from side, "
        "upper body, warm ceiling light on face, pink and cyan neon city lights outside window, rain drops on window, night"),
    "cine-ryo-2": ("ryo-hanazawa", "signature", None, None,
        "leaning forward over market stall counter, elbows on counter, showing glowing bracelets on left wrist, grin, looking at viewer, "
        "from below, dutch angle, upper body, close-up, small electronics stall, warm bulb light on face, pink neon behind, night market, night"),
}.items()})
SHOTS["life-shinji-desk"] = ("shinji-okubo", "work", None, None,  # unseen by his LoRAs: for comparing them
    "sitting at cluttered desk in dark police office late at night, reading case file, cigarette in ashtray, coffee cup, desk lamp light on face, "
    f"from side, upper body, window blinds, city lights outside, {LIFE}")
SHOTS["life-rei-car"] = ("hoshikawa-rei", "evening", None, None,  # unseen by her LoRAs
    "sitting in back seat of luxury car at night, looking out window, bored, chin on hand, city neon passing outside the window, "
    f"from side, upper body, warm interior light on face, {LIFE}")
SHOTS["life-ryo-laugh"] = ("ryo-hanazawa", "offduty", None, None,  # unseen by his LoRAs; a grin that shows his teeth
    "leaning on a noodle stall counter at night, laughing with a wide open grin, white teeth, holding a paper cup, steam rising, "
    f"from front, upper body, red lantern light on face, {LIFE}")
SHOTS["life-asuka-gym"] = ("asuka-mibu", "work", None, None,  # unseen by her LoRAs; her work outfit
    "sitting on bench in empty boxing gym at night, wrapping hand tape around her hand, looking down, punching bag behind, "
    f"from side, cowboy shot, single overhead lamp, dark room, {LIFE}")
SHOTS["life-nagi-cafe"] = ("nagi-sumida", "offduty", None, None,  # unseen by her LoRAs: for comparing them
    "sitting at window counter of late-night cafe, reading paperback book, chin resting on hand, coffee cup, looking down at book, "
    f"from side, upper body, rain on window, neon reflections in glass, warm lamp light on face, dark room, night, {LIFE}")
# Owner 2026-12-17: Goro's repaired hand "does not look like it's part of the image", Old Hara Redo. Nothing to patch here:
# Goro's metal hand is the near one and the other is out of sight; Old Hara is small in the room, sleeves long, hands together.
SHOTS.update({k: (*v[:4], f"{v[4]}, {LIFE}") for k, v in {
    "goro-bar-2": ("goro-bessho", "offduty", None, None,
        "sitting on bar stool, leaning on counter, (mechanical right hand:1.2) holding whisky glass on counter, other hand out of sight, "
        "looking down at glass, tired, profile, facing right, from side, upper body, small izakaya, red paper lanterns, bottles on "
        "shelves, warm lantern light on face, dark room, night"),
    "life-hara-step": ("old-hara", "offduty", None, None,
        "sitting on low stool in open doorway, hunched over, skinny, small, holding tea cup with both hands, steam, looking down, calm, "
        "from above, high angle, full body, narrow back alley, clinic doorway, warm light from doorway, medicine jars and crates beside "
        "door, potted plant, green neon sign, light rain, wet ground, night"),
    "life-hara-shelf": ("old-hara", "offduty", None, None,
        "standing at tall medicine shelf, hunched over, skinny, small, holding glass jar close to face with both hands, reading label, "
        "from side, full body, narrow back-alley clinic, shelves full of jars up to ceiling, desk lamp light, green neon through window, "
        "dark room, night"),
}.items()})
# Mama Sato had no scene in this recipe; these three also compare her retrained LoRA with the old one (2026-12-17).
SHOTS.update({k: (*v[:4], f"{v[4]}, {LIFE}") for k, v in {
    "life-mama-counter": ("mama-sato", "work", None, None,
        "standing behind izakaya counter, wiping sake cup with cloth, looking down at cup, faint smile, from side, cowboy shot, small "
        "izakaya after closing, red paper lanterns, sake bottles on shelves, warm lantern light on face, steam, dark room, night"),
    "life-mama-back-step": ("mama-sato", "offduty", None, None,
        "sitting on back door step, holding tea cup with both hands, steam, looking up at sky, tired, relaxed, from side, full body, "
        "narrow back alley behind izakaya, open door, warm light from doorway, beer crates, light rain, neon sign far behind, night"),
    "life-mama-alley": ("mama-sato", "signature", None, None,
        "walking away, looking back over own shoulder, from behind, cowboy shot, holding folding fan, narrow lantern alley, row of red "
        "paper lanterns, warm light on face, wet ground reflections, rain, night"),
}.items()})
# Owner 2026-12-19: more Hachi stills in the pier picture's style (ed-hachi-92), the same Hachi throughout. Calm everyday
# moments, cool dark teal light like the pier, no frontal standing; signature outfit as at the pier unless she is off duty.
PIER = "dark teal night, cool blue light, muted colors, soft light on face"
SHOTS.update({k: (*v[:4], f"{v[4]}, {PIER}, {LIFE}") for k, v in {
    "hachi-pier-rail": ("hachi", "signature", None, None,
        "leaning forward on pier railing, both forearms on rail, looking out at dark sea, expressionless, from side, cowboy shot, "
        "harbor pier at night, distant crane lights, teal fog over water, wet planks, night"),
    "hachi-pier-edge": ("hachi", "signature", None, None,
        "sitting on edge of pier, legs hanging over water, hands resting on own thighs, looking down at water, from behind, from side, "
        "high angle, full body, dark harbor water, reflections of distant city lights, mooring post, rope coil, night"),
    "hachi-bus-stop": ("hachi", "offduty", None, None,
        "sitting on bench at bus stop shelter, hands in own lap, waiting, looking at empty street, from below, low angle, full body, "
        "rain, cyan sign light on face, wet asphalt reflections, empty street, night"),
    "hachi-vending": ("hachi", "signature", None, None,
        "crouching beside vending machine, reaching into dispenser slot for a can, looking at can, from side, full body, vending "
        "machine light on face, quiet back street, wet asphalt, puddle reflections, night"),
    "hachi-rooftop": ("hachi", "signature", None, None,
        "sitting on rooftop ledge, knees drawn up, arms around own knees, wind blowing hair, looking at city skyline, (from behind:1.2), "
        "from side, full body, city lights far below, water tank, antennas, cloudy night sky, night"),  # 1-2 were frontal standing
    "hachi-train": ("hachi", "offduty", None, None,
        "sitting alone in empty night train, head leaning against window, hands in own lap, eyes half closed, from side, upper body, "
        "passing lights in window, train interior, cool light on face, night"),
    # Owner 2026-12-21: the old portraits (2026-12-01) show robot shoulders and neck she should hide; redrawn from the pier
    # reference with her pier-trained model, one per outfit with a new sheet.
    "hachi-portrait": ("hachi", "signature", None, None,
        "portrait, upper body, head and shoulders, looking at viewer, calm, neutral expression, slight head tilt, from front, "
        "harbor pier at night, teal fog, distant crane lights, night"),
    "hachi-portrait-offduty": ("hachi", "offduty", None, None,
        "portrait, upper body, head and shoulders, looking at viewer, calm, neutral expression, slight head tilt, from front, "
        "harbor pier at night, teal fog, distant crane lights, night"),
}.items()})
CUT = {"life-saeko-laundry-2": ("(long coat:1.2), ", "(charcoal coat:1.2), ", "(black boots:1.2), "),  # at home: no coat or boots
       "cine-wataru-2": ("(work shoes:1.2), ",)}  # was drawn holding a shoe
AVOID = {"hachi": "(yellow cardigan:1.3), (yellow trim:1.3), (gold trim:1.3), yellow emblem, gold patch, shoulder patch, gloves"}  # her trim is magenta; the model adds yellow
DROP = {"hara-closing": ("machinery, ",), "cine-hara": ("machinery, ",), "life-kaede-bike": ("machinery, ",),
        "cine-saeko-2": ("machinery, ",), "cine-ryo-2": ("machinery, ",), "goro-bar-2": ("machinery, ",)}  # scene negatives that fight the shot


def prompts(d, state: str, what: str) -> tuple[str, str]:
    """scene_prompt, but in one wardrobe outfit (scene_prompt itself only knows the signature clothes)."""
    pos = ds._join(f"nw_{d.slug.split('-')[0]}" if hasattr(d, "slug") else "", what, "detailed background", ds.CHARACTER_QUALITY,
                   STYLE.replace(", cyberpunk", ""), "mature, adult, solo", ds.subject_for(d), ds._identity(d, state),
                   ds._outfit(d, state).replace("(hood up:1.2), ", "") if "hood down" in what else ds._outfit(d, state), ds.SCENE_MOOD)
    return pos, ds._join(ds._styled_negative(d, ds._PORTRAIT_GUARD, scene=True), ds._covered_negative(d, state), ds._SCENE_NEGATIVE)


async def main(name: str, seeds: list[int]) -> None:
    from PIL import Image
    from narrator.comfyui_backend import ComfyUIBackend
    from tools.scene_images import face_box, paste_face, square_on_blur
    if name.startswith("sheet:"):  # sheet:WHO:OUTFIT:VIEW, the pier recipe on a plain ground (owner 2026-12-21: sheets in the pier artist's hand)
        _, who, state, view = name.split(":")
        plate, box, what = None, None, f"{SHEET_VIEW[view]}, {SHEET_HANDS}, {SHEET_GROUND}"
        name = name.replace(":", "-")
    else:
        who, state, plate, box, what = SHOTS[name]
        view = None
    d, lora, out = load_designs()[who], f"nw_{who}.safetensors", OUT / name
    if os.environ.get("LORA_NAME"):  # old-against-new (pipeline step 9): another character model, its own folder
        lora, out = os.environ["LORA_NAME"], OUT / f"{name}--{Path(os.environ['LORA_NAME']).stem.replace('/', '-')}"
    out.mkdir(parents=True, exist_ok=True)
    be = ComfyUIBackend(base_url=URL, profile="noobai", timeout=1800.0)
    pos, neg = prompts(d, state, what)
    if view:
        neg = ds._join(neg, SHEET_NEG)
    neg = ds._join(neg, AVOID.get(who, ""))
    if HOUSE_W:
        pos, neg = "nw_house, " + pos + HOUSE_NIGHT[0], neg + HOUSE_NIGHT[1]
    for w in DROP.get(name, ()):
        neg = neg.replace(w, "")
    for w in CUT.get(name, ()):
        assert w in pos, w
        pos = pos.replace(w, "")
    if name.startswith("life-"):
        pos = pos.replace("serious atmosphere", "calm atmosphere")
    if "nw_" not in pos:
        pos = f"nw_{who.split('-')[0]}, {pos}"
    turn = D / who / "wardrobe" / state / "turnaround.png"  # a new outfit has none yet; REF=pier replaces it anyway
    ref = await be.upload_image(f"v13-ref-{name}.png", square_on_blur(ds.front_figure(turn.read_bytes() if turn.exists() else b"")))
    place = None
    if plate:
        im = Image.open(D / f"{plate}.png").convert("RGB")
        im = im.crop([round(b * s) for b, s in zip(box, im.size * 2)]).resize(ds.SCENE_SIZE, Image.LANCZOS)
        buf = io.BytesIO(); im.save(buf, "PNG")
        place = await be.upload_image(f"v13-place-{name}.png", buf.getvalue())
    print(name, "|", pos, flush=True)
    for seed in seeds:
        tag = f"-h{HOUSE_W}" if HOUSE_W else ""  # house takes never overwrite the old ones
        f, draft = out / f"{seed}-w{W}{tag}.png", out / "draft" / f"{seed}-w{W}{tag}.png"
        if f.exists():
            continue
        if not draft.exists():  # kept as it left the sampler, so a chosen take can be finished later (or after a local fix)
            draft.parent.mkdir(exist_ok=True)
            wf = add_house(add_lora(ds.natural_scene_workflow(pos, neg, seed, ref, place), lora, W), HOUSE_W)
            if INIT and view:  # start from the edit-model view of the main reference: its face, hair and clothes, redrawn in this recipe
                ib = io.BytesIO(); im = Image.open(Path(INIT) / f"{view}.png").convert("RGB")
                w = min(im.width, im.height * 2 // 3); x = (im.width - w) // 2  # centre-crop to 2:3; squashing a wide edit view thinned the body and lost the face (2026-12-21)
                im.crop((x, 0, x + w, im.height)).resize((896, 1344), Image.LANCZOS).save(ib, "PNG")
                wf.pop("5", None)
                wf["70"] = {"class_type": "LoadImage", "inputs": {"image": await be.upload_image(f"v13-init-{name}.png", ib.getvalue())}}
                wf["71"] = {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["70", 0], "vae": ["4", 2], **ds._TILED}}
                wf["3"]["inputs"].update(latent_image=["71", 0], denoise=INIT_D)
                if LINE_CN:  # the start picture's line drawing holds shapes (shoes, hems, collars) while a strong pass adds the finish
                    from skimage import feature  # local line picture: the server's anime lineart preprocessor ships an old pickle torch now refuses
                    import numpy as np
                    g = np.asarray(Image.open(ib).convert("L"), dtype=float) / 255
                    lb = io.BytesIO(); Image.fromarray((feature.canny(g, sigma=1.5) * 255).astype("uint8")).save(lb, "PNG")
                    wf["72"] = {"class_type": "LoadImage", "inputs": {"image": await be.upload_image(f"v13-lines-{name}.png", lb.getvalue())}}
                    wf["73"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "noob-sdxl-controlnet-lineart_anime.fp16.safetensors"}}
                    wf["74"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": wf["3"]["inputs"]["positive"], "negative": wf["3"]["inputs"]["negative"],
                                "control_net": ["73", 0], "image": ["72", 0], "strength": LINE_CN, "start_percent": 0.0, "end_percent": 0.8}}
                    wf["3"]["inputs"].update(positive=["74", 0], negative=["74", 1])
            draft.write_bytes(await be.run_workflow(wf))
            print(name, seed, "draft", flush=True)
        if DRAFT:
            continue
        png = draft.read_bytes()
        b = face_box(png)
        if b:
            buf = io.BytesIO()
            Image.open(io.BytesIO(png)).convert("RGB").crop(b).resize((1024, 1024), Image.LANCZOS).save(buf, "PNG")
            fp, fn = ds.portrait_prompt(d, state)
            crop = await be.upload_image(f"v13-face-{name}.png", buf.getvalue())
            png = paste_face(png, await be.run_workflow(add_house(add_lora(ds.face_workflow(ds._join(f"nw_{who.split('-')[0]}", fp, ds.SCENE_MOOD), fn, seed, crop), lora, W), HOUSE_W)), b)
        up = await be.run_workflow(ds.upscale_workflow(await be.upload_image(f"v13-up-{name}.png", png)))
        f.write_bytes(ds.lift_blacks(up))
        print(name, seed, f.name, Image.open(f).size, "face" if b else "no face found", flush=True)

# Main-reference candidates (docs/character-pipeline.md step 1; owner 2026-12-20: the kept pictures disagree, draw new ones):
# every character in the same pier-like casting shot, so the owner compares faces and clothes, not places.
REF_POSE = ("standing, leaning back against railing, hands resting on railing, looking at viewer, calm, from front, cowboy shot, "
            "harbor pier at night, teal fog over dark water, distant crane lights, wet planks, film still")
for _slug, _d in load_designs().items():
    if _d.kind == "character" and _slug != "hachi":
        SHOTS[f"ref-{_slug}"] = (_slug, "signature" if "signature" in _d.wardrobe else next(iter(_d.wardrobe)), None, None, f"{REF_POSE}, {PIER}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], [int(x) for x in sys.argv[2:]] or [1, 2, 3, 4]))
# Owner 2026-12-21 sent all four back for these three: the drafts missed their faces. Round 2 leads with the identity.
REF_IDENTITY = {
    "captain-ide": "(middle-aged man:1.3), (rectangular glasses:1.3), (thin mustache and short goatee:1.2), stubble, grey temples, (no text:1.2)",
    "hoshikawa-tadamori": "(very old man:1.4), (deeply wrinkled face:1.3), (frail:1.2), (short stature:1.2), thin white mustache, "
                          "small white chin beard, (round gold-rimmed glasses with red lenses:1.2), white hair slicked back",
    "rin-kageyama": "(short bob:1.3), (undercut:1.3), (shaved side:1.2), (pink streak in fringe:1.3), black lips, "
                    "pale grey eyes, silver ear cuff, lean",
}
for _slug, _w in REF_IDENTITY.items():
    SHOTS[f"ref2-{_slug}"] = (*SHOTS[f"ref-{_slug}"][:4], f"{_w}, {SHOTS[f'ref-{_slug}'][4]}")
# Owner 2026-12-21 sent round 2 back for Ide and Tadamori too (no note). Round 3: a stance that fits each, closer framing so
# the face decides, still the pier light. Ide without the cap so his grey temples show.
SHOTS["ref3-captain-ide"] = ("captain-ide", "work", None, None,
    f"{REF_IDENTITY['captain-ide']}, (no hat:1.3), standing, arms crossed, looking at viewer, stern, from front, upper body, "
    f"harbor pier at night, teal fog over dark water, distant crane lights, film still, {PIER}")
SHOTS["ref3-hoshikawa-tadamori"] = ("hoshikawa-tadamori", "signature", None, None,
    f"{REF_IDENTITY['hoshikawa-tadamori']}, standing, both hands resting on top of cane, slightly hunched, looking at viewer, "
    f"calm, from front, upper body, harbor pier at night, teal fog over dark water, film still, {PIER}")
# Owner 2026-12-21 on round 3: "the art style is not the same". The heavy age words pulled towards realism and warm
# lantern light; round 4 keeps the age light and the pier teal (run with NEG_EXTRA for realism and warm light).
SHOTS["ref4-hoshikawa-tadamori"] = ("hoshikawa-tadamori", "signature", None, None,
    "old man, wrinkles, thin white mustache, small white chin beard, round glasses with red lenses, white hair slicked back, "
    "thin, short, standing, both hands resting on top of cane, looking at viewer, calm, from front, cowboy shot, "
    f"harbor pier at night, teal fog over dark water, distant crane lights, wet planks, film still, {PIER}")
