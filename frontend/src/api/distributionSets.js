import { api } from './client'

export function fetchDistributionSets() {
  return api.get('/distribution_sets').then((r) => r.data)
}
