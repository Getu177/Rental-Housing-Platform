<!-- 首页统一搜索框：标语 + 搜索/AI对话 Tab + 搜索栏 + 建议下拉 + 快捷标签 -->
<template>
  <div class="home-search-box">
    <!-- 标语 -->
    <h1 class="hero-slogan">在学校附近，<span>找到新家</span></h1>

    <!-- 模式切换 Tab -->
    <div class="search-tabs">
      <button
        :class="['tab-btn', { active: activeTab === 'search' }]"
        @click="switchTab('search')"
      >
        <el-icon :size="16"><Search /></el-icon>
        <span>按学校找房</span>
      </button>
      <button
        :class="['tab-btn', { active: activeTab === 'ai' }]"
        @click="switchTab('ai')"
      >
        <el-icon :size="16"><ChatDotRound /></el-icon>
        <span>AI 帮我找</span>
      </button>
    </div>

    <!-- 统一搜索栏 -->
    <div class="search-bar-wrapper">
      <!-- ═══ 搜索模式：带建议下拉 ═══ -->
      <template v-if="activeTab === 'search'">
        <el-input
          ref="searchInputRef"
          v-model="query"
          :placeholder="searchPlaceholder" aria-label="搜索学校、城市或区域"
          :prefix-icon="Search"
          size="large"
          class="unified-input"
          @focus="onSearchFocus"
          @blur="onSearchBlur"
          @input="onSearchInput"
          @keyup.enter="handleSearchSubmit"
          @keydown.esc="showSuggestions = false"
        >
          <template #suffix>
            <el-button
              type="primary"
              @click="query.trim() ? handleSearchSubmit() : searchInputRef?.focus()"
              class="search-submit-btn"
              aria-label="搜索"
            >找房 <span aria-hidden="true">→</span></el-button>
          </template>
        </el-input>
        <!-- 建议下拉 -->
        <transition name="slide-down">
          <div v-if="showSuggestions" class="suggestions-panel">
            <!-- 加载中 -->
            <div v-if="suggestionsLoading" class="suggestions-loading">
              <el-icon class="is-loading"><Loading /></el-icon>
              <span>搜索中...</span>
            </div>

            <template v-else>
              <!-- 无输入：热门展示（含国家 Tab） -->
              <template v-if="!query.trim()">
                <!-- 国家 Tab -->
                <div class="suggestions-tabs">
                  <span
                    v-for="ct in countryTabs"
                    :key="ct.key"
                    :class="['suggestions-tab', { active: popularCountry === ct.key }]"
                    @mousedown.prevent="popularCountry = ct.key"
                  >{{ ct.label }}</span>
                </div>

                <!-- 热门城市（非 SG 时展示） -->
                <div v-if="popularCountry !== 'SG' && filteredCities.length > 0" class="suggestion-section">
                  <div class="section-title">城市</div>
                  <div class="suggestion-grid">
                    <div
                      v-for="city in filteredCities"
                      :key="'pop-city-' + city.name + city.country"
                      class="suggestion-card"
                      @mousedown.prevent="selectPopularCity(city)"
                    >
                      <span class="card-name">{{ cityLabel(city) }}</span>
                      <span class="card-sub">{{ city.count }} 个户型</span>
                    </div>
                  </div>
                </div>

                <!-- 热门大学 -->
                <div class="suggestion-section">
                  <div class="section-title">大学</div>
                  <div class="suggestion-grid school-grid">
                    <div
                      v-for="uni in filteredUniversities"
                      :key="'pop-uni-' + uni.id"
                      class="suggestion-card"
                      @mousedown.prevent="selectPopularUniversity(uni)"
                    >
                      <span class="card-name">{{ popularUniDisplay(uni) }}</span>
                      <span class="card-sub">{{ uni.city || '' }}</span>
                    </div>
                  </div>
                  <div v-if="filteredUniversities.length === 0" class="suggestions-empty">
                    暂无数据
                  </div>
                </div>
              </template>

              <!-- 有输入：匹配结果 -->
              <template v-else>
                <!-- 匹配大学 -->
                <div v-if="matchingUniversities.length > 0" class="suggestion-section">
                  <div class="section-title">匹配大学</div>
                  <div class="suggestion-grid school-grid">
                    <div
                      v-for="uni in matchingUniversities"
                      :key="'match-uni-' + (uni.id || uni.name)"
                      class="suggestion-card"
                      @mousedown.prevent="selectUniversity(uni)"
                    >
                      <span class="card-name">{{ uni.name_cn || uni.name }}</span>
                      <span class="card-sub">{{ uni.city || '' }}</span>
                    </div>
                  </div>
                </div>

                <!-- 匹配城市 -->
                <div v-if="matchingCities.length > 0" class="suggestion-section">
                  <div class="section-title">匹配城市</div>
                  <div class="suggestion-grid">
                    <div
                      v-for="city in matchingCities"
                      :key="'match-city-' + city.name + city.country"
                      class="suggestion-card"
                      @mousedown.prevent="selectMatchingCity(city)"
                    >
                      <span class="card-name">{{ cityLabel(city) }}</span>
                      <span class="card-sub">{{ city.count }} 个户型</span>
                    </div>
                  </div>
                </div>

                <!-- 匹配房源 -->
                <div v-if="matchingProperties.length > 0" class="suggestion-section">
                  <div class="section-title">匹配房源</div>
                  <div class="suggestion-grid">
                    <div
                      v-for="prop in matchingProperties"
                      :key="'match-prop-' + prop.id"
                      class="suggestion-card"
                      @mousedown.prevent="selectProperty(prop)"
                    >
                      <span class="card-name">{{ prop.title }}</span>
                      <span class="card-sub">{{ prop.district || '' }}</span>
                    </div>
                  </div>
                </div>

                <!-- 无结果 -->
                <div v-if="!hasAnySuggestions" class="suggestions-empty">
                  未找到匹配的学校或地区
                </div>
              </template>
            </template>
          </div>
        </transition>
      </template>

      <!-- ═══ AI对话模式：内嵌发送按钮 ═══ -->
      <template v-else>
        <el-input
          v-model="query"
          :placeholder="aiPlaceholder" aria-label="告诉 AI 你的找房需求"
          size="large"
          class="unified-input ai-input"
          :disabled="aiLoading"
          @keyup.enter="handleAiSearch"
        >
          <template #prefix>
            <el-icon><ChatDotRound /></el-icon>
          </template>
          <template #suffix>
            <el-button
              type="primary"
              :loading="aiLoading"
              :disabled="!query.trim()"
              @click="handleAiSearch"
              class="send-btn"
              aria-label="发送AI查询"
            >
              <el-icon :size="18"><Promotion /></el-icon>
            </el-button>
          </template>
        </el-input>
      </template>
    </div>

    <!-- 快捷标签 -->
    <div class="hero-tags" aria-label="快捷选校">
      <button
        v-for="tag in quickTags"
        :key="tag.uni?.id ?? tag.name"
        :title="tag.name"
        @click="handleTagClick(tag.name, tag.uni)"
        class="quick-tag"
      >{{ tag.name }}</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { Search, ChatDotRound, Promotion, Loading } from '@element-plus/icons-vue'
