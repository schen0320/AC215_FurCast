// src/pages/LoginPage.tsx — staff sign-in (draft login, contract §3.3)
// Same look as the app: the sidebar's dark navy brand panel on the left, a white form with
// the shared inputs and teal primary button on the right. On success it returns to the page
// the user first asked for (?next=…).

import { useState, type FormEvent } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { Eye, EyeOff, LoaderCircle, LogIn, PawPrint } from "lucide-react";
import { ApiError, login } from "@/services/api";
import { setSession, useSession } from "@/lib/session";
import { USE_MOCK } from "@/config/env";
import { Field, inputClass } from "@/components/intake/formFields";

// Only allow in-app paths as the return target (no open redirect to another site)
function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/login") ? next : "/";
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
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<string[]>([]);

  if (session) return <Navigate to={next} replace />;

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
    <div className="flex min-h-screen bg-white">
      {/* ---------- Brand panel (matches the sidebar) ---------- */}
      <aside className="hidden w-[420px] shrink-0 flex-col justify-between bg-[#0F1A2B] px-10 py-10 text-slate-300 lg:flex">
        <div className="flex items-center gap-3">
          <div className="flex size-10 items-center justify-center rounded-xl bg-teal-500 text-white">
            <PawPrint className="size-5" />
          </div>
          <div>
            <div className="font-semibold text-white">Riverside Shelter</div>
            <div className="text-xs text-slate-400">Intake Portal</div>
          </div>
        </div>
        <div>
          <h2 className="text-2xl font-semibold leading-snug text-white">Help every animal find a home a little sooner.</h2>
          <p className="mt-3 text-sm text-slate-400">
            Intake, photo and breed suggestions, and adoption predictions for shelter staff. Staff make all final decisions.
          </p>
        </div>
        <p className="text-xs text-slate-500">FurCast · research prototype</p>
      </aside>

      {/* ---------- Form ---------- */}
      <main className="flex flex-1 flex-col">
        {USE_MOCK && (
          <p role="note" className="border-b border-amber-200 bg-amber-50 px-10 py-1.5 text-xs text-amber-900">
            Mock mode: sign-in is simulated in the browser. Any email address with any password works.
          </p>
        )}
        <div className="flex flex-1 items-center justify-center px-6 py-12">
          <div className="w-full max-w-sm">
            {/* Brand repeated for small screens, where the left panel is hidden */}
            <div className="mb-8 flex items-center gap-3 lg:hidden">
              <div className="flex size-10 items-center justify-center rounded-xl bg-teal-500 text-white">
                <PawPrint className="size-5" />
              </div>
              <div>
                <div className="font-semibold text-slate-900">Riverside Shelter</div>
                <div className="text-xs text-slate-500">Intake Portal</div>
              </div>
            </div>

            <h1 className="text-3xl font-bold tracking-tight text-slate-900">Sign in</h1>
            <p className="mt-1 text-slate-500">Use your shelter staff account.</p>

            <form className="mt-8 space-y-4" onSubmit={handleSubmit} noValidate>
              <Field label="Email" error={fieldErrors.includes("email") ? "Enter your email address." : undefined}>
                <input
                  type="email"
                  autoComplete="username"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@shelter.org"
                  aria-invalid={fieldErrors.includes("email")}
                  className={inputClass}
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
                    className={inputClass + " pr-10"}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    aria-pressed={showPassword}
                    className="absolute inset-y-0 right-0 flex items-center px-3 text-slate-400 hover:text-slate-700"
                  >
                    {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
              </Field>

              {error && (
                <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {submitting ? <LoaderCircle className="size-4 animate-spin" /> : <LogIn className="size-4" />}
                {submitting ? "Signing in…" : "Sign in"}
              </button>
            </form>

            <p className="mt-6 text-xs text-slate-400">Forgot your password? Ask your shelter administrator to reset it.</p>
          </div>
        </div>
      </main>
    </div>
  );
}
