"""Static checks on public/: structure the PRD requires (F9, F10, N5) that must not regress."""

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import REPO_ROOT

PUBLIC = REPO_ROOT / "public"
INDEX = PUBLIC / "index.html"
JS_DIR = PUBLIC / "js"
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


@dataclass
class Node:
    tag: str
    attrs: dict[str, str | None]
    parent: "Node | None" = None
    children: list["Node"] = field(default_factory=list)
    text: list[str] = field(default_factory=list)

    def ancestors(self) -> list["Node"]:
        node, chain = self.parent, []
        while node is not None:
            chain.append(node)
            node = node.parent
        return chain

    def walk(self) -> list["Node"]:
        return [self] + [n for child in self.children for n in child.walk()]

    def full_text(self) -> str:
        return " ".join(" ".join(n.text) for n in self.walk())


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.root = Node("#document", {})
        self._current = self.root

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, dict(attrs), parent=self._current)
        self._current.children.append(node)
        if tag not in VOID_TAGS:
            self._current = node

    def handle_endtag(self, tag: str) -> None:
        node = self._current
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self._current = node.parent

    def handle_data(self, data: str) -> None:
        if data.strip():
            self._current.text.append(data.strip())


def parse(html: str) -> Node:
    builder = _TreeBuilder()
    builder.feed(html)
    return builder.root


@pytest.fixture(scope="module")
def page() -> Node:
    return parse(INDEX.read_text(encoding="utf-8"))


def by_id(page: Node, element_id: str) -> Node:
    matches = [n for n in page.walk() if n.attrs.get("id") == element_id]
    assert len(matches) == 1, f"expected exactly one #{element_id}, found {len(matches)}"
    return matches[0]


def test_app_serves_index_at_root(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'id="result-note"' in response.text
    assert client.get("/api/health").json()["status"] == "ok"


def test_document_language_is_indonesian(page: Node) -> None:
    (html,) = [n for n in page.walk() if n.tag == "html"]
    assert html.attrs.get("lang") == "id"


def test_result_note_is_always_present_under_the_result(page: Node) -> None:
    """F10: a short note sits under every result; it cannot be hidden or dismissed."""
    note = by_id(page, "result-note")
    result = by_id(page, "result")
    assert note.parent is result
    assert not any("hidden" in n.attrs for n in [note, *note.ancestors()])
    assert not any(n.tag == "button" for n in note.walk()), "the note must not be dismissable"
    children = [n.attrs.get("id") for n in result.children]
    assert children.index("result-note") > children.index("result-body"), "the note belongs under the result"
    text = note.full_text()
    assert "rontgen dada anak usia 1–5 tahun" in text
    assert "konsultasikan ke dokter" in text


def test_landmarks_and_single_h1(page: Node) -> None:
    tags = [n.tag for n in page.walk()]
    for landmark in ("header", "main", "footer"):
        assert tags.count(landmark) == 1
    assert tags.count("h1") == 1


def _js_sources() -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(JS_DIR.glob("*.js"))}


def test_scripts_are_local_modules(page: Node) -> None:
    scripts = [n for n in page.walk() if n.tag == "script"]
    assert scripts, "index.html must load the app script"
    for script in scripts:
        src = script.attrs.get("src") or ""
        assert script.attrs.get("type") == "module"
        assert src and "//" not in src, f"script must be local: {src}"
        assert (PUBLIC / src).is_file()


def test_js_imports_resolve() -> None:
    for name, source in _js_sources().items():
        for target in re.findall(r'from\s+"(\./[^"]+)"', source):
            assert (JS_DIR / target).resolve().is_file(), f"{name} imports missing {target}"


def test_every_element_id_used_by_js_exists(page: Node) -> None:
    ids = {n.attrs["id"] for n in page.walk() if n.attrs.get("id")}
    for name, source in _js_sources().items():
        for element_id in re.findall(r'(?:getElementById|byId)\("([^"]+)"\)', source):
            assert element_id in ids, f"{name} looks up #{element_id}, which index.html does not define"


