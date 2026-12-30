# Pictures from the story (2026-12-30)

The owner's note: the picture of their character with Captain Ide did not look like them, and none of the story's words were in it. Both were true. The old way picked one of eleven poses and described the player in nine words; the picture model never saw the portrait.

## Sources
- Story text is a poor picture prompt by itself. A language model should first turn it into a plain description of the shot: [Roemmele et al., EMNLP 2025](https://arxiv.org/abs/2509.22940).
- Characters stay the same when each one is grounded in a library of pictures: [S2ED](https://arxiv.org/abs/2605.22448).
- The edit node takes up to three pictures: [ComfyUI docs](https://docs.comfy.org/built-in-nodes/TextEncodeQwenImageEditPlus.md). The 2511 version is better at keeping several people apart: [model card](https://huggingface.co/Qwen/Qwen-Image-Edit-2511).

## What we do now
1. The storyteller says what the other person's hands do, which objects are near and what the light is. The player's own typed action is used as it is.
2. Qwen-Image-Edit adds the people to the picture of the place: image 1 place, image 2 player, image 3 the other person.
3. The house style goes over it lightly (0.3), so it matches the rest of the art.
4. If any of that fails, the older, simpler picture is made.

## What the tests showed (invented faces only)
| Tried | Result |
|---|---|
| "A still from a cyberpunk film, the place is image 1" | repainted the izakaya as a neon street |
| "Edit image 1 and keep it, add people" on the place itself | the izakaya and the docks stay |
| Seen from the side | faces lose their likeness, stubble gone |
| Three-quarter view | faces are easy to recognise |
| Asking the storyteller what the player did | "feed the stray cat" became "stands facing the other person" |
| The player's own words | crouches and feeds the cat |
| A cup of tea in the example | the cup went to the wrong person |
| Naming light strips on a kimono | glowing tubes round her; left out |
| Another person's portrait as a style example | copied their frown and skin; not used |
| House style at full strength, 0.35, over a photo sketch | same face, cleaner line; the scratches came from stock words, now gone |

A scene took 100 to 137 seconds here with the slow local storyteller. A full character (front, side, back) took 140 seconds.

## A portrait without a photo (same day, found by playing the live game)
"1other, tactical armor" drew three masked soldiers with no face, and the whole-character step then stopped. Nothing to recognise means nothing to keep the same.

| Tried | Result |
|---|---|
| Face words and "no mask" | nearly black: the dark style had nothing to paint over |
| A lighter style | everything flooded blue |
| Plain light first, then the style | orange faces on white |
| A blurred head and shoulders in the right colours, painted over at 0.82 | right mood, flat drawing |
| The same, then the edit model for detail, then the house style | clear faces, three different people |

The three are different people on purpose, so there is something to pick. About four minutes for all three.