import api from '@/services/api'
import { propertyService } from '@/services/property'
import { normalSearchQuery } from '@/utils/normalSearch'

// ── 类型 ─────────────────────────────────

type SearchTab = 'search' | 'ai'

interface SuggestionCity {
  type: string
  name: string
  country: string
  count: number
  query: { city: string; country: string }
}

interface SuggestionUniversity {
  type: string
  id: number
  name: string
  name_cn?: string | null
  abbreviation?: string | null
  city?: string | null
  country?: string | null
}

interface SuggestionProperty {
  type: string
  id: number
  title: string
  district: string
  price_monthly: number | null
  currency?: string
}

interface PopularUniversity {
  id: number
  name: string
  name_cn?: string | null
  abbreviation?: string | null
  city?: string | null
  country?: string | null
}

// ── 路由 ─────────────────────────────────

const router = useRouter()

// ── 模式 ─────────────────────────────────

const activeTab = ref<SearchTab>('search')

function switchTab(tab: SearchTab) {
  activeTab.value = tab
  showSuggestions.value = false
  // 保留已输入的文本
}

// ── 输入 ─────────────────────────────────

const query = ref('')
const searchPlaceholder = '输入学校、城市或区域'
const aiPlaceholder = '例如 NUS 附近，月租 3000 新币以内'
const aiLoading = ref(false)

