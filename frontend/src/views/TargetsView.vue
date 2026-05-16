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
  fetchTargets,
  fetchTarget,
  createTarget,
  updateTarget,
  regenerateTargetToken,
  deleteTarget,
  assignDistributionSet,
} from '../api/targets'
import { fetchDistributionSets } from '../api/distributionSets'
import { getErrorMessage } from '../api/client'
import { formatValue } from '../utils/format'

const message = useMessage()

const loading = ref(false)
const targets = ref([])
const checkedRowKeys = ref([])

const detailOpen = ref(false)
const detailLoading = ref(false)
const detailTarget = ref(null)

const createOpen = ref(false)
const createLoading = ref(false)
const createForm = ref({ controller_id: '', name: '', description: '', security_token: '' })

const editOpen = ref(false)
const editLoading = ref(false)
const editControllerId = ref(null)
const editForm = ref({ controller_id: '', name: '', description: '' })

const assignOpen = ref(false)
const assignLoading = ref(false)
const distributionSets = ref([])
const assignDistributionId = ref(null)

const deleteOpen = ref(false)
const deleteLoading = ref(false)
const deleteControllerId = ref(null)

const tokenLoading = ref(false)
const tokenOpen = ref(false)
const oneTimeToken = ref('')
const tokenControllerId = ref('')

const columns = [
  {
    type: 'selection',
    cellProps: () => ({
      style: { cursor: 'default' },
      onClick: (e) => e.stopPropagation(),
    }),
  },
  { title: 'Controller ID', key: 'controller_id' },
  { title: 'Name', key: 'name' },
  {
    title: 'Status',
    key: 'update_status',
    render(row) {
      return h(
        NTag,
        { size: 'small', type: statusTagType(row.update_status) },
        { default: () => row.update_status }
      )
    },
  },
]

const selectedControllerId = computed(() =>
  checkedRowKeys.value.length === 1 ? checkedRowKeys.value[0] : null
)

const selectedTarget = computed(() =>
  targets.value.find((target) => target.controller_id === selectedControllerId.value) || null
)

function statusTagType(status) {
  const map = {
    in_sync: 'success',
    registered: 'info',
    pending: 'warning',
    error: 'error',
    unknown: 'default',
  }
  return map[status] || 'default'
}

const detailItems = computed(() => {
  if (!detailTarget.value) return []
  const t = detailTarget.value
  return [
    ['id', t.id],
    ['controller_id', t.controller_id],
    ['name', t.name],
    ['description', t.description],
    ['address', t.address],
    ['update_status', t.update_status],
    ['deleted', t.deleted],
    ['auto_confirm', t.auto_confirm],
    ['target_type_id', t.target_type_id],
    ['assigned_distribution_set_id', t.assigned_distribution_set_id],
    ['installed_distribution_set_id', t.installed_distribution_set_id],
    ['last_target_query_date', t.last_target_query_date],
    ['installation_date', t.installation_date],
    ['created_at', t.created_at],
    ['created_by', t.created_by],
    ['updated_at', t.updated_at],
  ]
})

const distributionSetOptions = computed(() =>
  distributionSets.value.map((ds) => ({
    label: `${ds.name} (${ds.version})`,
    value: ds.id,
  }))
)

async function loadTargets() {
  loading.value = true
  try {
    targets.value = await fetchTargets()
    checkedRowKeys.value = checkedRowKeys.value.filter((key) =>
      targets.value.some((t) => t.controller_id === key)
    )
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить targets'))
  } finally {
    loading.value = false
  }
}

async function openDetail(controllerId) {
  detailOpen.value = true
  detailLoading.value = true
  detailTarget.value = null
  try {
    detailTarget.value = await fetchTarget(controllerId)
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить target'))
    detailOpen.value = false
  } finally {
    detailLoading.value = false
  }
}

function isSelectionAreaClick(event) {
  return Boolean(
    event.target.closest(
      '.n-data-table-td--selection, .n-checkbox, .n-checkbox-box, .n-checkbox__input'
    )
  )
}

function onRowClick(row, event) {
  if (isSelectionAreaClick(event)) return
  openDetail(row.controller_id)
}

function openCreate() {
  createForm.value = { controller_id: '', name: '', description: '', security_token: '' }
  createOpen.value = true
}

