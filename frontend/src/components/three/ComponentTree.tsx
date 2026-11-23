import { useMemo, useState, type ReactNode } from 'react'
import { ChevronDown, ChevronRight, CircleDot, Layers3 } from 'lucide-react'
import type { Component } from '../../types/api'
import { cn } from '../../lib/utils'
import { NODE_LABELS, PUMP_NODE_IDS, type PumpNodeId } from './PumpScene'

interface TreeNode {
  component: Component
  children: TreeNode[]
}

function buildTree(components: Component[]): TreeNode[] {
  const byId = new Map(components.map((component) => [component.id, component]))
  const nodes = new Map<string, TreeNode>(
    components.map((component) => [component.id, { component, children: [] }]),
  )
  const roots: TreeNode[] = []

  components.forEach((component) => {
    const node = nodes.get(component.id)
    if (!node) return
    const parent = component.parent_id ? byId.get(component.parent_id) : undefined
    if (parent && parent.id !== component.id) {
      nodes.get(parent.id)?.children.push(node)
    } else {
      roots.push(node)
    }
  })

  return roots
}

const NODE_ORDER = new Map<PumpNodeId, number>(
  PUMP_NODE_IDS.map((id, index) => [id, index]),
)

export function ComponentTree({
  components,
  selectedNodeId,
  onSelect,
  className,
}: {
  components: Component[]
  selectedNodeId: string | null
  onSelect: (nodeId: string) => void
  className?: string
}) {
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const tree = useMemo(() => buildTree(components), [components])

  const toggle = (id: string) => {
    setCollapsed((previous) => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const renderNode = (node: TreeNode, depth: number): ReactNode => {
    const { component } = node
    const isSelected = component.model_node_id === selectedNodeId
    const hasChildren = node.children.length > 0
    const isCollapsed = collapsed.has(component.id)

    return (
      <div key={component.id}>
        <div
          className={cn(
            'group flex items-center gap-1 rounded-md py-1.5 pr-2 text-sm transition-colors',
            isSelected ? 'bg-accent/10 text-accent-soft' : 'text-muted hover:bg-line/50 hover:text-ink',
          )}
          style={{ paddingLeft: `${8 + depth * 14}px` }}
        >
          {hasChildren ? (
            <button
              type="button"
              aria-label={isCollapsed ? 'Expand' : 'Collapse'}
              onClick={() => toggle(component.id)}
              className="rounded p-0.5 text-subtle hover:text-ink"
            >
              {isCollapsed ? (
                <ChevronRight className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </button>
          ) : (
            <span className="w-4" />
          )}
          <button
            type="button"
            onClick={() => onSelect(component.model_node_id)}
            className="flex min-w-0 flex-1 items-center gap-2 text-left"
            title={component.name}
          >
            <CircleDot
              className={cn('h-3.5 w-3.5 shrink-0', isSelected ? 'text-accent' : 'text-subtle')}
            />
            <span className="truncate">{component.name}</span>
          </button>
          {component.model_node_id in NODE_LABELS ? (
            <span className="shrink-0 rounded border border-line-strong bg-surface px-1.5 py-0.5 font-mono text-[9px] text-subtle">
              {component.model_node_id}
            </span>
          ) : null}
        </div>
        {hasChildren && !isCollapsed
          ? node.children.map((child) => renderNode(child, depth + 1))
          : null}
      </div>
    )
  }

  const sortedRoots = [...tree].sort((a, b) => {
    const aOrder = NODE_ORDER.get(a.component.model_node_id as PumpNodeId) ?? 99
    const bOrder = NODE_ORDER.get(b.component.model_node_id as PumpNodeId) ?? 99
    return aOrder - bOrder
  })

  return (
    <div className={cn('flex flex-col', className)}>
      <div className="mb-2 flex items-center justify-between">
        <p className="eyebrow">Component tree</p>
        <span className="text-[11px] text-subtle">{components.length} nodes</span>
      </div>
      <div className="flex-1 space-y-0.5 overflow-y-auto rounded-lg border border-line bg-surface/60 p-1.5">
        {sortedRoots.length > 0 ? (
          sortedRoots.map((node) => renderNode(node, 0))
        ) : (
          <div className="flex flex-col items-center gap-2 px-3 py-8 text-center text-xs text-subtle">
            <Layers3 className="h-5 w-5" />
            No components seeded for this asset.
          </div>
        )}
      </div>
      <p className="mt-2 text-[10px] leading-relaxed text-subtle">
        Click a component here or in the 3D viewer to sync the selection.
      </p>
    </div>
  )
}
