import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent as ReactPointerEvent,
} from 'react'
import {
  AlertTriangle,
  Box,
  Download,
  FileWarning,
  Loader2,
  PlugZap,
  Sparkles,
  UploadCloud,
  X,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { GeneratedModel } from '../components/three/GeneratedModel'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { Field, Input, Textarea } from '../components/ui/input'
import { Select } from '../components/ui/select'
import { Skeleton } from '../components/ui/skeleton'
import { StatusChip } from '../components/ui/status-chip'
import {
  useConversionCapabilities,
  useConversionJobs,
  useConvertDrawing,
  useTraceDrawing,
} from '../hooks/useConversion'
import { api, describeError } from '../lib/api'
import { cn, fileSize, formatDateTime, formatNumber } from '../lib/utils'
import type {
  ConversionOperation,
  ConversionResult,
  ConversionUnitOverride,
  ConvertDrawingRequest,
} from '../types/api'

const MAX_FILE_BYTES = 20 * 1024 * 1024
const RASTER_EXTENSION = /\.(png|jpe?g|webp|bmp|tiff?|avif)$/i
const SUPPORTED_EXTENSION = /\.(dxf|svg|png|jpe?g|webp|bmp|tiff?|avif)$/i
const ACCEPTED_FILES = '.dxf,.svg,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.avif'
const EXPORT_FORMATS = ['obj', 'glb', 'stl'] as const
type ExportFormat = (typeof EXPORT_FORMATS)[number]

function isRasterFile(name: string): boolean {
  return RASTER_EXTENSION.test(name)
}

function pointInPolygon(x: number, y: number, polygon: number[][]): boolean {
  let inside = false
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [xi, yi] = polygon[i]
    const [xj, yj] = polygon[j]
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

function specErrorFor(raster: boolean, value: string): string | null {
  if (!raster) return null
  if (!value.trim()) return 'A dimension spec is required for raster drawings.'
  try {
    JSON.parse(value)
  } catch {
    return 'The dimension spec must be valid JSON.'
  }
  return null
}

function formatMm(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—'
  return formatNumber(Number(value.toFixed(2)))
}

function formatBbox2(values: number[]): string {
  if (values.length < 2) return '—'
  return `${formatMm(values[0])} × ${formatMm(values[1])}`
}

function formatBbox3(values: readonly number[]): string {
  if (values.length < 3) return '—'
  return `${formatMm(values[0])} × ${formatMm(values[1])} × ${formatMm(values[2])}`
}

function exportFilename(result: ConversionResult, format: ExportFormat, depth?: number): string {
  const base = result.name
    .trim()
    .replace(/[^a-z0-9_-]+/gi, '-')
    .replace(/^-+|-+$/g, '')
  const suffix = depth && Math.abs(depth - result.depth_mm) > 0.001 ? `-z${depth}` : ''
  return `${base || result.id}${suffix}.${format}`
}

function MetricTile({
  label,
  value,
  hint,
  tone = 'default',
}: {
  label: string
  value: string
  hint?: string
  tone?: 'default' | 'ok' | 'warn'
}) {
  return (
    <div className="rounded-xl border border-line bg-surface/60 p-3.5">
      <p className="eyebrow">{label}</p>
      <p
        className={cn(
          'mt-1.5 font-mono text-sm font-medium leading-snug text-ink',
          tone === 'ok' && 'text-ok',
          tone === 'warn' && 'text-warn',
        )}
      >
        {value}
      </p>
      {hint ? <p className="mt-1 text-[11px] leading-snug text-subtle">{hint}</p> : null}
    </div>
  )
}

function ThicknessSlider({
  label,
  value,
  onChange,
  hint,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  hint?: string
}) {
  const id = useId()
  const numeric = Number.parseFloat(value)
  const current = Number.isFinite(numeric) && numeric > 0 ? numeric : 1
  const maximum = Math.max(100, Math.ceil(current / 100) * 100)

  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-xs text-muted">{label}</label>
        <span className="font-mono text-sm text-ink">{formatNumber(current)} mm</span>
      </div>
      <input
        id={id}
        type="range"
        min={0.5}
        max={maximum}
        step={0.5}
        value={Math.min(current, maximum)}
        onChange={(event) => onChange(event.target.value)}
        className="h-1.5 w-full cursor-pointer accent-accent"
        aria-label={`${label} in millimetres`}
      />
      {hint ? <p className="text-[11px] leading-relaxed text-subtle">{hint}</p> : null}
    </div>
  )
}

export function CadConverter() {
  const jobs = useConversionJobs()
  const capabilities = useConversionCapabilities()
  const convert = useConvertDrawing()
  const traceMutation = useTraceDrawing()

  const fileInputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [sourcePreviewUrl, setSourcePreviewUrl] = useState<string | null>(null)
  const [validationError, setValidationError] = useState<string | null>(null)
  const [spec, setSpec] = useState('')
  const [specError, setSpecError] = useState<string | null>(null)
  const [simpleWidth, setSimpleWidth] = useState('100')
  const [simpleHeight, setSimpleHeight] = useState('60')
  const [simpleThickness, setSimpleThickness] = useState('10')
  const [operation, setOperation] = useState<ConversionOperation>('extrude')
  const [depth, setDepth] = useState('12')
  const [zDepth, setZDepth] = useState<number | null>(null)
  const [trace, setTrace] = useState(true)
  const [autoScale, setAutoScale] = useState(true)
  const [vision, setVision] = useState(false)
  const [cropX, setCropX] = useState('')
  const [cropY, setCropY] = useState('')
  const [cropW, setCropW] = useState('')
  const [cropH, setCropH] = useState('')
  const [editedOutline, setEditedOutline] = useState<{
    outer: number[][]
    holes: number[][][]
  } | null>(null)
  const [originalOutline, setOriginalOutline] = useState<{
    outer: number[][]
    holes: number[][][]
  } | null>(null)
  const [selection, setSelection] = useState<{
    x1: number; y1: number; x2: number; y2: number
  } | null>(null)
  const [eraseBoxes, setEraseBoxes] = useState<Array<{
    x: number; y: number; width: number; height: number
  }>>([])
  const [traceWidth, setTraceWidth] = useState('')
  const [traceHeight, setTraceHeight] = useState('')
  const [unitOverride, setUnitOverride] = useState<'' | ConversionUnitOverride>('')
  const [name, setName] = useState('')
  const [result, setResult] = useState<ConversionResult | null>(null)
  const [downloading, setDownloading] = useState<ExportFormat | null>(null)
  const [downloadError, setDownloadError] = useState<string | null>(null)

  const handleFile = (incoming: File | null | undefined) => {
    setValidationError(null)
    setSpecError(null)
    if (!incoming) return
    if (!SUPPORTED_EXTENSION.test(incoming.name)) {
      setFile(null)
      setValidationError(
        `“${incoming.name}” is not a supported drawing. Use .dxf, .svg, or an image (.png, .jpg, .jpeg, .webp, .bmp, .tif, .tiff, .avif).`,
      )
      return
    }
    if (incoming.size > MAX_FILE_BYTES) {
      setFile(null)
      setValidationError(`“${incoming.name}” exceeds the 20 MB upload limit.`)
      return
    }
    setFile(incoming)
    setEditedOutline(null)
    setOriginalOutline(null)
    setSelection(null)
    setEraseBoxes([])
    if (RASTER_EXTENSION.test(incoming.name)) setTrace(true)
    setSourcePreviewUrl((previous) => {
      if (previous) URL.revokeObjectURL(previous)
      return RASTER_EXTENSION.test(incoming.name) ? URL.createObjectURL(incoming) : null
    })
  }

  useEffect(() => () => {
    if (sourcePreviewUrl) URL.revokeObjectURL(sourcePreviewUrl)
  }, [sourcePreviewUrl])

  const removeFile = () => {
    setFile(null)
    setEditedOutline(null)
    setOriginalOutline(null)
    setSelection(null)
    setEraseBoxes([])
    setSourcePreviewUrl((previous) => {
      if (previous) URL.revokeObjectURL(previous)
      return null
    })
    setValidationError(null)
    setSpecError(null)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const simpleSpec = (): string => {
    const width = Number.parseFloat(simpleWidth)
    const height = Number.parseFloat(simpleHeight)
    const thickness = Number.parseFloat(simpleThickness)
    return JSON.stringify({
      units: 'mm',
      outer: { shape: 'rectangle', width, height },
      holes: [],
      depth_mm: thickness,
      operation: 'extrude',
    })
  }

  const updateZ = (value: string) => {
    const parsed = Number.parseFloat(value)
    setZDepth(Number.isFinite(parsed) ? parsed : null)
    if (file && isRasterFile(file.name)) setSimpleThickness(value)
    else setDepth(value)
  }

  const zValue = zDepth !== null
    ? String(zDepth)
    : file && isRasterFile(file.name) ? simpleThickness : depth

  const validate = (): string | null => {
    if (!file) return 'Choose a DXF, SVG, or raster drawing to convert.'
    if (!SUPPORTED_EXTENSION.test(file.name)) {
      return 'Only .dxf, .svg, and the listed image formats are supported.'
    }
    if (file.size > MAX_FILE_BYTES) return 'The selected drawing exceeds the 20 MB upload limit.'
    const cropValues = [cropX, cropY, cropW, cropH]
    if (cropValues.some((value) => value.trim() !== '')) {
      const [x, y, w, h] = cropValues.map(Number.parseFloat)
      if ([x, y, w, h].some((value) => !Number.isFinite(value))) {
        return 'Crop box needs four numbers in percent.'
      }
      if (x < 0 || y < 0 || w <= 0 || h <= 0 || x + w > 100 || y + h > 100) {
        return 'Crop box must stay inside the image (0–100%).'
      }
    }
    if (isRasterFile(file.name) && trace && !autoScale) {
      const width = Number.parseFloat(traceWidth)
      const height = Number.parseFloat(traceHeight)
      if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) {
        return 'Enter the drawing width and height in millimetres.'
      }
      return null
    }
    if (isRasterFile(file.name) && !spec.trim()) {
      const values = [simpleWidth, simpleHeight, simpleThickness].map(Number.parseFloat)
      if (values.some((value) => !Number.isFinite(value) || value <= 0)) {
        return 'Enter a width, height and thickness greater than 0 mm.'
      }
      if (values.some((value) => value > 100_000)) return 'Measurements must be 100,000 mm or less.'
      return null
    }
    const parsedDepth = Number.parseFloat(depth)
    if (!Number.isFinite(parsedDepth) || parsedDepth <= 0) {
      return 'Enter a depth greater than 0 mm.'
    }
    if (parsedDepth > 100_000) return 'Depth must be 100,000 mm or less.'
    return null
  }

  const runTrace = () => {
    if (!file) return
    const cropValues = [cropX, cropY, cropW, cropH]
    const crop =
      cropValues.every((value) => value.trim() !== '')
        ? {
            x: Number.parseFloat(cropX),
            y: Number.parseFloat(cropY),
            width: Number.parseFloat(cropW),
            height: Number.parseFloat(cropH),
          }
        : undefined
    traceMutation.mutate(
      {
        file,
        operation: 'extrude',
        depth_mm: Number.parseFloat(simpleThickness),
        trace: true,
        auto_scale: autoScale,
        width_mm: autoScale ? undefined : Number.parseFloat(traceWidth),
        height_mm: autoScale ? undefined : Number.parseFloat(traceHeight),
        crop,
        eraseBoxes,
      },
      {
        onSuccess: (preview) => {
          const outline = { outer: preview.outer, holes: preview.holes }
          setOriginalOutline(outline)
          setEditedOutline({ outer: [...preview.outer], holes: preview.holes.map((h) => [...h]) })
        },
      },
    )
  }

  const removeVertex = (x: number, y: number) => {
    setEditedOutline((current) => {
      if (!current) return current
      const keep = current.outer.filter((point) => Math.hypot(point[0] - x, point[1] - y) > 12)
      return keep.length >= 3 ? { ...current, outer: keep } : current
    })
  }

  const removeHoleAt = (x: number, y: number) => {
    setEditedOutline((current) => {
      if (!current) return current
      const index = current.holes.findIndex((hole) => pointInPolygon(x, y, hole))
      if (index < 0) return current
      return { ...current, holes: current.holes.filter((_, i) => i !== index) }
    })
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const error = validate()
    const problem = file && spec.trim() ? specErrorFor(isRasterFile(file.name), spec) : null
    setSpecError(problem)
    if (error || problem) {
      setValidationError(error)
      return
    }
    if (!file) return

    setValidationError(null)
    const raster = isRasterFile(file.name)
    const cropValues = [cropX, cropY, cropW, cropH]
    const editedSpec = editedOutline
      ? JSON.stringify({
          units: 'mm',
          outer: { shape: 'polygon', points: editedOutline.outer },
          holes: editedOutline.holes.map((points) => ({ shape: 'polygon', points })),
          operation: 'extrude',
          depth_mm: Number.parseFloat(simpleThickness),
          name: name.trim() || undefined,
        })
      : undefined
    const request: ConvertDrawingRequest = {
      file,
      operation: raster ? 'extrude' : operation,
      depth_mm: raster ? Number.parseFloat(simpleThickness) : Number.parseFloat(depth),
      unit_override: raster ? undefined : unitOverride || undefined,
      name: name.trim() || undefined,
      spec: editedSpec ?? (raster && !trace ? spec.trim() || simpleSpec() : undefined),
      trace: raster ? trace : undefined,
      auto_scale: raster && trace ? autoScale : undefined,
      vision: raster && trace ? vision : undefined,
      width_mm: raster && trace && !autoScale ? Number.parseFloat(traceWidth) : undefined,
      height_mm: raster && trace && !autoScale ? Number.parseFloat(traceHeight) : undefined,
      crop: cropValues.every((value) => value.trim() !== '')
        ? {
            x: Number.parseFloat(cropX),
            y: Number.parseFloat(cropY),
            width: Number.parseFloat(cropW),
            height: Number.parseFloat(cropH),
          }
        : undefined,
      eraseBoxes: eraseBoxes.length ? eraseBoxes : undefined,
    }
    convert.mutate(request, {
      onSuccess: (conversion) => {
        setResult(conversion)
        setZDepth(conversion.depth_mm)
        setDownloadError(null)
        setDownloading(null)
      },
    })
  }

  const handleDownload = async (format: ExportFormat) => {
    if (!result) return
    setDownloading(format)
    setDownloadError(null)
    try {
      const depth = zDepth ?? result.depth_mm
      const inline = result.artifacts_base64?.[format]
      if (inline && Math.abs(depth - result.depth_mm) < 0.001) {
        const binary = atob(inline)
        const bytes = new Uint8Array(binary.length)
        for (let index = 0; index < binary.length; index += 1) {
          bytes[index] = binary.charCodeAt(index)
        }
        const mime = format === 'glb'
          ? 'model/gltf-binary'
          : format === 'stl' ? 'model/stl' : 'text/plain'
        const href = URL.createObjectURL(new Blob([bytes], { type: mime }))
        const anchor = document.createElement('a')
        anchor.href = href
        anchor.download = exportFilename(result, format, depth)
        anchor.click()
        URL.revokeObjectURL(href)
        return
      }
      const separator = result.downloads[format].includes('?') ? '&' : '?'
      const path = `${result.downloads[format]}${separator}depth_mm=${encodeURIComponent(String(depth))}`
      await api.download(path, exportFilename(result, format, depth))
    } catch (error) {
      setDownloadError(`Could not download ${format.toUpperCase()}: ${describeError(error)}`)
    } finally {
      setDownloading(null)
    }
  }

  const measurementError = result?.measurement_error_mm ?? null
  const errorTone: 'ok' | 'warn' =
    measurementError === null || measurementError <= 0.01 ? 'ok' : 'warn'
  const localConverter = capabilities.data?.local_vector_converter
  const localAvailable = localConverter?.status === 'available'
  const isRaster = file ? isRasterFile(file.name) : false
  const outlinePoints = editedOutline?.outer ?? []
  const minX = outlinePoints.length ? Math.min(...outlinePoints.map((p) => p[0])) : 0
  const maxX = outlinePoints.length ? Math.max(...outlinePoints.map((p) => p[0])) : 1
  const minY = outlinePoints.length ? Math.min(...outlinePoints.map((p) => p[1])) : 0
  const maxY = outlinePoints.length ? Math.max(...outlinePoints.map((p) => p[1])) : 1
  const outlineSpanX = Math.max(maxX - minX, 1)
  const outlineSpanY = Math.max(maxY - minY, 1)
  const toView = (point: number[]) => ({
    x: ((point[0] - minX) / outlineSpanX) * 100,
    y: ((point[1] - minY) / outlineSpanY) * 100,
  })

  const selectionPoint = (event: ReactPointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect()
    return {
      x: ((event.clientX - rect.left) / rect.width) * 100,
      y: ((event.clientY - rect.top) / rect.height) * 100,
    }
  }

  const startSelection = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (event.button !== 0) return
    const point = selectionPoint(event)
    setSelection({ x1: point.x, y1: point.y, x2: point.x, y2: point.y })
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  const moveSelection = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (!selection) return
    const point = selectionPoint(event)
    setSelection((current) => current && ({ ...current, x2: point.x, y2: point.y }))
  }

  const finishSelection = () => {
    if (!selection) return
    const x1 = Math.min(selection.x1, selection.x2)
    const x2 = Math.max(selection.x1, selection.x2)
    const y1 = Math.min(selection.y1, selection.y2)
    const y2 = Math.max(selection.y1, selection.y2)
    setSelection(null)
    if (x2 - x1 < 1 || y2 - y1 < 1) return
    if (!editedOutline) {
      setEraseBoxes((boxes) => [...boxes, { x: x1, y: y1, width: x2 - x1, height: y2 - y1 }])
      return
    }
    setEditedOutline((current) => {
      if (!current) return current
      const inside = (point: number[]) => {
        const view = toView(point)
        return view.x >= x1 && view.x <= x2 && view.y >= y1 && view.y <= y2
      }
      const outer = current.outer.filter((point) => !inside(point))
      if (outer.length < 3) return current
      return { outer, holes: current.holes.filter((hole) => !hole.some(inside)) }
    })
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Workspace · 2D to 3D CAD"
        title="CAD Converter"
        description="Turn a 2D drawing into a real 3D solid. Vector drawings (DXF/SVG) are measured directly from their exact coordinates and units. For a photo, give the width, height and thickness from the drawing — nothing is traced or guessed from the image."
      />

      <DemoBanner
        message="Vector drawings are measured directly. For a photo, enter the width, height and thickness printed in the drawing — the image alone has no scale. Engineering review is still required before any model is trusted for manufacturing."
      />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <SectionCard
          title="New conversion"
          description="Upload a drawing or photo and choose how the solid is built"
        >
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <p className="eyebrow mb-2">Source drawing or photo</p>
              <label
                htmlFor="cad-converter-file"
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => {
                  event.preventDefault()
                  handleFile(event.dataTransfer.files[0] ?? null)
                }}
                className={cn(
                  'flex cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed bg-surface/50 px-4 py-7 text-center transition-colors hover:border-accent/50 hover:bg-line/30',
                  validationError && !file ? 'border-danger/50' : 'border-line-strong',
                )}
              >
                <UploadCloud className="h-6 w-6 text-accent" />
                <span className="text-sm font-medium text-ink">
                  {file ? file.name : 'Choose a drawing or photo'}
                </span>
                <span className="text-[11px] text-subtle">
                  {file
                    ? `${fileSize(file.size)} · click to replace or drop another file`
                    : 'Drop a file here or click to browse · .dxf / .svg or image · max 20 MB'}
                </span>
                <input
                  ref={fileInputRef}
                  id="cad-converter-file"
                  type="file"
                  accept={ACCEPTED_FILES}
                  className="sr-only"
                  onChange={(event) => handleFile(event.target.files?.[0] ?? null)}
                />
              </label>
              {file ? (
                <div className="mt-2 flex items-center justify-between rounded-lg border border-line bg-surface/60 px-3 py-2">
                  <span className="truncate font-mono text-[11px] text-muted">{file.name}</span>
                  <button
                    type="button"
                    onClick={removeFile}
                    aria-label="Remove selected drawing"
                    className="ml-2 rounded-md p-1 text-subtle transition-colors hover:text-danger"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : null}
              {validationError ? (
                <p className="mt-2 flex items-start gap-1.5 text-xs text-danger" role="alert">
                  <FileWarning className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  {validationError}
                </p>
              ) : null}
            </div>

            {isRaster ? (
              <div className="space-y-3 rounded-lg border border-line bg-surface/50 p-3">
                <label className="flex items-center gap-2 text-sm text-ink">
                  <input
                    type="checkbox"
                    checked={trace}
                    onChange={(event) => setTrace(event.target.checked)}
                    className="h-4 w-4 accent-accent"
                  />
                  Trace the drawing outline from the image (recommended)
                </label>
                <p className="text-[11px] leading-relaxed text-subtle">
                  Computer vision reads the real shape, so the model follows the drawing.
                  Leaving this off builds a simple plate and will not match the drawing.
                </p>
                {trace ? (
                  <>
                    <label className="flex items-center gap-2 text-xs text-muted">
                      <input
                        type="checkbox"
                        checked={autoScale}
                        onChange={(event) => setAutoScale(event.target.checked)}
                        className="h-4 w-4 accent-accent"
                      />
                      No dimensions needed — use image pixel scale (approximate)
                    </label>
                    <p className="text-[11px] leading-relaxed text-subtle">
                      {autoScale
                        ? 'The outline is accurate; the physical size is approximate and will be flagged in the result.'
                        : 'Enter the dimensions printed in the drawing for measured millimetres.'}
                    </p>
                    <label className="flex items-center gap-2 text-xs text-muted">
                      <input
                        type="checkbox"
                        checked={vision}
                        onChange={(event) => setVision(event.target.checked)}
                        className="h-4 w-4 accent-accent"
                      />
                      Experimental: use Gemini Vision if local tracing fails
                    </label>
                    <p className="text-[11px] leading-relaxed text-subtle">
                      Local pixel tracing always runs first. Gemini Vision is only a
                      fallback and can misread dimension leaders as part geometry.
                    </p>
                    <details className="rounded-lg border border-line bg-surface/40 p-3">
                      <summary className="cursor-pointer text-xs text-muted">
                        Advanced: crop to the part region (%)
                      </summary>
                      <p className="mt-2 text-[11px] leading-relaxed text-subtle">
                        Restrict tracing to one area so title blocks and outside
                        dimension text are ignored. Leave blank to use the whole image.
                      </p>
                      <div className="mt-3 grid grid-cols-2 gap-2">
                        <Field label="Left %">
                          <Input type="number" min="0" max="100" step="1" value={cropX}
                            placeholder="0" onChange={(e) => setCropX(e.target.value)} />
                        </Field>
                        <Field label="Top %">
                          <Input type="number" min="0" max="100" step="1" value={cropY}
                            placeholder="0" onChange={(e) => setCropY(e.target.value)} />
                        </Field>
                        <Field label="Width %">
                          <Input type="number" min="1" max="100" step="1" value={cropW}
                            placeholder="100" onChange={(e) => setCropW(e.target.value)} />
                        </Field>
                        <Field label="Height %">
                          <Input type="number" min="1" max="100" step="1" value={cropH}
                            placeholder="100" onChange={(e) => setCropH(e.target.value)} />
                        </Field>
                      </div>
                    </details>
                    <p className="text-[11px] leading-relaxed text-subtle">
                      Drag a box on the source preview to whiten measurement text and
                      lines before tracing. Then click Trace and edit outline.
                    </p>
                    {eraseBoxes.length ? (
                      <button
                        type="button"
                        onClick={() => setEraseBoxes([])}
                        className="rounded border border-line px-2 py-1 text-[11px] text-muted hover:text-ink"
                      >
                        Clear {eraseBoxes.length} erase box(es)
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={runTrace}
                      disabled={!file || !isRaster || traceMutation.isPending}
                      className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-surface/60 px-2.5 py-1.5 text-[11px] text-muted transition-colors hover:text-ink disabled:opacity-50"
                    >
                      {traceMutation.isPending ? 'Tracing…' : 'Trace and edit outline'}
                    </button>
                    {editedOutline ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[11px] text-subtle">
                          {editedOutline.outer.length} points · {editedOutline.holes.length} hole(s)
                        </span>
                        <button
                          type="button"
                          onClick={() => originalOutline && setEditedOutline({
                            outer: [...originalOutline.outer],
                            holes: originalOutline.holes.map((h) => [...h]),
                          })}
                          className="rounded border border-line px-2 py-1 text-[11px] text-muted hover:text-ink"
                        >
                          Reset edits
                        </button>
                        <span className="text-[11px] text-subtle">
                          Drag a box on the preview to delete a whole tab or region.
                        </span>
                      </div>
                    ) : null}
                    {traceMutation.isError ? (
                      <p className="text-[11px] text-danger">{describeError(traceMutation.error)}</p>
                    ) : null}
                    {!autoScale ? (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <Field label="Drawing width" required hint="Printed overall width in mm">
                          <Input type="number" inputMode="decimal" min="0" step="0.1"
                            placeholder="e.g. 50" value={traceWidth}
                            onChange={(e) => setTraceWidth(e.target.value)} />
                        </Field>
                        <Field label="Drawing height" required hint="Printed overall height in mm">
                          <Input type="number" inputMode="decimal" min="0" step="0.1"
                            placeholder="e.g. 120" value={traceHeight}
                            onChange={(e) => setTraceHeight(e.target.value)} />
                        </Field>
                      </div>
                    ) : null}
                  </>
                ) : null}
              </div>
            ) : null}

            <div className="grid gap-4 sm:grid-cols-2">
              {isRaster ? (
                <>
                  {!trace ? (
                    <>
                      <Field label="Width" required hint="The width printed in the drawing, in mm">
                        <Input type="number" inputMode="decimal" min="0" step="0.1" value={simpleWidth}
                          onChange={(event) => setSimpleWidth(event.target.value)} />
                      </Field>
                      <Field label="Height" required hint="The height printed in the drawing, in mm">
                        <Input type="number" inputMode="decimal" min="0" step="0.1" value={simpleHeight}
                          onChange={(event) => setSimpleHeight(event.target.value)} />
                      </Field>
                    </>
                  ) : null}
                  <Field label="Thickness (Z axis)" required hint="The slider sets the board thickness in millimetres">
                    <div className="space-y-3">
                      <ThicknessSlider
                        label="Drag to set depth"
                        value={zValue}
                        onChange={updateZ}
                      />
                      <Input
                        type="number"
                        inputMode="decimal"
                        min="0.5"
                        step="0.5"
                        value={zValue}
                        onChange={(event) => updateZ(event.target.value)}
                        aria-label="Exact thickness in millimetres"
                      />
                    </div>
                  </Field>
                </>
              ) : (
                <>
                  <Field label="Operation" required>
                    <Select
                      value={operation}
                      onChange={(event) => setOperation(event.target.value as ConversionOperation)}
                    >
                      <option value="extrude">Extrude — flat profile to solid</option>
                      <option value="revolve">Revolve — profile around axis</option>
                    </Select>
                  </Field>
                  <Field
                    label="Depth / height"
                    required={operation === 'extrude'}
                    hint={operation === 'revolve' ? 'Not used by revolve; the Z axis comes from the profile.' : 'The slider sets extrusion depth on the Z axis.'}
                  >
                    <div className="space-y-3">
                      {operation === 'extrude' ? (
                        <ThicknessSlider
                          label="Drag to set Z depth"
                          value={zValue}
                          onChange={updateZ}
                        />
                      ) : null}
                      <Input
                        type="number"
                        inputMode="decimal"
                        min="0.5"
                        step="0.5"
                        value={zValue}
                        onChange={(event) => updateZ(event.target.value)}
                        placeholder="e.g. 12"
                        disabled={operation === 'revolve'}
                      />
                    </div>
                  </Field>
                  <Field label="Unit override" hint="Auto uses the units declared in the drawing">
                    <Select
                      value={unitOverride}
                      onChange={(event) =>
                        setUnitOverride(event.target.value as '' | ConversionUnitOverride)
                      }
                    >
                      <option value="">Auto (from drawing)</option>
                      <option value="mm">Millimetres (mm)</option>
                      <option value="cm">Centimetres (cm)</option>
                      <option value="m">Metres (m)</option>
                      <option value="in">Inches (in)</option>
                      <option value="ft">Feet (ft)</option>
                    </Select>
                  </Field>
                </>
              )}
              <Field label="Result name" hint="Optional label for exports and history">
                <Input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="e.g. Flange plate"
                  maxLength={120}
                />
              </Field>
            </div>

            {isRaster && !trace ? (
              <details className="rounded-lg border border-line bg-surface/40 p-3">
                <summary className="cursor-pointer text-xs text-muted">
                  Advanced: custom dimension spec (JSON)
                </summary>
                <p className="mt-2 text-[11px] leading-relaxed text-subtle">
                  Simple mode above builds a rectangular plate. Use this for holes, circles or
                  profiles. Leave it empty to use the width, height and thickness above.
                </p>
                <Textarea
                  id="cad-converter-spec"
                  value={spec}
                  onChange={(event) => {
                    setSpec(event.target.value)
                    if (specError) setSpecError(null)
                  }}
                  placeholder={'{"units":"mm","outer":{"shape":"circle","diameter":100},"holes":[],"depth_mm":10}'}
                  className="mt-2 min-h-[96px] font-mono text-xs"
                  spellCheck={false}
                />
                {specError ? <p className="mt-2 text-xs text-danger" role="alert">{specError}</p> : null}
              </details>
            ) : null}

            {convert.isError ? (
              <ErrorState
                title="Conversion failed"
                message={describeError(convert.error)}
                onRetry={() => convert.reset()}
              />
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
              <p className="max-w-[220px] text-[11px] leading-relaxed text-subtle">
                Vectors are measured directly. Photos are measured only from the numbers you enter — never from the image itself.
              </p>
              <Button type="submit" disabled={convert.isPending}>
                {convert.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Sparkles className="h-4 w-4" />
                )}
                {convert.isPending ? 'Converting…' : 'Convert to 3D'}
              </Button>
            </div>
          </form>
        </SectionCard>

        <div className="space-y-4">
          <SectionCard
            title="Source drawing"
            description={
              sourcePreviewUrl
                ? 'The uploaded 2D drawing, kept beside the generated model for comparison.'
                : 'Vector files do not have a raster preview here.'
            }
          >
            {sourcePreviewUrl ? (
              <div className="rounded-xl border border-line bg-surface/50 p-3">
                <div className="relative inline-block w-full">
                  <img
                    src={sourcePreviewUrl}
                    alt={`Source drawing: ${file?.name ?? 'uploaded image'}`}
                    className="mx-auto max-h-[440px] w-full object-contain"
                  />
                  {sourcePreviewUrl && isRaster ? (
                    <svg
                      viewBox="0 0 100 100"
                      preserveAspectRatio="none"
                      className="absolute inset-0 h-full w-full cursor-crosshair"
                      onPointerDown={startSelection}
                      onPointerMove={moveSelection}
                      onPointerUp={finishSelection}
                      onPointerCancel={() => setSelection(null)}
                    >
                      {eraseBoxes.map((box, index) => (
                        <rect
                          key={`erase-${index}`}
                          x={box.x}
                          y={box.y}
                          width={box.width}
                          height={box.height}
                          fill="rgba(255,255,255,0.55)"
                          stroke="rgb(250,250,250)"
                          strokeWidth="0.4"
                        />
                      ))}
                      {selection ? (
                        <rect
                          x={Math.min(selection.x1, selection.x2)}
                          y={Math.min(selection.y1, selection.y2)}
                          width={Math.abs(selection.x2 - selection.x1)}
                          height={Math.abs(selection.y2 - selection.y1)}
                          fill="rgba(249,115,22,0.15)"
                          stroke="rgb(249,115,22)"
                          strokeWidth="0.4"
                          strokeDasharray="1 1"
                        />
                      ) : null}
                      {editedOutline && outlinePoints.length >= 3 ? (
                        <>
                          <polygon
                            points={outlinePoints.map((point) => {
                              const v = toView(point)
                              return `${v.x},${v.y}`
                            }).join(' ')}
                            fill="rgba(249,115,22,0.08)"
                            stroke="rgb(249,115,22)"
                            strokeWidth="0.4"
                          />
                          {editedOutline.holes.map((hole, index) => (
                            <polygon
                              key={`hole-${index}`}
                              points={hole.map((point) => {
                                const v = toView(point)
                                return `${v.x},${v.y}`
                              }).join(' ')}
                              fill="rgba(239,68,68,0.25)"
                              stroke="rgb(239,68,68)"
                              strokeWidth="0.4"
                              className="cursor-pointer"
                              onClick={(event) => {
                                const rect = event.currentTarget.ownerSVGElement?.getBoundingClientRect()
                                if (!rect) return
                                const x = ((event.clientX - rect.left) / rect.width) * outlineSpanX + minX
                                const y = ((event.clientY - rect.top) / rect.height) * outlineSpanY + minY
                                removeHoleAt(x, y)
                              }}
                            />
                          ))}
                          {outlinePoints.map((point, index) => {
                            const v = toView(point)
                            return (
                              <circle
                                key={`vertex-${index}`}
                                cx={v.x}
                                cy={v.y}
                                r="0.8"
                                fill="rgb(249,115,22)"
                                className="cursor-pointer"
                                onClick={() => removeVertex(point[0], point[1])}
                              />
                            )
                          })}
                        </>
                      ) : null}
                    </svg>
                  ) : null}
                </div>
                <p className="mt-2 truncate text-center font-mono text-[11px] text-subtle">
                  {file?.name}
                </p>
              </div>
            ) : (
              <div className="flex h-32 items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 text-xs text-subtle">
                Upload a PNG, JPG, WEBP or AVIF drawing to preview it here.
              </div>
            )}
          </SectionCard>

          <SectionCard
            title="Generated 3D preview"
            description="The converted GLB, rendered from the source drawing geometry"
            action={
              convert.isPending ? (
                <Badge tone="warn" dot>
                  Converting…
                </Badge>
              ) : result ? (
                <Badge tone="accent" dot>
                  Preview ready
                </Badge>
              ) : undefined
            }
          >
            <GeneratedModel
              url={result?.artifacts_base64?.glb
                ? `data:model/gltf-binary;base64,${result.artifacts_base64.glb}`
                : result?.downloads.glb ?? ''}
              depthMm={result ? (zDepth ?? result.depth_mm) : undefined}
              baseDepthMm={result?.depth_mm}
            />
          </SectionCard>

          {result ? (
            <>
              <SectionCard
                title="Measurement & topology"
                description="Reported by the converter from the generated mesh and the drawing or supplied spec — not estimated from an image"
              >
                <div className="grid gap-3 sm:grid-cols-2">
                  <MetricTile
                    label="Source bbox (mm)"
                    value={formatBbox2(result.source_dimensions_mm)}
                    hint={`Units: ${result.source_units} · scale ×${formatNumber(result.unit_scale_to_mm)}`}
                  />
                  <MetricTile
                    label="Output bbox (mm)"
                    value={formatBbox3(result.output_bbox_mm)}
                    hint="X × Y × Z of the generated solid"
                  />
                  <MetricTile
                    label="Measurement error"
                    value={
                      measurementError === null
                        ? 'Within tolerance'
                        : `${formatMm(measurementError)} mm`
                    }
                    hint={
                      errorTone === 'ok' ? 'Source and output dimensions agree' : 'Review before use'
                    }
                    tone={errorTone}
                  />
                  <div className="rounded-xl border border-line bg-surface/60 p-3.5">
                    <p className="eyebrow">Watertight</p>
                    <div className="mt-2">
                      <Badge tone={result.watertight ? 'ok' : 'warn'} dot={result.watertight}>
                        {result.watertight ? 'Closed solid' : 'Open mesh — review'}
                      </Badge>
                    </div>
                    <p className="mt-1.5 text-[11px] leading-snug text-subtle">
                      Manifold check on the exported mesh
                    </p>
                  </div>
                  <MetricTile
                    label="Profiles / holes"
                    value={`${formatNumber(result.profile_count)} / ${formatNumber(result.hole_count)}`}
                    hint="Closed contours detected in the source drawing"
                  />
                  <MetricTile
                    label="Vertices / faces"
                    value={`${formatNumber(result.vertex_count)} / ${formatNumber(result.face_count)}`}
                    hint="Generated mesh topology"
                  />
                  <MetricTile
                    label="Volume"
                    value={`${formatMm(result.volume_mm3 / 1000)} cm³`}
                    hint={`${formatNumber(result.volume_mm3)} mm³`}
                  />
                  <MetricTile
                    label="Operation / depth"
                    value={`${result.operation === 'extrude' ? 'Extrude' : 'Revolve'} · ${formatMm(result.depth_mm)} mm`}
                    hint={result.source_filename}
                  />
                </div>

                {result.declared_dimensions_mm.length > 0 ? (
                  <div className="mt-3 rounded-lg border border-line bg-canvas/50 px-3.5 py-2.5 text-xs text-muted">
                    <span className="font-medium text-ink">Declared on drawing:</span>{' '}
                    {result.declared_dimensions_mm.map((value) => formatMm(value)).join(' mm × ')} mm
                  </div>
                ) : null}

                {result.warnings.length > 0 ? (
                  <div className="mt-3 rounded-lg border border-warn/30 bg-warn/[0.06] px-3.5 py-3 text-warn" role="note">
                    <div className="flex items-center gap-2 text-xs font-semibold">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Conversion warnings
                    </div>
                    <ul className="mt-2 list-inside list-disc space-y-1 text-xs leading-relaxed text-warn/90">
                      {result.warnings.map((warning, index) => (
                        <li key={`${warning}-${index}`}>{warning}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </SectionCard>

              <SectionCard
                title="Download exports"
                description="Real mesh files written by the local converter"
              >
                <div className="flex flex-wrap gap-2">
                  {EXPORT_FORMATS.map((format) => (
                    <Button
                      key={format}
                      variant="outline"
                      size="sm"
                      onClick={() => void handleDownload(format)}
                      disabled={downloading !== null}
                    >
                      {downloading === format ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Download className="h-3.5 w-3.5" />
                      )}
                      Download {format.toUpperCase()}
                    </Button>
                  ))}
                </div>
                {downloadError ? (
                  <p className="mt-3 text-xs text-danger" role="alert">
                    {downloadError}
                  </p>
                ) : null}
                <p className="mt-3 text-[11px] leading-relaxed text-subtle">
                  Correct dimensions do not make a part manufacturable. Engineering review and
                  sign-off are still required.
                </p>
              </SectionCard>
            </>
          ) : null}
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <SectionCard
          title="Converter capabilities"
          description="What is actually available in this local proof of concept"
        >
          {capabilities.isPending ? (
            <div className="space-y-3">
              <Skeleton className="h-20 w-full rounded-xl" />
              <Skeleton className="h-14 w-full rounded-lg" />
              <Skeleton className="h-14 w-full rounded-lg" />
            </div>
          ) : capabilities.isError ? (
            <ErrorState
              title="Capabilities unavailable"
              message={describeError(capabilities.error)}
              onRetry={() => void capabilities.refetch()}
            />
          ) : localConverter ? (
            <>
              <div className="rounded-xl border border-accent/25 bg-accent/[0.05] p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex min-w-0 items-start gap-2.5">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
                      <Box className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-ink">Local vector converter</p>
                      <p className="mt-0.5 text-xs leading-relaxed text-muted">
                        {localConverter.description}
                      </p>
                    </div>
                  </div>
                  <Badge tone={localAvailable ? 'ok' : 'warn'} dot={localAvailable}>
                    {localAvailable
                      ? 'Available — real local conversion'
                      : `Not available (${localConverter.status})`}
                  </Badge>
                </div>
                <div className="mt-3 grid gap-2 sm:grid-cols-3">
                  <div className="rounded-lg border border-line bg-surface/60 px-3 py-2">
                    <p className="eyebrow">Formats</p>
                    <p className="mt-1 font-mono text-xs uppercase text-ink">
                      {localConverter.formats.join(' · ') || '—'}
                    </p>
                  </div>
                  <div className="rounded-lg border border-line bg-surface/60 px-3 py-2">
                    <p className="eyebrow">Operations</p>
                    <p className="mt-1 font-mono text-xs text-ink">
                      {localConverter.operations.join(' · ') || '—'}
                    </p>
                  </div>
                  <div className="rounded-lg border border-line bg-surface/60 px-3 py-2">
                    <p className="eyebrow">Exports</p>
                    <p className="mt-1 font-mono text-xs uppercase text-ink">
                      {localConverter.exports.join(' · ') || '—'}
                    </p>
                  </div>
                </div>
              </div>

              <div className="mt-4 space-y-2">
                <p className="eyebrow">Optional routes — not configured</p>
                {capabilities.data.providers.length === 0 ? (
                  <p className="text-sm text-subtle">No optional providers reported.</p>
                ) : (
                  capabilities.data.providers.map((provider) => (
                    <div
                      key={provider.key}
                      className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-line bg-surface/60 px-3.5 py-3"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <PlugZap className="h-3.5 w-3.5 shrink-0 text-subtle" />
                          <p className="text-sm font-medium text-ink">{provider.name}</p>
                          <Badge tone="neutral">Optional</Badge>
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-muted">
                          {provider.description}
                        </p>
                      </div>
                      <StatusChip status={provider.status} />
                    </div>
                  ))
                )}
                <p className="text-[11px] leading-relaxed text-subtle">
                  Optional external routes are visualisation-only here. They are not connected and
                  do not provide local dimensional conversion.
                </p>
              </div>
            </>
          ) : null}
        </SectionCard>

        <SectionCard
          title="Recent conversions"
          description="Select a previous result to reload its preview and metrics"
        >
          {jobs.isPending ? (
            <div className="space-y-2">
              {[0, 1, 2].map((index) => (
                <Skeleton key={index} className="h-14 w-full rounded-xl" />
              ))}
            </div>
          ) : jobs.isError ? (
            <ErrorState
              title="Could not load conversions"
              message={describeError(jobs.error)}
              onRetry={() => void jobs.refetch()}
            />
          ) : !jobs.data || jobs.data.length === 0 ? (
            <EmptyState
              title="No conversions yet"
              description="Your converted drawings and photos will appear here. Pick one to inspect its preview, dimensions and exports."
              icon={<Box className="h-5 w-5" />}
            />
          ) : (
            <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
              {jobs.data.map((job) => (
                <button
                  key={job.id}
                  type="button"
                  onClick={() => {
                    setResult(job)
                    setDownloadError(null)
                  }}
                  className={cn(
                    'flex w-full flex-wrap items-center justify-between gap-3 rounded-xl border px-3.5 py-3 text-left transition-colors',
                    result?.id === job.id
                      ? 'border-accent/40 bg-accent/[0.07]'
                      : 'border-line bg-surface/60 hover:border-line-strong',
                  )}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="hidden h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-surface text-accent sm:flex">
                      <Box className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink">{job.name}</p>
                      <p className="mt-0.5 truncate font-mono text-[11px] text-subtle">
                        {job.id} · {job.source_filename} · {formatDateTime(job.created_at)}
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="cyan">{job.source_format.toUpperCase()}</Badge>
                    <Badge tone="neutral">{job.operation}</Badge>
                    <span className="font-mono text-[11px] text-muted">
                      {formatBbox3(job.output_bbox_mm)} mm
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  )
}
