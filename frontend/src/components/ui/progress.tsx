import { cn } from '../../lib/utils'
import type { BadgeTone } from './badge'

const barTones: Record<BadgeTone, string> = {
  neutral: 'bg-muted',
  accent: 'bg-accent',
  cyan: 'bg-cyan-brand',
  warn: 'bg-warn',
  danger: 'bg-danger',
  ok: 'bg-ok',
  violet: 'bg-violet-400',
}

export function Progress({
  value,
  tone = 'accent',
  label,
  className,
}: {
  value: number
  tone?: BadgeTone
  label?: string
  className?: string
}) {
  const clamped = Math.max(0, Math.min(100, value))
  return (
    <div className={cn('w-full', className)}>
      {label ? (
        <div className="mb-1.5 flex items-center justify-between text-xs text-muted">
          <span>{label}</span>
          <span className="font-mono text-ink">{Math.round(clamped)}%</span>
        </div>
      ) : null}
      <div
        className="h-1.5 w-full overflow-hidden rounded-full bg-line-strong/70"
        role="progressbar"
        aria-valuenow={Math.round(clamped)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={cn('h-full rounded-full transition-all duration-500', barTones[tone])}
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  )
}
