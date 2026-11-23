import { FlaskConical } from 'lucide-react'
import { cn } from '../../lib/utils'

export function DemoBanner({
  className,
  compact = false,
  message = 'Demo data only — synthetic assets, illustrative geometry, and simulated checks. No live plant telemetry or machine control.',
}: {
  className?: string
  compact?: boolean
  message?: string
}) {
  return (
    <div
      className={cn(
        'flex items-start gap-2.5 rounded-xl border border-warn/25 bg-warn/[0.06] text-warn',
        compact ? 'px-3 py-2' : 'px-4 py-3',
        className,
      )}
      role="note"
    >
      <FlaskConical className={cn('mt-0.5 shrink-0', compact ? 'h-3.5 w-3.5' : 'h-4 w-4')} />
      <p className={cn('leading-relaxed', compact ? 'text-[11px]' : 'text-xs')}>{message}</p>
    </div>
  )
}
