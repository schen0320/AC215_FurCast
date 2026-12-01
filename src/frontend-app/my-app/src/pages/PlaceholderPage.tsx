// src/pages/PlaceholderPage.tsx
// Placeholder for pages that are not built yet, so navigation never lands on a blank page

import { Link } from "react-router";

export default function PlaceholderPage({ title }: { title: string }) {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-3 bg-slate-50 text-center">
      <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
      <p className="text-slate-500">This page is coming soon.</p>
      {/* Link: in-app navigation without a full page reload (unlike <a>) */}
      <Link to="/dashboard" className="text-sm font-medium text-teal-700 underline underline-offset-2">
        Back to Dashboard
      </Link>
    </main>
  );
}
