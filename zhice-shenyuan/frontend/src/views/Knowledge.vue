<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type {
  KnowledgeItemOut,
  KnowledgeLearnOut,
  KnowledgeSearchHit,
  KnowledgeStats,
} from '@/types/api'
import {
  createKnowledge,
  deleteKnowledge,
  getKnowledgeCategories,
  getKnowledgeCategoryStats,
  getKnowledgeCount,
  learnKnowledge,
  listKnowledge,
  searchKnowledge,
  updateKnowledge,
} from '@/api'
import { toLocalDate } from '@/utils/datetime'

// ===== 概览统计 =====
const total = ref(0)
const categoryStats = ref<KnowledgeStats[]>([])
const categories = ref<string[]>([])
const sourceCount = computed(() => {
  const bySource: Record<string, number> = {}
  items.value.forEach((it) => {
    bySource[it.source] = (bySource[it.source] || 0) + 1
  })
  return bySource
})

// ===== 列表 =====
const items = ref<KnowledgeItemOut[]>([])
const loading = ref(false)
const keyword = ref('')
const filterCategory = ref('')
const page = ref(1)
const size = ref(20)

const SOURCE_LABELS: Record<string, { text: string; type: string }> = {
  learned: { text: '自学习', type: 'success' },
  manual: { text: '手工维护', type: 'primary' },
}

async function loadStats() {
  try {
    const [c, stats] = await Promise.all([
      getKnowledgeCount(),
      getKnowledgeCategoryStats(),
    ])
    total.value = c.total
    categoryStats.value = stats
  } catch {
    // 忽略统计失败
  }
}

async function loadCategories() {
  try {
    categories.value = await getKnowledgeCategories()
  } catch {
    categories.value = []
  }
}

async function loadItems() {
  loading.value = true
  try {
    items.value = await listKnowledge({
      category: filterCategory.value || undefined,
      keyword: keyword.value.trim() || undefined,
      page: page.value,
      size: size.value,
    })
  } catch {
    items.value = []
  } finally {
    loading.value = false
  }
}

async function refresh() {
  await Promise.all([loadStats(), loadItems()])
}

// ===== 新建 / 编辑 =====
const dialogVisible = ref(false)
const dialogMode = ref<'create' | 'edit'>('create')
const dialogLoading = ref(false)
const formRef = ref()
const form = reactive({
  id: '',
  title: '',
  category: '',
  content: '',
  source_ref: '',
})

const dialogTitle = computed(() =>
  dialogMode.value === 'create' ? '新建知识条目' : '编辑知识条目',
)

function openCreate() {
  dialogMode.value = 'create'
  Object.assign(form, {
    id: '',
    title: '',
    category: categories.value[0] || '',
    content: '',
    source_ref: '',
  })
  dialogVisible.value = true
}

function openEdit(item: KnowledgeItemOut) {
  dialogMode.value = 'edit'
  Object.assign(form, {
    id: item.id,
    title: item.title || '',
    category: item.category || '',
    content: item.content,
    source_ref: item.source_ref || '',
  })
  dialogVisible.value = true
}

async function submitForm() {
  if (!form.title.trim() && !form.content.trim()) {
    ElMessage.warning('请输入标题或内容')
    return
  }
  dialogLoading.value = true
  try {
    if (dialogMode.value === 'create') {
      await createKnowledge({
        title: form.title.trim(),
        category: form.category || undefined,
        content: form.content,
        source_ref: form.source_ref.trim() || undefined,
      })
      ElMessage.success('知识条目已创建')
    } else {
      await updateKnowledge(form.id, {
        title: form.title.trim(),
        category: form.category || undefined,
        content: form.content,
        source_ref: form.source_ref.trim() || undefined,
      })
      ElMessage.success('知识条目已更新')
    }
    dialogVisible.value = false
    await refresh()
  } catch {
    // 错误已由 http 拦截器提示
  } finally {
    dialogLoading.value = false
  }
}

