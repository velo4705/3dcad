import { create } from 'zustand'

interface AppState {
  /** Last asset the user opened — used to seed context across the demo. */
  selectedAssetId: string | null
  selectedComponentId: string | null
  sidebarOpen: boolean
  conversionProgress: { stage: string; percent: number; message: string } | null
  setConversionProgress: (
    progress: { stage: string; percent: number; message: string } | null,
  ) => void
  setSelectedAssetId: (id: string | null) => void
  setSelectedComponentId: (id: string | null) => void
  toggleSidebar: () => void
  setSidebarOpen: (open: boolean) => void
  clearSelection: () => void
}

export const useAppStore = create<AppState>((set) => ({
  selectedAssetId: null,
  selectedComponentId: null,
  sidebarOpen: true,
  conversionProgress: null,

  setConversionProgress: (conversionProgress) => set({ conversionProgress }),

  setSelectedAssetId: (id) =>
    set((state) => ({
      selectedAssetId: id,
      // A component belongs to one asset; drop a stale selection when the asset changes.
      selectedComponentId: id === state.selectedAssetId ? state.selectedComponentId : null,
    })),

  setSelectedComponentId: (id) => set({ selectedComponentId: id }),
  toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  clearSelection: () => set({ selectedAssetId: null, selectedComponentId: null }),
}))
