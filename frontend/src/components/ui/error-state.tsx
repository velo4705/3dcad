import { AlertTriangle, RotateCw } from 'lucide-react'
import { Button } from './button'

export function ErrorState({
  title = 'Could not load this view',
  message,
  onRetry,
  className,
}: {
  title?: string
  message: string
  onRetry?: () => void
  className?: string
}) {
  return (
    <div
      className={`panel flex flex-col items-center justify-center px-6 py-12 text-center ${className ?? ''}`}
      role="alert"
    >
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl border border-danger/30 bg-danger/10 text-danger">
        <AlertTriangle className="h-5 w-5" />
      </div>
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <p className="mt-1.5 max-w-lg text-sm leading-relaxed text-muted">{message}</p>
      {onRetry ? (
        <Button variant="outline" size="sm" className="mt-5" onClick={onRetry}>
          <RotateCw className="h-3.5 w-3.5" />
          Retry
        </Button>
      ) : null}
    </div>
  )
}