def test_js_never_injects_html() -> None:
    for name, source in _js_sources().items():
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            assert sink not in source, f"{name} uses {sink}; build DOM nodes instead"


def _limitations_id() -> list[str]:
    source = (JS_DIR / "text.js").read_text(encoding="utf-8")
    block = re.search(r"export const LIMITATIONS_ID = \[(.*?)\n\];", source, re.DOTALL)
    assert block, "text.js must export LIMITATIONS_ID"
    return re.findall(r'^\s+"((?:[^"\\]|\\.)*)",?$', block.group(1), re.MULTILINE)


def test_limitation_translations_match_shipped_metadata() -> None:
    metadata_path = REPO_ROOT / "api" / "artefacts" / "metadata.json"
    if not metadata_path.exists():
        pytest.skip("shipped artefacts not present in api/artefacts/")
    shipped = json.loads(metadata_path.read_text(encoding="utf-8"))["limitations"]
    translated = _limitations_id()
    assert len(translated) == len(shipped), (
        "metadata.json limitations changed: update LIMITATIONS_ID in public/js/text.js item for item"
    )
    assert all(translated)


CSS = PUBLIC / "css" / "styles.css"
# (foreground token, background token) pairs used for text; WCAG AA needs 4.5:1.
TEXT_COLOUR_PAIRS = [
    ("--text", "--surface"),
    ("--text", "--bg"),
    ("--muted", "--surface"),
    ("--muted", "--bg"),
    ("--primary", "--surface"),
    ("--muted", "--note-bg"),
    ("--error-text", "--error-bg"),
    ("--band-0", "--surface"),
    ("--band-1", "--surface"),
    ("--band-2", "--surface"),
]
# "not" covers the English sample gallery.
DENIAL_WORDS = ("bukan", "tidak", "not")


def _css_tokens() -> dict[str, str]:
    return dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})", CSS.read_text(encoding="utf-8")))


