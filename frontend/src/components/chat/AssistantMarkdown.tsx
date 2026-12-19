import type { ComponentProps } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import { CitationMarker } from '@/components/chat/CitationMarker'
import type { CitationPayload } from '@/lib/citations'
import { citationByIndex } from '@/lib/citations'

const MARKER = /\[(\d+)\]/g
const CITE_HREF = /^#cite-(\d+)$/

// Rendering the whole answer as one Markdown document keeps markers inline
// with their sentence; each [n] becomes a link the `a` renderer swaps for a chip.
function withCitationLinks(text: string): string {
  return text.replace(MARKER, (_, n: string) => `[${n}](#cite-${n})`)
}

function citeIndex(href: string | undefined): number | null {
  const match = href ? CITE_HREF.exec(href) : null
  return match ? Number(match[1]) : null
}

export function AssistantMarkdown({
  text,
  citations,
  onOpenCitation,
}: {
  text: string
  citations: CitationPayload[]
  onOpenCitation: (citation: CitationPayload) => void
}) {
  const components = {
    a: ({ href, children, ...props }: ComponentProps<'a'>) => {
      const index = citeIndex(href)
      if (index === null) {
        return (
          <a href={href} {...props}>
            {children}
          </a>
        )
      }
      return (
        <CitationMarker
          index={index}
          citation={citationByIndex(citations, index)}
          onOpen={onOpenCitation}
        />
      )
    },
  }

  return (
    <div className="text-[15px] leading-relaxed [&_p]:whitespace-pre-wrap [&_blockquote]:border-l-2 [&_blockquote]:pl-3 [&_blockquote]:text-foreground [&_strong]:font-semibold [&_em]:italic [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {withCitationLinks(text)}
      </ReactMarkdown>
    </div>
  )
}

export function AssistantMarkdownFragment({ text }: { text: string }) {
  const components = {
    a: ({ href, children, ...props }: ComponentProps<'a'>) => {
      const index = citeIndex(href)
      if (index === null) {
        return (
          <a href={href} {...props}>
            {children}
          </a>
        )
      }
      return <sup className="text-muted-foreground ml-0.5 text-[11px]">[{index}]</sup>
    },
  }

  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {withCitationLinks(text)}
    </ReactMarkdown>
  )
}
