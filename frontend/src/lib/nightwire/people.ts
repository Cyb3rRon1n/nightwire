// The people list read like the game's own notes: 'remembers Noa: "I ask somebody passing by…"', "this turn" (screen test 2027-01-02).
export function metLine(what: string, me: string): string {
  const met = /^(?:spoke to|met) (.+?) on their first night$/.exec(what);
  if (met) return met[1] === me ? "You met on your first night." : `Met ${met[1]} on their first night.`;
  const deed = /^remembers (.+?): "(.*)"$/.exec(what);
  if (!deed) return what.charAt(0).toUpperCase() + what.slice(1);
  return `${deed[1] === me ? "Remembers you" : `Remembers ${deed[1]}`}: “${deed[2].charAt(0).toUpperCase()}${deed[2].slice(1)}”`;
}

export function ago(turns: number): string {
  return turns === 0 ? "just now" : turns === 1 ? "one move ago" : `${turns} moves ago`;
}
