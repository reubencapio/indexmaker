import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { adminApi } from '@/lib/api'
import { AdminIndicesPage } from '@/pages/admin/IndicesPage'

const getIndices = vi.spyOn(adminApi, 'getIndices')

describe('AdminIndicesPage', () => {
    beforeEach(() => {
        getIndices.mockReset().mockResolvedValue({
            total: 1,
            counts: { created: 4, failed: 1, building: 0, empty: 0 },
            items: [
                {
                    id: '1',
                    name: 'EU Quantum',
                    owner_email: 'ana@example.com',
                    owner_name: null,
                    method: 'ai',
                    generation_prompt: 'top 10 eu quantum companies',
                    outcome: 'failed',
                    error: 'No companies matched.',
                    companies: 0,
                    created_at: '2026-12-23T10:00:00Z',
                    updated_at: '2026-12-23T10:00:00Z',
                },
            ],
        })
        render(
            <QueryClientProvider client={new QueryClient()}>
                <AdminIndicesPage />
            </QueryClientProvider>
        )
    })

    it('shows who asked for what, and why it failed', async () => {
        expect(await screen.findByText('ana@example.com')).toBeInTheDocument()
        expect(screen.getByText(/top 10 eu quantum companies/)).toBeInTheDocument()
        expect(screen.getByText('No companies matched.')).toBeInTheDocument()
        expect(screen.getByRole('button', { name: 'All (5)' })).toBeInTheDocument()
    })

    it('filters by result', async () => {
        fireEvent.click(await screen.findByRole('button', { name: 'Failed (1)' }))
        await waitFor(() =>
            expect(getIndices).toHaveBeenLastCalledWith(expect.objectContaining({ outcome: 'failed', skip: 0 }))
        )
    })
})