// ── 快捷标签 ─────────────────────────────

const quickTags = computed(() => {
  const schools = popularUniversities.value.slice(0, 4)
  return schools.length
    ? schools.map(uni => ({ name: uni.name_cn || uni.abbreviation || uni.name, uni }))
    : ['新加坡国立大学', '伦敦大学学院', '帝国理工大学', '南洋理工大学'].map(name => ({ name, uni: undefined }))
})

function handleTagClick(tag: string, uni?: PopularUniversity) {
  query.value = tag
  if (activeTab.value === 'ai') {
    handleAiSearch()
  } else if (uni) {
    selectPopularUniversity(uni)
  } else {
    handleSearchSubmit()
  }
}

// ── AI 模式 ──────────────────────────────

function handleAiSearch() {
  const q = query.value.trim()
  if (!q || aiLoading.value) return
  aiLoading.value = true
  router.push({ path: '/ai-search', query: { q } })
  // loading 状态随页面跳转自然解除
}

// ── 搜索模式 ─────────────────────────────

function searchGo(params: Record<string, string>, searchText: string) {
  router.push({ name: 'search', query: normalSearchQuery(params, searchText) })
}

async function handleSearchSubmit() {
  const q = query.value.trim()
  if (!q) return
  showSuggestions.value = false
  if (debounceTimer) clearTimeout(debounceTimer)

  // ── 优先使用下拉栏已加载的匹配数据（已走 ILIKE + aliases 模糊匹配）──
  const useCached = matchesFor === q
  const firstUni = useCached && matchingUniversities.value[0]
  if (firstUni) {
    const name = firstUni.name_cn || firstUni.name
    // 大学匹配 → 用大学名搜（不用原始输入，避免"UCL"搜不到公寓名）
    searchGo({ uni_id: String(firstUni.id), radius: '5', uni_name: name }, q)
    return
  }
  const firstCity = useCached && matchingCities.value[0]
  if (firstCity) {
    searchGo({ city: firstCity.name, country: firstCity.country, q }, q)
    return
  }
  const firstProp = useCached && matchingProperties.value[0]
  if (firstProp) {
    router.push({ name: 'building-detail', params: { id: firstProp.id } })
    return
  }

  // ── 下拉栏未加载（快速输入未等 debounce）→ 实时查一次 ──
  try {
    const resp = await api.get('/search/suggestions', { params: { q, limit: 3 } })
    if (query.value.trim() !== q || activeTab.value !== 'search') return
    const data = resp.data

    const uni = (data.matching_universities || [])[0]
    if (uni) {
      const name = uni.name_cn || uni.name
      searchGo({ uni_id: String(uni.id), radius: '5', uni_name: name }, q)
      return
    }
    const city = (data.matching_cities || [])[0]
    if (city) {
      searchGo({ city: city.name, country: city.country, q }, q)
      return
    }
    const prop = (data.matching_properties || [])[0]
    if (prop) {
      router.push({ name: 'building-detail', params: { id: prop.id } })
      return
    }
  } catch { /* 网络失败，继续尝试地理编码 */ }

  // ── 兜底：外部地理编码 ──
  try {
    const geo = await propertyService.geocodeAddress(q)
    if (query.value.trim() !== q || activeTab.value !== 'search') return
    if (geo.latitude && geo.longitude) {
      const sq: Record<string, string> = {
        q, lat: String(geo.latitude), lng: String(geo.longitude), radius: '5',
      }
      if (geo.city) sq.geo_city = geo.city
      if (geo.district) sq.geo_district = geo.district
      searchGo(sq, q)
      return
    }
  } catch { /* 地理编码也失败 */ }

  // ── 最终兜底：纯文本搜索 ──
  if (query.value.trim() === q && activeTab.value === 'search') searchGo({ q }, q)
}

