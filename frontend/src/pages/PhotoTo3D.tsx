import { useMemo, useRef, useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Camera, ImagePlus, Loader2, X } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { GeneratedModel } from '../components/three/GeneratedModel'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { ErrorState } from '../components/ui/error-state'
import { Field, Input } from '../components/ui/input'
import { Select } from '../components/ui/select'
import { api, describeError } from '../lib/api'
import { usePhotogrammetry } from '../hooks/useConversion'
import type { PhotogrammetryResult } from '../types/api'

interface PhotoFile {
  file: File
  url: string
  azimuth: number
  crop: [string, string, string, string]
}

function autoAzimuths(count: number): number[] {
  if (count <= 0) return []
  if (count === 1) return [0]
  return Array.from({ length: count }, (_, index) => (index * 360) / count)
}

export function PhotoTo3D() {
  const [photos, setPhotos] = useState<PhotoFile[]>([])
  const [focalPx, setFocalPx] = useState('500')
  const [elevationDeg, setElevationDeg] = useState('15')
  const [radius, setRadius] = useState('3.5')
  const [resolution, setResolution] = useState('32')
  const [cleanup, setCleanup] = useState(true)
  const [targetFaces, setTargetFaces] = useState('')
  const [quality, setQuality] = useState('medium')
  const [targetLength, setTargetLength] = useState('200')
  const [plainBackground, setPlainBackground] = useState(false)
  const [validationError, setValidationError] = useState<string | null>(null)
  const [jobProgress, setJobProgress] = useState<{ percent: number; message: string } | null>(null)
  const [result, setResult] = useState<PhotogrammetryResult | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const reconstruct = usePhotogrammetry()
  const singlePhoto = photos.length === 1
  const status = useQuery({
    queryKey: ['photogrammetry', 'status'],
    queryFn: () => api.get<{ status: string; worker: string }>('/photogrammetry/status'),
    staleTime: 30_000,
    retry: false,
  })
  const workerReachable = !status.isPending && !status.isError && status.data?.status === 'ok'

  const addPhotos = (incoming: FileList | null) => {
    if (!incoming) return
    const additions = Array.from(incoming)
      .filter((file) => file.type.startsWith('image/'))
      .map((file) => ({
        file,
        url: URL.createObjectURL(file),
        azimuth: 0,
        crop: ['0', '0', '100', '100'] as [string, string, string, string],
      }))
    if (!additions.length) return
    const next = [...photos, ...additions]
    const angles = autoAzimuths(next.length)
    setPhotos(next.map((photo, index) => ({ ...photo, azimuth: angles[index] })))
    setResult(null)
  }

  const removePhoto = (index: number) => {
    URL.revokeObjectURL(photos[index].url)
    const next = photos.filter((_, current) => current !== index)
    const angles = autoAzimuths(next.length)
    setPhotos(next.map((photo, position) => ({ ...photo, azimuth: angles[position] })))
    setResult(null)
  }

  const updateAzimuth = (index: number, value: string) => {
    const parsed = Number.parseFloat(value)
    if (!Number.isFinite(parsed)) return
    setPhotos((current) => current.map((photo, position) => (
      position === index ? { ...photo, azimuth: parsed } : photo
    )))
  }

  const updateCrop = (index: number, part: number, value: string) => {
    setPhotos((current) => current.map((photo, position) => {
      if (position !== index) return photo
      const crop = [...photo.crop] as [string, string, string, string]
      crop[part] = value
      return { ...photo, crop }
    }))
  }

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setValidationError(null)
    if (photos.length < 1) {
      setValidationError('Add at least one photo. One photo builds a smooth textured object surface; two or more use the multi-view hull.')
      return
    }
    const fullBox = (photo: PhotoFile) => (
      photo.crop[0] === '0' && photo.crop[1] === '0'
      && photo.crop[2] === '100' && photo.crop[3] === '100'
    )
    if (!plainBackground && photos.every(fullBox)) {
      setValidationError('Open Subject box on each photo and mark only the subject. If you already removed the background, check “Plain background — skip object boxes”.')
      return
    }
    if (!singlePhoto && quality === 'ultra' && photos.length < 12) {
      setValidationError('Ultra needs at least 12 clean overlapping photos. Use Medium with this set.')
      return
    }
    reconstruct.mutate(
      {
        files: photos.map((photo) => photo.file),
        azimuths: singlePhoto ? [0] : photos.map((photo) => photo.azimuth),
        focalPx: Number.parseFloat(focalPx),
        elevationDeg: Number.parseFloat(elevationDeg),
        radius: Number.parseFloat(radius),
        resolution: Number.parseInt(resolution, 10),
        crops: photos.map((photo) => photo.crop.map(Number.parseFloat) as [number, number, number, number]),
        cleanup,
        targetFaces: targetFaces.trim() ? Number.parseInt(targetFaces, 10) : undefined,
        cleanupEngine: 'auto',
        quality,
        imageMaxDim: undefined,
        targetLengthMm: Number.parseFloat(targetLength),
        onProgress: (status) => {
          setJobProgress({ percent: status.progress, message: status.message })
        },
      },
      {
        onSuccess: (body) => {
          setResult(body)
          setJobProgress(null)
        },
        onError: () => setJobProgress(null),
      },
    )
  }

  const modelUrl = useMemo(() => (
    result ? `data:model/gltf-binary;base64,${result.artifacts_base64.glb}` : ''
  ), [result])

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Workspace · Photogrammetry"
        title="Photo to 3D"
        description="Reconstruct a watertight mesh from photos. One photo builds a smooth textured object surface; overlapping views with known angles use the multi-view hull. Pure geometry — no generative AI."
      />
      <DemoBanner
        message="Works with calibrated orbit photos. Not metrology-grade: extents are approximate and hidden concavities may be missed."
      />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <SectionCard
          title="Photo set"
          description="Upload one or more photos of the same stationary object"
          action={
            status.isPending ? (
              <Badge tone="neutral" dot>Checking worker…</Badge>
            ) : workerReachable ? (
              <Badge tone="ok" dot>Worker online</Badge>
            ) : (
              <Badge tone="warn" dot>Worker not reachable</Badge>
            )
          }
        >
          <form onSubmit={submit} className="space-y-4">
            <input
              ref={fileInput}
              type="file"
              accept="image/*"
              multiple
              className="sr-only"
              onChange={(event) => addPhotos(event.target.files)}
            />
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              className="flex w-full flex-col items-center gap-2 rounded-lg border border-dashed border-line-strong bg-surface/40 p-6 text-center transition-colors hover:border-accent/60"
            >
              <ImagePlus className="h-6 w-6 text-accent" />
              <span className="text-sm text-ink">Choose overlapping photos</span>
              <span className="text-[11px] text-subtle">JPG, PNG or WEBP · 1+ images</span>
            </button>

            {photos.length ? (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {photos.map((photo, index) => (
                  <div key={photo.url} className="rounded-lg border border-line bg-surface/50 p-2">
                    <div className="relative">
                      <img src={photo.url} alt={`View ${index + 1}`} className="h-20 w-full rounded object-cover" />
                      <button
                        type="button"
                        onClick={() => removePhoto(index)}
                        aria-label={`Remove view ${index + 1}`}
                        className="absolute right-1 top-1 rounded bg-canvas/80 p-1 text-subtle hover:text-danger"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                    {!singlePhoto ? (
                      <label className="mt-2 block text-[10px] text-subtle">
                        Azimuth °
                        <Input
                          type="number"
                          value={photo.azimuth}
                          onChange={(event) => updateAzimuth(index, event.target.value)}
                          className="mt-1 h-7 text-[11px]"
                        />
                      </label>
                    ) : null}
                    <details open className="mt-1 text-[10px] text-subtle">
                      <summary className="cursor-pointer">Subject box % — hand or object</summary>
                      <p className="mt-1 text-[10px] text-danger">Order: x, y, width, height. Include only the subject.</p>
                      <div className="mt-1 grid grid-cols-4 gap-1">
                        {photo.crop.map((value, part) => (
                          <Input
                            key={part}
                            type="number"
                            min="0"
                            max="100"
                            value={value}
                            onChange={(event) => updateCrop(index, part, event.target.value)}
                            className="h-6 px-1 text-[10px]"
                          />
                        ))}
                      </div>
                    </details>
                  </div>
                ))}
              </div>
            ) : null}

            <label className="flex items-center gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={plainBackground}
                onChange={(event) => setPlainBackground(event.target.checked)}
                className="h-4 w-4 accent-accent"
              />
              Plain background — skip object boxes
            </label>
            <p className="text-[11px] leading-relaxed text-subtle">
              Background-removed PNGs with transparency are supported. The worker uses
              the PNG alpha channel as the subject mask.
            </p>

            <Field label="Detail quality" hint="Higher quality uses more CPU and memory">
              <Select value={quality} onChange={(event) => setQuality(event.target.value)}>
                <option value="low">Low — fast preview (24³ grid)</option>
                <option value="medium">Medium — balanced (48³ grid)</option>
                <option value="high">High — detailed (96³ grid)</option>
                <option value="ultra">Ultra — maximum local detail (128³ grid)</option>
                <option value="custom">Custom — use the fields below</option>
              </Select>
            </Field>

            {singlePhoto ? (
              <Field
                label="Target length (mm)"
                hint="Longest visible dimension; the object is scaled to it (assumed, not measured)"
              >
                <Input type="number" min="1" step="5" value={targetLength} onChange={(event) => setTargetLength(event.target.value)} />
              </Field>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Focal length (px)" hint="500 works for the synthetic calibration">
                  <Input type="number" min="1" step="1" value={focalPx} onChange={(event) => setFocalPx(event.target.value)} />
                </Field>
                <Field label="Elevation (°)">
                  <Input type="number" step="1" value={elevationDeg} onChange={(event) => setElevationDeg(event.target.value)} />
                </Field>
                <Field label="Camera radius" hint="Distance from the object centre">
                  <Input type="number" min="0.1" step="0.1" value={radius} onChange={(event) => setRadius(event.target.value)} />
                </Field>
                <Field label="Resolution" hint="Voxel grid size">
                  <Input type="number" min="8" max="128" step="8" value={resolution} onChange={(event) => setResolution(event.target.value)} />
                </Field>
              </div>
            )}

            <label className="flex items-center gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={cleanup}
                onChange={(event) => setCleanup(event.target.checked)}
                className="h-4 w-4 accent-accent"
              />
              Clean mesh (Blender if installed, otherwise Trimesh)
            </label>
            <Field label="Target faces" hint="Optional decimation target">
              <Input
                type="number"
                min="8"
                value={targetFaces}
                onChange={(event) => setTargetFaces(event.target.value)}
                placeholder="Leave blank to keep detail"
              />
            </Field>

            {validationError ? (
              <p className="text-[11px] text-danger">{validationError}</p>
            ) : null}

            {reconstruct.isPending && jobProgress ? (
              <div className="rounded-lg border border-line bg-surface/50 p-3">
                <div className="flex justify-between text-[11px] text-muted">
                  <span>{jobProgress.message}</span>
                  <span>{jobProgress.percent}%</span>
                </div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface">
                  <div
                    className="h-full rounded-full bg-accent transition-[width] duration-300"
                    style={{ width: `${jobProgress.percent}%` }}
                  />
                </div>
              </div>
            ) : null}

            {reconstruct.isError ? (
              <ErrorState
                title="Reconstruction failed"
                message={describeError(reconstruct.error)}
                onRetry={() => reconstruct.reset()}
              />
            ) : null}

            <Button type="submit" disabled={photos.length < 1 || reconstruct.isPending || status.isError}>
              {reconstruct.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Camera className="h-4 w-4" />}
              {reconstruct.isPending ? 'Reconstructing…' : 'Reconstruct 3D'}
            </Button>
            {status.isError ? (
              <p className="text-[11px] text-danger">
                The photogrammetry worker is not reachable. Start the stack with
                <code className="ml-1 font-mono">./scripts/dev.sh start</code>
                (worker on port 8010). A hosted deployment needs
                <code className="ml-1 font-mono">PHOTOGRAMMETRY_WORKER_URL</code>
                to point at a reachable worker.
              </p>
            ) : null}
          </form>
        </SectionCard>

        <SectionCard
          title="3D reconstruction"
          description="Watertight visual hull from calibrated camera poses"
          action={result ? <Badge tone="ok" dot>Preview ready</Badge> : undefined}
        >
          {result ? (
            <>
              <GeneratedModel url={modelUrl} />
              <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-muted sm:grid-cols-4">
                <span>Watertight: {String(result.watertight)}</span>
                <span>Faces: {result.faces}</span>
                <span>Vertices: {result.vertices}</span>
                <span>Volume: {result.volume_mm3}</span>
                {result.cleanup ? <span>Cleanup: {result.cleanup.engine}</span> : null}
                {result.detail ? (
                  <span>
                    {result.detail.quality} · {result.detail.resolution}³ ·{' '}
                    {result.detail.elapsed_seconds}s
                  </span>
                ) : null}
              </div>
              {result.object ? (
                <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-muted sm:grid-cols-4">
                  <span>Subject: {result.object.subject}</span>
                  <span>
                    Texture:{' '}
                    {result.object.texture_preserves_source_pixels
                      ? 'source pixels'
                      : result.object.textured
                        ? 'photo colours'
                        : 'plain'}
                  </span>
                  <span>Scale: assumed from target length</span>
                  <span>Depth: estimated from silhouette</span>
                  <span>Opposite side: left untextured (white), never mirrored</span>
                  <span>
                    Accuracy:{' '}
                    {result.object.accuracy_percent !== undefined
                      ? `${result.object.accuracy_percent}%`
                      : 'n/a'}
                  </span>
                  <span>
                    Flagged area:{' '}
                    {result.object.injury_area_cm2 !== undefined
                      ? `${result.object.injury_area_cm2} cm² of ${result.object.injury_visible_area_cm2 ?? 0} cm²`
                      : 'n/a'}
                  </span>
                </div>
              ) : null}
              <p className="mt-2 font-mono text-[11px] text-subtle">
                extents {result.extents_mm.join(' × ')} mm (approximate)
              </p>
            </>
          ) : (
            <div className="flex h-[320px] items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 text-xs text-subtle">
              Upload calibrated views and reconstruct to see the mesh.
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  )
}
