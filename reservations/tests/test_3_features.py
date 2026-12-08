"""문제 3 픽업 예약 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 보는 결과는 docs/rules-3.md의 규칙(RP1~RP6 · 제약 1~3)으로 정한 결과다. 지금 화면 값을 베끼지 않는다.
화면의 결과 문구(#result-message) · 「예약 현황」 표 글자 · 저장된 예약과 알림 수로만 확인한다.

공통 조건: 지금 = 2026-12-01(화) 14:00 서울 시각, 본점 08:00~20:00 월요일 휴무, 호두 깜빠뉴 본점 하루 한도 12개.
휴무 요일 거절(월요일 · 일요일 판단)과 다른 시각의 한도 합산은 지금 알려진 버그라 재현 테스트 C1 · C2가 맡는다.
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일

# 업무 규칙의 안내 문구(제약 3 — 문구와 숫자는 그대로다)
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."  # RP2: 본점 08:00 ~ 20:00 − 30분
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."  # RP3
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."  # RP4
MSG_QTY = "한 번에 1~10개까지 예약할 수 있습니다."  # RP5


def msg_over(left):
    return f"선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 {left}개)."  # RP6


class PickupDataMixin:
    def setUp(self):
        bread = make_category("하드빵", "hard-bread", display_order=1)
        self.walnut = make_product("호두 깜빠뉴", bread, price=4350, slug="walnut-campagne")
        self.rye = make_product("호밀빵", bread, price=4160, slug="rye")  # 한도 행 없음 → 기본 한도 20
        self.main = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)  # 월요일 휴무
        DailyCapacity.objects.create(store=self.main, product=self.walnut, daily_limit=12)

    def reserve(self, quantity, date, time, store=None, slug="walnut-campagne"):
        with frozen_now(NOW):
            return reserve(self.client, store or self.main, slug, quantity, date, time)

    def assertAccepted(self, result, what):
        self.assertTrue(result["ok"], f"{what}: 예약 완료여야 하는데 「{result['message']}」")

    def assertRejected(self, result, message, what):
        self.assertEqual(result["message"], message, what)


class PickupRulesTests(PickupDataMixin, TestCase):
    # 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다
    def test_ok_accepts_and_saves_one_reservation_and_notification(self):
        result = self.reserve(2, "2026-12-02", "11:00")  # 수요일 11:00, 2개
        self.assertAccepted(result, "규칙을 모두 지킨 예약")
        saved = Reservation.objects.get()
        self.assertEqual(result["message"], f"예약 완료: 확인 번호 P{saved.id:05d}")
        self.assertRegex(result["message"], r"^예약 완료: 확인 번호 P\d{5}$")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})
        self.assertEqual((saved.quantity, saved.pickup_at), (2, at("2026-12-02 11:00")))

    # 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다
    def test_ok_each_accepted_reservation_adds_one_of_each(self):
        self.assertAccepted(self.reserve(1, "2026-12-02", "11:00"), "첫 예약")
        self.assertAccepted(self.reserve(1, "2026-12-03", "12:00"), "둘째 예약")
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})

    # 휴무가 아닌 요일의 예약은 지점마다 휴무 요일이 달라도 받는다
    def test_rp1_main_store_accepts_tuesday_to_saturday(self):
        # 본점(월요일 휴무): 12-02(수) ~ 12-05(토), 12-08(화, 7일째)
        for date in ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-08"]:
            self.assertAccepted(self.reserve(1, date, "11:00"), f"본점 {date}")

    # 휴무가 아닌 요일의 예약은 지점마다 휴무 요일이 달라도 받는다
    def test_rp1_other_store_accepts_wednesday_to_saturday(self):
        pangyo = make_pickup_store("판교점", opens=10, closes=20, closed_weekday=1)  # 화요일 휴무
        for date in ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]:
            self.assertAccepted(self.reserve(1, date, "11:00", store=pangyo), f"판교점 {date}")
        self.assertEqual(saved_counts(), {"reservations": 4, "notifications": 4})

    # 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다
    def test_rp2_last_pickup_boundary(self):
        self.assertAccepted(self.reserve(1, "2026-12-02", "19:30"), "마감 30분 전 19:30")
        self.assertRejected(self.reserve(1, "2026-12-02", "19:31"), MSG_HOURS, "19:31은 마감 30분 전을 넘는다")

    # 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다
    def test_rp2_opening_boundary(self):
        self.assertAccepted(self.reserve(1, "2026-12-02", "08:00"), "여는 시각 08:00")
        self.assertRejected(self.reserve(1, "2026-12-02", "07:59"), MSG_HOURS, "07:59는 여는 시각 전")

    # 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다
    def test_rp2_uses_each_store_hours(self):
        pangyo = make_pickup_store("판교점", opens=10, closes=20, closed_weekday=1)  # 10:00~19:30
        self.assertAccepted(self.reserve(1, "2026-12-02", "10:00", store=pangyo), "판교점 10:00")
        self.assertRejected(self.reserve(1, "2026-12-02", "09:59", store=pangyo),
                            "픽업 시각은 10:00~19:30 사이여야 합니다.", "판교점 09:59")

    # 픽업은 지금부터 2시간 뒤부터 받는다
    def test_rp3_lead_time_boundary(self):
        self.assertAccepted(self.reserve(1, "2026-12-01", "16:00"), "정확히 2시간 뒤 16:00")
        self.assertRejected(self.reserve(1, "2026-12-01", "15:59"), MSG_LEAD, "2시간에서 1분 모자란 15:59")

    # 픽업 날짜는 오늘부터 7일 이내만 받는다
    def test_rp4_max_days_boundary(self):
        self.assertAccepted(self.reserve(1, "2026-12-08", "11:00"), "7일째 12-08(화)")
        self.assertRejected(self.reserve(1, "2026-12-09", "11:00"), MSG_DAYS, "8일째 12-09(수)")

    # 픽업 날짜는 오늘부터 7일 이내만 받는다
    def test_rp4_past_date_rejected(self):
        self.assertRejected(self.reserve(1, "2026-11-30", "11:00"), MSG_DAYS, "어제 11-30")

    # 한 번에 1~10개만 받는다
    def test_rp5_quantity_upper_boundary(self):
        self.assertAccepted(self.reserve(10, "2026-12-02", "11:00"), "10개")
        self.assertRejected(self.reserve(11, "2026-12-03", "11:00"), MSG_QTY, "11개")

    # 한 번에 1~10개만 받는다
    def test_rp5_quantity_lower_boundary(self):
        self.assertAccepted(self.reserve(1, "2026-12-02", "11:00"), "1개")
        self.assertRejected(self.reserve(0, "2026-12-02", "12:00"), MSG_QTY, "0개")

    # 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다
    def test_rp6_same_time_over_limit(self):
        self.assertAccepted(self.reserve(10, "2026-12-02", "11:00"), "먼저 10개")
        self.assertRejected(self.reserve(3, "2026-12-02", "11:00"), msg_over(2), "10 + 3 > 한도 12")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다
    def test_rp6_same_time_exactly_fills_limit(self):
        self.assertAccepted(self.reserve(10, "2026-12-02", "11:00"), "먼저 10개")
        self.assertAccepted(self.reserve(2, "2026-12-02", "11:00"), "10 + 2 = 한도 12를 딱 채운다")
        self.assertRejected(self.reserve(1, "2026-12-02", "11:00"), msg_over(0), "한도를 다 채운 뒤 1개")

    # 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다
    def test_rp6_default_limit_without_capacity_row(self):
        # 호밀빵은 한도 행이 없다 → RESERVATION_DEFAULT_DAILY_LIMIT = 20
        self.assertAccepted(self.reserve(10, "2026-12-02", "11:00", slug="rye"), "먼저 10개")
        self.assertAccepted(self.reserve(10, "2026-12-02", "11:00", slug="rye"), "10 + 10 = 기본 한도 20")
        self.assertRejected(self.reserve(1, "2026-12-02", "11:00", slug="rye"), msg_over(0), "20 + 1 > 20")

    # 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다
    def test_prio_quantity_first(self):
        # 11개 + 영업시간 밖 → 수량, 11개 + 8일째 → 수량, 11개 + 월요일(휴무) → 수량
        self.assertRejected(self.reserve(11, "2026-12-02", "19:45"), MSG_QTY, "수량 + 영업시간")
        self.assertRejected(self.reserve(11, "2026-12-09", "11:00"), MSG_QTY, "수량 + 날짜 범위")
        self.assertRejected(self.reserve(11, "2026-12-07", "11:00"), MSG_QTY, "수량 + 휴무")

    # 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다
    def test_prio_date_range_before_hours_and_closed_day(self):
        self.assertRejected(self.reserve(2, "2026-12-09", "19:45"), MSG_DAYS, "8일째 + 영업시간 밖")
        self.assertRejected(self.reserve(2, "2026-12-14", "11:00"), MSG_DAYS, "8일 넘은 월요일(휴무)")

    # 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다
    def test_prio_hours_before_lead_time_and_limit(self):
        self.assertRejected(self.reserve(2, "2026-12-01", "07:00"), MSG_HOURS, "영업시간 밖 + 2시간 이내")
        self.assertAccepted(self.reserve(10, "2026-12-01", "17:00"), "먼저 10개")
        self.assertRejected(self.reserve(3, "2026-12-01", "15:00"), MSG_LEAD, "2시간 이내 + 같은 날 한도")
        self.assertAccepted(self.reserve(10, "2026-12-02", "11:00"), "먼저 10개")
        self.assertRejected(self.reserve(3, "2026-12-02", "19:45"), MSG_HOURS, "영업시간 밖 + 한도")

    # 거절된 예약은 예약도 매장 알림도 저장하지 않는다
    def test_rej_rejections_save_nothing(self):
        cases = [(1, "2026-12-02", "19:31"), (1, "2026-12-01", "15:59"), (1, "2026-12-09", "11:00"), (11, "2026-12-02", "11:00")]
        for quantity, date, time in cases:
            result = self.reserve(quantity, date, time)
            self.assertFalse(result["ok"], f"{date} {time} {quantity}개는 거절이어야 한다")
        self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0})

    # 거절된 예약은 예약도 매장 알림도 저장하지 않는다
    def test_rej_over_limit_saves_nothing_more(self):
        self.reserve(10, "2026-12-02", "11:00")
        self.assertFalse(self.reserve(3, "2026-12-02", "11:00")["ok"], "한도 초과는 거절")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})


def status_rows(html):
    """「예약 현황」 표(#reservation-status)의 행을 [{date, store, product, total, limit, state}]로 읽는다."""
    table = re.search(r'<table[^>]*id="reservation-status"[^>]*>(.*?)</table>', html, flags=re.S)
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", table.group(1), flags=re.S):
        cells = dict(re.findall(r'data-col="(\w+)"[^>]*>(.*?)</td>', tr, flags=re.S))
        if cells:
            rows.append({key: " ".join(re.sub(r"<[^>]+>", "", value).split()) for key, value in cells.items()})
    return rows


class StatusTableTests(PickupDataMixin, TestCase):
    def table(self):
        with frozen_now(NOW):
            response = self.client.get("/reservations/new/")
        self.assertEqual(response.status_code, 200)
        return status_rows(response.content.decode("utf-8"))

    # 화면 아래 「예약 현황」 표는 날짜 · 매장 · 상품별 예약 합계와 하루 한도를 보여 준다
    def test_st_sums_same_day_and_shows_limit(self):
        self.reserve(3, "2026-12-02", "11:00")
        self.reserve(2, "2026-12-02", "12:00")
        self.reserve(1, "2026-12-03", "08:00")  # 서울 08:00 = UTC 전날 23:00 → 그래도 12-03 행
        self.reserve(4, "2026-12-02", "11:00", slug="rye")
        self.assertEqual(self.table(), [
            {"date": "12-02(수)", "store": "본점 (08:00~20:00, 월요일 휴무)", "product": "호두 깜빠뉴",
             "total": "5개", "limit": "12개", "state": "정상"},
            {"date": "12-02(수)", "store": "본점 (08:00~20:00, 월요일 휴무)", "product": "호밀빵",
             "total": "4개", "limit": "20개", "state": "정상"},
            {"date": "12-03(목)", "store": "본점 (08:00~20:00, 월요일 휴무)", "product": "호두 깜빠뉴",
             "total": "1개", "limit": "12개", "state": "정상"},
        ])

    # 화면 아래 「예약 현황」 표는 날짜 · 매장 · 상품별 예약 합계와 하루 한도를 보여 준다
    def test_st_marks_over_limit(self):
        # 표는 판단하지 않고 저장된 예약을 더해 보여 준다: 한도 12개를 넘은 13개가 저장돼 있으면 「한도 초과」
        Reservation.objects.create(store=self.main, product=self.walnut, quantity=12,
                                   pickup_at=at("2026-12-04 11:00"), created_at=at(NOW))
        Reservation.objects.create(store=self.main, product=self.walnut, quantity=1,
                                   pickup_at=at("2026-12-04 12:00"), created_at=at(NOW))
        Reservation.objects.create(store=self.main, product=self.walnut, quantity=12,
                                   pickup_at=at("2026-12-05 11:00"), created_at=at(NOW))
        rows = {row["date"]: (row["total"], row["state"]) for row in self.table()}
        self.assertEqual(rows, {"12-04(금)": ("13개", "한도 초과"), "12-05(토)": ("12개", "정상")})

    # 화면 아래 「예약 현황」 표는 날짜 · 매장 · 상품별 예약 합계와 하루 한도를 보여 준다
    def test_st_empty(self):
        with frozen_now(NOW):
            html = self.client.get("/reservations/new/").content.decode("utf-8")
        self.assertIn("아직 예약이 없습니다.", html)
