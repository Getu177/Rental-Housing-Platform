"""找房模型选择、中文复合需求和推荐事实的离线回归。"""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.core.config import Settings
from app.models.institute import Institute
from app.models.unit_type import RentPeriod, UnitType
from app.models.university import University
from app.services import commute_service, llm_service
from app.services.agentic import query_understanding, router
from app.services.agentic.agents import search_agent
from app.services.agentic.agents.search_agent import (
    _grounded_tokens,
    _recall_before_month,
    _rent_label,
)
from app.services.agentic.context import pack_grounded_candidates
from app.services.agentic.retrieval import candidate_matches_filters

from .test_agent import _create_institute, _create_unit_type, _register_and_login


@pytest.mark.parametrize("provider,model,expected", [
    ("auto", "", "primary"),
    ("auto", "custom", "custom"),
    ("openai", "", "secondary"),
    ("deepseek", "custom", "custom"),
])
def test_agent_model_does_not_change_general_service(monkeypatch, provider, model, expected):
    settings = Settings(
        _env_file=None, AGENT_LLM_PROVIDER=provider, AGENT_CHAT_MODEL=model,
        OPENAI_API_KEY="test-openai", DEEPSEEK_API_KEY="test-deepseek",
        OPENAI_CHAT_MODEL="secondary", DEEPSEEK_CHAT_MODEL="primary",
    )
    monkeypatch.setattr(llm_service, "get_settings", lambda: settings)
    monkeypatch.setattr(llm_service, "AsyncOpenAI", Mock(side_effect=lambda **kw: kw["api_key"]))
    monkeypatch.setattr(llm_service, "_agent_llm_service", None)
    monkeypatch.setattr(llm_service, "_llm_service", None)
    agent = llm_service.get_agent_llm_service()
    assert agent._model == expected
    assert agent._client == ("test-openai" if provider == "openai" else "test-deepseek")
    assert llm_service.get_llm_service()._model == "primary"


def test_pinned_provider_does_not_call_other_account(monkeypatch):
    settings = Settings(_env_file=None, AGENT_LLM_PROVIDER="openai", OPENAI_API_KEY="", DEEPSEEK_API_KEY="test")
    monkeypatch.setattr(llm_service, "get_settings", lambda: settings)
    monkeypatch.setattr(llm_service, "AsyncOpenAI", Mock(side_effect=AssertionError))
    assert not llm_service.LLMService(for_agent=True).is_available


@pytest.mark.parametrize("response", [None, {}, {"extracted_filters": {"price_max": "错误金额"}},
                                      {"extracted_filters": {"price_max": 2027, "rent_period": "monthly"}}])
@pytest.mark.asyncio
async def test_mixed_student_request(monkeypatch, response):
    fake = SimpleNamespace(is_available=response is not None, complete_json=AsyncMock(return_value=response))
    monkeypatch.setattr(query_understanding, "get_llm_service", lambda: fake)
    result = await query_understanding.understand_query(
        "UCL附近，2027年9月15日入住，租6个月，步行20分钟以内，每周预算不超过£350.50"
    )
    filters = result.extracted_filters
    assert filters["institution"] == "UCL"
    assert filters["country"] == "GB"
    assert filters["price_max"] == 350.50
    assert filters["currency"] == "GBP"
    assert filters["rent_period"] == "weekly"
    assert filters["available_from"] == "20270915"
    assert filters["commute_minutes"] == 20
    assert filters["min_lease_months"] == filters["max_lease_months"] == 6


def test_only_money_counts_as_budget():
    parse = query_understanding._student_constraints
    assert parse("租6个月，20分钟内，2027年9月入住") == {"available_from": "202709"}
    assert parse("预算S$2,000，改成1,800新币以内") == {"currency": "SGD", "price_max": 1800}
    assert parse("月租1.2万港币") == {"currency": "HKD", "price_max": 12000, "rent_period": "monthly"}
    assert parse("2027年2月30日入住") == {}