async function submitCreate() {
  const { controller_id, name, description, security_token } = createForm.value
  if (!controller_id.trim() || !name.trim()) {
    message.warning('Controller ID и Name обязательны')
    return
  }

  const trimmedToken = security_token.trim()
  if (trimmedToken && !isValidSecurityToken(trimmedToken)) {
    message.warning('Токен должен состоять из 43 URL-safe символов')
    return
  }

  createLoading.value = true
  try {
    const createdTarget = await createTarget({
      controller_id: controller_id.trim(),
      name: name.trim(),
      description: description.trim() || null,
      security_token: trimmedToken || null,
    })
    message.success('Target создан')
    createOpen.value = false
    showOneTimeToken(createdTarget)
    await loadTargets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось создать target'))
  } finally {
    createLoading.value = false
  }
}

function isValidSecurityToken(value) {
  return /^[A-Za-z0-9_-]{43}$/.test(value)
}

function openEdit() {
  if (!selectedTarget.value) {
    message.warning('Выберите один target в таблице')
    return
  }

  editControllerId.value = selectedTarget.value.controller_id
  editForm.value = {
    controller_id: selectedTarget.value.controller_id,
    name: selectedTarget.value.name,
    description: selectedTarget.value.description || '',
  }
  editOpen.value = true
}

