import { useEffect, useMemo, useRef } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Box,
  CalendarDays,
  Cpu,
  FileText,
  Info,
  MapPin,
  ShieldAlert,
  Wrench,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { Button } from '../components/ui/button'
import { Badge } from '../components/ui/badge'
import { Tabs } from '../components/ui/tabs'
import { CriticalityChip, StatusChip } from '../components/ui/status-chip'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { Skeleton, SkeletonText } from '../components/ui/skeleton'
import { PumpScene, NODE_LABELS } from '../components/three/PumpScene'
import { ComponentTree } from '../components/three/ComponentTree'
import { useAsset, useAssetComponents } from '../hooks/useAssets'
import { useDocuments } from '../hooks/useKnowledge'
import { useWorkOrders } from '../hooks/useWorkOrders'
import { useAppStore } from '../store/useAppStore'
import { formatDate, formatDateTime, titleCase } from '../lib/utils'
import type { TabItem } from '../components/ui/tabs'

function MetaItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <p className="eyebrow">{label}</p>
      <p className="mt-1 truncate text-sm text-ink" title={value}>
        {value || '—'}
      </p>
    </div>
  )
}

export function AssetDetail() {
  const { assetId } = useParams<{ assetId: string }>()
  const navigate = useNavigate()

  const asset = useAsset(assetId)
  const components = useAssetComponents(assetId)
  const documents = useDocuments()
  const workOrders = useWorkOrders()

  const setSelectedAssetId = useAppStore((state) => state.setSelectedAssetId)
  const selectedComponentId = useAppStore((state) => state.selectedComponentId)
  const setSelectedComponentId = useAppStore((state) => state.setSelectedComponentId)

  useEffect(() => {
    setSelectedAssetId(assetId ?? null)
  }, [assetId, setSelectedAssetId])

  const selectedComponent = useMemo(
    () => components.data?.find((component) => component.id === selectedComponentId) ?? null,
    [components.data, selectedComponentId],
  )
  const selectedNodeId = selectedComponent?.model_node_id ?? null

  const initializedForAsset = useRef<string | null>(null)
  useEffect(() => {
    if (!assetId || !components.data?.length || initializedForAsset.current === assetId) return
    initializedForAsset.current = assetId
    const stillValid =
      selectedComponentId && components.data.some((item) => item.id === selectedComponentId)
    if (!stillValid) setSelectedComponentId(components.data[0].id)
  }, [assetId, components.data, selectedComponentId, setSelectedComponentId])

  const handleSelectNode = (nodeId: string | null) => {
    if (!nodeId) {
      setSelectedComponentId(null)
      return
    }
    const match = components.data?.find((component) => component.model_node_id === nodeId)
    if (match) setSelectedComponentId(match.id)
  }

  const assetDocs = useMemo(
    () =>
      (documents.data ?? []).filter(
        (doc) =>
          doc.asset_applicability.some((value) => value === assetId) ||
          doc.asset_applicability.some((value) => value.toLowerCase() === 'all'),
      ),
    [documents.data, assetId],
  )

  const assetOrders = useMemo(
    () => (workOrders.data ?? []).filter((order) => order.asset_id === assetId),
    [workOrders.data, assetId],
  )

  const tabs: TabItem[] = [
    {
      value: 'overview',
      label: 'Overview',
      icon: <Info className="h-3.5 w-3.5" />,
      content: asset.data ? (
        <div className="grid gap-4 md:grid-cols-2">
          <SectionCard title="Description" description="Synthetic asset record">
            <p className="text-sm leading-relaxed text-muted">{asset.data.description}</p>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <MetaItem label="Asset ID" value={asset.data.id} />
              <MetaItem label="Category" value={titleCase(asset.data.category)} />
              <MetaItem label="Plant" value={asset.data.plant} />
              <MetaItem label="Location" value={asset.data.location} />
            </div>
          </SectionCard>
          <SectionCard title="Identity & classification" description="Demo data">
            <div className="grid gap-4 sm:grid-cols-2">
              <MetaItem label="Manufacturer" value={asset.data.manufacturer} />
              <MetaItem label="Model" value={asset.data.model} />
              <MetaItem label="Serial number" value={asset.data.serial_number} />
              <MetaItem label="Created" value={formatDate(asset.data.created_at)} />
              <div>
                <p className="eyebrow">Status</p>
                <div className="mt-1.5">
                  <StatusChip status={asset.data.status} />
                </div>
              </div>
              <div>
                <p className="eyebrow">Criticality</p>
                <div className="mt-1.5">
                  <CriticalityChip value={asset.data.criticality} />
                </div>
              </div>
            </div>
          </SectionCard>
        </div>
      ) : null,
    },
    {
      value: 'components',
      label: 'Components',
      icon: <Cpu className="h-3.5 w-3.5" />,
      content: (
        <div className="panel overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-surface/50 text-[11px] uppercase tracking-wider text-subtle">
                <th className="px-5 py-3 font-medium">Component</th>
                <th className="px-4 py-3 font-medium">Node</th>
                <th className="px-4 py-3 font-medium">BOM / part</th>
                <th className="px-4 py-3 font-medium">Supplier</th>
                <th className="px-4 py-3 font-medium">Criticality</th>
                <th className="px-5 py-3 font-medium">Maintenance notes</th>
              </tr>
            </thead>
            <tbody>
              {(components.data ?? []).map((component) => (
                <tr
                  key={component.id}
                  onClick={() => setSelectedComponentId(component.id)}
                  className={`data-row cursor-pointer transition-colors hover:bg-line/40 ${
                    component.id === selectedComponentId ? 'bg-accent/[0.06]' : ''
                  }`}
                >
                  <td className="px-5 py-3">
                    <p className="font-medium text-ink">{component.name}</p>
                    <p className="mt-0.5 text-[11px] text-subtle">{component.type}</p>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-accent-soft">
                    {component.model_node_id}
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-muted">
                    {component.bom_part_number}
                  </td>
                  <td className="px-4 py-3 text-xs text-muted">{component.supplier}</td>
                  <td className="px-4 py-3">
                    <CriticalityChip value={component.criticality} />
                  </td>
                  <td className="max-w-[260px] px-5 py-3 text-xs text-muted">
                    {component.maintenance_notes}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ),
    },
    {
      value: 'maintenance',
      label: 'Maintenance History',
      icon: <Wrench className="h-3.5 w-3.5" />,
      content:
        workOrders.isPending ? (
          <SkeletonText lines={4} />
        ) : assetOrders.length === 0 ? (
          <EmptyState
            title="No work orders for this asset"
            description="Synthetic maintenance records referencing this asset will appear here."
            icon={<Wrench className="h-5 w-5" />}
            action={
              <Button variant="outline" size="sm" onClick={() => navigate('/maintenance')}>
                Open Maintenance Center
              </Button>
            }
          />
        ) : (
          <div className="space-y-2">
            {assetOrders.map((order) => (
              <div
                key={order.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/60 px-4 py-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{order.title}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-subtle">{order.id}</p>
                </div>
                <div className="flex items-center gap-3">
                  <StatusChip status={order.status} />
                  <span className="text-[11px] text-subtle">{formatDate(order.updated_at)}</span>
                </div>
              </div>
            ))}
          </div>
        ),
    },
    {
      value: 'documents',
      label: 'Documents',
      icon: <FileText className="h-3.5 w-3.5" />,
      content:
        documents.isPending ? (
          <SkeletonText lines={4} />
        ) : assetDocs.length === 0 ? (
          <EmptyState
            title="No linked documents"
            description="Upload a manual in the Knowledge Hub and tag it for this asset to see it here."
            icon={<FileText className="h-5 w-5" />}
            action={
              <Button variant="outline" size="sm" onClick={() => navigate('/knowledge')}>
                Open Knowledge Hub
              </Button>
            }
          />
        ) : (
          <div className="grid gap-2 sm:grid-cols-2">
            {assetDocs.map((doc) => (
              <div key={doc.id} className="rounded-xl border border-line bg-surface/60 p-4">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-medium text-ink">{doc.title}</p>
                  <Badge tone="neutral">{doc.doc_type}</Badge>
                </div>
                <p className="mt-2 text-[11px] text-subtle">
                  {doc.source_name} · {doc.chunk_count} chunks · {formatDate(doc.upload_date)}
                </p>
              </div>
            ))}
          </div>
        ),
    },
    {
      value: 'model',
      label: 'Model Information',
      icon: <Box className="h-3.5 w-3.5" />,
      content: (
        <div className="grid gap-4 lg:grid-cols-2">
          <SectionCard title="Illustrative geometry disclaimer">
            <DemoBanner
              compact={false}
              message="This 3D pump is procedurally generated illustrative geometry for demonstration only. It is not engineering CAD, not derived from a real machine, and must not be used for fabrication, clearance checks, or maintenance decisions."
            />
            <p className="mt-4 text-sm leading-relaxed text-muted">
              The model exists to demonstrate component selection, 3D-to-tree synchronisation and
              context hand-off to the Copilot. Geometry, dimensions and rotation are simulated and
              intentionally non-authoritative.
            </p>
          </SectionCard>
          <SectionCard title="Selectable model nodes" description="Mapped to component records">
            <ul className="grid gap-2 sm:grid-cols-2">
              {(Object.entries(NODE_LABELS) as Array<[keyof typeof NODE_LABELS, string]>).map(
                ([nodeId, label]) => {
                  const match = components.data?.find(
                    (component) => component.model_node_id === nodeId,
                  )
                  return (
                    <li
                      key={nodeId}
                      className="flex items-center justify-between gap-2 rounded-lg border border-line bg-surface/60 px-3 py-2"
                    >
                      <span className="text-xs text-ink">{label}</span>
                      <code className="rounded bg-canvas/70 px-1.5 py-0.5 text-[10px] text-accent-soft">
                        {nodeId}
                      </code>
                      <span className="sr-only">{match ? 'mapped' : 'not mapped'}</span>
                    </li>
                  )
                },
              )}
            </ul>
          </SectionCard>
        </div>
      ),
    },
  ]

  if (asset.isPending) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-56" />
        <div className="grid gap-4 xl:grid-cols-[1.6fr_1fr]">
          <Skeleton className="h-[500px] w-full rounded-2xl" />
          <Skeleton className="h-[500px] w-full rounded-2xl" />
        </div>
        <SkeletonText lines={6} />
      </div>
    )
  }

  if (asset.isError || !asset.data) {
    return (
      <div className="space-y-6 animate-fade-in">
        <PageHeader title="Asset not found" description={`No demo asset with ID “${assetId ?? ''}”.`} />
        <ErrorState
          title="Asset unavailable"
          message={
            asset.error instanceof Error
              ? asset.error.message
              : 'The requested asset does not exist in the synthetic fleet.'
          }
          onRetry={() => void asset.refetch()}
        />
        <Button variant="outline" onClick={() => navigate('/assets')}>
          <ArrowLeft className="h-4 w-4" />
          Back to Asset Explorer
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Workspace · Asset detail"
        title={asset.data.name}
        description={`${asset.data.plant} · ${asset.data.location} · ${titleCase(asset.data.category)}`}
        actions={
          <>
            <Button variant="outline" onClick={() => navigate('/assets')}>
              <ArrowLeft className="h-4 w-4" />
              Assets
            </Button>
            <Badge tone="neutral">{asset.data.id}</Badge>
          </>
        }
      />

      <DemoBanner compact />

      <div className="grid gap-4 xl:grid-cols-[1.65fr_1fr]">
        <SectionCard
          title="3D component viewer"
          description="Click any component to select it · Demo geometry"
          bodyClassName="pt-3"
        >
          <PumpScene
            selectedNodeId={selectedNodeId}
            onSelect={handleSelectNode}
            components={components.data ?? []}
          />
        </SectionCard>

        <div className="flex flex-col gap-4">
          <SectionCard title="Component navigator" description="Synchronised with the 3D model">
            {components.isPending ? (
              <SkeletonText lines={6} />
            ) : components.isError ? (
              <ErrorState
                message={
                  components.error instanceof Error
                    ? components.error.message
                    : 'Could not load components.'
                }
                onRetry={() => void components.refetch()}
              />
            ) : (
              <ComponentTree
                components={components.data ?? []}
                selectedNodeId={selectedNodeId}
                onSelect={handleSelectNode}
              />
            )}
          </SectionCard>

          <SectionCard title="Selected component" description="Metadata from the demo asset register">
            {selectedComponent ? (
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="text-sm font-semibold text-ink">{selectedComponent.name}</h3>
                    <p className="mt-0.5 text-xs text-subtle">{selectedComponent.type}</p>
                  </div>
                  <CriticalityChip value={selectedComponent.criticality} />
                </div>
                <p className="text-xs leading-relaxed text-muted">{selectedComponent.description}</p>
                <div className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-lg border border-line bg-surface/60 p-3">
                  <MetaItem label="Component ID" value={selectedComponent.id} />
                  <MetaItem label="Model node" value={selectedComponent.model_node_id} />
                  <MetaItem label="Parent" value={selectedComponent.parent_id ?? '—'} />
                  <MetaItem label="BOM / part number" value={selectedComponent.bom_part_number} />
                  <MetaItem label="Supplier" value={selectedComponent.supplier} />
                  <MetaItem label="Asset" value={selectedComponent.asset_id} />
                </div>
                <div className="rounded-lg border border-warn/20 bg-warn/[0.05] p-3">
                  <p className="flex items-center gap-1.5 text-[11px] font-medium text-warn">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Maintenance notes
                  </p>
                  <p className="mt-1.5 text-xs leading-relaxed text-muted">
                    {selectedComponent.maintenance_notes}
                  </p>
                </div>
              </div>
            ) : (
              <EmptyState
                title="Nothing selected"
                description="Choose a component in the 3D viewer or the tree to inspect its metadata."
                icon={<Box className="h-5 w-5" />}
              />
            )}
          </SectionCard>
        </div>
      </div>

      <div className="panel px-5 pt-2">
        <Tabs items={tabs} />
      </div>

      <p className="flex items-center gap-1.5 text-[11px] text-subtle">
        <CalendarDays className="h-3 w-3" />
        Asset record created {formatDateTime(asset.data.created_at)} · synthetic demo data
        <MapPin className="ml-3 h-3 w-3" />
        {asset.data.location}
      </p>
    </div>
  )
}
