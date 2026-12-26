import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import type {
  ConversionCapabilities,
  ConversionJobAccepted,
  ConversionJobStatus,
  ConversionResult,
  ConvertDrawingRequest,
  BurnAiResult,
  HandReconstructionResult,
  PhotogrammetryJobAccepted,
  PhotogrammetryJobStatus,
  PhotogrammetryResult,
  TracePreview,
} from '../types/api'
import { queryKeys } from './useAssets'

export const conversionKeys = {
  jobs: ['conversion', 'jobs'] as const,
  capabilities: ['conversion', 'capabilities'] as const,
}

export function useConversionJobs() {
  return useQuery({
    queryKey: conversionKeys.jobs,
    queryFn: () => api.get<ConversionResult[]>('/conversion/jobs'),
  })
}

export function useConversionCapabilities() {
  return useQuery({
    queryKey: conversionKeys.capabilities,
    queryFn: () => api.get<ConversionCapabilities>('/conversion/capabilities'),
    staleTime: 5 * 60_000,
  })
}

async function pollConversionJob(
  jobId: string,
  onProgress?: (status: ConversionJobStatus) => void,
): Promise<ConversionResult> {
  for (let attempt = 0; attempt < 90; attempt += 1) {
    const status = await api.get<ConversionJobStatus>(
      `/conversion/jobs/${encodeURIComponent(jobId)}`,
    )
    onProgress?.(status)
    if (status.status === 'completed' && status.result) return status.result
    if (status.status === 'failed') {
      throw new Error(status.error || 'Conversion failed')
    }
    await new Promise((resolve) => setTimeout(resolve, 1000))
  }
  throw new Error('Conversion timed out; please retry')
}

export function useTraceDrawing() {
  return useMutation({
    mutationFn: async (request: ConvertDrawingRequest) => {
      const form = new FormData()
      form.append('file', request.file)
      form.append('auto_scale', String(request.auto_scale ?? true))
      if (!request.auto_scale) {
        if (Number.isFinite(request.width_mm)) form.append('width_mm', String(request.width_mm))
        if (Number.isFinite(request.height_mm)) form.append('height_mm', String(request.height_mm))
      }
      if (request.crop) {
        form.append('crop_x', String(request.crop.x))
        form.append('crop_y', String(request.crop.y))
        form.append('crop_w', String(request.crop.width))
        form.append('crop_h', String(request.crop.height))
      }
      if (request.eraseBoxes?.length) {
        form.append('erase_boxes', JSON.stringify(request.eraseBoxes))
      }
      return api.postForm<TracePreview>('/conversion/trace', form)
    },
  })
}

export function useHandVideoReconstruction() {
  return useMutation({
    mutationFn: (input: {
      file: File
      detail: string
      targetLengthMm: number
      forearmMm: number
      maxFrames: number
    }) => {
      const form = new FormData()
      form.append('file', input.file)
      form.append('detail', input.detail)
      form.append('target_length_mm', String(input.targetLengthMm))
      form.append('forearm_mm', String(input.forearmMm))
      form.append('max_frames', String(input.maxFrames))
      return api.postForm<HandReconstructionResult>('/photogrammetry/hand/video/reconstruct', form)
    },
  })
}

export function useHandReconstruction() {
  return useMutation({
    mutationFn: (input: {
      files: File[]
      detail: string
      targetLengthMm: number
      forearmMm: number
      cleanup?: boolean
      cleanupEngine?: string
      bodySegment?: string
      ageBand?: string
    }) => {
      const form = new FormData()
      input.files.forEach((file) => form.append('files', file))
      form.append('detail', input.detail)
      form.append('target_length_mm', String(input.targetLengthMm))
      form.append('forearm_mm', String(input.forearmMm))
      form.append('cleanup', String(input.cleanup ?? false))
      form.append('cleanup_engine', input.cleanupEngine ?? 'auto')
      form.append('body_segment', input.bodySegment ?? '')
      form.append('age_band', input.ageBand ?? 'adult')
      return api.postForm<HandReconstructionResult>('/photogrammetry/hand/reconstruct', form)
    },
  })
}

export function useHandAiReconstruction() {
  return useMutation({
    mutationFn: (input: {
      files: File[]
      detail: string
      targetLengthMm: number
      cleanup?: boolean
      cleanupEngine?: string
    }) => {
      const form = new FormData()
      input.files.forEach((file) => form.append('files', file))
      form.append('detail', input.detail)
      form.append('target_length_mm', String(input.targetLengthMm))
      form.append('cleanup', String(input.cleanup ?? false))
      form.append('cleanup_engine', input.cleanupEngine ?? 'auto')
      return api.postForm<HandReconstructionResult>('/photogrammetry/hand/ai/reconstruct', form)
    },
  })
}

export function useModelImport() {
  return useMutation({
    mutationFn: (input: { file: File; unitScaleMm: number }) => {
      const form = new FormData()
      form.append('file', input.file)
      form.append('unit_scale_mm', String(input.unitScaleMm))
      return api.postForm<HandReconstructionResult>('/photogrammetry/hand/import', form)
    },
  })
}

