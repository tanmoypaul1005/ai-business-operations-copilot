import { TokenForm } from "@/components/token-form";

export default function ForgotPassword() {
  return <TokenForm title="Forgot password" path="/auth/forgot-password" button="Send reset link" field="email" withToken={false} done="If that account exists, a reset link has been sent." />;
}
