"use client";
import { UserButton } from "@clerk/nextjs";

export default function TopBar() {
  return (
    <div className="flex justify-end items-center h-14 px-8 border-b border-border">
      <UserButton afterSignOutUrl="/" />
    </div>
  );
}
