/** What a scanner reads: the address on our label, or a bare tag. */
export function tagFrom(text: string): string {
  const clean = text.trim()
  const found = /\/a\/([^/?#\s]+)\/?(?:[?#].*)?$/.exec(clean)
  if (!found?.[1]) return clean
  try {
    return decodeURIComponent(found[1])
  } catch {
    return found[1]
  }
}

/** Widths of the bars on a drawn label. Decoration only: the QR code carries the data. */
export function bars(tag: string): number[] {
  return [...tag].flatMap((char) => {
    const code = char.codePointAt(0) ?? 0
    return [1 + (code % 3), 1 + ((code >> 2) % 3)]
  })
}
