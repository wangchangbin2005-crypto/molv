export type TextPart = {text: string; changed: boolean}

// Keep Latin words and quantities intact while allowing character-level Chinese edits.
function tokens(text: string) {
  return text.match(/[A-Za-z0-9]+|\s+|[^\s]/gu) ?? []
}

export function clauseDiff(before: string, after: string) {
  const left = tokens(before)
  const right = tokens(after)
  const original: TextPart[] = []
  const proposed: TextPart[] = []
  function append(parts: TextPart[], text: string, changed: boolean) {
    if (!text) return
    const previous = parts.at(-1)
    if (previous?.changed === changed) previous.text += text
    else parts.push({text, changed})
  }
  let start = 0, endA = left.length, endB = right.length
  while (start < endA && start < endB && left[start] === right[start]) start++
  while (endA > start && endB > start && left[endA - 1] === right[endB - 1]) { endA--; endB-- }
  const head = left.slice(0, start).join('')
  append(original, head, false)
  append(proposed, head, false)
  const height = endA - start, width = endB - start, stride = width + 1
  // Bound memory for unusually long imported paragraphs.
  if (height && width && height * width <= 400_000) {
    const lengths = new Uint32Array((height + 1) * stride)
    for (let i = height - 1; i >= 0; i--) {
      for (let j = width - 1; j >= 0; j--) {
        const pos = i * stride + j
        lengths[pos] = left[start + i] === right[start + j]
          ? 1 + lengths[pos + stride + 1] : Math.max(lengths[pos + stride], lengths[pos + 1])
      }
    }
    let i = 0, j = 0
    while (i < height || j < width) {
      const pos = i * stride + j
      if (i < height && j < width && left[start + i] === right[start + j]) {
        append(original, left[start + i++], false)
        append(proposed, right[start + j++], false)
      } else if (i < height && (j === width || lengths[pos + stride] >= lengths[pos + 1])) {
        append(original, left[start + i++], true)
      } else append(proposed, right[start + j++], true)
    }
  } else {
    append(original, left.slice(start, endA).join(''), true)
    append(proposed, right.slice(start, endB).join(''), true)
  }
  const tail = left.slice(endA).join('')
  append(original, tail, false)
  append(proposed, tail, false)
  return {original, proposed}
}
