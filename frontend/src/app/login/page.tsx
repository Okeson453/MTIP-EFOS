import { PageHeader } from "@/components/ui/states";
import { fetchPublicConfig } from "@/lib/api";
import { loadPage } from "@/lib/page-load";
import { LoginForm } from "@/components/auth/LoginForm";

export const dynamic = "force-dynamic";

export default async function LoginPage() {
  const loaded = await loadPage(() => fetchPublicConfig());
  return (
    <div className="mx-auto max-w-lg space-y-5">
      <PageHeader
        kicker="Auth"
        title="Operator Sign-In"
        detail="Login uses POST /api/v1/auth/login. TOTP is collected on privileged actions and MFA confirmation, not as a second login factor."
      />
      <p className="font-mono text-xs text-muted-foreground">
        MFA {loaded.data?.mfa_enrolled ? "enrolled" : "not enrolled"}
      </p>
      <LoginForm mfaEnrolled={Boolean(loaded.data?.mfa_enrolled)} />
    </div>
  );
}
