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
  NSelect,
  useMessage,
} from 'naive-ui'
import {
  fetchDistributionSets,
  fetchDistributionSet,
  createDistributionSet,
  updateDistributionSet,
  deleteDistributionSet,
  unlockDistributionSet,
  assignSoftwareModule,
  unassignSoftwareModule,
} from '../api/distributionSets'
import { fetchSoftwareModules } from '../api/softwareModules'
import { getErrorMessage } from '../api/client'
import { formatValue } from '../utils/format'

const message = useMessage()

const loading = ref(false)
const distributionSets = ref([])
const checkedRowKeys = ref([])

const detailOpen = ref(false)
const detailLoading = ref(false)
const detailDistribution = ref(null)

const createOpen = ref(false)
const createLoading = ref(false)
const createForm = ref({ name: '', version: '', description: '' })

const editOpen = ref(false)
const editLoading = ref(false)
const editDistributionId = ref(null)
const editForm = ref({ name: '', version: '', description: '' })

const unlockLoading = ref(false)

const deleteOpen = ref(false)
const deleteLoading = ref(false)
const deleteDistributionId = ref(null)

const assignOpen = ref(false)
const assignLoading = ref(false)
const softwareModules = ref([])
const assignSoftwareModuleId = ref(null)

const unassignLoadingId = ref(null)

const selectedDistributionId = computed(() =>
  checkedRowKeys.value.length === 1 ? checkedRowKeys.value[0] : null
)

const selectedDistribution = computed(() =>
  distributionSets.value.find((distribution) => distribution.id === selectedDistributionId.value) || null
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
  { title: 'version', key: 'version' },
  {
    title: 'locked',
    key: 'locked',
    render(row) {
      return h(
        NTag,
        { size: 'small', type: row.locked ? 'warning' : 'success' },
        { default: () => (row.locked ? 'locked' : 'editable') }
      )
    },
  },
  {
    title: 'software_modules',
    key: 'software_modules',
    render(row) {
      return row.software_modules?.length || 0
    },
  },
]

const softwareModuleColumns = [
  { title: 'id', key: 'id', width: 80 },
  { title: 'name', key: 'name' },
  { title: 'version', key: 'version' },
  {
    title: 'locked',
    key: 'locked',
    render(row) {
      return h(
        NTag,
        { size: 'small', type: row.locked ? 'warning' : 'success' },
        { default: () => (row.locked ? 'locked' : 'editable') }
      )
    },
  },
  {
    title: '',
    key: 'actions',
    width: 110,
    render(row) {
      return h(
        NButton,
        {
          size: 'small',
          type: 'error',
          ghost: true,
          disabled: detailDistribution.value?.locked || Boolean(unassignLoadingId.value),
          loading: unassignLoadingId.value === row.id,
          onClick: (e) => unassignModule(row, e),
        },
        { default: () => 'Убрать' }
      )
    },
  },
]

const detailItems = computed(() => {
  if (!detailDistribution.value) return []
  const ds = detailDistribution.value
  return [
    ['id', ds.id],
    ['name', ds.name],
    ['version', ds.version],
    ['description', ds.description],
    ['locked', ds.locked],
    ['deleted', ds.deleted],
    ['distribution_type_id', ds.distribution_type_id],
    ['created_at', ds.created_at],
    ['created_by', ds.created_by],
    ['updated_at', ds.updated_at],
  ]
})

const softwareModuleOptions = computed(() => {
  const assignedIds = new Set((detailDistribution.value?.software_modules || []).map((sm) => sm.id))
  return softwareModules.value
    .filter((sm) => !assignedIds.has(sm.id))
    .map((sm) => ({
      label: `${sm.name} (${sm.version})`,
      value: sm.id,
    }))
})

async function loadDistributionSets() {
  loading.value = true
  try {
    distributionSets.value = await fetchDistributionSets()
    checkedRowKeys.value = checkedRowKeys.value.filter((key) =>
      distributionSets.value.some((ds) => ds.id === key)
    )
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить дистрибутивы'))
  } finally {
    loading.value = false
  }
}

function isSelectionAreaClick(event) {
  return Boolean(
    event.target.closest(
      '.n-data-table-td--selection, .n-checkbox, .n-checkbox-box, .n-checkbox__input'
    )
  )
}

