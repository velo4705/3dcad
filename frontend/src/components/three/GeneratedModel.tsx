import {
  Component as ReactComponent,
  Suspense,
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
  type ComponentRef,
  type ReactNode,
} from 'react'
import { Canvas, type ThreeEvent } from '@react-three/fiber'
import { OrbitControls, useGLTF } from '@react-three/drei'
import * as THREE from 'three'
import { AlertTriangle, Box, RotateCcw } from 'lucide-react'
import { resolveApiUrl } from '../../lib/api'
import { cn, formatNumber } from '../../lib/utils'

export interface GeneratedModelHandle {
  reset: () => void
}

/** Colour of the surface under the pointer, sampled from the embedded texture. */
export interface ModelSample {
  rgb: [number, number, number]
  uv: [number, number]
}

type SampleImage = HTMLImageElement | HTMLCanvasElement | ImageBitmap

const sampleCanvases = new WeakMap<object, HTMLCanvasElement>()

/** Read one texel from a GLTF texture image, honouring the texture's flipY. */
function texturePixel(
  image: SampleImage,
  u: number,
  v: number,
  flipY: boolean,
): [number, number, number] | null {
  const width = Number(image.width ?? 0)
  const height = Number(image.height ?? 0)
  if (!width || !height) return null
  let canvas = sampleCanvases.get(image)
  if (!canvas) {
    canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const context = canvas.getContext('2d', { willReadFrequently: true })
    if (!context) return null
    context.drawImage(image, 0, 0, width, height)
    sampleCanvases.set(image, canvas)
  }
  const context = canvas.getContext('2d', { willReadFrequently: true })
  if (!context) return null
  const x = Math.min(width - 1, Math.max(0, Math.floor(u * width)))
  const row = flipY ? 1 - v : v
  const y = Math.min(height - 1, Math.max(0, Math.floor(row * height)))
  const data = context.getImageData(x, y, 1, 1).data
  return [data[0], data[1], data[2]]
}

export interface GeneratedModelProps {
  /** Relative `/api/...` download path (or absolute URL) for a generated GLB. */
  url: string
  /** User-selected Z depth in mm; applied without re-running conversion. */
  depthMm?: number
  /** Z depth the source mesh was generated with, used as the scale basis. */
  baseDepthMm?: number
  className?: string
  /** Called with the colour under the pointer, or null when it leaves the model. */
  onSample?: (sample: ModelSample | null) => void
  /** Rendered in the viewer's bottom bar, between the hint chips. */
  overlay?: ReactNode
  /** Short honesty note shown over the viewer. */
  note?: string
}

interface ViewerBoundaryProps {
  children: ReactNode
  resetKey: string
  onRetry: () => void
}

interface ViewerBoundaryState {
  error: string | null
}

/** Keeps a failed GLB fetch from taking down the rest of the page. */
class ViewerErrorBoundary extends ReactComponent<ViewerBoundaryProps, ViewerBoundaryState> {
  state: ViewerBoundaryState = { error: null }

  static getDerivedStateFromError(error: unknown): ViewerBoundaryState {
    return {
      error: error instanceof Error ? error.message : 'The generated GLB could not be loaded.',
    }
  }

  componentDidUpdate(previous: ViewerBoundaryProps): void {
    if (previous.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null })
    }
  }

  render(): ReactNode {
    const { error } = this.state
    if (error) {
      return (
        <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-danger/30 bg-danger/10 text-danger">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-ink">3D preview unavailable</p>
            <p className="mt-1 max-w-sm text-xs leading-relaxed text-muted">
              The generated GLB could not be displayed. The model files may still be downloadable
              below. Detail: {error}
            </p>
          </div>
          <button
            type="button"
            onClick={this.props.onRetry}
            className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-canvas/85 px-2.5 py-1.5 text-[11px] text-muted transition-colors hover:text-ink"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Retry preview
          </button>
        </div>
      )
    }
    return this.props.children
  }
}

