import { useState, type ReactNode } from 'react'
import { cn } from '../../lib/utils'

export interface TabItem {
  value: string
  label: string
  content: ReactNode
  icon?: ReactNode
}

export interface TabsProps {
  items: TabItem[]
  value?: string
  defaultValue?: string
  onValueChange?: (value: string) => void
  className?: string
}

export function Tabs({ items, value, defaultValue, onValueChange, className }: TabsProps) {
  const [internal, setInternal] = useState<string>(defaultValue ?? items[0]?.value ?? '')
  const active = value ?? internal

  const select = (next: string) => {
    if (value === undefined) setInternal(next)
    onValueChange?.(next)
  }

  return (
    <div className={className}>
      <div className="flex flex-wrap gap-1 border-b border-line" role="tablist">
        {items.map((item) => {
          const isActive = item.value === active
          return (
            <button
              key={item.value}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => select(item.value)}
              className={cn(
                'relative -mb-px inline-flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors',
                isActive
                  ? 'border-accent text-accent-soft'
                  : 'border-transparent text-muted hover:border-line-strong hover:text-ink',
              )}
            >
              {item.icon}
              {item.label}
            </button>
          )
        })}
      </div>
      <div className="pt-5" role="tabpanel">
        {items.find((item) => item.value === active)?.content ?? null}
      </div>
    </div>
  )
}
