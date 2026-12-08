"""문제 2 회원가 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 보는 금액은 docs/rules-2.md의 규칙(P1~P4)으로 계산한 값이다. 지금 화면 값을 베끼지 않는다.
화면에 보이는 글자(목록 표 · 상세 · 장바구니 · 주문 완료 · 머리글)와 저장된 주문으로만 확인한다.
장바구니 단가가 규칙과 다른 것은 지금 알려진 버그라 재현 테스트 C1에서 확인한다.
"""

import re

from django.test import TestCase

from catalog.models import Order, OrderLine
from catalog.tests.factories import make_category, make_product
from catalog.tests.pages import read_rows
from catalog.tests.pricing_flow import screen_prices, set_tier

GOLD_RATE = 10  # 업무 규칙 2: 지금 골드 할인율(%) — 설정값은 운영팀이 정하고 개발에서 바꾸지 않는다(제약 3)


def rule_price(price, rate=GOLD_RATE):
    """업무 규칙 P2: 정가 × (100 − 할인율) ÷ 100, 10원 미만 버림."""
    discounted = price * (100 - rate) // 100
    return discounted // 10 * 10


def won(amount):
    return f"{amount:,}원"


def text_of(html, element_id):
    found = re.search(rf'id="{element_id}"[^>]*>(.*?)</', html, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", "", found.group(1)).split()) if found else ""


def line_rows(html):
    """장바구니 · 주문 완료 표의 줄(data-line)을 {slug: 칸} 으로 읽는다."""
    return {row["slug"]: row for row in read_rows(html.replace("<tr data-line=", "<tr data-product="))}


class PriceDataMixin:
    def setUp(self):
        self.bread = make_category("하드빵", "hard-bread", display_order=1)
        # 4,350: 할인 후 3,915 → 버림 3,910 / 반올림이면 3,920 (결과가 갈리는 바로 그 값)
        self.walnut = make_product("호두 깜빠뉴", self.bread, price=4350, slug="walnut-campagne")
        # 4,160: 할인 후 3,744 → 버림 3,740 / 반올림도 3,740 (한 칸 넘은 값)
        self.rye = make_product("호밀빵", self.bread, price=4160, slug="rye")
        # 5,000: 나누어떨어짐 → 4,500 / 2,990: 2,691 → 2,690
        self.loaf = make_product("버터 식빵", self.bread, price=5000, slug="butter-loaf")
        self.bun = make_product("단팥빵", self.bread, price=2990, slug="red-bean-bun")

    def page(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, f"{url} 화면이 열려야 한다")
        return response.content.decode("utf-8")

    def order(self, tier, items):
        """등급을 고르고 장바구니에 담은 뒤 주문까지 한다 → (장바구니 화면, 주문 완료 화면)."""
        set_tier(self.client, tier)
        self.client.post("/cart/clear/")
        for slug, quantity in items:
            self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
        cart = self.page("/cart/")
        done = self.client.post("/order/", follow=True)
        self.assertEqual(done.status_code, 200, "주문 완료 화면이 열려야 한다")
        return cart, done.content.decode("utf-8")


class BasicTierTest(PriceDataMixin, TestCase):
    # 일반 등급에는 모든 화면에서 정가가 보인다
    def test_p1_basic_sees_list_price_everywhere(self):
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="basic")
        expected = {
            "list": "4,350원", "detail": "4,350원", "cart_unit": "4,350원", "cart_line": "8,700원",
            "cart_total": "8,700원", "order_unit": "4,350원", "order_total": "8,700원", "banner": "",
        }
        self.assertEqual(seen, expected, "일반 등급, 정가 4,350원 × 2개 → 모든 화면 정가 4,350원 · 합계 8,700원 · 배너 없음")

    # 일반 등급에는 모든 화면에서 정가가 보인다
    def test_p1_same_product_basic_and_gold_differ(self):
        set_tier(self.client, "basic")
        basic = self.page("/products/walnut-campagne/")
        self.assertEqual(text_of(basic, "member-price"), "", "일반 등급 상세에는 회원가 칸이 없어야 한다")
        rows = {r["slug"]: r for r in read_rows(self.page("/products/?category=hard-bread"))}
        self.assertNotIn("member_price", rows["walnut-campagne"], "일반 등급 목록에는 회원가 칸이 없어야 한다")
        set_tier(self.client, "gold")
        gold = self.page("/products/walnut-campagne/")
        self.assertEqual(
            (text_of(gold, "list-price"), text_of(gold, "member-price")), ("4,350원", won(rule_price(4350))),
            "같은 상품을 골드로 보면 정가 4,350원과 회원가 3,910원이 함께 보여야 한다",
        )


