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
  NUpload,
  useMessage,
} from 'naive-ui'
import {
  fetchSoftwareModules,
  fetchSoftwareModule,
  createSoftwareModule,
  updateSoftwareModule,
  deleteSoftwareModule,
  unlockSoftwareModule,
  uploadArtifact,
  deleteArtifact,
  downloadArtifactFile,
} from '../api/softwareModules'
import { getErrorMessage } from '../api/client'
import { formatBytes, formatValue } from '../utils/format'

const message = useMessage()

const loading = ref(false)
const modules = ref([])
const checkedRowKeys = ref([])

const detailOpen = ref(false)
const detailLoading = ref(false)
const detailModule = ref(null)

const createOpen = ref(false)
const createLoading = ref(false)
const createForm = ref({ name: '', version: '', description: '' })

const editOpen = ref(false)
const editLoading = ref(false)
const editModuleId = ref(null)
const editForm = ref({ name: '', version: '', description: '' })

const unlockLoading = ref(false)

const uploadLoading = ref(false)
const downloadingArtifactId = ref(null)

const deleteModuleOpen = ref(false)
const deleteModuleLoading = ref(false)
const deleteModuleId = ref(null)

const deleteArtifactOpen = ref(false)
const deleteArtifactLoading = ref(false)
const deleteArtifactTarget = ref(null)

const selectedSoftwareId = computed(() =>
  checkedRowKeys.value.length === 1 ? checkedRowKeys.value[0] : null
)

const selectedModule = computed(() =>
  modules.value.find((module) => module.id === selectedSoftwareId.value) || null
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
  { title: 'artifacts_count', key: 'artifacts_count' },
]

const artifactColumns = [
  { title: 'Файл', key: 'filename' },
  {
    title: 'Размер',
    key: 'size',
    render(row) {
      return formatBytes(row.size)
    },
  },
  { title: 'Storage', key: 'storage_kind' },
  {
    title: 'Создан',
    key: 'created_at',
    render(row) {
      return formatValue(row.created_at)
    },
  },
  {
    title: '',
    key: 'actions',
    width: 180,
    render(row) {
      return h(
        NSpace,
        { size: 'small' },
        {
          default: () => [
            h(
              NButton,
              {
                size: 'small',
                loading: downloadingArtifactId.value === row.id,
                onClick: (e) => downloadArtifact(row, e),
              },
              { default: () => 'Скачать' }
            ),
            h(
              NButton,
              {
                size: 'small',
                type: 'error',
                ghost: true,
                disabled: detailModule.value?.locked || deleteArtifactLoading.value,
                loading: deleteArtifactLoading.value && deleteArtifactTarget.value?.id === row.id,
                onClick: (e) => confirmDeleteArtifact(row, e),
              },
              { default: () => 'Удалить' }
            ),
          ],
        }
      )
    },
  },
]

const detailItems = computed(() => {
  if (!detailModule.value) return []
  const m = detailModule.value
  return [
    ['id', m.id],
    ['name', m.name],
    ['version', m.version],
    ['type_id', m.type_id],
    ['description', m.description],
    ['locked', m.locked],
    ['artifacts_count', m.artifacts_count],
    ['created_at', m.created_at],
    ['created_by', m.created_by],
    ['updated_at', m.updated_at],
  ]
})

