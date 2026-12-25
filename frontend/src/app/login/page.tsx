import { Suspense } from "react";
import { PageHeader } from "@/components/ui/states";
import { LoginForm } from "@/components/auth/LoginForm";

export const dynamic = "force-dynamic";

export default function LoginPage() {
  return (
    <div className="mx-auto max-w-lg space-y-5">
      <PageHeader
        kicker="Auth"
        title="Operator Sign-In"
        detail="Login uses POST /api/v1/auth/login. When TOTP is enrolled, login returns an MFA challenge that must be verified before a session is issued."
      />
      <Suspense fallback={null}>
        <LoginForm mfaEnrolled={false} />
      </Suspense>
    </div>
  );
}
