# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

코드는 고치지 않았다. 근거는 코드를 직접 연 결과다. `harness/check.py 2`는 테스트 파일이 아직 없어 측정하지 못했다(「테스트 파일 없음」). 그래서 금액은 코드에서 읽은 식으로 직접 계산해, 사람이 본 금액(`docs/request-2.md` 고객 문의 · `notes/problems.md` 요청 2)과 대 보았다. `harness/CONTRACT-2.md` 「재현」 표는 아직 비어 있다.

## 코드 따라가기 (주소 → URL → 뷰 → 템플릿 → 모델)

| 화면 | 주소 → 뷰 (`catalog/urls.py`) | 금액을 계산하는 곳 | 보여 주는 곳 |
|---|---|---|---|
| 상품 목록 | `/products/` → `views.product_list` (`:8`) | 템플릿 필터 `catalog/templatetags/member.py:14-18` `member_price` — 설정 `MEMBER_DISCOUNT_RATES`를 읽고(`:16`) 정수 계산 후 10원 미만 버림(`:17-18`) | `templates/catalog/product_list.html:22` |
| 상품 상세 | `/products/<slug>/` → `shop_views.product_detail` (`:9`) | `catalog/shop_views.py:17-19` — 설정을 읽고(`:17`) 목록과 같은 식을 **다시 적었다**(`:18-19`) | `templates/catalog/product_detail.html:9` |
| 장바구니 | `/cart/` → `shop_views.cart_view` (`:11`) | `catalog/shop_views.py:68-70` — 설정을 읽지 않고 `0.9`를 직접 적었고, `ROUND_HALF_UP`(10원 단위 **반올림**)을 쓴다 | `templates/catalog/cart.html:13 · 15 · 20` |
| 주문 완료 | `/order/` → `shop_views.order_create` (`:14`)가 계산해 `OrderLine` · `Order.total`에 저장 → `/order/<번호>/` → `order_complete` (`:15`)가 저장값을 보여 줌 | `catalog/shop_views.py:91-92` — `0.9`를 직접 적었고 10원 미만 버림 | `templates/catalog/order_complete.html:12 · 14 · 19` |
| 헤더 배너 | 모든 화면: `templates/base.html:57`이 `partials/header_extra.html`을 넣는다 | 계산 없음. `templates/partials/header_extra.html:11`에 문구 「골드 회원 10% 할인」을 직접 적었다 | 같은 줄 |

- 모델(`catalog/models.py:40-49` `Product.price`, `:104-117` `Order` · `OrderLine`)에는 회원가 계산이 없다. 정가와 주문 때 적용한 단가를 저장만 한다.
- 등급은 세션 `member_tier`에 있다(`shop_views.py:32-37` `set_tier`, `context_processors.py:7`).
- 설정: `bakery/settings.py:69` `MEMBER_DISCOUNT_RATES = {"basic": 0, "gold": 10}`.

## 원인

**같은 회원가 계산이 네 곳에 따로 적혀 있고, 그중 둘은 설정을 읽지 않는다.**

1. 장바구니(`shop_views.py:70`)는 **10원 단위 반올림**(`ROUND_HALF_UP`)을 쓴다. 규칙 P2는 10원 미만 **버림**이다 → 장바구니 단가만 다르다.
2. 장바구니(`:70`) · 주문(`:92`)은 할인율 `0.9`를 직접 적어서 설정을 읽지 않는다. 배너(`header_extra.html:11`)는 「10%」를 직접 적었다. 설정을 15%로 바꾸면 이 세 곳은 따라가지 않는다(제약 1 · 2 위반).
3. 설정을 읽는 곳도 두 곳(`member.py:16`, `shop_views.py:17`)이고, 버림 식도 두 번 적혀 있다(`member.py:17-18`, `shop_views.py:18-19`).

## 코드로 계산한 값과 사람이 본 값 (골드 10%, 호두 깜빠뉴 정가 4,350원 × 2개)

| 화면 | 코드에서 읽은 식 | 코드로 계산 | 사람이 본 값 | 규칙 P2 · P3 | 맞나 |
|---|---|---|---|---|---|
| 목록 회원가 | `4350 × (100−10) // 100 = 3915` → `3915 − 5` | 3,910원 | (재현 표 비어 있음) | 3,910원 | 규칙과 같다 |
| 상세 회원가 | 위와 같은 식 | 3,910원 | 3,910원 (요청서 · problems.md) | 3,910원 | 같다 |
| 장바구니 단가 / 합계 | `Decimal(4350 × 0.9) = 3915` → 10원 단위 반올림 → 3920, × 2 | 3,920원 / 7,840원 | 3,920원 / 7,840원 (요청서) | 3,910원 / 7,820원 | **다르다 → 원인 1** |
| 주문 완료 금액 | `int(4350 × 0.9) = 3915` → `// 10 × 10 = 3910`, × 2 | 7,820원 | 7,820원 (요청서) | 7,820원 | 지금은 같다(설정을 안 읽음) |
| 헤더 배너 | 직접 적은 문구 | 「골드 회원 10% 할인」 | (재현 표 비어 있음) | 「골드 회원 10% 할인」 | 지금은 같다(설정을 안 읽음) |

