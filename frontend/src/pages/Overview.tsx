import { useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Bot,
  Boxes,
  CircleAlert,
  FileText,
  Layers3,
  ListChecks,
  Sparkles,
  Wrench,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { StatCard } from '../components/common/StatCard'
import { SectionCard } from '../components/common/SectionCard'
import { Button } from '../components/ui/button'
import { StatusChip } from '../components/ui/status-chip'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { CardSkeleton, TableSkeleton } from '../components/ui/skeleton'
import { useDashboard } from '../hooks/useDashboard'
import { formatNumber, formatRelativeTime, titleCase, truncate } from '../lib/utils'

const STATUS_COLORS: Record<string, string> = {
  online: '#34d399',
  operational: '#34d399',
  healthy: '#34d399',
  warning: '#f59e0b',
  attention: '#f59e0b',
  degraded: '#f59e0b',
  offline: '#64748b',
  critical: '#f87171',
  down: '#f87171',
  maintenance: '#22d3ee',
}

const PALETTE = ['#2dd4bf', '#22d3ee', '#818cf8', '#f59e0b', '#f87171', '#34d399', '#64748b']

function activityIcon(type: string) {
  const value = type.toLowerCase()
  if (value.includes('work') || value.includes('maintenance')) return <Wrench className="h-3.5 w-3.5" />
  if (value.includes('document') || value.includes('knowledge')) return <FileText className="h-3.5 w-3.5" />
  if (value.includes('copilot') || value.includes('run') || value.includes('query'))
    return <Sparkles className="h-3.5 w-3.5" />
  if (value.includes('asset') || value.includes('model')) return <Boxes className="h-3.5 w-3.5" />
  return <Layers3 className="h-3.5 w-3.5" />
}

export function Overview() {
  const navigate = useNavigate()
  const dashboard = useDashboard()

  const chartData = useMemo(
    () =>
      (dashboard.data?.status_breakdown ?? []).map((entry, index) => ({
        name: titleCase(entry.status),
        count: entry.count,
        color: STATUS_COLORS[entry.status.toLowerCase()] ?? PALETTE[index % PALETTE.length],
      })),
    [dashboard.data],
  )

  const stats = [
    {
      label: 'Total assets',
      value: dashboard.data?.total_assets ?? '—',
      icon: <Boxes className="h-4 w-4" />,
      tone: 'accent' as const,
      hint: 'Seeded demo fleet',
    },
    {
      label: 'Need attention',
      value: dashboard.data?.assets_needing_attention ?? '—',
      icon: <CircleAlert className="h-4 w-4" />,
      tone: 'warn' as const,
      hint: 'Warning or critical state',
    },
    {
      label: 'Open work orders',
      value: dashboard.data?.open_work_orders ?? '—',
      icon: <Wrench className="h-4 w-4" />,
      tone: 'cyan' as const,
      hint: 'Draft, open or in review',
    },
    {
      label: 'Indexed documents',
      value: dashboard.data?.indexed_documents ?? '—',
      icon: <FileText className="h-4 w-4" />,
      tone: 'ok' as const,
      hint: 'Knowledge hub chunks source',
    },
  ]

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Workspace · Local demo"
        title="Plant overview"
        description="A synthetic snapshot of the demo plant: asset health, copilot activity and maintenance workload. All figures below are Demo data."
        actions={
          <>
            <Button variant="outline" size="md" onClick={() => navigate('/assets')}>
              <Boxes className="h-4 w-4" />
              Browse assets
            </Button>
            <Button size="md" onClick={() => navigate('/copilot')}>
              <Bot className="h-4 w-4" />
              Ask Copilot
            </Button>
          </>
        }
      />

      <DemoBanner />

      {dashboard.isError ? (
        <ErrorState
          message={dashboard.error instanceof Error ? dashboard.error.message : 'Dashboard unavailable.'}
          onRetry={() => void dashboard.refetch()}
        />
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((stat) => (
          <StatCard
            key={stat.label}
            label={stat.label}
            value={stat.value}
            icon={stat.icon}
            tone={stat.tone}
            hint={stat.hint}
            loading={dashboard.isPending}
          />
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.05fr_1fr]">
        <SectionCard
          title="Asset status breakdown"
          description="Distribution across the synthetic fleet · Demo data"
        >
          {dashboard.isPending ? (
            <CardSkeleton className="h-[260px] border-0 bg-transparent p-0 shadow-none" />
          ) : chartData.length === 0 ? (
            <EmptyState title="No statuses to chart" description="Seeded asset statuses will appear here." />
          ) : (
            <div className="h-[260px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 4" stroke="#1e2c44" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: '#8fa2bf', fontSize: 11 }}
                    axisLine={{ stroke: '#1e2c44' }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: '#5f7392', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                  />
                  <Tooltip
                    cursor={{ fill: 'rgba(45,212,191,0.06)' }}
                    contentStyle={{
                      background: '#111c30',
                      border: '1px solid #2a3b57',
                      borderRadius: 10,
                      color: '#e6edf7',
                      fontSize: 12,
                    }}
                    labelStyle={{ color: '#e6edf7' }}
                  />
                  <Bar dataKey="count" name="Assets" radius={[5, 5, 0, 0]} maxBarSize={54}>
                    {chartData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </SectionCard>

        <SectionCard
          title="Recent activity"
          description="Synthetic event stream · Demo data"
          action={<span className="text-[11px] text-subtle">Latest first</span>}
        >
          {dashboard.isPending ? (
            <TableSkeleton rows={4} />
          ) : (dashboard.data?.recent_activity.length ?? 0) === 0 ? (
            <EmptyState title="No activity yet" description="Demo events will appear as you use the app." />
          ) : (
            <ol className="relative space-y-4 pl-1">
              <span className="absolute bottom-3 left-[15px] top-3 w-px bg-line" aria-hidden="true" />
              {dashboard.data?.recent_activity.map((item) => (
                <li key={item.id} className="relative flex gap-3">
                  <span className="z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-surface text-accent">
                    {activityIcon(item.type)}
                  </span>
                  <div className="min-w-0 pt-0.5">
                    <p className="truncate text-sm font-medium text-ink">{item.title}</p>
                    <p className="mt-0.5 text-[11px] text-subtle">
                      {titleCase(item.type)} · {formatRelativeTime(item.timestamp)}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </SectionCard>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <SectionCard
          title="Recent copilot runs"
          description="Grounded answers from the local demo engine · Demo data"
          action={
            <Button variant="ghost" size="sm" onClick={() => navigate('/copilot')}>
              Open Copilot
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          }
        >
          {dashboard.isPending ? (
            <TableSkeleton rows={4} />
          ) : (dashboard.data?.recent_runs.length ?? 0) === 0 ? (
            <EmptyState
              title="No runs recorded"
              description="Ask a question in the Copilot to populate this list."
              icon={<Sparkles className="h-5 w-5" />}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-sm">
                <thead>
                  <tr className="border-b border-line text-[11px] uppercase tracking-wider text-subtle">
                    <th className="pb-2 font-medium">Query</th>
                    <th className="pb-2 font-medium">Asset</th>
                    <th className="pb-2 font-medium">Status</th>
                    <th className="pb-2 text-right font-medium">When</th>
                  </tr>
                </thead>
                <tbody>
                  {dashboard.data?.recent_runs.map((run) => (
                    <tr key={run.id} className="data-row">
                      <td className="max-w-[260px] py-3 pr-4 text-ink" title={run.query}>
                        {truncate(run.query, 64)}
                      </td>
                      <td className="py-3 pr-4 font-mono text-[11px] text-muted">
                        {run.asset_id ?? '—'}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusChip status={run.status} />
                      </td>
                      <td className="py-3 text-right text-xs text-subtle">
                        {formatRelativeTime(run.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SectionCard>

        <SectionCard title="Quick actions" description="Jump into a demo workflow">
          <div className="grid gap-2 sm:grid-cols-2">
            {[
              {
                label: 'Explore assets',
                hint: 'Search the demo fleet',
                icon: <Boxes className="h-4 w-4" />,
                to: '/assets',
              },
              {
                label: 'Build a 3D intake',
                hint: 'Simulate image-to-3D',
                icon: <Layers3 className="h-4 w-4" />,
                to: '/asset-studio',
              },
              {
                label: 'Ask a question',
                hint: 'Grounded with citations',
                icon: <Bot className="h-4 w-4" />,
                to: '/copilot',
              },
              {
                label: 'Review work orders',
                hint: 'Draft → approve flow',
                icon: <ListChecks className="h-4 w-4" />,
                to: '/maintenance',
              },
            ].map((action) => (
              <button
                key={action.to}
                type="button"
                onClick={() => navigate(action.to)}
                className="group flex items-start gap-3 rounded-xl border border-line bg-surface/60 p-3 text-left transition-colors hover:border-accent/40 hover:bg-line/40"
              >
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent/10 text-accent">
                  {action.icon}
                </span>
                <span className="min-w-0">
                  <span className="block text-sm font-medium text-ink">{action.label}</span>
                  <span className="mt-0.5 block text-[11px] text-subtle">{action.hint}</span>
                </span>
                <ArrowRight className="ml-auto mt-1 h-3.5 w-3.5 shrink-0 text-subtle transition-transform group-hover:translate-x-0.5 group-hover:text-accent" />
              </button>
            ))}
          </div>
          <p className="mt-4 text-[11px] text-subtle">
            Metrics: {formatNumber(dashboard.data?.total_assets ?? 0)} assets in the synthetic demo fleet.
          </p>
        </SectionCard>
      </div>
    </div>
  )
}
