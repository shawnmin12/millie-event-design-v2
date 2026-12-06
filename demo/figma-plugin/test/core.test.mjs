import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  chunk,
  formatPeriod,
  hexToRgb,
  parseBooks,
  parseRecord,
  pickFontFamily,
  resolveColor,
  themeToken,
  variableName,
  weightToStyle,
} from "../dist-test/core.mjs";

const ds = JSON.parse(readFileSync(new URL("../../shared/design-system.json", import.meta.url), "utf8"));

const section = (component, props, id = `s_${component}`) => ({ id, component, props });

function record(overrides = {}, specOverrides = {}) {
  return {
    spec_id: "spec_1",
    brief: {},
    spec: {
      schema_version: "1.0",
      design_system_version: "1.0",
      event_type: "reading_challenge",
      theme: "warm",
      period: { start: "2025-03-01", end: "2025-03-31" },
      sections: [
        section("EventHero", { eyebrow: null, title: "제목", subtitle: null, show_period: true }),
        section("BookGrid", { book_ids: ["book_001"], columns: 3, show_author: true }),
        section("PrimaryCTA", { label: "참여", action: "join_event" }),
      ],
      ...specOverrides,
    },
    violations: [],
    source: "manual",
    attempts: 1,
    spec_hash: "abc123",
    validated: true,
    ...overrides,
  };
}

const rejects = (input, message) => assert.throws(() => parseRecord(input, ds), { message });

test("parseRecord accepts a valid record, object or JSON string", () => {
  assert.equal(parseRecord(record(), ds).spec_id, "spec_1");
  assert.equal(parseRecord(JSON.stringify(record()), ds).spec.sections.length, 3);
});

test("parseRecord rejects non-JSON and non-SpecRecord input", () => {
  rejects("{not json", "JSON을 해석할 수 없습니다.");
  rejects({ hello: "world" }, "SpecRecord 형식이 아닙니다.");
  rejects(null, "SpecRecord 형식이 아닙니다.");
});

test("parseRecord rejects unvalidated records and remaining violations", () => {
  rejects(record({ validated: false }), "백엔드 검증을 통과하지 않은 Spec입니다.");
  const v = { code: "x", section_id: null, path: null, message: "m" };
  rejects(record({ violations: [v, v] }), "검증 위반이 2건 남아 있는 Spec입니다.");
});

test("parseRecord rejects unsupported schema and design system versions", () => {
  rejects(record({}, { schema_version: "2.0" }), "지원하지 않는 schema_version입니다: 2.0");
  rejects(
    record({}, { design_system_version: "0.9" }),
    "디자인 시스템 버전이 다릅니다: Spec 0.9, 플러그인 1.0",
  );
});

test("parseRecord rejects unknown component, bad props, unknown theme, bad period", () => {
  rejects(
    record({}, { sections: [section("Carousel", {}, "s9")] }),
    "알 수 없는 컴포넌트입니다: Carousel (섹션 s9)",
  );
  rejects(
    record({}, { sections: [section("BookGrid", { book_ids: [], columns: 4, show_author: true }, "g1")] }),
    "섹션 g1(BookGrid)의 props 형식이 올바르지 않습니다.",
  );
  rejects(record({}, { theme: "neon" }), "알 수 없는 테마입니다: neon");
  rejects(
    record({}, { period: { start: "2025/03/01", end: "2025-03-31" } }),
    "기간 날짜 형식이 올바르지 않습니다: 2025/03/01 ~ 2025-03-31",
  );
});

test("token resolution maps hero.warm to its RGB and rejects unknown tokens", () => {
  const { r, g, b } = resolveColor(ds, "hero.warm");
  assert.deepEqual([r * 255, g * 255, b * 255].map(Math.round), [0xf8, 0xe7, 0xb9]);
  assert.throws(() => resolveColor(ds, "hero.neon"), { message: "알 수 없는 색상 토큰입니다: hero.neon" });
  assert.deepEqual(hexToRgb("#000000"), { r: 0, g: 0, b: 0 });
  assert.throws(() => hexToRgb("red"), { message: "색상 형식이 올바르지 않습니다: red" });
  assert.equal(variableName("hero.warm"), "color/hero/warm");
});

test("theme lookup returns the token for each role", () => {
  assert.equal(themeToken(ds, "bold", "hero_bg"), "hero.bold");
  assert.equal(themeToken(ds, "calm", "on_accent"), "text.inverse");
  assert.equal(themeToken(ds, "warm", "accent"), "accent.amber");
});

test("formatPeriod joins dotted dates with an en dash", () => {
  assert.equal(formatPeriod({ start: "2025-03-01", end: "2025-03-31" }), "2025.03.01 – 2025.03.31");
});

test("font helpers map weights and fall back when the family lacks a style", () => {
  assert.equal(weightToStyle(700), "Bold");
  assert.equal(weightToStyle(400), "Regular");
  assert.throws(() => weightToStyle(500), { message: "지원하지 않는 폰트 굵기입니다: 500" });
  const noto = ["Regular", "Bold"].map((style) => ({ family: "Noto Sans KR", style }));
  assert.deepEqual(pickFontFamily(noto, ds), { family: "Noto Sans KR", usedFallback: false });
  assert.deepEqual(pickFontFamily(noto.slice(0, 1), ds), { family: "Inter", usedFallback: true });
});

test("parseBooks and chunk", () => {
  const books = [{ id: "b", title: "t", author: "a", cover: "#9DB49B" }];
  assert.deepEqual(parseBooks(JSON.stringify(books)), books);
  assert.throws(() => parseBooks([{ id: 1 }]), { message: "도서 목록 형식이 아닙니다." });
  assert.deepEqual(chunk([1, 2, 3, 4, 5], 3), [[1, 2, 3], [4, 5]]);
});
