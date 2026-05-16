<script setup>
import { computed, h, onMounted, ref } from 'vue'
import {
  NButton,
  NSpace,
  NDataTable,
  NDrawer,
  NDescriptions,
  NDescriptionsItem,
  NTag,
  NModal,
  NForm,
  NFormItem,
  NInput,
  NInputNumber,
  NSelect,
  useMessage,
} from 'naive-ui'
import {
  fetchRollouts,
  fetchRollout,
  createRollout,
  updateRollout,
  deleteRollout,
  startRollout,
  pauseRollout,
  resumeRollout,
  triggerNextGroup,
  fetchRolloutGroupTargets,
} from '../api/rollouts'
import { fetchDistributionSets } from '../api/distributionSets'
import { getErrorMessage } from '../api/client'
import { formatValue } from '../utils/format'

const message = useMessage()

const loading = ref(false)
const rollouts = ref([])
const checkedRowKeys = ref([])

const detailOpen = ref(false)
const detailLoading = ref(false)
const detailRollout = ref(null)

const distributionSets = ref([])

const createOpen = ref(false)
const createLoading = ref(false)
const createForm = ref({
  name: '',
  description: '',
  distribution_set_id: null,
  target_filter_query: '',
  amount_groups: 1,
  group_size: null,
  success_threshold: 100,
  error_threshold: 0,
})

const editOpen = ref(false)
const editLoading = ref(false)
const editRolloutId = ref(null)
const editForm = ref({ name: '', description: '' })

const deleteOpen = ref(false)
const deleteLoading = ref(false)
const deleteRolloutId = ref(null)

const actionLoading = ref(false)

const groupTargetsLoading = ref(false)
const groupTargetsOpen = ref(false)
const selectedGroup = ref(null)
const groupTargets = ref([])

const selectedRolloutId = computed(() =>
  checkedRowKeys.value.length === 1 ? checkedRowKeys.value[0] : null
)

const selectedRollout = computed(() =>
  rollouts.value.find((rollout) => rollout.id === selectedRolloutId.value) || null
)

const distributionSetOptions = computed(() =>
  distributionSets.value.map((ds) => ({
    label: `${ds.name} (${ds.version})`,
    value: ds.id,
  }))
)

const columns = [
  {
    type: 'selection',
    cellProps: () => ({
      style: { cursor: 'default' },
      onClick: (e) => e.stopPropagation(),
    }),
  },
  { title: 'id', key: 'id', width: 80 },
  { title: 'name', key: 'name' },
  {
    title: 'status',
    key: 'status',
    render(row) {
      return h(
        NTag,
        { size: 'small', type: statusTagType(row.status) },
        { default: () => row.status }
      )
    },
  },
  { title: 'distribution_set_id', key: 'distribution_set_id' },
  { title: 'total_targets', key: 'total_targets' },
  { title: 'total_groups', key: 'total_groups' },
]

const groupColumns = [
  { title: 'index', key: 'group_index', width: 80 },
  { title: 'name', key: 'name' },
  {
    title: 'status',
    key: 'status',
    render(row) {
      return h(
        NTag,
        { size: 'small', type: groupStatusTagType(row.status) },
        { default: () => row.status }
      )
    },
  },
  { title: 'total_targets', key: 'total_targets' },
  { title: 'success', key: 'success_count' },
  { title: 'error', key: 'error_count' },
  { title: 'cancelled', key: 'cancelled_count' },
  {
    title: '',
    key: 'actions',
    width: 120,
    render(row) {
      return h(
        NButton,
        {
          size: 'small',
          loading: groupTargetsLoading.value && selectedGroup.value?.id === row.id,
          onClick: (e) => showGroupTargets(row, e),
        },
        { default: () => 'Устройства' }
      )
    },
  },
]

const targetColumns = [
  { title: 'controller_id', key: 'controller_id' },
  { title: 'name', key: 'name' },
  {
    title: 'update_status',
    key: 'update_status',
    render(row) {
      return h(
        NTag,
        { size: 'small', type: targetStatusTagType(row.update_status) },
        { default: () => row.update_status }
      )
    },
  },
  { title: 'target_type_id', key: 'target_type_id' },
  { title: 'assigned_distribution_set_id', key: 'assigned_distribution_set_id' },
]

