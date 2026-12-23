# Face import: photo start and "your face in a picture" (2026-12-22)

Extends `2026-12-02-player-character-prep-design.md` section 4 (photo start, approved 2026-12-02). Research:
`docs/superpowers/research/2026-12-02-player-character-prep.md` (likeness, attributes, law). This file only adds what
is new.

## Intent
- **Owner, 2026-12-22:** "I wanted a way for user to be able to create their nightwire characters and also be able to
  import their faces into their character", and a friend's ask: upload a few wallpaper-like pictures he likes plus
  photos of his face, and get his face on the figures in the same art style. "Is there anything that will need to get
  downloaded, planned, and built, if so let's go for it."
- **Status found:** the photo start was designed (12-02 §4) but never built. The creator, wardrobe catalog, tag check
  and stats step are built and the creator is deployed. Nothing needs downloading: every model below is on gpu-box.

## Two features, one photo core
1. **Photo start** (creator, 12-02 §4 unchanged): a face photo becomes the player's Nightwire character.
2. **Your face in a picture** (new): up to 3 pictures the person likes plus 1-3 face photos. Each picture comes back
   with the main figure's face replaced by theirs, drawn in that picture's own style. Everything else in the picture
   stays as it was.

Both use one photo core in the creator service (`tools/character_creator.py`), which already has private links, the
GPU queue, the content filter and the owner's delete:
- **Consent screen** before any upload: my own face, I'm 18 or over, stored on the owner's server, deleted when I press
  delete or after 30 days.
- **In the browser:** photos are cropped to head and shoulders and re-encoded to JPEG (≤1024 px, no metadata). Pictures
  for feature 2 are re-encoded too (≤2048 px, no metadata).
- **On the server:** random file names, ComfyUI inputs and outputs and history entries deleted after each job (the
  creator spec's handling rules). No face embedding or geometry is computed or stored.
- **Delete** button, a "deleted in N days" countdown, and a daily purge.
- **Output rules:** WD14 rating must be `general`; a result that fails is re-rolled once, then dropped. Only one face
  per picture is replaced (the largest, or the one the person taps).

## Methods (the trial picks)
Photo start, as 12-02 §4.4 and §4.7:
- **A. Depth repaint:** NoobAI img2img from the crop, denoise 0.65, depth ControlNet 0.7, prompt from the confirmed
  attributes plus the house style.
- **B. Edit then repaint:** Qwen-Image-Edit-2511 turns the photo into an anime character, then a NoobAI 0.5 repaint
  gives the house look.
- **C. Draw from words, then put the face on (owner's pick 2026-12-23; A and B dropped):** NoobAI draws the character
  from the confirmed attributes in the house words (no photo pixels), then the two-picture edit (below) puts the
  photo's face on, and only the head area is kept. Details: `docs/character-pipeline.md` "### Photos".

Your face in a picture:
- **W. Two-picture edit, head only:** Qwen-Image-Edit-2511 takes the picture and the face photo together ("replace the
  face of the person in picture 1 with the face of the person in picture 2, in picture 1's art style"). Only the head
  area of the result is kept: the head box from `imgutils` face detection, feathered, pasted over the untouched picture.
  The edit model is style-agnostic, so this works for paintings and 3D styles as well as anime. A NoobAI repaint would
  force the anime look, so it is not used here.
- Each picture gets 3 tries; the person keeps the ones they like.

## The trial (before anything is switched on)
- **Faces:** 8 made-up adult faces from Z-Image, covering skin tones, hair, glasses and facial hair. No real people's
  photos.
- **Stand-in pictures for W:** one Nightwire still, one painterly picture and one 3D-render-style picture (Z-Image), each
  with one clear figure.
- **Cards:** one card per face (A against B) and one card per picture (W tries, with the face photo beside them). I give
  my lean on likeness, skin tone and whether the new face belongs in the picture.
- **The owner's picks** set the methods. A method nobody keeps is dropped.

## Gates (unchanged from 12-02)
- Photo uploads stay off until **the owner limits player Tailscale accounts to the Studio (`:8080`)**, or confirms it's
  already the case. Only the owner can do this.
- And until the trial has a winner.
- Feature 2 for someone outside the home network needs its own web address with a login (like the ringtone maker).
  That is the owner's call.

## Anti-goals
- Skin tone drifting lighter; a face on anyone but the uploader; adult or suggestive results; keeping photos longer than
  promised.

## Sources
- Qwen-Image-Edit-2511 model card (Apache-2.0, multi-image editing): https://huggingface.co/Qwen/Qwen-Image-Edit-2511
- Likeness, attributes, photo law and the InsightFace licence limit: the 12-02 research file above.
