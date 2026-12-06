# 이벤트 디자인 생성 데모 실행 방법

더미 데이터와 가상의 디자인 시스템만 쓴다. 외부 서비스 호출은 OpenAI API 하나뿐이고, 키가 없어도 템플릿 Fallback 경로로 전체 화면이 동작한다.

## 서버 실행

`demo\backend`에서 실행한다.

```
copy .env.example .env
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

실제 LLM을 쓰려면 `.env`의 `OPENAI_API_KEY`에 키를 넣는다. 모델은 `OPENAI_MODEL`로 바꾼다. 브라우저에서 `http://localhost:8000`을 연다.

## 테스트와 평가

```
.venv\Scripts\python -m pytest
.venv\Scripts\python eval\run_eval.py
```

`eval\run_eval.py`는 더미 기획서 10건을 고정 템플릿, 자유 생성, 제약형 세 방식으로 처리하고 `eval\results.json`과 `eval\results.md`를 쓴다. 키가 없으면 `--methods template`만 실행할 수 있다.

## Figma 플러그인

`figma-plugin\README.md`를 따른다. Figma 데스크톱 앱에서 `figma-plugin\manifest.json`을 불러오고, 서버가 켜진 상태에서 웹 화면의 spec_id를 플러그인에 넣는다.

## 제출 PDF 빌드

서버를 켠 상태에서 저장소 루트에서 실행한다.

```
demo\backend\.venv\Scripts\python submission\capture.py
demo\backend\.venv\Scripts\python submission\build.py --applicant "이름"
```

`capture.py`는 화면 스크린샷 3장을 `submission\assets`에 저장한다. Figma 화면은 직접 캡처해 `submission\assets\figma.png`로 저장한다. `build.py`는 스크린샷, 세 방식의 평가 결과, 지원자 이름 중 하나라도 없으면 실패하고, PDF가 5쪽을 넘어도 실패한다. 빠진 항목이 있는 초안은 `--draft`로 만든다.

## 폴더

- `shared\design-system.json`: 토큰과 컴포넌트 한도의 원본. 백엔드와 플러그인이 함께 읽는다.
- `backend\app\schema.py`: Design Spec 계약.
- `backend\app\validator.py`: 규칙 표와 검증기.
- `backend\app\pipeline.py`: 분석, 생성, 수정, Fallback.
- `web\index.html`: 데모 화면.
- `figma-plugin\src`: Figma 플러그인.
