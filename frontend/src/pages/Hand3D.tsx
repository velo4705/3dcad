import { useMemo, useRef, useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Box, Hand, ImagePlus, Loader2, X } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { GeneratedModel, type ModelSample } from '../components/three/GeneratedModel'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { ErrorState } from '../components/ui/error-state'
import { Field, Input } from '../components/ui/input'
import { Select } from '../components/ui/select'
import { api, describeError } from '../lib/api'
import {
  useBurnAiAnalysis,
  useHandAiReconstruction,
  useHandReconstruction,
  useModelAiEstimate,
  useModelImport,
  usePanoramaReconstruction,
} from '../hooks/useConversion'
import type { BurnAiStatus, HandReconstructionResult } from '../types/api'

// Lund--Browder surface segments (mirrors backend body_segments.py).
// Empty value = established hand/forearm model (photographed side = 1/6 of part).
const BODY_SEGMENTS: Array<{ id: string; label: string }> = [
  { id: '', label: 'Hand / forearm (default)' },
  { id: 'head_anterior', label: 'Head — anterior' },
  { id: 'head_posterior', label: 'Head — posterior' },
  { id: 'neck_anterior', label: 'Neck — anterior' },
  { id: 'neck_posterior', label: 'Neck — posterior' },
  { id: 'trunk_anterior', label: 'Trunk — anterior' },
  { id: 'trunk_posterior', label: 'Trunk — posterior' },
  { id: 'buttock', label: 'Buttock (one side)' },
  { id: 'upper_arm_anterior', label: 'Upper arm — anterior' },
  { id: 'upper_arm_posterior', label: 'Upper arm — posterior' },
  { id: 'forearm_anterior', label: 'Forearm — anterior' },
  { id: 'forearm_posterior', label: 'Forearm — posterior' },
  { id: 'thigh_anterior', label: 'Thigh — anterior' },
  { id: 'thigh_posterior', label: 'Thigh — posterior' },
  { id: 'lower_leg_anterior', label: 'Lower leg — anterior' },
  { id: 'lower_leg_posterior', label: 'Lower leg — posterior' },
  { id: 'foot_dorsal', label: 'Foot — dorsal' },
  { id: 'foot_plantar', label: 'Foot — plantar' },
  { id: 'genitalia', label: 'Genitalia / perineum' },
]

/** Percent of the photographed hand/forearm surface flagged as burned. */
function partBurnPercent(hand: HandReconstructionResult['hand']): number | undefined {
  if (hand.injury_surface_ratio !== undefined) {
    return Math.round(hand.injury_surface_ratio * 100)
  }
  if (hand.injury_area_cm2 !== undefined && hand.injury_visible_area_cm2) {
    return Math.round((100 * hand.injury_area_cm2) / hand.injury_visible_area_cm2)
  }
  return undefined
}

function rgbHsv(rgb: number[]): [number, number, number] {
  const [r, g, b] = rgb.map((value) => value / 255)
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const delta = max - min
  let hue = 0
  if (delta > 0) {
    if (max === r) hue = ((g - b) / delta) % 6
    else if (max === g) hue = (b - r) / delta + 2
    else hue = (r - g) / delta + 4
    hue *= 60
    if (hue < 0) hue += 360
  }
  return [Math.round(hue), Math.round(max ? (delta / max) * 100 : 0), Math.round(max * 100)]
}

function redness(rgb: number[]): number {
  return rgb[0] - (rgb[1] + rgb[2]) / 2
}

function percent(value?: number): string {
  return value === undefined ? 'n/a' : `${Math.round(value * 100)}%`
}

/** TBSA percentages are tiny for hand burns; never collapse them to 0.000%. */
function formatTbsa(value: number): string {
  if (value === 0) return '0'
  if (value < 0.1) return `${Number(value.toFixed(4))}`
  if (value < 10) return `${Number(value.toFixed(2))}`
  return `${Number(value.toFixed(1))}`
}

function rgbCss(values?: number[]): string {
  return values?.length === 3 ? `rgb(${values.map((v) => Math.round(v)).join(' ')})` : 'transparent'
}

const MODEL_SUFFIXES = ['.glb', '.gltf', '.obj', '.ply', '.stl', '.off']

function isModelFile(file: File | null): boolean {
  if (!file) return false
  const name = file.name.toLowerCase()
  return MODEL_SUFFIXES.some((suffix) => name.endsWith(suffix))
}

function severityTone(severity?: string): 'ok' | 'neutral' | 'warn' | 'danger' {
  if (severity === 'severe') return 'danger'
  if (severity === 'moderate') return 'warn'
  if (severity === 'mild') return 'neutral'
  return 'ok'
}

function severityPanel(severity?: string): string {
  if (severity === 'severe') return 'border-danger/25 bg-danger/[0.06] text-danger'
  if (severity === 'moderate') return 'border-warn/25 bg-warn/[0.06] text-warn'
  return 'border-line bg-surface/40 text-muted'
}

