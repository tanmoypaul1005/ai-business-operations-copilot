import { TokenForm } from "@/components/token-form";

export default function VerifyEmail() {
  return <TokenForm title="Verify email" path="/auth/verify-email" button="Verify my email" done="Email verified. You can sign in now." />;
}