async function submitEdit() {
  const { controller_id, name, description } = editForm.value
  if (!controller_id.trim() || !name.trim()) {
    message.warning('Controller ID и Name обязательны')
    return
  }

  editLoading.value = true
  try {
    const updatedTarget = await updateTarget(editControllerId.value, {
      controller_id: controller_id.trim(),
      name: name.trim(),
      description: description.trim() || null,
    })
    message.success('Target обновлён')
    editOpen.value = false
    checkedRowKeys.value = [updatedTarget.controller_id]
    await loadTargets()
    if (detailOpen.value) {
      await openDetail(updatedTarget.controller_id)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось обновить target'))
  } finally {
    editLoading.value = false
  }
}

function showOneTimeToken(target) {
  if (!target?.security_token) return

  oneTimeToken.value = target.security_token
  tokenControllerId.value = target.controller_id
  tokenOpen.value = true
}

async function copyOneTimeToken() {
  try {
    await navigator.clipboard.writeText(oneTimeToken.value)
    message.success('Токен скопирован')
  } catch {
    message.warning('Не удалось скопировать токен автоматически')
  }
}

async function regenerateToken() {
  if (!selectedControllerId.value) {
    message.warning('Выберите один target в таблице')
    return
  }

  tokenLoading.value = true
  try {
    const updatedTarget = await regenerateTargetToken(selectedControllerId.value)
    if (updatedTarget?.security_token) {
      showOneTimeToken(updatedTarget)
    } else {
      message.warning('Токен обновлён, но API не вернул значение токена')
    }
    await loadTargets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось обновить токен'))
  } finally {
    tokenLoading.value = false
  }
}

function confirmDelete() {
  if (!selectedControllerId.value) {
    message.warning('Выберите один target в таблице')
    return
  }

  deleteControllerId.value = selectedControllerId.value
  deleteOpen.value = true
}

async function submitDelete() {
  if (!deleteControllerId.value) return

  deleteLoading.value = true
  try {
    await deleteTarget(deleteControllerId.value, true)
    message.success('Target удалён')
    checkedRowKeys.value = []
    deleteOpen.value = false
    await loadTargets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось удалить'))
  } finally {
    deleteLoading.value = false
  }
}

async function openAssign() {
  if (!selectedControllerId.value) {
    message.warning('Выберите один target в таблице')
    return
  }

  assignOpen.value = true
  assignDistributionId.value = null
  try {
    distributionSets.value = await fetchDistributionSets()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить дистрибутивы'))
    assignOpen.value = false
  }
}

async function submitAssign() {
  if (!assignDistributionId.value) {
    message.warning('Выберите дистрибутив')
    return
  }

  assignLoading.value = true
  try {
    await assignDistributionSet(selectedControllerId.value, assignDistributionId.value)
    message.success('Дистрибутив назначен')
    assignOpen.value = false
    await loadTargets()
    if (detailOpen.value && detailTarget.value?.controller_id === selectedControllerId.value) {
      await openDetail(selectedControllerId.value)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось назначить'))
  } finally {
    assignLoading.value = false
  }
}

onMounted(loadTargets)
</script>

<template>
  <div>
    <n-space style="margin-bottom: 16px;">
      <n-button type="primary" @click="openCreate">Добавить</n-button>
      <n-button :disabled="!selectedControllerId || editLoading" :loading="editLoading" @click="openEdit">
        Изменить
      </n-button>
      <n-button
        :disabled="!selectedControllerId || deleteLoading"
        :loading="deleteLoading"
        @click="confirmDelete"
      >
        Удалить
      </n-button>
      <n-button
        :disabled="!selectedControllerId || tokenLoading"
        :loading="tokenLoading"
        @click="regenerateToken"
      >
        Обновить токен
      </n-button>
      <n-button :disabled="!selectedControllerId" @click="openAssign">Назначить дистрибутив</n-button>
      <n-button :loading="loading" @click="loadTargets">Обновить</n-button>
    </n-space>

    <n-data-table
      :columns="columns"
      :data="targets"
      :loading="loading"
      :row-key="(row) => row.controller_id"
      v-model:checked-row-keys="checkedRowKeys"
      :row-props="(row) => ({
        style: 'cursor: pointer',
        onClick: (e) => onRowClick(row, e),
      })"
    />

    <n-drawer v-model:show="detailOpen" :width="620" placement="right">
      <template #header>Target details</template>
      <n-descriptions v-if="detailTarget" :column="1" label-placement="left" bordered>
        <n-descriptions-item
          v-for="[label, value] in detailItems"
          :key="label"
          :label="label"
        >
          {{ formatValue(value) }}
        </n-descriptions-item>
      </n-descriptions>
      <div v-else-if="detailLoading">Загрузка…</div>
    </n-drawer>

    <n-modal v-model:show="createOpen" preset="card" title="Новый target" style="width: 480px;">
      <n-form>
        <n-form-item label="Controller ID" required>
          <n-input v-model:value="createForm.controller_id" placeholder="Введите controller ID" />
        </n-form-item>
        <n-form-item label="Name" required>
          <n-input v-model:value="createForm.name" placeholder="Введите имя устройства" />
        </n-form-item>
        <n-form-item label="Description">
          <n-input
            v-model:value="createForm.description"
            type="textarea"
            placeholder="Описание (необязательно)"
          />
        </n-form-item>
        <n-form-item label="Security token">
          <n-input
            v-model:value="createForm.security_token"
            maxlength="43"
            show-count
            placeholder="Оставьте пустым для автогенерации"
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

    <n-modal v-model:show="editOpen" preset="card" title="Изменить target" style="width: 480px;">
      <n-form>
        <n-form-item label="Controller ID" required>
          <n-input v-model:value="editForm.controller_id" placeholder="Введите controller ID" />
        </n-form-item>
        <n-form-item label="Name" required>
          <n-input v-model:value="editForm.name" placeholder="Введите имя устройства" />
        </n-form-item>
        <n-form-item label="Description">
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

    <n-modal v-model:show="tokenOpen" preset="card" title="Токен устройства" style="width: 560px;">
      <p>
        Сохраните токен для target <strong>{{ tokenControllerId }}</strong>. После закрытия окна
        его нельзя будет посмотреть повторно.
      </p>
      <n-input :value="oneTimeToken" readonly placeholder="Токен устройства" />
      <template #footer>
        <n-space justify="end">
          <n-button @click="copyOneTimeToken">Скопировать</n-button>
          <n-button type="primary" @click="tokenOpen = false">Готово</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="assignOpen" preset="card" title="Назначить дистрибутив" style="width: 480px;">
      <n-form>
        <n-form-item label="Дистрибутив">
          <n-select
            v-model:value="assignDistributionId"
            :options="distributionSetOptions"
            placeholder="Выберите…"
            filterable
          />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="assignOpen = false">Отмена</n-button>
          <n-button type="primary" :loading="assignLoading" @click="submitAssign">
            Назначить
          </n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="deleteOpen" preset="card" title="Удалить target?" style="width: 420px;">
      <p>Controller ID: {{ deleteControllerId }}</p>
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
