// What to do with something you carry, as a line for the action box.
const mine = (item: string) => (/^(?:an?|the|some) |^\w+'s /i.test(item) ? item : `my ${item.replace(/^stolen /, "")}`);
const person = (name: string) => (/^[a-z]/.test(name) && !/^(?:an?|the) /.test(name) ? `the ${name}` : name);

export function thingLines(item: string, around: string[]): { label: string; text: string }[] {
  return [
    { label: "Use it", text: `I use ${mine(item)}.` },
    ...around.flatMap((who) => [
      { label: `Show ${person(who)}`, text: `I show ${person(who)} ${mine(item)}.` },
      { label: `Give to ${person(who)}`, text: `I give ${person(who)} ${mine(item)}.` },
    ]),
  ];
}
