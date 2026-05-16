import { api } from './client'

export function fetchDistributionSets() {
  return api.get('/distribution_sets').then((r) => r.data)
}

export function fetchDistributionSet(distributionId) {
  return api.get(`/distribution_sets/${distributionId}`).then((r) => r.data)
}

export function createDistributionSet(payload) {
  return api.post('/distribution_sets', payload).then((r) => r.data)
}

export function updateDistributionSet(distributionId, payload) {
  return api.put(`/distribution_sets/${distributionId}`, payload).then((r) => r.data)
}

export function deleteDistributionSet(distributionId) {
  return api.delete(`/distribution_sets/${distributionId}`)
}

export function unlockDistributionSet(distributionId) {
  return api.delete(`/distribution_sets/${distributionId}/locked`)
}

export function assignSoftwareModule(distributionId, softwareModuleId) {
  return api
    .put(`/distribution_sets/${distributionId}/assigned_software_modules`, {
      software_module_id: softwareModuleId,
    })
    .then((r) => r.data)
}

export function unassignSoftwareModule(distributionId, softwareModuleId) {
  return api.delete(
    `/distribution_sets/${distributionId}/assigned_software_modules/${softwareModuleId}`
  )
}
