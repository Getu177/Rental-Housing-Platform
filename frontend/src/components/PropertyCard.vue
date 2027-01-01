<!-- 学生端公寓与户型卡片，展示与候选清单一致的报价 -->
<template>
  <article class="property-card" @click="goDetail">
    <div class="card-image">
      <img v-if="primaryImageUrl && failedImage !== primaryImageUrl" class="property-img"
        :src="primaryImageUrl" :alt="p.title" loading="lazy" @error="failedImage = primaryImageUrl" />
      <div v-else class="image-placeholder">
        <el-icon :size="32"><PictureFilled /></el-icon>
        <span>暂无图片</span>
      </div>
      <span v-if="showSimilarity && property.similarity != null" class="image-label">
        匹配 {{ (property.similarity * 100).toFixed(0) }}%
      </span>
      <span v-else-if="p.district" class="image-label"><el-icon><LocationFilled /></el-icon>{{ p.district }}</span>
      <el-tooltip v-if="canUseCart" :content="cartLabel" placement="top">
        <button class="add-cart-btn" :class="{ 'is-added': inCart }" :disabled="busy"
          :aria-label="cartLabel" :aria-pressed="inCart" @click.stop="handleToggleCart">
          <el-icon><Check v-if="inCart" /><Plus v-else /></el-icon>
        </button>
      </el-tooltip>
    </div>
    <div class="card-body">
      <h3 class="card-title" :title="p.title">{{ p.title }}</h3>
      <p v-if="p.address" class="card-address" :title="p.address">{{ p.address }}</p>
      <div v-if="entity === 'unit-type'" class="card-facts">
        <span v-if="p.bedrooms != null && p.bathrooms != null">{{ p.bedrooms }}室{{ p.bathrooms }}卫</span>
        <span v-if="p.area_sqm != null">{{ p.area_sqm }}㎡</span>
      </div>
      <div v-if="commute" class="commute">
        <b>{{ commute.is_estimated === false ? '路线参考' : '通勤估算' }} · 距学校 {{ commute.dist_km }} km</b>
        <div class="commute-row">
          <span>步行 {{ commute.walk_min }} 分</span><span>公交 {{ commute.transit_min }} 分</span>
          <span>骑行 {{ commute.bike_min }} 分</span><span>驾车 {{ commute.drive_min }} 分</span>
        </div>
      </div>
      <div v-if="property.unit_type_tags?.length || property.amenities?.length" class="card-tags">
        <span v-for="t in property.unit_type_tags" :key="t" class="unit-tag">{{ t }}</span>
        <span v-for="a in property.amenities?.slice(0, 3)" :key="a">{{ a }}</span>
        <span v-if="property.amenities && property.amenities.length > 3" :title="property.amenities.slice(3).join('、')">+{{ property.amenities.length - 3 }}</span>
      </div>
      <div class="card-meta">
        <span v-if="property.available_from">{{ property.available_from }} 起可住</span>
        <span v-else-if="entity === 'building'">入住日期待确认</span>
        <span v-if="property.can_book === false" class="consult">需咨询预订</span>
        <span v-if="property.safety_score != null">安全评分 {{ property.safety_score.toFixed(1) }}/5</span>
      </div>
      <div class="card-footer">
        <div class="price-block">
          <span class="card-price">{{ price }}</span>
          <span v-if="hasPrice" class="price-unit">{{ period }}{{ entity === 'building' && period.startsWith('/') ? ' 起' : '' }}</span>
        </div>
        <div class="card-actions" @click.stop>
          <el-button v-if="showQuickBook" size="small" type="primary" @click="handleBook">预约看房</el-button>
          <button class="detail-link" @click="openDetail">查看详情 <span aria-hidden="true">→</span></button>
        </div>
      </div>
    </div>
  </article>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PictureFilled, LocationFilled, Plus, Check } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import type { Property, PropertySearchResult } from '@/types/property'
