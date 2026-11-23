import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowUpRight, Boxes, Filter, Search, X } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { Button } from '../components/ui/button'
import { Input } from '../components/ui/input'
import { Select } from '../components/ui/select'
import { Badge } from '../components/ui/badge'
import { CriticalityChip, StatusChip } from '../components/ui/status-chip'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { TableSkeleton } from '../components/ui/skeleton'
import { useAssets } from '../hooks/useAssets'
import { useAppStore } from '../store/useAppStore'
import { titleCase } from '../lib/utils'

export function AssetExplorer() {
  const navigate = useNavigate()
  const assets = useAssets()
  const setSelectedAssetId = useAppStore((state) => state.setSelectedAssetId)

  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('all')
  const [status, setStatus] = useState('all')

  const categories = useMemo(
    () => Array.from(new Set((assets.data ?? []).map((asset) => asset.category))).sort(),
    [assets.data],
  )
  const statuses = useMemo(
    () => Array.from(new Set((assets.data ?? []).map((asset) => asset.status))).sort(),
    [assets.data],
  )

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase()
    return (assets.data ?? []).filter((asset) => {
      const matchesSearch =
        !needle ||
        asset.name.toLowerCase().includes(needle) ||
        asset.id.toLowerCase().includes(needle) ||
        asset.model.toLowerCase().includes(needle)
      const matchesCategory = category === 'all' || asset.category === category
      const matchesStatus = status === 'all' || asset.status === status
      return matchesSearch && matchesCategory && matchesStatus
    })
  }, [assets.data, search, category, status])

  const hasFilters = search.trim() !== '' || category !== 'all' || status !== 'all'
  const clearFilters = () => {
    setSearch('')
    setCategory('all')
    setStatus('all')
  }

  const openAsset = (id: string) => {
    setSelectedAssetId(id)
    navigate(`/assets/${id}`)
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Workspace · Demo fleet"
        title="Asset Explorer"
        description="Browse the synthetic plant fleet. Search and filters operate on seeded Demo data only."
        actions={
          <Badge tone="neutral" dot>
            {assets.data?.length ?? 0} seeded assets
          </Badge>
        }
      />

      <DemoBanner compact />

      <div className="panel flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-[220px] flex-1">
          <label htmlFor="asset-search" className="eyebrow mb-1.5 block">
            Search
          </label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle" />
            <Input
              id="asset-search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Name, asset ID or model…"
              className="pl-9"
            />
          </div>
        </div>
        <div className="w-full min-w-[170px] sm:w-auto">
          <label htmlFor="category-filter" className="eyebrow mb-1.5 block">
            Category
          </label>
          <Select id="category-filter" value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="all">All categories</option>
            {categories.map((value) => (
              <option key={value} value={value}>
                {titleCase(value)}
              </option>
            ))}
          </Select>
        </div>
        <div className="w-full min-w-[170px] sm:w-auto">
          <label htmlFor="status-filter" className="eyebrow mb-1.5 block">
            Status
          </label>
          <Select id="status-filter" value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="all">All statuses</option>
            {statuses.map((value) => (
              <option key={value} value={value}>
                {titleCase(value)}
              </option>
            ))}
          </Select>
        </div>
        {hasFilters ? (
          <Button variant="ghost" size="md" onClick={clearFilters}>
            <X className="h-4 w-4" />
            Clear
          </Button>
        ) : null}
      </div>

      <div className="flex items-center justify-between">
        <p className="text-xs text-muted">
          Showing <span className="font-semibold text-ink">{filtered.length}</span> of{' '}
          {assets.data?.length ?? 0} assets
        </p>
        <span className="flex items-center gap-1.5 text-[11px] text-subtle">
          <Filter className="h-3 w-3" />
          Filters applied locally to demo data
        </span>
      </div>

      {assets.isPending ? (
        <TableSkeleton rows={6} />
      ) : assets.isError ? (
        <ErrorState
          message={assets.error instanceof Error ? assets.error.message : 'Could not load assets.'}
          onRetry={() => void assets.refetch()}
        />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No assets match these filters"
          description="Try a different search term or reset the filters to see the full demo fleet."
          icon={<Boxes className="h-5 w-5" />}
          action={
            hasFilters ? (
              <Button variant="outline" size="sm" onClick={clearFilters}>
                Reset filters
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="panel overflow-x-auto">
          <table className="w-full min-w-[880px] text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-surface/50 text-[11px] uppercase tracking-wider text-subtle">
                <th className="px-5 py-3 font-medium">Asset</th>
                <th className="px-4 py-3 font-medium">Category</th>
                <th className="px-4 py-3 font-medium">Plant / Location</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Criticality</th>
                <th className="px-4 py-3 font-medium">Model</th>
                <th className="px-5 py-3 text-right font-medium">Open</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((asset) => (
                <tr
                  key={asset.id}
                  onClick={() => openAsset(asset.id)}
                  className="data-row group cursor-pointer transition-colors hover:bg-line/40"
                >
                  <td className="px-5 py-3.5">
                    <p className="font-medium text-ink">{asset.name}</p>
                    <p className="mt-0.5 font-mono text-[11px] text-subtle">{asset.id}</p>
                  </td>
                  <td className="px-4 py-3.5">
                    <Badge tone="cyan">{titleCase(asset.category)}</Badge>
                  </td>
                  <td className="px-4 py-3.5">
                    <p className="text-ink">{asset.plant}</p>
                    <p className="mt-0.5 text-[11px] text-subtle">{asset.location}</p>
                  </td>
                  <td className="px-4 py-3.5">
                    <StatusChip status={asset.status} />
                  </td>
                  <td className="px-4 py-3.5">
                    <CriticalityChip value={asset.criticality} />
                  </td>
                  <td className="px-4 py-3.5 text-xs text-muted">
                    {asset.manufacturer}
                    <span className="mt-0.5 block text-subtle">{asset.model}</span>
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line-strong text-subtle transition-colors group-hover:text-accent">
                      <ArrowUpRight className="h-4 w-4" />
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="border-t border-line px-5 py-3 text-[11px] text-subtle">
            All records are synthetic demo assets. Select a row to inspect its illustrative 3D model and components.
          </div>
        </div>
      )}
    </div>
  )
}
