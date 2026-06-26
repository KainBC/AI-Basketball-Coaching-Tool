import { UserProfile } from "@clerk/nextjs";
import PageHeader from "@/components/layout/PageHeader";

export default function AccountPage() {
  return (
    <div>
      <PageHeader title="Account" />
      <UserProfile />
    </div>
  );
}