async function openDetail(distributionId) {
  detailOpen.value = true
  detailLoading.value = true
  detailDistribution.value = null
  try {
    detailDistribution.value = await fetchDistributionSet(distributionId)
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить дистрибутив'))
    detailOpen.value = false
  } finally {
    detailLoading.value = false
  }
}

function onRowClick(row, event) {
  if (isSelectionAreaClick(event)) return
  openDetail(row.id)
}

function openCreate() {
  createForm.value = { name: '', version: '', description: '' }
  createOpen.value = true
}

async function submitCreate() {
  const { name, version, description } = createForm.value
  if (name.trim().length < 2 || !version.trim()) {
    message.warning('Название должно быть не короче 2 символов, версия обязательна')
    return
  }

  createLoading.value = true
  try {
    await createDistributionSet({
      name: name.trim(),
      version: version.trim(),
      description: description.trim() || null,
    })
    message.success('Дистрибутив создан')
    createOpen.value = false
    await loadDistributionSets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось создать дистрибутив'))
  } finally {
    createLoading.value = false
  }
}

function openEdit() {
  if (!selectedDistribution.value) {
    message.warning('Выберите один дистрибутив в таблице')
    return
  }

  editDistributionId.value = selectedDistribution.value.id
  editForm.value = {
    name: selectedDistribution.value.name,
    version: selectedDistribution.value.version,
    description: selectedDistribution.value.description || '',
  }
  editOpen.value = true
}

