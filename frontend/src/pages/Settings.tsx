import { useState, type ReactNode } from 'react'
import {
  Activity,
  Check,
  Clipboard,
  Cpu,
  Database,
  FlaskConical,
  Info,
  RefreshCw,
  Server,
  ShieldCheck,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { SectionCard } from '../components/common/SectionCard'
import { DemoBanner } from '../components/common/DemoBanner'
import { Button } from '../components/ui/button'
import { Badge } from '../components/ui/badge'
import { SkeletonText } from '../components/ui/skeleton'
import { useHealth } from '../hooks/useDashboard'
import { apiBaseUrl, apiEndpoint } from '../lib/api'
import { copyToClipboard } from '../lib/utils'

const STACK = [
  'React 19',
  'TypeScript (strict)',
  'Vite',
  'Tailwind CSS',
  'React Router',
  'TanStack Query',
  'Zustand',
  'Recharts',
  'React Hook Form + Zod',
  'Three.js / R3F / drei',
  'FastAPI (local backend)',
]

function ConfigRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line py-3 last:border-b-0">
      <span className="text-xs text-subtle">{label}</span>
      <span className="max-w-[65%] text-right text-xs text-ink">{children}</span>
    </div>
  )
}

export function Settings() {
  const health = useHealth()
  const [copied, setCopied] = useState(false)

  const copyUrl = async () => {
    const success = await copyToClipboard(apiBaseUrl)
    if (success) {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    }
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="System · About"
        title="Settings / About"
        description="Local proof-of-concept configuration and honesty notes for 3DSculpt."
        actions={<Badge tone="cyan" dot>POC v0.1</Badge>}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard
          title="Backend status"
          description="Live check against the local demo API"
          action={
            <Button variant="ghost" size="sm" onClick={() => void health.refetch()} disabled={health.isFetching}>
              <RefreshCw className={`h-3.5 w-3.5 ${health.isFetching ? 'animate-spin' : ''}`} />
              Recheck
            </Button>
          }
        >
          {health.isPending ? (
            <SkeletonText lines={4} />
          ) : health.isError ? (
            <div className="rounded-lg border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
              Cannot reach the local API. Start the FastAPI backend at {apiBaseUrl} and recheck.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center gap-3 rounded-lg border border-ok/25 bg-ok/[0.06] p-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-ok/10 text-ok">
                  <Activity className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-sm font-medium text-ink">Backend reachable</p>
                  <p className="mt-0.5 text-[11px] text-muted">
                    {health.data?.app} · status {health.data?.status}
                  </p>
                </div>
              </div>
              <div>
                <ConfigRow label="Application">{health.data?.app ?? '—'}</ConfigRow>
                <ConfigRow label="Version">{health.data?.version ?? '—'}</ConfigRow>
                <ConfigRow label="Mode">
                  <Badge tone="accent">{health.data?.mode ?? 'unknown'}</Badge>
                </ConfigRow>
                <ConfigRow label="Health endpoint">
                  <code className="font-mono text-[11px]">{apiEndpoint('/health')}</code>
                </ConfigRow>
              </div>
            </div>
          )}
        </SectionCard>

        <SectionCard title="Configuration" description="Frontend runtime settings">
          <div>
            <ConfigRow label="API base URL">
              <code className="font-mono text-[11px]">{apiBaseUrl}</code>
            </ConfigRow>
            <ConfigRow label="Data location">Local demo backend (synthetic store)</ConfigRow>
            <ConfigRow label="Authentication">None — local POC</ConfigRow>
            <ConfigRow label="Telemetry">None — no live plant connection</ConfigRow>
            <ConfigRow label="Machine control">Disabled by design</ConfigRow>
          </div>
          <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-4">
            <p className="text-[11px] text-subtle">On Vercel, /api is routed to the backend service. For local development, set VITE_API_URL in .env.</p>
            <Button variant="outline" size="sm" onClick={() => void copyUrl()}>
              {copied ? <Check className="h-3.5 w-3.5" /> : <Clipboard className="h-3.5 w-3.5" />}
              {copied ? 'Copied' : 'Copy URL'}
            </Button>
          </div>
        </SectionCard>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <SectionCard title="Technology stack" description="Built for a local, offline-capable demo">
          <div className="flex flex-wrap gap-2">
            {STACK.map((item) => (
              <Badge key={item} tone="neutral">
                {item}
              </Badge>
            ))}
          </div>
          <p className="mt-4 flex items-center gap-2 text-[11px] text-subtle">
            <Cpu className="h-3.5 w-3.5" />
            Frontend runs entirely in the browser; the backend provides all synthetic records.
          </p>
        </SectionCard>

        <SectionCard title="Disclaimers" description="Read before interpreting any screen">
          <div className="space-y-3">
            <DemoBanner compact message="All assets, documents, answers, runs and work orders are synthetic Demo data." />
            <p className="flex items-start gap-2 text-xs leading-relaxed text-muted">
              <FlaskConical className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" />
              The 3D pump is illustrative geometry — not engineering CAD or CAD truth. Do not use it for
              fabrication, clearances or maintenance decisions.
            </p>
            <p className="flex items-start gap-2 text-xs leading-relaxed text-muted">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
              Copilot answers and workflow traces are decision support only. No machine control is
              performed and no live telemetry is displayed.
            </p>
            <p className="flex items-start gap-2 text-xs leading-relaxed text-muted">
              <Database className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-brand" />
              Integrations labelled mock or local are simulated; external systems are never contacted.
            </p>
            <p className="flex items-start gap-2 text-xs leading-relaxed text-muted">
              <Server className="mt-0.5 h-3.5 w-3.5 shrink-0 text-subtle" />
              This is a proof of concept, not a production system. No warranty is provided.
            </p>
          </div>
        </SectionCard>
      </div>

      <div className="panel flex flex-wrap items-center justify-between gap-3 px-5 py-4">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
            <Info className="h-4 w-4" />
          </span>
          <div>
            <p className="text-sm font-semibold text-ink">3DSculpt</p>
            <p className="mt-0.5 text-[11px] text-subtle">
              Manufacturing Visual Intelligence Accelerator · local proof of concept
            </p>
          </div>
        </div>
        <Badge tone="neutral">Frontend 0.1.0</Badge>
      </div>
    </div>
  )
}
