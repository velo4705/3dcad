import { useMemo, useState } from 'react'
import {
  BookOpen,
  FileText,
  Quote,
  Search,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { Button } from '../components/ui/button'
import { Field, Input } from '../components/ui/input'
import { Select } from '../components/ui/select'
import { Badge } from '../components/ui/badge'
import { Dialog } from '../components/ui/dialog'
import { StatusChip } from '../components/ui/status-chip'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { SkeletonText, TableSkeleton } from '../components/ui/skeleton'
import {
  useDeleteDocument,
  useDocuments,
  useKnowledgeSearch,
  useUploadDocument,
} from '../hooks/useKnowledge'
import { useAssets } from '../hooks/useAssets'
import { describeError } from '../lib/api'
import { cn, formatDate, titleCase } from '../lib/utils'
import type { KnowledgeDocument } from '../types/api'

const ALLOWED_EXTENSIONS = ['pdf', 'txt', 'md']
const MAX_FILE_BYTES = 20 * 1024 * 1024

export function KnowledgeHub() {
  const documents = useDocuments()
  const assets = useAssets()
  const upload = useUploadDocument()
  const remove = useDeleteDocument()

  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [applicability, setApplicability] = useState('')
  const [uploadError, setUploadError] = useState<string | null>(null)

  const [searchInput, setSearchInput] = useState('')
  const [submittedQuery, setSubmittedQuery] = useState('')
  const [searchAsset, setSearchAsset] = useState('all')
  const [topK, setTopK] = useState('5')
  const [pendingDelete, setPendingDelete] = useState<KnowledgeDocument | null>(null)

  const search = useKnowledgeSearch(
    { query: submittedQuery, asset_id: searchAsset === 'all' ? null : searchAsset, top_k: Number(topK) },
    submittedQuery.trim().length > 0,
  )

  const onFileChange = (incoming: File | undefined) => {
    setUploadError(null)
    if (!incoming) return
    const extension = incoming.name.split('.').pop()?.toLowerCase() ?? ''
    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setUploadError('Only PDF, TXT and MD documents are accepted in this demo.')
      return
    }
    if (incoming.size > MAX_FILE_BYTES) {
      setUploadError('Files larger than 20 MB are not accepted in this demo.')
      return
    }
    setFile(incoming)
    if (!title) setTitle(incoming.name.replace(/\.[^.]+$/, ''))
  }

  const handleUpload = () => {
    if (!file) {
      setUploadError('Choose a document to upload.')
      return
    }
    const form = new FormData()
    form.append('file', file)
    if (title.trim()) form.append('title', title.trim())
    if (applicability.trim()) form.append('asset_applicability', applicability.trim())

    upload.mutate(form, {
      onSuccess: () => {
        setFile(null)
        setTitle('')
        setApplicability('')
        setUploadError(null)
      },
    })
  }

  const indexedCount = useMemo(
    () => (documents.data ?? []).filter((doc) => doc.ingestion_status.toLowerCase() === 'indexed').length,
    [documents.data],
  )

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Intelligence · Grounded knowledge"
        title="Knowledge Hub"
        description="Upload synthetic manuals, inspect indexing status and search passages that the Copilot can cite. Citations always come from the backend."
        actions={
          <Badge tone="accent" dot>
            {indexedCount} indexed / {documents.data?.length ?? 0} documents
          </Badge>
        }
      />

      <DemoBanner compact />

      <div className="grid gap-4 xl:grid-cols-[1fr_1.25fr]">
        <SectionCard title="Upload a document" description="PDF, TXT or MD · local demo storage">
          <div className="space-y-4">
            <label
              htmlFor="knowledge-file"
              className="flex cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed border-line-strong bg-surface/50 px-4 py-7 text-center transition-colors hover:border-accent/50 hover:bg-line/30"
            >
              <UploadCloud className="h-6 w-6 text-accent" />
              <span className="text-sm font-medium text-ink">
                {file ? file.name : 'Choose a manual or note'}
              </span>
              <span className="text-[11px] text-subtle">PDF, TXT, MD · max 20 MB</span>
              <input
                id="knowledge-file"
                type="file"
                accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
                className="sr-only"
                onChange={(event) => onFileChange(event.target.files?.[0])}
              />
            </label>
            {uploadError ? <p className="text-xs text-danger">{uploadError}</p> : null}

            <Field label="Title" hint="Optional — defaults to the file name">
              <Input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Maintenance manual — Pump P-101" />
            </Field>
            <Field label="Asset applicability" hint="Comma-separated asset IDs, or leave blank for general documents">
              <Input
                value={applicability}
                onChange={(event) => setApplicability(event.target.value)}
                placeholder="AST-101, AST-102"
              />
            </Field>

            {upload.isError ? <ErrorState title="Upload failed" message={describeError(upload.error)} /> : null}

            <div className="flex justify-end border-t border-line pt-4">
              <Button onClick={handleUpload} disabled={upload.isPending}>
                <UploadCloud className="h-4 w-4" />
                {upload.isPending ? 'Uploading…' : 'Upload & index'}
              </Button>
            </div>
          </div>
        </SectionCard>

        <SectionCard
          title="Search indexed passages"
          description="Returns verbatim excerpts with source references"
        >
          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle" />
              <Input
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') setSubmittedQuery(searchInput)
                }}
                placeholder="e.g. bearing vibration threshold"
                className="pl-9"
              />
            </div>
            <div className="w-full sm:w-[180px]">
              <Select value={searchAsset} onChange={(event) => setSearchAsset(event.target.value)}>
                <option value="all">All assets</option>
                {(assets.data ?? []).map((asset) => (
                  <option key={asset.id} value={asset.id}>
                    {asset.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="w-full sm:w-[92px]">
              <Select value={topK} onChange={(event) => setTopK(event.target.value)}>
                {['3', '5', '10'].map((value) => (
                  <option key={value} value={value}>
                    Top {value}
                  </option>
                ))}
              </Select>
            </div>
            <Button onClick={() => setSubmittedQuery(searchInput)} disabled={!searchInput.trim()}>
              Search
            </Button>
          </div>

          <div className="mt-5">
            {!submittedQuery ? (
              <EmptyState
                title="Run a search"
                description="Search results show the same grounded excerpts used to build Copilot answers."
                icon={<Search className="h-5 w-5" />}
              />
            ) : search.isPending ? (
              <SkeletonText lines={6} />
            ) : search.isError ? (
              <ErrorState message={describeError(search.error)} onRetry={() => void search.refetch()} />
            ) : (search.data?.length ?? 0) === 0 ? (
              <EmptyState title="No passages found" description="Try a broader term or a different asset filter." />
            ) : (
              <div className="space-y-2">
                {search.data?.map((result, index) => (
                  <div
                    key={`${result.chunk_id}-${index}`}
                    className="rounded-xl border border-line bg-surface/60 p-4"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Quote className="h-3.5 w-3.5 text-accent" />
                        <span className="text-xs font-medium text-ink">{result.document_title}</span>
                        <Badge tone="neutral">{result.source_ref}</Badge>
                      </div>
                      <span className="font-mono text-[10px] text-subtle">
                        score {result.score.toFixed(3)}
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed text-muted">{result.text}</p>
                    <p className="mt-2 text-[10px] text-subtle">
                      {result.page ? `Page ${result.page}` : 'Page n/a'}
                      {result.section ? ` · ${result.section}` : ''} · chunk {result.chunk_id}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </SectionCard>
      </div>

      <SectionCard
        title="Document library"
        description="Ingestion status from the local demo backend"
        action={<span className="text-[11px] text-subtle">{documents.data?.length ?? 0} total</span>}
      >
        {documents.isPending ? (
          <TableSkeleton rows={5} />
        ) : documents.isError ? (
          <ErrorState message={describeError(documents.error)} onRetry={() => void documents.refetch()} />
        ) : (documents.data?.length ?? 0) === 0 ? (
          <EmptyState
            title="No documents uploaded"
            description="Upload a sample manual to enable grounded search in this demo."
            icon={<BookOpen className="h-5 w-5" />}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead>
                <tr className="border-b border-line bg-surface/50 text-[11px] uppercase tracking-wider text-subtle">
                  <th className="px-5 py-3 font-medium">Document</th>
                  <th className="px-4 py-3 font-medium">Type</th>
                  <th className="px-4 py-3 font-medium">Applicability</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Chunks</th>
                  <th className="px-5 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {documents.data?.map((doc) => (
                  <tr key={doc.id} className="data-row">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2.5">
                        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent/10 text-accent">
                          <FileText className="h-4 w-4" />
                        </span>
                        <div className="min-w-0">
                          <p className="truncate font-medium text-ink">{doc.title}</p>
                          <p className="mt-0.5 truncate text-[11px] text-subtle" title={doc.source_name}>
                            {doc.source_name} · {formatDate(doc.upload_date)}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs uppercase text-muted">{doc.doc_type}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {doc.asset_applicability.length > 0 ? (
                          doc.asset_applicability.map((value) => (
                            <Badge key={value} tone="neutral">
                              {value}
                            </Badge>
                          ))
                        ) : (
                          <span className="text-xs text-subtle">General</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusChip status={doc.ingestion_status} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-muted">{doc.chunk_count}</td>
                    <td className="px-5 py-3 text-right">
                      <button
                        type="button"
                        aria-label={`Delete ${doc.title}`}
                        onClick={() => setPendingDelete(doc)}
                        className={cn(
                          'inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line-strong text-subtle transition-colors',
                          'hover:border-danger/40 hover:bg-danger/10 hover:text-danger',
                        )}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>

      <Dialog
        open={pendingDelete !== null}
        onClose={() => setPendingDelete(null)}
        title="Delete document"
        description="This removes the synthetic document and its indexed passages from the local demo store."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setPendingDelete(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={() => {
                if (!pendingDelete) return
                remove.mutate(pendingDelete.id, {
                  onSuccess: () => setPendingDelete(null),
                })
              }}
            >
              <Trash2 className="h-4 w-4" />
              {remove.isPending ? 'Deleting…' : 'Delete'}
            </Button>
          </>
        }
      >
        <p className="text-sm text-muted">
          <span className="font-medium text-ink">{pendingDelete?.title}</span> — {titleCase(pendingDelete?.doc_type ?? '')}
        </p>
        {remove.isError ? (
          <p className="mt-3 text-xs text-danger">{describeError(remove.error)}</p>
        ) : null}
      </Dialog>
    </div>
  )
}
