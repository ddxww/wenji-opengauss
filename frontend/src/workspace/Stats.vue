<script setup>
import { computed, onMounted, ref } from 'vue'
import { wenjiApi } from '../api/api.js'
import Icon from '../components/Icon.vue'
import LoadState from '../components/LoadState.vue'
import { message } from './data.js'

const emit = defineEmits(['navigate', 'history', 'all-prompts'])
const loading = ref(true)
const data = ref({})
const errors = ref({})
const overview = computed(() => data.value.overview)
const metrics = [
  ['提示词总数', 'prompt_count', 'grid'],
  ['历史版本总数', 'version_count', 'file'],
  ['累计迭代次数', 'iteration_count', 'spark'],
  ['生成记录总数', 'result_count', 'chart'],
]
const panels = [
  ['categories', '分类分布', '各分类下的有效提示词', 'category_name'],
  ['tags', '标签排行', '使用次数 TOP 10', 'tag_name'],
]
const coverage = computed(() => overview.value?.coverage_percent ?? 0)
const models = computed(() => data.value.models?.items ?? [])
const maxModel = computed(() => Math.max(1, ...models.value.map(item => item.result_count)))

function bars(key) {
  const rows = data.value[key]?.items ?? []
  const max = Math.max(1, ...rows.map(item => item.prompt_count))
  return rows.map(item => ({ ...item, width: item.prompt_count / max * 100 + '%' }))
}

async function load() {
  loading.value = true
  errors.value = {}
  const requests = {
    overview: wenjiApi.statsOverview,
    categories: wenjiApi.statsCategories,
    tags: wenjiApi.statsTags,
    models: wenjiApi.statsModels,
    iterations: wenjiApi.statsIterations,
  }
  try {
    await Promise.all(Object.entries(requests).map(async ([key, request]) => {
      try {
        data.value[key] = await request()
      } catch (failure) {
        delete data.value[key]
        errors.value[key] = message(failure)
      }
    }))
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <header class="page-header"><div><h1>数据统计</h1><p class="subtitle">了解提示词资产、版本迭代与生成结果的积累情况。</p></div><span class="header-note"><Icon name="clock" :size="15" />数据实时更新</span></header>
  <LoadState :loading="loading" :error="errors.overview" @retry="load">
    <section class="metric-grid">
      <article v-for="[label, key, icon] in metrics" :key="key" class="metric-card"><div class="metric-icon"><Icon :name="icon" /></div><span>{{ label }}</span><strong>{{ overview?.[key] ?? '—' }}</strong></article>
    </section>
  </LoadState>
  <template v-if="!loading">
    <section class="stats-grid">
      <article class="stat-panel coverage-panel">
        <div class="panel-heading"><div><h2>生成记录覆盖率</h2><p>已有记录的提示词占比</p></div><details class="dropdown-wrap ui-menu"><summary aria-label="生成记录覆盖率选项"><Icon name="more" /></summary><div class="dropdown"><button @click="emit('all-prompts')">查看全部提示词</button></div></details></div>
        <LoadState :error="errors.overview" @retry="load">
          <div class="coverage-content"><div class="donut" :style="{ background: 'conic-gradient(#7d9bc1 0 ' + coverage + '%, #e9edf1 ' + coverage + '% 100%)' }"><div><strong>{{ overview?.coverage_percent == null ? '—' : coverage + '%' }}</strong><span>{{ overview?.covered_prompt_count ?? 0 }} / {{ overview?.prompt_count ?? 0 }}</span></div></div><div class="legend"><p><i class="blue"></i><span>已有生成记录</span><b>{{ overview?.covered_prompt_count }}</b></p><p><i></i><span>暂无生成记录</span><b>{{ overview?.uncovered_prompt_count }}</b></p></div></div>
        </LoadState>
      </article>
      <article v-for="[key, title, subtitle, name] in panels.slice(0, 1)" :key="key" class="stat-panel">
        <div class="panel-heading"><div><h2>{{ title }}</h2><p>{{ subtitle }}</p></div></div>
        <LoadState :error="errors[key]" :empty="!bars(key).length ? '暂无统计数据。' : ''" @retry="load"><div class="bar-chart"><div v-for="item in bars(key)" :key="item[name]"><span>{{ item[name] }}</span><div><i :style="{ width: item.width }"></i></div><b>{{ item.prompt_count }}</b></div></div></LoadState>
      </article>
      <article class="stat-panel wide model-distribution">
        <div class="panel-heading"><div><h2>模型生成记录分布</h2><p>不同 AI 模型对应的记录数量</p></div><button class="panel-link" @click="emit('navigate', '/records')">查看记录</button></div>
        <LoadState :error="errors.models" :empty="!models.length ? '暂无模型数据。' : ''" @retry="load">
          <div class="column-chart">
            <div v-for="item in models" :key="item.model_id" class="model-column">
              <div class="column-track" :style="{ '--bar-ratio': item.result_count / maxModel * 0.9 }">
                <b>{{ item.result_count }}</b>
                <i aria-hidden="true"></i>
              </div>
              <span>{{ item.model_name }}</span>
            </div>
          </div>
        </LoadState>
      </article>
      <article class="stat-panel rank-panel">
        <div class="panel-heading"><div><h2>提示词迭代排行</h2><p>迭代次数 TOP 5</p></div></div>
        <LoadState :error="errors.iterations" :empty="!data.iterations?.items.length ? '暂无迭代记录。' : ''" @retry="load"><button v-for="(item, i) in data.iterations?.items" :key="item.prompt_id" @click="emit('history', item.prompt_id)"><em>{{ i + 1 }}</em><span>{{ item.title }}<small>当前 V{{ item.current_version_no }}</small></span><b>{{ item.iteration_count }} 次</b></button></LoadState>
      </article>
      <article v-for="[key, title, subtitle, name] in panels.slice(1)" :key="key" class="stat-panel">
        <div class="panel-heading"><div><h2>{{ title }}</h2><p>{{ subtitle }}</p></div></div>
        <LoadState :error="errors[key]" :empty="!bars(key).length ? '暂无统计数据。' : ''" @retry="load"><div class="bar-chart"><div v-for="item in bars(key)" :key="item[name]"><span>{{ item[name] }}</span><div><i :style="{ width: item.width }"></i></div><b>{{ item.prompt_count }}</b></div></div></LoadState>
      </article>
    </section>
  </template>
</template>

<style scoped>
.model-distribution {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.column-chart {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  align-content: center;
  justify-content: center;
  gap: 18px 15px;
}

.model-column {
  display: grid;
  flex: 1 1 4.5rem;
  min-inline-size: 0;
  justify-items: center;
  align-content: start;
  gap: 11px;
  text-align: center;
}

.column-track {
  display: grid;
  grid-template-rows: minmax(0, 1fr) auto calc((100% - 1lh) * var(--bar-ratio));
  inline-size: min(46px, 75%);
  block-size: clamp(8rem, 20vh, 190px);
  background: #f0f2f4;
  border-radius: 12px 12px 6px 6px;
  font-size: var(--type-meta-size);
  line-height: var(--type-meta-line);
}

.column-track b {
  grid-row: 2;
  color: #5b6674;
}

.column-track i {
  grid-row: 3;
  background: linear-gradient(#9eb6d4, #7897bd);
  border-radius: inherit;
}

.model-column > span {
  max-inline-size: 100%;
  color: #858a92;
  overflow-wrap: anywhere;
}
</style>
