// src/App.tsx
// Routes. createBrowserRouter (data router) is needed for useBlocker on the intake page.

import { createBrowserRouter, RouterProvider } from "react-router";
import AppLayout from "@/components/layout/AppLayout";
import AnimalListPage from "@/pages/AnimalListPage";
import AnimalDetailPage from "@/pages/AnimalDetailPage";
import NewIntakePage from "@/pages/NewIntakePage";
import ModelsPage from "@/pages/ModelsPage";
import PlaceholderPage from "@/pages/PlaceholderPage";

const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      // key: both routes use the same page component; keep their state separate
      { path: "/", element: <AnimalListPage key="dashboard" title="Animals in Care" /> },
      { path: "/animals", element: <AnimalListPage key="animals" title="All Animals" showStatusFilter /> },
      { path: "/animals/:animalId", element: <AnimalDetailPage /> },
      { path: "/intake/new", element: <NewIntakePage /> },
      { path: "/models", element: <ModelsPage /> },
      { path: "/shelter", element: <PlaceholderPage title="Shelter Profile" /> },
      { path: "*", element: <PlaceholderPage title="Page not found" /> },
    ],
  },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
