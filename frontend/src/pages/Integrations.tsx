import { useState } from 'react'
import {
  Activity,
  CheckCircle2,
  CircleSlash,
  FlaskConical,
  Info,
  PlugZap,
  Server,
  XCircle,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { Button } from '../components/ui/button'
import { Badge } from '../components/ui/badge'
import { Dialog } from '../components/ui/dialog'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { Skeleton } from '../components/ui/skeleton'
import { useIntegrations } from '../hooks/useIntegrations'
import { useHealth } from '../hooks/useDashboard'
import { describeError, apiBaseUrl } from '../lib/api'
import { titleCase } from '../lib/utils'
import type { HealthResponse, Integration } from '../types/api'

interface TestResult {
  mock: boolean
  data?: HealthResponse
  error?: string
}

const KIND_TONE = {
  mock: 'violet',
  real: 'warn',
  optional: 'neutral',
  local: 'cyan',
} as const

function statusLabel(status: Integration['status']): string {
  return titleCase(status.replace(/_/g, ' '))
}

export function Integrations() {
  const integrations = useIntegrations()
  const health = useHealth()
  const [results, setResults] = useState<Record<string, TestResult>>({})
  const [testingKey, setTestingKey] = useState<string | null>(null)
  const [infoIntegration, setInfoIntegration] = useState<Integration | null>(null)

  const runMockTest = async (key: string) => {
    setTestingKey(key)
    try {
      const result = await health.refetch()
      if (result.isError || !result.data) {
        throw result.error ?? new Error('Health check returned no data.')
      }
      setResults((previous) => ({ ...previous, [key]: { mock: true, data: result.data } }))
    } catch (error) {
      setResults((previous) => ({
        ...previous,
        [key]: { mock: true, error: describeError(error) },
      }))
    } finally {
      setTestingKey(null)
    }
  }

  const isTestableMock = (integration: Integration) =>
    integration.kind === 'mock' || integration.kind === 'local'

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Operations · Connectivity"
        title="Integrations"
        description="Mock and local adapters are exercised against the real local backend health endpoint. Configured or external systems are never contacted from this demo."
        actions={<Badge tone="neutral">POC connectivity view</Badge>}
      />

      <DemoBanner compact message="No external system is contacted. “Run mock test” performs a real GET /api/v1/health request against the local backend and labels the result as a mock integration check." />

      {integrations.isPending ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((index) => (
            <Skeleton key={index} className="h-56 w-full rounded-2xl" />
          ))}
        </div>
      ) : integrations.isError ? (
        <ErrorState
          message={describeError(integrations.error)}
          onRetry={() => void integrations.refetch()}
        />
      ) : (integrations.data?.length ?? 0) === 0 ? (
        <EmptyState
          title="No integrations registered"
          description="The demo backend did not return any integration descriptors."
          icon={<PlugZap className="h-5 w-5" />}
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {integrations.data?.map((integration) => {
            const testable = isTestableMock(integration)
            const result = results[integration.key]
            const details = Object.entries(integration.details ?? {})

            return (
              <SectionCard
                key={integration.key}
                title={integration.name}
                description={integration.description}
                action={
                  <Badge tone={KIND_TONE[integration.kind]} dot>
                    {titleCase(integration.kind)}
                  </Badge>
                }
                className="h-full"
              >
                <div className="flex flex-col gap-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={testable ? 'cyan' : 'warn'}>{statusLabel(integration.status)}</Badge>
                    <span className="font-mono text-[10px] text-subtle">{integration.key}</span>
                  </div>

                  {details.length > 0 ? (
                    <dl className="space-y-1.5 rounded-lg border border-line bg-surface/60 p-3">
                      {details.slice(0, 5).map(([key, value]) => (
                        <div key={key} className="flex items-start justify-between gap-3 text-[11px]">
                          <dt className="text-subtle">{titleCase(key.replace(/_/g, ' '))}</dt>
                          <dd className="max-w-[60%] truncate text-right font-mono text-muted" title={String(value)}>
                            {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  ) : (
                    <p className="text-[11px] text-subtle">No additional configuration details.</p>
                  )}

                  {result ? (
                    <div
                      className={`rounded-lg border p-3 text-[11px] leading-relaxed ${
                        result.error
                          ? 'border-danger/30 bg-danger/10 text-danger'
                          : 'border-ok/25 bg-ok/[0.07] text-ok'
                      }`}
                    >
                      <p className="flex items-center gap-1.5 font-semibold">
                        {result.error ? (
                          <XCircle className="h-3.5 w-3.5" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        )}
                        Mock test {result.error ? 'failed' : 'completed'}
                      </p>
                      <p className="mt-1.5 text-muted">
                        {result.error
                          ? result.error
                          : `Backend ${result.data?.app ?? 'demo'} v${result.data?.version ?? '—'} responded with status “${result.data?.status ?? 'unknown'}” from ${apiBaseUrl}.`}
                      </p>
                      {!result.error ? (
                        <p className="mt-1.5 text-[10px] text-subtle">
                          This confirms the local backend is reachable; it does not confirm any external integration.
                        </p>
                      ) : null}
                    </div>
                  ) : null}

                  <div className="mt-auto flex flex-wrap gap-2 border-t border-line pt-4">
                    {testable ? (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => void runMockTest(integration.key)}
                        disabled={testingKey === integration.key}
                      >
                        {testingKey === integration.key ? (
                          <Activity className="h-3.5 w-3.5 animate-pulse" />
                        ) : (
                          <FlaskConical className="h-3.5 w-3.5" />
                        )}
                        {testingKey === integration.key ? 'Checking…' : 'Run mock test'}
                      </Button>
                    ) : (
                      <Button variant="outline" size="sm" onClick={() => setInfoIntegration(integration)}>
                        <Info className="h-3.5 w-3.5" />
                        Test connection
                      </Button>
                    )}
                  </div>
                </div>
              </SectionCard>
            )
          })}
        </div>
      )}

      <Dialog
        open={infoIntegration !== null}
        onClose={() => setInfoIntegration(null)}
        title="Connection test not available"
        description={infoIntegration?.name}
        size="sm"
        footer={
          <Button variant="outline" onClick={() => setInfoIntegration(null)}>
            Understood
          </Button>
        }
      >
        <div className="space-y-3 text-sm text-muted">
          <p className="flex items-center gap-2 text-warn">
            <CircleSlash className="h-4 w-4" />
            No external connection is attempted in this local POC.
          </p>
          <p>
            This adapter is labelled <span className="font-medium text-ink">{titleCase(infoIntegration?.kind ?? '')}</span> /
            {' '}{statusLabel(infoIntegration?.status ?? 'not_configured')}. The demo has no credentials or network route to
            the real system, so no success result can honestly be reported.
          </p>
          {infoIntegration ? (
            <p className="flex items-center gap-2 rounded-lg border border-line bg-surface/60 p-3 text-xs">
              <Server className="h-3.5 w-3.5 text-subtle" />
              Adapter key: <code className="font-mono text-ink">{infoIntegration.key}</code>
            </p>
          ) : null}
        </div>
      </Dialog>
    </div>
  )
}
