import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  Bot,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  ExternalLink,
  FileSearch,
  GitBranch,
  ListChecks,
  Send,
  Sparkles,
  Stethoscope,
  UserRound,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { DemoBanner } from '../components/common/DemoBanner'
import { SectionCard } from '../components/common/SectionCard'
import { Button } from '../components/ui/button'
import { Textarea } from '../components/ui/input'
import { Select } from '../components/ui/select'
import { Badge } from '../components/ui/badge'
import { EmptyState } from '../components/ui/empty-state'
import { ErrorState } from '../components/ui/error-state'
import { useAssets, useAssetComponents } from '../hooks/useAssets'
import { useCopilotChat } from '../hooks/useCopilot'
import { useAppStore } from '../store/useAppStore'
import { describeError } from '../lib/api'
import { cn, formatDuration, truncate } from '../lib/utils'
import type { CopilotResponse, SearchResult } from '../types/api'

const EXAMPLE_QUESTIONS = [
  'What maintenance does the pump impeller require?',
  'Why is bearing vibration increasing on this asset?',
  'Which manual sections cover the mechanical seal?',
  'Summarize the maintenance context for this asset.',
]

type ChatMessage =
  | { id: string; role: 'user'; text: string }
  | { id: string; role: 'assistant'; response: CopilotResponse }

