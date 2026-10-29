"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { GlassButton, IconSparkles, ThemeToggle } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/cn";

const NAV = [
  { href: "/create", label: "Create" },
  { href: "/library", label: "Library" },
  { href: "/dashboard", label: "Dashboard" },
];

function initials(name: string) {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase())
      .join("") || "?"
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  if (!user) return null;
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={`Account menu for ${user.name || user.email}`}
        className="flex size-10 items-center justify-center overflow-hidden rounded-2xl text-sm font-semibold glass focus-ring"
      >
        {user.avatar_url ? (
          // eslint-disable-next-line @next/next/no-img-element -- Google avatar, external
          <img src={user.avatar_url} alt="" className="size-full object-cover" referrerPolicy="no-referrer" />
        ) : (
          initials(user.name || user.email)
        )}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-40 mt-2 w-60 rounded-2xl p-2 glass-strong">
          <div className="px-3 py-2">
            <p className="truncate text-sm font-medium">{user.name}</p>
            <p className="truncate text-xs text-muted">{user.email}</p>
          </div>
          <Link
            role="menuitem"
            href="/settings"
            onClick={() => setOpen(false)}
            className="block rounded-xl px-3 py-2 text-sm focus-ring hover:bg-[var(--glass)]"
          >
            Settings
          </Link>
          <button
            role="menuitem"
            type="button"
            onClick={async () => {
              setOpen(false);
              await logout();
              router.push("/login");
            }}
            className="block w-full rounded-xl px-3 py-2 text-left text-sm focus-ring hover:bg-[var(--glass)]"
          >
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

export function AppHeader() {
  const { status } = useAuth();
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-30 px-3 pt-3">
      <div className="mx-auto flex max-w-6xl items-center gap-3 rounded-2xl px-3 py-2 glass sm:px-4">
        <Link href="/" className="flex items-center gap-2 rounded-xl font-semibold tracking-tight focus-ring">
          <span className="flex size-8 items-center justify-center rounded-xl bg-accent text-accent-fg">
            <IconSparkles size={16} />
          </span>
          <span className="hidden sm:inline">text2video</span>
        </Link>
        {status === "signed-in" && (
          <nav aria-label="Main" className="flex min-w-0 flex-1 gap-1 overflow-x-auto">
            {NAV.map((n) => {
              const active = pathname === n.href || pathname.startsWith(n.href + "/");
              return (
                <Link
                  key={n.href}
                  href={n.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "shrink-0 rounded-xl px-3 py-1.5 text-sm font-medium focus-ring",
                    active ? "text-fg glass-strong" : "text-muted hover:text-fg",
                  )}
                >
                  {n.label}
                </Link>
              );
            })}
          </nav>
        )}
        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          {status === "signed-in" && <UserMenu />}
          {status === "signed-out" && (
            <>
              <GlassButton href="/login" variant="ghost" size="sm">
                Sign in
              </GlassButton>
              <GlassButton href="/signup" size="sm">
                Get started
              </GlassButton>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
