import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router";
import AuthScreen, { authInput, authPrimary, authSecondary } from "@/components/auth/AuthScreen";
import {
  acceptWorkspaceInvitation, createInviteAccount, currentInviteEmail, logout, signInForInvite, signInWithGoogleForInvite,
} from "@/services/api";
import { USE_MOCK } from "@/config/env";

export default function InvitePage() {
  const { hash } = useLocation();
  const params = new URLSearchParams(hash.slice(1));
  const workspace = params.get("workspace");
  const code = params.get("code");
  const [account, setAccount] = useState(() => {
    try { return USE_MOCK ? null : currentInviteEmail(); } catch { return null; }
  });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function attempt(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try { await task(); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not continue."); }
    finally { setBusy(false); }
  }

  function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void attempt(async () => {
      try { setAccount(await signInForInvite(email.trim(), password)); }
      catch { throw new Error("Could not sign in. Check your credentials or create an account below."); }
    });
  }

  const valid = workspace && code && /^[A-Za-z0-9_-]{1,128}$/.test(workspace) && /^[a-f0-9]{32}$/.test(code);
  return (
    <AuthScreen>
      <h1 className="text-3xl font-semibold tracking-tight">Join a workspace</h1>
      {!valid || USE_MOCK ? <p className="mt-3 text-sm">This invitation link is unavailable. Ask the workspace owner for a new link.</p> : (
        <>
          <p className="mt-3 text-sm text-[#b8b3a8]">Sign in with the verified email the workspace owner invited.</p>
          {account ? (
            <div className="mt-5 space-y-3">
              <p className="break-words text-sm">Signed in as {account}</p>
              <button className={authPrimary} disabled={busy} onClick={() => void attempt(async () => {
                await acceptWorkspaceInvitation(workspace, code);
                window.location.replace("/dashboard");
              })}>Accept invitation</button>
              <button className={authSecondary} disabled={busy} onClick={() => void attempt(async () => {
                await logout();
                setAccount(null);
              })}>Use another account</button>
            </div>
          ) : (
            <form className="mt-5 space-y-3" onSubmit={signIn}>
              <label className="block text-sm">Email
                <input className={authInput} type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
              </label>
              <label className="block text-sm">Password
                <input className={authInput} type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
              </label>
              <button className={authPrimary} disabled={busy}>Sign in</button>
              <button type="button" className={authSecondary} disabled={busy} onClick={() => void attempt(async () => {
                setAccount(await signInWithGoogleForInvite());
              })}>Continue with Google</button>
              <button type="button" className={authSecondary} disabled={busy || !email || password.length < 6} onClick={() => void attempt(async () => {
                setAccount(await createInviteAccount(email.trim(), password));
                setNotice("Open the verification email, then return here to accept the invitation.");
              })}>Create an email account</button>
            </form>
          )}
          {notice && <p role="status" className="mt-3 text-sm text-teal-200">{notice}</p>}
          {error && <p role="alert" className="mt-3 text-sm text-rose-200">{error}</p>}
        </>
      )}
      <Link to="/" className="mt-5 inline-block text-sm text-[#b6f1db] hover:underline">Back to FurCast</Link>
    </AuthScreen>
  );
}
