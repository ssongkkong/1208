"""문제 1 상품 목록 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 보는 값은 docs/rules-1.md의 규칙으로 계산한 값이다. 지금 화면 값을 베끼지 않는다.
화면에 보이는 글자(목록 표 · 상세 화면)로만 확인한다.
"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows

RATING_HEAD = re.compile(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", re.S)
ROW_COUNT = re.compile(r'id="row-count">(.*?)</span>', re.S)


class ListPageMixin:
    def list_rows(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, f"{url} 화면이 열려야 한다")
        return read_rows(response.content)

    def detail_rating(self, slug):
        response = self.client.get(f"/products/{slug}/")
        self.assertEqual(response.status_code, 200, f"/products/{slug}/ 화면이 열려야 한다")
        found = RATING_HEAD.search(response.content.decode("utf-8"))
        return " ".join(found.group(1).split()) if found else None


class ActiveOnlyTest(ListPageMixin, TestCase):
    # 판매 중인 상품만 목록에 보인다
    def test_r1_inactive_product_hidden(self):
        cake = make_category("케이크", "cake", display_order=1)
        make_product("가 케이크", cake)
        make_product("나 케이크", cake)
        make_product("라 케이크", cake, is_active=False)
        make_product("다 케이크", cake)
        rows = self.list_rows()
        self.assertEqual(
            names(rows), ["가 케이크", "나 케이크", "다 케이크"],
            f"판매 중 3개 + 판매 중지 1개 → 3줄이어야 하는데 {len(rows)}줄",
        )


class OrderTest(ListPageMixin, TestCase):
    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_category_order_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)  # 표시 순서와 다르게 먼저 만든다
        cake = make_category("케이크", "cake", display_order=1)
        make_product("우유 식빵", bread)
        make_product("호두 롤", cake)
        make_product("녹차 롤", cake)
        self.assertEqual(
            names(self.list_rows()), ["녹차 롤", "호두 롤", "우유 식빵"],
            "케이크(1) 녹차 롤 · 호두 롤 → 식빵(2) 우유 식빵 순서여야 한다",
        )


class IngredientTest(ListPageMixin, TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_three_ingredients_no_suffix(self):
        make_product("재료 셋", self.cake, ingredients=["버터", "밀가루", "달걀"])
        row = by_name(self.list_rows())["재료 셋"]
        self.assertEqual(row["ingredients"], "달걀, 밀가루, 버터", "재료 3개 → 가나다순 3개, 「외」 없음")

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_four_ingredients_suffix(self):
        make_product("재료 넷", self.cake, ingredients=["호두", "버터", "밀가루", "달걀"])
        row = by_name(self.list_rows())["재료 넷"]
        self.assertEqual(row["ingredients"], "달걀, 밀가루, 버터 외 1개", "재료 4개 → 가나다순 3개 + 「외 1개」")

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_five_ingredients_rule_example(self):
        make_product("재료 다섯", self.cake, ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])
        row = by_name(self.list_rows())["재료 다섯"]
        self.assertEqual(row["ingredients"], "달걀, 밀가루, 버터 외 2개", "재료 5개 → 가나다순 3개 + 「외 2개」")


class StockTest(ListPageMixin, TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)
        self.main = make_store("본점")
        self.gangnam = make_store("강남점")
        self.closed = make_store("수원점", is_open=False)

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_open_stores_only(self):
        # 리뷰가 있는 상품: 재고와 리뷰를 한 번에 합치면 합계가 리뷰 수만큼 부풀어 오른다
        make_product("합산", self.cake, stocks=[(self.main, 3), (self.gangnam, 4), (self.closed, 10)], reviews=[5, 4, (1, True)])
        row = by_name(self.list_rows())["합산"]
        self.assertEqual(row["stock"], "7개", "본점 3 + 강남점 4 + 수원점(휴업) 10 → 7개")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_soldout_boundary_zero_and_one(self):
        make_product("영업 0개", self.cake, stocks=[(self.main, 0)])
        make_product("영업 1개", self.cake, stocks=[(self.main, 1)])
        rows = by_name(self.list_rows())
        self.assertEqual(rows["영업 0개"]["stock"], "품절", "영업 매장 재고 0개 → 품절")
        self.assertEqual(rows["영업 1개"]["stock"], "1개", "영업 매장 재고 1개 → 1개")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_closed_store_only_is_soldout(self):
        make_product("휴업 매장만", self.cake, stocks=[(self.main, 0), (self.closed, 5)])
        row = by_name(self.list_rows())["휴업 매장만"]
        self.assertEqual(row["stock"], "품절", "영업 매장 0 + 휴업 매장 5 → 품절")


class RatingTest(ListPageMixin, TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_hidden_excluded_half_up(self):
        make_product("별점", self.cake, reviews=[4, 4, 5, 4, (1, True)])
        row = by_name(self.list_rows())["별점"]
        self.assertEqual(row["rating"], "4.3 (4)", "보이는 리뷰 4 · 4 · 5 · 4 + 숨김 1 → 평균 4.25 → 반올림 4.3, 리뷰 4개")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_zero_and_one_review(self):
        make_product("리뷰 0개", self.cake)
        make_product("리뷰 1개", self.cake, reviews=[4])
        rows = by_name(self.list_rows())
        self.assertEqual(rows["리뷰 0개"]["rating"], "리뷰 없음", "리뷰 0개 → 리뷰 없음")
        self.assertEqual(rows["리뷰 1개"]["rating"], "4.0 (1)", "리뷰 1개(별점 4) → 4.0 (1)")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_hidden_only_is_no_review(self):
        make_product("숨김만", self.cake, reviews=[(5, True)])
        row = by_name(self.list_rows())["숨김만"]
        self.assertEqual(row["rating"], "리뷰 없음", "숨김 리뷰 1개만 → 보이는 리뷰 0개 → 리뷰 없음")


class LinkTest(ListPageMixin, TestCase):
    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_detail(self):
        cake = make_category("케이크", "cake", display_order=1)
        make_product("호두 롤", cake, slug="cake-001")
        row = by_name(self.list_rows())["호두 롤"]
        self.assertEqual(row["href"], "/products/cake-001/", "slug cake-001 → /products/cake-001/")
        response = self.client.get(row["href"])
        self.assertEqual(response.status_code, 200, "링크를 따라가면 상세 화면이 열려야 한다")
        self.assertIn('<h1 id="product-name">호두 롤</h1>', response.content.decode("utf-8"), "상세 화면에 그 상품명이 보여야 한다")


class FreshTest(ListPageMixin, TestCase):
    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_changes_show_on_next_request(self):
        cake = make_category("케이크", "cake", display_order=1)
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("호두 롤", cake, stocks=[(main, 3), (gangnam, 4)], reviews=[4])
        before = by_name(self.list_rows())["호두 롤"]
        self.assertEqual((before["stock"], before["rating"]), ("7개", "4.0 (1)"), "바꾸기 전: 3 + 4 → 7개, 별점 4 → 4.0 (1)")

        Stock.objects.filter(product=product, store=main).update(quantity=8)
        Review.objects.create(product=product, rating=5, is_hidden=False)
        after = by_name(self.list_rows())["호두 롤"]
        self.assertEqual(after["stock"], "12개", "본점 재고 3 → 8로 바꾼 뒤: 8 + 4 → 12개")
        self.assertEqual(after["rating"], "4.5 (2)", "리뷰 5점을 더한 뒤: (4 + 5) ÷ 2 → 4.5 (2)")


class DetailRatingTest(ListPageMixin, TestCase):
    # 상품 상세의 별점도 목록과 같게 보인다
    def test_c1_detail_rating_matches_rule_and_list(self):
        cake = make_category("케이크", "cake", display_order=1)
        cases = {
            "cake-half": ("반올림", [4, 4, 5, 4, (1, True)], "4.3 (4)"),
            "cake-none": ("리뷰 없음", [], "리뷰 없음"),
            "cake-hidden": ("숨김만", [(5, True)], "리뷰 없음"),
            "cake-one": ("한 개", [4], "4.0 (1)"),
        }
        for slug, (name, reviews, _) in cases.items():
            make_product(name, cake, slug=slug, reviews=reviews)
        rows = by_name(self.list_rows())
        for slug, (name, _, expected) in cases.items():
            with self.subTest(slug=slug):
                self.assertEqual(self.detail_rating(slug), expected, f"상세 {name}: 규칙으로 계산한 별점은 {expected}")
                self.assertEqual(rows[name]["rating"], expected, f"목록 {name}: 상세와 같은 {expected}")


class CategoryFilterTest(ListPageMixin, TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)
        self.bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 롤", self.cake)
        make_product("녹차 롤", self.cake)
        make_product("단종 롤", self.cake, is_active=False)
        make_product("우유 식빵", self.bread)

    # 종류를 고르면 그 종류의 판매 중인 상품만 보인다
    def test_c2_category_filter(self):
        self.assertEqual(
            names(self.list_rows("/products/?category=cake")), ["녹차 롤", "호두 롤"],
            "케이크 판매 중 2개(판매 중지 1개 · 식빵 1개 제외)만 가나다순",
        )
        self.assertEqual(names(self.list_rows("/products/?category=bread")), ["우유 식빵"], "식빵 1개만")

    # 목록 위쪽의 상품 개수는 표에 보이는 상품 수와 같다
    def test_c3_row_count(self):
        for url, expected in [("/products/", "3개"), ("/products/?category=cake", "2개")]:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode("utf-8")
                shown = ROW_COUNT.search(html)
                self.assertEqual(shown and shown.group(1).strip(), expected, f"{url} 위쪽 개수는 판매 중 {expected}")
                self.assertEqual(f"{len(read_rows(html))}개", expected, f"{url} 표의 행도 {expected}")
