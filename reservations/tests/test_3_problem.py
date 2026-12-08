"""문제 3 픽업 예약 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

C1 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다(지금은 하루 앞 요일이 막힌다 — 알려진 버그)
C2 하루 한도는 시각이 달라도 그날 합계로 센다(지금은 같은 시각만 더한다 — 알려진 버그)
지금 화면의 결과(월요일 예약 완료 · 한도를 넘긴 예약 완료)를 정답으로 옮기지 않는다. 결과는 docs/rules-3.md로 정한다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일


class ProblemDataMixin:
    def setUp(self):
        bread = make_category("하드빵", "hard-bread", display_order=1)
        self.walnut = make_product("호두 깜빠뉴", bread, price=4350, slug="walnut-campagne")
        self.main = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)  # 월요일 휴무
        self.pangyo = make_pickup_store("판교점", opens=10, closes=20, closed_weekday=1)  # 화요일 휴무
        DailyCapacity.objects.create(store=self.main, product=self.walnut, daily_limit=12)

    def reserve(self, quantity, date, time, store=None):
        with frozen_now(NOW):
            return reserve(self.client, store or self.main, "walnut-campagne", quantity, date, time)

    def prior(self, quantity, when):
        """먼저 있던 예약(화면을 거치지 않고 저장 — 지금 코드의 한도 판단에 기대지 않게)."""
        Reservation.objects.create(store=self.main, product=self.walnut, quantity=quantity,
                                   pickup_at=at(when), created_at=at(NOW))


class ClosedDayTests(ProblemDataMixin, TestCase):
    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_main_store_monday_rejected(self):
        result = self.reserve(2, "2026-12-07", "11:00")  # 월요일
        self.assertEqual(result["message"], "선택한 날(월요일)은 본점 휴무일입니다.")
        self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0})

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_main_store_sunday_accepted(self):
        result = self.reserve(2, "2026-12-06", "11:00")  # 일요일
        self.assertTrue(result["ok"], f"일요일은 본점 휴무가 아니다: 「{result['message']}」")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_other_store_tuesday_rejected(self):
        result = self.reserve(2, "2026-12-08", "11:00", store=self.pangyo)  # 화요일
        self.assertEqual(result["message"], "선택한 날(화요일)은 판교점 휴무일입니다.")
        self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0})

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_other_store_monday_accepted(self):
        result = self.reserve(2, "2026-12-07", "11:00", store=self.pangyo)  # 월요일
        self.assertTrue(result["ok"], f"월요일은 판교점 휴무가 아니다: 「{result['message']}」")


class DailyTotalTests(ProblemDataMixin, TestCase):
    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_other_time_same_day_over_limit_rejected(self):
        self.prior(10, "2026-12-02 11:00")
        result = self.reserve(3, "2026-12-02", "12:00")  # 10 + 3 > 12
        self.assertEqual(result["message"], "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개).")
        self.assertEqual(saved_counts()["reservations"], 1)

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_other_time_same_day_exactly_fills_limit(self):
        self.prior(10, "2026-12-02 11:00")
        result = self.reserve(2, "2026-12-02", "12:00")  # 10 + 2 = 12
        self.assertTrue(result["ok"], f"한도를 딱 채우면 받는다: 「{result['message']}」")

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_seoul_day_edges_count_together(self):
        # 서울 08:00(UTC로는 전날 23:00)과 19:30은 같은 날이다
        self.prior(10, "2026-12-02 08:00")
        result = self.reserve(3, "2026-12-02", "19:30")
        self.assertEqual(result["message"], "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개).")

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_other_day_not_counted(self):
        self.prior(10, "2026-12-03 08:00")  # 다음 날 아침
        self.prior(10, "2026-12-01 19:30")  # 전날 저녁
        result = self.reserve(10, "2026-12-02", "12:00")
        self.assertTrue(result["ok"], f"다른 날의 예약은 세지 않는다: 「{result['message']}」")
