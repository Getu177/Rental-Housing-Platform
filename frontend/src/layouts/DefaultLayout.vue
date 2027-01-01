<!-- 安寓公共布局，负责移动端导航、选校与用户菜单 -->
<template>
  <el-container class="layout-container" :class="{ 'fixed-page': route.meta.fixedPage }">
    <!-- Top Navigation -->
    <el-header class="layout-header" :class="{ 'is-home': route.path === '/' }">
      <div class="header-left">
        <router-link to="/" class="logo" aria-label="安寓首页">
          <svg class="logo-icon" viewBox="0 0 36 36" aria-hidden="true">
            <rect width="36" height="36" rx="10" fill="#087768"/>
            <path d="M6 17 18 7l12 10M10 16v10h5v-7h6v7h5V16" fill="none" stroke="white" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
            <circle cx="18" cy="14" r="1.9" fill="#ffd77d"/>
          </svg>
          <span class="logo-text">安寓</span>
        </router-link>
        <nav v-if="route.path === '/'" class="home-nav" aria-label="找房导航">
          <router-link to="/search">全部房源</router-link>
          <router-link to="/ai-search">AI 找房</router-link>
        </nav>
      </div>

      <div class="header-center" v-if="route.path !== '/'">
        <div class="header-search-area">
          <div class="header-search-wrapper" :class="{ focused: searchFocused }">
            <el-input
              ref="searchInputRef"
              v-model="searchQuery"
              placeholder="学校或城市" aria-label="搜索学校、城市或地区"
              class="search-input"
              size="large"
              @keyup.enter="handleSearchSubmit"
              @keydown.esc="showSuggestions = false"
              @focus="onSearchFocus"
              @blur="onSearchBlur"
              @input="onSearchInput"
            />
            <el-button type="primary" @click="handleSearchSubmit" class="search-btn" aria-label="搜索"><el-icon :size="18"><Search /></el-icon></el-button>
          </div>

          <!-- 搜索建议下拉 -->
          <div v-if="showSuggestions" class="search-suggestions">
            <!-- 加载中 -->
            <div v-if="suggestionsLoading" class="suggestions-loading">
              <el-icon class="is-loading"><Loading /></el-icon>
              <span>搜索中...</span>
            </div>

            <template v-else>
              <!-- 无搜索词时展示热门 -->
              <template v-if="!searchQuery.trim()">
                <!-- 国家 Tab -->
                <div class="suggestions-tabs">
                  <span
                    v-for="ct in countryTabs"
                    :key="ct.key"
                    :class="['suggestions-tab', { active: popularCountry === ct.key }]"
                    @mousedown.prevent="popularCountry = ct.key"
                  >{{ ct.label }}</span>
                </div>

                <!-- 城市（非 SG 时展示） -->
                <div v-if="popularCountry !== 'SG' && filteredCities.length > 0" class="suggestions-group">
                  <div class="suggestions-group-title">城市</div>
                  <div class="suggestion-grid">
                    <div
                      v-for="city in filteredCities"
                      :key="'city-' + city.name"
                      class="suggestion-card"
                      @mousedown.prevent="selectCity(city)"
                    >
                      <span class="card-name">{{ cityLabel(city) }}</span>
                      <span class="card-sub">{{ city.count }} 个户型</span>
                    </div>
                  </div>
                </div>

                <!-- 大学 -->
                <div class="suggestions-group">
                  <div class="suggestions-group-title">大学</div>
                  <div class="suggestion-grid school-grid">
                    <div
                      v-for="uni in filteredUniversities"
                      :key="uni.id"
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

              <!-- 有搜索词时展示匹配 -->
              <template v-else>
                <!-- 匹配大学 -->
                <div v-if="matchingUniversities.length > 0" class="suggestions-group">
                  <div class="suggestions-group-title">匹配大学</div>
                  <div class="suggestion-grid school-grid">
                    <div
                      v-for="uni in matchingUniversities"
                      :key="'uni-' + uni.id"
                      class="suggestion-card"
                      @mousedown.prevent="selectUniversity(uni)"
                    >
                      <span class="card-name">{{ uni.name_cn || uni.name }}</span>
                      <span class="card-sub">{{ uni.city || '' }}</span>
                    </div>
                  </div>
                </div>

                <!-- 匹配城市 -->
                <div v-if="matchingCities.length > 0" class="suggestions-group">
                  <div class="suggestions-group-title">匹配城市</div>
                  <div class="suggestion-grid">
                    <div
                      v-for="city in matchingCities"
                      :key="'city-' + city.name"
                      class="suggestion-card"
                      @mousedown.prevent="selectCity(city)"
                    >
                      <span class="card-name">{{ cityLabel(city) }}</span>
                      <span class="card-sub">{{ city.count }} 个户型</span>
                    </div>
                  </div>
                </div>

                <!-- 匹配房源 -->
                <div v-if="matchingProperties.length > 0" class="suggestions-group">
                  <div class="suggestions-group-title">匹配房源</div>
                  <div class="suggestion-grid">
                    <div
                      v-for="prop in matchingProperties"
                      :key="'prop-' + prop.id"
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
        </div>
      </div>

      <div class="header-right">
        <!-- 候选清单入口 -->
        <el-badge v-if="authStore.isLoggedIn" :value="cartStore.count" :hidden="cartStore.count === 0" :max="99" class="cart-badge">
          <el-button :icon="ShoppingCart" circle class="cart-btn" aria-label="候选清单" @click="router.push('/cart')" />
        </el-badge>
        <template v-if="authStore.isLoggedIn">
          <el-tag v-if="authStore.isAdmin" type="danger" size="small" effect="dark">管理员</el-tag>
          <el-tag v-else-if="authStore.isLandlord" type="warning" size="small" effect="dark">公寓运营商</el-tag>
          <el-tag v-else-if="authStore.isMaintenance" type="success" size="small" effect="dark">维修师傅</el-tag>
          <el-tag v-else type="info" size="small" effect="plain">租客</el-tag>

          <el-badge :value="unreadCount" :hidden="unreadCount === 0" :max="99">
            <el-button :icon="Bell" aria-label="消息通知" circle @click="router.push('/notifications')" />
          </el-badge>

          <el-dropdown trigger="click">
            <span class="user-dropdown">
              <el-avatar :size="34" :icon="UserFilled" />
              <span class="username">{{ authStore.user?.username }}</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <!-- 租客菜单 -->
                <template v-if="!authStore.isLandlord && !authStore.isAdmin && !authStore.isMaintenance">
                  <el-dropdown-item @click="router.push('/profile')">
                    <el-icon><User /></el-icon> 个人中心
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push('/repairs')">
                    <el-icon><Tools /></el-icon> 报修
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push('/notifications')">
                    <el-icon><Bell /></el-icon> 消息
                  </el-dropdown-item>
                </template>
                <!-- 房东菜单 -->
                <template v-if="authStore.isLandlord">
                  <el-dropdown-item @click="router.push('/workspace')">
                    <el-icon><DataAnalysis /></el-icon> 运营工作台
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push('/bookings/landlord')">
                    <el-icon><Tickets /></el-icon> 预约管理
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push('/buildings')">
                    <el-icon><Setting /></el-icon> 公寓管理
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push('/unit-type/manage')">
                    <el-icon><Grid /></el-icon> 户型管理
                  </el-dropdown-item>
                </template>
                <!-- 维修师傅菜单 -->
                <template v-if="authStore.isMaintenance">
                  <el-dropdown-item @click="router.push('/worker/dashboard')">
                    <el-icon><DataAnalysis /></el-icon> 工单中心
                  </el-dropdown-item>
                </template>
                <!-- 管理员菜单 -->
                <template v-if="authStore.isAdmin">
                  <el-dropdown-item @click="router.push('/admin/users')">
                    <el-icon><User /></el-icon> 用户管理
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push('/admin/alerts')">
                    <el-icon><Warning /></el-icon> 系统异常
                  </el-dropdown-item>
                  <el-dropdown-item @click="router.push('/admin/logs')">
                    <el-icon><Document /></el-icon> 审计日志
                  </el-dropdown-item>
                </template>
                <el-dropdown-item divided @click="authStore.logout()">
                  <el-icon><SwitchButton /></el-icon> 退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </template>
        <template v-else>
          <el-button type="primary" @click="router.push({ path: '/login', query: { redirect: route.fullPath } })" round>登录</el-button>
          <el-button @click="router.push('/register')" round>注册</el-button>
        </template>
      </div>
    </el-header>

    <el-container class="layout-body">
      <!-- 全局侧边栏 -->
      <GlobalSidebar v-if="authStore.isLandlord || authStore.isAdmin || authStore.isMaintenance" />
      <el-main class="layout-main">
        <router-view />
        <GlobalFooter v-if="!route.meta.hideFooter" />
      </el-main>
    </el-container>

  </el-container>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  Search, User, UserFilled, ArrowDown, Setting, SwitchButton,
  Bell, Document, DataAnalysis, Tickets, Loading, ShoppingCart, Grid, Tools, Warning,
} from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useAgentChatStore } from '@/stores/agentChat'
import { normalSearchQuery } from '@/utils/normalSearch'
import { useCartStore } from '@/stores/cart'
import { notificationService } from '@/services/notification'
import api from '@/services/api'
import { propertyService } from '@/services/property'
import GlobalFooter from '@/components/GlobalFooter.vue'
import GlobalSidebar from '@/components/GlobalSidebar.vue'