def _relative_luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a: str, b: str) -> float:
    high, low = sorted((_relative_luminance(a), _relative_luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize(("foreground", "background"), TEXT_COLOUR_PAIRS)
def test_text_colour_pairs_meet_wcag_aa(foreground: str, background: str) -> None:
    tokens = _css_tokens()
    assert _contrast(tokens[foreground], tokens[background]) >= 4.5


def test_images_have_alt_and_file_input_has_label(page: Node) -> None:
    for img in (n for n in page.walk() if n.tag == "img"):
        assert "alt" in img.attrs, f"<img id={img.attrs.get('id')}> needs an alt attribute"
    labels = {n.attrs.get("for") for n in page.walk() if n.tag == "label"}
    for field in (n for n in page.walk() if n.tag == "input" and n.attrs.get("type") == "file"):
        assert field.attrs.get("id") in labels


def test_touch_targets_focus_and_reduced_motion() -> None:
    css = CSS.read_text(encoding="utf-8")
    assert re.search(r"\.button\s*\{[^}]*min-height:\s*44px", css)
    assert ":focus-visible" in css
    assert "prefers-reduced-motion: reduce" in css


def _ui_text() -> str:
    html = parse(INDEX.read_text(encoding="utf-8")).full_text()
    return " ".join([html, *_js_sources().values()]).lower()


@pytest.mark.parametrize("word", ["diagnosis", "peluang"])
def test_diagnosis_and_chance_words_only_appear_in_denials(word: str) -> None:
    """PRD: never present output as a diagnosis or as the image's own probability (F6)."""
    text = _ui_text()
    for match in re.finditer(word, text):
        preceding = text[max(0, match.start() - 40) : match.start()]
        assert any(denial in preceding for denial in DENIAL_WORDS), f"'{word}' not negated near: {preceding!r}"


def test_ui_never_mentions_probability() -> None:
    assert "probabilitas" not in _ui_text()


def test_dummy_banner_is_hidden_by_default_and_driven_by_health(page: Node) -> None:
    banner = by_id(page, "dummy-banner")
    assert "hidden" in banner.attrs, "the dummy warning must only appear when /api/health says so"
    assert banner.attrs.get("role") == "alert"
    assert "model dummy" in banner.full_text()
    assert "/api/health" in (JS_DIR / "api.js").read_text(encoding="utf-8")


# House style for all page copy: plain sentences with full stops and commas only.
FORBIDDEN_PUNCTUATION = ("—", ";", "…")


def _ui_strings() -> list[str]:
    strings = [parse(INDEX.read_text(encoding="utf-8")).full_text()]
    source = (JS_DIR / "text.js").read_text(encoding="utf-8")
    strings += [a or b for a, b in re.findall(r'"((?:[^"\\\n]|\\.)*)"|`([^`]*)`', source)]
    return strings


@pytest.mark.parametrize("mark", FORBIDDEN_PUNCTUATION)
def test_copy_avoids_em_dash_semicolon_and_ellipsis(mark: str) -> None:
    offenders = [text for text in _ui_strings() if mark in text]
    assert not offenders, f"{mark!r} found in UI copy: {offenders[:3]}"


def test_page_sections_follow_the_reading_order(page: Node) -> None:
    order = ["upload-title", "result", "keterbatasan", "evaluasi"]
    ids = [n.attrs.get("id") for n in page.walk() if n.attrs.get("id") in order]
    assert ids == order


def test_in_page_links_point_at_existing_sections(page: Node) -> None:
    ids = {n.attrs["id"] for n in page.walk() if n.attrs.get("id")}
    anchors = [n.attrs["href"][1:] for n in page.walk() if n.tag == "a" and n.attrs.get("href", "").startswith("#")]
    assert anchors, "expected in-page navigation links"
    missing = [target for target in anchors if target not in ids]
    assert not missing, f"links to missing sections: {missing}"
    navs = [n for n in page.walk() if n.tag == "nav"]
    assert len(navs) == 1 and navs[0].attrs.get("aria-label")


def test_upload_hint_matches_the_server_limit(page: Node) -> None:
    from api.config import DEFAULT_MAX_UPLOAD_BYTES

    megabytes = DEFAULT_MAX_UPLOAD_BYTES // (1024 * 1024)
    assert f"maksimal {megabytes} MB" in by_id(page, "file-hint").full_text()


SAMPLES_DIR = PUBLIC / "samples"


def test_samples_are_test_split_images_with_both_labels() -> None:
    manifest = json.loads((SAMPLES_DIR / "samples.json").read_text(encoding="utf-8"))
    samples = manifest["samples"]
    assert manifest["split"] == "test"
    assert sorted(s["label"] for s in samples) == ["NORMAL"] * 3 + ["PNEUMONIA"] * 3
    for sample in samples:
        assert sample["original"] == f"chest_xray/test/{sample['label']}/{sample['file']}", "samples must come from the test split"
        path = SAMPLES_DIR / sample["file"]
        assert path.is_file() and path.read_bytes()[:3] == b"\xff\xd8\xff"
        assert path.stat().st_size < 200 * 1024


def test_sample_gallery_carries_attribution_and_screening_note(page: Node) -> None:
    gallery = by_id(page, "samples")
    assert gallery.attrs.get("lang") == "en"
    assert by_id(page, "samples-title").full_text() == "Try a sample"
    text = gallery.full_text()
    assert "Kermany et al." in text and "CC BY 4.0" in text
    assert "screening aid, not a diagnosis" in text
    upload_card = by_id(page, "unggah")
    assert any(n is upload_card for n in gallery.ancestors()), "the gallery sits in the upload card"
    assert any(n is upload_card for n in by_id(page, "file-input").ancestors()), "uploading your own image stays"
