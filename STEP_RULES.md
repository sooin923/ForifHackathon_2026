## 2부. 조리단계 변환 기준 (steps -> schedule_steps)

원문 조리단계(`steps`)를 순서표용 단계(`schedule_steps`)로 바꾸는 기준이다.
**2부 전체**를 AI 프롬프트에 그대로 넣고, 결과는 "5. 예시"의 JSON 형식으로만 받는다. `steps` 원문은 고치지 않는다.

### 1. 단계 쪼개기

**한 단계 = 한 번에 이어서 하는 일 하나.** 아래 중 하나라도 바뀌면 나눈다.

1. 불을 쓰는지 (썰기 -> 볶기)
2. 조리도구 (냄비 -> 팬)
3. 옆에 붙어 있어야 하는지 (볶기 -> 뚜껑 덮고 끓이기)
4. 다른 단계의 결과물이 새로 들어가는지 (소스 볶기 -> 삶은 면을 넣고 섞기). 같은 팬을 계속 써도 나눈다. 썰어둔 재료처럼 `is_prep` 단계의 결과물은 제외한다.

**나누지 않는 경우**

- 여러 재료를 같은 방법으로 손질: "감자와 버섯 썰기" 하나로 둔다.
- 같은 도구에서 쉬지 않고 이어지는 일: "양파를 볶다가 고기를 넣고 볶는다"는 하나로 둔다.

**그 밖의 규칙**

- 원문에 없는 단계는 만들지 않는다. 예외는 물 끓이기뿐이다. "끓는 물에 삶는다"면 `물 끓이기`를 앞에 넣는다. 원문에 물 끓이기가 이미 있으면 또 만들지 않는다.
- 설명은 "재료 + 동작하기"로 쓴다. 앞에서 만든 재료는 "썰어둔 감자"처럼 상태를 적는다.
- "맛있게 드세요", 그릇에 담기, 장식은 뺀다.

| 원문 | 변환 |
| --- | --- |
| 감자와 버섯을 썰고 팬에 볶는다 | 1. 감자와 버섯 썰기 / 2. 썰어둔 감자와 버섯 볶기 |
| 끓는 물에 면을 8분 삶는다 | 1. 물 끓이기 / 2. 면 삶기 |
| 고기를 볶다가 물을 붓고 10분 끓인다 | 1. 고기 볶기 / 2. 물 붓고 끓이기 |
| 스테이크를 굽고 5분간 둔다 | 1. 스테이크 굽기 / 2. 스테이크 쉬게 두기 |

#### depends_on (먼저 끝나야 하는 단계)

- **앞 단계의 결과물을 쓸 때만** 적는다. 원문에 먼저 나온다는 이유만으로 적지 않는다.
- 바로 앞에 필요한 단계만 적는다. 1 -> 2 -> 3이면 3에는 `[2]`만 적는다.
- 필요한 단계가 없으면 `[]`.

#### continuous_from (끊지 않고 이어야 하는 단계)

같은 화구와 같은 도구에서 **앞 단계가 끝나자마자 이어서 해야 할 때만** 그 단계 번호를 적는다. 아니면 null.

- 적는다: 물 끓이기 -> 면 삶기, 물 끓이기 -> 데치기, 고기 볶기 -> 그 냄비에 물 붓고 끓이기
- null: 소스 볶기 -> 삶은 면과 섞기(팬을 잠시 내려둘 수 있음), 고기 굽기 -> 쉬게 두기(화구를 쓰지 않음)
- 적은 번호는 `depends_on`에도 있어야 한다.

### 2. 소요 시간 (minutes)

1 이상의 정수로 쓰고, 아래 순서로 정한다.

1. **원문에 시간이 있으면 그대로** 쓴다. `minutes_estimated: false`
   - "5~7분"은 큰 값 7, "10분 정도"는 10, "1시간"은 60
2. **없으면 아래 표의 값**을 쓴다. `minutes_estimated: true`
3. **표에도 없으면 null**로 두고 사람이 확인한다. `minutes_estimated: null`. 억지로 비슷한 동작의 시간을 쓰지 않는다.

원문의 시간 하나를 여러 단계로 나눴다면 합이 원문과 같게 나누고 `true`로 둔다.