def test_no_cross_period_match_or_month_start_loss():
    unit = SimpleNamespace(id=20, base_rent=Decimal("350.50"), rent_period=RentPeriod.weekly,
                           currency="GBP", available_from=date(2027, 9, 14))
    candidate = {"unit_type": unit, "institute": SimpleNamespace(id=5)}
    matches = lambda **filters: candidate_matches_filters(candidate, filters)
    assert not matches(rent_period="monthly", price_max=1600)
    assert matches(rent_period="weekly", price_max=351, available_from="202709")
    assert matches(available_from="20270914")
    assert not matches(available_from="20270913")
    assert _recall_before_month("20271215") == "202801"
    payload = pack_grounded_candidates(
        query="租房", stage="narrow", filters={}, candidates=[candidate], school="",
        currency="GBP", relaxation_trace=[],
    )
    assert payload["candidates"][0]["facts"]["rent_period"] == "weekly"
    assert _rent_label(unit) == "GBP 350.5/周"
    unit.rent_period = None
    assert _rent_label(unit) == "租金待确认"


def test_recommendation_output_uses_candidate_facts_even_with_fragmented_tokens():
    facts = ["【推荐1】A · Studio：GBP 350/周。"]
    assert _grounded_tokens(["【推", "荐1】虚构公寓，£1/月"], facts) == facts
    assert _grounded_tokens(["【推荐2】不存在"], facts) == []
    assert _grounded_tokens(["月", "租 10", "0 元"], facts) == []
    assert _grounded_tokens(["先看", "通勤。"], facts) == ["先看", "通勤。"]


@pytest.mark.asyncio
async def test_student_search_api_returns_only_available_weekly_match(
    client, session_maker, landlord_register_payload,
):
    user_id, headers = await _register_and_login(client, landlord_register_payload)
    building = await _create_institute(
        session_maker, user_id, country="GB", city="London", district="Camden",
    )
    for name, price, period, day in [
        ("命中户型", "350.50", RentPeriod.weekly, 14),
        ("月租户型", "300", RentPeriod.monthly, 14),
        ("超预算户型", "350.51", RentPeriod.weekly, 14),
        ("晚入住户型", "300", RentPeriod.weekly, 16),
    ]:
        _, uid = await _create_unit_type(
            session_maker, user_id, institute_id=building, price=price, currency="GBP", name=name,
        )
        async with session_maker() as session:
            unit = await session.get(UnitType, uid)
            unit.rent_period = period
            unit.available_from = date(2027, 9, day)
            await session.commit()
    sid = (await client.post("/api/v1/agent/sessions", headers=headers)).json()["session_id"]
    result = await client.post(
        f"/api/v1/agent/sessions/{sid}/messages", headers=headers,
        json={"message": "帮我找英国的房子，2027年9月15日入住，租6个月，每周预算£350.50以内"},
    )
    assert result.status_code == 200
    body = result.json()
    assert [r["property"]["name"] for r in body["recommendations"]] == ["命中户型"]
    assert body["filter_patch"]["rent_period"] == "weekly"
    assert body["filter_patch"]["available_from"] == "20270915"
    assert "GBP 350.5/周" in body["reply"]
    assert "月租户型" not in body["reply"]


