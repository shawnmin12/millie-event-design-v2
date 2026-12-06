import hashlib

from app.catalog import get_catalog
from app.render_html import render_html
from app.retrieval import build_fallback


def test_same_spec_renders_identical_bytes(brief01):
    spec = build_fallback(brief01)
    a = render_html(spec, get_catalog()).encode("utf-8")
    b = render_html(spec, get_catalog()).encode("utf-8")
    assert hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest()


def test_escapes_script_in_title(brief01):
    spec = build_fallback(brief01.model_copy(update={"title_hint": "<script>alert(1)</script>"}))
    out = render_html(spec, get_catalog())
    assert "<script>" not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out


def test_structure_period_and_books(brief01):
    out = render_html(build_fallback(brief01), get_catalog())
    assert '<section class="hero" data-section-id="hero" data-component="EventHero">' in out
    assert "2027.01.01 – 2027.01.31" in out
    assert "아침 십 분의 문장들" in out and "한서윤" in out
    assert out.count("data-book-id=") == 3
    assert "http://" not in out and "https://" not in out
