// src/App.tsx
// Route table: URL → page
//
// Uses createBrowserRouter + <RouterProvider> instead of <BrowserRouter>
// because the New Intake page uses useBlocker to stop navigation with unsaved changes,
//       and useBlocker only works with a data router
// The routes are declared as objects instead of JSX

import { createBrowserRouter, RouterProvider } from "react-router";
import AppLayout from "@/components/layout/AppLayout";
import DashboardPage from "@/pages/DashboardPage";
import NewIntakePage from "@/pages/NewIntakePage";
import MonitoringPage from "@/pages/MonitoringPage";
import ShelterPage from "@/pages/ShelterPage";
import EditIntakePage from "@/pages/EditIntakePage";
import PlaceholderPage from "@/pages/PlaceholderPage";
import LoginPage from "@/pages/LoginPage";
import LandingPage from "@/pages/LandingPage";
import RegisterPage from "@/pages/RegisterPage";
import InvitePage from "@/pages/InvitePage";
import WorkspacePage from "@/pages/WorkspacePage";

// Created outside the component so the router is built only once
const router = createBrowserRouter([
  { path: "/", element: <LandingPage /> },
  { path: "/register", element: <RegisterPage /> },
  { path: "/invite", element: <InvitePage /> },
  // Sign-in page: full screen, outside the app shell
  { path: "/login", element: <LoginPage /> },
  {
    // Layout route (no path): renders the shell (sidebar); child pages render in <Outlet />.
    // It sends signed-out users to /login first.
    element: <AppLayout />,
    children: [
      { path: "/dashboard", element: <DashboardPage /> },
      { path: "/intake/new", element: <NewIntakePage /> },
      { path: "/animals/:animalId/edit", element: <EditIntakePage /> },
      { path: "/monitoring", element: <MonitoringPage /> },
      { path: "/shelter", element: <ShelterPage /> },
      { path: "/workspace", element: <WorkspacePage /> },
      { path: "*", element: <PlaceholderPage title="Page not found" /> },
    ],
  },
]);

function App() {
  return <RouterProvider router={router} />;
}

export default App;