async function submitEdit() {
  const { name, version, description } = editForm.value
  if (name.trim().length < 2 || !version.trim()) {
    message.warning('Название должно быть не короче 2 символов, версия обязательна')
    return
  }

  editLoading.value = true
  try {
    const updatedDistribution = await updateDistributionSet(editDistributionId.value, {
      name: name.trim(),
      version: version.trim(),
      description: description.trim() || null,
    })
    message.success('Дистрибутив обновлён')
    editOpen.value = false
    checkedRowKeys.value = [updatedDistribution.id]
    await loadDistributionSets()
    if (detailOpen.value) {
      await openDetail(updatedDistribution.id)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось обновить дистрибутив'))
  } finally {
    editLoading.value = false
  }
}

async function unlockSelectedDistribution() {
  if (!selectedDistributionId.value) {
    message.warning('Выберите один дистрибутив в таблице')
    return
  }

  unlockLoading.value = true
  try {
    await unlockDistributionSet(selectedDistributionId.value)
    message.success('Дистрибутив разблокирован')
    await loadDistributionSets()
    if (detailOpen.value) {
      await openDetail(selectedDistributionId.value)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось разблокировать дистрибутив'))
  } finally {
    unlockLoading.value = false
  }
}

function confirmDelete() {
  if (!selectedDistributionId.value) {
    message.warning('Выберите один дистрибутив в таблице')
    return
  }

  deleteDistributionId.value = selectedDistributionId.value
  deleteOpen.value = true
}

async function submitDelete() {
  if (!deleteDistributionId.value) return

  deleteLoading.value = true
  try {
    await deleteDistributionSet(deleteDistributionId.value)
    message.success('Дистрибутив удалён')
    checkedRowKeys.value = []
    detailOpen.value = false
    deleteOpen.value = false
    await loadDistributionSets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось удалить дистрибутив'))
  } finally {
    deleteLoading.value = false
  }
}

async function openAssign() {
  if (!detailDistribution.value) return

  assignSoftwareModuleId.value = null
  assignOpen.value = true
  try {
    softwareModules.value = await fetchSoftwareModules()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить программные модули'))
    assignOpen.value = false
  }
}

async function submitAssign() {
  if (!detailDistribution.value || !assignSoftwareModuleId.value) {
    message.warning('Выберите программный модуль')
    return
  }

  const distributionId = detailDistribution.value.id
  assignLoading.value = true
  try {
    await assignSoftwareModule(distributionId, assignSoftwareModuleId.value)
    message.success('Программный модуль добавлен')
    assignOpen.value = false
    await openDetail(distributionId)
    await loadDistributionSets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось добавить программный модуль'))
  } finally {
    assignLoading.value = false
  }
}

async function unassignModule(module, event) {
  event.stopPropagation()
  if (!detailDistribution.value) return

  const distributionId = detailDistribution.value.id
  unassignLoadingId.value = module.id
  try {
    await unassignSoftwareModule(distributionId, module.id)
    message.success('Программный модуль убран')
    await openDetail(distributionId)
    await loadDistributionSets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось убрать программный модуль'))
  } finally {
    unassignLoadingId.value = null
  }
}

onMounted(loadDistributionSets)
</script>

<template>
  <div>
    <n-space style="margin-bottom: 16px;">
      <n-button type="primary" @click="openCreate">Добавить</n-button>
      <n-button :disabled="!selectedDistributionId || editLoading" :loading="editLoading" @click="openEdit">
        Изменить
      </n-button>
      <n-button
        :disabled="!selectedDistributionId || !selectedDistribution?.locked || unlockLoading"
        :loading="unlockLoading"
        @click="unlockSelectedDistribution"
      >
        Разблокировать
      </n-button>
      <n-button
        :disabled="!selectedDistributionId || deleteLoading || selectedDistribution?.locked"
        :loading="deleteLoading"
        @click="confirmDelete"
      >
        Удалить
      </n-button>
      <n-button :loading="loading" @click="loadDistributionSets">Обновить</n-button>
    </n-space>

    <n-data-table
      :columns="columns"
      :data="distributionSets"
      :loading="loading"
      :row-key="(row) => row.id"
      v-model:checked-row-keys="checkedRowKeys"
      :row-props="(row) => ({
        style: 'cursor: pointer',
        onClick: (e) => onRowClick(row, e),
      })"
    />

    <n-drawer v-model:show="detailOpen" :width="720" placement="right">
      <template #header>Дистрибутив</template>

      <n-descriptions v-if="detailDistribution" :column="1" label-placement="left" bordered>
        <n-descriptions-item
          v-for="[label, value] in detailItems"
          :key="label"
          :label="label"
        >
          {{ formatValue(value) }}
        </n-descriptions-item>
      </n-descriptions>
      <div v-else-if="detailLoading">Загрузка...</div>

      <template v-if="detailDistribution">
        <section class="software-section">
          <h3 class="software-title">Программные модули</h3>
          <div class="software-action">
            <n-button
              size="small"
              :disabled="detailDistribution.locked"
              @click="openAssign"
            >
              Добавить модуль
            </n-button>
          </div>
          <n-data-table
            style="margin-top: 12px;"
            :columns="softwareModuleColumns"
            :data="detailDistribution.software_modules || []"
            :row-key="(row) => row.id"
          />
        </section>
      </template>
    </n-drawer>

    <n-modal v-model:show="createOpen" preset="card" title="Новый дистрибутив" style="width: 480px;">
      <n-form>
        <n-form-item label="Название" required>
          <n-input v-model:value="createForm.name" placeholder="Введите название" />
        </n-form-item>
        <n-form-item label="Версия" required>
          <n-input v-model:value="createForm.version" placeholder="Введите версию" />
        </n-form-item>
        <n-form-item label="Описание">
          <n-input
            v-model:value="createForm.description"
            type="textarea"
            placeholder="Описание (необязательно)"
          />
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

    <n-modal v-model:show="editOpen" preset="card" title="Изменить дистрибутив" style="width: 480px;">
      <n-form>
        <n-form-item label="Название" required>
          <n-input v-model:value="editForm.name" placeholder="Введите название" />
        </n-form-item>
        <n-form-item label="Версия" required>
          <n-input v-model:value="editForm.version" placeholder="Введите версию" />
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

    <n-modal v-model:show="assignOpen" preset="card" title="Добавить программный модуль" style="width: 480px;">
      <n-form>
        <n-form-item label="Программный модуль">
          <n-select
            v-model:value="assignSoftwareModuleId"
            :options="softwareModuleOptions"
            placeholder="Выберите..."
            filterable
          />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button :disabled="assignLoading" @click="assignOpen = false">Отмена</n-button>
          <n-button type="primary" :loading="assignLoading" @click="submitAssign">
            Добавить
          </n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="deleteOpen" preset="card" title="Удалить дистрибутив?" style="width: 420px;">
      <p>ID: {{ deleteDistributionId }}</p>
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
.software-section {
  margin-top: 32px;
}

.software-title {
  margin: 0 0 10px;
  padding-left: 4px;
}

.software-action {
  padding-left: 4px;
}
</style>
