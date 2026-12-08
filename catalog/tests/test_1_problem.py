"""문제 1 상품 목록 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

목록을 한 번 여는 쿼리 수가 상품 수와 무관해야 한다(N+1이 없다).
"""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.models import Store
from catalog.tests.factories import make_products
from catalog.tests.pages import read_rows

LIMIT = 8  # 검증 기준 G1: 쿼리 8개 이하


class QueryCountTest(TestCase):
    def open_list(self):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        return len(captured.captured_queries), len(read_rows(response.content))

    # 목록을 여는 쿼리 수가 상품 수와 무관하다
    def test_g1_query_count_independent_of_products(self):
        first = make_products(5)
        small, small_rows = self.open_list()
        make_products(20, category=first[0].category, stores=list(Store.objects.all()))
        large, large_rows = self.open_list()
        self.assertEqual((small_rows, large_rows), (5, 25), "목록에 상품 5개 → 25개가 보여야 한다")
        self.assertTrue(
            large == small and large <= LIMIT,
            f"상품 5개 → 쿼리 {small}개, 상품 25개 → 쿼리 {large}개({large - small}개 증가) — 증가 0개 · {LIMIT}개 이하여야 한다",
        )
