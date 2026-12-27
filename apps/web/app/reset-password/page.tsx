import { TokenForm } from "@/components/token-form";

export default function ResetPassword() {
  return <TokenForm title="Set a new password" path="/auth/reset-password" button="Save password" field="password" done="Password changed. You can sign in now." />;
}
