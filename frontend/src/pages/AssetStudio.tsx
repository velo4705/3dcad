import { useEffect, useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { z } from 'zod'
import {
  Check,
  Clipboard,
  Download,
  FileImage,
  Loader2,
  Sparkles,
  UploadCloud,
  X,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { Button } from '../components/ui/button'
import { Field, Input, Textarea } from '../components/ui/input'
import { Badge } from '../components/ui/badge'
import { StatusChip } from '../components/ui/status-chip'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { useAssetJobs, useCreateAssetJob } from '../hooks/useAssets'
import { api, describeError } from '../lib/api'
import {
  cn,
  copyToClipboard,
  downloadText,
  formatDateTime,
} from '../lib/utils'
import type { AssetJob, AssetJobStatus } from '../types/api'

const MAX_FILES = 8
const MAX_FILE_BYTES = 10 * 1024 * 1024

const schema = z.object({
  asset_name: z.string().trim().min(2, 'Enter an asset name.').max(120),
  asset_type: z.string().trim().min(2, 'Enter an asset type.').max(80),
  plant: z.string().trim().min(2, 'Enter a plant name.').max(80),
  description: z.string().max(1000).optional().or(z.literal('')),
  source_notes: z.string().max(2000).optional().or(z.literal('')),
})

type FormValues = z.infer<typeof schema>

const JOB_STEPS: AssetJobStatus[] = ['Submitted', 'Preparing', 'Awaiting Review', 'Reviewed']

const SAMPLE_JOB: AssetJob = {
  id: 'SAMPLE-JOB-001',
  asset_name: 'Centrifugal Pump P-101',
  asset_type: 'Centrifugal pump',
  plant: 'Demo Plant North',
  description: 'Sample intake built from three illustrative photos of a pump skid.',
  source_notes: 'Photos are synthetic; labels and nameplates are not readable and are fabricated for the demo.',
  status: 'Reviewed',
  created_at: '2026-01-15T09:30:00Z',
  image_names: ['pump_front.jpg', 'pump_nameplate.jpg', 'pump_coupling.jpg'],
  task_prompt: [
    'SAMPLE TASK PROMPT — ILLUSTRATIVE ONLY',
    '',
    'You are given multiple photographs of an industrial centrifugal pump.',
    'Produce a component breakdown and a lightweight illustrative 3D intake model.',
    '',
    'Required output:',
    '1. Identify visible major assemblies (motor, coupling, bearing housings, casing, impeller location, seal).',
    '2. Map each part to a stable model node id from: casing, impeller, shaft, bearings, coupling, motor, seal.',
    '3. Flag any uncertain observations explicitly instead of inventing details.',
    '4. Return a structured JSON component list suitable for review by a human engineer.',
    '',
    'Constraints: do not infer engineering tolerances, do not claim CAD accuracy, and label all geometry as illustrative.',
  ].join('\n'),
}

function LifecycleStepper({ status }: { status: AssetJobStatus }) {
  if (status === 'Failed') {
    return (
      <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-xs text-danger">
        <p className="font-semibold">Job failed</p>
        <p className="mt-1 text-danger/80">
          The simulated pipeline could not finish this intake. No geometry was produced.
        </p>
      </div>
    )
  }

  const activeIndex = JOB_STEPS.indexOf(status)

  return (
    <div className="flex items-start">
      {JOB_STEPS.map((step, index) => {
        const done = index < activeIndex
        const current = index === activeIndex
        return (
          <div key={step} className="flex flex-1 items-start">
            <div className="flex min-w-0 flex-1 flex-col items-center text-center">
              <span
                className={cn(
                  'flex h-7 w-7 items-center justify-center rounded-full border text-[11px] font-semibold',
                  done && 'border-accent/40 bg-accent/15 text-accent',
                  current && 'border-accent bg-accent text-canvas',
                  !done && !current && 'border-line-strong bg-surface text-subtle',
                )}
              >
                {done ? <Check className="h-3.5 w-3.5" /> : index + 1}
              </span>
              <span
                className={cn(
                  'mt-2 text-[11px] leading-tight',
                  current ? 'font-medium text-accent-soft' : done ? 'text-ink' : 'text-subtle',
                )}
              >
                {step}
              </span>
            </div>
            {index < JOB_STEPS.length - 1 ? (
              <span
                className={cn(
                  'mt-3.5 h-px w-6 shrink-0 sm:w-10',
                  index < activeIndex ? 'bg-accent/50' : 'bg-line-strong',
                )}
              />
            ) : null}
          </div>
        )
      })}
    </div>
  )
}

export function AssetStudio() {
  const jobs = useAssetJobs()
  const createJob = useCreateAssetJob()

  const [files, setFiles] = useState<File[]>([])
  const [previews, setPreviews] = useState<Array<{ name: string; url: string; size: number }>>([])
  const [fileError, setFileError] = useState<string | null>(null)
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const [sampleMode, setSampleMode] = useState(false)
  const [copied, setCopied] = useState(false)

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      asset_name: '',
      asset_type: '',
      plant: '',
      description: '',
      source_notes: '',
    },
  })

  useEffect(() => {
    const created = files.map((file) => ({
      name: file.name,
      size: file.size,
      url: URL.createObjectURL(file),
    }))
    setPreviews(created)
    return () => created.forEach((item) => URL.revokeObjectURL(item.url))
  }, [files])

  const liveJobs = useMemo(() => jobs.data ?? [], [jobs.data])
  const selectedLiveJob = useMemo(
    () => liveJobs.find((job) => job.id === selectedJobId) ?? null,
    [liveJobs, selectedJobId],
  )
  const selectedJob: AssetJob | null = sampleMode ? SAMPLE_JOB : selectedLiveJob

  const taskPrompt = useQuery({
    queryKey: ['task-prompt', selectedLiveJob?.id],
    queryFn: () => api.getText(`/asset-jobs/${encodeURIComponent(selectedLiveJob?.id ?? '')}/task-prompt`),
    enabled: !sampleMode && Boolean(selectedLiveJob),
    retry: false,
  })

  const promptText = sampleMode
    ? SAMPLE_JOB.task_prompt
    : taskPrompt.data ?? selectedLiveJob?.task_prompt ?? ''

  const onFilesChange = (incoming: FileList | null) => {
    setFileError(null)
    if (!incoming || incoming.length === 0) return
    const next = Array.from(incoming)
    const invalidType = next.find((file) => !file.type.startsWith('image/'))
    if (invalidType) {
      setFileError(`“${invalidType.name}” is not an image. Only image files are accepted.`)
      return
    }
    const oversized = next.find((file) => file.size > MAX_FILE_BYTES)
    if (oversized) {
      setFileError(`“${oversized.name}” exceeds the 10 MB demo limit.`)
      return
    }
    const combined = [...files, ...next]
    if (combined.length > MAX_FILES) {
      setFileError(`A maximum of ${MAX_FILES} images can be attached per demo job.`)
      return
    }
    setFiles(combined)
  }

  const onSubmit = (values: FormValues) => {
    if (files.length === 0) {
      setFileError('Attach at least one image to create a demo intake job.')
      return
    }
    const form = new FormData()
    files.forEach((file) => form.append('files', file))
    form.append('asset_name', values.asset_name)
    form.append('asset_type', values.asset_type)
    form.append('plant', values.plant)
    form.append('description', values.description ?? '')
    form.append('source_notes', values.source_notes ?? '')

    createJob.mutate(form, {
      onSuccess: (job) => {
        setSelectedJobId(job.id)
        setSampleMode(false)
        setFiles([])
        reset()
        setFileError(null)
      },
    })
  }

  const handleCopy = async () => {
    const success = await copyToClipboard(promptText)
    if (success) {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    }
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Workspace · Image-to-3D intake"
        title="Asset Studio"
        description="Simulate an image-to-3D intake workflow: attach reference photos, add metadata and inspect the generated task prompt. No real 3D reconstruction runs in this POC."
        actions={
          <Button
            variant="outline"
            onClick={() => {
              setSampleMode(true)
              setSelectedJobId(null)
            }}
          >
            <Sparkles className="h-4 w-4" />
            Load sample job
          </Button>
        }
      />

      <DemoBanner
        message="Proof of concept only: uploads are stored locally by the demo backend, geometry generation is simulated, and no machine control or engineering CAD is produced."
      />

      <div className="grid gap-4 xl:grid-cols-[1fr_1fr]">
        <SectionCard
          title="New intake job"
          description="Images are validated in the browser before upload"
        >
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div>
              <p className="eyebrow mb-2">Reference images</p>
              <label
                htmlFor="studio-files"
                className="flex cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed border-line-strong bg-surface/50 px-4 py-7 text-center transition-colors hover:border-accent/50 hover:bg-line/30"
              >
                <UploadCloud className="h-6 w-6 text-accent" />
                <span className="text-sm font-medium text-ink">Choose images or drop files here</span>
                <span className="text-[11px] text-subtle">
                  PNG, JPG, WEBP · max {MAX_FILES} files · 10 MB each
                </span>
                <input
                  id="studio-files"
                  type="file"
                  accept="image/*"
                  multiple
                  className="sr-only"
                  onChange={(event) => onFilesChange(event.target.files)}
                />
              </label>
              {fileError ? <p className="mt-2 text-xs text-danger">{fileError}</p> : null}
              {previews.length > 0 ? (
                <div className="mt-3 grid grid-cols-4 gap-2">
                  {previews.map((preview, index) => (
                    <div
                      key={`${preview.name}-${index}`}
                      className="group relative overflow-hidden rounded-lg border border-line bg-surface"
                    >
                      <img
                        src={preview.url}
                        alt={preview.name}
                        className="h-20 w-full object-cover"
                      />
                      <button
                        type="button"
                        aria-label={`Remove ${preview.name}`}
                        onClick={() => {
                          setFileError(null)
                          setFiles((current) => current.filter((_, i) => i !== index))
                        }}
                        className="absolute right-1 top-1 rounded-md bg-canvas/85 p-1 text-muted transition-colors hover:text-danger"
                      >
                        <X className="h-3 w-3" />
                      </button>
                      <p className="truncate px-1.5 py-1 text-[9px] text-subtle" title={preview.name}>
                        {preview.name}
                      </p>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Asset name" required error={errors.asset_name?.message}>
                <Input {...register('asset_name')} placeholder="e.g. Centrifugal Pump P-101" />
              </Field>
              <Field label="Asset type" required error={errors.asset_type?.message}>
                <Input {...register('asset_type')} placeholder="e.g. Centrifugal pump" />
              </Field>
              <Field label="Plant" required error={errors.plant?.message}>
                <Input {...register('plant')} placeholder="e.g. Demo Plant North" />
              </Field>
              <Field label="Source notes" error={errors.source_notes?.message}>
                <Input {...register('source_notes')} placeholder="Photo conditions, labels, caveats" />
              </Field>
            </div>

            <Field label="Description" error={errors.description?.message}>
              <Textarea
                {...register('description')}
                placeholder="Describe what the images show (demo metadata only)."
                className="min-h-[80px]"
              />
            </Field>

            {createJob.isError ? (
              <ErrorState
                title="Job creation failed"
                message={describeError(createJob.error)}
                onRetry={() => createJob.reset()}
              />
            ) : null}

            <div className="flex items-center justify-between gap-3 border-t border-line pt-4">
              <p className="text-[11px] text-subtle">No external services are contacted.</p>
              <Button type="submit" disabled={createJob.isPending}>
                {createJob.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <UploadCloud className="h-4 w-4" />
                )}
                {createJob.isPending ? 'Submitting…' : 'Create demo job'}
              </Button>
            </div>
          </form>
        </SectionCard>

        <div className="space-y-4">
          <SectionCard
            title="Job lifecycle"
            description={sampleMode ? 'Illustrative sample — not a real job' : 'Local job status from the demo backend'}
            action={
              selectedJob ? (
                <Badge tone={sampleMode ? 'violet' : 'cyan'}>{sampleMode ? 'Sample' : 'Live demo job'}</Badge>
              ) : null
            }
          >
            {!selectedJob ? (
              <EmptyState
                title="No job selected"
                description="Create a job or load the sample to inspect its lifecycle and task prompt."
                icon={<FileImage className="h-5 w-5" />}
              />
            ) : (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-ink">{selectedJob.asset_name}</p>
                    <p className="mt-0.5 font-mono text-[11px] text-subtle">{selectedJob.id}</p>
                  </div>
                  <StatusChip status={selectedJob.status} />
                </div>
                <LifecycleStepper status={selectedJob.status} />
                <div className="grid gap-3 rounded-lg border border-line bg-surface/60 p-3 sm:grid-cols-2">
                  <div>
                    <p className="eyebrow">Asset type</p>
                    <p className="mt-1 text-xs text-ink">{selectedJob.asset_type}</p>
                  </div>
                  <div>
                    <p className="eyebrow">Plant</p>
                    <p className="mt-1 text-xs text-ink">{selectedJob.plant}</p>
                  </div>
                  <div>
                    <p className="eyebrow">Created</p>
                    <p className="mt-1 text-xs text-ink">{formatDateTime(selectedJob.created_at)}</p>
                  </div>
                  <div>
                    <p className="eyebrow">Images</p>
                    <p className="mt-1 text-xs text-ink">{selectedJob.image_names.length} attached</p>
                  </div>
                </div>
              </div>
            )}
          </SectionCard>

          <SectionCard
            title="Task prompt preview"
            description="Prompt sent to the simulated image-to-3D pipeline"
            action={
              selectedJob ? (
                <div className="flex gap-2">
                  <Button variant="ghost" size="sm" onClick={() => void handleCopy()}>
                    {copied ? <Check className="h-3.5 w-3.5" /> : <Clipboard className="h-3.5 w-3.5" />}
                    {copied ? 'Copied' : 'Copy'}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => downloadText(`${selectedJob.id}-task-prompt.txt`, promptText)}
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download
                  </Button>
                </div>
              ) : null
            }
          >
            {!selectedJob ? (
              <p className="text-sm text-subtle">Select a job to preview its task prompt.</p>
            ) : taskPrompt.isFetching && !sampleMode ? (
              <p className="text-sm text-subtle">Loading prompt…</p>
            ) : promptText ? (
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-canvas/70 p-4 font-mono text-[11px] leading-relaxed text-muted">
                {promptText}
              </pre>
            ) : (
              <p className="text-sm text-subtle">No task prompt returned for this job.</p>
            )}
          </SectionCard>
        </div>
      </div>

      <SectionCard title="Recent demo jobs" description="Stored locally by the demo backend">
        {jobs.isPending ? (
          <p className="text-sm text-subtle">Loading jobs…</p>
        ) : jobs.isError ? (
          <ErrorState
            message={describeError(jobs.error)}
            onRetry={() => void jobs.refetch()}
          />
        ) : liveJobs.length === 0 ? (
          <EmptyState
            title="No jobs yet"
            description="Create your first simulated intake job using the form above."
            icon={<FileImage className="h-5 w-5" />}
          />
        ) : (
          <div className="space-y-2">
            {liveJobs.map((job) => (
              <button
                key={job.id}
                type="button"
                onClick={() => {
                  setSampleMode(false)
                  setSelectedJobId(job.id)
                }}
                className={cn(
                  'flex w-full flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 text-left transition-colors',
                  selectedJobId === job.id && !sampleMode
                    ? 'border-accent/40 bg-accent/[0.07]'
                    : 'border-line bg-surface/60 hover:border-line-strong',
                )}
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{job.asset_name}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-subtle">
                    {job.id} · {formatDateTime(job.created_at)}
                  </p>
                </div>
                <StatusChip status={job.status} />
              </button>
            ))}
          </div>
        )}
      </SectionCard>
    </div>
  )
}