async function loadModules() {
  loading.value = true
  try {
    modules.value = await fetchSoftwareModules()
    checkedRowKeys.value = checkedRowKeys.value.filter((key) =>
      modules.value.some((m) => m.id === key)
    )
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить программные модули'))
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

async function openDetail(softwareId) {
  detailOpen.value = true
  detailLoading.value = true
  detailModule.value = null
  try {
    detailModule.value = await fetchSoftwareModule(softwareId)
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить программный модуль'))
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
  if (!name.trim() || !version.trim()) {
    message.warning('Название и версия обязательны')
    return
  }

  createLoading.value = true
  try {
    await createSoftwareModule({
      name: name.trim(),
      version: version.trim(),
      description: description.trim() || null,
    })
    message.success('Программный модуль создан')
    createOpen.value = false
    await loadModules()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось создать программный модуль'))
  } finally {
    createLoading.value = false
  }
}

function openEdit() {
  if (!selectedModule.value) {
    message.warning('Выберите один программный модуль в таблице')
    return
  }

  editModuleId.value = selectedModule.value.id
  editForm.value = {
    name: selectedModule.value.name,
    version: selectedModule.value.version,
    description: selectedModule.value.description || '',
  }
  editOpen.value = true
}

async function submitEdit() {
  const { name, version, description } = editForm.value
  if (!name.trim() || !version.trim()) {
    message.warning('Название и версия обязательны')
    return
  }

  editLoading.value = true
  try {
    const updatedModule = await updateSoftwareModule(editModuleId.value, {
      name: name.trim(),
      version: version.trim(),
      description: description.trim() || null,
    })
    message.success('Программный модуль обновлён')
    editOpen.value = false
    checkedRowKeys.value = [updatedModule.id]
    await loadModules()
    if (detailOpen.value) {
      await openDetail(updatedModule.id)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось обновить программный модуль'))
  } finally {
    editLoading.value = false
  }
}

async function unlockSelectedModule() {
  if (!selectedSoftwareId.value) {
    message.warning('Выберите один программный модуль в таблице')
    return
  }

  unlockLoading.value = true
  try {
    await unlockSoftwareModule(selectedSoftwareId.value)
    message.success('Программный модуль разблокирован')
    await loadModules()
    if (detailOpen.value) {
      await openDetail(selectedSoftwareId.value)
    }
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось разблокировать программный модуль'))
  } finally {
    unlockLoading.value = false
  }
}

function confirmDelete() {
  if (!selectedSoftwareId.value) {
    message.warning('Выберите один программный модуль в таблице')
    return
  }

  deleteModuleId.value = selectedSoftwareId.value
  deleteModuleOpen.value = true
}

async function submitDeleteModule() {
  if (!deleteModuleId.value) return

  deleteModuleLoading.value = true
  try {
    await deleteSoftwareModule(deleteModuleId.value)
    message.success('Программный модуль удалён')
    checkedRowKeys.value = []
    detailOpen.value = false
    deleteModuleOpen.value = false
    await loadModules()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось удалить программный модуль'))
  } finally {
    deleteModuleLoading.value = false
  }
}

async function handleUpload({ file, onFinish, onError }) {
  if (!detailModule.value) return

  uploadLoading.value = true
  try {
    await uploadArtifact(detailModule.value.id, file.file)
    message.success('Artifact загружен')
    await openDetail(detailModule.value.id)
    await loadModules()
    onFinish()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось загрузить artifact'))
    onError()
  } finally {
    uploadLoading.value = false
  }
}

function confirmDeleteArtifact(artifact, event) {
  event.stopPropagation()
  if (!detailModule.value) return

  deleteArtifactTarget.value = artifact
  deleteArtifactOpen.value = true
}

async function submitDeleteArtifact() {
  if (!detailModule.value || !deleteArtifactTarget.value) return

  const softwareId = detailModule.value.id
  const artifactId = deleteArtifactTarget.value.id
  deleteArtifactLoading.value = true
  try {
    await deleteArtifact(softwareId, artifactId)
    message.success('Файл удалён')
    deleteArtifactOpen.value = false
    await openDetail(softwareId)
    await loadModules()
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось удалить файл'))
  } finally {
    deleteArtifactLoading.value = false
  }
}

async function downloadArtifact(artifact, event) {
  event.stopPropagation()
  if (!detailModule.value) return

  try {
    downloadingArtifactId.value = artifact.id
    const response = await downloadArtifactFile(detailModule.value.id, artifact.id)
    const url = URL.createObjectURL(response.data)
    const link = document.createElement('a')
    link.href = url
    link.download = 'artifact.zip'
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 0)
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось скачать artifact'))
  } finally {
    downloadingArtifactId.value = null
  }
}

onMounted(loadModules)
</script>

<template>
  <div>
    <n-space style="margin-bottom: 16px;">
      <n-button type="primary" @click="openCreate">Добавить</n-button>
      <n-button
        :disabled="!selectedSoftwareId || editLoading || selectedModule?.locked"
        :loading="editLoading"
        @click="openEdit"
      >
        Изменить
      </n-button>
      <n-button
        :disabled="!selectedSoftwareId || !selectedModule?.locked || unlockLoading"
        :loading="unlockLoading"
        @click="unlockSelectedModule"
      >
        Разблокировать
      </n-button>
      <n-button
        :disabled="!selectedSoftwareId || deleteModuleLoading"
        :loading="deleteModuleLoading"
        @click="confirmDelete"
      >
        Удалить
      </n-button>
      <n-button :loading="loading" @click="loadModules">Обновить</n-button>
    </n-space>

    <n-data-table
      :columns="columns"
      :data="modules"
      :loading="loading"
      :row-key="(row) => row.id"
      v-model:checked-row-keys="checkedRowKeys"
      :row-props="(row) => ({
        style: 'cursor: pointer',
        onClick: (e) => onRowClick(row, e),
      })"
    />

    <n-drawer v-model:show="detailOpen" :width="720" placement="right">
      <template #header>Программный модуль</template>

      <n-descriptions v-if="detailModule" :column="1" label-placement="left" bordered>
        <n-descriptions-item
          v-for="[label, value] in detailItems"
          :key="label"
          :label="label"
        >
          {{ formatValue(value) }}
        </n-descriptions-item>
      </n-descriptions>
      <div v-else-if="detailLoading">Загрузка...</div>

      <template v-if="detailModule">
        <section class="artifacts-section">
          <h3 class="artifacts-title">Файлы</h3>
          <n-upload
            class="artifact-upload"
            :custom-request="handleUpload"
            :show-file-list="false"
            :disabled="detailModule.locked || uploadLoading"
          >
            <n-button :loading="uploadLoading" :disabled="detailModule.locked">
              Загрузить файл
            </n-button>
          </n-upload>
          <n-data-table
            style="margin-top: 12px;"
            :columns="artifactColumns"
            :data="detailModule.artifacts || []"
            :row-key="(row) => row.id"
          />
        </section>
      </template>
    </n-drawer>

    <n-modal v-model:show="createOpen" preset="card" title="Новый программный модуль" style="width: 480px;">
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

    <n-modal
      v-model:show="editOpen"
      preset="card"
      title="Изменить программный модуль"
      style="width: 480px;"
    >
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

    <n-modal
      v-model:show="deleteModuleOpen"
      preset="card"
      title="Удалить программный модуль?"
      style="width: 420px;"
    >
      <p>ID: {{ deleteModuleId }}</p>
      <template #footer>
        <n-space justify="end">
          <n-button :disabled="deleteModuleLoading" @click="deleteModuleOpen = false">
            Отмена
          </n-button>
          <n-button type="error" :loading="deleteModuleLoading" @click="submitDeleteModule">
            Удалить
          </n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal
      v-model:show="deleteArtifactOpen"
      preset="card"
      title="Удалить файл?"
      style="width: 420px;"
    >
      <p>{{ deleteArtifactTarget?.filename }}</p>
      <template #footer>
        <n-space justify="end">
          <n-button :disabled="deleteArtifactLoading" @click="deleteArtifactOpen = false">
            Отмена
          </n-button>
          <n-button type="error" :loading="deleteArtifactLoading" @click="submitDeleteArtifact">
            Удалить
          </n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<style scoped>
.artifacts-section {
  margin-top: 32px;
}

.artifacts-title {
  margin: 0 0 10px;
  padding-left: 4px;
}

.artifact-upload {
  padding-left: 4px;
}
</style>
