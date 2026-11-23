import type { ReactNode } from 'react'
import { Card, SectionHeading } from '../ui/card'
import { cn } from '../../lib/utils'

export function SectionCard({
  title,
  description,
  action,
  children,
  className,
  bodyClassName,
}: {
  title: string
  description?: string
  action?: ReactNode
  children: ReactNode
  className?: string
  bodyClassName?: string
}) {
  return (
    <Card className={cn('flex flex-col', className)}>
      <div className="px-5 pt-5">
        <SectionHeading title={title} description={description} action={action} className="mb-0" />
      </div>
      <div className={cn('flex-1 px-5 pb-5 pt-4', bodyClassName)}>{children}</div>
    </Card>
  )
}