const detailItems = computed(() => {
  if (!detailRollout.value) return []
  const r = detailRollout.value
  return [
    ['id', r.id],
    ['name', r.name],
    ['description', r.description],
    ['status', r.status],
    ['distribution_set_id', r.distribution_set_id],
    ['target_filter_query', r.target_filter_query],
    ['amount_groups', r.amount_groups],
    ['group_size', r.group_size],
    ['success_threshold', r.success_threshold],
    ['error_threshold', r.error_threshold],
    ['total_targets', r.total_targets],
    ['total_groups', r.total_groups],
    ['forcetime', r.forcetime],
    ['maintenance_window_start', r.maintenance_window_start],
    ['maintenance_window_duration', r.maintenance_window_duration],
    ['created_at', r.created_at],
    ['created_by', r.created_by],
    ['started_at', r.started_at],
    ['finished_at', r.finished_at],
  ]
})

function statusTagType(status) {
  const map = {
    creating: 'default',
    ready: 'info',
    running: 'warning',
    paused: 'warning',
    finished: 'success',
    error: 'error',
    cancelled: 'error',
  }
  return map[String(status).toLowerCase()] || 'default'
}

function groupStatusTagType(status) {
  const map = {
    creating: 'default',
    ready: 'info',
    running: 'warning',
    finished: 'success',
    error: 'error',
    cancelled: 'error',
  }
  return map[String(status).toLowerCase()] || 'default'
}

function targetStatusTagType(status) {
  const map = {
    in_sync: 'success',
    registered: 'info',
    pending: 'warning',
    error: 'error',
    unknown: 'default',
  }
  return map[String(status).toLowerCase()] || 'default'
}

async function loadRollouts() {
  loading.value = true
  try {
    rollouts.value = await fetchRollouts()
    checkedRowKeys.value = checkedRowKeys.value.filter((key) =>
      rollouts.value.some((rollout) => rollout.id === key)
    )
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить кампании'))
  } finally {
    loading.value = false
  }
}

async function loadDistributionSets() {
  distributionSets.value = await fetchDistributionSets()
}

function isSelectionAreaClick(event) {
  return Boolean(
    event.target.closest(
      '.n-data-table-td--selection, .n-checkbox, .n-checkbox-box, .n-checkbox__input'
    )
  )
}

async function openDetail(rolloutId) {
  detailOpen.value = true
  detailLoading.value = true
  detailRollout.value = null
  selectedGroup.value = null
  groupTargets.value = []
  try {
    detailRollout.value = await fetchRollout(rolloutId)
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить кампанию'))
    detailOpen.value = false
  } finally {
    detailLoading.value = false
  }
}

function onRowClick(row, event) {
  if (isSelectionAreaClick(event)) return
  openDetail(row.id)
}

async function showGroupTargets(group, event) {
  event.stopPropagation()
  if (!detailRollout.value) return

  selectedGroup.value = group
  groupTargetsOpen.value = true
  groupTargetsLoading.value = true
  try {
    groupTargets.value = await fetchRolloutGroupTargets(detailRollout.value.id, group.id)
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить устройства группы'))
  } finally {
    groupTargetsLoading.value = false
  }
}

async function openCreate() {
  createForm.value = {
    name: '',
    description: '',
    distribution_set_id: null,
    target_filter_query: '',
    amount_groups: 1,
    group_size: null,
    success_threshold: 100,
    error_threshold: 0,
  }
  createOpen.value = true
  try {
    await loadDistributionSets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить дистрибутивы'))
    createOpen.value = false
  }
}

