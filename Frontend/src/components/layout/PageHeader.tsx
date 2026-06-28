import Link from "next/link";

export default function PageHeader({ title }: { title: string }) {
  return (
    <div className="flex items-center justify-between mb-8">
      <h1 className="text-3xl font-light tracking-tight text-text">{title}</h1>
      <div className="flex items-center gap-6 text-muted text-sm">
        <span className="cursor-default select-none">Search My Videos</span>
        <Link href="/account" className="hover:text-accent transition-colors">My Account</Link>
      </div>
    </div>
  );
}
