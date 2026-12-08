# 문제 1 원인 분석 — 상품 목록이 느리다

코드는 고치지 않았다. 근거는 코드를 직접 연 결과이고, 쿼리 수는 `harness/measure.py 1 --label before`로 직접 쟀다(103 · 603 · 3,002개).

## 원인

- `catalog/views.py:29`는 상품만 가져온다(`select_related` · `prefetch_related` 없음).
- `templates/catalog/product_list.html`이 상품마다 값을 불러 쿼리가 나간다.

| 템플릿 | 부르는 것 | 상품당 쿼리 | 정의 |
|---|---|---|---|
| `:20` | `product.category.name` | 1 | 종류를 따로 읽는다 |
| `:23` | `ingredient_names` | 1 | `models.py:52` `ingredients.order_by("name")` |
| `:24` | `stock_total` | 1 | `models.py:60` `stocks.filter(...).aggregate` |
| `:27` | `rating_summary` ×2 | 2 | `models.py:66` `reviews.filter(...).aggregate` — 한 줄에서 두 번 부른다 |

- 코드에서 읽은 쿼리 수와 잰 숫자(`harness/results/1/measure-repro.json`)를 맞춰 보았다.

| 화면 | 코드로 계산 | 잰 값 | 맞나 |
|---|---|---|---|
| 케이크(20개) | 20 × 5 + 상품 1 + `category_nav` 1 + 종류 조회 1(`views.py:33` `get_object_or_404`) = 103 | 103 | 맞다 |
| 식빵(120개) | 120 × 5 + 3 = 603 | 603 | 맞다 |
| 전체(600개) | 600 × 5 + 상품 1 + `category_nav` 1 = 3,002 | 3,002 | 맞다 |

- 세 화면 모두 계산과 잰 값이 같아서 이 코드를 원인으로 본다.
- 쿼리 수가 상품 수에 비례해서 상품이 늘수록 시간도 함께 는다.
- 모델 속성이 `.filter()` · `.order_by()`로 새 쿼리를 만들기 때문에, 뷰에서 `prefetch_related`만 붙이면 미리 가져온 값을 쓰지 않는다. 속성도 함께 바꿔야 한다.

## 방법 두 가지 비교

| | 방법 A — 모델 속성이 미리 가져온 값을 쓴다 | 방법 B — 뷰에서 값을 계산해 템플릿에 넘긴다 |
|---|---|---|
| 하는 일 | 뷰가 `select_related` · `prefetch_related`로 가져오고, 속성 세 개가 그 값으로 계산한다 | 뷰가 `annotate`(집계)와 `prefetch`로 상품마다 값을 만들고, 템플릿이 그 값을 쓴다 |
| 바꾸는 파일 | `catalog/views.py` · `catalog/models.py` (2개) | `catalog/views.py` · `templates/catalog/product_list.html` (2개) |
| 화면 값 | 속성 이름이 같아 템플릿은 그대로다. R3 · R4 · R5 계산 코드가 모델 한 곳에 남는다 | 재료 줄임 · 별점 반올림(`ROUND_HALF_UP`)을 뷰에서 다시 짜야 한다. 상세와 목록의 계산이 둘로 갈린다 |
| 위험 | 상세가 같은 속성을 쓴다. 미리 가져온 값이 없을 때의 동작을 지금과 같게 두어야 한다 | 재고 · 리뷰를 한 쿼리에서 합치면 행이 곱해져 값이 틀어질 수 있다. 템플릿이 바뀐다 |
| 쿼리(예상) | 5개(상품 · 재료 · 재고 · 리뷰 · 종류 필터) | 4~5개 |

- 파일 수는 둘 다 2개다. 파일 하나만 고치는 방법은 없다: 속성에는 값을 넣을 수 없고(`models.py:51` 등은 읽기 전용 `@property`), 뷰만 바꾸면 템플릿이 속성을 부를 때마다 새 쿼리가 나간다.
- 파일 수가 같으므로 화면(템플릿)을 건드리지 않고 계산을 한 곳에 두는 A를 추천한다. 단, 상세의 별점(`product_detail.html:21`)이 A의 영향권이다.

## 추천 (방법 A)

