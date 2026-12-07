import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** An answer's text as formatted markdown (lists, bold, tables). Raw HTML is not rendered. */
export function Markdown({ children }: { children: string }) {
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
          a: (props) => <a className="underline underline-offset-4" target="_blank" rel="noreferrer" {...props} />,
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
        {children}
      </ReactMarkdown>
    </div>
  );
}