async function submitCreate() {
  const form = createForm.value
  if (!form.name.trim() || !form.distribution_set_id || !form.target_filter_query.trim()) {
    message.warning('Название, дистрибутив и фильтр устройств обязательны')
    return
  }

  createLoading.value = true
  try {
    await createRollout({
      name: form.name.trim(),
      description: form.description.trim() || null,
      distribution_set_id: form.distribution_set_id,
      target_filter_query: form.target_filter_query.trim(),
      amount_groups: form.amount_groups,
      group_size: form.group_size || null,
      success_threshold: form.success_threshold,
      error_threshold: form.error_threshold,
      forcetime: null,
      maintenance_window_start: null,
      maintenance_window_duration: null,
    })
    message.success('Кампания создана')
    createOpen.value = false
    await loadRollouts()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось создать кампанию'))
  } finally {
    createLoading.value = false
  }
}

function openEdit() {
  if (!selectedRollout.value) {
    message.warning('Выберите одну кампанию в таблице')
    return
  }

  editRolloutId.value = selectedRollout.value.id
  editForm.value = {
    name: selectedRollout.value.name,
    description: selectedRollout.value.description || '',
  }
  editOpen.value = true
}

async function submitEdit() {
  const { name, description } = editForm.value
  if (!name.trim()) {
    message.warning('Название обязательно')
    return
  }

  editLoading.value = true
  try {
    const updatedRollout = await updateRollout(editRolloutId.value, {
      name: name.trim(),
      description: description.trim() || null,
    })
    message.success('Кампания обновлена')
    editOpen.value = false
    checkedRowKeys.value = [updatedRollout.id]
    await loadRollouts()
    if (detailOpen.value) {
      await openDetail(updatedRollout.id)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось обновить кампанию'))
  } finally {
    editLoading.value = false
  }
}

function confirmDelete() {
  if (!selectedRolloutId.value) {
    message.warning('Выберите одну кампанию в таблице')
    return
  }

  deleteRolloutId.value = selectedRolloutId.value
  deleteOpen.value = true
}

async function submitDelete() {
  if (!deleteRolloutId.value) return

  deleteLoading.value = true
  try {
    await deleteRollout(deleteRolloutId.value)
    message.success('Кампания удалена')
    checkedRowKeys.value = []
    detailOpen.value = false
    deleteOpen.value = false
    await loadRollouts()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось удалить кампанию'))
  } finally {
    deleteLoading.value = false
  }
}

async function runAction(action) {
  if (!selectedRolloutId.value) {
    message.warning('Выберите одну кампанию в таблице')
    return
  }

  actionLoading.value = true
  try {
    const id = selectedRolloutId.value
    if (action === 'start') await startRollout(id)
    if (action === 'pause') await pauseRollout(id)
    if (action === 'resume') await resumeRollout(id)
    if (action === 'next') await triggerNextGroup(id)

    message.success('Команда выполнена')
    await loadRollouts()
    if (detailOpen.value) {
      await openDetail(id)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось выполнить команду'))
  } finally {
    actionLoading.value = false
  }
}

onMounted(loadRollouts)
</script>

<template>
  <div>
    <n-space style="margin-bottom: 16px;">
      <n-button type="primary" @click="openCreate">Добавить</n-button>
      <n-button :disabled="!selectedRolloutId || editLoading" :loading="editLoading" @click="openEdit">
        Изменить
      </n-button>
      <n-button :disabled="!selectedRolloutId || deleteLoading" :loading="deleteLoading" @click="confirmDelete">
        Удалить
      </n-button>
      <n-button :disabled="!selectedRolloutId || actionLoading" :loading="actionLoading" @click="runAction('start')">
        Запустить
      </n-button>
      <n-button :disabled="!selectedRolloutId || actionLoading" :loading="actionLoading" @click="runAction('pause')">
        Пауза
      </n-button>
      <n-button :disabled="!selectedRolloutId || actionLoading" :loading="actionLoading" @click="runAction('resume')">
        Продолжить
      </n-button>
      <n-button :disabled="!selectedRolloutId || actionLoading" :loading="actionLoading" @click="runAction('next')">
        Следующая группа
      </n-button>
      <n-button :loading="loading" @click="loadRollouts">Обновить</n-button>
    </n-space>

    <n-data-table
      :columns="columns"
      :data="rollouts"
      :loading="loading"
      :row-key="(row) => row.id"
      v-model:checked-row-keys="checkedRowKeys"
      :row-props="(row) => ({
        style: 'cursor: pointer',
        onClick: (e) => onRowClick(row, e),
      })"
    />

    <n-drawer v-model:show="detailOpen" :width="760" placement="right">
      <template #header>Кампания</template>

      <n-descriptions v-if="detailRollout" :column="1" label-placement="left" bordered>
        <n-descriptions-item
          v-for="[label, value] in detailItems"
          :key="label"
          :label="label"
        >
          {{ formatValue(value) }}
        </n-descriptions-item>
      </n-descriptions>
      <div v-else-if="detailLoading">Загрузка...</div>

      <template v-if="detailRollout">
        <section class="groups-section">
          <h3 class="groups-title">Группы</h3>
          <n-data-table
            :columns="groupColumns"
            :data="detailRollout.groups || []"
            :row-key="(row) => row.id"
          />
        </section>
      </template>
    </n-drawer>

    <n-modal
      v-model:show="groupTargetsOpen"
      preset="card"
      :title="`Устройства группы: ${selectedGroup?.name || ''}`"
      style="width: 900px;"
    >
      <n-data-table
        :columns="targetColumns"
        :data="groupTargets"
        :loading="groupTargetsLoading"
        :row-key="(row) => row.controller_id"
      />
      <template #footer>
        <n-space justify="end">
          <n-button @click="groupTargetsOpen = false">Закрыть</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="createOpen" preset="card" title="Новая кампания" style="width: 560px;">
      <n-form>
        <n-form-item label="Название" required>
          <n-input v-model:value="createForm.name" placeholder="Введите название" />
        </n-form-item>
        <n-form-item label="Описание">
          <n-input
            v-model:value="createForm.description"
            type="textarea"
            placeholder="Описание (необязательно)"
          />
        </n-form-item>
        <n-form-item label="Дистрибутив" required>
          <n-select
            v-model:value="createForm.distribution_set_id"
            :options="distributionSetOptions"
            placeholder="Выберите..."
            filterable
          />
        </n-form-item>
        <n-form-item label="Фильтр устройств" required>
          <n-input
            v-model:value="createForm.target_filter_query"
            placeholder="Например: * или ваш фильтр"
          />
        </n-form-item>
        <n-form-item label="Количество групп" required>
          <n-input-number v-model:value="createForm.amount_groups" :min="1" />
        </n-form-item>
        <n-form-item label="Размер группы">
          <n-input-number v-model:value="createForm.group_size" :min="1" placeholder="Автоматически" />
        </n-form-item>
        <n-form-item label="Порог успеха (%)">
          <n-input-number v-model:value="createForm.success_threshold" :min="0" :max="100" />
        </n-form-item>
        <n-form-item label="Порог ошибок (%)">
          <n-input-number v-model:value="createForm.error_threshold" :min="0" :max="100" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="createOpen = false">Отмена</n-button>
          <n-button type="primary" :loading="createLoading" @click="submitCreate">
            Создать
          </n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="editOpen" preset="card" title="Изменить кампанию" style="width: 480px;">
      <n-form>
        <n-form-item label="Название" required>
          <n-input v-model:value="editForm.name" placeholder="Введите название" />
        </n-form-item>
        <n-form-item label="Описание">
          <n-input
            v-model:value="editForm.description"
            type="textarea"
            placeholder="Описание (необязательно)"
          />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button :disabled="editLoading" @click="editOpen = false">Отмена</n-button>
          <n-button type="primary" :loading="editLoading" @click="submitEdit">
            Сохранить
          </n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="deleteOpen" preset="card" title="Удалить кампанию?" style="width: 420px;">
      <p>ID: {{ deleteRolloutId }}</p>
      <template #footer>
        <n-space justify="end">
          <n-button :disabled="deleteLoading" @click="deleteOpen = false">Отмена</n-button>
          <n-button type="error" :loading="deleteLoading" @click="submitDelete">
            Удалить
          </n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<style scoped>
.groups-section {
  margin-top: 32px;
}

.groups-title {
  margin: 0 0 10px;
  padding-left: 4px;
}

</style>
