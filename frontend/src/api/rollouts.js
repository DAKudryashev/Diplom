import { api } from './client'

export function fetchRollouts() {
  return api.get('/rollouts').then((r) => r.data)
}

export function fetchRollout(rolloutId) {
  return api.get(`/rollouts/${rolloutId}`).then((r) => r.data)
}

export function createRollout(payload) {
  return api.post('/rollouts', payload).then((r) => r.data)
}

export function updateRollout(rolloutId, payload) {
  return api.put(`/rollouts/${rolloutId}`, payload).then((r) => r.data)
}

export function deleteRollout(rolloutId) {
  return api.delete(`/rollouts/${rolloutId}`)
}

export function startRollout(rolloutId) {
  return api.post(`/rollouts/${rolloutId}/start`).then((r) => r.data)
}

export function pauseRollout(rolloutId) {
  return api.post(`/rollouts/${rolloutId}/pause`).then((r) => r.data)
}

export function resumeRollout(rolloutId) {
  return api.post(`/rollouts/${rolloutId}/resume`).then((r) => r.data)
}

export function triggerNextGroup(rolloutId) {
  return api.post(`/rollouts/${rolloutId}/trigger_next_group`).then((r) => r.data)
}

export function fetchRolloutGroupTargets(rolloutId, groupId) {
  return api.get(`/rollouts/${rolloutId}/rollout_groups/${groupId}/targets`).then((r) => r.data)
}