| 동작 | 분 |
| --- | --- |
| 씻기 | 재료 1가지당 1 |
| 썰기 | 재료 1가지당 2 |
| 다지기 | 재료 1가지당 3 |
| 양념 섞기, 버무리기 | 2 |
| 물 끓이기 (500ml 이하) | 5 |
| 물 끓이기 (500ml 초과 또는 모름) | 10 |
| 파스타면 삶기 | 8 |
| 소면, 라면, 우동 삶기 | 4 |
| 채소 데치기 | 2 |
| 마늘, 파 향 내기 | 2 |
| 채소 볶기 | 4 |
| 감자, 당근처럼 단단한 채소 볶기 | 8 |
| 고기 볶기 | 6 |
| 소스 볶기 | 5 |
| 스테이크 굽기 | 6 |
| 생선 굽기 | 10 |
| 두부, 전 부치기 | 6 |
| 계란 프라이 | 3 |
| 국, 찌개 끓이기 | 10 |
| 조림, 찜 | 15 |
| 구운 고기 쉬게 두기 | 5 |
| 완성 직전 섞기 | 2 |

**원문에 시간이 없으면 항상 null인 동작:** 재료 불리기, 재우기, 식히기, 해동하기, 발효하기, 오븐·전자레인지·에어프라이어 조리. 재료와 기기에 따라 차이가 너무 크다.

표의 값은 1~2인분 기준으로 팀이 정한 **예상값**이다. 고기와 생선은 표의 시간이 아니라 실제로 속까지 익었는지 확인해야 하므로, 앱에서도 "예상 시간"으로 표시한다.

### 3. 필드 판단

판단할 수 없으면 null로 둔다. false와 구분한다.

#### uses_burner (화구를 쓰는가)

가스레인지나 인덕션 **화구 위에 올려 불을 켜 두면** true.

- true: 끓이기, 삶기, 데치기, 볶기, 굽기, 부치기, 조리기, 냄비로 찌기
- false: 썰기, 섞기, 재우기, 쉬게 두기, 불 끄고 뜸 들이기, 전자레인지, 오븐, 에어프라이어, 전기밥솥

#### needs_hands (계속 붙어 있어야 하는가)

**2분 동안 다른 일을 해도 괜찮으면** false, 아니면 true.

- true: 썰기, 섞기, 볶기, 굽기, 부치기, 데치기, 저어가며 끓이기
- false: 물 끓이기, 면 삶기, 국·찌개 끓이기, 뚜껑 덮고 조리기, 찌기, 재우기, 불리기, 식히기, 쉬게 두기, 오븐, 전자레인지

손만 비는 것이지 집을 비워도 된다는 뜻은 아니다. 불을 켠 동안에는 부엌에 있어야 한다.

#### cookware (조리도구)

- 원문에 있으면 그대로 쓴다. 없으면 볶기·굽기·부치기는 `팬`, 끓이기·삶기·데치기·찌기는 `냄비`.
- 이어서 쓰는 같은 도구는 같은 이름으로 쓴다. 서로 다른 냄비가 둘이면 `냄비1`, `냄비2`.
- 오븐, 전자레인지 등도 이름을 적는다. 도마, 칼, 그릇은 null.

#### is_prep (불 켜기 전에 할 일인가)

원문에 나온 순서가 아니라 **`depends_on`으로** 판단한다. 아래를 모두 만족하면 true, 아니면 false.

1. `uses_burner`가 false다.
2. 오븐, 전자레인지 같은 가열 조리가 아니다.
3. `depends_on`을 끝까지 거슬러 올라가도 가열 조리 단계가 없다.

- "물이 끓는 동안 마늘을 썬다"의 마늘 썰기: true (물 끓이기의 결과물을 쓰지 않음)
- 스테이크 쉬게 두기: false (굽기에 의존)
- 오븐에 굽기: false

### 4. 방치 등급 (wait_level)

**이 단계가 끝난 결과물을 10분 그대로 두면 어떻게 되는가**로 판단한다.

