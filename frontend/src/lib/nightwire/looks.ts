// Hair goes to the server as one line: the cut, then the colour. "" is as first drawn.
const DYED = /, dyed (\w+)$/;

export function hairParts(said: string | undefined): { cut: string; colour: string } {
  const colour = said?.match(DYED)?.[1] ?? "";
  const cut = (said ?? "").replace(DYED, "");
  return { cut: cut === "the same hair" ? "" : cut, colour };
}

export function hairLine(cut: string, colour: string): string {
  return colour && !/\bbald\b/.test(cut) ? `${cut || "the same hair"}, dyed ${colour}` : cut;
}
