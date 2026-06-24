import Link from "next/link";
import { SignInButton, SignedIn, SignedOut } from "@clerk/nextjs";

export default function LandingPage() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center gap-6 bg-gray-900 text-white">
      <h1 className="text-5xl font-bold">🏀 Basketball Drawer</h1>
      <p className="text-gray-400 text-lg">AI-powered top-down play visualizer for coaching staff.</p>
      <SignedOut>
        <SignInButton mode="modal">
          <button className="px-6 py-3 bg-indigo-600 rounded-xl font-semibold hover:bg-indigo-700 transition">
            Sign in to get started
          </button>
        </SignInButton>
      </SignedOut>
      <SignedIn>
        <Link href="/dashboard" className="px-6 py-3 bg-indigo-600 rounded-xl font-semibold hover:bg-indigo-700 transition">
          Go to Dashboard →
        </Link>
      </SignedIn>
    </div>
  );
}