/** Loads the generated GLB and normalises it into a comfortable, centred view. */
function GeneratedMesh({
  url,
  zRatio,
  onSample,
}: {
  url: string
  zRatio: number
  onSample?: (sample: ModelSample | null) => void
}) {
  const { scene } = useGLTF(url)

  const model = useMemo(() => {
    const copy = scene.clone(true)
    const box = new THREE.Box3().setFromObject(copy)
    const size = box.getSize(new THREE.Vector3())
    const center = box.getCenter(new THREE.Vector3())
    const maxDimension = Math.max(size.x, size.y, size.z)
    const scale = Number.isFinite(maxDimension) && maxDimension > 0 ? 3 / maxDimension : 1

    // Centre on all three axes and normalise display size, so a full 360°
    // orbit inspects the object itself rather than a ground plane.
    // Physical millimetre dimensions are reported separately from the source result.
    copy.position.set(-center.x * scale, -center.y * scale, -center.z * scale)
    copy.scale.set(scale, scale, scale * zRatio)
    copy.position.z = -center.z * scale * zRatio
    copy.traverse((object) => {
      if (object instanceof THREE.Mesh) {
        object.castShadow = true
        object.receiveShadow = true
      }
    })
    return copy
  }, [scene, zRatio])

  // Each conversion has a unique URL. The parent evicts the previous URL from
  // the GLTF cache after a delay, once this viewer has unmounted - clearing
  // during unmount races with React/R3F teardown in development.

  const handleMove = (event: ThreeEvent<PointerEvent>) => {
    if (!onSample) return
    event.stopPropagation()
    const hit = event.intersections[0]
    const uv = hit?.uv
    if (!hit || !uv) {
      onSample(null)
      return
    }
    const mesh = hit.object as THREE.Mesh
    const material = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material
    const map = (material as THREE.MeshStandardMaterial | undefined)?.map
    const image = map?.image as SampleImage | undefined
    const rgb = image ? texturePixel(image, uv.x, uv.y, map?.flipY ?? true) : null
    onSample(rgb ? { rgb, uv: [uv.x, uv.y] } : null)
  }

  return (
    <primitive
      object={model}
      onPointerMove={handleMove}
      onPointerOut={() => onSample?.(null)}
    />
  )
}

