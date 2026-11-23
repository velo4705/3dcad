import type { ComponentProps } from 'react'
import { cn } from '../../lib/utils'

export type BadgeTone =
  | 'neutral'
  | 'accent'
  | 'cyan'
  | 'warn'
  | 'danger'
  | 'ok'
  | 'violet'

const tones: Record<BadgeTone, string> = {
  neutral: 'border-line-strong bg-line/50 text-muted',
  accent: 'border-accent/25 bg-accent/10 text-accent-soft',
  cyan: 'border-cyan-brand/25 bg-cyan-brand/10 text-cyan-brand',
  warn: 'border-warn/30 bg-warn/10 text-warn',
  danger: 'border-danger/30 bg-danger/10 text-danger',
  ok: 'border-ok/30 bg-ok/10 text-ok',
  violet: 'border-violet-400/30 bg-violet-400/10 text-violet-300',
}

export interface BadgeProps extends ComponentProps<'span'> {
  tone?: BadgeTone
  dot?: boolean
}

export function Badge({ tone = 'neutral', dot = false, className, children, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium leading-5',
        tones[tone],
        className,
      )}
      {...props}
    >
      {dot ? <span className="h-1.5 w-1.5 rounded-full bg-current" /> : null}
      {children}
    </span>
  )
}
