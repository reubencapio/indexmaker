import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { parseTickers } from '@/lib/basket'
import { useAuth } from '@/hooks/useAuth'
import { Button } from '@/components/ui/button'
import { LineChart } from 'lucide-react'

export function RegisterPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const { register, isLoading, error, clearError } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const wantsPro = searchParams.get('plan') === 'pro'
  const basket = parseTickers(new URLSearchParams(searchParams.get('redirect')?.split('?')[1]).get('tickers') ?? '')
  const interval = searchParams.get('interval') === 'month' ? 'month' : 'year'

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await register(email, password, fullName)
      // Someone who signed up from the Pro card goes straight on to choose it.
      const redirect = searchParams.get('redirect')
      // Only in-app paths: a redirect parameter must never send someone off-site.
      const next = redirect && redirect.startsWith('/') && !redirect.startsWith('//') ? redirect : null
      navigate(next ?? (wantsPro ? `/pricing?interval=${interval}` : '/indices/new'))
    } catch (err) {
      // Error is handled in the store
    }
  }

  return (
    <div className="space-y-6">
      <div className="lg:hidden flex items-center justify-center gap-2 mb-8">
        <div className="h-10 w-10 rounded-lg bg-primary flex items-center justify-center">
          <LineChart className="h-6 w-6 text-primary-foreground" />
        </div>
        <span className="font-bold text-2xl">IndexMaker</span>
      </div>

      <div className="text-center lg:text-left">
        <h1 className="text-2xl font-bold">Create your account</h1>
        <p className="text-muted-foreground">
          {basket.length
            ? `Your index of ${basket.slice(0, 3).join(', ')}${basket.length > 3 ? ` and ${basket.length - 3} more` : ''} is ready to save. Free, no card needed.`
            : wantsPro
              ? "Next, you'll choose your plan and pay."
              : 'Free, with no card needed.'}
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="bg-destructive/10 text-destructive text-sm p-3 rounded-lg">
            {error}
            <button onClick={clearError} className="ml-2 underline">
              Dismiss
            </button>
          </div>
        )}

        <div className="space-y-2">
          <label htmlFor="fullName" className="text-sm font-medium">
            Full name <span className="font-normal text-muted-foreground">(optional)</span>
          </label>
          <input
            id="fullName"
            autoComplete="name"
            type="text"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary"
            placeholder="John Doe"
          />
        </div>

        <div className="space-y-2">
          <label htmlFor="email" className="text-sm font-medium">
            Email
          </label>
          <input
            id="email"
            autoComplete="email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary"
            placeholder="you@example.com"
            required
          />
        </div>

        <div className="space-y-2">
          <label htmlFor="password" className="text-sm font-medium">
            Password
          </label>
          <input
            id="password"
            autoComplete="new-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary"
            placeholder="••••••••"
            minLength={8}
            required
          />
          <p className="text-xs text-muted-foreground">Minimum 8 characters</p>
        </div>

        <Button type="submit" className="w-full" disabled={isLoading}>
          {isLoading ? 'Creating account...' : 'Create Account'}
        </Button>
        <p className="text-center text-xs text-muted-foreground">
          By creating an account you agree to the{' '}
          <Link to="/terms" className="underline hover:text-foreground">Terms</Link> and{' '}
          <Link to="/privacy" className="underline hover:text-foreground">Privacy Policy</Link>.
        </p>
      </form>

      <p className="text-center text-sm text-muted-foreground">
        Already have an account?{' '}
        <Link to={`/login${searchParams.get('redirect') ? `?redirect=${encodeURIComponent(searchParams.get('redirect')!)}` : ''}`} className="text-primary hover:underline font-medium">
          Sign in
        </Link>
      </p>
    </div>
  )
}
