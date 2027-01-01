// Sample hair and clothes to tap. The pictures are invented people, drawn with the game's own tools from the same words.
import type { StaticImageData } from "next/image";
import crop from "./crop.jpg";
import bob from "./bob.jpg";
import long from "./long.jpg";
import waves from "./waves.jpg";
import bun from "./bun.jpg";
import curls from "./curls.jpg";
import braids from "./braids.jpg";
import locs from "./locs.jpg";
import fade from "./fade.jpg";
import slick from "./slick.jpg";
import mohawk from "./mohawk.jpg";
import shaved from "./shaved.jpg";
import coat from "./w-coat.jpg";
import leather from "./w-leather.jpg";
import suit from "./w-suit.jpg";
import kimono from "./w-kimono.jpg";
import hoodie from "./w-hoodie.jpg";
import rain from "./w-rain.jpg";
import apron from "./w-apron.jpg";
import velvet from "./w-velvet.jpg";

export interface Sample { label: string; what: string; picture: StaticImageData }

// No colour in the words: the player's own stays, or they pick one below.
export const HAIR: Sample[] = [
  { label: "Short crop", what: "very short crop, above the ears", picture: crop },
  { label: "Bob", what: "chin-length bob with a straight fringe", picture: bob },
  { label: "Long, straight", what: "long straight hair, down over the shoulders", picture: long },
  { label: "Long, wavy", what: "long loose wavy hair", picture: waves },
  { label: "Bun", what: "hair tied up in a loose bun", picture: bun },
  { label: "Curls", what: "big natural afro curls", picture: curls },
  { label: "Braids", what: "long box braids", picture: braids },
  { label: "Locs", what: "shoulder-length locs", picture: locs },
  { label: "Fade", what: "short on top with a tight fade at the sides", picture: fade },
  { label: "Slicked back", what: "hair slicked back", picture: slick },
  { label: "Mohawk", what: "tall mohawk, shaved at the sides", picture: mohawk },
  { label: "Shaved", what: "completely shaved head, bald", picture: shaved },
];

export const COLOURS = [["Black", "#15151b"], ["Brown", "#5b3a26"], ["Blonde", "#d9b96a"], ["Silver", "#c9ced6"], ["Red", "#c8322b"], ["Pink", "#e878a8"], ["Blue", "#2f6fd6"], ["Green", "#2f9a68"]] as const;

export const CLOTHES: Sample[] = [
  { label: "Long coat", what: "a long black trench coat with the collar up", picture: coat },
  { label: "Leather jacket", what: "a worn brown leather jacket over a white t-shirt", picture: leather },
  { label: "Suit", what: "a dark grey suit, white shirt and thin black tie", picture: suit },
  { label: "Kimono", what: "an indigo kimono with a grey collar", picture: kimono },
  { label: "Hoodie", what: "an oversized dark green hoodie", picture: hoodie },
  { label: "Raincoat", what: "a yellow raincoat with the hood up", picture: rain },
  { label: "Work apron", what: "a grey work apron over a dark green shirt with rolled sleeves", picture: apron },
  { label: "Night out", what: "a burgundy velvet suit jacket over a black turtleneck", picture: velvet },
];
