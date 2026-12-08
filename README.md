# 이벤트 디자인 생성 데모

자연어로 쓴 이벤트 기획을 개발자가 바로 작업할 수 있는 Figma 디자인과 개발 명세로 바꾸는 데모다.

LLM은 Design Spec이라는 JSON을 제안한다. 규칙 검증기가 그 내용을 담당자가 확정한 사실과 대조하고, 디자인 파일은 규칙 기반 렌더러가 만든다. 기간이나 혜택 같은 사실이 틀린 결과물은 승인 단계로 넘어가지 못한다.


![데이터 흐름](docs/flow.png)

노란색은 LLM, 초록색은 규칙, 보라색은 사람이 하는 단계다.

## 동작 방식

1. 담당자가 이벤트 기획을 한 단락으로 입력한다.
2. LLM이 이벤트 유형, 기간, 혜택, 참여 조건을 추출한다. 원문에 없는 값은 지어내지 않고 비워 둔 채 질문으로 남긴다.
3. 담당자가 값을 확정한다. 이후의 검증은 모두 이 값을 기준으로 한다.
4. LLM이 strict JSON Schema에 맞춰 Design Spec을 만든다. Spec에는 좌표나 색상 값이 없고 컴포넌트 이름과 속성만 있다.
5. 검증기가 규칙 15종을 검사한다. 위반이 있으면 위반 목록을 LLM에 돌려주어 최대 2회 다시 만들고, 그래도 실패하면 템플릿에 확정한 사실만 채워 내보낸다.
6. 통과한 Spec으로 HTML 미리보기, 개발 명세, Figma 프레임을 만든다.

![데모 결과](docs/demo.png)

왼쪽부터 HTML 미리보기, 없는 도서 ID를 넣어 승인이 막힌 화면, Figma에 생성된 프레임이다.

## 폴더

| 경로 | 내용 |
|---|---|
| `demo/backend` | FastAPI 파이프라인, 규칙 검증기, HTML 렌더러, 평가 스크립트, 테스트 |
| `demo/web` | 기획 입력부터 승인까지를 다루는 데모 화면 |
| `demo/figma-plugin` | 검증을 통과한 Spec으로 Figma 프레임을 만드는 플러그인 |
| `demo/shared` | 색과 간격, 컴포넌트별 글자 수 한도를 담은 디자인 시스템 파일 |

## 실행

실행 방법은 [demo/README.md](demo/README.md)에 있다. OpenAI API 키가 없어도 템플릿으로 대체하는 경로로 화면 전체가 동작한다.

## 기술 스택

Python, FastAPI, Pydantic, OpenAI Responses API(Structured Outputs), TypeScript, Figma Plugin API.