import { getImageUrl } from '@/utils/image'
import { formatPrice } from '@/data/currency'
import { useAuthStore } from '@/stores/auth'
import { useCartStore } from '@/stores/cart'
import { toUserFriendly } from '@/services/api'

export interface CommuteInfo {
  is_estimated?: boolean
  dist_km: number
  walk_min: number
  bike_min: number
  drive_min: number
  transit_min: number
}

const props = defineProps<{
  property: (Property | PropertySearchResult) & { can_book?: boolean }
  showSimilarity?: boolean
  showQuickBook?: boolean
  commute?: CommuteInfo | null
  /** 跳转详情页时附加的 query 参数（如 school 信息） */
  linkQuery?: Record<string, string>
  /** 禁用点击跳转（仅用于地图卡片列表） */
  noNavigate?: boolean
  /** 卡片表示公寓还是具体户型。 */
  entity?: 'building' | 'unit-type'
}>()

const emit = defineEmits<{
  (e: 'book', property: Property | PropertySearchResult): void
}>()

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const cartStore = useCartStore()

const busy = ref(false)
const failedImage = ref('')
const entity = computed(() => props.entity ?? 'unit-type')
const p = computed(() => ({
  ...props.property,
  title: props.property.name || props.property.title || props.property.unit_type_name || '未命名',
  district: props.property.district || props.property.city || '',
  address: props.property.address || props.property.institute_address || '',
}))

// 公寓用筛选后的代表户型起价。仅旧户型的明确月租字段可兼容月租标签。
const rent = computed(() => entity.value === 'building'
  ? p.value.min_rent
  : (p.value.base_rent ?? p.value.price_monthly))
const hasPrice = computed(() => Number.isFinite(Number(rent.value)) && Number(rent.value) > 0)
const price = computed(() => {
  if (!hasPrice.value) return '租金待确认'
  if (!p.value.currency) return Number(rent.value).toLocaleString('zh-CN')
  return formatPrice(rent.value, p.value.currency)
})
const period = computed(() => {
  if (!p.value.currency) return '币种待确认'
  if (p.value.rent_period === 'weekly') return '/周'
  if (p.value.rent_period === 'monthly') return '/月'
  if (!p.value.rent_period && entity.value === 'unit-type' && p.value.base_rent == null) return '/月'
  return '周期待确认'
})
const primaryImageUrl = computed(() => {
  const { primary_image, primary_image_url, images, image_urls } = p.value
  return getImageUrl(primary_image?.filename || primary_image_url ||
    images?.find(img => img.is_primary)?.filename || images?.[0]?.filename || image_urls?.[0])
})
const cartTargetId = computed<number | null>(() => (
  entity.value === 'building'
    ? (props.property.representative_unit_type_id ?? null)
    : props.property.id
))
const canUseCart = computed(() => cartTargetId.value != null)
const inCart = computed(() => cartTargetId.value != null && cartStore.has(cartTargetId.value))
const cartLabel = computed(() => !authStore.isLoggedIn ? '登录后加入候选清单' : inCart.value ? '移出候选清单' : '加入候选清单')