/** Colour under the pointer, with the same redness comparison used for the flag. */
function SampleChip({
  sample,
  skinRgb,
  hiddenUvBbox,
}: {
  sample: ModelSample
  skinRgb?: number[]
  hiddenUvBbox?: [number, number, number, number] | null
}) {
  const [u, v] = sample.uv
  const unobserved =
    hiddenUvBbox !== undefined &&
    hiddenUvBbox !== null &&
    u >= hiddenUvBbox[0] &&
    u <= hiddenUvBbox[2] &&
    v >= hiddenUvBbox[1] &&
    v <= hiddenUvBbox[3]
  if (unobserved) {
    return (
      <span className="rounded-md border border-line-strong bg-canvas/85 px-2.5 py-1.5 text-[10px] text-subtle backdrop-blur-sm">
        Unobserved side · no photo pixels
      </span>
    )
  }
  const [hue, saturation, value] = rgbHsv(sample.rgb)
  const delta = skinRgb ? Math.round(redness(sample.rgb) - redness(skinRgb)) : undefined
  return (
    <span className="rounded-md border border-line-strong bg-canvas/85 px-2.5 py-1.5 font-mono text-[10px] text-ink backdrop-blur-sm">
      RGB {sample.rgb.join(', ')} · H {hue}° S {saturation}% V {value}%
      {delta !== undefined ? ` · redness ${delta > 0 ? '+' : ''}${delta} vs skin` : ''}
    </span>
  )
}

/** Burn triage summary shared by the manual and AI result cards. */
function BurnTriagePanel({
  hand,
  weightKg,
}: {
  hand: HandReconstructionResult['hand']
  weightKg?: number
}) {
  const burn = hand.burn_colour
  if (!burn) return null
  return (
    <>
      <div className={`mt-3 rounded-lg border px-3 py-2.5 ${severityPanel(burn.severity)}`} role="note">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold">
            Burn triage aid:{' '}
            {burn.severity === 'none' ? 'no burn-like colour above the floor' : burn.severity}
          </span>
          <Badge tone={severityTone(burn.severity)}>colour heuristic</Badge>
          {hand.injury_flag === 'possible' && burn.degree_impression ? (
            <Badge tone="neutral">degree: {burn.degree_impression} (appearance only)</Badge>
          ) : null}
        </div>
        <p className="mt-1 text-[11px] leading-relaxed opacity-90">
          {hand.injury_flag === 'possible'
            ? `${partBurnPercent(hand) ?? Math.round((hand.injury_roi_ratio ?? 0) * 100)}% of the photographed hand/forearm surface shows burn-like colour · ${hand.injury_area_cm2 ?? 0} cm² of ${hand.injury_visible_area_cm2 ?? 0} cm²${
                hand.tbsa_illustrative_percent !== undefined
                  ? ` · ≈${formatTbsa(hand.tbsa_illustrative_percent)}% of total body surface (TBSA)`
                  : ''
              }.`
            : 'No coherent burn-like colour region passed the 2% reporting floor.'}{' '}
          Aid for visual triage, not a diagnosis: confirm clinically.
        </p>
        {burn.flagged_rgb ? (
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px]">
            <span className="flex items-center gap-1.5">
              <span
                className="h-3 w-3 rounded-sm border border-black/20"
                style={{ background: rgbCss(burn.skin_rgb) }}
              />
              skin
            </span>
            <span className="flex items-center gap-1.5">
              <span
                className="h-3 w-3 rounded-sm border border-black/20"
                style={{ background: rgbCss(burn.flagged_rgb) }}
              />
              flagged
            </span>
            {burn.core_rgb?.length === 3 ? (
              <span className="flex items-center gap-1.5">
                <span
                  className="h-3 w-3 rounded-sm border border-black/20"
                  style={{ background: rgbCss(burn.core_rgb) }}
                />
                core RGB {burn.core_rgb.join(', ')}
              </span>
            ) : null}
            <span>
              redness {burn.redness_delta !== undefined && burn.redness_delta > 0 ? '+' : ''}
              {burn.redness_delta} · brightness {burn.value_ratio}×
              {burn.core_delta_e !== undefined ? ` · core ΔE ${burn.core_delta_e}` : ''}
            </span>
          </div>
        ) : null}
      </div>
      {hand.tbsa_illustrative_percent !== undefined && hand.injury_flag === 'possible' ? (
        <p className="mt-1 text-[11px] text-subtle">
          ≈ {formatTbsa(hand.tbsa_illustrative_percent)}% TBSA —{' '}
          {hand.tbsa_note ??
            'an illustrative convention, not a clinical TBSA estimate. Exclude superficial erythema from TBSA per BMJ guidance.'}
        </p>
      ) : null}
      {weightKg !== undefined && weightKg > 0 &&
      hand.tbsa_illustrative_percent !== undefined &&
      hand.tbsa_illustrative_percent > 0 &&
      hand.tbsa_illustrative_percent < 15 &&
      hand.injury_flag === 'possible' ? (
        <p className="mt-1 text-[11px] text-subtle">
          Parkland guideline applies from 15% TBSA (adult resuscitation range) — this estimate
          is below that range.
        </p>
      ) : null}
      {weightKg !== undefined && weightKg > 0 &&
      hand.tbsa_illustrative_percent !== undefined &&
      hand.tbsa_illustrative_percent >= 15 &&
      hand.injury_flag === 'possible' ? (
        <p className="mt-1 text-[11px] text-subtle">
          Parkland guideline (informational, ≥15% TBSA adult range):{' '}
          {Math.round(4 * hand.tbsa_illustrative_percent * weightKg)} mL in 24 h
          (half in the first 8 h) for {weightKg} kg — titrate to urine output
          0.5–1.0 mL/kg/h in adults; not a prescription.
        </p>
      ) : null}
    </>
  )
}

