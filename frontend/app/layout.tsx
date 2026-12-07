import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { AppSidebar } from "@/components/app-sidebar";
import { ThemeProvider } from "@/components/theme-provider";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { api, type Chat, type Stats } from "@/lib/api";
import { cn } from "@/lib/utils";
import "./globals.css";

const geist = Geist({ subsets: ["latin"], variable: "--font-sans" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "kubedex",
  description: "Ask questions about your own documents, receipts, schoolwork, and code.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // The sidebar's chat list lives here, so router.refresh() after a new message updates it.
  let chats: Chat[] = [];
  let stats: Stats | null = null;
  let error: string | null = null;
  try {
    [chats, stats] = await Promise.all([api<Chat[]>("/api/chats"), api<Stats>("/api/stats")]);
  } catch (e) {
    error = e instanceof Error ? e.message : String(e);
  }

  return (
    <html lang="en" suppressHydrationWarning className={cn("font-sans", geist.variable, geistMono.variable)}>
      <body className="antialiased">
        <ThemeProvider>
          <TooltipProvider>
            <SidebarProvider>
              <AppSidebar chats={chats} documents={stats?.documents ?? null} error={error} />
              <SidebarInset className="min-w-0">{children}</SidebarInset>
            </SidebarProvider>
            <Toaster position="top-center" />
          </TooltipProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