1. `views.py`에서 `select_related("category")`와 `prefetch_related`를 쓴다. 재료, 영업 매장 재고(`store__is_open=True`), 숨기지 않은 리뷰(`is_hidden=False`)를 `Prefetch(..., to_attr=...)`로 가져온다.
2. `models.py`의 세 속성은 `to_attr` 값이 있으면 그것으로 계산하고, 없으면 지금 쿼리로 돌아간다. 상세 화면 등 다른 곳은 그대로 동작한다.
3. 재료는 이름 순으로 정렬한다. DB와 파이썬 모두 코드 포인트 순이라 가나다 순서는 같다(추측 — 테스트로 확인).
4. 별점은 지금의 `Decimal` + `ROUND_HALF_UP` 계산을 그대로 쓴다. `round()`나 DB 평균(`Avg`)은 쓰지 않는다(업무 규칙의 「용어 · 참고」).
5. 예상 쿼리: 상품 1 + 재료 1 + 재고 1 + 리뷰 1 + 종류 필터 1 = 5개. G1 기준(8개 이하)에 맞는다.

고르지 않은 방법

- 재고 · 리뷰를 `annotate(Sum)`로 한 쿼리에 합친다: 두 집계가 서로의 행을 곱해 값이 틀어질 수 있다.
- 페이지 나누기, 결과 저장: 제약 1 · 2에 어긋난다.

## 바꿀 파일의 근거 — 쓰는 곳 검색 결과

`grep -rn <이름> .`(`.venv` · 마이그레이션 · 측정 기록 제외)로 찾은 전부다.

| 찾은 이름 | 정의 | 쓰는 곳 |
|---|---|---|
| `ingredient_names` | `models.py:52` | `product_list.html:23` |
| `stock_total` | `models.py:60` | `product_list.html:24` |
| `rating_summary` | `models.py:66` | `product_list.html:27` · `product_detail.html:21` |
| `product_list`(뷰) | `views.py:27` | `urls.py:9`(연결) · `views.py:40`(`product_list.html`을 그린다) |
| `category_nav` | `views.py:9` | `views.py:22`(홈) · `views.py:37`(목록) |
| `select_related`(기존 사용) | — | `shop_views.py:25 · 106` · `reservations/views.py:20 · 21 · 31` · `reservations/status.py:23` · `reservations/seeding.py:44` — 모두 목록과 다른 쿼리 |

- `views.py`: 목록의 상품 쿼리가 만들어지는 곳은 `views.py:29-34`뿐이다. 미리 가져오기를 붙일 자리가 여기밖에 없다. 모델의 기본 쿼리에 붙이면 `shop_views.py:15 · 42 · 62 · 82` · 예약 화면까지 바뀐다.
- `models.py`: 상품마다 나가는 쿼리가 세 속성의 정의 안에 있다. 속성이 미리 가져온 값을 쓰지 않으면, 뷰에서 가져와도 쿼리가 줄지 않는다. 세 이름의 정의는 이 파일에만 있다.
- 템플릿은 안 바꾼다: 속성 이름과 값이 같으면 `product_list.html` · `product_detail.html`은 그대로 동작한다.
- `category_nav()`는 안 바꾼다: 홈과 목록이 함께 쓰고, 쿼리 1개로 고정이라 상품 수와 무관하다.
- 검색에서 `.py` 말고 `harness/`의 문제 1 파일(`harness/problems/`)도 나왔다. 검증 도구라 근거로 쓰지 않았다.

## 범위

- 바꿀 파일: `catalog/views.py` · `catalog/models.py`
- 건드리지 않을 파일: `product_list.html` · `product_detail.html` · `catalog/shop_views.py` · seed · `bakery/diagnostics.py` · 회원가 칸 관련 파일 · `reservations/`
- 닿는 화면: 상품 상세(`product_detail.html:21`이 `rating_summary`를 쓴다). `shop_views.py:14-28`의 상세 뷰는 별도 쿼리로 재료 · 재고 · 리뷰를 읽어서 영향이 없다.
- `ingredient_names` · `stock_total`은 목록 템플릿에서만 쓴다. `rating_summary`는 목록과 상세가 함께 쓴다.

## 지킬 기능 후보 (`notes/keep-1.md`에 없는 것은 더해야 한다)

- R1 ~ R5, R7: 바꿀 코드가 직접 계산한다.
- 종류를 골랐을 때 그 종류 상품만 보인다 — 새 기능
- 목록 위쪽의 상품 개수 — 새 기능
- 상품 상세의 별점(목록과 같은 값) — 새 기능
- 숨김 리뷰와 휴업 매장이 섞인 상품 — 영향 기능의 값이 갈리는 데이터

## 확인하지 못한 것

- 추천한 방법 A로 쿼리가 5개가 되는지는 고쳐 봐야 안다(추측). 3 · 4단계에서 확인한다.
- 시간은 참고값이다(식빵 측정값이 111~195ms로 흔들렸다).
