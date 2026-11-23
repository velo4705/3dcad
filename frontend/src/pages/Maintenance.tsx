import { useEffect, useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import {
  CheckCircle2,
  Clock3,
  History,
  ListChecks,
  Pencil,
  Send,
  ShieldAlert,
  XCircle,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { Button } from '../components/ui/button'
import { Field, Input, Textarea } from '../components/ui/input'
import { Select } from '../components/ui/select'
import { Badge } from '../components/ui/badge'
import { Dialog } from '../components/ui/dialog'
import { StatusChip } from '../components/ui/status-chip'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { TableSkeleton } from '../components/ui/skeleton'
import { useAssets, useAssetComponents } from '../hooks/useAssets'
import {
  useCreateWorkOrder,
  useDecisionWorkOrder,
  useSubmitWorkOrder,
  useUpdateWorkOrder,
  useWorkOrders,
} from '../hooks/useWorkOrders'
import { describeError } from '../lib/api'
import { cn, formatDateTime, titleCase } from '../lib/utils'
import type { WorkOrder } from '../types/api'

const schema = z.object({
  title: z.string().trim().min(3, 'Enter a descriptive title.').max(160),
  description: z.string().trim().min(5, 'Add a short description.').max(2000),
  asset_id: z.string().min(1, 'Select an asset.'),
  component_id: z.string().optional().or(z.literal('')),
  priority: z.string().min(1, 'Select a priority.'),
  requested_date: z.string().min(1, 'Choose a requested date.'),
  evidence_refs: z.string().optional().or(z.literal('')),
})

type FormValues = z.infer<typeof schema>

function toFormValues(order: WorkOrder | null): FormValues {
  return {
    title: order?.title ?? '',
    description: order?.description ?? '',
    asset_id: order?.asset_id ?? '',
    component_id: order?.component_id ?? '',
    priority: order?.priority ?? 'Medium',
    requested_date: order?.requested_date ?? new Date().toISOString().slice(0, 10),
    evidence_refs: order?.evidence_refs.join(', ') ?? '',
  }
}

function Timeline({ order }: { order: WorkOrder }) {
  return (
    <ol className="relative space-y-4 pl-1">
      <span className="absolute bottom-3 left-[13px] top-3 w-px bg-line" aria-hidden="true" />
      {order.history.map((entry) => (
        <li key={entry.id} className="relative flex gap-3">
          <span className="z-10 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-accent/30 bg-accent/10 text-accent">
            <Clock3 className="h-3 w-3" />
          </span>
          <div className="min-w-0 flex-1 rounded-lg border border-line bg-surface/60 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-semibold text-ink">{titleCase(entry.action)}</p>
              <p className="font-mono text-[10px] text-subtle">{formatDateTime(entry.timestamp)}</p>
            </div>
            {entry.comment ? (
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{entry.comment}</p>
            ) : null}
            <p className="mt-1.5 text-[10px] text-subtle">Actor: {entry.actor}</p>
          </div>
        </li>
      ))}
      {order.history.length === 0 ? (
        <li className="text-xs text-subtle">No history recorded for this demo work order.</li>
      ) : null}
    </ol>
  )
}

export function Maintenance() {
  const orders = useWorkOrders()
  const assets = useAssets()
  const createOrder = useCreateWorkOrder()

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [priorityFilter, setPriorityFilter] = useState('all')

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<WorkOrder | null>(null)
  const [detailOrder, setDetailOrder] = useState<WorkOrder | null>(null)
  const [decisionOrder, setDecisionOrder] = useState<WorkOrder | null>(null)
  const [decision, setDecision] = useState<'approve' | 'reject'>('approve')
  const [comment, setComment] = useState('')

  const updateOrder = useUpdateWorkOrder(editing?.id ?? '')
  const submitOrder = useSubmitWorkOrder()
  const approveOrder = useDecisionWorkOrder(decisionOrder?.id ?? '', 'approve')
  const rejectOrder = useDecisionWorkOrder(decisionOrder?.id ?? '', 'reject')

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: toFormValues(null),
  })

  const formAssetId = watch('asset_id')
  const components = useAssetComponents(formAssetId || undefined)

  useEffect(() => {
    if (editing) reset(toFormValues(editing))
  }, [editing, reset])

  const allOrders = useMemo(() => orders.data ?? [], [orders.data])
  const statuses = useMemo(
    () => Array.from(new Set(allOrders.map((order) => order.status))).sort(),
    [allOrders],
  )
  const priorities = useMemo(
    () => Array.from(new Set(allOrders.map((order) => order.priority))).sort(),
    [allOrders],
  )

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase()
    return allOrders.filter((order) => {
      const matchesSearch =
        !needle ||
        order.title.toLowerCase().includes(needle) ||
        order.id.toLowerCase().includes(needle) ||
        order.asset_id.toLowerCase().includes(needle)
      return (
        matchesSearch &&
        (statusFilter === 'all' || order.status === statusFilter) &&
        (priorityFilter === 'all' || order.priority === priorityFilter)
      )
    })
  }, [allOrders, search, statusFilter, priorityFilter])

  const openCreate = () => {
    setEditing(null)
    reset(toFormValues(null))
    setFormOpen(true)
  }

  const onSubmitForm = (values: FormValues) => {
    const payload = {
      title: values.title.trim(),
      description: values.description.trim(),
      asset_id: values.asset_id,
      component_id: values.component_id || null,
      priority: values.priority,
      requested_date: values.requested_date,
      evidence_refs: (values.evidence_refs ?? '')
        .split(',')
        .map((value) => value.trim())
        .filter(Boolean),
    }

    const options = {
      onSuccess: () => {
        setFormOpen(false)
        setEditing(null)
        reset(toFormValues(null))
      },
    }
    if (editing) updateOrder.mutate(payload, options)
    else createOrder.mutate(payload, options)
  }

  const openDecision = (order: WorkOrder, kind: 'approve' | 'reject') => {
    setDecisionOrder(order)
    setDecision(kind)
    setComment('')
  }

  const submitDecision = () => {
    if (!decisionOrder) return
    const options = {
      onSuccess: () => {
        setDecisionOrder(null)
        setComment('')
      },
    }
    if (decision === 'approve') approveOrder.mutate(comment, options)
    else rejectOrder.mutate(comment, options)
  }

  const formMutation = editing ? updateOrder : createOrder
  const decisionMutation = decision === 'approve' ? approveOrder : rejectOrder

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Operations · Decision support"
        title="Maintenance Center"
        description="Draft, review and approve synthetic work orders. All actions are local demo decisions — no machine control is performed."
        actions={
          <Button onClick={openCreate}>
            <ListChecks className="h-4 w-4" />
            New work order
          </Button>
        }
      />

      <DemoBanner
        message="Safety notice: decision support only — no machine control. Work orders, approvals and evidence references are synthetic demo records."
      />

      <div className="panel flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-[220px] flex-1">
          <label htmlFor="wo-search" className="eyebrow mb-1.5 block">
            Search
          </label>
          <Input
            id="wo-search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Title, work order ID or asset ID…"
          />
        </div>
        <div className="w-full min-w-[160px] sm:w-auto">
          <label htmlFor="wo-status" className="eyebrow mb-1.5 block">
            Status
          </label>
          <Select id="wo-status" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="all">All statuses</option>
            {statuses.map((value) => (
              <option key={value} value={value}>
                {titleCase(value)}
              </option>
            ))}
          </Select>
        </div>
        <div className="w-full min-w-[160px] sm:w-auto">
          <label htmlFor="wo-priority" className="eyebrow mb-1.5 block">
            Priority
          </label>
          <Select id="wo-priority" value={priorityFilter} onChange={(event) => setPriorityFilter(event.target.value)}>
            <option value="all">All priorities</option>
            {priorities.map((value) => (
              <option key={value} value={value}>
                {titleCase(value)}
              </option>
            ))}
          </Select>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <p className="text-xs text-muted">
          Showing <span className="font-semibold text-ink">{filtered.length}</span> of {allOrders.length} work orders
        </p>
      </div>

      {orders.isPending ? (
        <TableSkeleton rows={5} />
      ) : orders.isError ? (
        <ErrorState
          message={describeError(orders.error)}
          onRetry={() => void orders.refetch()}
        />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No work orders match"
          description="Create a synthetic work order or adjust the filters."
          icon={<ListChecks className="h-5 w-5" />}
          action={
            <Button size="sm" onClick={openCreate}>
              New work order
            </Button>
          }
        />
      ) : (
        <div className="panel overflow-x-auto">
          <table className="w-full min-w-[960px] text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-surface/50 text-[11px] uppercase tracking-wider text-subtle">
                <th className="px-5 py-3 font-medium">Work order</th>
                <th className="px-4 py-3 font-medium">Asset / Component</th>
                <th className="px-4 py-3 font-medium">Priority</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Requested</th>
                <th className="px-5 py-3 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((order) => (
                <tr key={order.id} className="data-row">
                  <td className="px-5 py-3.5">
                    <button
                      type="button"
                      onClick={() => setDetailOrder(order)}
                      className="text-left font-medium text-ink hover:text-accent-soft"
                    >
                      {order.title}
                    </button>
                    <p className="mt-0.5 font-mono text-[11px] text-subtle">{order.id}</p>
                  </td>
                  <td className="px-4 py-3.5">
                    <p className="font-mono text-[11px] text-muted">{order.asset_id}</p>
                    <p className="mt-0.5 text-[11px] text-subtle">{order.component_id ?? 'No component'}</p>
                  </td>
                  <td className="px-4 py-3.5">
                    <Badge
                      tone={
                        order.priority.toLowerCase() === 'high'
                          ? 'danger'
                          : order.priority.toLowerCase() === 'medium'
                            ? 'warn'
                            : 'neutral'
                      }
                    >
                      {titleCase(order.priority)}
                    </Badge>
                  </td>
                  <td className="px-4 py-3.5">
                    <StatusChip status={order.status} />
                  </td>
                  <td className="px-4 py-3.5 text-xs text-muted">{order.requested_date}</td>
                  <td className="px-5 py-3.5">
                    <div className="flex flex-wrap justify-end gap-1.5">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setEditing(order)
                          setFormOpen(true)
                        }}
                        title="Edit work order"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        Edit
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setDetailOrder(order)}
                        title="View timeline"
                      >
                        <History className="h-3.5 w-3.5" />
                        History
                      </Button>
                      {order.status.toLowerCase() !== 'approved' &&
                      order.status.toLowerCase() !== 'rejected' ? (
                        <Button
                          variant="subtle"
                          size="sm"
                          onClick={() => submitOrder.mutate(order.id)}
                          disabled={submitOrder.isPending}
                          title="Submit for approval"
                        >
                          <Send className="h-3.5 w-3.5" />
                          Submit
                        </Button>
                      ) : null}
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => openDecision(order, 'approve')}
                        title="Approve with comment"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Approve
                      </Button>
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => openDecision(order, 'reject')}
                        title="Reject with comment"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Reject
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {submitOrder.isError ? (
        <ErrorState title="Submission failed" message={describeError(submitOrder.error)} />
      ) : null}

      {/* Create / edit dialog */}
      <Dialog
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title={editing ? 'Edit work order' : 'New work order'}
        description="Synthetic record — decision support only, no machine control."
        size="lg"
        footer={
          <>
            <Button variant="ghost" onClick={() => setFormOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleSubmit(onSubmitForm)} disabled={formMutation.isPending}>
              {formMutation.isPending ? 'Saving…' : editing ? 'Save changes' : 'Create work order'}
            </Button>
          </>
        }
      >
        <form onSubmit={handleSubmit(onSubmitForm)} className="space-y-4" noValidate>
          <Field label="Title" required error={errors.title?.message}>
            <Input {...register('title')} placeholder="Inspect pump bearing vibration" />
          </Field>
          <Field label="Description" required error={errors.description?.message}>
            <Textarea {...register('description')} placeholder="Observed issue, scope and rationale…" />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Asset" required error={errors.asset_id?.message}>
              <Select {...register('asset_id')}>
                <option value="">Select an asset</option>
                {(assets.data ?? []).map((asset) => (
                  <option key={asset.id} value={asset.id}>
                    {asset.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Component" error={errors.component_id?.message}>
              <Select {...register('component_id')} disabled={!formAssetId}>
                <option value="">No component</option>
                {(components.data ?? []).map((component) => (
                  <option key={component.id} value={component.id}>
                    {component.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Priority" required error={errors.priority?.message}>
              <Select {...register('priority')}>
                {['Low', 'Medium', 'High', 'Critical'].map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Requested date" required error={errors.requested_date?.message}>
              <Input type="date" {...register('requested_date')} />
            </Field>
          </div>
          <Field
            label="Evidence references"
            hint="Comma-separated citation / source references from the Copilot"
            error={errors.evidence_refs?.message}
          >
            <Input {...register('evidence_refs')} placeholder="chunk-12, WO-1001" />
          </Field>
          {formMutation.isError ? (
            <p className="text-xs text-danger">{describeError(formMutation.error)}</p>
          ) : null}
          <button type="submit" className="hidden" aria-hidden="true" tabIndex={-1} />
        </form>
      </Dialog>

      {/* Detail / timeline dialog */}
      <Dialog
        open={detailOrder !== null}
        onClose={() => setDetailOrder(null)}
        title={detailOrder?.title ?? 'Work order'}
        description={detailOrder ? `${detailOrder.id} · ${detailOrder.asset_id}` : undefined}
        size="lg"
        footer={
          <Button variant="outline" onClick={() => setDetailOrder(null)}>
            Close
          </Button>
        }
      >
        {detailOrder ? (
          <div className="space-y-5">
            <div className="flex flex-wrap gap-2">
              <StatusChip status={detailOrder.status} />
              <Badge tone="neutral">{titleCase(detailOrder.priority)} priority</Badge>
              <Badge tone="neutral">Requested {detailOrder.requested_date}</Badge>
            </div>
            <div>
              <p className="eyebrow mb-1.5">Description</p>
              <p className="text-sm leading-relaxed text-muted">{detailOrder.description}</p>
            </div>
            <div>
              <p className="eyebrow mb-1.5">Evidence references</p>
              <div className="flex flex-wrap gap-1.5">
                {detailOrder.evidence_refs.length > 0 ? (
                  detailOrder.evidence_refs.map((ref) => (
                    <Badge key={ref} tone="accent">
                      {ref}
                    </Badge>
                  ))
                ) : (
                  <span className="text-xs text-subtle">None recorded</span>
                )}
              </div>
            </div>
            <div>
              <p className="eyebrow mb-3">State timeline</p>
              <Timeline order={detailOrder} />
            </div>
            <div className="rounded-lg border border-warn/25 bg-warn/[0.05] p-3 text-[11px] leading-relaxed text-warn">
              <ShieldAlert className="mr-1.5 inline h-3.5 w-3.5 align-text-bottom" />
              Decision support only — this record does not control any equipment.
            </div>
          </div>
        ) : null}
      </Dialog>

      {/* Approve / reject dialog */}
      <Dialog
        open={decisionOrder !== null}
        onClose={() => setDecisionOrder(null)}
        title={decision === 'approve' ? 'Approve work order' : 'Reject work order'}
        description={decisionOrder ? `${decisionOrder.title} · ${decisionOrder.id}` : undefined}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDecisionOrder(null)}>
              Cancel
            </Button>
            <Button
              variant={decision === 'approve' ? 'primary' : 'danger'}
              onClick={submitDecision}
              disabled={decisionMutation.isPending}
              className={cn(decision === 'reject' && 'bg-danger text-white hover:bg-danger/80')}
            >
              {decisionMutation.isPending ? 'Saving…' : decision === 'approve' ? 'Confirm approval' : 'Confirm rejection'}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <p className="text-sm text-muted">
            Record a comment for the demo audit trail. {decision === 'reject' ? 'A reason is helpful for rejected orders.' : ''}
          </p>
          <Field label="Comment" required={decision === 'reject'}>
            <Textarea
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              placeholder={decision === 'approve' ? 'Approved for scheduling in the demo flow.' : 'Reason for rejection…'}
            />
          </Field>
          {decisionMutation.isError ? (
            <p className="text-xs text-danger">{describeError(decisionMutation.error)}</p>
          ) : null}
        </div>
      </Dialog>
    </div>
  )
}