interface SuggestionSchool {
  type: string
  id: number
  name: string
  name_cn: string | null
  abbreviation: string | null
  address: string | null
  city?: string | null
  count: number
  query: { school_id: number }
}

interface SuggestionCity {
  type: string
  name: string
  country: string
  count: number
  query: { city: string; country: string }
}

interface SuggestionProperty {
  type: string
  id: number
  title: string
  district: string
  price_monthly: number | null
  query: { property_id: number }
}

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const cartStore = useCartStore()
const agentChatStore = useAgentChatStore()

const searchQuery = ref('')
const unreadCount = ref(0)

// ── 搜索建议状态 ─────────────────────────
const searchFocused = ref(false)
const showSuggestions = ref(false)
const suggestionsLoading = ref(false)
const matchingSchools = ref<SuggestionSchool[]>([])
const matchingCities = ref<SuggestionCity[]>([])
const matchingUniversities = ref<SuggestionSchool[]>([])
const matchingProperties = ref<SuggestionProperty[]>([])
let debounceTimer: ReturnType<typeof setTimeout> | null = null
let blurTimer: ReturnType<typeof setTimeout> | null = null
const hasAnySuggestions = computed(() =>
  matchingUniversities.value.length > 0 ||
  matchingCities.value.length > 0 ||
  matchingProperties.value.length > 0
)

