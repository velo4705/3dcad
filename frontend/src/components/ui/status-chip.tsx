import { Badge, type BadgeTone } from './badge'
import { titleCase } from '../../lib/utils'

const TONE_MAP: Record<string, BadgeTone> = {
  // Asset + generic statuses
  online: 'ok',
  operational: 'ok',
  healthy: 'ok',
  reviewed: 'ok',
  approved: 'ok',
  completed: 'ok',
  indexed: 'ok',
  connected: 'ok',
  ready: 'ok',
  success: 'ok',
  configured: 'ok',
  mock_connected: 'cyan',

  offline: 'neutral',
  inactive: 'neutral',
  draft: 'neutral',
  submitted: 'cyan',
  queued: 'neutral',
  pending: 'warn',
  preparing: 'warn',
  awaiting_review: 'warn',
  'awaiting review': 'warn',
  in_review: 'warn',
  open: 'warn',
  warning: 'warn',
  degraded: 'warn',
  attention: 'warn',
  not_configured: 'neutral',
  'not configured': 'neutral',
  local: 'cyan',

  critical: 'danger',
  failed: 'danger',
  rejected: 'danger',
  down: 'danger',
  error: 'danger',
  overdue: 'danger',

  processing: 'accent',
  running: 'accent',
  active: 'accent',
  'in progress': 'accent',
}

export function statusTone(status: string): BadgeTone {
  return TONE_MAP[status.toLowerCase().trim()] ?? 'neutral'
}

export function StatusChip({ status, className }: { status: string; className?: string }) {
  const normalized = status.trim()
  const isLiveLike = ['online', 'operational', 'healthy'].includes(normalized.toLowerCase())
  return (
    <Badge tone={statusTone(status)} dot={isLiveLike} className={className}>
      {titleCase(normalized)}
    </Badge>
  )
}

export function CriticalityChip({ value }: { value: string }) {
  const tone: BadgeTone =
    value.toLowerCase() === 'high'
      ? 'danger'
      : value.toLowerCase() === 'medium'
        ? 'warn'
        : value.toLowerCase() === 'low'
          ? 'ok'
          : 'neutral'
  return <Badge tone={tone}>{titleCase(value)}</Badge>
}
