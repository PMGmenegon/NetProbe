import type { ProbeMetrics, ProbeResult } from '../types'

export function calculateMetrics(probes: ProbeResult[]): ProbeMetrics {
  const rtts = probes
    .filter((probe) => probe.status === 'received' && probe.rttMs !== null)
    .map((probe) => probe.rttMs as number)

  const sent = probes.length
  const received = rtts.length
  const timeouts = sent - received

  let jitter: number | null = null
  if (rtts.length >= 2) {
    let totalVariation = 0
    for (let index = 1; index < rtts.length; index += 1) {
      totalVariation += Math.abs(rtts[index] - rtts[index - 1])
    }
    jitter = totalVariation / (rtts.length - 1)
  }

  return {
    sent,
    received,
    timeouts,
    timeoutRate: sent ? (timeouts / sent) * 100 : 0,
    minRtt: received ? Math.min(...rtts) : null,
    maxRtt: received ? Math.max(...rtts) : null,
    averageRtt: received ? rtts.reduce((sum, rtt) => sum + rtt, 0) / received : null,
    jitter,
  }
}

export function formatMilliseconds(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(1)} ms`
}