export const GeneratedModel = forwardRef<GeneratedModelHandle, GeneratedModelProps>(
  function GeneratedModel({
    url,
    depthMm,
    baseDepthMm,
    className,
    onSample,
    overlay,
    note = 'Generated from source drawing coordinates · not engineering-validated',
  }, ref) {
    const controlsRef = useRef<ComponentRef<typeof OrbitControls>>(null)
    const [retryKey, setRetryKey] = useState(0)
    const [frontView, setFrontView] = useState(false)
    const resolvedUrl = resolveApiUrl(url)
    const base = baseDepthMm && baseDepthMm > 0 ? baseDepthMm : depthMm
    const zRatio = depthMm && base && base > 0 ? depthMm / base : 1

    const reset = useCallback(() => {
      controlsRef.current?.reset()
    }, [])

    // Each generated GLB gets a unique data URL, and drei's GLTF cache would
    // keep every one of them for the life of the page. Evict the previous URL
    // once its viewer has unmounted, so repeated runs do not accumulate memory.
    const previousUrl = useRef('')
    useEffect(() => {
      const old = previousUrl.current
      previousUrl.current = resolvedUrl
      if (!old || old === resolvedUrl) return
      const timer = setTimeout(() => useGLTF.clear(old), 1000)
      return () => clearTimeout(timer)
    }, [resolvedUrl])

    useImperativeHandle(ref, () => ({ reset }), [reset])

    const boundaryKey = `${resolvedUrl}::${retryKey}`

    return (
      <div
        className={cn(
          'relative h-[460px] w-full overflow-hidden rounded-xl border border-line bg-canvas md:h-[560px]',
          className,
        )}
      >
        <ViewerErrorBoundary
          resetKey={boundaryKey}
          onRetry={() => setRetryKey((value) => value + 1)}
        >
          <Canvas
            key={frontView ? 'front' : 'iso'}
            camera={{
              position: frontView ? [0, 0, 6] : [4.4, 3.2, 5],
              fov: 42,
              near: 0.01,
              far: 500,
            }}
            dpr={[1, 1.75]}
            shadows
          >
            <color attach="background" args={['#141210']} />
            <fog attach="fog" args={['#141210', 12, 30]} />
            <ambientLight intensity={0.9} />
            <hemisphereLight args={['#f2eee7', '#141210', 0.55]} />
            <directionalLight
              position={[5, 9, 6]}
              intensity={2.2}
              color="#ffd9b0"
              castShadow
              shadow-mapSize={[1024, 1024]}
              shadow-camera-left={-6}
              shadow-camera-right={6}
              shadow-camera-top={6}
              shadow-camera-bottom={-6}
            />
            <pointLight position={[-4, 3, 4]} intensity={14} color="#e0793b" distance={18} />

            {url ? (
            <Suspense fallback={null}>
              <GeneratedMesh url={resolvedUrl} zRatio={zRatio} onSample={onSample} />
            </Suspense>
            ) : null}

            <OrbitControls
              ref={controlsRef}
              makeDefault
              enableDamping
              dampingFactor={0.08}
              minDistance={1.8}
              maxDistance={14}
              minPolarAngle={0}
              maxPolarAngle={Math.PI}
              target={[0, 0, 0]}
            />
          </Canvas>
        </ViewerErrorBoundary>

        {!url ? (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-2 px-6 text-center">
            <Box className="h-7 w-7 text-subtle" />
            <p className="text-sm font-semibold text-ink">
              Upload a vector drawing to see the generated solid
            </p>
            <p className="max-w-sm text-xs leading-relaxed text-muted">
              The converted GLB is rendered here. Only vector input is supported locally;
              photos and scanned sketches are not traced.
            </p>
          </div>
        ) : null}

        <div className="pointer-events-none absolute inset-x-0 top-0 flex flex-wrap items-start justify-between gap-2 p-3">
          <div className="flex max-w-[78%] items-center gap-2 rounded-md border border-warn/30 bg-canvas/85 px-2.5 py-1.5 text-[10px] font-medium leading-snug text-warn backdrop-blur-sm">
            <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-warn" />
            {note}
          </div>
          <div className="pointer-events-auto flex items-center gap-2">
            <button
              type="button"
              onClick={() => setFrontView((value) => !value)}
              className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-canvas/85 px-2.5 py-1.5 text-[11px] text-muted backdrop-blur-sm transition-colors hover:text-ink"
            >
              {frontView ? '3D view' : 'Front view'}
            </button>
            <button
              type="button"
              onClick={reset}
              className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-canvas/85 px-2.5 py-1.5 text-[11px] text-muted backdrop-blur-sm transition-colors hover:text-ink"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset view
            </button>
          </div>
        </div>

        <div className="pointer-events-none absolute inset-x-0 bottom-0 flex flex-wrap items-end justify-between gap-2 p-3">
          <span className="rounded-md border border-line-strong bg-canvas/80 px-2.5 py-1.5 text-[10px] text-subtle backdrop-blur-sm">
            Drag to orbit · scroll to zoom
          </span>
          {overlay}
          <span className="rounded-md border border-line-strong bg-canvas/80 px-2.5 py-1.5 text-[10px] text-subtle backdrop-blur-sm">
            {depthMm ? `Z depth ${formatNumber(depthMm)} mm · live` : 'Auto-scaled for display · actual dimensions in mm below'}
          </span>
        </div>
      </div>
    )
  },
)
