import { TokenForm } from "@/components/token-form";

export default function AcceptInvite() {
  return <TokenForm title="Join organization" path="/invitations/accept" button="Accept invitation" done="You have joined. Open the app and pick the organization." />;
}
