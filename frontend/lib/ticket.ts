/** What the kitchen ticket says about an order. */

const REMOVAL = /^(ללא|בלי|no |without )/i;

/** "- no onion" for a removal, "+ tahini" for an addition. */
export function modifierLine(name: string): string {
  return `${REMOVAL.test(name.trim()) ? "-" : "+"} ${name.trim()}`;
}

export function itemCount(lines: { quantity: number }[]): number {
  return lines.reduce((sum, line) => sum + line.quantity, 0);
}
