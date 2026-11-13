/**
 * Wraps text of unknown direction (a name or reason someone typed) before it
 * goes into a translated sentence, so it can't reorder the words around it.
 * Without this, an Arabic reason in an English sentence (or the other way
 * round) can pull the punctuation and numbers next to it out of place.
 *
 * The two invisible marks are Unicode's "first strong isolate" and "pop
 * directional isolate": the plain-text version of HTML's <bdi> element.
 */
export const isolate = (text: string) => `⁨${text}⁩`
