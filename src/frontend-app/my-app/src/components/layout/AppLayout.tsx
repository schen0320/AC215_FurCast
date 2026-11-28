// src/components/layout/AppLayout.tsx
// 外框：左侧栏固定，右边显示当前网址对应的页面
// 之前用 children 传页面；有了路由后改用 <Outlet />，由路由决定放哪个页面

import { Outlet } from "react-router";
import Sidebar from "@/components/layout/Sidebar";

export default function AppLayout() {
  return (
    <div className="flex h-screen overflow-hidden bg-white">
      <Sidebar />
      {/* 当前页面会渲染在这里 */}
      <Outlet />
    </div>
  );
}
