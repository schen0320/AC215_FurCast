import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { LoaderCircle, Trash2 } from "lucide-react";
import { useSession } from "@/lib/session";
import { useApiQuery } from "@/hooks/useApiQuery";
import {
  createOrganizationForCurrentUser, deleteSharedDraft, listWorkspaces, listSharedDrafts, listWorkspaceMembers, inviteWorkspaceMember,
  removeWorkspaceMember, selectWorkspace,
} from "@/services/api";
import { USE_MOCK } from "@/config/env";
import { useConfirm } from "@/hooks/useConfirm";

const panel = "rounded-2xl border border-slate-200 bg-white p-5 sm:p-6";
const button = "rounded-lg bg-[#173f35] px-4 py-2 text-sm font-semibold text-white hover:bg-[#24594c] disabled:opacity-50";
const input = "min-w-0 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-2 focus:outline-teal-700";

export default function WorkspacePage() {
  const staff = useSession()?.staff;
  const active = staff?.workspaceId;
  const organizations = useApiQuery(listWorkspaces, "workspaces");
  return (
    <main className="flex-1 overflow-y-auto px-6 py-10 sm:px-10">
      <div className="mx-auto max-w-3xl space-y-6">
        <header>
          <h1 className="text-3xl font-semibold tracking-tight">Workspace</h1>
          <p className="mt-1 text-slate-600">{staff?.organizationName || "Staff workspace"}</p>
        </header>
        {USE_MOCK ? <p>Workspace collaboration is available when signed in with Firebase.</p> : <>
          {organizations.error && <p role="alert">{organizations.error.message}</p>}
          {(organizations.data?.length ?? 0) > 1 && (
            <label className="flex flex-wrap items-center gap-3 font-medium">
              Active workspace
              <select className={input} value={active} onChange={(event) => {
                selectWorkspace(event.target.value);
                window.location.reload();
              }}>
                {organizations.data?.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
              </select>
            </label>
          )}
          {active && active !== "legacy" && <Drafts />}
          {staff?.role === "Owner" && <Members />}
          {active === "legacy" && organizations.data && !organizations.data.some((option) => option.id === staff?.uid)
            && <CreateWorkspace />}
        </>}
      </div>
    </main>
  );
}

function CreateWorkspace() {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createOrganizationForCurrentUser(name.trim());
      window.location.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create workspace.");
      setBusy(false);
    }
  }

  return (
    <section className={panel}>
      <h2 className="text-lg font-semibold">Create an organization</h2>
      <p className="mt-2 text-sm text-slate-600">The organization has its own animal records and invite list. Your existing staff records stay in Staff workspace.</p>
      <form className="mt-4 flex flex-wrap items-end gap-2" onSubmit={create}>
        <label className="flex min-w-48 flex-1 flex-col gap-1 text-sm font-medium">
          Organization name
          <input className={input} required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <button className={button} disabled={busy}>Create workspace</button>
      </form>
      {error && <p className="mt-3 text-sm text-red-700" role="alert">{error}</p>}
    </section>
  );
}

