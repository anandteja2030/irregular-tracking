import { useEffect, useState } from "react";
import {
  HashRouter,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { AmbientField } from "./components/AmbientField";
import { CommandPalette } from "./components/CommandPalette";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { CommandRail } from "./components/CommandRail";
import { ApiHealthProvider } from "./app/ApiHealthProvider";
import { SessionProvider } from "./app/SessionProvider";
import { OverviewPage } from "./pages/OverviewPage";
import { VideoStudioPage } from "./pages/VideoStudioPage";
import { TrackExplorerPage } from "./pages/TrackExplorerPage";
import { AnomalyCenterPage } from "./pages/AnomalyCenterPage";
import { SceneIntelligencePage } from "./pages/SceneIntelligencePage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { SettingsPage } from "./pages/SettingsPage";
import { LocalVisionPage } from "./pages/LocalVisionPage";
import { NotFoundPage } from "./pages/NotFoundPage";

function ShellLayout() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => {
    setPaletteOpen(false);
    const workspace = document.querySelector<HTMLElement>(".workspace");
    // jsdom has no scrollTo; the shell must render there too.
    if (typeof workspace?.scrollTo === "function") workspace.scrollTo({ top: 0 });
  }, [pathname]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
        return;
      }
      if (event.key === "Escape") setPaletteOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <SessionProvider>
    <div className="app">
      <a className="skip-link" href="#workspace">
        Skip to workspace
      </a>
      <AmbientField />
      <Sidebar />
      <div className="shell">
        <TopBar onOpenPalette={() => setPaletteOpen(true)} />
        <CommandRail />
        <main className="workspace" id="workspace" tabIndex={-1}>
          <div className="workspace__inner" key={pathname}>
            <ErrorBoundary>
              <Outlet />
            </ErrorBoundary>
          </div>
        </main>
      </div>
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
    </SessionProvider>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<ShellLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/video-studio" element={<VideoStudioPage />} />
        <Route path="/tracks" element={<TrackExplorerPage />} />
        <Route path="/anomalies" element={<AnomalyCenterPage />} />
        <Route path="/scene" element={<SceneIntelligencePage />} />
        <Route path="/evaluation" element={<EvaluationPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/live" element={<LocalVisionPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

/**
 * The console ships as static files (GitHub Pages), which cannot answer a
 * react-router path with the app shell and a 200 status: any reload of
 * `/tracks` would land on a 404 document. Routing through the hash means every
 * surface, bookmark and reload is a request for the deploy root, which is
 * genuinely served with a 200. Old path-style links are forwarded onto their
 * hash route by `public/404.html`.
 */
export default function App() {
  return (
    <HashRouter>
      <ApiHealthProvider>
        <AppRoutes />
      </ApiHealthProvider>
    </HashRouter>
  );
}
