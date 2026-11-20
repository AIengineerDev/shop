#!/usr/bin/env node
// Claude Code → DevDigest trace hook (specs/18, "traced runs").
//
// Reports every DevDigest subagent a Claude Code chat runs — spec-creator,
// implementation-planner, plan-verifier, implementer, test-writer,
// architecture-reviewer, doc-writer, researcher — to the local DevDigest API,
// which records it as an SDD run you can follow in the studio (SDD Studio →
// "from Claude Code"). The chat itself is unchanged: questions, approvals and
// replies still happen here; DevDigest only watches.
//
// Wired from .claude/settings.json:
//   PreToolUse  Agent|Task  → agent_call   (prints the studio link)
//   SubagentStart           → agent_start  (async)
//   PostToolUse / PostToolUseFailure (any tool, inside a subagent) → tool  (async)
//   SubagentStop            → agent_stop   (prints the result + link)
//   SessionEnd              → session_end
//
// It never blocks or changes a tool call: no permission decision, always exit 0,
// short network timeout. DevDigest not running = a silent no-op.
//
// Env: DEVDIGEST_API (default http://localhost:3001) · DEVDIGEST_TRACE=0 disables.

import { pathToFileURL } from 'node:url'

const API = (process.env.DEVDIGEST_API ?? 'http://localhost:3001').replace(/\/$/, '')
const TIMEOUT_MS = Number(process.env.DEVDIGEST_TRACE_TIMEOUT_MS ?? 2000)

// Keep in step with TRACED_AGENTS in server/src/modules/sdd/trace-helpers.ts.
// Filtering here keeps the per-tool-call cost at "parse stdin, exit" for every
// agent DevDigest does not trace (and for the main session).
const AGENTS = new Set([
  'spec-creator',
  'implementation-planner',
  'plan-verifier',
  'implementer',
  'test-writer',
  'architecture-reviewer',
  'doc-writer',
  'researcher',
])

const done = () => process.exit(0)
const norm = (name) => {
  const s = String(name ?? '')
  const i = s.lastIndexOf(':')
  return (i >= 0 ? s.slice(i + 1) : s).trim()
}
const traced = (name) => AGENTS.has(norm(name))
const clip = (s, n) => {
  const t = String(s ?? '').replace(/\s+/g, ' ').trim()
  return t.length > n ? `${t.slice(0, n - 1)}…` : t
}

/** One short line per tool call for the studio's live log. */
export function summarize(tool, input) {
  const i = input ?? {}
  switch (tool) {
    case 'Bash':
      return clip(i.command, 200)
    case 'Read':
    case 'Write':
    case 'Edit':
    case 'MultiEdit':
    case 'NotebookEdit':
      return clip(i.file_path ?? i.notebook_path, 300)
    case 'Grep':
    case 'Glob':
      return clip([i.pattern, i.path].filter(Boolean).join(' in '), 300)
    case 'WebFetch':
      return clip(i.url, 300)
    case 'WebSearch':
      return clip(i.query, 200)
    case 'Skill':
      return clip(i.skill ?? i.name, 200)
    case 'Agent':
    case 'Task':
      return clip(`${i.subagent_type ?? ''} ${i.description ?? ''}`, 200)
    default: {
      const first = Object.values(i).find((v) => typeof v === 'string')
      return clip(first ?? '', 200)
    }
  }
}

/** Hook stdin → trace event, or null when this event is not ours. */
export function toTraceEvent(ev) {
  const base = { session_id: String(ev.session_id ?? ''), cwd: String(ev.cwd ?? process.cwd()) }
  if (!base.session_id) return null
  switch (ev.hook_event_name) {
    case 'PreToolUse': {
      if (ev.tool_name !== 'Agent' && ev.tool_name !== 'Task') return null
      const agent = ev.tool_input?.subagent_type
      if (!traced(agent)) return null
      return {
        kind: 'agent_call',
        ...base,
        tool_use_id: ev.tool_use_id ?? null,
        agent: String(agent),
        description: ev.tool_input?.description ? clip(ev.tool_input.description, 500) : null,
        prompt: String(ev.tool_input?.prompt ?? '').slice(0, 100_000),
      }
    }
    case 'SubagentStart':
      if (!traced(ev.agent_type) || !ev.agent_id) return null
      return { kind: 'agent_start', ...base, agent_id: String(ev.agent_id), agent: String(ev.agent_type) }
    case 'PostToolUse':
    case 'PostToolUseFailure': {
      // Only tool calls made INSIDE a traced subagent.
      if (!traced(ev.agent_type)) return null
      const path = ev.tool_input?.file_path ?? ev.tool_input?.notebook_path
      return {
        kind: 'tool',
        ...base,
        agent_id: ev.agent_id ? String(ev.agent_id) : null,
        agent: String(ev.agent_type),
        tool: String(ev.tool_name ?? 'tool'),
        summary: summarize(ev.tool_name, ev.tool_input),
        file_path: typeof path === 'string' ? path.slice(0, 4000) : null,
        is_error: ev.hook_event_name === 'PostToolUseFailure',
      }
    }
    case 'SubagentStop':
      if (!traced(ev.agent_type)) return null
      return {
        kind: 'agent_stop',
        ...base,
        agent_id: ev.agent_id ? String(ev.agent_id) : null,
        agent: String(ev.agent_type),
        result: ev.last_assistant_message ? String(ev.last_assistant_message).slice(0, 200_000) : null,
      }
    case 'SessionEnd':
      return { kind: 'session_end', ...base, reason: ev.reason ? String(ev.reason).slice(0, 200) : null }
    default:
      return null
  }
}

async function main() {
  if (process.env.DEVDIGEST_TRACE === '0') done()
  let raw = ''
  for await (const chunk of process.stdin) raw += chunk
  let ev
  try {
    ev = JSON.parse(raw)
  } catch {
    done()
  }
  const body = toTraceEvent(ev)
  if (!body) done()

  try {
    const res = await fetch(`${API}/sdd-trace`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-devdigest-hook': '1' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(body.kind === 'session_end' ? Math.min(TIMEOUT_MS, 1000) : TIMEOUT_MS),
    })
    if (!res.ok) done()
    const ack = await res.json()
    // Show the studio link in Claude Code — only for the start and end of an
    // agent, never per tool call.
    if (ack?.message && (body.kind === 'agent_call' || body.kind === 'agent_stop')) {
      process.stdout.write(JSON.stringify({ systemMessage: ack.message }))
    }
  } catch {
    // DevDigest down, slow, or answered garbage — tracing is best-effort.
  }
  done()
}

// Imported by the server test for its pure functions; executed by Claude Code.
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main()
