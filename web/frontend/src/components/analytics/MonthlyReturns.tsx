import type { IndexAnalytics } from '@/lib/api'
import { formatPercent } from '@/lib/utils'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** Diverging cell colour: blue for gains, red for losses, neutral at zero. */
function heatColor(value: number): string {
  const strength = Math.min(Math.abs(value) / 0.1, 1)
  if (strength < 0.02) return '#f0efec'
  const alpha = 0.15 + strength * 0.6
  return value > 0 ? `rgba(42, 120, 214, ${alpha})` : `rgba(208, 59, 59, ${alpha})`
}

export function MonthlyReturns({ data }: { data: IndexAnalytics['monthly_returns'] }) {
  const years = [...new Set(data.map((m) => m.year))].sort((a, b) => b - a)
  const lookup = new Map(data.map((m) => [`${m.year}-${m.month}`, m.return]))

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr>
            <th className="py-2 pr-3 text-left font-medium text-muted-foreground">Year</th>
            {MONTHS.map((m) => (
              <th key={m} className="px-1 py-2 text-center font-medium text-muted-foreground">{m}</th>
            ))}
            <th className="px-1 py-2 text-center font-medium text-muted-foreground">Total</th>
          </tr>
        </thead>
        <tbody>
          {years.map((year) => {
            const months = MONTHS.map((_, i) => lookup.get(`${year}-${i + 1}`))
            const present = months.filter((v): v is number => v !== undefined)
            // Compounded, not summed: monthly returns chain multiplicatively.
            const total = present.reduce((acc, r) => acc * (1 + r), 1) - 1
            return (
              <tr key={year}>
                <td className="py-1 pr-3 font-medium">{year}</td>
                {months.map((value, i) => (
                  <td key={i} className="p-0.5 text-center">
                    {value === undefined ? (
                      <span className="text-muted-foreground">·</span>
                    ) : (
                      <div
                        className="rounded px-1 py-1.5 text-xs tabular-nums text-foreground"
                        style={{ backgroundColor: heatColor(value) }}
                        title={`${MONTHS[i]} ${year}: ${value > 0 ? '+' : ''}${formatPercent(value)}`}
                      >
                        {(value * 100).toFixed(1)}
                      </div>
                    )}
                  </td>
                ))}
                <td className="p-0.5 text-center">
                  <div className="rounded border px-1 py-1.5 text-xs font-semibold tabular-nums">
                    {present.length ? (total * 100).toFixed(1) : '–'}
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-muted-foreground">
        Returns in percent. Blue is a gain, red a loss; a partial first or last month covers only the days in range.
      </p>
    </div>
  )
}