@pytest.mark.asyncio
@pytest.mark.parametrize("with_model", [False, True])
async def test_multiturn_school_to_room_and_clear(
    client, session_maker, landlord_register_payload, monkeypatch, with_model,
):
    """让错误的模型抽取和无密钥模式走同一个真实会话，覆盖追问、清空、零结果。"""
    class FakeModel:
        is_available = with_model

        async def complete_json(self, prompt, *_args, **_kwargs):
            if prompt == router.UNIFIED_CLASSIFIER_PROMPT:
                return {"intent": "general"}
            return {
                "extracted_filters": {
                    "institution": "UCLA", "district": "London", "price_max": 2027,
                    "room_type": "ensuite", "currency": "USD", "rent_period": "monthly",
                },
                "remove_fields": ["institution"],
            }

        async def complete_text(self, **_kwargs):
            return "【推荐1】虚构公寓每月£3\n【怎么选】还想看看别的房型吗？"

    for module in (query_understanding, search_agent, router):
        monkeypatch.setattr(module, "get_llm_service", FakeModel)
    monkeypatch.setattr(commute_service, "calculate_commute_batch", AsyncMock(side_effect=TimeoutError))
    user, headers = await _register_and_login(client, landlord_register_payload)
    building = await _create_institute(
        session_maker, user, name="Camden St", country="GB", city="London", district="Camden",
    )
    async with session_maker() as session:
        inst = await session.get(Institute, building)
        inst.latitude, inst.longitude = 51.52, -0.13
        session.add(University(
            name="University College London", name_cn="伦敦大学学院", abbreviation="UCL",
            city="London", country="GB", latitude=51.52, longitude=-0.13,
        ))
        await session.commit()
    for name, price, kind in [("A", "250", "studio"), ("B", "280", "studio"), ("C", "290", "shared")]:
        _, uid = await _create_unit_type(
            session_maker, user, institute_id=building, name=name, price=price,
            currency="GBP", bedrooms=1,
        )
        async with session_maker() as session:
            unit = await session.get(UnitType, uid)
            unit.rent_period = RentPeriod.weekly
            unit.property_type = kind
            unit.available_from = date(2027, 8, 25)
            await session.commit()
    sid = (await client.post("/api/v1/agent/sessions", headers=headers)).json()["session_id"]

    async def turn(message, names):
        response = await client.post(
            f"/api/v1/agent/sessions/{sid}/messages", headers=headers, json={"message": message},
        )
        assert response.status_code == 200
        body = response.json()
        assert "虚构公寓" not in body["reply"]
        assert {r["property"]["name"] for r in body["recommendations"]} == set(names), body["state_summary"]
        return body

    initial = await turn("伦敦大学学院", "ABC")
    assert "district" not in initial["state_summary"]["filters"]
    assert "price_max" not in initial["state_summary"]["filters"]
    await turn("只要Studio，每周不超过260英镑，2027年9月1日入住，租6个月", "A")
    await turn("预算改成300", "AB")
    shared = await turn("改成合租", "C")
    filters = shared["state_summary"]["filters"]
    assert filters["currency"] == "GBP" and filters["rent_period"] == "weekly"
    assert filters["price_max"] == 300 and filters["institution"] == "UCL"
    assert filters["min_lease_months"] == 6 and filters["available_from"] == "20270901"
    detail = await turn("第一套多少钱，最早什么时候入住？", "")
    assert "GBP 290/周" in detail["reply"] and "2027-08-25" in detail["reply"]
    assert detail["state_summary"]["filters"] == filters
    pending = await turn("换个学校", "")
    assert pending["task_boundary"]["relation"] == "clarify"
    assert "哪所学校" in pending["reply"]
    cleared = await turn("清除条件", "ABC")
    assert cleared["state_summary"]["filters"] == {}
    assert cleared["query_rewrite"]["rewritten"] == "清除条件"
    empty = await turn("要带泳池的房子", "")
    assert empty["state_summary"]["filters"]["amenities"] == ["泳池"]
    assert "已保留原筛选条件" in empty["reply"]


def test_chinese_synonyms_and_negative_preferences():
    parse = query_understanding._rule_fallback
    assert parse("不要开间，改成合租单间", {}).extracted_filters["room_type"] == "shared"
    assert parse("伦敦政经，租半年，骑行半小时内", {}).extracted_filters["institution"] == "LSE"
    assert parse("换到港科大，租六个月", {}).extracted_filters["min_lease_months"] == 6
    assert parse("地铁30分钟到校", {}).extracted_filters["commute_mode"] == "transit"
    assert parse("通勤半小时", {}).extracted_filters == {"commute_minutes": 30}
    assert parse("只要 en-suite", {}).extracted_filters["room_type"] == "ensuite"
