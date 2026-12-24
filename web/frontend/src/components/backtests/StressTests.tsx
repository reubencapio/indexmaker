import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Loader2, Lock } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { backtestsApi, getErrorMessage } from '@/lib/api'
import { useSubscription } from '@/hooks/useBilling'
import { formatPercent } from '@/lib/utils'

const EVENTS = ['2008 financial crisis', 'late 2018 sell-off', 'Covid crash', '2022 rate rises']

const pct = (value: number | null) => (value === null ? '–' : `${value > 0 ? '+' : ''}${formatPercent(value)}`)

/** How the index came through past market falls. Pro only; others see what it covers. */
export function StressTests({ backtestId }: { backtestId: string }) {
  const { data: subscription } = useSubscription()
  const included = subscription?.plan.features.includes('stress_test')
  const { data, isLoading, error } = useQuery({
    queryKey: ['backtest', backtestId, 'stress'],
    queryFn: () => backtestsApi.stress(backtestId),
    enabled: !!included,
    staleTime: Infinity,
  })

  if (!subscription) return null

  return (
    <section className="rounded-xl border bg-card p-6">
      <h2 className="text-lg font-semibold">Stress tests</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        How today's constituents came through past market falls, from peak to trough.
      </p>

      {!included && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-lg bg-muted/50 p-4">
          <div className="flex items-start gap-3">
            <Lock className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
            <p className="text-sm">
              See this index in the {EVENTS.slice(0, -1).join(', ')} and {EVENTS[EVENTS.length - 1]}, against its
              benchmark.
            </p>
          </div>
          <Button asChild className="bg-blue-600 hover:bg-blue-700">
            <Link to="/pricing">Unlock with Pro</Link>
          </Button>
        </div>
      )}

      {included && isLoading && (
        <p className="mt-4 flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading prices back to 2007…
        </p>
      )}
      {included && error && (
        <p className="mt-4 text-sm text-destructive">{getErrorMessage(error, 'Could not run the stress tests.')}</p>
      )}

      {data && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-muted-foreground">
              <tr className="border-b">
                <th className="py-2 pr-4 font-medium">Event</th>
                <th className="py-2 pr-4 text-right font-medium">Index</th>
                <th className="py-2 pr-4 text-right font-medium">Benchmark</th>
                <th className="py-2 pr-4 text-right font-medium">Largest fall</th>
                <th className="py-2 text-right font-medium">Companies with prices</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.map((s) => (
                <tr key={s.id}>
                  <td className="py-3 pr-4">
                    <p className="font-medium">{s.name}</p>
                    <p className="text-xs text-muted-foreground">{s.description}</p>
                  </td>
                  <td className="py-3 pr-4 text-right font-medium tabular-nums">{pct(s.index_return)}</td>
                  <td className="py-3 pr-4 text-right tabular-nums">{pct(s.benchmark_return)}</td>
                  <td className="py-3 pr-4 text-right tabular-nums">{pct(s.max_drawdown)}</td>
                  <td className="py-3 text-right tabular-nums">
                    {s.covered} of {s.constituents}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted-foreground">
            Companies not yet listed at the time are left out. If more than half were not, no result is shown.
          </p>
        </div>
      )}
    </section>
  )
}
