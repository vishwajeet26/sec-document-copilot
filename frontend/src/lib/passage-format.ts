// Turns stored chunk text into displayable blocks. Ingestion flattens SEC
// tables into " | "-separated rows (with "$" and "%" in cells of their own)
// and keeps page furniture such as page numbers and "Table of Contents".

export type TableRow = { label: string; values: string[]; header: boolean }

export type PassageBlock =
  | { kind: 'text'; text: string }
  | { kind: 'table'; title?: string; rows: TableRow[]; columns: number }

const PAGE_NOISE = /^(\d{1,3}|Table of Contents)$/i
const MARKDOWN_RULE = /^\|?[\s:|-]*-{3}[\s:|-]*$/

function isTableLine(line: string): boolean {
  return line.includes(' | ') || line.trimStart().startsWith('|')
}

function cleanTitle(line: string): string {
  return line.replace(/\s*:\s*\(\((.*?)\)\)\s*$/, ' ($1)').replace(/\(\((.*?)\)\)/g, '($1)').trim()
}

function parseRow(line: string, markdown: boolean): TableRow {
  let body = line
  if (markdown) body = body.trim().replace(/^\|/, '').replace(/\|$/, '')
  const [first = '', ...rest] = body.split('|')
  const label = first.trim()
  const values: string[] = []
  let pendingCurrency = false
  for (const raw of rest) {
    const cell = raw.trim()
    if (!cell) continue
    if (cell === '$') {
      pendingCurrency = true
    } else if (cell === '%' && values.length > 0) {
      values[values.length - 1] += '%'
    } else {
      values.push(pendingCurrency ? `$${cell}` : cell)
      pendingCurrency = false
    }
  }
  return { label, values, header: false }
}

// A figure is any number except a bare year, which appears in column headings.
const isFigure = (value: string) => /\d/.test(value) && !/^(19|20)\d{2}$/.test(value)

function buildTable(lines: string[], title: string | undefined, markdown: boolean): PassageBlock {
  const rows = lines
    .filter((line) => !MARKDOWN_RULE.test(line.trim()))
    .map((line) => parseRow(line, markdown))
    .filter((row) => row.label || row.values.length)
    .map((row, index) => ({
      ...row,
      // Headings hold no figures and either come first or have no row label.
      header: (index === 0 || row.label === '') && row.values.length > 0 && !row.values.some(isFigure),
    }))
  const columns = Math.max(0, ...rows.map((row) => row.values.length))
  return { kind: 'table', title, rows, columns }
}

export function parsePassage(text: string, { markdown = false } = {}): PassageBlock[] {
  const blocks: PassageBlock[] = []
  let prose: string[] = []
  let table: string[] = []
  let title: string | undefined

  const flushProse = () => {
    if (prose.length) blocks.push({ kind: 'text', text: prose.join('\n') })
    prose = []
  }
  const flushTable = () => {
    if (table.length) blocks.push(buildTable(table, title, markdown))
    table = []
    title = undefined
  }

  const lines = text.split('\n')
  lines.forEach((line, index) => {
    const trimmed = line.trim()
    if (!trimmed || PAGE_NOISE.test(trimmed)) return
    if (isTableLine(line)) {
      table.push(line)
      return
    }
    flushTable()
    // A sentence ending in "((units))" or ":" right before table rows is the table's title.
    const next = lines[index + 1]
    if (next !== undefined && isTableLine(next) && /(\(\(.*\)\)|:)\s*$/.test(trimmed)) {
      flushProse()
      title = cleanTitle(trimmed)
      return
    }
    prose.push(trimmed)
  })
  flushTable()
  flushProse()
  return blocks
}

// --- excerpt highlighting -------------------------------------------------

const QUOTES: Record<string, string> = { "'": "['‘’]", '’': "['‘’]", '"': '["“”]', '“': '["“”]', '”': '["“”]' }

function piecePattern(piece: string): string {
  return piece
    .split(/\s+/)
    .filter(Boolean)
    .map((word) =>
      word
        .replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
        .replace(/['’"“”]/g, (quote) => QUOTES[quote] ?? quote)
        .replace(/[–—-]/g, '[–—-]'),
    )
    .join('\\s+')
}

/** Character ranges of `text` covered by the excerpt (each piece of an elided "a ... b" excerpt). */
export function excerptRanges(text: string, excerpt: string): Array<[number, number]> {
  const ranges: Array<[number, number]> = []
  let from = 0
  for (const piece of excerpt.split(/\s*(?:\.\.\.|…)\s*/)) {
    if (piece.trim().length < 4) continue
    const pattern = new RegExp(piecePattern(piece), 'g')
    pattern.lastIndex = from
    const match = pattern.exec(text)
    if (!match) continue
    ranges.push([match.index, match.index + match[0].length])
    from = match.index + match[0].length
  }
  return ranges
}

/** A table row counts as quoted when the excerpt names its label and one of its values. */
export function rowIsQuoted(row: TableRow, excerpt: string): boolean {
  const flat = excerpt.replace(/\s+/g, ' ')
  return (
    row.label.length > 2 &&
    flat.includes(row.label) &&
    row.values.some((value) => flat.includes(value.replace(/^\$/, '')))
  )
}
