import type { ExperimentConfig, ExperimentResult } from '../types'

export const API_BASE_URL =
  (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''

interface ValidationIssue {
  msg?: unknown
}

async function readErrorMessage(response: Response): Promise<string> {
  const fallback = `A API respondeu com status ${response.status}`
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail)) {
      const messages = (body.detail as ValidationIssue[])
        .map((issue) => (typeof issue.msg === 'string' ? issue.msg.replace(/^Value error, /, '') : ''))
        .filter(Boolean)
      if (messages.length) return messages.join('; ')
    }
  } catch {
    // corpo ausente ou não-JSON
  }
  return fallback
}

export async function runExperiment(
  config: ExperimentConfig,
  signal?: AbortSignal,
): Promise<ExperimentResult> {
  if (!API_BASE_URL) throw new Error('VITE_API_URL não está configurada')

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/experiments`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(config),
      signal,
    })
  } catch (reason) {
    if (signal?.aborted) throw reason
    throw new Error(`Não foi possível conectar à API em ${API_BASE_URL}. Verifique se ela está em execução.`)
  }

  if (!response.ok) throw new Error(await readErrorMessage(response))
  return (await response.json()) as ExperimentResult
}
