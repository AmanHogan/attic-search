"use client";

import { ArrowUp } from "lucide-react";
import { useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

/**
 * The message box: grows with its text, Enter sends, Shift+Enter starts a new line.
 */
export function Composer({
  value,
  onChange,
  onSubmit,
  busy,
  placeholder,
  autoFocus = false,
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  busy: boolean;
  placeholder: string;
  autoFocus?: boolean;
}) {
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (autoFocus) box.current?.focus();
  }, [autoFocus]);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!busy && value.trim()) onSubmit();
      }}
      className="relative rounded-3xl border bg-background/85 shadow-sm backdrop-blur transition-colors focus-within:border-ring"
    >
      <Textarea
        ref={box}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            if (!busy && value.trim()) onSubmit();
          }
        }}
        placeholder={placeholder}
        rows={1}
        className="max-h-60 min-h-16 resize-none border-0 bg-transparent px-5 py-[1.1rem] pr-16 text-base shadow-none focus-visible:ring-0 md:text-base dark:bg-transparent"
      />
      <Button
        type="submit"
        size="icon-lg"
        disabled={busy || !value.trim()}
        className="absolute right-3 bottom-3 rounded-full [&_svg]:size-5"
        aria-label="Send"
      >
        <ArrowUp />
      </Button>
    </form>
  );
}