// ── 建议下拉状态 ─────────────────────────

const searchInputRef = ref()
const showSuggestions = ref(false)
const suggestionsLoading = ref(false)
const matchingCities = ref<SuggestionCity[]>([])
const matchingUniversities = ref<SuggestionUniversity[]>([])
const matchingProperties = ref<SuggestionProperty[]>([])
const popularCities = ref<SuggestionCity[]>([])
const popularUniversities = ref<PopularUniversity[]>([])

let debounceTimer: ReturnType<typeof setTimeout> | null = null
let blurTimer: ReturnType<typeof setTimeout> | null = null

const hasAnySuggestions = computed(() =>
  matchingUniversities.value.length > 0 ||
  matchingCities.value.length > 0 ||
  matchingProperties.value.length > 0
)

// ── 国家 Tab ─────────────────────────────

const countryTabs = [
  { key: 'all', label: '全部' },
  { key: 'SG', label: '新加坡' },
  { key: 'GB', label: '英国' },
] as const
const popularCountry = ref<string>('all')

const filteredCities = computed(() => {
  const cities = popularCities.value
  if (popularCountry.value === 'all') return cities
  return cities.filter(c => (c.country || '').toUpperCase() === popularCountry.value)
})

const filteredUniversities = computed(() => {
  const unis = popularUniversities.value
  if (popularCountry.value === 'all') return unis
  return unis.filter(u => (u.country || '').toUpperCase() === popularCountry.value)
})

// ── 建议数据获取 ─────────────────────────

let matchesFor = ''
let requestId = 0
async function fetchSuggestions(q = '') {
  const id = ++requestId
  suggestionsLoading.value = true
  try {
    const params: Record<string, string | number> = { limit: 30 }
    if (q?.trim()) params.q = q.trim()
    const resp = await api.get('/search/suggestions', { params })
    if (id !== requestId || query.value.trim() !== q.trim()) return
    matchesFor = q.trim()
    const data = resp.data

    if (q?.trim()) {
      matchingCities.value = data.matching_cities || []
      matchingUniversities.value = data.matching_universities || []
      matchingProperties.value = data.matching_properties || []
    } else {
      matchingCities.value = []
      matchingUniversities.value = []
      matchingProperties.value = []
      popularCities.value = (data.popular_cities || []).filter((c: any) => c.name)
      popularUniversities.value = data.popular_universities || []
    }
  } catch {
    if (id !== requestId) return
    matchesFor = ''
    matchingCities.value = []
    matchingUniversities.value = []
    matchingProperties.value = []
    popularCities.value = []
  } finally {
    if (id === requestId && q.trim() === query.value.trim()) suggestionsLoading.value = false
  }
}

// ── 输入处理（防抖 300ms）─────────────────

function onSearchInput() {
  showSuggestions.value = true
  suggestionsLoading.value = true
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    fetchSuggestions(query.value)
  }, 300)
}

function onSearchFocus() {
  if (blurTimer) clearTimeout(blurTimer)
  showSuggestions.value = true
  fetchSuggestions(query.value)
}

function onSearchBlur() {
  // 延迟关闭，让 mousedown 有时间触发
  blurTimer = setTimeout(() => {
    showSuggestions.value = false
  }, 200)
}

// ── 选择处理 ─────────────────────────────

/** 去掉 API 返回 district 中的 "国家-" 前缀 */
function cityLabel(city: SuggestionCity): string {
  const name = city.name || ''
  const idx = name.indexOf('-')
  return idx > -1 ? name.slice(idx + 1) : name
}

