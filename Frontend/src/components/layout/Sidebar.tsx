"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { UserButton, useUser } from "@clerk/nextjs";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/games/upload", label: "Upload" },
  { href: "/team/settings", label: "Teams" },
];

const DISABLED = ["Reports", "Explore"];

export default function Sidebar() {
  const pathname = usePathname();
  const { user } = useUser();
  const name = user?.firstName ?? "User";

  return (
    <aside className="flex flex-col w-56 shrink-0 h-screen border-r border-border bg-surface px-3 py-5">
      <div className="flex flex-col items-center gap-2 mb-8">
        <div className="w-12 h-12 rounded-full border-2 border-accent flex items-center justify-center text-2xl">🏀</div>
        <span className="text-xs text-muted">Welcome, {name}</span>
      </div>
      <nav className="flex-1 space-y-1">
        {NAV.map(({ href, label }) => (
          <Link
            key={href}
            href={href}
            className={`block px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
              pathname.startsWith(href)
                ? "bg-surface-2 text-text"
                : "text-muted hover:text-text hover:bg-surface-2/60"
            }`}
          >
            {label}
          </Link>
        ))}
        {DISABLED.map((label) => (
          <div
            key={label}
            className="flex items-center justify-between px-3 py-2 rounded-lg text-sm font-medium text-subtle cursor-not-allowed select-none"
            aria-disabled="true"
          >
            {label}
            <span className="text-[10px] uppercase tracking-wide text-subtle/70 border border-border rounded px-1">Soon</span>
          </div>
        ))}
      </nav>
      <div className="px-2 pt-4 border-t border-border">
        <UserButton afterSignOutUrl="/" />
      </div>
    </aside>
  );
}
