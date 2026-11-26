import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { Overview } from './pages/Overview'
import { AssetExplorer } from './pages/AssetExplorer'
import { AssetDetail } from './pages/AssetDetail'
import { AssetStudio } from './pages/AssetStudio'
import { KnowledgeHub } from './pages/KnowledgeHub'
import { Copilot } from './pages/Copilot'
import { Maintenance } from './pages/Maintenance'
import { Integrations } from './pages/Integrations'
import { CadConverter } from './pages/CadConverter'
import { Settings } from './pages/Settings'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      retry: 1,
    },
    mutations: { retry: 0 },
  },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter basename="/app">
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<Overview />} />
            <Route path="assets" element={<AssetExplorer />} />
            <Route path="assets/:assetId" element={<AssetDetail />} />
            <Route path="asset-studio" element={<AssetStudio />} />
            <Route path="cad-converter" element={<CadConverter />} />
            <Route path="knowledge" element={<KnowledgeHub />} />
            <Route path="copilot" element={<Copilot />} />
            <Route path="maintenance" element={<Maintenance />} />
            <Route path="integrations" element={<Integrations />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
