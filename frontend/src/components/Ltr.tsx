import type { ReactNode } from 'react'

/**
 * Text that must read left to right in Arabic too: a sign before a number,
 * a phone number, a PO number. Setting dir="ltr" on the cell itself would
 * also move the text to the left edge, away from its right-aligned heading;
 * an inline span keeps the order and leaves the alignment to the page.
 *
 * For text that may be either language (names, addresses), use <bdi> instead:
 * it works out the direction from the text itself.
 */
export function Ltr({ children }: { children: ReactNode }) {
  return <span dir="ltr">{children}</span>
}
