import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Heart } from 'lucide-react'
import { toast } from 'sonner'
import { useLocation, useNavigate } from 'react-router-dom'
import type { MouseEvent } from 'react'
import { api } from './api'

type WishlistProduct = { id: string; slug: string; name: string; [key: string]: any }
const key = ['wishlist'] as const

export function WishlistButton({ product, user, className = '' }: { product: WishlistProduct; user: any; className?: string }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const query = useQuery({ queryKey: key, queryFn: () => api<WishlistProduct[]>('/wishlist'), enabled: !!user })
  const saved = !!query.data?.some(item => item.id === product.id)
  const mutation = useMutation({
    mutationFn: (remove: boolean) => api('/wishlist/' + product.id, { method: remove ? 'DELETE' : 'POST' }),
    onMutate: async remove => {
      await client.cancelQueries({ queryKey: key })
      const previous = client.getQueryData<WishlistProduct[]>(key)
      const item = previous?.find(x => x.id === product.id) || product
      client.setQueryData<WishlistProduct[]>(key, remove ? (previous || []).filter(x => x.id !== product.id) : [...(previous || []).filter(x => x.id !== product.id), item])
      return { previous }
    },
    onError: (error: any, _remove, context) => {
      if (context?.previous) client.setQueryData(key, context.previous)
      else client.removeQueries({ queryKey: key, exact: true })
      void client.invalidateQueries({ queryKey: key })
      toast.error(error.message || 'Could not update your wishlist.')
    },
    onSuccess: (_data, remove) => {
      toast.success(remove ? 'Removed from your wishlist' : 'Saved to your wishlist')
    },
    onSettled: () => void client.invalidateQueries({ queryKey: key }),
  })
  const toggle = (event: MouseEvent) => {
    event.preventDefault()
    event.stopPropagation()
    if (!user) {
      sessionStorage.setItem('giftstudio-pending-action', JSON.stringify({ type: 'wishlist', productId: product.id }))
      navigate('/login', { state: { returnTo: location.pathname + location.search } })
      toast('Sign in to save this gift. We’ll keep it ready for you.')
      return
    }
    if (!mutation.isPending) mutation.mutate(saved)
  }
  return <button type="button" className={`wishlist-toggle ${saved ? 'is-saved' : ''} ${mutation.isPending ? 'is-saving' : ''} ${className}`.trim()} aria-label={saved ? `Remove ${product.name} from wishlist` : `Add ${product.name} to wishlist`} aria-pressed={saved} disabled={mutation.isPending} onClick={toggle}>
    <Heart size={19} fill={saved ? '#EF4444' : 'none'} color={saved ? '#EF4444' : 'currentColor'} className={mutation.isPending ? 'heart-saving' : ''}/>
  </button>
}

export function useWishlistCount(user: any) {
  const q = useQuery({ queryKey: key, queryFn: () => api<WishlistProduct[]>('/wishlist'), enabled: !!user })
  return q.data?.length || 0
}

export async function resumePendingWishlistAction() {
  const raw = sessionStorage.getItem('giftstudio-pending-action')
  if (!raw) return
  sessionStorage.removeItem('giftstudio-pending-action')
  try {
    const pending = JSON.parse(raw)
    if (pending?.type === 'wishlist' && /^[0-9a-f-]{36}$/i.test(pending.productId)) {
      await api('/wishlist/' + pending.productId, { method: 'POST' })
      toast.success('Saved to your wishlist')
    }
  } catch (error: any) {
    toast.error(error.message || 'Sign in succeeded. Tap the heart to save this gift.')
  }
}
