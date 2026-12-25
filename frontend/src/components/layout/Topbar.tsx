import { useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { Activity, Menu, Radio, X } from 'lucide-react'
import { Badge } from '../ui/badge'
import { cn } from '../../lib/utils'
import { useHealth } from '../../hooks/useDashboard'
import { NAV_GROUPS } from './Sidebar'

const ROUTE_TITLES: Array<{ match: (path: string) => boolean; label: string; section: string }> = [
  { match: (p) => p === '/', label: 'Overview', section: 'Workspace' },
  { match: (p) => p.startsWith('/hand-3d'), label: 'Hand / Forearm Burn Assessment', section: 'Burn assessment' },
  { match: (p) => p === '/assets', label: 'Asset Explorer', section: 'Workspace' },
  { match: (p) => p === '/asset-studio', label: 'Asset Studio', section: 'Workspace' },
  { match: (p) => p === '/knowledge', label: 'Knowledge Hub', section: 'Intelligence' },
  { match: (p) => p === '/copilot', label: 'Manufacturing Copilot', section: 'Intelligence' },
  { match: (p) => p === '/maintenance', label: 'Maintenance Center', section: 'Operations' },
  { match: (p) => p === '/integrations', label: 'Integrations', section: 'Operations' },
  { match: (p) => p === '/settings', label: 'Settings / About', section: 'System' },
]

function routeInfo(pathname: string) {
  return (
    ROUTE_TITLES.find((entry) => entry.match(pathname)) ?? {
      label: '3DSculpt',
      section: 'Local demo',
    }
  )
}

function ApiStatus() {
  const health = useHealth()
  const state = health.isSuccess ? 'online' : health.isError ? 'offline' : 'connecting'
  const tone =
    state === 'online' ? 'text-ok' : state === 'offline' ? 'text-danger' : 'text-warn'

  return (
    <button
      type="button"
      onClick={() => void health.refetch()}
      title={`Local API: ${state} — click to recheck`}
      className="hidden items-center gap-2 rounded-md px-2 py-1 text-xs text-muted transition-colors hover:bg-line/60 hover:text-ink sm:inline-flex"
    >
      <span className="relative flex h-2 w-2">
        {state === 'connecting' ? (
          <span className={cn('absolute inline-flex h-full w-full animate-ping rounded-full opacity-60', tone, 'bg-current')} />
        ) : null}
        <span className={cn('relative inline-flex h-2 w-2 rounded-full bg-current', tone)} />
      </span>
      <span>API {state}</span>
    </button>
  )
}

export function Topbar() {
  const location = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)
  const info = routeInfo(location.pathname)

  return (
    <>
      <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-line bg-canvas/90 px-4 backdrop-blur-md sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            aria-label="Open navigation"
            onClick={() => setMobileOpen(true)}
            className="rounded-md p-2 text-muted transition-colors hover:bg-line/60 hover:text-ink lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="min-w-0">
            <p className="hidden text-[11px] font-medium uppercase tracking-wider text-subtle sm:block">
              {info.section}
            </p>
            <h2 className="truncate text-sm font-semibold tracking-tight text-ink sm:text-base">
              {info.label}
            </h2>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Badge tone="cyan" dot className="hidden sm:inline-flex">
            Local demo
          </Badge>
          <Badge tone="neutral" className="sm:hidden">
            Demo
          </Badge>
          <div className="hidden h-5 w-px bg-line sm:block" />
          <ApiStatus />
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-line-strong bg-surface text-accent">
            <Activity className="h-4 w-4" />
          </div>
        </div>
      </header>

      {mobileOpen ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-canvas/80 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="relative ml-0 flex h-full w-[280px] flex-col border-r border-line bg-surface shadow-2xl animate-fade-in">
            <div className="flex h-16 items-center justify-between border-b border-line px-5">
              <div className="flex items-center gap-2.5">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
                  <Radio className="h-4 w-4" />
                </span>
                <span className="text-sm font-semibold text-ink">3DSculpt</span>
              </div>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileOpen(false)}
                className="rounded-md p-1.5 text-subtle hover:bg-line hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="flex-1 space-y-5 overflow-y-auto p-4" aria-label="Mobile navigation">
              {NAV_GROUPS.map((group) => (
                <div key={group.label}>
                  <p className="eyebrow mb-2 px-2">{group.label}</p>
                  <div className="space-y-0.5">
                    {group.items.map((item) => {
                      const Icon = item.icon
                      return (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          end={item.end}
                          onClick={() => setMobileOpen(false)}
                          className={({ isActive }) =>
                            cn(
                              'flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors',
                              isActive
                                ? 'bg-accent/10 text-accent-soft'
                                : 'text-muted hover:bg-line/60 hover:text-ink',
                            )
                          }
                        >
                          <Icon className="h-[18px] w-[18px]" />
                          {item.label}
                        </NavLink>
                      )
                    })}
                  </div>
                </div>
              ))}
            </nav>
            <p className="border-t border-line px-5 py-4 text-[11px] text-subtle">
              Synthetic data · no machine control
            </p>
          </div>
        </div>
      ) : null}
    </>
  )
}
