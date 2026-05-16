import { api } from './client'

export function fetchSoftwareModules() {
  return api.get('/software_modules').then((r) => r.data)
}

export function fetchSoftwareModule(softwareId) {
  return api.get(`/software_modules/${softwareId}`).then((r) => r.data)
}

export function createSoftwareModule(payload) {
  return api.post('/software_modules', payload).then((r) => r.data)
}

export function updateSoftwareModule(softwareId, payload) {
  return api.put(`/software_modules/${softwareId}`, payload).then((r) => r.data)
}

export function deleteSoftwareModule(softwareId) {
  return api.delete(`/software_modules/${softwareId}`)
}

export function unlockSoftwareModule(softwareId) {
  return api.delete(`/software_modules/${softwareId}/locked`)
}

export function uploadArtifact(softwareId, file) {
  const formData = new FormData()
  formData.append('file', file)

  return api
    .post(`/software_modules/${softwareId}/artifacts`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then((r) => r.data)
}

export function deleteArtifact(softwareId, artifactId) {
  return api.delete(`/software_modules/${softwareId}/artifacts/${artifactId}`)
}

export function downloadArtifactFile(softwareId, artifactId) {
  return api.get(`/software_modules/${softwareId}/artifacts/${artifactId}/file`, {
    responseType: 'blob',
  })
}
