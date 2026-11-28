// src/App.tsx
// 路由表：网址 → 显示哪个页面
//
// 第 10 步改动：<BrowserRouter> 换成 createBrowserRouter + <RouterProvider>
// 原因：New Intake 页面用 useBlocker 拦截“有未保存修改时离开”，
//       而 useBlocker 只能在这种“数据路由”写法下使用
// 路由结构和之前完全一样，只是从 JSX 写法换成了对象写法

import { createBrowserRouter, RouterProvider } from "react-router";
import AppLayout from "@/components/layout/AppLayout";
import DashboardPage from "@/pages/DashboardPage";
import NewIntakePage from "@/pages/NewIntakePage";
import PlaceholderPage from "@/pages/PlaceholderPage";

// 写在组件外面：路由表只需要创建一次
const router = createBrowserRouter([
  {
    // 布局路由：不写 path，只提供外框（侧边栏），子页面显示在 <Outlet /> 位置
    element: <AppLayout />,
    children: [
      { path: "/", element: <DashboardPage /> },
      { path: "/intake/new", element: <NewIntakePage /> },
      { path: "/animals", element: <PlaceholderPage title="Animals" /> },
      { path: "/monitoring", element: <PlaceholderPage title="Model Monitoring" /> },
      { path: "/shelter", element: <PlaceholderPage title="Shelter Profile" /> },
      { path: "*", element: <PlaceholderPage title="Page not found" /> },
    ],
  },
]);

function App() {
  return <RouterProvider router={router} />;
}

export default App;