- 코드로 계산한 값이 사람이 본 세 값(3,910 · 3,920/7,840 · 7,820)과 모두 맞아서, 장바구니의 반올림을 화면마다 금액이 다른 원인으로 본다.
- 할인율을 15%로 바꾸었을 때(코드에서 계산, 측정 아님): 목록 · 상세는 `4350 × 85 // 100 = 3697` → 3,690원으로 따라간다. 장바구니(3,920원) · 주문(3,910원) · 배너(10%)는 따라가지 않는다 → 다섯 화면 중 2곳만 따라간다(G1 2/5 예상).
- 검사 도구 기준(`harness/problems/p2_member_price.py:40-43`, 읽기만)으로 세면 지금은 설정 참조 2곳(`member.py:16`, `shop_views.py:17`), 하드코딩 3곳(`shop_views.py:70`, `:92`의 `0.9`, `header_extra.html:11`의 `10%`)이다. 파이썬 주석(`:69`)은 세지 않는다. G2 목표는 1곳 · 0곳이다. (코드를 읽고 센 값이다. 측정은 테스트가 생긴 뒤 `check.py 2 --label before`로 한다.)
- 추측: `int(price × 0.9)`(`:92`)는 부동소수점 계산이라, 정가에 따라 1원 모자란 값이 나와 버림 결과가 10원 달라질 수 있다. 직접 확인하지 않았다.

## 고칠 방법 두 가지

공통: 할인율은 설정 한 곳에서 읽고, 회원가 식(정가 × (100 − 할인율) ÷ 100, 10원 미만 버림)은 함수 하나에만 둔다. 목록 · 상세 · 장바구니 · 주문 · 배너가 모두 그 함수를 부른다. 설정값(10)은 바꾸지 않는다(제약 3). 화면 구성과 「3,910원」 형식은 그대로 둔다(제약 4).

| | 방법 A — 기존 필터 파일을 계산 한 곳으로 쓴다 | 방법 B — 계산 전용 모듈을 새로 만든다 |
|---|---|---|
| 하는 일 | `member.py`의 `member_price`(이미 규칙대로 계산)를 계산 한 곳으로 삼고, 할인율을 돌려주는 필터(예: 등급 → 할인율)를 같은 파일에 더해 설정은 그 안에서만 읽는다. `shop_views.py`의 상세 · 장바구니 · 주문이 이 함수를 불러 쓴다. 배너는 그 필터로 할인율을 받아 적는다 | 새 `catalog/pricing.py`에 할인율 · 회원가 함수를 두고, `member.py` 필터 · `shop_views.py` 세 곳이 이것을 부른다. 배너는 `context_processors.py`가 할인율을 넘기거나 필터로 받는다 |
| 바꾸는 파일 | `catalog/shop_views.py` · `catalog/templatetags/member.py` · `templates/partials/header_extra.html` (**3개**) | `catalog/pricing.py`(새 파일) · `catalog/shop_views.py` · `catalog/templatetags/member.py` · `templates/partials/header_extra.html` (+ 배너를 컨텍스트로 넘기면 `catalog/context_processors.py`) (**4~5개**) |
| 화면 값 | 목록은 지금 함수를 그대로 써서 값이 같다. 상세 · 주문(10%)도 같은 값이다. 장바구니만 3,920 → 3,910원으로 바뀐다(이번 수정의 목적) | A와 같다 |
| 위험 | 뷰가 `templatetags` 모듈을 불러 쓰는 모양이 된다(동작에는 문제가 없다). 버림 규칙이 템플릿 필터 파일에 남는다. 이 파일이 제약 2의 「화면 코드」인지는 사람이 판단한다 | 파일이 하나 늘고 계산이 옮겨 가 바뀌는 줄이 많다. 계산 위치는 가장 분명하다 |
| G1 · G2 (예상) | 5/5 · 설정 참조 1곳 · 하드코딩 0곳 | 같다 |

- 둘 다 업무 규칙의 제약 1 · 3 · 4를 지킨다. 제약 2(뷰 · 템플릿에 숫자 · 버림 규칙을 적지 않음)도 둘 다 지킨다. 뷰 · 템플릿에서 식이 빠진다.
- **추천: 방법 A.** 화면 값을 그대로 두면서 바꾸는 파일이 3개로 더 적다. 목록이 이미 규칙대로 계산하는 함수를 그대로 쓰니, 목록 값이 바뀔 위험이 가장 작다.
- 뺀 방법: 장바구니 `:70`의 반올림만 버림으로 고치기(1개 파일). C1은 맞지만 `0.9` · `10%`가 남아 15%로 바꿀 때 따라가지 않는다(완료 조건 2 · 제약 1 · 2 위반).

