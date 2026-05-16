import { api } from './client'

export function fetchTargets() {
  return api.get('/targets').then((r) => r.data)
}

export function fetchTarget(controllerId) {
  return api.get(`/targets/${encodeURIComponent(controllerId)}`).then((r) => r.data)
}

export function createTarget(payload) {
  return api.post('/targets', payload).then((r) => r.data)
}

export function updateTarget(controllerId, payload) {
  return api.put(`/targets/${encodeURIComponent(controllerId)}`, payload).then((r) => r.data)
}

export function regenerateTargetToken(controllerId) {
  return api
    .post(`/targets/${encodeURIComponent(controllerId)}/regenerate_token`)
    .then((r) => r.data)
}

export function deleteTarget(controllerId, soft = true) {
  return api.delete(`/targets/${encodeURIComponent(controllerId)}`, {
    params: { soft },
  })
}

export function assignDistributionSet(controllerId, distributionId) {
  return api
    .put(`/targets/${encodeURIComponent(controllerId)}/assigned_distribution_set`, {
      distribution_id: distributionId,
    })
    .then((r) => r.data)
}