function Drafts() {
  const drafts = useApiQuery(listSharedDrafts, "shared-drafts");
  const [confirm, confirmDialog] = useConfirm();
  const [deleting, setDeleting] = useState<string | null>(null);
  const [error, setError] = useState("");

  async function remove(id: string, name: string) {
    const ok = await confirm({
      title: `Delete the draft “${name}”?`,
      message: "It is removed for the whole team, together with its photos. This can't be undone.",
      confirmLabel: "Delete draft",
      danger: true,
    });
    if (!ok) return;
    setError("");
    // Remove the row right away; on an error, reload to bring it back
    const before = drafts.data ?? [];
    drafts.setData(before.filter((d) => d.intakeId !== id));
    setDeleting(id);
    try {
      await deleteSharedDraft(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete the draft.");
      drafts.reload(); // also reflects a draft a teammate deleted or published meanwhile
    } finally {
      setDeleting(null);
    }
  }

  return (
    <section className={panel}>
      {confirmDialog}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Shared intake drafts</h2>
        <Link className={button} to="/intake/new">New intake</Link>
      </div>
      {drafts.loading && <p role="status" className="mt-3 text-sm">Loading draft list…</p>}
      {drafts.error && <p role="alert" className="mt-3 text-sm text-red-700">{drafts.error.message}</p>}
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      {drafts.data?.length === 0 && <p className="mt-3 text-sm text-slate-600">Your workspace has no open drafts yet.</p>}
      <ul className="mt-2 divide-y divide-slate-100">
        {drafts.data?.map((draft) => (
          <li key={draft.intakeId} className="flex items-center justify-between gap-3 py-3">
            <div className="min-w-0">
              <Link to={`/intake/new?draft=${encodeURIComponent(draft.intakeId)}`} className="font-medium text-teal-800 hover:underline">
                {draft.name}
              </Link>
              <p className="mt-1 text-xs text-slate-600">{new Date(draft.updatedAt).toLocaleString()}{draft.updatedBy ? ` · ${draft.updatedBy}` : ""}</p>
            </div>
            <button
              type="button"
              onClick={() => remove(draft.intakeId, draft.name)}
              disabled={deleting !== null}
              aria-label={`Delete draft ${draft.name}`}
              title="Delete draft"
              className="shrink-0 rounded-md p-2 text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-40"
            >
              {deleting === draft.intakeId ? <LoaderCircle className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Members() {
  const members = useApiQuery(listWorkspaceMembers, "workspace-members");
  const [confirm, confirmDialog] = useConfirm();
  const [email, setEmail] = useState("");
  const [invitation, setInvitation] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    setInvitation("");
    try {
      const result = await inviteWorkspaceMember(email.trim());
      const fragment = new URLSearchParams({ workspace: result.workspaceId, code: result.code });
      setInvitation(`${window.location.origin}/invite#${fragment}`);
      setMessage("Invitation expires in seven days. Share this link privately with the invited staff member.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create invitation.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(uid: string, memberEmail: string) {
    const ok = await confirm({
      title: `Remove ${memberEmail}?`,
      message: "They lose access to this workspace's animals and drafts.",
      confirmLabel: "Remove member",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    setError("");
    try {
      await removeWorkspaceMember(uid);
      members.reload();
      setMessage("Member removed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove member.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={panel}>
      {confirmDialog}
      <h2 className="text-lg font-semibold">Members</h2>
      <form className="mt-4 flex flex-wrap items-end gap-2" onSubmit={create}>
        <label className="flex min-w-48 flex-1 flex-col gap-1 text-sm font-medium">
          Staff email
          <input type="email" className={input} required maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} />
        </label>
        <button className={button} disabled={busy}>Create invitation link</button>
      </form>
      {message && <p className="mt-3 text-sm text-slate-600" role="status">{message}</p>}
      {error && <p className="mt-3 text-sm text-red-700" role="alert">{error}</p>}
      {invitation && (
        <div className="mt-2 flex flex-wrap gap-2">
          <input readOnly aria-label="Invitation link" value={invitation} className={input + " flex-1"} onFocus={(event) => event.target.select()} />
          <button className={button} onClick={() => {
            void navigator.clipboard.writeText(invitation).then(
              () => setMessage("Invitation link copied."),
              () => setMessage("Select and copy the invitation link."),
            );
          }}>Copy link</button>
        </div>
      )}
      {members.error && <p className="mt-3 text-sm text-red-700" role="alert">{members.error.message}</p>}
      {members.data?.length === 0 && <p className="mt-3 text-sm text-slate-600">No invited staff have joined yet.</p>}
      <ul className="mt-3 divide-y divide-slate-100">
        {members.data?.map((member) => (
          <li key={member.uid} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
            <div><span className="font-medium">{member.email}</span><span className="ml-2 text-slate-500">{member.role}</span></div>
            <button className="text-red-700 hover:underline" disabled={busy} onClick={() => void remove(member.uid, member.email)}>Remove</button>
          </li>
        ))}
      </ul>
    </section>
  );
}