async function handleDelete(item: KnowledgeItemOut) {
  try {
    await ElMessageBox.confirm(
      `确定删除知识条目「${item.title || item.content.slice(0, 30)}」吗？删除后不可恢复。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await deleteKnowledge(item.id)
    ElMessage.success('已删除')
    await refresh()
  } catch {
    // 错误已由 http 拦截器提示
  }
}

// ===== 自学习入库 =====
const learnVisible = ref(false)
const learnLoading = ref(false)
const learnForm = reactive({
  title: '',
  category: '',
  content: '',
  source_ref: '',
})
const learnResult = ref<KnowledgeLearnOut | null>(null)

function openLearn() {
  Object.assign(learnForm, { title: '', category: '', content: '', source_ref: '' })
  learnResult.value = null
  learnVisible.value = true
}

async function submitLearn() {
  if (!learnForm.content.trim()) {
    ElMessage.warning('请输入要自学习的内容')
    return
  }
  learnLoading.value = true
  try {
    learnResult.value = await learnKnowledge({
      title: learnForm.title.trim() || undefined,
      category: learnForm.category || undefined,
      content: learnForm.content,
      source_ref: learnForm.source_ref.trim() || undefined,
    })
    const r = learnResult.value
    if (r.added) {
      ElMessage.success(`已入库：分类「${r.category}」，当前共 ${r.total} 条`)
    } else {
      ElMessage.warning(r.detail || '该内容与库中已有条目重复，未入库')
    }
    await refresh()
  } catch {
    // 错误已由 http 拦截器提示
  } finally {
    learnLoading.value = false
  }
}

// ===== 向量检索 =====
const searchVisible = ref(false)
const searchLoading = ref(false)
const searchQuery = ref('')
const searchHits = ref<KnowledgeSearchHit[]>([])

async function runSearch() {
  if (!searchQuery.value.trim()) return
  searchLoading.value = true
  try {
    searchHits.value = await searchKnowledge(searchQuery.value.trim(), 5)
  } catch {
    searchHits.value = []
  } finally {
    searchLoading.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadCategories(), loadStats(), loadItems()])
})
</script>

<template>
  <DefaultLayout>
    <div class="knowledge-page">
    <!-- 概览 -->
    <div class="stat-row">
      <div class="stat-card">
        <div class="stat-label">知识条目总数</div>
        <div class="stat-value">{{ total }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">自学习入库</div>
        <div class="stat-value">{{ sourceCount.learned || 0 }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">手工维护</div>
        <div class="stat-value">{{ sourceCount.manual || 0 }}</div>
      </div>
      <div class="stat-card stat-wide">
        <div class="stat-label">分类分布</div>
        <div class="category-chips">
          <template v-if="categoryStats.length">
            <el-tag
              v-for="s in categoryStats"
              :key="s.category"
              size="small"
              effect="plain"
              class="cat-chip"
            >
              {{ s.category }} · {{ s.count }}
            </el-tag>
          </template>
          <span v-else class="empty-text">暂无分类数据</span>
        </div>
      </div>
    </div>

    <!-- 工具栏 -->
    <div class="toolbar">
      <el-input
        v-model="keyword"
        placeholder="搜索标题 / 内容关键词"
        clearable
        class="toolbar-search"
        @keyup.enter="loadItems"
        @clear="loadItems"
      >
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
      <el-select
        v-model="filterCategory"
        placeholder="按分类筛选"
        clearable
        class="toolbar-select"
        @change="loadItems"
      >
        <el-option
          v-for="c in categories"
          :key="c"
          :label="c"
          :value="c"
        />
      </el-select>
      <el-button type="primary" plain @click="loadItems">查询</el-button>
      <el-button @click="openLearn">
        <el-icon><MagicStick /></el-icon>自学习入库
      </el-button>
      <el-button @click="searchVisible = true">
        <el-icon><Search /></el-icon>向量检索
      </el-button>
      <div class="toolbar-right">
        <el-button type="primary" @click="openCreate">
          <el-icon><Plus /></el-icon>新建知识
        </el-button>
      </div>
    </div>

    <!-- 列表 -->
    <el-table
      v-loading="loading"
      :data="items"
      class="kb-table"
      :empty-text="'暂无知识条目'"
    >
      <el-table-column prop="category" label="分类" width="130">
        <template #default="{ row }">
          <el-tag size="small" effect="light">{{ row.category || '未分类' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="title" label="标题" width="200" show-overflow-tooltip />
      <el-table-column prop="content" label="内容" min-width="280" show-overflow-tooltip />
      <el-table-column prop="source" label="来源" width="100">
        <template #default="{ row }">
          <el-tag
            size="small"
            :type="(SOURCE_LABELS[row.source]?.type as any) || 'info'"
            effect="plain"
          >
            {{ SOURCE_LABELS[row.source]?.text || row.source }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="更新时间" width="170">
        <template #default="{ row }">
          {{ toLocalDate(row.updated_at).toLocaleString() }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 新建 / 编辑弹窗 -->
    <el-dialog
      v-model="dialogVisible"
      :title="dialogTitle"
      width="640px"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" label-width="80px">
        <el-form-item label="标题">
          <el-input v-model="form.title" placeholder="知识条目标题（可留空）" maxlength="200" />
        </el-form-item>
        <el-form-item label="分类">
          <el-select v-model="form.category" placeholder="选择分类" allow-create filterable>
            <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item label="内容">
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="6"
            placeholder="请输入知识内容"
          />
        </el-form-item>
        <el-form-item label="来源出处">
          <el-input
            v-model="form.source_ref"
            placeholder="文献/DOI/链接等出处（可选）"
            maxlength="512"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="dialogLoading" @click="submitForm">
          保存
        </el-button>
      </template>
    </el-dialog>

    <!-- 自学习入库弹窗 -->
    <el-dialog v-model="learnVisible" title="RAG 自学习入库" width="640px" destroy-on-close>
      <el-form :model="learnForm" label-width="80px">
        <el-form-item label="内容">
          <el-input
            v-model="learnForm.content"
            type="textarea"
            :rows="6"
            placeholder="粘贴一段从文献/检索中获得的文本，系统将自动分类并去重入库"
          />
        </el-form-item>
        <el-form-item label="标题">
          <el-input v-model="learnForm.title" placeholder="可选" maxlength="200" />
        </el-form-item>
        <el-form-item label="分类">
          <el-select
            v-model="learnForm.category"
            placeholder="留空则自动分类"
            clearable
            allow-create
            filterable
          >
            <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item label="来源出处">
          <el-input v-model="learnForm.source_ref" placeholder="可选" maxlength="512" />
        </el-form-item>
      </el-form>

      <div v-if="learnResult" class="learn-result" :class="learnResult.added ? 'ok' : 'dup'">
        <el-icon>
          <CircleCheck v-if="learnResult.added" />
          <Warning v-else />
        </el-icon>
        <div>
          <div class="learn-result-title">
            {{ learnResult.added ? '已入库' : '未入库' }} · 分类：{{ learnResult.category }}
          </div>
          <div class="learn-result-detail">
            {{ learnResult.detail }}
            <template v-if="learnResult.score !== null">
              ，相似度 {{ (learnResult.score * 100).toFixed(1) }}%
            </template>
            ，当前共 {{ learnResult.total }} 条
          </div>
        </div>
      </div>

      <template #footer>
        <el-button @click="learnVisible = false">关闭</el-button>
        <el-button type="success" :loading="learnLoading" @click="submitLearn">
          执行自学习
        </el-button>
      </template>
    </el-dialog>

    <!-- 向量检索弹窗 -->
    <el-dialog v-model="searchVisible" title="知识库向量检索" width="640px" destroy-on-close>
      <div class="search-box">
        <el-input
          v-model="searchQuery"
          placeholder="输入检索问题，如：如何识别深部碳酸盐岩储层？"
          @keyup.enter="runSearch"
        >
          <template #append>
            <el-button :loading="searchLoading" @click="runSearch">检索</el-button>
          </template>
        </el-input>
      </div>
      <div v-if="searchHits.length" class="search-results">
        <div v-for="(hit, i) in searchHits" :key="hit.id" class="search-hit">
          <div class="hit-head">
            <span class="hit-rank">#{{ i + 1 }}</span>
            <el-tag size="small" effect="light">{{ hit.category }}</el-tag>
            <span class="hit-score">{{ (hit.score * 100).toFixed(1) }}% 相似</span>
          </div>
          <div class="hit-title">{{ hit.title || '（无标题）' }}</div>
          <div class="hit-content">{{ hit.content }}</div>
        </div>
      </div>
      <el-empty
        v-else-if="!searchLoading && searchQuery.trim()"
        description="无检索结果"
        :image-size="60"
      />
      <template #footer>
        <el-button @click="searchVisible = false">关闭</el-button>
      </template>
    </el-dialog>
    </div>
  </DefaultLayout>
</template>

<style scoped>
.knowledge-page {
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.stat-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}
.stat-card {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 12px;
  padding: 16px 20px;
}
.stat-wide {
  grid-column: span 1;
}
.stat-label {
  font-size: 13px;
  color: var(--zs-text-secondary);
  margin-bottom: 8px;
}
.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: var(--zs-primary);
}
.category-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
}
.cat-chip {
  border-radius: 10px;
}
.empty-text {
  font-size: 13px;
  color: var(--zs-text-secondary);
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 12px;
  padding: 12px 16px;
}
.toolbar-search {
  width: 260px;
}
.toolbar-select {
  width: 180px;
}
.toolbar-right {
  margin-left: auto;
}
.kb-table {
  background: #fff;
  border: 1px solid var(--zs-border);
  border-radius: 12px;
}
.learn-result {
  margin-top: 8px;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 8px;
  font-size: 13px;
}
.learn-result.ok {
  background: #f0f9eb;
  color: #529b2e;
}
.learn-result.dup {
  background: #fdf6ec;
  color: #b88230;
}
.learn-result-title {
  font-weight: 600;
  margin-bottom: 2px;
}
.learn-result-detail {
  opacity: 0.9;
}
.search-box {
  margin-bottom: 12px;
}
.search-results {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 50vh;
  overflow: auto;
}
.search-hit {
  border: 1px solid var(--zs-border);
  border-radius: 10px;
  padding: 12px 14px;
}
.hit-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.hit-rank {
  font-weight: 700;
  color: var(--zs-primary);
}
.hit-score {
  margin-left: auto;
  font-size: 12px;
  color: var(--zs-text-secondary);
}
.hit-title {
  font-weight: 600;
  margin-bottom: 4px;
}
.hit-content {
  font-size: 13px;
  color: var(--zs-text-secondary);
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