function BreakdownBlock({
  title,
  items,
  icon,
  tone,
}: {
  title: string
  items: string[]
  icon: ReactNode
  tone: string
}) {
  return (
    <div className="rounded-lg border border-line bg-surface/60 p-3">
      <p className={cn('flex items-center gap-1.5 text-[11px] font-semibold', tone)}>
        {icon}
        {title}
        <span className="ml-auto font-mono text-subtle">{items.length}</span>
      </p>
      {items.length > 0 ? (
        <ul className="mt-2 space-y-1.5">
          {items.map((item, index) => (
            <li key={index} className="flex gap-2 text-[11px] leading-relaxed text-muted">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-current opacity-60" />
              {item}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-[11px] text-subtle">None reported.</p>
      )}
    </div>
  )
}

function WorkflowTrace({ response }: { response: CopilotResponse }) {
  const [open, setOpen] = useState(false)
  const steps = response.steps ?? []

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-line bg-surface/40">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left transition-colors hover:bg-line/30"
        aria-expanded={open}
      >
        <span className="flex items-center gap-2 text-xs font-semibold text-ink">
          <GitBranch className="h-3.5 w-3.5 text-accent" />
          Agent workflow trace
          <Badge tone="neutral">{steps.length} steps</Badge>
        </span>
        <span className="flex items-center gap-1 text-[11px] text-subtle">
          {open ? 'Hide' : 'Show'}
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </span>
      </button>
      {open ? (
        <div className="space-y-2 border-t border-line px-4 py-4">
          {steps.length === 0 ? (
            <p className="text-xs text-subtle">No workflow steps were returned for this run.</p>
          ) : (
            <ol className="relative space-y-3 pl-1">
              <span className="absolute bottom-3 left-[13px] top-3 w-px bg-line" aria-hidden="true" />
              {steps.map((step, index) => (
                <li key={step.id || index} className="relative flex gap-3">
                  <span
                    className={cn(
                      'z-10 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[10px] font-semibold',
                      step.status.toLowerCase().includes('ok') ||
                      step.status.toLowerCase().includes('complete') ||
                      step.status.toLowerCase().includes('success')
                        ? 'border-ok/40 bg-ok/10 text-ok'
                        : 'border-line-strong bg-surface text-subtle',
                    )}
                  >
                    {index + 1}
                  </span>
                  <div className="min-w-0 flex-1 rounded-lg border border-line bg-canvas/40 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-ink">{step.agent_name}</p>
                      <span className="font-mono text-[10px] text-subtle">
                        {formatDuration(step.duration_ms, step.duration_is_simulated)}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-subtle">Status: {step.status}</p>
                    <p className="mt-2 text-[11px] leading-relaxed text-muted">
                      <span className="text-subtle">In: </span>
                      {step.input_summary || '—'}
                    </p>
                    <p className="mt-1 text-[11px] leading-relaxed text-muted">
                      <span className="text-subtle">Out: </span>
                      {step.output_summary || '—'}
                    </p>
                    {step.sources.length > 0 ? (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {step.sources.map((source, sourceIndex) => (
                          <Badge key={`${source}-${sourceIndex}`} tone="neutral">
                            {truncate(source, 40)}
                          </Badge>
                        ))}
                      </div>
                    ) : null}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </div>
      ) : null}
    </div>
  )
}

function AssistantMessage({
  response,
  onSourceSelect,
}: {
  response: CopilotResponse
  onSourceSelect: (source: SearchResult) => void
}) {
  const breakdown = response.answer_type_breakdown
  const hasBreakdown =
    (breakdown?.sourced_facts.length ?? 0) > 0 ||
    (breakdown?.diagnostic_hypotheses.length ?? 0) > 0 ||
    (breakdown?.suggested_actions.length ?? 0) > 0

  return (
    <div className="flex gap-3">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
        <Bot className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-ink">Copilot</span>
          <Badge tone={response.mode === 'local-demo' ? 'cyan' : 'neutral'} dot>
            {response.mode === 'local-demo' ? 'Local demo mode' : 'Azure mode'}
          </Badge>
          <span className="font-mono text-[10px] text-subtle">{response.run_id}</span>
        </div>

        <div className="rounded-xl border border-line bg-surface/60 p-4">
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{response.answer}</p>
        </div>

        {response.context.asset || response.context.component ? (
          <p className="text-[11px] text-subtle">
            Context: {response.context.asset?.name ?? 'No asset'}
            {response.context.component ? ` · ${response.context.component.name}` : ''}
          </p>
        ) : null}

        {response.citations.length > 0 ? (
          <div>
            <p className="eyebrow mb-2 flex items-center gap-1.5">
              <FileSearch className="h-3 w-3" />
              Citations ({response.citations.length})
            </p>
            <div className="space-y-1.5">
              {response.citations.map((citation, index) => {
                const source = response.context.sources.find(
                  (item) => item.chunk_id === citation.chunk_id,
                )
                return (
                  <button
                    key={`${citation.chunk_id}-${index}`}
                    type="button"
                    disabled={!source}
                    onClick={() => source && onSourceSelect(source)}
                    className={cn(
                      'flex w-full items-start gap-2 rounded-lg border border-line bg-canvas/40 px-3 py-2.5 text-left transition-colors',
                      source ? 'hover:border-accent/40 hover:bg-accent/[0.05]' : 'opacity-70',
                    )}
                  >
                    <span className="mt-0.5 font-mono text-[10px] text-accent">[{index + 1}]</span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-xs font-medium text-ink">
                        {citation.document_title}
                        {citation.page ? ` · p.${citation.page}` : ''}
                        {citation.section ? ` · ${citation.section}` : ''}
                      </span>
                      <span className="mt-0.5 block text-[11px] italic leading-relaxed text-muted">
                        “{truncate(citation.quote, 180)}”
                      </span>
                    </span>
                    {source ? <ExternalLink className="mt-0.5 h-3 w-3 shrink-0 text-subtle" /> : null}
                  </button>
                )
              })}
            </div>
          </div>
        ) : (
          <p className="text-[11px] text-subtle">No citations were returned for this answer.</p>
        )}

        {hasBreakdown ? (
          <div>
            <p className="eyebrow mb-2">Answer-type breakdown</p>
            <div className="grid gap-2 sm:grid-cols-3">
              <BreakdownBlock
                title="Sourced facts"
                items={breakdown.sourced_facts}
                icon={<FileSearch className="h-3 w-3" />}
                tone="text-cyan-brand"
              />
              <BreakdownBlock
                title="Diagnostic hypotheses"
                items={breakdown.diagnostic_hypotheses}
                icon={<Stethoscope className="h-3 w-3" />}
                tone="text-warn"
              />
              <BreakdownBlock
                title="Suggested actions"
                items={breakdown.suggested_actions}
                icon={<ListChecks className="h-3 w-3" />}
                tone="text-accent"
              />
            </div>
          </div>
        ) : null}

        <WorkflowTrace response={response} />
      </div>
    </div>
  )
}

export function Copilot() {
  const assets = useAssets()
  const chat = useCopilotChat()
  const storeAssetId = useAppStore((state) => state.selectedAssetId)
  const storeComponentId = useAppStore((state) => state.selectedComponentId)
  const setSelectedAssetId = useAppStore((state) => state.setSelectedAssetId)

  const [assetId, setAssetId] = useState<string>(storeAssetId ?? '')
  const [componentId, setComponentId] = useState<string>(storeComponentId ?? '')
  const [includeWorkflow, setIncludeWorkflow] = useState(true)
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [selectedSource, setSelectedSource] = useState<SearchResult | null>(null)

  const components = useAssetComponents(assetId || undefined)

  useEffect(() => {
    if (storeAssetId) setAssetId(storeAssetId)
  }, [storeAssetId])

  useEffect(() => {
    if (storeComponentId) setComponentId(storeComponentId)
  }, [storeComponentId])

  const previousAssetId = useRef(assetId)
  useEffect(() => {
    // Clear a stale component only when the user actually switches assets.
    if (previousAssetId.current !== assetId) {
      previousAssetId.current = assetId
      setComponentId('')
    }
  }, [assetId])

  const filteredComponents = useMemo(
    () => (components.data ?? []).filter((component) => !assetId || component.asset_id === assetId),
    [components.data, assetId],
  )

  const sendMessage = (text: string) => {
    const message = text.trim()
    if (!message || chat.isPending) return

    chat.mutate(
      {
        message,
        asset_id: assetId || null,
        component_id: componentId || null,
        include_workflow: includeWorkflow,
      },
      {
        onSuccess: (response) => {
          setMessages((previous) => [
            ...previous,
            { id: `u-${window.crypto.randomUUID()}`, role: 'user', text: message },
            { id: response.run_id || `a-${window.crypto.randomUUID()}`, role: 'assistant', response },
          ])
          setInput('')
        },
      },
    )
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <PageHeader
        eyebrow="Intelligence · Grounded Q&A"
        title="Manufacturing Copilot"
        description="Ask questions grounded in uploaded manuals and the selected asset/component context. Answers include backend-supplied citations only."
        actions={
          <Badge tone="cyan" dot>
            Local demo mode
          </Badge>
        }
      />

      <DemoBanner compact message="Local demo mode — retrieval and agent steps are simulated. Never invent or edit citations client-side; every source below is returned by the backend." />

      <div className="grid gap-4 xl:grid-cols-[300px_1fr]">
        <div className="space-y-4">
          <SectionCard title="Context" description="Applied to the next question">
            <div className="space-y-4">
              <div>
                <label htmlFor="copilot-asset" className="eyebrow mb-1.5 block">
                  Asset
                </label>
                <Select
                  id="copilot-asset"
                  value={assetId}
                  onChange={(event) => {
                    setAssetId(event.target.value)
                    setSelectedAssetId(event.target.value || null)
                  }}
                >
                  <option value="">No asset context</option>
                  {(assets.data ?? []).map((asset) => (
                    <option key={asset.id} value={asset.id}>
                      {asset.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label htmlFor="copilot-component" className="eyebrow mb-1.5 block">
                  Component
                </label>
                <Select
                  id="copilot-component"
                  value={componentId}
                  onChange={(event) => setComponentId(event.target.value)}
                  disabled={!assetId || components.isPending}
                >
                  <option value="">No component context</option>
                  {filteredComponents.map((component) => (
                    <option key={component.id} value={component.id}>
                      {component.name}
                    </option>
                  ))}
                </Select>
              </div>
              <label className="flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-line bg-surface/60 px-3 py-2.5">
                <span className="text-xs text-ink">Include agent workflow</span>
                <input
                  type="checkbox"
                  checked={includeWorkflow}
                  onChange={(event) => setIncludeWorkflow(event.target.checked)}
                  className="h-4 w-4 accent-teal-400"
                />
              </label>
              {chat.isError ? (
                <ErrorState title="Request failed" message={describeError(chat.error)} />
              ) : null}
            </div>
          </SectionCard>

          <SectionCard title="Example questions" description="Click to pre-fill the prompt">
            <div className="space-y-2">
              {EXAMPLE_QUESTIONS.map((question) => (
                <button
                  key={question}
                  type="button"
                  onClick={() => setInput(question)}
                  className="flex w-full items-start gap-2 rounded-lg border border-line bg-surface/60 px-3 py-2.5 text-left text-xs leading-relaxed text-muted transition-colors hover:border-accent/40 hover:text-ink"
                >
                  <CircleHelp className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                  {question}
                </button>
              ))}
            </div>
          </SectionCard>

          {selectedSource ? (
            <SectionCard
              title="Source preview"
              description={selectedSource.document_title}
              action={
                <button
                  type="button"
                  aria-label="Close source preview"
                  onClick={() => setSelectedSource(null)}
                  className="text-xs text-subtle hover:text-ink"
                >
                  Close
                </button>
              }
            >
              <div className="space-y-2">
                <div className="flex flex-wrap gap-1">
                  <Badge tone="accent">{selectedSource.source_ref}</Badge>
                  {selectedSource.page ? <Badge tone="neutral">Page {selectedSource.page}</Badge> : null}
                  {selectedSource.section ? <Badge tone="neutral">{selectedSource.section}</Badge> : null}
                </div>
                <p className="text-xs leading-relaxed text-muted">{selectedSource.text}</p>
                <p className="font-mono text-[10px] text-subtle">
                  chunk {selectedSource.chunk_id} · score {selectedSource.score.toFixed(3)}
                </p>
              </div>
            </SectionCard>
          ) : null}
        </div>

        <SectionCard
          title="Conversation"
          description="Answers, citations and trace from the local demo engine"
          bodyClassName="flex min-h-[560px] flex-col pt-3"
          action={
            messages.length > 0 ? (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setMessages([])
                  setSelectedSource(null)
                }}
              >
                Clear chat
              </Button>
            ) : null
          }
        >
          <div className="flex-1 space-y-6 overflow-y-auto pr-1">
            {messages.length === 0 ? (
              <EmptyState
                title="Start with a grounded question"
                description="Pick an example question or type your own. The Copilot will ground its answer in indexed demo manuals."
                icon={<Sparkles className="h-5 w-5" />}
              />
            ) : (
              messages.map((message) =>
                message.role === 'user' ? (
                  <div key={message.id} className="flex justify-end gap-3">
                    <div className="max-w-[85%] rounded-xl rounded-br-sm border border-accent/25 bg-accent/10 px-4 py-3">
                      <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
                        {message.text}
                      </p>
                    </div>
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-surface text-muted">
                      <UserRound className="h-4 w-4" />
                    </span>
                  </div>
                ) : (
                  <AssistantMessage
                    key={message.id}
                    response={message.response}
                    onSourceSelect={setSelectedSource}
                  />
                ),
              )
            )}
            {chat.isPending ? (
              <div className="flex gap-3">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
                  <Bot className="h-4 w-4" />
                </span>
                <div className="flex items-center gap-2 rounded-xl border border-line bg-surface/60 px-4 py-3 text-sm text-muted">
                  <span className="h-2 w-2 animate-pulse-soft rounded-full bg-accent" />
                  Running retrieval and specialist agents…
                </div>
              </div>
            ) : null}
          </div>

          <div className="sticky bottom-0 mt-4 border-t border-line pt-4">
            {(() => {
              const last = messages[messages.length - 1]
              if (!last || last.role !== 'assistant') return null
              if (last.response.suggested_followups.length === 0) return null
              return (
                <div className="mb-3 flex flex-wrap gap-2">
                  {last.response.suggested_followups.map((followup, index) => (
                    <button
                      key={`${followup}-${index}`}
                      type="button"
                      onClick={() => sendMessage(followup)}
                      className="rounded-full border border-line-strong bg-surface px-3 py-1.5 text-[11px] text-muted transition-colors hover:border-accent/40 hover:text-accent-soft"
                    >
                      {followup}
                    </button>
                  ))}
                </div>
              )
            })()}
            <div className="flex items-end gap-2">
              <Textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    sendMessage(input)
                  }
                }}
                placeholder="Ask about this asset, a component or a manual…"
                className="min-h-[64px] max-h-40"
                aria-label="Question"
              />
              <Button
                size="icon"
                className="h-[64px] w-12 shrink-0"
                onClick={() => sendMessage(input)}
                disabled={!input.trim() || chat.isPending}
                aria-label="Send question"
              >
                <Send className="h-4 w-4" />
              </Button>
            </div>
            <p className="mt-2 text-[10px] text-subtle">
              Press Enter to send · Shift+Enter for a new line · decision support only
            </p>
          </div>
        </SectionCard>
      </div>
    </div>
  )
}
