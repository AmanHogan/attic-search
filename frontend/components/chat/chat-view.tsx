"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Composer } from "@/components/chat/composer";
import {
  AssistantMessage,
  StreamingAnswer,
  UserMessage,
} from "@/components/chat/message";
import { SourcePanel } from "@/components/chat/source-panel";
import { PageGlow } from "@/components/page-glow";
import { PageHero } from "@/components/page-hero";
import { SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import {
  api,
  type Chat,
  type ChatDetail,
  type ChatMessage,
  type SearchHit,
  streamChatMessage,
} from "@/lib/api";

const SUGGESTIONS = [
  "When was my last oil change?",
  "How much scholarship money did UTA give me?",
  "What projects did I write in C?",
  "Do I have any records of medical shots?",
];

/**
 * A conversation with the archive, laid out like a chat app.
 *
 * With no `chatId` this is a new chat: the first question creates it on the server, and
 * the page moves to the chat's own URL once the answer is in. Later questions are
 * follow-ups, which the server rewrites to stand alone before answering.
 */
export function ChatView({
  chatId,
  title,
  initialMessages,
}: {
  chatId: string | null;
  title: string | null;
  initialMessages: ChatMessage[];
}) {
  const router = useRouter();
  const [messages, setMessages] = useState(initialMessages);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  // While an answer streams in: the steps finished so far, and the text written so far.
  const [steps, setSteps] = useState<string[]>([]);
  const [partial, setPartial] = useState("");
  const [source, setSource] = useState<SearchHit | null>(null);
  const closeSource = useCallback(() => setSource(null), []);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, pending, steps, partial]);

  async function send(text: string) {
    const question = text.trim();
    if (!question || pending) return;
    setPending(question);
    setSteps([]);
    setPartial("");
    setDraft("");
    let id = chatId;
    try {
      id =
        id ??
        (await api<Chat>("/api/chats", { method: "POST", body: "{}" })).chat_id;
      const turn = await streamChatMessage(id, question, (event) => {
        if (event.type === "step") setSteps((current) => [...current, event.label]);
        else if (event.type === "token") setPartial((current) => current + event.text);
      });
      if (chatId) {
        setMessages((current) => [...current, turn.user, turn.assistant]);
        router.refresh(); // the sidebar's order and title
      } else {
        router.push(`/chat/${id}`);
        router.refresh();
      }
    } catch (e) {
      // The request can fail after the server already saved the answer (e.g. a proxy
      // timeout), so reload the chat and show whatever it holds before reporting an error.
      const saved = id
        ? await api<ChatDetail>(`/api/chats/${id}`).catch(() => null)
        : null;
      if (saved && saved.messages.length > messages.length) {
        if (chatId) setMessages(saved.messages);
        else router.push(`/chat/${id}`);
        router.refresh();
      } else {
        toast.error(e instanceof Error ? e.message : String(e));
        setDraft(question);
      }
    } finally {
      setPending(null);
    }
  }

  const empty = messages.length === 0 && !pending;

  return (
    // A row: the conversation, and beside it the source panel when one is open.
    <div className="relative flex h-svh overflow-clip">
      <div className="relative isolate flex min-w-0 flex-1 flex-col overflow-clip">
        <PageGlow />
        <SiteHeader title={title ?? undefined} />

        {empty ? (
          <div className="flex flex-1 flex-col items-center justify-center px-4 pb-[8vh]">
            <div className="w-full max-w-3xl space-y-6">
              <PageHero
                title="What do you want to find?"
                subtitle="Ask in plain English. Follow-up questions work too."
              />
              <Composer
                value={draft}
                onChange={setDraft}
                onSubmit={() => void send(draft)}
                busy={Boolean(pending)}
                placeholder="Ask about your documents, receipts, schoolwork, or code…"
                autoFocus
              />
              <div className="flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => (
                  <Button
                    key={s}
                    variant="outline"
                    size="lg"
                    className="rounded-full bg-background/60 px-4 font-normal backdrop-blur"
                    onClick={() => void send(s)}
                  >
                    {s}
                  </Button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <>
            <div className="flex-1 overflow-y-auto">
              <div className="mx-auto w-full max-w-3xl space-y-8 px-4 py-8">
                {messages.map((m) =>
                  m.role === "user" ? (
                    <UserMessage
                      key={m.message_id}
                      text={m.text}
                      standalone={m.standalone}
                    />
                  ) : (
                    <AssistantMessage
                      key={m.message_id}
                      text={m.text}
                      route={m.route}
                      note={m.note}
                      sql={m.sql}
                      rows={m.rows}
                      sources={m.sources}
                      openSourceId={source?.page_id}
                      onOpenSource={setSource}
                    />
                  ),
                )}
                {pending && (
                  <>
                    <UserMessage text={pending} />
                    <StreamingAnswer steps={steps} text={partial} />
                  </>
                )}
                <div ref={bottom} />
              </div>
            </div>
            <div className="mx-auto w-full max-w-3xl px-4 pb-4">
              <Composer
                value={draft}
                onChange={setDraft}
                onSubmit={() => void send(draft)}
                busy={Boolean(pending)}
                placeholder="Ask a follow-up…"
                autoFocus
              />
              <p className="mt-2 text-center text-xs text-muted-foreground">
                Answers come from a local model and can be wrong. Check the
                sources.
              </p>
            </div>
          </>
        )}
      </div>
      {source && <SourcePanel source={source} onClose={closeSource} />}
    </div>
  );
}