## 쓰는 곳 검색 (바꿀 코드마다)

| 바꿀 코드 | 검색어 | 쓰는 곳 |
|---|---|---|
| `member.py` `member_price` 필터 | `member_price` | `templates/catalog/product_list.html:2`(`{% load member %}`) · `:22`(목록 회원가 칸). 다른 템플릿은 쓰지 않는다. `product_detail.html:9`의 `member_price`는 뷰가 넘긴 변수다 |
| 설정 | `MEMBER_DISCOUNT_RATES` | 앱 코드는 `member.py:16` · `shop_views.py:17`뿐이다(`bakery/settings.py:69`는 정의) |
| `shop_views.product_detail` | `product_detail` | `catalog/urls.py:8` → 상품 상세 |
| `shop_views.cart_view` | `cart_view` · `"catalog:cart"` | `catalog/urls.py:11` → 장바구니. `cart_add`(`:50`) · `cart_clear`(`:56`)가 장바구니로 돌아온다 |
| `shop_views.order_create` | `order_create` | `catalog/urls.py:14` → 저장 후 주문 완료(`order_complete`, `:15`)가 저장값을 보여 준다 |
| `partials/header_extra.html` | `header_extra` | `templates/base.html:57` 한 곳. `base.html`을 쓰는 화면: 홈 · 상품 목록 · 상세 · 장바구니 · 주문 완료(`templates/catalog/*`), 픽업 예약 · 예약 완료(`templates/reservations/new.html` · `done.html`) |

## 범위

- **바꿀 파일**: `catalog/shop_views.py` · `catalog/templatetags/member.py` · `templates/partials/header_extra.html`
- **건드리지 않을 파일**과 이유:
  - `bakery/settings.py` — 설정값은 운영팀이 바꾼다(제약 3).
  - `catalog/views.py` · `catalog/models.py` · `templates/catalog/product_list.html` — 문제 1에서 고친 목록 코드다. 목록 회원가는 필터를 그대로 부르므로 이 파일들은 바꿀 일이 없다.
  - `templates/catalog/product_detail.html` · `cart.html` · `order_complete.html` — 뷰가 넘기는 변수 이름(`member_price` · `unit_price` · `line_total` · `total`)을 그대로 두면 바꿀 일이 없다(제약 4).
  - `catalog/context_processors.py` — 등급과 `show_member_price`만 넘긴다. 방법 A에서는 배너가 필터로 할인율을 받으므로 바꾸지 않는다.
  - `catalog/templatetags/bakery_format.py` — 금액 형식(제약 4)이고 강사가 제공한 파일이다.
  - `reservations/` 전체 · seed · `bakery/diagnostics.py` · `harness/` · 제공 테스트 도구 — 다른 문제이거나 고치지 않는 파일이다.
- **고친 코드가 닿는 화면**: 상품 목록(회원가 칸) · 상품 상세(회원가) · 장바구니(단가 · 줄 금액 · 합계) · 주문 완료(단가 · 줄 금액 · 주문 금액, 저장된 주문) · `base.html`을 쓰는 모든 화면의 머리글(골드 배너 · 회원 등급 선택) — 홈과 픽업 예약 · 예약 완료 화면 포함.
- **영향 요약**: 파일 3개를 바꾸면 상품 목록 · 상세 · 장바구니 · 주문 완료의 골드 회원가와 금액 계산, 그리고 모든 화면(픽업 예약 화면 포함) 머리글의 골드 배너가 영향을 받는다.

## 지킬 기능 후보

| 기능 (화면의 말) | 검증 기준 번호 | `notes/keep-2.md`에 있나 |
|---|---|---|
| 일반 등급에는 목록 · 상세 · 장바구니 · 주문에서 정가가 보이고 회원가 칸 · 배너가 없다 | P1 | 있다(예시 줄) |
| 목록 · 상세 · 장바구니 · 주문의 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 — 버림 · 반올림이 갈리는 정가(4,350원) | P2 | **없다** |
| 장바구니 · 주문의 줄 금액 = 단가 × 수량, 합계 · 주문 금액 = 줄 금액의 합 — 수량 2개 이상 | P3 | **없다** |
| 헤더 배너의 할인율 = 실제 적용 할인율 | P4 | **없다** |
| 주문하면 저장된 주문 금액이 주문 완료 화면 금액과 같다 | 새 기능(P3에 붙일 수 있다) | **없다** |
| 머리글의 회원 등급 선택(일반 · 골드)이 모든 화면에서 동작한다 — 픽업 예약 화면 포함 | 새 기능 | **없다** |