async function handleToggleCart() {
  if (busy.value || cartTargetId.value == null) return
  if (!authStore.isLoggedIn) {
    await router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  busy.value = true
  try {
    if (inCart.value) {
      await cartStore.remove(cartTargetId.value)
      ElMessage.info(`已从候选清单移出「${p.value.title}」`)
    } else {
      await cartStore.add(cartTargetId.value)
      ElMessage.success(`已将「${p.value.title}」加入候选清单`)
    }
  } catch (e: any) {
    ElMessage.error(toUserFriendly(e))
  } finally {
    busy.value = false
  }
}

function goDetail() {
  if (!props.noNavigate) openDetail()
}

function handleBook() {
  emit('book', props.property)
}

function openDetail() {
  // 带具体户型的搜索结果另开详情，保留原页筛选、地图和滚动位置。
  if (entity.value === 'building' && detailRoute.value.query.unit_type_id && route.name === 'search') {
    window.open(router.resolve(detailRoute.value).href, '_blank', 'noopener')
    return
  }
  router.push(detailRoute.value)
}

const detailRoute = computed(() => {
  const query = { ...(props.linkQuery || {}) }
  if (entity.value === 'unit-type') query.unit_type_id = String(props.property.id)
  else if (cartTargetId.value != null) query.unit_type_id = String(cartTargetId.value)
  return {
    name: 'building-detail',
    params: { id: String(entity.value === 'building' ? props.property.id : (props.property.institute_id || props.property.id)) },
    query,
  }
})
</script>

<style scoped>
.property-card {
  min-width: 0; height: 100%; display: flex; flex-direction: column;
  overflow: hidden; background: white; border: 1px solid var(--border);
  border-radius: 16px; cursor: pointer; transition: box-shadow .2s, border-color .2s;
}
.property-card:hover { border-color: #b0d0c4; box-shadow: 0 8px 22px #16463710; }
.card-image {
  position: relative; flex-shrink: 0; aspect-ratio: 1.86; max-height: 238px;
  width: 100%; overflow: hidden; background: #e2eee9;
}
.property-img, .image-placeholder { display: flex; width: 100%; height: 100%; object-fit: cover; }
.image-placeholder {
  flex-direction: column; align-items: center; justify-content: center; gap: 8px;
  color: #58756b; font-size: 13px; background: linear-gradient(120deg, #e3efea, #eff3e8);
}
.image-label, .add-cart-btn {
  position: absolute; display: flex; align-items: center; background: #ffffffef;
  color: var(--text-primary); border: none; box-shadow: 0 2px 8px #142f2a14;
}
.image-label {
  bottom: 12px; left: 12px; padding: 6px 10px; gap: 5px; border-radius: 7px;
  font-size: 12px; max-width: calc(100% - 24px); overflow-wrap: anywhere;
}
.add-cart-btn { top: 12px; right: 12px; justify-content: center; border-radius: 50%; width: 36px; height: 36px; font-size: 19px; cursor: pointer; }
.add-cart-btn:hover, .add-cart-btn.is-added { color: white; background: var(--primary); }
.card-body { flex: 1; display: flex; flex-direction: column; gap: 9px; padding: 17px; }
.card-title, .card-address { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.card-title { font-size: 18px; line-height: 1.35; }
.card-address, .card-facts { color: var(--text-secondary); font-size: 13px; }
.card-facts, .card-tags, .card-meta, .commute-row, .card-footer, .card-actions {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
}
.card-tags { padding: 3px 0; }
.card-tags span { font-size: 12px; color: var(--text-secondary); background: var(--bg); border-radius: 5px; padding: 4px 7px; overflow-wrap: anywhere; }
.card-tags .unit-tag { color: var(--primary-dark); background: var(--primary-light); }
.commute { font-size: 12px; line-height: 1.65; color: var(--text-secondary); }
.commute b { color: var(--primary); }
.commute-row { gap: 0 10px; }
.card-meta { margin-top: auto; padding-top: 4px; font-size: 12px; color: var(--text-muted); justify-content: space-between; }
.consult { color: #926022; }
.card-meta:empty { padding: 0; }
.card-footer { border-top: 1px solid var(--border-light); padding-top: 9px; justify-content: space-between; }
.price-block { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px; }
.card-price { font-size: 19px; font-weight: 700; color: var(--primary); overflow-wrap: anywhere; }
.price-unit { font-size: 12px; color: var(--text-secondary); }
.detail-link { background: none; border: 0; font: inherit; font-size: 13px; font-weight: 600; color: var(--primary-dark); cursor: pointer; padding: 8px 0; }
.detail-link:hover { text-decoration: underline; }
</style>
