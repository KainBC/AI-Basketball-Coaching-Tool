"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { UserButton } from "@clerk/nextjs";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "⬛" },
  { href: "/games/upload", label: "Upload", icon: "⬆" },
  { href: "/team/settings", label: "Team", icon: "👥" },
];

export default function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="flex flex-col w-56 shrink-0 h-screen border-r border-gray-200 bg-white px-3 py-4">
      <div className="mb-8 px-2 font-bold text-lg tracking-tight">🏀 B-Drawer</div>
      <nav className="flex-1 space-y-1">
        {NAV.map(({ href, label, icon }) => (
          <Link
            key={href}
            href={href}
            className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
              pathname.startsWith(href)
                ? "bg-indigo-50 text-indigo-700"
                : "text-gray-600 hover:bg-gray-50"
            }`}
          >
            <span>{icon}</span>
            {label}
          </Link>
        ))}
      </nav>
      <div className="px-2 pt-4 border-t border-gray-100">
        <UserButton afterSignOutUrl="/" />
      </div>
    </aside>
  );
}
