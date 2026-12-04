import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { KnowledgeHub } from './pages/KnowledgeHub'
import { Copilot } from './pages/Copilot'
import { CadConverter } from './pages/CadConverter'
import { PhotoTo3D } from './pages/PhotoTo3D'
import { Hand3D } from './pages/Hand3D'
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
            <Route index element={<Navigate to="/cad-converter" replace />} />
            <Route path="cad-converter" element={<CadConverter />} />
            <Route path="photo-to-3d" element={<PhotoTo3D />} />
            <Route path="hand-3d" element={<Hand3D />} />
            <Route path="knowledge" element={<KnowledgeHub />} />
            <Route path="copilot" element={<Copilot />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/cad-converter" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
