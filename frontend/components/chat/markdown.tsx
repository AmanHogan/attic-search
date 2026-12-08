import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const CITE = "#cite-";

/**
 * Turns "[2]" into a link to source 2, for sources that exist. A markdown link such as
 * "[2](url)" is left alone.
 */
function linkCitations(text: string, count: number): string {
  return text.replace(/\[(\d+)\](?!\()/g, (marker, n: string) =>
    Number(n) >= 1 && Number(n) <= count ? `[${n}](${CITE}${n})` : marker,
  );
}

/**
 * An answer's text as formatted markdown (lists, bold, tables). Raw HTML is not rendered.
 * With `onCite`, each [n] becomes a small button that opens source n.
 */
export function Markdown({
  children,
  citations = 0,
  onCite,
}: {
  children: string;
  citations?: number;
  onCite?: (n: number) => void;
}) {
  const text = onCite ? linkCitations(children, citations) : children;
  return (
    <div className="space-y-3 text-base leading-7 [&>*:first-child]:mt-0">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: (props) => <p {...props} />,
          ul: (props) => <ul className="ml-5 list-disc space-y-1" {...props} />,
          ol: (props) => <ol className="ml-5 list-decimal space-y-1" {...props} />,
          h1: (props) => <h3 className="mt-4 text-base font-semibold" {...props} />,
          h2: (props) => <h3 className="mt-4 text-base font-semibold" {...props} />,
          h3: (props) => <h3 className="mt-4 text-base font-semibold" {...props} />,
          strong: (props) => <strong className="font-semibold" {...props} />,
          a: ({ href, children: label, ...props }) =>
            onCite && href?.startsWith(CITE) ? (
              <button
                type="button"
                onClick={() => onCite(Number(href.slice(CITE.length)))}
                className="mx-0.5 inline-flex h-5 min-w-5 -translate-y-px items-center justify-center rounded-md bg-muted px-1 align-middle text-xs font-medium text-muted-foreground transition-colors hover:bg-foreground hover:text-background"
                aria-label={`Open source ${href.slice(CITE.length)}`}
              >
                {href.slice(CITE.length)}
              </button>
            ) : (
              <a className="underline underline-offset-4" target="_blank" rel="noreferrer" href={href} {...props}>
                {label}
              </a>
            ),
          code: (props) => <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]" {...props} />,
          table: (props) => (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-sm" {...props} />
            </div>
          ),
          th: (props) => <th className="border-b px-2 py-1 text-left font-medium" {...props} />,
          td: (props) => <td className="border-b px-2 py-1" {...props} />,
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
