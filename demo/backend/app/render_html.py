"""DesignSpec -> HTML. 순수 함수이고 같은 입력은 같은 바이트를 만든다."""

import html
from typing import Any

from .catalog import Catalog
from .schema import DesignSpec

_FONT_STACK = '"Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo","Segoe UI",sans-serif'


def _e(text: str) -> str:
    return html.escape(text, quote=True)


def _var(token: str) -> str:
    return "--" + token.replace(".", "-")


def _css(spec: DesignSpec, cat: Catalog) -> str:
    tokens = cat.raw["tokens"]
    lines: list[str] = []
    for name, value in tokens["color"].items():
        lines.append(f"{_var('color.' + name)}:{value};")
    for name, t in tokens["type"].items():
        lines.append(f"--type-{name}-size:{t['size']}px;--type-{name}-line:{t['line']}px;--type-{name}-weight:{t['weight']};")
    for name, value in tokens["space"].items():
        lines.append(f"--space-{name}:{value}px;")
    for name, value in tokens["radius"].items():
        lines.append(f"--radius-{name}:{value}px;")
    for role, token in cat.theme_roles(spec.theme).items():
        lines.append(f"--theme-{role.replace('_', '-')}:var({_var('color.' + token)});")
    root = ":root{" + "".join(lines) + "}"
    width = cat.raw["canvas"]["width"]
    pad = cat.raw["canvas"]["padding"]
    rules = f"""
*{{box-sizing:border-box}}
body{{margin:0;background:var(--color-bg-subtle);font-family:{_FONT_STACK};color:var(--color-text-primary);font-size:var(--type-body-size);line-height:var(--type-body-line)}}
.page{{width:100%;max-width:{width}px;margin:0 auto;background:var(--color-bg-page);min-height:100vh}}
section{{padding:var(--space-xl) {pad}px}}
h1,h2,h3,p,ol,ul{{margin:0;padding:0}}
.hero{{background:var(--theme-hero-bg);color:var(--theme-hero-text);padding-top:var(--space-xxl);padding-bottom:var(--space-xxl)}}
.hero .eyebrow{{font-size:var(--type-caption-size);line-height:var(--type-caption-line);font-weight:700;color:var(--theme-hero-sub)}}
.hero h1{{font-size:var(--type-display-size);line-height:var(--type-display-line);font-weight:var(--type-display-weight);margin-top:var(--space-sm)}}
.hero .subtitle{{margin-top:var(--space-md);color:var(--theme-hero-sub)}}
.hero .period{{margin-top:var(--space-lg);font-size:var(--type-caption-size);line-height:var(--type-caption-line);font-weight:700;color:var(--theme-hero-text)}}
.header{{padding-bottom:0}}
.header h2{{font-size:var(--type-title-size);line-height:var(--type-title-line);font-weight:var(--type-title-weight)}}
.header p{{margin-top:var(--space-xs);color:var(--color-text-secondary)}}
.steps{{list-style:none;display:flex;flex-direction:column;gap:var(--space-lg)}}
.steps li{{display:flex;gap:var(--space-md)}}
.steps .num{{flex:none;width:28px;height:28px;border-radius:50%;background:var(--theme-accent);color:var(--theme-on-accent);font-weight:700;display:flex;align-items:center;justify-content:center}}
.steps .t{{font-weight:700}}
.steps .d{{color:var(--color-text-secondary);font-size:var(--type-caption-size);line-height:var(--type-caption-line)}}
.grid{{display:grid;gap:var(--space-md)}}
.grid.cols-2{{grid-template-columns:repeat(2,1fr)}}
.grid.cols-3{{grid-template-columns:repeat(3,1fr)}}
.book{{border-radius:var(--radius-md);padding:var(--space-md);aspect-ratio:3/4;display:flex;flex-direction:column;justify-content:flex-end;overflow:hidden}}
.book .bt{{font-weight:700;font-size:var(--type-body-size);line-height:var(--type-body-line);word-break:keep-all}}
.book .ba{{font-size:var(--type-caption-size);line-height:var(--type-caption-line);margin-top:var(--space-xs);opacity:.85}}
.benefit .card{{background:var(--color-bg-subtle);border:1px solid var(--color-border-default);border-radius:var(--radius-lg);padding:var(--space-xl)}}
.benefit .badge{{display:inline-block;background:var(--theme-accent);color:var(--theme-on-accent);border-radius:var(--radius-sm);padding:2px var(--space-sm);font-size:var(--type-caption-size);line-height:var(--type-caption-line);font-weight:700}}
.benefit h3{{font-size:var(--type-title-size);line-height:var(--type-title-line);font-weight:var(--type-title-weight);margin-top:var(--space-sm)}}
.benefit p{{margin-top:var(--space-xs);color:var(--color-text-secondary)}}
.notice ul{{list-style:disc;padding-left:var(--space-xl);color:var(--color-text-secondary);font-size:var(--type-caption-size);line-height:var(--type-caption-line)}}
.notice li+li{{margin-top:var(--space-xs)}}
.cta button{{width:100%;border:0;cursor:pointer;background:var(--theme-accent);color:var(--theme-on-accent);border-radius:var(--radius-md);padding:var(--space-lg);font-family:inherit;font-size:var(--type-button-size);line-height:var(--type-button-line);font-weight:var(--type-button-weight)}}
"""
    return root + rules


