"""SpecRecord -> 개발 명세 Markdown. 같은 레코드는 같은 문자열을 만든다."""

import json

from .catalog import Catalog, get_catalog
from .schema import SpecRecord


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_handoff(record: SpecRecord, catalog: Catalog | None = None) -> str:
    catalog = catalog or get_catalog()
    spec, brief = record.spec, record.brief
    out: list[str] = []
    add = out.append

    add("# 개발 명세 (Handoff)\n")
    add("## 버전\n")
    add(f"- spec_id: `{record.spec_id}`")
    add(f"- spec_hash: `{record.spec_hash}`")
    add(f"- schema_version: `{spec.schema_version}`")
    add(f"- design_system_version: `{spec.design_system_version}`")
    add(f"- source: `{record.source}` (시도 {record.attempts}회)")
    add(f"- 규칙 검증: {'통과' if record.validated else '위반 ' + str(len(record.violations)) + '건'}\n")

    add("## 확정 사실\n")
    add(f"- 이벤트 유형: `{brief.event_type}`")
    add(f"- 제목: {brief.title_hint}")
    add(f"- 기간: {brief.period_start} ~ {brief.period_end}" if brief.period_start else "- 기간: 없음")
    add(f"- 혜택: {brief.benefit or '없음'}")
    if brief.conditions:
        add("- 조건:")
        out.extend(f"  - {c}" for c in brief.conditions)
    else:
        add("- 조건: 없음")
    add(f"- 도서: {', '.join(brief.book_ids) if brief.book_ids else '없음'}\n")

    add("## 섹션 순서\n")
    add("| # | id | 디자인 컴포넌트 | 코드 컴포넌트 |")
    add("|---|----|----------------|---------------|")
    for i, s in enumerate(spec.sections, 1):
        add(f"| {i} | `{_cell(s.id)}` | {s.component} | `{catalog.code_component(s.component)}` |")
    add("")

    add("## 섹션별 props\n")
    for s in spec.sections:
        add(f"### `{s.id}` ({s.component})\n")
        add("```json")
        add(json.dumps(s.props.model_dump(mode="json"), ensure_ascii=False, indent=2))
        add("```\n")

    add(f"## 테마 토큰 (`{spec.theme}`)\n")
    add("| 역할 | 토큰 | 값 |")
    add("|------|------|----|")
    colors = catalog.theme_colors(spec.theme)
    for role, token in catalog.theme_roles(spec.theme).items():
        add(f"| {role} | `{token}` | `{colors[role]}` |")
    add("")

    add("## CTA 동작\n")
    for s in spec.sections:
        if s.component == "PrimaryCTA":
            add(f"- 버튼 `{_cell(s.props.label)}`: `{s.props.action}`. {catalog.action_meaning(s.props.action)}")
    add("")

    if spec.period:
        add("## 기간\n")
        add(f"- {spec.period.start} ~ {spec.period.end}\n")
    return "\n".join(out)
