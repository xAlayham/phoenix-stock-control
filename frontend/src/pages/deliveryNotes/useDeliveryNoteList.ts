import { useInfiniteQuery } from '@tanstack/react-query'

import { type DeliveryNoteFilters, listDeliveryNotes } from '../../api/deliveryNotes'

/** Delivery notes, newest first, a page at a time. Shared with the customer page. */
export function useDeliveryNoteList(filters: DeliveryNoteFilters, enabled = true) {
  const notes = useInfiniteQuery({
    queryKey: ['delivery-notes', filters],
    queryFn: ({ pageParam }) => listDeliveryNotes({ ...filters, beforeId: pageParam }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (lastPage) => lastPage.next_before_id ?? undefined,
    enabled,
  })
  return { notes, rows: notes.data?.pages.flatMap((page) => page.items) ?? [] }
}
