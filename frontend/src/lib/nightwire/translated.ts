// A browser's translator swaps each piece of text for a <font> element. React keeps writing to the old piece, so
// "health 40 of 100" and "Scene art on" never changed again, and removing one would throw (test 2027-01-02).
let installed = false;

export function keepTranslatedPagesLive() {
  if (installed) return;
  installed = true;
  const standIn = new WeakMap<Node, HTMLElement>(); // React's text -> the translator's element in its place
  const place = (text: Node, parent: Node | null) => {
    const font = standIn.get(text);
    return !text.parentNode && font && font.parentNode === parent ? font : null;
  };

  const texts = new MutationObserver((records) => {
    for (const { target } of records) {
      const font = standIn.get(target);
      if (!target.parentNode && font?.parentNode) font.replaceWith(target); // the translator does the new words by itself
    }
  });
  new MutationObserver((records) => {
    for (const r of records) {
      const font = [...r.addedNodes, r.previousSibling, r.nextSibling].find((n): n is HTMLElement => n?.nodeName === "FONT");
      if (!font) continue;
      for (const n of r.removedNodes) {
        if (n.nodeType !== Node.TEXT_NODE || n.parentNode) continue;
        standIn.set(n, font);
        texts.observe(n, { characterData: true });
      }
    }
  }).observe(document.body, { childList: true, subtree: true });

  const { removeChild, insertBefore } = Node.prototype;
  Node.prototype.removeChild = function <T extends Node>(this: Node, child: T): T {
    const font = place(child, this);
    if (!font) return removeChild.call(this, child) as T;
    removeChild.call(this, font);
    return child;
  };
  Node.prototype.insertBefore = function <T extends Node>(this: Node, node: T, before: Node | null): T {
    return insertBefore.call(this, node, (before && place(before, this)) ?? before) as T;
  };
}
