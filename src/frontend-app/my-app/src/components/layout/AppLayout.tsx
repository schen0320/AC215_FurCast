// src/components/layout/AppLayout.tsx
// App shell: fixed sidebar on the left, the current route's page on the right (<Outlet />)
// In mock mode every page shows a notice that the data comes from fixtures, not the FurCast server

import { Outlet } from "react-router";
import Sidebar from "@/components/layout/Sidebar";
import { USE_MOCK } from "@/config/env";

export default function AppLayout() {
  return (
    <div className="flex h-screen overflow-hidden bg-white">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {USE_MOCK && (
          <p role="note" className="shrink-0 border-b border-amber-200 bg-amber-50 px-10 py-1.5 text-xs text-amber-900">
            Mock mode: data comes from fixtures in <code>src/mocks</code>, not from the FurCast server. Austin predictions are
            real Cloud Run outputs for one sample record; photo scores and breed results are labelled fixtures.
          </p>
        )}
        <div className="flex min-h-0 flex-1 overflow-hidden">
          <Outlet />
        </div>
      </div>
    </div>
  );
}
