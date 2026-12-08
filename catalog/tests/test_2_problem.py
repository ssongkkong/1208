"""문제 2 회원가 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

C1 장바구니 단가가 상세 회원가와 같다(지금은 장바구니만 10원 단위 반올림 — 알려진 버그, 지금 값을 정답으로 옮기지 않는다)
G1 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다
G2 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다
"""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import describe_follow, follow_report, source_report


def rule_price(price, rate):
    """업무 규칙 P2: 정가 × (100 − 할인율) ÷ 100, 10원 미만 버림."""
    return price * (100 - rate) // 100 // 10 * 10


def won(amount):
    return f"{amount:,}원"


class ProblemDataMixin:
    def setUp(self):
        bread = make_category("하드빵", "hard-bread", display_order=1)
        make_product("호두 깜빠뉴", bread, price=4350, slug="walnut-campagne")  # 3,915 → 3,910 (반올림이면 3,920)
        make_product("호밀빵", bread, price=4160, slug="rye")  # 3,744 → 3,740 (한 칸 넘은 값)
        make_product("버터 식빵", bread, price=5000, slug="butter-loaf")  # 4,500
        make_product("단팥빵", bread, price=2990, slug="red-bean-bun")  # 2,691 → 2,690


class CartMatchesDetailTest(ProblemDataMixin, TestCase):
    # 장바구니 단가도 상세 화면의 회원가와 같다
    def test_c1_cart_unit_equals_detail_member_price(self):
        for slug, price in (("walnut-campagne", 4350), ("rye", 4160), ("butter-loaf", 5000), ("red-bean-bun", 2990)):
            seen = screen_prices(self.client, slug, quantity=2, tier="gold")
            expected = rule_price(price, 10)
            with self.subTest(정가=price):
                self.assertEqual(
                    (seen["detail"], seen["cart_unit"], seen["cart_total"], seen["order_total"]),
                    (won(expected), won(expected), won(expected * 2), won(expected * 2)),
                    f"골드, 정가 {price:,}원 2개: 상세 회원가 = 장바구니 단가 = {won(expected)}, 장바구니 합계 = 주문 금액 = {won(expected * 2)}",
                )


class SettingFollowTest(ProblemDataMixin, TestCase):
    # 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다
    def test_g1_all_screens_follow_rate_setting(self):
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            report = follow_report(screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold"))
        following = sum(ok for ok, _ in report.values())
        self.assertEqual(following, len(report), describe_follow(report) + " — 5/5여야 한다(15%: 3,690원 · 7,380원 · 「골드 회원 15% 할인」)")


class SingleSourceTest(TestCase):
    # 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다
    def test_g2_rate_read_once_no_literals(self):
        found = source_report()
        self.assertEqual(
            (len(found["setting_reads"]), len(found["literals"])), (1, 0),
            f"설정 참조 1곳 · 하드코딩 0곳이어야 한다 — 설정 참조 {found['setting_reads']} · 하드코딩 {found['literals']}",
        )
