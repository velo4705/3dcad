import { NavLink } from 'react-router-dom'
import {
  Activity,
  BookOpen,
  Box,
  Boxes,
  ChevronLeft,
  Gauge,
  Layers3,
  PanelLeftClose,
  PlugZap,
  Settings2,
  Sparkles,
  Wrench,
  type LucideIcon,
} from 'lucide-react'
import { cn } from '../../lib/utils'
import { useAppStore } from '../../store/useAppStore'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}

export const NAV_GROUPS: Array<{ label: string; items: NavItem[] }> = [
  {
    label: 'Workspace',
    items: [
      { to: '/', label: 'Overview', icon: Gauge, end: true },
      { to: '/assets', label: 'Asset Explorer', icon: Boxes },
      { to: '/asset-studio', label: 'Asset Studio', icon: Layers3 },
      { to: '/cad-converter', label: 'CAD Converter', icon: Box },
    ],
  },
  {
    label: 'Intelligence',
    items: [
      { to: '/knowledge', label: 'Knowledge Hub', icon: BookOpen },
      { to: '/copilot', label: 'Copilot', icon: Sparkles },
    ],
  },
  {
    label: 'Operations',
    items: [
      { to: '/maintenance', label: 'Maintenance', icon: Wrench },
      { to: '/integrations', label: 'Integrations', icon: PlugZap },
    ],
  },
  {
    label: 'System',
    items: [{ to: '/settings', label: 'Settings / About', icon: Settings2 }],
  },
]

export function Sidebar() {
  const open = useAppStore((state) => state.sidebarOpen)
  const setSidebarOpen = useAppStore((state) => state.setSidebarOpen)

  return (
    <aside
      className={cn(
        'hidden shrink-0 flex-col border-r border-line bg-surface/80 transition-[width] duration-200 lg:flex',
        open ? 'w-[252px]' : 'w-[72px]',
      )}
    >
      <div className={cn('flex h-16 items-center gap-3 border-b border-line', open ? 'px-5' : 'justify-center px-2')}>
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
          <Activity className="h-5 w-5" strokeWidth={2.2} />
        </div>
        {open ? (
          <div className="min-w-0">
            <p className="truncate text-[13px] font-semibold tracking-tight text-ink">MFG VisualIQ</p>
            <p className="truncate text-[10px] uppercase tracking-wider text-subtle">
              Visual Intelligence
            </p>
          </div>
        ) : null}
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto py-5" aria-label="Main navigation">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            {open ? <p className="eyebrow mb-2 px-5">{group.label}</p> : <div className="mx-4 mb-3 border-t border-line" />}
            <ul className="space-y-0.5 px-2.5">
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.end}
                      title={open ? undefined : item.label}
                      className={({ isActive }) =>
                        cn(
                          'group relative flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors',
                          open ? '' : 'justify-center px-0',
                          isActive
                            ? 'bg-accent/10 text-accent-soft'
                            : 'text-muted hover:bg-line/60 hover:text-ink',
                        )
                      }
                    >
                      {({ isActive }) => (
                        <>
                          {isActive ? (
                            <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-r bg-accent" />
                          ) : null}
                          <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.9} />
                          {open ? <span className="truncate">{item.label}</span> : null}
                        </>
                      )}
                    </NavLink>
                  </li>
                )
              })}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-line p-3">
        {open ? (
          <div className="mb-2 rounded-lg border border-line bg-canvas/50 px-3 py-2.5">
            <p className="text-[11px] font-medium text-muted">Proof of concept</p>
            <p className="mt-0.5 text-[11px] leading-relaxed text-subtle">
              Synthetic data · local backend
            </p>
          </div>
        ) : null}
        <button
          type="button"
          onClick={() => setSidebarOpen(!open)}
          aria-label={open ? 'Collapse sidebar' : 'Expand sidebar'}
          className={cn(
            'flex h-9 w-full items-center gap-2.5 rounded-lg px-3 text-xs font-medium text-subtle transition-colors hover:bg-line/60 hover:text-ink',
            open ? '' : 'justify-center px-0',
          )}
        >
          {open ? <PanelLeftClose className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4 rotate-180" />}
          {open ? <span>Collapse navigation</span> : null}
        </button>
      </div>
    </aside>
  )
}
