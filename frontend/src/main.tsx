import { lazy, StrictMode, Suspense, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Navigate, RouterProvider, useParams } from "react-router-dom";
import "@fontsource-variable/space-grotesk";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource-variable/jetbrains-mono";
import "./index.css";
import Landing from "./pages/Landing";
import Shell from "./components/Shell";
const Overview = lazy(() => import("./pages/Overview"));
const Receipts = lazy(() => import("./pages/Receipts"));
const ReceiptDetail = lazy(() => import("./pages/ReceiptDetail"));
const Autopsy = lazy(() => import("./pages/Autopsy"));
const Dna = lazy(() => import("./pages/Dna"));
const Recovery = lazy(() => import("./pages/Recovery"));
import { api } from "./lib/api";
import { useAsync } from "./lib/useAsync";
import { ErrorState, Loading } from "./components/ui";

/** Report links use /receipts/:sid; resolve the owning profile and redirect. */
function ReceiptRedirect() {
  const sid = Number(useParams().sid);
  const { data, error } = useAsync(() => api.submission(sid), [sid]);
  if (error) return <div className="p-8"><ErrorState error={error} /></div>;
  if (!data) return <div className="p-8"><Loading what="Finding receipt" /></div>;
  return <Navigate replace to={`/p/${data.profile_id}/receipts/${sid}`} />;
}

const L = (el: ReactNode) => <Suspense fallback={<Loading what="Loading view" />}>{el}</Suspense>;

const router = createBrowserRouter([
  { path: "/", element: <Landing /> },
  { path: "/receipts/:sid", element: <ReceiptRedirect /> },
  {
    path: "/p/:pid", element: <Shell />, children: [
      { index: true, element: L(<Overview />) },
      { path: "receipts", element: L(<Receipts />) },
      { path: "receipts/:sid", element: L(<ReceiptDetail />) },
      { path: "contests", element: L(<Autopsy />) },
      { path: "contests/:cid", element: L(<Autopsy />) },
      { path: "dna", element: L(<Dna />) },
      { path: "recovery", element: L(<Recovery />) },
    ],
  },
  { path: "*", element: <Navigate to="/" replace /> },
]);

createRoot(document.getElementById("root")!).render(<StrictMode><RouterProvider router={router} /></StrictMode>);
