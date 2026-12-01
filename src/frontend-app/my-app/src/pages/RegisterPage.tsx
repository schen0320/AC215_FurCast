import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { Mail } from "lucide-react";
import { Field } from "@/components/intake/formFields";
import AuthScreen, { authInput, authPrimary, authSecondary } from "@/components/auth/AuthScreen";
import { USE_MOCK } from "@/config/env";
import { setSession, useSession } from "@/lib/session";
import {
  ApiError, googleRegistrationEmail, loginWithGoogle, logout,
  registerGoogleOrganization, registerOrganization, resendRegistrationVerification,
} from "@/services/api";

function registrationError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  switch ((error as { code?: string })?.code) {
    case "auth/email-already-in-use":
      return "This email already has a Firebase account. Enter its password to continue.";
    case "auth/weak-password":
    case "auth/password-does-not-meet-requirements":
      return "Choose a stronger password that meets the Firebase password policy.";
    case "auth/invalid-credential":
    case "auth/wrong-password":
      return "That email and password do not match.";
    case "auth/too-many-requests":
      return "Too many attempts. Wait a moment and try again.";
    default:
      return "Registration could not continue. Please try again.";
  }
}

export default function RegisterPage() {
  const session = useSession();
  const navigate = useNavigate();
  const [existing, setExisting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [organization, setOrganization] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [googleEmail, setGoogleEmail] = useState(googleRegistrationEmail);
  const [googleBusy, setGoogleBusy] = useState(false);

  if (session) return <Navigate to="/dashboard" replace />;
  if (USE_MOCK) return <Navigate to="/login" replace />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!organization.trim()) {
      setError("Enter your organization name.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = googleEmail
        ? await registerGoogleOrganization(organization.trim())
        : await registerOrganization(email.trim(), password, organization.trim(), existing);
      if (result) {
        setSession(result);
        navigate("/dashboard", { replace: true });
      } else {
        setExisting(true);
        setNotice(existing
          ? "The email is still unverified. Open the verification link, then continue here."
          : "Check your inbox for the verification email. Open the link, then continue here.");
      }
    } catch (err) {
      if ((err as { code?: string })?.code === "auth/email-already-in-use") setExisting(true);
      setError(registrationError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleGoogle() {
    setGoogleBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await loginWithGoogle();
      if (result) {
        setSession(result);
        navigate("/dashboard", { replace: true });
      } else {
        setGoogleEmail(googleRegistrationEmail());
      }
    } catch (err) {
      setError(registrationError(err));
    } finally {
      setGoogleBusy(false);
    }
  }

  async function switchAccount() {
    setGoogleBusy(true);
    setError("");
    try {
      await logout();
      setGoogleEmail(null);
    } catch {
      setError("Could not sign out of Google. Try again.");
    } finally {
      setGoogleBusy(false);
    }
  }

  async function resend() {
    setBusy(true);
    setError("");
    try {
      await resendRegistrationVerification(email.trim(), password);
      setNotice("Check your inbox for the verification link. If you have already verified your email, continue below.");
    } catch (err) {
      setError(registrationError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthScreen>
      <h1 className="text-[2.4rem] font-semibold leading-[1.05] tracking-[-0.05em]">Create a shelter workspace</h1>
      <p className="mt-2 text-sm text-[#b8b3a8]">
        {googleEmail ? "Enter your organization’s name to open its workspace."
          : "Enter your organization’s name and verify your work email to open its workspace."}
      </p>
      <form className="mt-6 space-y-4" onSubmit={submit}>
        <Field label="Organization name">
          <input className={authInput} required maxLength={120} autoComplete="organization"
            value={organization} onChange={(event) => setOrganization(event.target.value)} />
        </Field>
        {googleEmail ? (
          <div className="break-words rounded-lg bg-white/[0.065] p-3 text-sm text-[#ddd8cd]">
            <p>Google account <span className="font-semibold">{googleEmail}</span></p>
            <button type="button" disabled={busy || googleBusy} onClick={() => void switchAccount()}
              className="mt-1 text-sm font-semibold text-[#b6f1db] hover:underline disabled:opacity-50">
              Use a different account
            </button>
          </div>
        ) : (
          <>
            <Field label="Work email">
              <input className={authInput} type="email" required autoComplete="email"
                value={email} onChange={(event) => {
                  setEmail(event.target.value);
                  setExisting(false);
                  setNotice("");
                  setError("");
                }} />
            </Field>
            <Field label="Password">
              <input className={authInput} type="password" required minLength={6}
                autoComplete={existing ? "current-password" : "new-password"}
                value={password} onChange={(event) => setPassword(event.target.value)} />
            </Field>
          </>
        )}
        {error && <p role="alert" className="rounded-lg bg-rose-400/10 p-3 text-sm text-rose-200">{error}</p>}
        {notice && <p role="status" className="rounded-lg bg-emerald-300/10 p-3 text-sm text-[#b6f1db]">{notice}</p>}
        <button type="submit" disabled={busy || googleBusy}
          className={authPrimary}>
          <Mail aria-hidden="true" className="size-4" />
          {busy ? "Please wait…" : googleEmail ? "Create workspace" : existing ? "Continue to workspace" : "Send verification email"}
        </button>
        {!googleEmail && existing && <button type="button" disabled={busy || googleBusy || !email || !password} onClick={() => void resend()}
          className="text-sm font-semibold text-[#b6f1db] hover:underline disabled:opacity-50">
          Resend verification email
        </button>}
      </form>
      {!googleEmail && (
        <button type="button" disabled={busy || googleBusy} onClick={() => void handleGoogle()}
          className={authSecondary}>
          {googleBusy ? "Opening Google sign-in…" : "Continue with Google"}
        </button>
      )}
      <p className="mt-6 text-sm text-[#b8b3a8]">
        Already have a workspace? <Link to="/login" className="font-semibold text-[#b6f1db] hover:underline">Sign in</Link>
      </p>
    </AuthScreen>
  );
}
