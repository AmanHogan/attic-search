"use client";

import { FileText, MoreHorizontal, PanelLeftClose, PanelLeftOpen, Pencil, Search, SquarePen, Trash2 } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Logo } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { api, type Chat } from "@/lib/api";

const DAY = 24 * 60 * 60 * 1000;

/** Sort chats into date groups, newest group first, like a chat app's history. */
function groupByDate(chats: Chat[]): [string, Chat[]][] {
  const startOfToday = new Date();
  startOfToday.setHours(0, 0, 0, 0);
  const today = startOfToday.getTime();
  const groups: [string, (t: number) => boolean][] = [
    ["Today", (t) => t >= today],
    ["Yesterday", (t) => t >= today - DAY],
    ["Previous 7 days", (t) => t >= today - 7 * DAY],
    ["Previous 30 days", (t) => t >= today - 30 * DAY],
    ["Older", () => true],
  ];
  const out = new Map<string, Chat[]>();
  for (const chat of chats) {
    const t = new Date(chat.updated_at).getTime();
    const label = groups.find(([, test]) => test(t))![0];
    out.set(label, [...(out.get(label) ?? []), chat]);
  }
  return groups.map(([label]) => [label, out.get(label) ?? []] as [string, Chat[]]).filter(([, list]) => list.length);
}

/** The app's left sidebar: new chat, archive pages, and the chat history. */
export function AppSidebar({
  chats,
  documents,
  error,
}: {
  chats: Chat[];
  documents: number | null;
  error: string | null;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [renaming, setRenaming] = useState<Chat | null>(null);
  const [title, setTitle] = useState("");
  const [deleting, setDeleting] = useState<Chat | null>(null);
  const { state, toggleSidebar, isMobile } = useSidebar();
  const collapsed = state === "collapsed" && !isMobile;

  async function rename() {
    if (!renaming) return;
    try {
      await api(`/api/chats/${renaming.chat_id}`, { method: "PATCH", body: JSON.stringify({ title }) });
      setRenaming(null);
      router.refresh();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  }

  async function remove() {
    if (!deleting) return;
    const chat = deleting;
    setDeleting(null);
    try {
      await api(`/api/chats/${chat.chat_id}`, { method: "DELETE" });
      if (pathname === `/chat/${chat.chat_id}`) router.push("/");
      router.refresh();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <>
      <Sidebar collapsible="icon">
        <SidebarHeader>
          {collapsed ? (
            // Collapsed: just the logo, which turns into an "open" button on hover.
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  onClick={toggleSidebar}
                  aria-label="Open sidebar"
                  className="group/logo relative flex size-10 items-center justify-center rounded-lg hover:bg-sidebar-accent"
                >
                  <Logo className="transition-opacity group-hover/logo:opacity-0" />
                  <PanelLeftOpen className="absolute size-5 opacity-0 transition-opacity group-hover/logo:opacity-100" />
                </button>
              </TooltipTrigger>
              <TooltipContent side="right">Open sidebar</TooltipContent>
            </Tooltip>
          ) : (
            <div className="flex items-center justify-between gap-2 pt-1 pl-1">
              <Link href="/" className="flex min-w-0 items-center gap-2.5">
                <Logo />
                <span className="truncate text-lg font-semibold tracking-tight">kubedex</span>
              </Link>
              <button
                onClick={toggleSidebar}
                aria-label="Close sidebar"
                className="flex size-9 shrink-0 items-center justify-center rounded-lg text-sidebar-foreground/70 hover:bg-sidebar-accent hover:text-sidebar-foreground"
              >
                <PanelLeftClose className="size-5" />
              </button>
            </div>
          )}
          <SidebarMenu className="mt-2">
            <SidebarMenuItem>
              <SidebarMenuButton asChild tooltip="New chat">
                <Link href="/">
                  <SquarePen />
                  <span>New chat</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
            <SidebarMenuItem>
              <SidebarMenuButton asChild isActive={pathname.startsWith("/documents")} tooltip="Documents">
                <Link href="/documents">
                  <FileText />
                  <span>Documents</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
            <SidebarMenuItem>
              <SidebarMenuButton asChild isActive={pathname.startsWith("/search")} tooltip="Search">
                <Link href="/search">
                  <Search />
                  <span>Search</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent>
          {error && !collapsed && (
            <p className="px-4 py-2 text-xs text-sidebar-foreground/60">
              Can’t reach the API. Start it with <code>uv run attic serve</code>.
            </p>
          )}
          {groupByDate(chats).map(([label, list]) => (
            <SidebarGroup key={label} className="group-data-[collapsible=icon]:hidden">
              <SidebarGroupLabel>{label}</SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {list.map((chat) => (
                    <SidebarMenuItem key={chat.chat_id}>
                      <SidebarMenuButton asChild isActive={pathname === `/chat/${chat.chat_id}`}>
                        <Link href={`/chat/${chat.chat_id}`} title={chat.title}>
                          <span>{chat.title}</span>
                        </Link>
                      </SidebarMenuButton>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <SidebarMenuAction showOnHover aria-label={`Options for ${chat.title}`}>
                            <MoreHorizontal />
                          </SidebarMenuAction>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent side="right" align="start">
                          <DropdownMenuItem
                            onSelect={() => {
                              setTitle(chat.title);
                              setRenaming(chat);
                            }}
                          >
                            <Pencil /> Rename
                          </DropdownMenuItem>
                          <DropdownMenuSeparator />
                          <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(chat)}>
                            <Trash2 /> Delete
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </SidebarMenuItem>
                  ))}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>
          ))}
        </SidebarContent>

        <SidebarFooter>
          <SidebarMenu>
            <SidebarMenuItem>
              <ThemeToggle />
            </SidebarMenuItem>
          </SidebarMenu>
          {documents !== null && !collapsed && (
            <p className="px-2.5 pb-1 text-xs text-sidebar-foreground/50">{documents.toLocaleString()} documents</p>
          )}
        </SidebarFooter>
        <SidebarRail />
      </Sidebar>

      <Dialog open={renaming !== null} onOpenChange={(open) => !open && setRenaming(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename chat</DialogTitle>
            <DialogDescription>Give this chat a name you’ll recognize in the sidebar.</DialogDescription>
          </DialogHeader>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void rename();
            }}
          >
            <Input value={title} onChange={(e) => setTitle(e.target.value)} autoFocus />
            <DialogFooter className="mt-4">
              <Button type="button" variant="outline" onClick={() => setRenaming(null)}>
                Cancel
              </Button>
              <Button type="submit">Save</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <AlertDialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete chat?</AlertDialogTitle>
            <AlertDialogDescription>
              “{deleting?.title}” and its messages will be removed. Your documents are not affected.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={() => void remove()}>
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
