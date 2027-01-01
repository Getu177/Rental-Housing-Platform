"""查询理解 —— 一次调用完成筛选提取与 Query Rewrite。"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from app.schemas.agent import AgentFilters
from app.services.llm_service import get_agent_llm_service as get_llm_service
from app.services.search_task_boundary import extract_message_anchors, is_school_only_message


QUERY_UNDERSTANDING_PROMPT = """你是海外租房搜索的查询理解模块。结合当前会话状态理解用户最新一句话，只输出 JSON。

目标：
1. extracted_filters：只提取用户这一次明确新增或修改的条件，不要复制未提及的旧条件。
2. remove_fields/remove_values：用户明确取消的条件。
3. rewritten_query：把省略、口语和相对说法改成一条可独立检索的中文查询；允许引用当前状态，但不得新增硬条件。

字段约束：
- currency: CNY/GBP/SGD/USD/HKD
- rent_period: 明说每周/周租填 weekly，每月/月租填 monthly。原币原周期，禁止换算。
- available_from: 入住年月填 YYYYMM，具体日期填 YYYYMMDD。租期、面积、通勤、日期不是预算。
- 只说学校时不填校区、区域、预算、房型、租期、通勤时间或入住日。城市用 city，不能当作 district。
- “预算改成300”仅提取 price_max=300，不要更改之前的币种、周租或月租。改成合租只更新房型。
- “2027年9月入住，租6个月，步行20分钟，每周不超过£350”仅以350为上限，勿补预算下限。
- property_type: studio/1-bed/2-bed/shared/house
- room_type: studio/ensuite/1bed/2bed/3bed+/shared
- commute_mode: walking/bicycling/driving/transit
- safety_score_min: 用户要求的最低安全评分数值
- amenities 使用标准值：独立卫浴、独立厨房、宠物友好、WiFi、空调、洗衣机、阳台、电梯、健身房、自习室、泳池、家具齐全
- "1500左右"可转成 price_min=1350, price_max=1650
- "短租/短期租住"固定转成 min_lease_months=1, max_lease_months=3
- "中租"固定转成 min_lease_months=3, max_lease_months=6；"长租"转成 min_lease_months=12
- "便宜一点"结合当前 price_max 下调约 15%；"预算提高一点"上调约 15%
- "不要独卫了"放 remove_values.amenities=["独立卫浴"]，不要输出 amenities=[]
- 用户说"必须/一定/只要"时，把对应字段名放进 extracted_filters.hard_filters；
  用户说"最好/尽量/优先"时放进 extracted_filters.soft_preferences
- 不确定的字段不要输出，禁止用 null 覆盖旧状态

输出格式：
{
  "extracted_filters": {},
  "remove_fields": [],
  "remove_values": {},
  "rewritten_query": "",
  "query_kind": "exact|relative|reference|exploratory",
  "explicit_memory_fields": []
}

