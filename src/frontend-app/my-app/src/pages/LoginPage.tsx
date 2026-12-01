import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { Eye, EyeOff, LoaderCircle, LogIn } from "lucide-react";
import { ApiError, login, loginWithGoogle } from "@/services/api";
import { setSession, useSession } from "@/lib/session";
import { USE_MOCK } from "@/config/env";
import { Field } from "@/components/intake/formFields";
import AuthScreen, { authInput, authPrimary, authSecondary } from "@/components/auth/AuthScreen";

// Only allow in-app paths as the return target (no open redirect to another site)
function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\")
    && !next.startsWith("/login") && !next.startsWith("/register") ? next : "/dashboard";
}

export default function LoginPage() {
  const session = useSession();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const next = safeNext(params.get("next"));

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [googleSubmitting, setGoogleSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<string[]>([]);

  if (session) return <Navigate to={next} replace />;

  async function handleGoogle() {
    setGoogleSubmitting(true);
    setError(null);
    setFieldErrors([]);
    try {
      const result = await loginWithGoogle();
      if (result) {
        setSession(result);
        navigate(next, { replace: true });
      } else {
        navigate("/register", { replace: true });
      }
    } catch (error) {
      setError(error instanceof Error ? error.message : "Google sign-in could not finish.");
    } finally {
      setGoogleSubmitting(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const missing = [!email.trim() && "email", !password && "password"].filter(Boolean) as string[];
    setFieldErrors(missing);
    if (missing.length) {
      setError(null);
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const s = await login({ email: email.trim(), password });
      setSession(s);
      navigate(next, { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.code === "INVALID_CREDENTIALS") setError("That email and password don't match. Please try again.");
      else if (err instanceof ApiError && err.code === "VALIDATION_ERROR") {
        setFieldErrors(err.fields);
        setError(null);
      } else setError(err instanceof Error ? err.message : "Could not sign in. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthScreen>
      {USE_MOCK && (
        <p role="note" className="mb-4 rounded-lg bg-amber-300/10 p-2.5 text-xs text-amber-200">
          Mock mode uses simulated sign-in. Any email and password work.
        </p>
      )}
      <h1 className="text-[2.4rem] font-semibold leading-[1.05] tracking-[-0.05em]">Sign in</h1>
      <p className="mt-3 text-sm text-[#b8b3a8]">Use your shelter staff account.</p>

      <form className="mt-8 space-y-4" onSubmit={handleSubmit} noValidate>
        <Field label="Email" error={fieldErrors.includes("email") ? "Enter your email address." : undefined}>
          <input
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="name@shelter.org"
            aria-invalid={fieldErrors.includes("email")}
            className={authInput}
            autoFocus
          />
        </Field>
        <Field label="Password" error={fieldErrors.includes("password") ? "Enter your password." : undefined}>
          <div className="relative">
            <input
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={fieldErrors.includes("password")}
              className={authInput + " pr-10"}
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
              className="absolute inset-y-0 right-0 flex items-center px-3 text-[#b8b3a8] hover:text-white"
            >
              {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
            </button>
          </div>
        </Field>

        {error && (
          <p role="alert" className="rounded-xl bg-rose-400/10 px-3 py-2 text-sm text-rose-200">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting || googleSubmitting}
          className={authPrimary}
        >
          {submitting ? <LoaderCircle className="size-4 animate-spin" /> : <LogIn className="size-4" />}
          {submitting ? "Signing in…" : "Sign in"}
        </button>
      </form>

      {!USE_MOCK && (
        <button type="button" disabled={submitting || googleSubmitting} onClick={() => void handleGoogle()}
          className={authSecondary}>
          {googleSubmitting ? "Opening Google sign-in…" : "Continue with Google"}
        </button>
      )}

      <div className="mt-6 flex flex-wrap justify-between gap-3 text-sm">
        <Link to="/" className="text-[#b8b3a8] hover:underline">Back to FurCast</Link>
        {!USE_MOCK && <Link to="/register" className="font-semibold text-[#b6f1db] hover:underline">Create a workspace</Link>}
      </div>
    </AuthScreen>
  );
}
