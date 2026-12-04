# Research: signature outfits for Asuka, Ryo and Tomo (2026-12-04)

**Why this pass:** the three new cast members had work and off-duty outfits but no signature (night) outfit. One
researcher pass; [V] means seen on a page, [I] means inference. Sources are press and wiki summaries, not the books
themselves: the Cyberpunk 2077 art book and the Cyberpunk RED core book were not reached.

## Findings
1. **Cyberpunk 2077's four styles** [V] (https://www.shacknews.com/article/120937/cyberpunk-2077-will-feature-four-specific-fashion-styles,
   https://www.altchar.com/game-news/cyberpunk-2077s-fashion-styles-explained-a9rIZ6t3Pd3q): Kitsch is style over
   substance (loud neon); Entropism is necessity over style (practical, no flash); Neomilitarism is substance over style
   (mostly black, fitted); Neokitsch is both, for the rich.
   - Fit [I]: Asuka is Entropism leaning Neomilitarism, Ryo is cheap Kitsch, Tomo is Entropism with no flash at all.
2. **Cyberpunk RED's clothing categories** [V, one thread summarising the book]
   (https://threadreaderapp.com/thread/1439593727425761280.html): Gang Colors (cheap, durable, identifying colours),
   Urban Flash (tech streetwear), Leisurewear (tracksuits, hoodies), Generic Chic (off the rack).
   - Fit [I]: Asuka Gang Colors, Ryo Urban Flash, Tomo Generic Chic.
3. **Real Japanese clothing.**
   - Nikkapokka: builders' trousers, baggy to below the knee and tight at the ankle; the source notes the shape suits
     anime characters [V] (https://www.nippon.com/en/images/i00045/nikkapokka-pants-in-style-on-the-construction-site-photos.html,
     https://en.wikipedia.org/wiki/Tobi_trousers).
   - Host "Prince" look: heavily bleached hair with glossy clothes and sparkly accessories [V, search snippets only]
     (https://tokyofashion.com/dazzy-store-tokyo-hostess-fashion/).
   - Yonige-ya (night movers) are real and work late to stay unseen [V, summaries only]
     (https://www.brutusjournal.com/article-collection/culture/tiffany/yonigeya-a-chance-to-start-over).
   - Not confirmed: Hawaiian shirts as chinpira wear; anything on real movers' uniforms.
4. **Design practice.** A character must be simple enough to draw again and again [V]
   (https://creativebloq.com/features/15-tips-for-better-manga-characters); the silhouette should read when filled
   black [V] (https://www.creativebloq.com/art/digital-art/how-shape-can-make-or-break-your-character-art). The 60-30-10
   colour split is a web-design rule [V] (https://www.freecodecamp.org/news/the-60-30-10-rule-in-design/); using it on
   costumes is [I].
5. **Tags.** NoobAI and Illustrious follow Danbooru tags far better than sentences [V]
   (https://huggingface.co/Laxhar/noobai-XL-1.0). No published source was found for "logos, small marks and patterns
   don't repeat"; that rests on our own sheets (Asuka's crest, Ryo's bomber, Tomo's patches), not on research.
   Post counts [V, Danbooru tags API]: cropped_jacket 83,510; track_jacket 59,224; sports_bra 54,252; tank_top 129,502;
   jumpsuit 16,213; cargo_pants 3,039; bomber_jacket 4,133; gold_chain 8,657; mullet 2,392; cornrows 868; gold_tooth 11;
   reflective_clothes 62.

## What we did with it
- **Asuka:** the picked look, open, with builder-style baggy trousers and hazard yellow as the only accent.
- **Ryo:** a slim glossy white track jacket (Leisurewear/Urban Flash, host gloss), not a second patterned bomber.
- **Tomo:** all black with nothing that catches light; a long coat for a third silhouette.
- Every signature tag but two (shared with Ryo's work outfit) has 1,000+ Danbooru posts (`python -m tools.tag_check cast`).
- **Low-count identity tags to watch at the LoRA retrain:** cornrows (868) and gold tooth (11). The LoRA has to carry
  these; the prompt alone won't.
