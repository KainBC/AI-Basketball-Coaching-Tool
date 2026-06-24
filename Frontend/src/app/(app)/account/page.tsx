import { UserProfile } from "@clerk/nextjs";

export default function AccountPage() {
  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Account</h1>
      <UserProfile />
    </div>
  );
}