// ── 搜索建议请求 ─────────────────────────

let requestId = 0
let matchesFor = ''
async function fetchSuggestions(q: string) {
  const request = ++requestId
  suggestionsLoading.value = true
  try {
    const params: Record<string, string | number> = { limit: 30 }
    if (q.trim()) params.q = q.trim()
    const resp = await api.get('/search/suggestions', { params })
    if (request !== requestId || searchQuery.value.trim() !== q.trim()) return
    const data = resp.data
    matchesFor = q.trim()

    if (q.trim()) {
      matchingSchools.value = data.matching_schools || []
      matchingCities.value = data.matching_cities || []
      matchingUniversities.value = data.matching_universities || []
      matchingProperties.value = data.matching_properties || []
    } else {
      matchingUniversities.value = []
      matchingSchools.value = []
      matchingCities.value = (data.popular_cities || []).filter((c: any) => c.name)
      popularUniversities.value = data.popular_universities || []
      matchingProperties.value = []
    }
  } catch {
    if (request !== requestId) return
    matchesFor = ''
    matchingUniversities.value = []
    matchingSchools.value = []
    matchingCities.value = []
    matchingProperties.value = []
  } finally {
    if (request === requestId && q.trim() === searchQuery.value.trim()) suggestionsLoading.value = false
  }
}

// ── 输入处理（防抖 300ms）─────────────────

function onSearchInput() {
  showSuggestions.value = true
  suggestionsLoading.value = true
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    fetchSuggestions(searchQuery.value)
  }, 300)
}

function onSearchFocus() {
  if (blurTimer) clearTimeout(blurTimer)
  searchFocused.value = true
  showSuggestions.value = true
  // 聚焦时立即拉取建议（展示热门或匹配结果）
  fetchSuggestions(searchQuery.value)
}

function onSearchBlur() {
  searchFocused.value = false
  // 延迟关闭，让 mousedown 有时间触发
  blurTimer = setTimeout(() => {
    showSuggestions.value = false
  }, 200)
}

// ── 热门大学（从 API 获取）─────

