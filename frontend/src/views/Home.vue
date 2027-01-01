<!-- 选校找房首页与个性化推荐 -->
<template>
  <div class="home-page">
    <!-- Hero — 统一搜索框 -->
    <section class="hero">
      <HomeSearchBox />
    </section>

    <!-- 推荐房源 -->
    <section class="recommend-section">
      <div class="section-header">
        <div>
          <h2 class="recommend-title">推荐房源</h2>
          <p v-if="recommendationHint" class="recommendation-hint">{{ recommendationHint }}</p>
        </div>
        <el-link type="primary" :underline="false" @click="$router.push('/search')">查看全部 →</el-link>
      </div>

      <div v-if="loading" class="loading-grid">
        <div v-for="n in 6" :key="n" class="card-skeleton" />
      </div>

      <div v-else-if="!rooms.length" class="recommend-empty" role="status">
        <p>{{ failed ? '暂时无法加载推荐房源' : '暂时没有推荐房源' }}</p>
        <el-button v-if="failed" @click="loadRooms">重新加载</el-button>
        <el-button v-else @click="$router.push('/search')">按条件找房</el-button>
      </div>
      <div v-else class="card-grid">
        <PropertyCard
          v-for="room in rooms"
          :key="room.id"
          :property="room"
          entity="building"
          :show-quick-book="false"
        />
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import api from '@/services/api'
import PropertyCard from '@/components/PropertyCard.vue'
import HomeSearchBox from '@/components/HomeSearchBox.vue'
import { createLogger } from '@/utils/logger'
import { buildRecommendationQueries, loadRecentHousingSearch } from '@/utils/recentHousingSearch'

const log = createLogger('Home')

const loading = ref(true)
const failed = ref(false)
const rooms = ref<any[]>([])
const recommendationHint = ref('')

function appendUniqueRooms(target: any[], incoming: any[], limit: number): void {
  const knownIds = new Set(target.map((room) => room.id ?? room.institute_id))
  for (const room of incoming) {
    const id = room.id ?? room.institute_id
    if (id == null || knownIds.has(id)) continue
    target.push(room)
    knownIds.add(id)
    if (target.length >= limit) break
  }
}

async function loadRooms() {
  const limit = 18
  const context = loadRecentHousingSearch()
  loading.value = true
  failed.value = false
  recommendationHint.value = ''
  let loaded = false
  try {
    const recommended: any[] = []
    for (const params of buildRecommendationQueries(context, limit)) {
      if (recommended.length >= limit) break
      try {
        const res = await api.get('/buildings/public/search', { params })
        loaded = true
        const data = res.data
        appendUniqueRooms(recommended, Array.isArray(data) ? data : (data?.items || []), limit)
      } catch (error: any) {
        log.warn('推荐房源降级查询失败', {
          params,
          error: error instanceof Error ? error.message : String(error),
        })
      }
    }
    failed.value = !loaded
    rooms.value = recommended
    const place = context?.schoolName || context?.district || context?.city
    if (place && recommended.length) recommendationHint.value = `你最近搜索过「${place}」，这里也会展示其他地区的房源`
  } catch (e: any) {
    failed.value = true
    log.error('加载推荐房源失败', { limit }, e)
  } finally {
    loading.value = false
  }
}

onMounted(() => loadRooms())
</script>

<style scoped>
.home-page { width: 100%; max-width: 1200px; margin: 0 auto; padding-bottom: 56px; }
.hero {
  margin: 8px 0 40px; padding: 52px 5% 48px;
  background: #e4f2e9 url('../assets/campus.svg') right bottom / auto 100% no-repeat;
  border-radius: 24px;
}
.section-header { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 18px; }
.section-header .el-link { flex-shrink: 0; font-weight: 600; }
.recommend-title { font-size: 24px; font-weight: 700; }
.recommendation-hint { margin: 6px 0 0; color: var(--text-secondary); font-size: 13px; line-height: 1.6; }
.recommend-empty { display: grid; justify-items: center; gap: 16px; padding: 40px; color: var(--text-secondary); background: white; border-radius: 16px; }
.loading-grid, .card-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 22px; }
.card-skeleton {
  height: 340px; border-radius: 16px;
  background: linear-gradient(90deg, #e7eee9 25%, #f3f6f3 50%, #e7eee9 75%);
  background-size: 200% 100%; animation: shimmer 1.5s infinite;
}
@keyframes shimmer { 0% { background-position: 200% 0 } 100% { background-position: -200% 0 } }
@media (prefers-reduced-motion: reduce) { .card-skeleton { animation: none; } }
@media (max-width: 1150px) { .hero { background-size: 56% auto; } }
@media (max-width: 1024px) {
  .hero { padding: 40px 4%; }
  .card-grid, .loading-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
}
@media (max-width: 768px) {
  .hero {
    margin: 2px 0 26px; padding: 24px 18px 22px; border-radius: 18px;
    background-image: linear-gradient(transparent 44%, #e4f2e9 100%), url('../assets/campus.svg');
    background-size: 100% 145px, auto 145px;
    background-position: top, right -18px top -2px;
  }
  .section-header { margin: 0 3px 13px; }
  .recommend-title { font-size: 20px; }
}
@media (max-width: 620px) { .card-grid, .loading-grid { grid-template-columns: 1fr; } }
@media (max-width: 440px) { .hero { background-size: 100% 125px, auto 125px; } }
@media (max-width: 360px) { .hero { background-size: 100% 105px, auto 105px; padding-inline: 14px; } }
</style>
