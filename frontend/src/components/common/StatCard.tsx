import type { ReactNode } from 'react'
import { cn } from '../../lib/utils'
import type { BadgeTone } from '../ui/badge'

const iconTones: Record<BadgeTone, string> = {
  neutral: 'bg-line-strong/50 text-muted',
  accent: 'bg-accent/10 text-accent',
  cyan: 'bg-cyan-brand/10 text-cyan-brand',
  warn: 'bg-warn/10 text-warn',
  danger: 'bg-danger/10 text-danger',
  ok: 'bg-ok/10 text-ok',
  violet: 'bg-violet-400/10 text-violet-300',
}

export function StatCard({
  label,
  value,
  icon,
  hint,
  tone = 'accent',
  loading = false,
  className,
}: {
  label: string
  value: string | number
  icon?: ReactNode
  hint?: string
  tone?: BadgeTone
  loading?: boolean
  className?: string
}) {
  return (
    <div className={cn('panel p-5 transition-colors hover:border-line-strong', className)}>
      <div className="flex items-start justify-between gap-3">
        <p className="eyebrow">{label}</p>
        {icon ? (
          <span className={cn('flex h-9 w-9 items-center justify-center rounded-lg', iconTones[tone])}>
            {icon}
          </span>
        ) : null}
      </div>
      {loading ? (
        <div className="mt-4 h-9 w-20 animate-pulse-soft rounded-md bg-line-strong/60" />
      ) : (
        <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">{value}</p>
      )}
      {hint ? <p className="mt-2 text-xs text-subtle">{hint}</p> : null}
    </div>
  )
}