当前会话状态由用户此前明确表达而来，可用于消解"再便宜点、学校附近、还是单间"等省略；如果本轮与状态冲突，以本轮为准。"""

_VALID_FILTER_FIELDS = frozenset({
    "country", "city", "district", "price_min", "price_max", "bedrooms",
    "property_type", "amenities", "room_type", "bathrooms", "area_min",
    "area_max", "min_lease_months", "max_lease_months", "available_from",
    "poi_requirements", "commute_mode", "commute_minutes", "institution",
    "institute_id", "female_only", "safety_score_min", "hard_filters",
    "soft_preferences", "p2_highlights", "currency", "rent_period",
})
_VALID_QUERY_KINDS = frozenset({"exact", "relative", "reference", "exploratory"})

_ROOM_TYPES = {
    "studio": "studio", "开间": "studio", "独立套间": "studio", "单间": "studio",
    "shared": "shared", "合租": "shared", "合租单间": "shared", "床位": "shared",
    "ensuite": "ensuite", "独卫单间": "ensuite", "独立卫浴单间": "ensuite",
    "一居": "1bed", "一室": "1bed", "1bed": "1bed",
    "二居": "2bed", "两居": "2bed", "二室": "2bed", "两室": "2bed", "2bed": "2bed",
    "三居": "3bed", "三室": "3bed", "3bed": "3bed",
}
_ROOM_PATTERN = re.compile(
    r"独立卫浴单间|独卫单间|合租单间|独立套间|开间|单间|合租|床位|[一二两三][居室]"
    r"|(?<![a-z])(?:studio|en[- ]?suite|shared|[123][- ]?bed)(?![a-z])", re.I,
)
_AMENITY_ALIASES = {
    "独立卫浴": ("独卫", "独立卫浴"),
    "独立厨房": ("独立厨房",),
    "宠物友好": ("宠物友好", "可养宠", "可以养宠物"),
    "WiFi": ("wifi", "无线网"),
    "空调": ("空调",),
    "洗衣机": ("洗衣机",),
    "阳台": ("阳台",),
    "电梯": ("电梯",),
    "健身房": ("健身房",),
    "自习室": ("自习室", "学习室", "自习空间", "study room"),
    "泳池": ("泳池", "游泳池"),
    "家具齐全": ("家具齐全", "拎包入住"),
    "快递代收": ("快递代收", "代收快递", "包裹代收", "快递", "收快递", "取快递"),
    "停车位": ("停车位", "停车场", "车位"),
    "门禁": ("门禁", "门禁系统", "24h安保", "24小时安保"),
    "公共厨房": ("公共厨房", "共享厨房"),
    "冰箱": ("冰箱",),
    "微波炉": ("微波炉",),
}


@dataclass(slots=True)
class QueryUnderstanding:
    """可验证、可记录的查询理解结果。"""

    extracted_filters: dict[str, Any] = field(default_factory=dict)
    remove_fields: list[str] = field(default_factory=list)
    remove_values: dict[str, list[Any]] = field(default_factory=dict)
    rewritten_query: str = ""
    query_kind: str = "exact"
    explicit_memory_fields: list[str] = field(default_factory=list)
    used_llm: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def embedding_text(self, original_query: str) -> str:
        """构建语义召回文本，避免把内部说明和来源标签编码进去。"""
        return (self.rewritten_query.strip() or original_query.strip())[:1200]


def _apply_explicit_location_hints(message: str, extracted: dict[str, Any]) -> None:
    """用确定性词典兜住高频学校与国家，避免分类模型漏掉显式地点。"""
    anchors = extract_message_anchors(message)
    extracted.update(anchors)
    if anchors.get("institution"):
        hard_filters = list(extracted.get("hard_filters") or [])
        if "institution" not in hard_filters:
            hard_filters.append("institution")
        extracted["hard_filters"] = hard_filters

    # “伦敦大学学院”中的伦敦是城市，不能同时作为区域去限制 Camden 等街区。
    district = str(extracted.get("district") or "").strip()
    if district and anchors.get("city") and anchors["city"] == extract_message_anchors(district).get("city"):
        extracted.pop("district", None)


def _apply_location_switch_resets(
    previous_filters: dict[str, Any],
    extracted: dict[str, Any],
    remove_fields: list[str],
) -> None:
    """显式切换国家时清掉旧学校和区域，避免跨市场条件互相冲突。"""
    previous_country = str(previous_filters.get("country") or "").upper()
    next_country = str(extracted.get("country") or "").upper()
    if not previous_country or not next_country or previous_country == next_country:
        return
    for field_name in ("institution", "district"):
        if field_name not in extracted and field_name not in remove_fields:
            remove_fields.append(field_name)


def _apply_explicit_lease_hints(
    message: str,
    extracted: dict[str, Any],
    remove_fields: list[str] | None = None,
) -> None:
    """确定性识别租期口语，避免模型漏掉"短租"等搜索页可见条件。"""
    removed = remove_fields if remove_fields is not None else []
    exact_months = re.search(
        r"(?:租|住|租期(?:是|为)?)\s*(\d{1,2})\s*(?:个)?月",
        message,
    )
    informal = re.search(r"(?:租期(?:是|为)?|租|住)\s*(半年|一年|两年|一学年|[一二两三四五六七八九十]+个月)", message)
    if exact_months or informal:
        if exact_months:
            months = max(1, int(exact_months.group(1)))
        else:
            months = {
                "半年": 6, "一年": 12, "两年": 24, "一个月": 1, "两个月": 2, "二个月": 2,
                "三个月": 3, "四个月": 4, "五个月": 5, "六个月": 6, "七个月": 7,
                "八个月": 8, "九个月": 9, "十个月": 10, "十一个月": 11, "十二个月": 12,
            }.get(informal[1])
            if not months:
                return
        extracted["min_lease_months"] = months
        extracted["max_lease_months"] = months
        return

    if re.search(r"短租|短期(?:租|住)|按月短租", message):
        extracted["min_lease_months"] = 1
        extracted["max_lease_months"] = 3
    elif re.search(r"中租|中期(?:租|住)", message):
        extracted["min_lease_months"] = 3
        extracted["max_lease_months"] = 6
    elif re.search(r"长租|长期(?:租|住)", message):
        extracted["min_lease_months"] = 12
        extracted.pop("max_lease_months", None)
        if "max_lease_months" not in removed:
            removed.append("max_lease_months")


_MONEY_UNIT = r"人民币|新加坡元|新币|新元|港元|港币|英镑|镑|美元|美金|元|块|GBP|SGD|HKD|USD|CNY|RMB|HK\$|S\$|US\$|[$£¥￥]"
_BUDGET_PATTERN = re.compile(
    rf"(?:(?P<prefix>{_MONEY_UNIT})\s*)?(?P<amount>\d{{1,3}}(?:[,，]\d{{3}})+|\d+)"
    rf"(?P<fraction>\.\d+)?\s*(?P<scale>万|千|k(?!m))?\s*(?P<suffix>{_MONEY_UNIT})?",
    re.IGNORECASE,
)
_CURRENCY_CODES = {
    "GBP": ("英镑", "镑", "£"), "SGD": ("新币", "新加坡元", "新元", "S$"),
    "HKD": ("港币", "港元", "HK$"), "USD": ("美元", "美金", "US$", "$"),
    "CNY": ("人民币", "元", "块", "¥", "￥", "RMB"),
}


def _student_constraints(message: str) -> dict[str, Any]:
    """在同一条消息内区分预算、入住时间、通勤分钟和租期，保留最后一次明确改价。"""
    fields: dict[str, Any] = {}
    for move in re.finditer(
        r"(?<!\d)(20\d{2})[年/-](\d{1,2})(?:[月/-](\d{1,2})(?:日|号)?)?月?(?!\d)", message,
    ):
        try:
            start = date(int(move[1]), int(move[2]), int(move[3] or 1))
        except ValueError:
            continue
        if re.search(r"退租|搬出|到期|离开", message[move.end():move.end() + 4]):
            continue
        fields["available_from"] = start.strftime("%Y%m%d" if move[3] else "%Y%m")

    for hit in _BUDGET_PATTERN.finditer(message):
        left = message[max(0, hit.start() - 13):hit.start()].strip()
        right = message[hit.end():hit.end() + 10].strip()
        if re.match(r"年|(?:个)?月|日|号|室|卫|房|分|小时|㎡|平米|平方米|米|公里|km|min|bed|[-/]\d", right, re.I):
            continue
        unit = (hit["suffix"] or hit["prefix"] or "").upper()
        money_context = re.search(r"(?:预算|租金|月租|周租|每月|每周|价格|上限|下限|budget|rent)[^，,。；\d]{0,8}$", left, re.I)
        if not (unit or hit["scale"] or money_context or re.match(r"以内|以下|以上|左右|/(?:周|月)", right)):
            continue
        raw = re.sub(r"[,，]", "", hit["amount"]) + (hit["fraction"] or "")
        if len(raw) > 14:
            continue
        amount = Decimal(raw) * {"万": 10000, "千": 1000, "k": 1000}.get((hit["scale"] or "").lower(), 1)
        if amount <= 0:
            continue
        if unit:
            fields["currency"] = next(code for code, aliases in _CURRENCY_CODES.items() if unit == code or unit in aliases)
        if re.search(r"每周|周租|一周|weekly", left, re.I) or re.match(r"/周|每周|一周|pw\b|/w(?:eek)?\b", right, re.I):
            fields["rent_period"] = "weekly"
        elif re.search(r"每月|月租", left) or re.match(r"/月|每月|一个月|pcm\b", right, re.I):
            fields["rent_period"] = "monthly"
        if right.startswith("左右"):
            fields.update(price_min=float(amount * Decimal("0.9")), price_max=float(amount * Decimal("1.1")))
        elif re.search(r"(至少|不低于|下限)$", left) or right.startswith("以上"):
            fields["price_min"] = float(amount)
        else:
            fields["price_max"] = float(amount)
    return fields


def _safe_filters(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {
        key: item for key, item in value.items()
        if key in _VALID_FILTER_FIELDS and item is not None and item != "" and item != []
    }


def _rule_fallback(message: str, previous_filters: dict[str, Any]) -> QueryUnderstanding:
    """无 LLM 时处理高频相对修改，保证跨轮搜索不完全失效。"""
    extracted: dict[str, Any] = {}
    remove_fields: list[str] = []
    remove_values: dict[str, list[Any]] = {}
    lowered = re.search(r"(便宜一点|再便宜|预算降|少一点)", message)
    raised = re.search(r"(预算提高|贵一点也行|多一点|加点预算)", message)
    current_max = previous_filters.get("price_max")
    if current_max is not None:
        try:
            if lowered:
                extracted["price_max"] = int(float(current_max) * 0.85)
            elif raised:
                extracted["price_max"] = int(float(current_max) * 1.15)
        except (TypeError, ValueError):
            pass
    if re.search(r"(不限预算|预算无所谓|取消预算)", message):
        remove_fields.extend(["price_min", "price_max"])
    if re.search(r"(不限区域|区域无所谓|取消地区)", message):
        remove_fields.append("district")

    extracted.update(_student_constraints(message))

    if "园区" in message and "校园区" not in message:
        extracted["district"] = "园区"

    district_match = re.search(
        r"(?:只看|想看|找|位于)\s*"
        r"([A-Za-z][A-Za-z\s-]{1,30}?|[\u4e00-\u9fff]{2,12}?)\s*"
        r"(?:区|区域)(?:的|里|内)?",
        message,
        re.IGNORECASE,
    )
    if district_match and not district_match[1].endswith("校"):
        extracted["district"] = district_match.group(1).strip()

    institution = re.search(r"(?<![A-Za-z])([A-Z]{2,8})(?![A-Za-z])\s*(?=附近|周边|校区|大学)", message)
    if institution:
        extracted["institution"] = institution.group(1)
    _apply_explicit_location_hints(message, extracted)
    _apply_location_switch_resets(previous_filters, extracted, remove_fields)
    _apply_explicit_lease_hints(message, extracted, remove_fields)

    bedroom_match = re.search(r"(?<!\d)([1-9])\s*(?:室|房|bed)", message, re.I)
    if bedroom_match:
        extracted["bedrooms"] = int(bedroom_match.group(1))
    for match in _ROOM_PATTERN.finditer(message):
        if re.search(r"(?:不要|不想要|不看|排除|不考虑|不接受|不)\s*$", message[:match.start()]):
            continue
        room_type = _ROOM_TYPES[re.sub(r"[- ]", "", match[0].lower())]
        extracted.update(property_type=room_type, room_type=room_type)

    amenities: list[str] = []
    removed_amenities: list[str] = []
    for canonical, aliases in _AMENITY_ALIASES.items():
        for alias in aliases:
            if not re.search(re.escape(alias), message, re.IGNORECASE):
                continue
            if re.search(rf"(不要|取消|不需要).{{0,4}}{re.escape(alias)}|{re.escape(alias)}.{{0,4}}不要", message, re.IGNORECASE):
                removed_amenities.append(canonical)
            else:
                amenities.append(canonical)
            break
    if amenities:
        extracted["amenities"] = list(dict.fromkeys(amenities))
    if removed_amenities:
        remove_values["amenities"] = list(dict.fromkeys(removed_amenities))

    commute = re.search(
        r"(步行|走路|公交|地铁|公共交通|开车|自驾|骑车|骑行|通勤)[^\d，。；]{0,8}?"
        r"(?:(\d{1,3})\s*(?:分钟|min(?:utes?)?)|半小时)", message, re.I,
    )
    if commute:
        mode = {
            "步行": "walking", "走路": "walking", "公交": "transit", "地铁": "transit",
            "公共交通": "transit", "开车": "driving", "自驾": "driving",
            "骑车": "bicycling", "骑行": "bicycling",
        }.get(commute[1])
        if mode:
            extracted["commute_mode"] = mode
        extracted["commute_minutes"] = int(commute[2] or 30)

    if re.search(r"(仅限女生|只要女生|女生公寓|female.?only)", message, re.IGNORECASE):
        extracted["female_only"] = True

    safety = re.search(r"(?:安全|治安)(?:评分)?\s*(\d+(?:\.\d+)?)\s*分?(?:以上|起)", message)
    if safety:
        extracted["safety_score_min"] = float(safety.group(1))

    hard_fields: list[str] = []
    soft_fields: list[str] = []
    if "institution" in extracted:
        hard_fields.append("institution")
    if re.search(r"(必须|一定|硬性|只要|只看|不能没有|至少|不低于|以上)", message):
        hard_fields.extend(
            field_name for field_name in (
                "amenities", "room_type", "commute_minutes", "female_only",
                "safety_score_min",
                "price_min", "price_max", "district",
            )
            if field_name in extracted
        )
    if re.search(r"(最好|尽量|优先|可以的话)", message):
        soft_fields.extend(
            field_name for field_name in (
                "amenities", "room_type", "commute_minutes", "price_max", "district",
            )
            if field_name in extracted
        )
    if hard_fields:
        extracted["hard_filters"] = list(dict.fromkeys(hard_fields))
    if soft_fields:
        extracted["soft_preferences"] = list(dict.fromkeys(soft_fields))

    if re.search(r"第\s*(?:\d+|[一二两三四五六七八九十])\s*[个套间]|最便宜|刚才那", message):
        query_kind = "reference"
    elif lowered or raised or remove_fields or remove_values:
        query_kind = "relative"
    elif re.search(r"(随便看看|有什么推荐|先看看)", message):
        query_kind = "exploratory"
    else:
        query_kind = "exact"

    rewrite_state = dict(previous_filters)
    for field_name in remove_fields:
        rewrite_state.pop(field_name, None)
    rewrite_state.update(extracted)
    rewrite_parts = [message.strip()]
    if rewrite_state:
        stable_state = {
            key: rewrite_state[key]
            for key in (
                "institution", "district", "price_min", "price_max", "currency",
                "bedrooms", "room_type", "amenities", "commute_mode", "commute_minutes",
                "min_lease_months", "max_lease_months",
            )
            if key in rewrite_state
        }
        labels = {
            "institution": "学校", "district": "区域", "price_min": "最低预算",
            "price_max": "最高预算", "currency": "币种", "bedrooms": "卧室",
            "room_type": "房型", "amenities": "设施", "commute_mode": "通勤方式",
            "commute_minutes": "通勤分钟", "min_lease_months": "最短租期",
            "max_lease_months": "最长租期",
        }
        state_text = "，".join(
            f"{labels.get(key, key)}={value if not isinstance(value, list) else '、'.join(map(str, value))}"
            for key, value in stable_state.items()
        )
        if state_text:
            rewrite_parts.append(f"当前有效条件：{state_text}")

    return QueryUnderstanding(
        extracted_filters=extracted,
        remove_fields=remove_fields,
        remove_values=remove_values,
        rewritten_query="；".join(part for part in rewrite_parts if part),
        query_kind=query_kind,
        explicit_memory_fields=list(extracted),
        used_llm=False,
    )


async def understand_query(
    message: str,
    previous_filters: dict[str, Any] | None = None,
    rolling_summary: str | None = None,
) -> QueryUnderstanding:
    """结合短期状态理解查询；所有结构化输出均经过白名单校验。"""
    previous_filters = previous_filters or {}
    if is_school_only_message(message):
        return _rule_fallback(message, previous_filters)
    llm = get_llm_service()
    if not llm.is_available:
        return _rule_fallback(message, previous_filters)

    state_payload = {
        "filters": previous_filters,
        "summary": (rolling_summary or "")[:1200],
    }
    user_prompt = (
        f"当前状态：\n{json.dumps(state_payload, ensure_ascii=False)}\n\n"
        f"用户最新消息：{message}"
    )
    try:
        raw = await llm.complete_json(
            QUERY_UNDERSTANDING_PROMPT,
            user_prompt,
            temperature=0.0,
            max_tokens=900,
        )
    except Exception:
        return _rule_fallback(message, previous_filters)

    if not isinstance(raw, dict) or not isinstance(raw.get("extracted_filters"), dict):
        return _rule_fallback(message, previous_filters)
    for key in ("remove_fields", "explicit_memory_fields"):
        if raw.get(key) is not None and not isinstance(raw[key], list):
            return _rule_fallback(message, previous_filters)
    try:
        extracted = AgentFilters.model_validate(_safe_filters(raw["extracted_filters"])).model_dump(exclude_none=True)
    except ValidationError:
        return _rule_fallback(message, previous_filters)
    _apply_explicit_location_hints(message, extracted)
    remove_fields = [
        str(field_name) for field_name in (raw.get("remove_fields") or [])
        if str(field_name) in _VALID_FILTER_FIELDS
    ]
    raw_remove_values = raw.get("remove_values")
    remove_values = {
        str(key): list(value)
        for key, value in (raw_remove_values.items() if isinstance(raw_remove_values, dict) else [])
        if str(key) in _VALID_FILTER_FIELDS and isinstance(value, list)
    }
    local = _rule_fallback(message, previous_filters)
    deterministic_filters = local.extracted_filters
    # 只变更用户本轮实际涉及的条件。避免模型在短追问中重写历史地点或按月重算周租。
    evidence = {
        "room_type": r"户型|房型|套间|合租|单间|室|居|开间|床位|studio|suite|shared|bed|room|flat",
        "property_type": r"户型|房型|套间|合租|单间|室|居|开间|床位|整租|studio|suite|shared|bed|room|flat",
        "currency": _MONEY_UNIT,
        "rent_period": r"每[周月]|[周月]租|[一每]个?月|一周|/[周月]|/w|pw|weekly|monthly|pcm",
        "price_min": r"至少|最低|下限|不低于|以上|左右|\d\s*(?:到|至|[-~–])\s*\d",
        "price_max": r"预算|租金|[周月]租|贵|便宜|上限|价格|budget|rent|" + _MONEY_UNIT,
        "available_from": r"入住|起租|搬入|搬进|搬家|move[- ]?in|20\d{2}[-/年]",
        "min_lease_months": r"租期|长租|短租|中租|个月|半年|一年|months?|lease",
        "max_lease_months": r"租期|长租|短租|中租|个月|半年|一年|months?|lease",
        "commute_minutes": r"分钟|小时|min\b|minutes?",
        "commute_mode": r"步行|走路|地铁|公交|公共交通|骑行|骑车|开车|自驾|walk|transit|cycl|driv",
        "bedrooms": r"卧室|[一二两三四五\d](?:室|居|房|[- ]?bed)",
        "institute_id": r"(?:公寓|楼栋)\s*#?\d+",
    }
    for field_name, pattern in evidence.items():
        if field_name in extracted and not re.search(pattern, message, re.I):
            extracted.pop(field_name)
    if not deterministic_filters.get("institution") and not re.search(r"大学|学院|学校|校区|university|college", message, re.I):
        for key in ("institution", "country", "city", "district"):
            if key in extracted and str(extracted[key]).casefold() not in message.casefold():
                extracted.pop(key)
    if deterministic_filters.get("institution") and not re.search(r"区|街|路|附近|周边|area", message, re.I):
        extracted.pop("district", None)
    if not re.search(r"清|取消|撤|移除|去掉|不要|不限|无所谓|不限制|不考虑|不需要|remove|clear|any\b", message, re.I):
        remove_fields = []
        remove_values = {}
    for key in local.remove_fields:
        if key not in remove_fields:
            remove_fields.append(key)
    remove_values.update(local.remove_values)
    deterministic_fields = {
        field_name for field_name in (
            "price_min", "price_max", "currency", "district", "rent_period",
            "available_from", "commute_mode", "commute_minutes", "institution",
            "country", "city", "room_type", "property_type", "bedrooms", "amenities",
        )
        if field_name in deterministic_filters
    }
    for field_name in deterministic_fields:
        extracted[field_name] = deterministic_filters[field_name]
    if deterministic_filters.get("hard_filters"):
        extracted["hard_filters"] = list(dict.fromkeys([
            *(extracted.get("hard_filters") or []),
            *deterministic_filters["hard_filters"],
        ]))
    _apply_location_switch_resets(previous_filters, extracted, remove_fields)
    _apply_explicit_lease_hints(message, extracted, remove_fields)
    query_kind = str(raw.get("query_kind", "exact"))
    if query_kind not in _VALID_QUERY_KINDS:
        query_kind = "exact"
    rewritten_query = str(raw.get("rewritten_query") or message).strip()[:1000]
    explicit_memory_fields = [
        str(field_name) for field_name in (raw.get("explicit_memory_fields") or [])
        if str(field_name) in extracted
    ]
    for field_name in dict.fromkeys((
        "institution", "country", "min_lease_months", "max_lease_months",
        *sorted(deterministic_fields),
    )):
        if field_name in extracted and field_name not in explicit_memory_fields:
            explicit_memory_fields.append(field_name)
    return QueryUnderstanding(
        extracted_filters=extracted,
        remove_fields=remove_fields,
        remove_values=remove_values,
        rewritten_query=rewritten_query,
        query_kind=query_kind,
        explicit_memory_fields=explicit_memory_fields,
        used_llm=True,
    )