interface PopularUniversity {
  id: number
  name: string
  name_cn?: string | null
  abbreviation?: string | null
  city?: string | null
  country?: string | null
}

const popularUniversities = ref<PopularUniversity[]>([])

// 国家筛选 Tab
const countryTabs = [
  { key: 'all', label: '全部' },
  { key: 'SG', label: '新加坡' },
  { key: 'GB', label: '英国' },
] as const
const popularCountry = ref<string>('all')

const filteredUniversities = computed(() => {
  const unis = popularUniversities.value
  if (popularCountry.value === 'all') return unis
  return unis.filter(u => (u.country || '').toUpperCase() === popularCountry.value)
})

const filteredCities = computed(() => {
  const cities = matchingCities.value
  if (popularCountry.value === 'all') return cities
  return cities.filter(c => (c.country || '').toUpperCase() === popularCountry.value)
})

async function fetchPopularUniversities() {
  try {
    const resp = await api.get('/search/suggestions', { params: { limit: 30 } })
    popularUniversities.value = resp.data.popular_universities || []
  } catch { /* 静默失败 */ }
}

function popularUniDisplay(uni: PopularUniversity): string {
  if (uni.name_cn) return uni.abbreviation ? `${uni.name_cn} (${uni.abbreviation})` : uni.name_cn
  return uni.abbreviation || uni.name
}

function selectPopularUniversity(uni: PopularUniversity) {
  showSuggestions.value = false
  const name = uni.name_cn || uni.name
  searchQuery.value = name
  router.push({ name: 'search', query: normalSearchQuery({ uni_id: String(uni.id), radius: '5', uni_name: name }, name) })
}

// Called on mount
fetchPopularUniversities()

/** 去掉 API 返回 district 中的 "国家-" 前缀，只保留城市名 */
function cityLabel(city: SuggestionCity): string {
  const name = city.name || ''
  const idx = name.indexOf('-')
  return idx > -1 ? name.slice(idx + 1) : name
}

// ── 选择处理 ─────────────────────────────

function selectUniversity(uni: SuggestionSchool) {
  showSuggestions.value = false
  const name = uni.name_cn || uni.name
  searchQuery.value = name
  router.push({ name: 'search', query: normalSearchQuery({ uni_id: String(uni.id), radius: '5', uni_name: name }, name) })
}

function selectSchool(school: SuggestionSchool) {
  showSuggestions.value = false
  searchQuery.value = school.name
  router.push({ name: 'search', query: normalSearchQuery({ school_id: String(school.id) }, school.name) })
}

function selectCity(city: SuggestionCity) {
  showSuggestions.value = false
  searchQuery.value = city.name
  router.push({ name: 'search', query: normalSearchQuery({ city: city.name, country: city.country }, city.name) })
}

function selectProperty(prop: SuggestionProperty) {
  showSuggestions.value = false
  router.push({ name: 'building-detail', params: { id: prop.id } })
}

// ── 搜索提交 ─────────────────────────────

async function handleSearchSubmit() {
  const q = searchQuery.value.trim()
  if (!q) return
  showSuggestions.value = false
  // 顶栏回车和下拉选校保持一致，快速输入时等待本次关键词的建议。
  if (debounceTimer) clearTimeout(debounceTimer)
  if (matchesFor !== q) await fetchSuggestions(q)
  if (searchQuery.value.trim() !== q) return
  if (matchesFor === q) {
    if (matchingUniversities.value[0]) return selectUniversity(matchingUniversities.value[0])
    if (matchingCities.value[0]) return selectCity(matchingCities.value[0])
    if (matchingProperties.value[0]) return selectProperty(matchingProperties.value[0])
  }
  // 地理编码：把地址文本转为坐标 → 直接传给搜索结果页做半径搜索
  try {
    const geo = await propertyService.geocodeAddress(q)
    if (q !== searchQuery.value.trim()) return
    if (geo.latitude && geo.longitude) {
      const query: Record<string, string> = {
        q, lat: String(geo.latitude), lng: String(geo.longitude), radius: '5',
      }
      // 传递城市信息作为补充筛选
      if (geo.city) query.geo_city = geo.city
      if (geo.district) query.geo_district = geo.district
      router.push({ name: 'search', query: normalSearchQuery(query, q) })
      return
    }
  } catch { /* 地理编码失败则走纯文本搜索 */ }
  if (q === searchQuery.value.trim()) router.push({ name: 'search', query: normalSearchQuery({ q }, q) })
}