def _format_period(start: str, end: str) -> str:
    return f"{start.replace('-', '.')} – {end.replace('-', '.')}"


def _is_dark(hex_color: str) -> bool:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return (299 * r + 587 * g + 114 * b) / 1000 < 140


def _section(section: Any, spec: DesignSpec, cat: Catalog) -> str:
    p = section.props
    sid, comp = _e(section.id), section.component
    attrs = f'data-section-id="{sid}" data-component="{comp}"'
    match comp:
        case "EventHero":
            parts = []
            if p.eyebrow:
                parts.append(f'<p class="eyebrow">{_e(p.eyebrow)}</p>')
            parts.append(f"<h1>{_e(p.title)}</h1>")
            if p.subtitle:
                parts.append(f'<p class="subtitle">{_e(p.subtitle)}</p>')
            if p.show_period and spec.period:
                parts.append(f'<p class="period">{_e(_format_period(spec.period.start, spec.period.end))}</p>')
            return f'<section class="hero" {attrs}>{"".join(parts)}</section>'
        case "SectionHeader":
            desc = f"<p>{_e(p.description)}</p>" if p.description else ""
            return f'<section class="header" {attrs}><h2>{_e(p.title)}</h2>{desc}</section>'
        case "HowToSteps":
            items = []
            for i, step in enumerate(p.steps, 1):
                d = f'<div class="d">{_e(step.description)}</div>' if step.description else ""
                items.append(f'<li><span class="num">{i}</span><div><div class="t">{_e(step.title)}</div>{d}</div></li>')
            return f'<section class="steps-section" {attrs}><ol class="steps">{"".join(items)}</ol></section>'
        case "BookGrid":
            cards = []
            for book_id in p.book_ids:
                book = cat.book(book_id)
                if book is None:
                    cards.append(f'<div class="book" style="background:var(--color-bg-subtle)" data-book-id="{_e(book_id)}"><div class="bt">알 수 없는 도서</div></div>')
                    continue
                fg = "var(--color-text-inverse)" if _is_dark(book.cover) else "var(--color-text-primary)"
                author = f'<div class="ba">{_e(book.author)}</div>' if p.show_author else ""
                cards.append(
                    f'<div class="book" style="background:{_e(book.cover)};color:{fg}" data-book-id="{_e(book.id)}">'
                    f'<div class="bt">{_e(book.title)}</div>{author}</div>'
                )
            return f'<section {attrs}><div class="grid cols-{p.columns}">{"".join(cards)}</div></section>'
        case "BenefitCard":
            badge = f'<span class="badge">{_e(p.badge)}</span>' if p.badge else ""
            desc = f"<p>{_e(p.description)}</p>" if p.description else ""
            return f'<section class="benefit" {attrs}><div class="card">{badge}<h3>{_e(p.headline)}</h3>{desc}</div></section>'
        case "NoticeList":
            lis = "".join(f"<li>{_e(item)}</li>" for item in p.items)
            return f'<section class="notice" {attrs}><ul>{lis}</ul></section>'
        case "PrimaryCTA":
            return f'<section class="cta" {attrs}><button type="button" data-action="{_e(p.action)}">{_e(p.label)}</button></section>'
    raise ValueError(f"알 수 없는 컴포넌트: {comp}")


def render_html(spec: DesignSpec, catalog: Catalog) -> str:
    hero = next((s for s in spec.sections if s.component == "EventHero"), None)
    title = hero.props.title if hero else "이벤트"
    body = "\n".join(_section(s, spec, catalog) for s in spec.sections)
    return (
        "<!doctype html>\n"
        '<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{_e(title)}</title>\n<style>{_css(spec, catalog)}</style>\n</head>\n"
        f'<body>\n<main class="page" data-theme="{_e(spec.theme)}">\n{body}\n</main>\n</body>\n</html>\n'
    )
