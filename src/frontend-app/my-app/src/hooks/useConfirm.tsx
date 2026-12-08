// src/hooks/useConfirm.tsx
// Promise-based replacement for window.confirm that shows the app's ConfirmDialog:
//   const [confirm, confirmDialog] = useConfirm();
//   if (!(await confirm({ title: "Discard this draft?", confirmLabel: "Discard", danger: true }))) return;
//   ... render {confirmDialog} somewhere in the component.

import { useCallback, useState, type ReactNode } from "react";
import ConfirmDialog, { type ConfirmOptions } from "@/components/common/ConfirmDialog";

interface Pending extends ConfirmOptions {
  resolve: (ok: boolean) => void;
}

export function useConfirm(): [(options: ConfirmOptions) => Promise<boolean>, ReactNode] {
  const [pending, setPending] = useState<Pending | null>(null);

  const confirm = useCallback(
    (options: ConfirmOptions) => new Promise<boolean>((resolve) => setPending({ ...options, resolve })),
    [],
  );

  const settle = useCallback(
    (ok: boolean) => {
      pending?.resolve(ok);
      setPending(null);
    },
    [pending],
  );

  const element = pending ? <ConfirmDialog {...pending} onConfirm={() => settle(true)} onCancel={() => settle(false)} /> : null;
  return [confirm, element];
}