// ── 通知 ─────────────────────────────────

async function fetchUnreadCount() {
  if (!authStore.isLoggedIn) return
  try {
    const resp = await notificationService.getUnreadCount()
    unreadCount.value = resp.count
  } catch {
    // ignore
  }
}

onMounted(() => {
  if (route.name === 'search' && typeof route.query.q === 'string') {
    searchQuery.value = route.query.q
  }
  fetchUnreadCount()
  window.addEventListener('notifications:changed', fetchUnreadCount)
  if (authStore.isLoggedIn) cartStore.fetch()
})

onUnmounted(() => {
  if (debounceTimer) clearTimeout(debounceTimer)
  if (blurTimer) clearTimeout(blurTimer)
  window.removeEventListener('notifications:changed', fetchUnreadCount)
})

// 每次路由变化刷新未读数（从通知页回来时数字更新）
watch(() => route.fullPath, () => {
  if (route.name === 'search') {
    searchQuery.value = typeof route.query.q === 'string' ? route.query.q : ''
  }
  fetchUnreadCount()
  // 路由变化时关闭建议
  showSuggestions.value = false
})

// 登录状态变化时同步候选清单与管家会话（登录后拉取、登出清空）
watch(
  () => authStore.isLoggedIn,
  (loggedIn) => {
    if (loggedIn) {
      cartStore.fetch()
    } else {
      cartStore.clear()
      agentChatStore.reset()
    }
  },
)
</script>