export function useModelAiEstimate() {
  return useMutation({
    mutationFn: (input: { file: File }) => {
      const form = new FormData()
      form.append('file', input.file)
      return api.postForm<BurnAiResult>('/photogrammetry/hand/import/ai-estimate', form)
    },
  })
}

export function usePanoramaReconstruction() {
  return useMutation({
    mutationFn: (input: {
      file: File
      detail: string
      targetLengthMm: number
      forearmMm: number
    }) => {
      const form = new FormData()
      form.append('file', input.file)
      form.append('detail', input.detail)
      form.append('target_length_mm', String(input.targetLengthMm))
      form.append('forearm_mm', String(input.forearmMm))
      return api.postForm<HandReconstructionResult>(
        '/photogrammetry/hand/panorama/reconstruct',
        form,
      )
    },
  })
}

export function useBurnAiAnalysis() {
  return useMutation({
    mutationFn: (input: { file: File; manual: Record<string, unknown> }) => {
      const form = new FormData()
      form.append('file', input.file)
      form.append('manual_json', JSON.stringify(input.manual))
      return api.postForm<BurnAiResult>('/photogrammetry/burn/ai/analysis', form)
    },
  })
}

async function pollPhotogrammetry(
  jobId: string,
  onProgress?: (status: PhotogrammetryJobStatus) => void,
): Promise<PhotogrammetryResult> {
  for (let attempt = 0; attempt < 300; attempt += 1) {
    const status = await api.get<PhotogrammetryJobStatus>(
      `/photogrammetry/jobs/${encodeURIComponent(jobId)}`,
    )
    onProgress?.(status)
    if (status.status === 'completed' && status.result) return status.result
    if (status.status === 'failed') throw new Error(status.error || 'Reconstruction failed')
    await new Promise((resolve) => setTimeout(resolve, 1000))
  }
  throw new Error('Reconstruction timed out; please retry')
}

export function usePhotogrammetry() {
  return useMutation({
    mutationFn: async (input: {
      files: File[]
      azimuths: number[]
      focalPx: number
      elevationDeg: number
      radius: number
      resolution: number
      crops: Array<[number, number, number, number]>
      cleanup: boolean
      targetFaces?: number
      cleanupEngine?: string
      quality?: string
      imageMaxDim?: number
      targetLengthMm?: number
      onProgress?: (status: PhotogrammetryJobStatus) => void
    }) => {
      const form = new FormData()
      input.files.forEach((file) => form.append('files', file))
      form.append('azimuths', JSON.stringify(input.azimuths))
      form.append('focal_px', String(input.focalPx))
      form.append('elevation_deg', String(input.elevationDeg))
      form.append('radius', String(input.radius))
      form.append('resolution', String(input.resolution))
      form.append('crops', JSON.stringify(input.crops))
      form.append('cleanup', String(input.cleanup))
      if (input.targetFaces) form.append('target_faces', String(input.targetFaces))
      form.append('cleanup_engine', input.cleanupEngine ?? 'auto')
      form.append('quality', input.quality ?? 'medium')
      if (input.imageMaxDim) form.append('image_max_dim', String(input.imageMaxDim))
      if (input.targetLengthMm) form.append('target_length_mm', String(input.targetLengthMm))
      const accepted = await api.postForm<PhotogrammetryJobAccepted>(
        '/photogrammetry/reconstruct',
        form,
      )
      return pollPhotogrammetry(accepted.id, input.onProgress)
    },
  })
}

export function useConvertDrawing() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (request: ConvertDrawingRequest) => {
      const form = new FormData()
      form.append('file', request.file)
      form.append('operation', request.operation)
      form.append('depth_mm', String(request.depth_mm))
      if (request.unit_override) form.append('unit_override', request.unit_override)
      if (request.name?.trim()) form.append('name', request.name.trim())
      if (request.spec?.trim()) form.append('spec', request.spec.trim())
      if (request.crop) {
        form.append('crop_x', String(request.crop.x))
        form.append('crop_y', String(request.crop.y))
        form.append('crop_w', String(request.crop.width))
        form.append('crop_h', String(request.crop.height))
      }
      if (request.eraseBoxes?.length) {
        form.append('erase_boxes', JSON.stringify(request.eraseBoxes))
      }
      if (request.trace) {
        form.append('trace', 'true')
        form.append('auto_scale', String(request.auto_scale ?? false))
        form.append('vision', String(request.vision ?? false))
        if (request.auto_scale !== true) {
          if (Number.isFinite(request.width_mm)) form.append('width_mm', String(request.width_mm))
          if (Number.isFinite(request.height_mm)) form.append('height_mm', String(request.height_mm))
        }
      }
      const accepted = await api.postForm<ConversionJobAccepted>(
        '/conversion/convert-async',
        form,
      )
      if (accepted.result) return accepted.result
      const { setConversionProgress } = await import('../store/useAppStore').then(
        (module) => module.useAppStore.getState(),
      )
      try {
        return await pollConversionJob(accepted.id, (status) => {
          setConversionProgress({
            stage: status.stage,
            percent: status.progress,
            message: status.message,
          })
        })
      } finally {
        setConversionProgress(null)
      }
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: conversionKeys.jobs })
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard })
    },
  })
}
