import { Fragment, useMemo } from 'react'

import {
  excerptRanges,
  type PassageBlock,
  parsePassage,
  rowIsQuoted,
} from '@/lib/passage-format'
import { cn } from '@/lib/utils'

function HighlightedText({ text, excerpt }: { text: string; excerpt?: string }) {
  const ranges = excerpt ? excerptRanges(text, excerpt) : []
  if (!ranges.length) return <>{text}</>
  const parts = []
  let cursor = 0
  ranges.forEach(([start, end], index) => {
    if (start > cursor) parts.push(<Fragment key={`t${index}`}>{text.slice(cursor, start)}</Fragment>)
    parts.push(
      <mark
        key={`m${index}`}
        data-quoted
        className="text-foreground decoration-foreground/40 rounded-sm bg-foreground/[0.07] px-0.5 underline underline-offset-[3px]"
      >
        {text.slice(start, end)}
      </mark>,
    )
    cursor = end
  })
  if (cursor < text.length) parts.push(<Fragment key="rest">{text.slice(cursor)}</Fragment>)
  return <>{parts}</>
}

function PassageTable({
  block,
  excerpt,
}: {
  block: Extract<PassageBlock, { kind: 'table' }>
  excerpt?: string
}) {
  return (
    <div className="space-y-1.5">
      {block.title ? <p className="text-foreground text-[12px] font-medium">{block.title}</p> : null}
      <div className="overflow-x-auto rounded-md border">
        <table className="w-full border-collapse text-[12px] tabular-nums">
          <tbody>
            {block.rows.map((row, index) => {
              const padding = block.columns - row.values.length
              const quoted = excerpt ? rowIsQuoted(row, excerpt) : false
              return (
                <tr
                  key={index}
                  data-quoted={quoted || undefined}
                  className={cn(
                    'border-b last:border-b-0',
                    row.header && 'bg-muted/60 text-muted-foreground font-medium',
                    quoted && 'bg-foreground/[0.07] text-foreground font-medium',
                  )}
                >
                  <td
                    className={cn('min-w-36 py-1.5 pr-3 pl-2.5 text-left', !row.values.length && 'font-medium')}
                    colSpan={row.values.length ? 1 : block.columns + 1}
                  >
                    {row.label}
                  </td>
                  {row.header && row.values.length === 1 && block.columns > 1 ? (
                    // A lone heading such as "Year Ended December 31," spans the value columns.
                    <td colSpan={block.columns} className="py-1.5 pr-2.5 pl-3 text-right">
                      {row.values[0]}
                    </td>
                  ) : (
                    <>
                      {row.values.length && padding > 0 ? <td colSpan={padding} /> : null}
                      {row.values.map((value, cell) => (
                        <td
                          key={cell}
                          className={cn(
                            'w-px py-1.5 pr-2.5 pl-4 text-right',
                            row.header ? 'min-w-28 align-bottom text-[11px] leading-snug' : 'whitespace-nowrap',
                          )}
                        >
                          {value}
                        </td>
                      ))}
                    </>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/** Readable rendering of a chunk: real tables, paragraphs, and the cited excerpt highlighted. */
export function PassageView({
  text,
  excerpt,
  markdown = false,
}: {
  text: string
  excerpt?: string
  markdown?: boolean
}) {
  const blocks = useMemo(() => parsePassage(text, { markdown }), [text, markdown])
  return (
    <div className="space-y-3">
      {blocks.map((block, index) =>
        block.kind === 'table' ? (
          <PassageTable key={index} block={block} excerpt={excerpt} />
        ) : (
          // One text node (lines joined by blank lines) so an excerpt spanning lines is highlighted whole.
          <p key={index} className="whitespace-pre-line">
            <HighlightedText text={block.text.replace(/\n/g, '\n\n')} excerpt={excerpt} />
          </p>
        ),
      )}
    </div>
  )
}
