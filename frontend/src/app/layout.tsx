import type { Metadata, Viewport } from "next";
import { Suspense } from "react";

import { AppHeader } from "@/components/app/AppHeader";
import { PreferencesProvider } from "@/components/providers/PreferencesProvider";
import { AuthProvider } from "@/lib/auth";
import { PREFS_SCRIPT } from "@/lib/prefs";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "text2video", template: "%s · text2video" },
  description: "Turn a topic or your notes into a narrated explainer video, made on your own Mac.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#eef1f8" },
    { media: "(prefers-color-scheme: dark)", color: "#060a13" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // data-* attributes are corrected by PREFS_SCRIPT before first paint (no theme flash)
    <html lang="en" data-theme="light" data-transparency="normal" data-motion="normal" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: PREFS_SCRIPT }} />
      </head>
      <body className="flex min-h-dvh flex-col antialiased">
        <a href="#main" className="sr-only-focusable fixed top-3 left-3 z-50 rounded-xl px-4 py-2 glass-strong">
          Skip to content
        </a>
        <PreferencesProvider>
          <AuthProvider>
            <Suspense fallback={<div className="h-[4.25rem]" />}>
              <AppHeader />
            </Suspense>
            {children}
          </AuthProvider>
        </PreferencesProvider>
      </body>
    </html>
  );
}
