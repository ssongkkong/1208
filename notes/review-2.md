# 문제 2 코드 리뷰 — review-diff 결과 (baseline-2 기준)

결론: **막는 지적 없음.** 범위 · 기능 보존 · 요청 완료 모두 통과.

## 1. 약속한 범위: 통과
- 바뀐 앱 파일 3개가 CONTRACT-2 「바꿀 파일」과 같다: `catalog/shop_views.py` · `catalog/templatetags/member.py` · `templates/partials/header_extra.html`. (`prompts/p2-fix.md`는 참여자가 고친 것.)
- 테스트 · `harness/`의 `.py` · 제공 테스트 도구 · seed · `bakery/diagnostics.py` · `bakery/settings.py`는 diff에 없다.
- `[범위] 통과 — baseline-2 뒤 바꿀 파일 3개 중 3개 바뀜 · 범위 밖 0개 · 테스트와 검증 도구 그대로`

## 2. 기능 보존: 통과
- `[회귀 테스트] 6개 중 6개 통과` (P1 · P5 · P6 · P2 · P3 · P4)
- `[영향 범위] 바꿀 코드 7곳 → 영향을 받는 기능 9개 · 그중 테스트가 없는 기능 0개`
- 일반 등급: 장바구니 · 주문이 원래 `tier == "gold"`가 아니면 정가를 썼다. 이제 `member_price`가 할인율 0이면 정가를 돌려준다(`member.py:26-27`). 결과가 같다. 등급 값은 `set_tier`(`shop_views.py:30`)가 `TIERS` 안의 값만 받는다.

## 3. 요청 완료: 통과
- C1: 장바구니 단가 3,910원 = 상세 3,910원, 합계 7,820원 = 주문 금액 7,820원
- G1: 15%로 덮어쓰면 다섯 화면 5/5
- G2: 설정 참조 1곳(`member.py:19`) · 하드코딩 0곳
- 제약 1 · 2: 설정은 `discount_rate`에서만 읽고, 뷰 · 템플릿에서 `0.9` · `10%` · `ROUND_HALF_UP`이 빠졌다.
- 제약 3: `bakery/settings.py` 그대로. 제약 4: 금액 형식 · 화면 템플릿 · 넘기는 변수 이름 그대로.
- 테스트 데이터에 맞춘 분기나 상수 없음(`if not rate`는 할인율 0이라는 일반 조건).

## 지적 표

| 구분 | 파일:줄 | 지적 | 고칠 방법 |
|---|---|---|---|
| 막는 지적 | 없음 | 없음 | 없음 |
| 참고 | `catalog/shop_views.py:7` | 뷰가 템플릿 필터 모듈(`templatetags/member`)에서 계산 함수를 가져다 쓴다. 지금은 문제없지만 계산이 커지면 놓을 자리가 어색할 수 있다. | 이번 범위에서는 고치지 않는다. 필요해지면 따로 다룬다(방법 B). |
| 참고 | `harness/results/2/measure-after.json` | 커밋 전에 측정해 코드 표시가 `baseline-2-dirty`다. 비교는 유효하다. | 커밋한 뒤 after만 다시 측정하면 기록이 깔끔하다. before는 다시 재지 않는다. |
