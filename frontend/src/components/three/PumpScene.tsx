import {
  useEffect,
  useRef,
  useState,
  type ComponentRef,
  type ReactNode,
  type RefObject,
} from 'react'
import { Canvas, useFrame, type ThreeEvent } from '@react-three/fiber'
import { ContactShadows, Grid, Html, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import { RotateCcw, Tags } from 'lucide-react'
import { cn } from '../../lib/utils'
import type { Component } from '../../types/api'

export const PUMP_NODE_IDS = [
  'casing',
  'impeller',
  'shaft',
  'bearings',
  'coupling',
  'motor',
  'seal',
] as const

export type PumpNodeId = (typeof PUMP_NODE_IDS)[number]

export const NODE_LABELS: Record<PumpNodeId, string> = {
  casing: 'Volute casing',
  impeller: 'Impeller',
  shaft: 'Shaft',
  bearings: 'Bearing housings',
  coupling: 'Coupling',
  motor: 'Drive motor',
  seal: 'Mechanical seal',
}

export interface PumpSceneProps {
  selectedNodeId: string | null
  onSelect: (nodeId: string | null) => void
  components?: Component[]
}

const HIGHLIGHT = '#e0793b'

interface SelectableProps {
  nodeId: PumpNodeId
  position: [number, number, number]
  selectedNodeId: string | null
  onSelect: (nodeId: string | null) => void
  showLabels: boolean
  labelText: string
  children: (highlighted: boolean) => ReactNode
}

/** Adds click/hover handling, a highlight flag and a floating label to a part group. */
function Selectable({
  nodeId,
  position,
  selectedNodeId,
  onSelect,
  showLabels,
  labelText,
  children,
}: SelectableProps) {
  const [hovered, setHovered] = useState(false)
  const selected = selectedNodeId === nodeId
  const highlighted = selected || hovered

  useEffect(() => () => {
    document.body.style.cursor = ''
  }, [])

  const handleOver = (event: ThreeEvent<PointerEvent>) => {
    event.stopPropagation()
    setHovered(true)
    document.body.style.cursor = 'pointer'
  }

  const handleOut = () => {
    setHovered(false)
    document.body.style.cursor = ''
  }

  return (
    <group
      position={position}
      scale={selected ? 1.045 : 1}
      onClick={(event) => {
        event.stopPropagation()
        onSelect(nodeId)
      }}
      onPointerOver={handleOver}
      onPointerOut={handleOut}
    >
      {children(highlighted)}
      {showLabels ? (
        <Html position={[0, 1.15, 0]} center distanceFactor={9} zIndexRange={[10, 0]}>
          <div
            className={cn(
              'pointer-events-none whitespace-nowrap rounded-md border px-2 py-1 text-[10px] font-medium shadow-lg backdrop-blur-sm',
              selected
                ? 'border-accent/60 bg-accent/20 text-accent-soft'
                : 'border-line-strong bg-canvas/85 text-muted',
            )}
          >
            {labelText}
          </div>
        </Html>
      ) : null}
    </group>
  )
}

function materialProps(highlight: boolean, color: string, metalness = 0.72, roughness = 0.38) {
  return {
    color,
    metalness,
    roughness,
    emissive: new THREE.Color(highlight ? HIGHLIGHT : '#000000'),
    emissiveIntensity: highlight ? 0.55 : 0,
  }
}

function MotorMesh({ highlight }: { highlight: boolean }) {
  const fins = [-0.72, -0.42, -0.12, 0.18, 0.48, 0.78]
  return (
    <group>
      <mesh rotation={[0, 0, Math.PI / 2]} castShadow receiveShadow>
        <cylinderGeometry args={[0.7, 0.7, 1.95, 40]} />
        <meshStandardMaterial {...materialProps(highlight, '#37536f', 0.62, 0.42)} />
      </mesh>
      {fins.map((x) => (
        <mesh key={x} position={[x, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
          <torusGeometry args={[0.705, 0.035, 10, 40]} />
          <meshStandardMaterial {...materialProps(highlight, '#28405c', 0.65, 0.45)} />
        </mesh>
      ))}
      <mesh position={[0, 0.86, 0]} castShadow>
        <boxGeometry args={[0.62, 0.3, 0.5]} />
        <meshStandardMaterial {...materialProps(highlight, '#2a3f59', 0.5, 0.5)} />
      </mesh>
      <mesh position={[-0.55, -0.78, 0]} castShadow>
        <boxGeometry args={[0.38, 0.26, 1.1]} />
        <meshStandardMaterial {...materialProps(highlight, '#223449', 0.55, 0.55)} />
      </mesh>
      <mesh position={[0.55, -0.78, 0]} castShadow>
        <boxGeometry args={[0.38, 0.26, 1.1]} />
        <meshStandardMaterial {...materialProps(highlight, '#223449', 0.55, 0.55)} />
      </mesh>
      <mesh position={[-1.02, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.74, 0.74, 0.1, 40]} />
        <meshStandardMaterial {...materialProps(highlight, '#1f3248', 0.7, 0.4)} />
      </mesh>
      <mesh position={[1.02, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.74, 0.74, 0.1, 40]} />
        <meshStandardMaterial {...materialProps(highlight, '#1f3248', 0.7, 0.4)} />
      </mesh>
    </group>
  )
}

function CouplingMesh({ highlight }: { highlight: boolean }) {
  return (
    <group>
      <mesh position={[-0.2, 0, 0]} rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[0.3, 0.3, 0.34, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#c39a52', 0.82, 0.32)} />
      </mesh>
      <mesh position={[0.2, 0, 0]} rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[0.3, 0.3, 0.34, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#c39a52', 0.82, 0.32)} />
      </mesh>
      <mesh rotation={[0, Math.PI / 2, 0]}>
        <torusGeometry args={[0.33, 0.055, 12, 36]} />
        <meshStandardMaterial {...materialProps(highlight, '#22364b', 0.6, 0.45)} />
      </mesh>
      {[0, 1, 2, 3].map((index) => {
        const angle = (index / 4) * Math.PI * 2
        return (
          <mesh
            key={index}
            position={[0, Math.sin(angle) * 0.27, Math.cos(angle) * 0.27]}
            rotation={[0, 0, Math.PI / 2]}
          >
            <cylinderGeometry args={[0.045, 0.045, 0.5, 10]} />
            <meshStandardMaterial {...materialProps(highlight, '#9aa9b9', 0.85, 0.3)} />
          </mesh>
        )
      })}
    </group>
  )
}

function ShaftMesh({
  highlight,
  rotatingRef,
}: {
  highlight: boolean
  rotatingRef: RefObject<THREE.Group | null>
}) {
  return (
    <group ref={rotatingRef}>
      <mesh rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[0.14, 0.14, 2.95, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#b0bfce', 0.9, 0.24)} />
      </mesh>
      <mesh position={[-1.32, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.2, 0.2, 0.18, 24]} />
        <meshStandardMaterial {...materialProps(highlight, '#8d9dae', 0.85, 0.3)} />
      </mesh>
      <mesh position={[1.32, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.2, 0.2, 0.18, 24]} />
        <meshStandardMaterial {...materialProps(highlight, '#8d9dae', 0.85, 0.3)} />
      </mesh>
    </group>
  )
}

function BearingMesh({ highlight }: { highlight: boolean }) {
  return (
    <group>
      {[-0.85, 0.7].map((x) => (
        <group key={x} position={[x, 0, 0]}>
          <mesh rotation={[0, 0, Math.PI / 2]} castShadow>
            <cylinderGeometry args={[0.36, 0.36, 0.44, 28]} />
            <meshStandardMaterial {...materialProps(highlight, '#4c6279', 0.7, 0.4)} />
          </mesh>
          <mesh position={[-0.23, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
            <torusGeometry args={[0.34, 0.045, 10, 30]} />
            <meshStandardMaterial {...materialProps(highlight, '#283e55', 0.7, 0.4)} />
          </mesh>
          <mesh position={[0.23, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
            <torusGeometry args={[0.34, 0.045, 10, 30]} />
            <meshStandardMaterial {...materialProps(highlight, '#283e55', 0.7, 0.4)} />
          </mesh>
          <mesh position={[0, -0.44, 0]}>
            <boxGeometry args={[0.5, 0.22, 0.5]} />
            <meshStandardMaterial {...materialProps(highlight, '#23384e', 0.55, 0.55)} />
          </mesh>
        </group>
      ))}
    </group>
  )
}

function SealMesh({ highlight }: { highlight: boolean }) {
  return (
    <group>
      <mesh rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[0.25, 0.25, 0.3, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#3a4d60', 0.75, 0.35)} />
      </mesh>
      <mesh rotation={[0, Math.PI / 2, 0]}>
        <torusGeometry args={[0.25, 0.055, 12, 32]} />
        <meshStandardMaterial {...materialProps(highlight, '#be7048', 0.65, 0.4)} />
      </mesh>
    </group>
  )
}

function CasingMesh({ highlight }: { highlight: boolean }) {
  const bolts = Array.from({ length: 8 }, (_, index) => (index / 8) * Math.PI * 2)
  return (
    <group>
      <mesh rotation={[0, 0, Math.PI / 2]} castShadow receiveShadow>
        <cylinderGeometry args={[1.02, 1.02, 0.6, 48]} />
        <meshStandardMaterial {...materialProps(highlight, '#2b6c72', 0.6, 0.45)} />
      </mesh>
      <mesh position={[0.32, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.92, 0.92, 0.08, 48]} />
        <meshStandardMaterial {...materialProps(highlight, '#357e88', 0.6, 0.42)} />
      </mesh>
      <mesh position={[-0.32, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.92, 0.92, 0.08, 48]} />
        <meshStandardMaterial {...materialProps(highlight, '#275c63', 0.6, 0.45)} />
      </mesh>
      <mesh position={[0.78, 0, 0]} rotation={[0, 0, Math.PI / 2]} castShadow>
        <cylinderGeometry args={[0.3, 0.3, 0.62, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#2f7379', 0.6, 0.45)} />
      </mesh>
      <mesh position={[1.1, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
        <torusGeometry args={[0.31, 0.06, 12, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#88b7bb', 0.7, 0.35)} />
      </mesh>
      <mesh position={[0, 1.12, 0]} castShadow>
        <cylinderGeometry args={[0.28, 0.28, 0.72, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#2f7379', 0.6, 0.45)} />
      </mesh>
      <mesh position={[0, 1.5, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.29, 0.06, 12, 28]} />
        <meshStandardMaterial {...materialProps(highlight, '#88b7bb', 0.7, 0.35)} />
      </mesh>
      {bolts.map((angle) => (
        <mesh
          key={angle}
          position={[0.38, Math.sin(angle) * 0.84, Math.cos(angle) * 0.84]}
          rotation={[0, 0, Math.PI / 2]}
        >
          <cylinderGeometry args={[0.045, 0.045, 0.1, 8]} />
          <meshStandardMaterial {...materialProps(highlight, '#a9c2c4', 0.85, 0.3)} />
        </mesh>
      ))}
      <mesh position={[0, -1.02, 0]}>
        <boxGeometry args={[0.7, 0.28, 0.9]} />
        <meshStandardMaterial {...materialProps(highlight, '#23424a', 0.55, 0.55)} />
      </mesh>
    </group>
  )
}

function ImpellerMesh({
  highlight,
  rotatingRef,
}: {
  highlight: boolean
  rotatingRef: RefObject<THREE.Group | null>
}) {
  const blades = Array.from({ length: 6 }, (_, index) => (index / 6) * Math.PI * 2)
  return (
    <group ref={rotatingRef}>
      <mesh rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.22, 0.22, 0.36, 24]} />
        <meshStandardMaterial {...materialProps(highlight, '#9db0c2', 0.88, 0.26)} />
      </mesh>
      <mesh position={[-0.16, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.64, 0.64, 0.05, 40]} />
        <meshStandardMaterial {...materialProps(highlight, '#b3c3d2', 0.85, 0.3)} />
      </mesh>
      {blades.map((angle) => (
        <group key={angle} rotation={[angle, 0, 0]}>
          <mesh position={[0, 0.42, 0]} rotation={[0.35, 0, 0]} castShadow>
            <boxGeometry args={[0.07, 0.5, 0.12]} />
            <meshStandardMaterial {...materialProps(highlight, '#c4d2de', 0.88, 0.25)} />
          </mesh>
        </group>
      ))}
      <mesh position={[0.2, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
        <torusGeometry args={[0.62, 0.035, 10, 40]} />
        <meshStandardMaterial {...materialProps(highlight, '#a9bcca', 0.85, 0.3)} />
      </mesh>
    </group>
  )
}

function useRotatingAssembly() {
  const shaftRef = useRef<THREE.Group>(null)
  const impellerRef = useRef<THREE.Group>(null)

  useFrame((_, delta) => {
    // Subtle, clearly illustrative motion — never presented as live telemetry.
    if (shaftRef.current) shaftRef.current.rotation.x += delta * 0.7
    if (impellerRef.current) impellerRef.current.rotation.x += delta * 0.7
  })

  return { shaftRef, impellerRef }
}

function PumpAssembly({
  selectedNodeId,
  onSelect,
  showLabels,
  labelFor,
}: {
  selectedNodeId: string | null
  onSelect: (nodeId: string | null) => void
  showLabels: boolean
  labelFor: (nodeId: PumpNodeId) => string
}) {
  // Refs for the rotating parts live in a dedicated hook so the frame loop stays isolated.
  const { shaftRef, impellerRef } = useRotatingAssembly()
  const common = { selectedNodeId, onSelect, showLabels }

  return (
    <group position={[0, 0.15, 0]}>
      {/* Stationary base skid */}
      <mesh position={[-0.4, -1.28, 0]} receiveShadow castShadow>
        <boxGeometry args={[8.2, 0.2, 1.9]} />
        <meshStandardMaterial color="#1b2b3d" metalness={0.45} roughness={0.7} />
      </mesh>
      <mesh position={[-0.4, -1.14, -0.8]}>
        <boxGeometry args={[8.2, 0.06, 0.12]} />
        <meshStandardMaterial color="#24384f" metalness={0.5} roughness={0.6} />
      </mesh>
      <mesh position={[-0.4, -1.14, 0.8]}>
        <boxGeometry args={[8.2, 0.06, 0.12]} />
        <meshStandardMaterial color="#24384f" metalness={0.5} roughness={0.6} />
      </mesh>

      <Selectable
        nodeId="motor"
        position={[-3.05, 0, 0]}
        labelText={labelFor('motor')}
        {...common}
      >
        {(highlight) => <MotorMesh highlight={highlight} />}
      </Selectable>

      <Selectable
        nodeId="coupling"
        position={[-1.62, 0, 0]}
        labelText={labelFor('coupling')}
        {...common}
      >
        {(highlight) => <CouplingMesh highlight={highlight} />}
      </Selectable>

      <Selectable nodeId="shaft" position={[0.1, 0, 0]} labelText={labelFor('shaft')} {...common}>
        {(highlight) => <ShaftMesh highlight={highlight} rotatingRef={shaftRef} />}
      </Selectable>

      <Selectable
        nodeId="bearings"
        position={[0, 0, 0]}
        labelText={labelFor('bearings')}
        {...common}
      >
        {(highlight) => <BearingMesh highlight={highlight} />}
      </Selectable>

      <Selectable nodeId="seal" position={[1.24, 0, 0]} labelText={labelFor('seal')} {...common}>
        {(highlight) => <SealMesh highlight={highlight} />}
      </Selectable>

      <Selectable nodeId="casing" position={[2.05, 0, 0]} labelText={labelFor('casing')} {...common}>
        {(highlight) => <CasingMesh highlight={highlight} />}
      </Selectable>

      <Selectable
        nodeId="impeller"
        position={[2.05, 0, 0]}
        labelText={labelFor('impeller')}
        {...common}
      >
        {(highlight) => <ImpellerMesh highlight={highlight} rotatingRef={impellerRef} />}
      </Selectable>
    </group>
  )
}

export function PumpScene({ selectedNodeId, onSelect, components = [] }: PumpSceneProps) {
  const controlsRef = useRef<ComponentRef<typeof OrbitControls>>(null)
  const [showLabels, setShowLabels] = useState(true)

  const labelFor = (nodeId: PumpNodeId): string =>
    components.find((component) => component.model_node_id === nodeId)?.name ?? NODE_LABELS[nodeId]

  const selectedName =
    selectedNodeId && selectedNodeId in NODE_LABELS
      ? labelFor(selectedNodeId as PumpNodeId)
      : null

  return (
    <div className="relative h-[420px] w-full overflow-hidden rounded-xl border border-line bg-[#0c1424] md:h-[500px]">
      <Canvas
        camera={{ position: [7.5, 4.5, 8.5], fov: 42, near: 0.1, far: 100 }}
        dpr={[1, 1.75]}
        shadows
        onPointerMissed={() => onSelect(null)}
      >
        <color attach="background" args={['#0c1424']} />
        <fog attach="fog" args={['#0c1424', 16, 32]} />
        <ambientLight intensity={0.85} />
        <hemisphereLight args={['#bcd7ff', '#0b1220', 0.55]} />
        <directionalLight
          position={[5, 9, 6]}
          intensity={2.4}
          castShadow
          shadow-mapSize={[1024, 1024]}
          shadow-camera-left={-10}
          shadow-camera-right={10}
          shadow-camera-top={10}
          shadow-camera-bottom={-10}
        />
        <pointLight position={[-5, 3, 4]} intensity={18} color="#5eead4" distance={22} />
        <pointLight position={[4, 2, -5]} intensity={12} color="#38bdf8" distance={20} />

        <PumpAssembly
          selectedNodeId={selectedNodeId}
          onSelect={onSelect}
          showLabels={showLabels}
          labelFor={labelFor}
        />

        <Grid
          position={[0, -1.42, 0]}
          args={[24, 24]}
          cellSize={0.5}
          cellThickness={0.5}
          cellColor="#1d2c42"
          sectionSize={2}
          sectionThickness={1}
          sectionColor="#215253"
          fadeDistance={22}
          fadeStrength={1.4}
          infiniteGrid
        />
        <ContactShadows
          position={[0, -1.4, 0]}
          opacity={0.5}
          scale={18}
          blur={2.6}
          far={5}
          color="#000000"
        />

        <OrbitControls
          ref={controlsRef}
          makeDefault
          enableDamping
          dampingFactor={0.08}
          minDistance={5}
          maxDistance={20}
          maxPolarAngle={Math.PI / 2.05}
          target={[0, 0, 0]}
        />
      </Canvas>

      {/* Viewer overlays */}
      <div className="pointer-events-none absolute inset-x-0 top-0 flex flex-wrap items-start justify-between gap-2 p-3">
        <div className="pointer-events-auto flex flex-col gap-1.5">
          <div className="flex items-center gap-2 rounded-md border border-warn/30 bg-canvas/85 px-2.5 py-1.5 text-[10px] font-medium text-warn backdrop-blur-sm">
            <span className="h-1.5 w-1.5 rounded-full bg-warn" />
            Illustrative geometry — not engineering CAD / CAD truth
          </div>
          <span className="rounded-md border border-line-strong bg-canvas/70 px-2 py-1 text-[10px] text-subtle backdrop-blur-sm">
            Demo model · centrifugal pump · drag to orbit, scroll to zoom
          </span>
        </div>
        <div className="pointer-events-auto flex gap-2">
          <button
            type="button"
            onClick={() => setShowLabels((value) => !value)}
            className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-canvas/85 px-2.5 py-1.5 text-[11px] text-muted backdrop-blur-sm transition-colors hover:text-ink"
            aria-pressed={showLabels}
          >
            <Tags className="h-3.5 w-3.5" />
            Labels {showLabels ? 'on' : 'off'}
          </button>
          <button
            type="button"
            onClick={() => controlsRef.current?.reset()}
            className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-canvas/85 px-2.5 py-1.5 text-[11px] text-muted backdrop-blur-sm transition-colors hover:text-ink"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset view
          </button>
        </div>
      </div>

      <div className="pointer-events-none absolute inset-x-0 bottom-0 flex items-end justify-between gap-2 p-3">
        <div className="rounded-md border border-line-strong bg-canvas/80 px-2.5 py-1.5 text-[10px] text-subtle backdrop-blur-sm">
          {selectedName ? (
            <>
              Selected: <span className="font-medium text-accent-soft">{selectedName}</span>
            </>
          ) : (
            'Select a component in the model or tree'
          )}
        </div>
        <div className="hidden rounded-md border border-line-strong bg-canvas/80 px-2.5 py-1.5 text-[10px] text-subtle backdrop-blur-sm sm:block">
          7 selectable nodes
        </div>
      </div>
    </div>
  )
}