export function Hand3D() {
  const [photos, setPhotos] = useState<Array<{ file: File; url: string }>>([])
  const [detail, setDetail] = useState('balanced')
  const [forearmMode, setForearmMode] = useState<'wrist' | 'full'>('wrist')
  const [bodySegment, setBodySegment] = useState('')
  const [ageBand, setAgeBand] = useState('adult')
  const [targetLength, setTargetLength] = useState('180')
  const [sample, setSample] = useState<ModelSample | null>(null)
  const [result, setResult] = useState<HandReconstructionResult | null>(null)
  const [aiMode, setAiMode] = useState(false)
  const [cleanup, setCleanup] = useState(false)
  const [weightKg, setWeightKg] = useState('')
  const [inputMode, setInputMode] = useState<'photos' | '3d'>('photos')
  const [input3dFile, setInput3dFile] = useState<File | null>(null)
  const [unitScale, setUnitScale] = useState('1')
  const [input3dResult, setInput3dResult] = useState<HandReconstructionResult | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const input3dRef = useRef<HTMLInputElement>(null)
  const reconstruct = useHandReconstruction()
  const modelImport = useModelImport()
  const modelAiEstimate = useModelAiEstimate()
  const panorama = usePanoramaReconstruction()
  const ai = useBurnAiAnalysis()
  const aiReconstruct = useHandAiReconstruction()
  const aiStatus = useQuery({
    queryKey: ['hand', 'ai', 'status'],
    queryFn: () => api.get<BurnAiStatus>('/photogrammetry/burn/ai/status'),
    staleTime: 60_000,
    retry: false,
  })
  const aiReconstructStatus = useQuery({
    queryKey: ['hand', 'ai', 'reconstruct', 'status'],
    queryFn: () =>
      api.get<{ status: string; model_present: boolean }>('/photogrammetry/hand/ai/status'),
    staleTime: 60_000,
    retry: false,
  })
  const aiConfigured = aiStatus.data?.configured === true
  const aiReconstructReady = aiReconstructStatus.data?.status === 'ok'
  const pending = reconstruct.isPending
  const error = reconstruct.error
  const status = useQuery({
    queryKey: ['hand', 'status'],
    queryFn: () => api.get<{ status: string; landmarks_per_hand: number }>('/photogrammetry/hand/status'),
    staleTime: 30_000,
    retry: false,
  })
  const workerState = status.isPending
    ? 'checking'
    : status.isError
      ? 'unreachable'
      : status.data?.status === 'ok'
        ? 'ready'
        : 'model-missing'

  const addPhotos = (incoming: FileList | null) => {
    if (!incoming) return
    const additions = Array.from(incoming)
      .filter((file) => file.type.startsWith('image/'))
      .map((file) => ({ file, url: URL.createObjectURL(file) }))
    if (!additions.length) return
    setPhotos((current) => [...current, ...additions])
    setResult(null)
  }

  const removePhoto = (index: number) => {
    URL.revokeObjectURL(photos[index].url)
    setPhotos((current) => current.filter((_, position) => position !== index))
    setResult(null)
  }

  const runAi = (data: HandReconstructionResult) => {
    if (!photos.length) return
    const manual = {
      severity: data.hand.burn_colour?.severity ?? 'none',
      roi_ratio: data.hand.injury_roi_ratio,
      skin_rgb: data.hand.burn_colour?.skin_rgb,
      flagged_rgb: data.hand.burn_colour?.flagged_rgb,
      redness_delta: data.hand.burn_colour?.redness_delta,
    }
    ai.reset()
    // One CPU-heavy step at a time: build the AI model first, then let the
    // vision model scan the burn. Running both together lags the machine.
    aiReconstruct.mutate(
      {
        files: photos.map((photo) => photo.file),
        detail,
        targetLengthMm: Number.parseFloat(targetLength),
        cleanup,
        cleanupEngine: 'auto',
      },
      {
        onSettled: () => {
          if (aiConfigured && photos.length) {
            ai.mutate({ file: photos[0].file, manual })
          }
        },
      },
    )
  }

  const toggleAi = (enabled: boolean) => {
    setAiMode(enabled)
    setSample(null)
    if (enabled && result) runAi(result)
  }

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (inputMode === '3d') {
      if (!input3dFile) return
      setInput3dResult(null)
      modelAiEstimate.reset()
      if (isModelFile(input3dFile)) {
        const file = input3dFile
        modelImport.mutate(
          { file, unitScaleMm: Number.parseFloat(unitScale) },
          {
            onSuccess: (data) => {
              setInput3dResult(data)
              // Sequential: mesh first, then the AI burn scan.
              if (aiConfigured) modelAiEstimate.mutate({ file })
            },
          },
        )
      } else {
        panorama.mutate(
          {
            file: input3dFile,
            detail,
            targetLengthMm: Number.parseFloat(targetLength),
            forearmMm: forearmMode === 'wrist' ? 0 : 500,
          },
          { onSuccess: setInput3dResult },
        )
      }
      return
    }
    if (!photos.length) return
    ai.reset()
    aiReconstruct.reset()
    reconstruct.mutate(
      {
        files: photos.map((photo) => photo.file),
        detail,
        targetLengthMm: Number.parseFloat(targetLength),
        forearmMm: forearmMode === 'wrist' ? 0 : 500,
        cleanup,
        cleanupEngine: 'auto',
        bodySegment,
        ageBand,
      },
      {
        onSuccess: (data) => {
          setResult(data)
          setSample(null)
          if (aiMode) runAi(data)
        },
      },
    )
  }

  const modelUrl = useMemo(() => (
    result ? `data:model/gltf-binary;base64,${result.artifacts_base64.glb}` : ''
  ), [result])

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Medical · Forensics · Burn assessment"
        title="Hand / Forearm Burn Assessment"
        description="Build a smooth textured 3D hand or forearm surface from photos. A forensic triage aid for burn-like colour on the photographed surface. Local segmentation and landmarks — no paid API."
      />
      <DemoBanner
        message="Photo-matched volumetric surface, not a dimensional or medical model. Only the photographed side is observed; the opposite side is estimated. Source pixels are the texture, and suspected spots are reported separately, never repainted."
      />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <SectionCard
          title="Hand capture"
          description="Upload 2–5 photos of the hand and forearm"
          action={
            workerState === 'ready' ? (
              <Badge tone="ok" dot>Landmarker ready</Badge>
            ) : workerState === 'checking' ? (
              <Badge tone="neutral" dot>Checking worker…</Badge>
            ) : workerState === 'model-missing' ? (
              <Badge tone="warn" dot>Model not downloaded</Badge>
            ) : (
              <Badge tone="warn" dot>Worker not reachable</Badge>
            )
          }
        >
          {workerState === 'unreachable' ? (
            <div className="mb-4 rounded-lg border border-warn/25 bg-warn/[0.06] px-3 py-2 text-[11px] leading-relaxed text-warn" role="note">
              Hand 3D runs on the local photogrammetry worker, and it is not reachable from this
              page. Start the stack with <code className="font-mono">./scripts/dev.sh start</code>{' '}
              (worker on port 8010). A hosted deployment can only use it when{' '}
              <code className="font-mono">PHOTOGRAMMETRY_WORKER_URL</code> points at a reachable
              worker.
            </div>
          ) : null}
          {workerState === 'model-missing' ? (
            <div className="mb-4 rounded-lg border border-warn/25 bg-warn/[0.06] px-3 py-2 text-[11px] leading-relaxed text-warn" role="note">
              The worker is up, but the hand landmark model has not been downloaded yet. It
              downloads on first use; check the worker logs if this persists.
            </div>
          ) : null}
          <form onSubmit={submit} className="space-y-4">
            <div className="grid grid-cols-2 gap-2">
              <Button
                type="button"
                variant={inputMode === 'photos' ? 'primary' : 'outline'}
                onClick={() => setInputMode('photos')}
              >
                <ImagePlus className="h-4 w-4" /> 2D photos
              </Button>
              <Button
                type="button"
                variant={inputMode === '3d' ? 'primary' : 'outline'}
                onClick={() => setInputMode('3d')}
              >
                <Box className="h-4 w-4" /> 3D input
              </Button>
            </div>

            {inputMode === 'photos' ? (
              <>
                <input
                  ref={inputRef}
                  type="file"
                  accept="image/*"
                  multiple
                  className="sr-only"
                  onChange={(event) => addPhotos(event.target.files)}
                />
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  className="flex w-full flex-col items-center gap-2 rounded-lg border border-dashed border-line-strong bg-surface/40 p-6 text-center transition-colors hover:border-accent/60"
                >
                  <ImagePlus className="h-6 w-6 text-accent" />
                  <span className="text-sm text-ink">Choose hand or forearm photos</span>
                  <span className="text-[11px] text-subtle">JPG, PNG or WEBP · 2–5 images</span>
                </button>

                {photos.length ? (
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {photos.map((photo, index) => (
                      <div key={photo.url} className="relative rounded-lg border border-line bg-surface/50 p-2">
                        <img src={photo.url} alt={`Hand view ${index + 1}`} className="h-20 w-full rounded object-cover" />
                        <button
                          type="button"
                          onClick={() => removePhoto(index)}
                          aria-label={`Remove hand view ${index + 1}`}
                          className="absolute right-1 top-1 rounded bg-canvas/80 p-1 text-subtle hover:text-danger"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    ))}
                  </div>
                ) : null}
              </>
            ) : (
              <>
                <input
                  ref={input3dRef}
                  type="file"
                  accept=".glb,.gltf,.obj,.ply,.stl,.off,.zip,image/*"
                  className="sr-only"
                  onChange={(event) => {
                    setInput3dFile(event.target.files?.[0] ?? null)
                    setInput3dResult(null)
                    modelAiEstimate.reset()
                  }}
                />
                <button
                  type="button"
                  onClick={() => input3dRef.current?.click()}
                  className="flex w-full flex-col items-center gap-2 rounded-lg border border-dashed border-line-strong bg-surface/40 p-6 text-center transition-colors hover:border-accent/60"
                >
                  <Box className="h-6 w-6 text-accent" />
                  <span className="text-sm text-ink">Choose a 3D model or panorama photo</span>
                  <span className="text-[11px] text-subtle">
                    GLB, GLTF, OBJ, PLY, STL, OFF, ZIP · or a JPG/PNG/WEBP panorama
                  </span>
                </button>
                {input3dFile ? (
                  <span className="font-mono text-[11px] text-muted">{input3dFile.name}</span>
                ) : null}
                {isModelFile(input3dFile) ? (
                  <Field
                    label="Model unit scale"
                    hint="Millimetres per model unit; Meshroom often exports metres, so use 1000"
                  >
                    <Input
                      type="number"
                      min="0.001"
                      step="any"
                      value={unitScale}
                      onChange={(event) => setUnitScale(event.target.value)}
                    />
                  </Field>
                ) : null}
              </>
            )}

            <Field label="Mesh detail" hint="Higher detail increases subdivisions">
              <Select value={detail} onChange={(event) => setDetail(event.target.value)}>
                <option value="draft">Draft — ~140 sub</option>
                <option value="balanced">Balanced — ~200 sub</option>
                <option value="ultra">Ultra — ~250 sub</option>
              </Select>
            </Field>
            <Field
              label="Analysis mode"
              hint={
                aiReconstructReady
                  ? aiConfigured
                    ? 'Manual colour analysis, plus AI reconstruction (SAM) and a MedGemma second opinion. CPU-heavy: expect 1–3 minutes and high CPU use.'
                    : 'Manual colour analysis plus AI reconstruction (SAM); set AI_VISION_MODEL to add a burn second opinion'
                  : 'Manual colour analysis; AI reconstruction needs the SAM runtime in the worker'
              }
            >
              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border border-line bg-surface/40 px-3 py-2 text-xs">
                <span className="font-medium text-ink">
                  {aiMode ? 'Manual + AI comparison' : 'Manual · no AI (default)'}
                </span>
                <label
                  className={
                    aiReconstructReady
                      ? 'flex items-center gap-2 text-muted'
                      : 'flex cursor-not-allowed items-center gap-2 text-subtle'
                  }
                >
                  <input
                    type="checkbox"
                    checked={aiMode}
                    disabled={!aiReconstructReady}
                    onChange={(event) => toggleAi(event.target.checked)}
                    className="h-3.5 w-3.5 accent-accent"
                  />
                  AI mode
                  {aiReconstructReady ? null : (
                    <span className="text-[10px] uppercase tracking-wide">unavailable</span>
                  )}
                </label>
              </div>
            </Field>
            <Field
              label="Patient weight (kg)"
              hint="Optional, for the Parkland fluid guideline only"
            >
              <Input
                type="number"
                min="1"
                step="0.5"
                value={weightKg}
                onChange={(event) => setWeightKg(event.target.value)}
                placeholder="e.g. 70"
              />
            </Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field
                label="Body part"
                hint="Lund–Browder surface for TBSA; hand stays the default model"
              >
                <Select value={bodySegment} onChange={(event) => setBodySegment(event.target.value)}>
                  {BODY_SEGMENTS.map((segment) => (
                    <option key={segment.id || 'default'} value={segment.id}>
                      {segment.label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field
                label="Age band"
                hint="Affects head, thigh and lower-leg percentages (Lund–Browder)"
              >
                <Select value={ageBand} onChange={(event) => setAgeBand(event.target.value)}>
                  <option value="adult">Adult</option>
                  <option value="15">15 years</option>
                  <option value="10">10 years</option>
                  <option value="5">5 years</option>
                  <option value="1">1 year</option>
                  <option value="0">&lt; 1 year</option>
                </Select>
              </Field>
            </div>
            <label className="flex items-center gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={cleanup}
                onChange={(event) => setCleanup(event.target.checked)}
                className="h-4 w-4 accent-accent"
              />
              Clean mesh (Blender if installed, otherwise Trimesh)
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Target length" hint="Hand length (wrist to middle fingertip); forearm length when only a forearm is shown">
                <Input type="number" min="20" max="500" step="5" value={targetLength} onChange={(event) => setTargetLength(event.target.value)} />
              </Field>
              <Field label="Max forearm length" hint="Wrist keeps the hand only; full reads to the edge of the photo">
                <Select value={forearmMode} onChange={(event) => setForearmMode(event.target.value as 'wrist' | 'full')}>
                  <option value="wrist">Wrist length (full hand)</option>
                  <option value="full">Full forearm (till end of photo)</option>
                </Select>
              </Field>
            </div>

            {error ? (
              <ErrorState
                title="Hand reconstruction failed"
                message={describeError(error)}
                onRetry={() => reconstruct.reset()}
              />
            ) : null}

            <Button
              type="submit"
              disabled={
                inputMode === '3d'
                  ? !input3dFile || modelImport.isPending || panorama.isPending || status.isError
                  : !photos.length || pending || status.isError
              }
            >
              {pending || modelImport.isPending || panorama.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Hand className="h-4 w-4" />
              )}
              {inputMode === '3d'
                ? modelImport.isPending || panorama.isPending
                  ? 'Processing 3D input…'
                  : 'Generate from 3D input'
                : pending
                  ? 'Building hand…'
                  : 'Generate 3D hand'}
            </Button>
          </form>
        </SectionCard>

        <SectionCard
          title="3D hand or forearm"
          description="Watertight surface matched to the photographed hand or forearm"
          action={result ? <Badge tone="ok" dot>Preview ready</Badge> : undefined}
        >
          {result ? (
            <>
              {aiMode ? (
                <div className="flex h-[460px] items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 px-6 text-center text-xs text-subtle md:h-[560px]">
                  AI mode is on: the AI reconstruction viewer replaces this one, so only one
                  3D view stays loaded. Untick AI mode to see the manual mesh again.
                </div>
              ) : (
                <GeneratedModel
                  url={modelUrl}
                  note="Reconstructed from photographed pixels · heuristic, not a validated 3D or medical model"
                  onSample={setSample}
                  overlay={
                    sample ? (
                      <SampleChip
                        sample={sample}
                        skinRgb={result.hand.burn_colour?.skin_rgb}
                        hiddenUvBbox={result.hand.hidden_uv_bbox}
                      />
                    ) : undefined
                  }
                />
              )}
              <BurnTriagePanel
                hand={result.hand}
                weightKg={Number.parseFloat(weightKg) || undefined}
              />
              <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-muted sm:grid-cols-4">
                <span>Watertight: {String(result.watertight)}</span>
                <span>Faces: {result.faces}</span>
                {result.cleanup ? (
                  <span>
                    Cleanup: {result.cleanup.engine ?? 'none'}
                    {result.cleanup.error ? ` · ${result.cleanup.error}` : ''}
                  </span>
                ) : null}
                <span>
                  {result.hand.body_segment
                    ? `${result.hand.body_segment} (silhouette only)`
                    : result.hand.subject === 'forearm'
                      ? 'Forearm only (no hand detected)'
                      : result.hand.landmarks === 0
                        ? 'Hand (silhouette only, no landmarks)'
                        : `Hand: ${result.hand.handedness}`}
                </span>
                {result.hand.sub ? <span>Sub: {result.hand.sub}</span> : null}
                <span>Source: {result.hand.source ?? 'photo'}</span>
                {result.hand.body_segment ? (
                  <span>
                    Segment: {result.hand.body_segment} ({result.hand.age_band ?? 'adult'})
                  </span>
                ) : null}
                {result.hand.hands_excluded ? (
                  <span>Overlapping hands excluded: {result.hand.hands_excluded}</span>
                ) : null}
                <span>
                  Texture:{' '}
                  {result.hand.texture_preserves_source_pixels
                    ? 'source pixels'
                    : result.hand.textured
                      ? 'photo colours'
                      : 'plain'}
                </span>
                <span>
                  Accuracy:{' '}
                  {result.hand.accuracy_percent !== undefined
                    ? `${result.hand.accuracy_percent}%`
                    : 'n/a'}
                </span>
                <span>
                  Texture coverage: {percent(result.hand.texture_coverage)}
                </span>
                {result.hand.subject === 'hand' ? (
                  <span>
                    Hand detection: {percent(result.hand.hand_detection_score)}
                  </span>
                ) : null}
                <span>
                  Surface: {percent(result.hand.observed_surface_fraction)} observed ·{' '}
                  {percent(result.hand.estimated_surface_fraction)} estimated
                </span>
                <span>
                  Spots flagged:{' '}
                  {result.hand.injury_flag === 'possible'
                    ? `possible (${partBurnPercent(result.hand) ?? Math.round((result.hand.injury_roi_ratio ?? 0) * 100)}% of surface)`
                    : 'none'}
                </span>
                {result.hand.burn_colour ? (
                  <>
                    {result.hand.burn_colour.skin_rgb ? (
                      <span>
                        Skin pixels: RGB {result.hand.burn_colour.skin_rgb.join(', ')} · HSV{' '}
                        {result.hand.burn_colour.skin_hsv?.join(', ')}
                      </span>
                    ) : null}
                    {result.hand.burn_colour.flagged_rgb ? (
                      <span>
                        Flagged pixels: RGB {result.hand.burn_colour.flagged_rgb.join(', ')} · HSV{' '}
                        {result.hand.burn_colour.flagged_hsv?.join(', ')}
                      </span>
                    ) : null}
                  </>
                ) : null}
                <span>
                  Flagged area:{' '}
                  {result.hand.injury_area_cm2 !== undefined
                    ? `${result.hand.injury_area_cm2} cm² of ${result.hand.injury_visible_area_cm2 ?? 0} cm² visible`
                    : 'n/a'}
                </span>
                <span>
                  Forearm:{' '}
                  {result.hand.forearm_mm
                    ? `${Math.round(result.hand.forearm_mm)} mm (${
                        result.hand.subject === 'forearm'
                          ? 'assumed scale'
                          : result.hand.forearm_source ?? 'photo'
                      })`
                    : 'not visible'}
                </span>
                <span>
                  Visible side:{' '}
                  {result.hand.visible_side === 'both'
                    ? 'front + back (two views)'
                    : result.hand.visible_side === 'front'
                      ? 'front (palm)'
                      : result.hand.visible_side === 'back'
                        ? 'back (dorsum)'
                        : 'not determined'}
                </span>
              </div>
              <p className="mt-2 text-[11px] text-subtle">
                {result.hand.subject === 'forearm'
                  ? `Forearm-only input · ${result.hand.detail} detail. Scale assumed from the target length.`
                  : `${result.hand.landmarks} landmarks · ${result.hand.detections} detection(s) · ${result.hand.detail} detail.`}{' '}
                {result.hand.hidden_side === 'second-view'
                  ? 'Opposite side textured from the second view (assignment inferred).'
                  : result.hand.hidden_side === 'untextured-white'
                    ? 'Opposite side is estimated in shape and left untextured (white), never mirrored.'
                    : 'Opposite side is estimated.'}{' '}
                {result.hand.accuracy_basis ? `Accuracy: ${result.hand.accuracy_basis}.` : ''}{' '}
                Colour flags are visual triage only (heuristic, no validated accuracy score), not a
                medical finding.
              </p>
            </>
          ) : (
            <div className="flex h-[320px] items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 text-xs text-subtle">
              Upload hand or forearm photos and generate the mesh.
            </div>
          )}
        </SectionCard>

        {aiMode ? (
          <SectionCard
            className="xl:col-start-2"
            title="AI reconstruction (SAM)"
            description="AI-proposed hand silhouette, inflated and textured with the same photo"
            action={
              aiReconstruct.isPending ? (
                <Badge tone="violet" dot>analysing…</Badge>
              ) : aiReconstruct.data ? (
                <Badge tone="ok" dot>AI preview ready</Badge>
              ) : aiReconstruct.error ? (
                <Badge tone="danger" dot>AI failed</Badge>
              ) : undefined
            }
          >
            {aiReconstruct.isPending ? (
              <div className="flex h-[300px] items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 text-xs text-subtle">
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                SAM is proposing the hand mask and rebuilding the mesh…
              </div>
            ) : aiReconstruct.error ? (
              <ErrorState
                title="AI reconstruction failed"
                message={describeError(aiReconstruct.error)}
                onRetry={() => {
                  if (result) runAi(result)
                }}
              />
            ) : aiReconstruct.data ? (
              <>
                <GeneratedModel
                  className="h-[300px] md:h-[340px]"
                  note="AI-segmented (SAM) from the photo · heuristic, not a validated 3D or medical model"
                  url={`data:model/gltf-binary;base64,${aiReconstruct.data.artifacts_base64.glb}`}
                />
                <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-muted sm:grid-cols-4">
                  <span>Watertight: {String(aiReconstruct.data.watertight)}</span>
                  <span>Faces: {aiReconstruct.data.faces}</span>
                  {aiReconstruct.data.cleanup ? (
                    <span>
                      Cleanup: {aiReconstruct.data.cleanup.engine ?? 'none'}
                      {aiReconstruct.data.cleanup.error ? ` · ${aiReconstruct.data.cleanup.error}` : ''}
                    </span>
                  ) : null}
                  <span>Engine: {aiReconstruct.data.hand.engine}</span>
                  <span>Accuracy: {aiReconstruct.data.hand.accuracy_percent ?? 'n/a'}%</span>
                  <span>Texture coverage: {percent(aiReconstruct.data.hand.texture_coverage)}</span>
                  <span>
                    Surface: {percent(aiReconstruct.data.hand.observed_surface_fraction)} observed ·{' '}
                    {percent(aiReconstruct.data.hand.estimated_surface_fraction)} estimated
                  </span>
                </div>
                <p className="mt-2 text-[11px] text-subtle">
                  AI segmentation (SAM) from a colour seed · scale assumed from the target length ·
                  the same photo is the texture · not a validated 3D accuracy metric.
                </p>
                <div className="mt-3 rounded-lg border border-violet-400/25 bg-violet-400/[0.06] px-3 py-2.5 text-violet-300">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold">Burn estimation (AI)</span>
                    {ai.isPending ? <Badge tone="violet">analysing…</Badge> : null}
                    {ai.data ? <Badge tone="violet">{ai.data.model ?? 'MedGemma'}</Badge> : null}
                  </div>
                  {!aiConfigured ? (
                    <p className="mt-1 text-[11px] opacity-90">
                      MedGemma is not configured. Set{' '}
                      <code className="font-mono">AI_VISION_MODEL</code> (for example{' '}
                      <code className="font-mono">medgemma:latest</code>) to enable AI burn
                      estimation. AI mode uses MedGemma only for burn estimation.
                    </p>
                  ) : null}
                  {ai.isPending ? (
                    <p className="mt-1 text-[11px] opacity-90">
                      MedGemma is reading the photo…
                    </p>
                  ) : null}
                  {ai.error ? (
                    <p className="mt-1 text-[11px]">{describeError(ai.error)}</p>
                  ) : null}
                  {ai.data ? (
                    <>
                      <p className="mt-1 text-[11px]">
                        Severity: {ai.data.severity} · degree impression:{' '}
                        {ai.data.burn_degree} ·{' '}
                        {ai.data.agreement === 'agrees'
                          ? 'agrees with manual'
                          : ai.data.agreement === 'higher'
                            ? 'higher than manual'
                            : ai.data.agreement === 'lower'
                              ? 'lower than manual'
                              : 'no manual comparison'}{' '}
                        · confidence {Math.round(ai.data.confidence * 100)}%
                      </p>
                      <p className="mt-1 text-[11px] opacity-90">{ai.data.findings}</p>
                      <p className="mt-1 text-[10px] opacity-70">{ai.data.basis}</p>
                    </>
                  ) : null}
                </div>
              </>
            ) : (
              <div className="flex h-[300px] items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 text-xs text-subtle">
                Generate a hand with AI mode on to compare reconstructions.
              </div>
            )}
          </SectionCard>
        ) : null}
      </div>

      {inputMode === '3d' ? (
        <SectionCard
          className="xl:col-start-2"
          title={
            input3dFile && !isModelFile(input3dFile)
              ? 'Panorama reconstruction'
              : 'Burn estimation (3D model)'
          }
          description={
            input3dFile && !isModelFile(input3dFile)
              ? 'The hand found in the panorama, reconstructed'
              : 'MedGemma estimates burns on an imported 3D model from rendered views · deviant texels glow'
          }
          action={
            modelImport.isPending || panorama.isPending ? (
              <Badge tone="accent" dot>processing…</Badge>
            ) : input3dResult ? (
              <Badge tone="ok" dot>Preview ready</Badge>
            ) : modelImport.error || panorama.error ? (
              <Badge tone="danger" dot>failed</Badge>
            ) : undefined
          }
        >
          {modelImport.isPending || panorama.isPending ? (
            <div className="flex h-[300px] items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 text-xs text-subtle">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Reading the 3D input…
            </div>
          ) : modelImport.error || panorama.error ? (
            <ErrorState
              title="3D input failed"
              message={describeError(modelImport.error ?? panorama.error)}
              onRetry={() => {
                modelImport.reset()
                panorama.reset()
              }}
            />
          ) : input3dResult ? (
            <>
              <GeneratedModel
                className="h-[300px] md:h-[340px]"
                note="Imported or panorama-derived 3D · units assumed millimetres unless set"
                url={`data:model/gltf-binary;base64,${input3dResult.artifacts_base64.glb}`}
              />
              {input3dResult.hand.source === 'panorama' ? (
                <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-muted sm:grid-cols-4">
                  <span>Watertight: {String(input3dResult.watertight)}</span>
                  <span>Faces: {input3dResult.faces}</span>
                  <span>Source: panorama</span>
                  {typeof input3dResult.hand.accuracy_percent === 'number' ? (
                    <span>Accuracy: {input3dResult.hand.accuracy_percent}%</span>
                  ) : null}
                  {input3dResult.hand.panorama ? (
                    <span>
                      Panorama: {input3dResult.hand.panorama.tiles_scanned} tiles · hand at x=
                      {input3dResult.hand.panorama.tile_offset_px}px · detection{' '}
                      {Math.round(input3dResult.hand.panorama.detection_score * 100)}%
                    </span>
                  ) : null}
                </div>
              ) : (
                <>
                  <div
                    className="mt-3 rounded-lg border border-violet-400/25 bg-violet-400/[0.06] px-3 py-2.5 text-violet-300"
                    role="note"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold">Burn estimation (AI)</span>
                      {modelAiEstimate.isPending ? (
                        <Badge tone="violet">rendering + scanning…</Badge>
                      ) : null}
                      {modelAiEstimate.data?.model ? (
                        <Badge tone="violet">{modelAiEstimate.data.model}</Badge>
                      ) : null}
                    </div>
                    {!aiConfigured ? (
                      <p className="mt-1 text-[11px] opacity-90">
                        MedGemma is not configured. Set{' '}
                        <code className="font-mono">AI_VISION_MODEL</code> (for example{' '}
                        <code className="font-mono">medgemma:latest</code>) to enable AI burn
                        estimation for 3D models. This path uses AI only.
                      </p>
                    ) : null}
                    {aiConfigured && modelAiEstimate.isPending ? (
                      <p className="mt-1 text-[11px] opacity-90">
                        Rendering the model, then MedGemma is scanning the clearest view for
                        burn depth… (CPU-heavy: expect 1–3 minutes)
                      </p>
                    ) : null}
                    {modelAiEstimate.error ? (
                      <p className="mt-1 text-[11px]">
                        {describeError(modelAiEstimate.error)}{' '}
                        {input3dFile ? (
                          <button
                            type="button"
                            onClick={() => modelAiEstimate.mutate({ file: input3dFile })}
                            className="underline"
                          >
                            Retry
                          </button>
                        ) : null}
                      </p>
                    ) : null}
                    {modelAiEstimate.data?.available === false ? (
                      <p className="mt-1 text-[11px] opacity-90">
                        AI estimation unavailable: {modelAiEstimate.data.reason}
                      </p>
                    ) : null}
                    {modelAiEstimate.data?.available ? (
                      <>
                        <p className="mt-1 text-[11px]">
                          Severity: {modelAiEstimate.data.severity} · degree impression:{' '}
                          {modelAiEstimate.data.burn_degree} · confidence{' '}
                          {Math.round(modelAiEstimate.data.confidence * 100)}%
                        </p>
                        <p className="mt-1 text-[11px] opacity-90">
                          {modelAiEstimate.data.findings}
                        </p>
                        {modelAiEstimate.data.notable_colours?.length ? (
                          <p className="mt-1 text-[11px] opacity-80">
                            Colours seen: {modelAiEstimate.data.notable_colours.join(', ')}
                          </p>
                        ) : null}
                        <p className="mt-1 text-[10px] opacity-70">
                          {modelAiEstimate.data.basis}. Rendered view:{' '}
                          {modelAiEstimate.data.views?.join(', ')} via{' '}
                          {modelAiEstimate.data.renderer ?? 'blender'}.
                        </p>
                      </>
                    ) : null}
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-muted sm:grid-cols-4">
                    <span>Watertight: {String(input3dResult.watertight)}</span>
                    <span>Faces: {input3dResult.faces}</span>
                    {input3dResult.hand.source_format ? (
                      <span>Format: {input3dResult.hand.source_format}</span>
                    ) : null}
                    {input3dResult.hand.extents_mm ? (
                      <span>Extents: {input3dResult.hand.extents_mm.join(' × ')} mm</span>
                    ) : null}
                    {input3dResult.hand.unit_scale_mm !== undefined ? (
                      <span>Unit scale: {input3dResult.hand.unit_scale_mm}×</span>
                    ) : null}
                  </div>
                  <p className="mt-2 text-[11px] text-subtle">{input3dResult.hand.side_note}</p>
                </>
              )}
            </>
          ) : (
            <div className="flex h-[300px] items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 text-xs text-subtle">
              Choose a 3D model or panorama and generate.
            </div>
          )}
        </SectionCard>
      ) : null}
    </div>
  )
}