function popularUniDisplay(uni: PopularUniversity): string {
  if (uni.name_cn) return uni.abbreviation ? `${uni.name_cn} (${uni.abbreviation})` : uni.name_cn
  return uni.abbreviation || uni.name
}

function selectPopularCity(city: SuggestionCity) {
  showSuggestions.value = false
  const label = cityLabel(city)
  query.value = label
  searchGo({ city: city.name, country: city.country }, label)
}

function selectMatchingCity(city: SuggestionCity) {
  showSuggestions.value = false
  const label = cityLabel(city)
  query.value = label
  searchGo({ city: city.name, country: city.country }, label)
}

function selectPopularUniversity(uni: PopularUniversity | SuggestionUniversity) {
  showSuggestions.value = false
  const name = uni.name_cn || uni.name
  query.value = name
  searchGo({ uni_id: String(uni.id), radius: '5', uni_name: name }, name)
}

function selectUniversity(uni: SuggestionUniversity) {
  selectPopularUniversity(uni)
}

function selectProperty(prop: SuggestionProperty) {
  showSuggestions.value = false
  router.push({ name: 'building-detail', params: { id: prop.id } })
}

// ── 点击外部关闭 ─────────────────────────

function handleClickOutside(event: MouseEvent) {
  const target = event.target as HTMLElement
  // 检查点击是否在 search-bar-wrapper 内
  const wrapper = document.querySelector('.search-bar-wrapper')
  if (wrapper && !wrapper.contains(target)) {
    showSuggestions.value = false
  }
}

// ── 生命周期 ─────────────────────────────

onMounted(() => {
  // 预加载热门数据
  fetchSuggestions()
  document.addEventListener('mousedown', handleClickOutside)
})

onUnmounted(() => {
  document.removeEventListener('mousedown', handleClickOutside)
  if (debounceTimer) clearTimeout(debounceTimer)
  if (blurTimer) clearTimeout(blurTimer)
})
</script>

