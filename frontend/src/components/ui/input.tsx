import type { ComponentProps, ReactNode } from 'react'
import { cn } from '../../lib/utils'

const fieldBase =
  'w-full rounded-lg border border-line-strong bg-surface/80 px-3 text-sm text-ink placeholder:text-subtle transition-colors focus:border-accent/60 focus:outline-none focus:ring-1 focus:ring-accent/30 disabled:cursor-not-allowed disabled:opacity-50'

export function Input({ className, ...props }: ComponentProps<'input'>) {
  return <input className={cn(fieldBase, 'h-10', className)} {...props} />
}

export function Textarea({ className, ...props }: ComponentProps<'textarea'>) {
  return <textarea className={cn(fieldBase, 'min-h-[96px] resize-y py-2.5', className)} {...props} />
}

export function Field({
  label,
  hint,
  error,
  required,
  children,
  className,
}: {
  label: string
  hint?: string
  error?: string
  required?: boolean
  children: ReactNode
  className?: string
}) {
  return (
    <label className={cn('block space-y-1.5', className)}>
      <span className="block text-xs font-medium text-muted">
        {label}
        {required ? <span className="ml-1 text-accent">*</span> : null}
      </span>
      {children}
      {error ? (
        <span className="block text-xs text-danger">{error}</span>
      ) : hint ? (
        <span className="block text-xs text-subtle">{hint}</span>
      ) : null}
    </label>
  )
}
