# Figma 플러그인: 이벤트 페이지 빌더

백엔드가 검증한 Design Spec(JSON)을 받아, LLM 없이 결정적으로 편집 가능한 375px 모바일 이벤트 페이지를 만듭니다.
가상의 디자인 시스템과 더미 데이터를 쓰는 로컬 데모입니다.

## 빌드
    npm install
    npm run build        # dist/code.js, dist/ui.html
    npm run typecheck    # tsc --noEmit
    npm test             # core 단위 테스트 (node:test)

## Figma에서 실행
1. Figma 데스크톱 앱: Plugins -> Development -> Import plugin from manifest... -> `manifest.json` 선택
2. 백엔드를 `http://localhost:8000`에 띄운 뒤 플러그인 실행
3. Spec ID 입력 -> "불러오기" -> "디자인 생성". JSON을 직접 붙여넣어도 됩니다(도서 칸을 비우면 도서 ID로 표시).
4. 일부 섹션만 바꾸려면 페이지 안의 섹션을 선택하고 "선택 섹션만 다시 적용".

첫 실행 때 "Design System" 페이지에 변수(색상)와 마스터 컴포넌트 7종이 만들어지고, 이후에는 재사용합니다.

## 검증 상태
- 빌드, 타입체크, core 단위 테스트만 통과했습니다.
- 실제 Figma에서는 실행해 보지 않았습니다. 컴포넌트 속성 바인딩, 변수 바인딩, 폰트 로드, 오토레이아웃 크기 동작은 미검증입니다.
- manifest의 `id`는 로컬 개발용 자리표시자입니다.
