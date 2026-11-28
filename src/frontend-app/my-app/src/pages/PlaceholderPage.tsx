// src/pages/PlaceholderPage.tsx
// 还没做的页面先用这个占位，侧边栏点过去不会是一片空白

import { Link } from "react-router";

export default function PlaceholderPage({ title }: { title: string }) {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-3 bg-slate-50 text-center">
      <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
      <p className="text-slate-500">This page is coming soon.</p>
      {/* Link：站内跳转用它，不用 <a>，不会整页刷新 */}
      <Link to="/" className="text-sm font-medium text-teal-700 underline underline-offset-2">
        Back to Dashboard
      </Link>
    </main>
  );
}