| 등급 | 기준 | 예시 |
| --- | --- | --- |
| **1** 괜찮음 | 거의 그대로다 | 썬 채소, 양념장, 재워 둔 고기, 나중에 다시 익힐 볶은 채소 |
| **2** 조금 나빠짐 | 식지만 다시 데우면 괜찮다 | 국, 찌개, 소스, 조림, 완성된 채소볶음 |
| **3** 많이 나빠짐 | 데워도 원래대로 안 돌아온다 | 삶은 면, 구운 고기, 튀김, 전, 계란 프라이, 완성된 면 요리 |

- `물 끓이기`는 3으로 둔다. 끓으면 바로 써야 한다.
- 마지막 단계는 완성된 요리를 기준으로 매긴다.
- 모르면 null. 계산할 때 2등급으로 본다.
- 맛과 식감만 보는 등급이다. 1등급이 상온에 오래 둬도 안전하다는 뜻은 아니다. 생고기, 생선, 해산물은 쓰기 직전까지 냉장 보관한다.

### 5. 예시

#### 예시 1

원문: "감자와 버섯을 썰고 팬에 볶는다"

```json
{
  "schedule_steps": [
    {"step_no": 1, "description": "감자와 버섯 썰기", "minutes": 4, "minutes_estimated": true, "uses_burner": false, "cookware": null, "needs_hands": true, "is_prep": true, "wait_level": 1, "depends_on": [], "continuous_from": null},
    {"step_no": 2, "description": "썰어둔 감자와 버섯 볶기", "minutes": 8, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 2, "depends_on": [1], "continuous_from": null}
  ]
}
```

#### 예시 2

원문: "마늘을 썬다. 끓는 물에 파스타면을 8분간 삶는다. 팬에 마늘을 볶아 소스를 만들고 면을 넣어 섞는다."

```json
{
  "schedule_steps": [
    {"step_no": 1, "description": "마늘 썰기", "minutes": 2, "minutes_estimated": true, "uses_burner": false, "cookware": null, "needs_hands": true, "is_prep": true, "wait_level": 1, "depends_on": [], "continuous_from": null},
    {"step_no": 2, "description": "물 끓이기", "minutes": 10, "minutes_estimated": true, "uses_burner": true, "cookware": "냄비", "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [], "continuous_from": null},
    {"step_no": 3, "description": "파스타면 삶기", "minutes": 8, "minutes_estimated": false, "uses_burner": true, "cookware": "냄비", "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [2], "continuous_from": 2},
    {"step_no": 4, "description": "썰어둔 마늘로 소스 볶기", "minutes": 5, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 2, "depends_on": [1], "continuous_from": null},
    {"step_no": 5, "description": "삶은 면과 소스 섞기", "minutes": 2, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 3, "depends_on": [3, 4], "continuous_from": null}
  ]
}
```

#### 예시 3

원문: "스테이크를 굽고 5분간 둔다"

```json
{
  "schedule_steps": [
    {"step_no": 1, "description": "스테이크 굽기", "minutes": 6, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 3, "depends_on": [], "continuous_from": null},
    {"step_no": 2, "description": "스테이크 쉬게 두기", "minutes": 5, "minutes_estimated": false, "uses_burner": false, "cookware": null, "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [1], "continuous_from": null}
  ]
}
```

### 6. 결과 확인

코드로 검사할 것 (실패한 레시피만 다시 요청):

- [ ] 필드가 모두 있고 자료형이 맞는가
- [ ] `minutes`가 1 이상의 정수 또는 null인가
- [ ] `depends_on`, `continuous_from`이 실제 있는 단계를 가리키고 순환하지 않는가
- [ ] `continuous_from`이 `depends_on`에 있고, 두 단계 모두 화구를 쓰며 `cookware`가 같은가
- [ ] `is_prep`이 위의 세 조건과 맞는가

null이 남은 레시피는 사람이 확인하기 전까지 순서표에 쓰지 않는다(`wait_level`의 null은 괜찮다).

사람이 확인할 것:

- [ ] 원문의 조리 동작이 빠지거나 새로 생기지 않았는가
- [ ] 원문에 적힌 시간이 그대로 들어갔는가
- [ ] 동시에 할 수 있는 단계를 `depends_on`으로 잘못 묶지 않았는가
- [ ] 같은 냄비를 이어 쓰는 단계의 `cookware` 이름이 같은가
- [ ] 면, 구운 고기, 튀김의 마지막 단계가 3등급인가
