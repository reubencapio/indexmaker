import { useEffect, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { format } from 'date-fns'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from '@/components/ui/table'
import { adminApi, type AdminIndexOutcome } from '@/lib/api'
import { cn } from '@/lib/utils'

const PAGE_SIZE = 50

const OUTCOMES: Record<AdminIndexOutcome, { label: string; badge: string }> = {
    created: { label: 'Created', badge: 'text-green-700 border-green-200 bg-green-50' },
    failed: { label: 'Failed', badge: 'text-red-700 border-red-200 bg-red-50' },
    building: { label: 'Building', badge: 'text-blue-700 border-blue-200 bg-blue-50' },
    empty: { label: 'No companies', badge: 'text-gray-700 border-gray-200 bg-gray-50' },
}

export function AdminIndicesPage() {
    const [outcome, setOutcome] = useState<AdminIndexOutcome>()
    const [searchText, setSearchText] = useState('')
    const [search, setSearch] = useState('')
    const [page, setPage] = useState(0)

    useEffect(() => {
        const timer = setTimeout(() => {
            setSearch(searchText.trim())
            setPage(0)
        }, 300)
        return () => clearTimeout(timer)
    }, [searchText])

    const { data, isLoading, isError, refetch } = useQuery({
        queryKey: ['admin-indices', outcome, search, page],
        queryFn: () =>
            adminApi.getIndices({
                outcome,
                search: search || undefined,
                skip: page * PAGE_SIZE,
                limit: PAGE_SIZE,
            }),
        placeholderData: keepPreviousData,
        refetchInterval: 30_000,
    })

    const filters: { value?: AdminIndexOutcome; label: string; count?: number }[] = [
        {
            label: 'All',
            count: data && Object.values(data.counts).reduce((sum, n) => sum + n, 0),
        },
        ...(Object.keys(OUTCOMES) as AdminIndexOutcome[]).map((value) => ({
            value,
            label: OUTCOMES[value].label,
            count: data?.counts[value],
        })),
    ]

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-3xl font-bold tracking-tight">Indices</h1>
                <p className="text-muted-foreground">
                    What users are building, and whether the latest build worked. Deleted indices are not
                    included.
                </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
                {filters.map((filter) => (
                    <Button
                        key={filter.label}
                        size="sm"
                        variant={outcome === filter.value ? 'default' : 'outline'}
                        aria-pressed={outcome === filter.value}
                        onClick={() => {
                            setOutcome(filter.value)
                            setPage(0)
                        }}
                    >
                        {filter.label}
                        {filter.count !== undefined && ` (${filter.count})`}
                    </Button>
                ))}
                <Input
                    type="search"
                    aria-label="Search indices"
                    placeholder="Search name, email or request"
                    className="w-full sm:ml-auto sm:w-72"
                    value={searchText}
                    onChange={(e) => setSearchText(e.target.value)}
                />
            </div>

            {isError ? (
                <div className="space-y-2">
                    <p className="text-red-600">The indices could not be loaded.</p>
                    <Button variant="outline" onClick={() => refetch()}>
                        Try again
                    </Button>
                </div>
            ) : isLoading || !data ? (
                <p>Loading indices...</p>
            ) : (
                <>
                    <div className="overflow-x-auto rounded-md border bg-white dark:bg-gray-800">
                        <Table>
                            <TableHeader>
                                <TableRow>
                                    <TableHead>Index</TableHead>
                                    <TableHead>User</TableHead>
                                    <TableHead>Result</TableHead>
                                    <TableHead className="text-right">Companies</TableHead>
                                    <TableHead>Created</TableHead>
                                </TableRow>
                            </TableHeader>
                            <TableBody>
                                {data.items.length === 0 && (
                                    <TableRow>
                                        <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                                            No indices match.
                                        </TableCell>
                                    </TableRow>
                                )}
                                {data.items.map((index) => (
                                    <TableRow key={index.id}>
                                        <TableCell className="min-w-56 max-w-sm align-top">
                                            <p className="font-medium">{index.name}</p>
                                            <p className="break-words text-xs text-muted-foreground">
                                                {index.method === 'ai'
                                                    ? `AI request: “${index.generation_prompt}”`
                                                    : 'Own rules or template'}
                                            </p>
                                        </TableCell>
                                        <TableCell className="align-top">
                                            <p>{index.owner_name || 'No name'}</p>
                                            <p className="text-xs text-muted-foreground">{index.owner_email}</p>
                                        </TableCell>
                                        <TableCell className="min-w-48 max-w-sm align-top">
                                            <Badge
                                                variant="outline"
                                                className={cn('whitespace-nowrap', OUTCOMES[index.outcome].badge)}
                                            >
                                                {OUTCOMES[index.outcome].label}
                                            </Badge>
                                            {index.error && (
                                                <p className="mt-1 break-words text-xs text-red-700 dark:text-red-400">
                                                    {index.error}
                                                </p>
                                            )}
                                            {index.outcome === 'failed' && index.companies > 0 && (
                                                <p className="mt-1 text-xs text-muted-foreground">
                                                    An earlier build worked.
                                                </p>
                                            )}
                                        </TableCell>
                                        <TableCell className="text-right align-top">{index.companies}</TableCell>
                                        <TableCell className="whitespace-nowrap align-top">
                                            {format(new Date(index.created_at), 'MMM d, yyyy HH:mm')}
                                        </TableCell>
                                    </TableRow>
                                ))}
                            </TableBody>
                        </Table>
                    </div>

                    {data.total > PAGE_SIZE && (
                        <div className="flex items-center justify-end gap-2 text-sm">
                            <span className="text-muted-foreground">
                                {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, data.total)} of {data.total}
                            </span>
                            <Button
                                size="sm"
                                variant="outline"
                                disabled={page === 0}
                                onClick={() => setPage(page - 1)}
                            >
                                Previous
                            </Button>
                            <Button
                                size="sm"
                                variant="outline"
                                disabled={(page + 1) * PAGE_SIZE >= data.total}
                                onClick={() => setPage(page + 1)}
                            >
                                Next
                            </Button>
                        </div>
                    )}
                </>
            )}
        </div>
    )
}
