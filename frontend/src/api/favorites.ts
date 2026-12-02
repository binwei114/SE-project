import { protectedRequest } from '../auth/protectedRequest'
import type { FavoriteState, MentorListResult } from './types'

export function fetchFavorites(page = 1, pageSize = 100, signal?: AbortSignal): Promise<MentorListResult> {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  return protectedRequest(`/api/me/favorites?${params}`, { signal })
}

export function fetchFavoriteState(mentorId: number, signal?: AbortSignal): Promise<FavoriteState> {
  return protectedRequest(`/api/me/favorites/${mentorId}`, { signal })
}

export function saveFavorite(mentorId: number, signal?: AbortSignal): Promise<FavoriteState> {
  return protectedRequest(`/api/me/favorites/${mentorId}`, { method: 'PUT', signal })
}

export function removeFavorite(mentorId: number, signal?: AbortSignal): Promise<FavoriteState> {
  return protectedRequest(`/api/me/favorites/${mentorId}`, { method: 'DELETE', signal })
}