class GoldPriceTest(PriceDataMixin, TestCase):
    # 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다
    def test_p2_gold_price_floors_on_list_and_detail(self):
        set_tier(self.client, "gold")
        rows = {r["slug"]: r for r in read_rows(self.page("/products/?category=hard-bread"))}
        for product in (self.walnut, self.rye, self.loaf, self.bun):
            expected = won(rule_price(product.price))
            with self.subTest(정가=product.price):
                self.assertEqual(rows[product.slug]["member_price"], expected, f"목록: 정가 {product.price:,}원 → {expected}")
                detail = self.page(f"/products/{product.slug}/")
                self.assertEqual(text_of(detail, "member-price"), expected, f"상세: 정가 {product.price:,}원 → {expected}")

    # 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다
    def test_p2_gold_price_floors_on_order(self):
        _, done = self.order("gold", [(p.slug, 1) for p in (self.walnut, self.rye, self.loaf, self.bun)])
        lines = line_rows(done)
        for product in (self.walnut, self.rye, self.loaf, self.bun):
            with self.subTest(정가=product.price):
                self.assertEqual(
                    lines[product.slug]["unit_price"], won(rule_price(product.price)),
                    f"주문 완료 단가: 정가 {product.price:,}원 → {won(rule_price(product.price))}",
                )


class LineTotalTest(PriceDataMixin, TestCase):
    # 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다
    def test_p3_cart_line_is_unit_times_quantity(self):
        cart, _ = self.order("gold", [("rye", 1), ("butter-loaf", 2)])
        lines = line_rows(cart)
        amounts = []
        for slug, quantity in (("rye", 1), ("butter-loaf", 2)):
            row = lines[slug]
            unit = int(row["unit_price"].replace(",", "").replace("원", ""))
            self.assertEqual(row["quantity"], str(quantity), f"{slug} 수량 {quantity}")
            self.assertEqual(row["line_total"], won(unit * quantity), f"장바구니 {slug}: 줄 금액 = 표시 단가 × {quantity}")
            amounts.append(unit * quantity)
        self.assertEqual(text_of(cart, "cart-total"), won(sum(amounts)), "장바구니 합계 = 줄 금액의 합")

    # 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다
    def test_p3_order_lines_and_total(self):
        _, done = self.order("gold", [("walnut-campagne", 2), ("butter-loaf", 1)])
        lines = line_rows(done)
        # 3,910 × 2 = 7,820 / 4,500 × 1 = 4,500 → 합계 12,320
        self.assertEqual(lines["walnut-campagne"]["line_total"], won(rule_price(4350) * 2), "호두 깜빠뉴 3,910원 × 2 = 7,820원")
        self.assertEqual(lines["butter-loaf"]["line_total"], won(rule_price(5000) * 1), "버터 식빵 4,500원 × 1 = 4,500원")
        self.assertEqual(text_of(done, "order-total"), won(rule_price(4350) * 2 + rule_price(5000)), "주문 금액 12,320원")


class BannerTest(PriceDataMixin, TestCase):
    # 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다
    def test_p4_banner_shows_applied_rate(self):
        set_tier(self.client, "gold")
        for url in ("/", "/products/", "/products/walnut-campagne/", "/cart/"):
            with self.subTest(화면=url):
                self.assertEqual(text_of(self.page(url), "member-banner"), f"골드 회원 {GOLD_RATE}% 할인", f"{url} 골드 배너")
        set_tier(self.client, "basic")
        for url in ("/", "/products/walnut-campagne/"):
            with self.subTest(화면=url, 등급="일반"):
                self.assertNotIn('id="member-banner"', self.page(url), f"{url} 일반 등급에는 배너가 없어야 한다")


class SavedOrderTest(PriceDataMixin, TestCase):
    # 주문 완료 화면의 금액은 주문 때 저장된 금액과 같다
    def test_p5_order_page_matches_saved_order(self):
        _, done = self.order("gold", [("walnut-campagne", 2)])
        self.assertEqual(Order.objects.count(), 1, "주문 1건이 저장돼야 한다")
        order = Order.objects.get()
        self.assertEqual((order.tier, order.total), ("gold", rule_price(4350) * 2), "저장된 주문: 골드 · 7,820원")
        self.assertEqual(OrderLine.objects.filter(order=order).count(), 1, "주문 줄 1개가 저장돼야 한다")
        self.assertEqual(text_of(done, "order-total"), won(order.total), "주문 완료 화면 금액 = 저장된 주문 금액 7,820원")


class TierSelectTest(PriceDataMixin, TestCase):
    # 머리글에서 고른 회원 등급이 모든 화면에서 유지된다
    def test_p6_tier_choice_kept_on_every_screen(self):
        urls = ("/", "/products/", "/products/walnut-campagne/", "/cart/", "/reservations/new/")
        for tier in ("gold", "basic"):
            set_tier(self.client, tier)
            for url in urls:
                with self.subTest(등급=tier, 화면=url):
                    html = self.page(url)
                    self.assertIn('id="tier-select"', html, f"{url} 머리글에 회원 등급 선택이 있어야 한다")
                    self.assertRegex(html, rf'<option value="{tier}"\s+selected', f"{url} 고른 등급({tier})이 선택돼 있어야 한다")