<style scoped>
.home-search-box { position: relative; width: 56%; max-width: 620px; }
.hero-slogan { margin: 0 0 30px; color: var(--text-primary); font-size: clamp(32px, 3.65vw, 48px); line-height: 1.28; font-weight: 750; }
.hero-slogan span { color: var(--primary); }
.search-tabs { display: flex; gap: 24px; margin-bottom: 12px; }
.tab-btn {
  font: inherit; cursor: pointer; padding: 6px 0 8px; font-size: 15px; font-weight: 500;
  display: inline-flex; align-items: center; gap: 6px; color: var(--text-secondary);
  background: none; border: none; border-bottom: 3px solid transparent;
}
.tab-btn.active { color: var(--primary-dark); border-color: var(--primary); font-weight: 700; }
.tab-btn:hover, .quick-tag:hover { color: var(--primary); }
.search-bar-wrapper { position: relative; }
.unified-input :deep(.el-input__wrapper) {
  height: 64px; background: #fff; border-radius: 14px !important;
  padding: 6px 8px 6px 19px; box-shadow: 0 8px 22px #16463712, 0 0 0 1px #143f3812;
}
.unified-input :deep(.el-input__wrapper.is-focus) { box-shadow: 0 0 0 2px var(--primary); }
.unified-input :deep(.el-input__inner) { font-size: 16px; color: var(--text-primary); }
.unified-input :deep(.el-input__inner::placeholder) { color: #68837b; }
.unified-input :deep(.el-input__prefix) { color: var(--primary); font-size: 19px; }
.search-submit-btn, .send-btn { height: 48px; padding: 0 24px; font-size: 16px; font-weight: 600; border-radius: 10px !important; }
.search-submit-btn span { margin-left: 6px; }
.hero-tags { display: flex; flex-wrap: wrap; gap: 0 17px; margin-top: 14px; }
.quick-tag { max-width: calc(25% - 13px); overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font: inherit; font-size: 13px; cursor: pointer; color: #395f54; border: none; background: none; padding: 7px 0; }
.quick-tag:hover { text-decoration: underline; }
.suggestions-panel {
  position: absolute;
  top: calc(100% + 10px);
  left: 0;
  right: 0;
  background: var(--bg-white, #fff);
  border: 1px solid var(--border-light, #ebeef5);
  border-radius: 16px;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.12);
  max-height: 480px;
  overflow-y: auto;
  z-index: 200;
  padding: 16px 20px;
  text-align: left;
}

.suggestions-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 32px 16px;
  color: var(--text-muted, #909399);
  font-size: 13px;
}

.suggestion-section {
  margin-bottom: 16px;
}

.suggestion-section:last-child {
  margin-bottom: 0;
}

.suggestion-section + .suggestion-section {
  border-top: 1px solid var(--border-light, #f0f0f0);
  padding-top: 16px;
}

.section-title {
  padding: 0 0 12px 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted, #909399);
  letter-spacing: 0.5px;
}

/* ── Grid 卡片布局 ── */

.suggestion-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
}

.suggestion-grid.school-grid {
  grid-template-columns: repeat(2, 1fr);
}

.suggestion-card {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  background: var(--bg, #fafafa);
  border: 1px solid transparent;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
}

.suggestion-card:hover {
  background: var(--primary-light, #ecf5ff);
  border-color: var(--primary, #ff6b35);
}

.suggestion-card .card-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary, #303133);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.suggestion-card .card-sub {
  font-size: 11px;
  color: var(--text-muted, #909399);
  flex-shrink: 0;
}

.suggestions-empty {
  padding: 32px 16px;
  text-align: center;
  color: var(--text-muted, #909399);
  font-size: 13px;
}

/* ── 建议面板内国家 Tab ── */

.suggestions-tabs {
  display: flex;
  gap: 4px;
  padding: 0 0 12px 0;
  border-bottom: 1px solid var(--border-light, #ebeef5);
  margin-bottom: 8px;
}

.suggestions-tab {
  padding: 4px 14px;
  border-radius: 14px;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-muted, #909399);
  cursor: pointer;
  transition: all 0.2s;
  background: transparent;
}

.suggestions-tab:hover {
  color: var(--primary, #ff6b35);
  background: var(--primary-light, #ecf5ff);
}

.suggestions-tab.active {
  color: #fff;
  background: var(--primary, #ff6b35);
  font-weight: 600;
}

/* ── 过渡动画 ── */

.slide-down-enter-active,
.slide-down-leave-active {
  transition: all 0.25s ease;
}

.slide-down-enter-from,
.slide-down-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}

/* ── 响应式 ── */

.section-title { margin: 0; }
.section-title::before { display: none; }
.suggestion-card { min-width: 0; min-height: 40px; }
.suggestion-card .card-sub { max-width: 42%; overflow: hidden; text-overflow: ellipsis; }
@media (max-width: 1050px) {
  .home-search-box { width: 60%; }
  .hero-tags { gap: 0 12px; }
  .quick-tag { font-size: 12px; max-width: calc(25% - 9px); }
}
@media (max-width: 768px) {
  .home-search-box { width: 100%; max-width: none; }
  .hero-slogan { font-size: 29px; margin-bottom: 20px; }
  .hero-slogan span { display: block; }
  .search-tabs { margin-bottom: 8px; }
  .tab-btn { font-size: 14px; }
  .unified-input :deep(.el-input__wrapper) { height: 52px; padding: 4px 6px 4px 12px; }
  .unified-input :deep(.el-input__inner) { font-size: 15px; }
  .search-submit-btn, .send-btn { padding-inline: 14px; height: 40px; font-size: 14px; }
  .hero-tags { margin-top: 9px; }
  .suggestions-panel { max-height: min(360px, 48dvh); padding: 12px 14px; }
  .suggestion-grid, .suggestion-grid.school-grid { grid-template-columns: 1fr; }
}
@media (max-width: 480px) {
  .hero-slogan { font-size: 25px; }
  .hero-tags { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .quick-tag { max-width: 100%; text-align: left; padding: 6px 0; }
  .search-submit-btn span { display: none; }
}
</style>
