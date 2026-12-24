import { Link, Outlet } from 'react-router-dom'
import { LineChart } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/hooks/useAuth'
import { MainLayout } from './MainLayout'

/** The app shell for someone signed in, a plain public header for anyone else. */
export function PricingLayout() {
  const { isAuthenticated, isLoading } = useAuth()

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-primary" />
      </div>
    )
  }
  if (isAuthenticated) return <MainLayout />

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b">
        <div className="container mx-auto flex items-center justify-between px-4 py-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary">
              <LineChart className="h-5 w-5 text-primary-foreground" />
            </span>
            <span className="text-xl font-bold">IndexMaker</span>
          </Link>
          <div className="flex items-center gap-2">
            <Button asChild variant="ghost">
              <Link to="/login?redirect=%2Fpricing">Sign in</Link>
            </Button>
            <Button asChild>
              <Link to="/register">Start free</Link>
            </Button>
          </div>
        </div>
      </header>
      <main className="px-4 py-12 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