<style scoped>
.layout-container {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.layout-container.fixed-page {
  height: 100vh;
  height: 100dvh;
  min-height: 0;
  overflow: hidden;
}

/* 头部在窄屏优先给输入框留出空间 */
.layout-header {
  display: flex; align-items: center; justify-content: space-between;
  gap: 22px; background: white; border-bottom: 1px solid var(--border);
  padding: 0 32px; height: 68px; position: sticky; top: 0; z-index: 100;
}
.is-home { padding-inline: max(24px, calc((100% - 1200px) / 2)); }
.header-left, .header-right, .home-nav, .logo { display: flex; align-items: center; }
.header-left, .header-right { flex-shrink: 0; }
.header-right :deep(.el-button + .el-button) { margin: 0; }
.header-right :deep(.el-button.is-round) { height: 36px; padding-inline: 19px; }
.header-right :deep(.el-button.is-circle) { width: 35px; height: 35px; color: var(--text-primary); font-size: 16px; }
.header-left .logo { gap: 9px; text-decoration: none; }
.logo-icon { width: 36px; height: 36px; }
.logo-text { font-size: 22px; font-weight: 700; color: var(--text-primary); letter-spacing: 1.5px; }
.home-nav { gap: 28px; margin-left: 52px; }
.home-nav a { font-size: 15px; text-decoration: none; font-weight: 500; color: var(--text-secondary); }
.home-nav a:hover { color: var(--primary); }
.header-center { flex: 1 1 540px; min-width: 0; max-width: 620px; }
.header-search-wrapper {
  display: flex; align-items: center; background: var(--bg); padding: 3px;
  border: 1px solid var(--border); border-radius: 12px; transition: box-shadow .15s;
}
.header-search-wrapper.focused { border-color: var(--primary); box-shadow: 0 0 0 3px #08776814; }
.search-input { flex: 1; min-width: 0; }
.search-input :deep(.el-input__wrapper) { background: transparent; box-shadow: none; height: 34px; padding: 0 12px; }
.search-input :deep(.el-input__inner) { color: var(--text-primary); }
.search-input :deep(.el-input__inner::placeholder) { color: var(--text-muted); }
.search-btn { width: 44px; height: 34px; padding: 0; }
/* ── 搜索建议下拉 ─────────────────────────── */

.search-suggestions {
  position: absolute;
  top: 63px;
  left: 50%;
  transform: translateX(-50%);
  width: 680px;
  max-width: 90vw;
  background: var(--bg-white);
  border: 1px solid var(--border-light, #ebeef5);
  border-radius: 16px;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.12);
  max-height: 480px;
  overflow-y: auto;
  z-index: 200;
  padding: 16px 20px;
}

.suggestions-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 32px 16px;
  color: var(--text-muted);
  font-size: 13px;
}

.suggestions-group {
  margin-bottom: 16px;
}

.suggestions-group:last-child {
  margin-bottom: 0;
}

.suggestions-group + .suggestions-group {
  border-top: 1px solid var(--border-light, #f0f0f0);
  padding-top: 16px;
}

.suggestions-tabs {
  display: flex;
  gap: 4px;
  padding: 0 0 12px 0;
  border-bottom: 1px solid var(--border-light);
  margin-bottom: 8px;
}
.suggestions-tab {
  padding: 4px 14px;
  border-radius: 14px;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.2s;
  background: transparent;
}
.suggestions-tab:hover { color: var(--primary); background: var(--primary-light); }
.suggestions-tab.active {
  color: #fff;
  background: var(--primary);
  font-weight: 600;
}

.suggestions-group-title {
  padding: 0 0 12px 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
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
  padding: 6px 10px;
  background: var(--bg, #fafafa);
  border: 1px solid transparent;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
}

.suggestion-card:hover {
  background: var(--primary-light, #ecf5ff);
  border-color: var(--primary);
}

.suggestion-card .card-name {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.suggestion-card .card-sub {
  font-size: 10px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.suggestions-empty {
  padding: 32px 16px;
  text-align: center;
  color: var(--text-muted);
  font-size: 13px;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.user-dropdown {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 24px;
  transition: background 0.2s;
}

.user-dropdown:hover {
  background: var(--bg);
}

.username {
  font-size: 14px;
  color: var(--text-primary);
  font-weight: 500;
}

/* ── Body ─────────────────────────── */

.layout-body {
  flex: 1;
}

.fixed-page .layout-body {
  min-height: 0;
  overflow: hidden;
}

/* ── Main ─────────────────────────── */

.layout-main {
  flex: 1;
  background: var(--bg);
  overflow-y: auto;
  padding: 24px;
  display: flex;
  flex-direction: column;
}

.fixed-page .layout-main {
  min-height: 0;
  overflow: hidden;
}

.username { max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.suggestion-card { min-width: 0; min-height: 40px; }
.suggestion-card .card-sub { max-width: 40%; text-overflow: ellipsis; white-space: nowrap; overflow: hidden; }
.layout-main :deep(.global-footer) { background: transparent; }
.layout-main :deep(.footer-services) { display: none; }
@media (max-width: 950px) {
  .layout-header { padding: 0 18px; gap: 16px; }
  .header-right, .user-dropdown { gap: 8px; }
  .user-dropdown { padding: 0; }
  .username, .header-right > .el-tag { display: none; }
}
@media (max-width: 768px) {
  .layout-main { padding: 12px; }
  .layout-header { padding: 0 12px; gap: 10px; height: 58px; }
  .logo-icon { width: 31px; height: 31px; }
  .logo-text { font-size: 19px; }
  .home-nav { gap: 12px; margin-left: 16px; }
  .home-nav a { font-size: 13px; }
  .header-right :deep(.el-button.is-round) { padding: 0 12px; font-size: 13px; height: 34px; }
  .search-suggestions { top: 56px; width: calc(100% - 24px); max-width: none; padding: 12px; max-height: min(480px, 58dvh); }
  .suggestion-grid, .suggestion-grid.school-grid { grid-template-columns: minmax(0, 1fr); }
  .search-btn { width: 36px; }
  .search-input :deep(.el-input__wrapper) { padding: 0 8px; }
  .search-input :deep(.el-input__inner) { font-size: 16px; }
  .user-dropdown :deep(.el-icon) { display: none; }
  .user-dropdown :deep(.el-avatar .el-icon) { display: inline-flex; }
}
@media (max-width: 560px) {
  .layout-header:not(.is-home) .logo-text, .home-nav a:last-child { display: none; }
  .layout-header:not(.is-home) .header-right > .el-button:not(.el-button--primary) { display: none; }
  .header-right :deep(.el-button.is-circle) { width: 32px; height: 34px; border: none; }
  .layout-header:not(.is-home) .header-right { gap: 4px; }
}
@media (max-width: 365px) {
  .layout-header { padding: 0 9px; gap: 6px; }
  .header-right { gap: 6px; }
  .home-nav { margin-left: 10px; }
}
</style>
