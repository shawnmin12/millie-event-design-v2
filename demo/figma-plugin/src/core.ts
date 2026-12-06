export type Theme = "warm" | "calm" | "bold";
export type CtaAction = "join_event" | "subscribe" | "open_book_list";
export type ThemeRole = "hero_bg" | "hero_text" | "hero_sub" | "accent" | "on_accent";
export type TypeToken = "display" | "title" | "body" | "caption" | "button";

export interface DesignSystem {
  version: string;
  name: string;
  canvas: { width: number; padding: number };
  font: { family: string; fallback: string };
  tokens: {
    color: Record<string, string>;
    type: Record<TypeToken, { size: number; line: number; weight: number }>;
    space: Record<string, number>;
    radius: Record<string, number>;
  };
  themes: Record<Theme, Record<ThemeRole, string>>;
  components: Record<string, { code: string }>;
}

export interface Period {
  start: string;
  end: string;
}

export interface Step {
  title: string;
  description: string | null;
}

interface SectionBase<C extends string, P> {
  id: string;
  component: C;
  props: P;
}

export type EventHeroSection = SectionBase<
  "EventHero",
  { eyebrow: string | null; title: string; subtitle: string | null; show_period: boolean }
>;
export type SectionHeaderSection = SectionBase<
  "SectionHeader",
  { title: string; description: string | null }
>;
export type HowToStepsSection = SectionBase<"HowToSteps", { steps: Step[] }>;
export type BookGridSection = SectionBase<
  "BookGrid",
  { book_ids: string[]; columns: 2 | 3; show_author: boolean }
>;
export type BenefitCardSection = SectionBase<
  "BenefitCard",
  { badge: string | null; headline: string; description: string | null }
>;
export type NoticeListSection = SectionBase<"NoticeList", { items: string[] }>;
export type PrimaryCTASection = SectionBase<
  "PrimaryCTA",
  { label: string; action: CtaAction }
>;

export type Section =
  | EventHeroSection
  | SectionHeaderSection
  | HowToStepsSection
  | BookGridSection
  | BenefitCardSection
  | NoticeListSection
  | PrimaryCTASection;

export type ComponentName = Section["component"];

export interface DesignSpec {
  schema_version: string;
  design_system_version: string;
  event_type: string;
  theme: Theme;
  period: Period | null;
  sections: Section[];
}

export interface Violation {
  code: string;
  section_id: string | null;
  path: string | null;
  message: string;
}

export interface SpecRecord {
  spec_id: string;
  brief: Record<string, unknown>;
  spec: DesignSpec;
  violations: Violation[];
  source: string;
  attempts: number;
  spec_hash: string;
  validated: boolean;
}

export interface Book {
  id: string;
  title: string;
  author: string;
  cover: string;
}

export const SUPPORTED_SCHEMA_VERSIONS: readonly string[] = ["1.0"];

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === "string";
const isStrOrNull = (v: unknown): boolean => v === null || isStr(v);
const isStrArray = (v: unknown): boolean => Array.isArray(v) && v.every(isStr);
const ACTIONS: readonly unknown[] = ["join_event", "subscribe", "open_book_list"];

const PROP_CHECKS: Record<ComponentName, (p: Obj) => boolean> = {
  EventHero: (p) =>
    isStrOrNull(p.eyebrow) && isStr(p.title) && isStrOrNull(p.subtitle) && typeof p.show_period === "boolean",
  SectionHeader: (p) => isStr(p.title) && isStrOrNull(p.description),
  HowToSteps: (p) =>
    Array.isArray(p.steps) && p.steps.every((s) => isObj(s) && isStr(s.title) && isStrOrNull(s.description)),
  BookGrid: (p) =>
    isStrArray(p.book_ids) && (p.columns === 2 || p.columns === 3) && typeof p.show_author === "boolean",
  BenefitCard: (p) => isStrOrNull(p.badge) && isStr(p.headline) && isStrOrNull(p.description),
  NoticeList: (p) => isStrArray(p.items),
  PrimaryCTA: (p) => isStr(p.label) && ACTIONS.includes(p.action),
};

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export function formatPeriod(period: Period): string {
  if (!DATE_RE.test(period.start) || !DATE_RE.test(period.end)) {
    throw new Error(`기간 날짜 형식이 올바르지 않습니다: ${period.start} ~ ${period.end}`);
  }
  return `${period.start.replace(/-/g, ".")} – ${period.end.replace(/-/g, ".")}`;
}

export function parseRecord(input: unknown, ds: DesignSystem): SpecRecord {
  let json = input;
  if (isStr(json)) {
    try {
      json = JSON.parse(json);
    } catch {
      throw new Error("JSON을 해석할 수 없습니다.");
    }
  }
  if (
    !isObj(json) ||
    !isStr(json.spec_id) ||
    !isStr(json.spec_hash) ||
    !isObj(json.spec) ||
    !Array.isArray(json.violations)
  ) {
    throw new Error("SpecRecord 형식이 아닙니다.");
  }
  if (json.validated !== true) {
    throw new Error("백엔드 검증을 통과하지 않은 Spec입니다.");
  }
  if (json.violations.length > 0) {
    throw new Error(`검증 위반이 ${json.violations.length}건 남아 있는 Spec입니다.`);
  }
  const spec = json.spec;
  if (!isStr(spec.schema_version) || !SUPPORTED_SCHEMA_VERSIONS.includes(spec.schema_version)) {
    throw new Error(`지원하지 않는 schema_version입니다: ${String(spec.schema_version)}`);
  }
  if (spec.design_system_version !== ds.version) {
    throw new Error(
      `디자인 시스템 버전이 다릅니다: Spec ${String(spec.design_system_version)}, 플러그인 ${ds.version}`,
    );
  }
  if (!isStr(spec.theme) || !(spec.theme in ds.themes)) {
    throw new Error(`알 수 없는 테마입니다: ${String(spec.theme)}`);
  }
  if (spec.period !== null) {
    if (!isObj(spec.period) || !isStr(spec.period.start) || !isStr(spec.period.end)) {
      throw new Error("SpecRecord 형식이 아닙니다.");
    }
    formatPeriod({ start: spec.period.start, end: spec.period.end });
  }
  if (!Array.isArray(spec.sections)) {
    throw new Error("SpecRecord 형식이 아닙니다.");
  }
  for (const section of spec.sections) {
    if (!isObj(section) || !isStr(section.id) || !isStr(section.component) || !isObj(section.props)) {
      throw new Error("SpecRecord 형식이 아닙니다.");
    }
    const check = Object.prototype.hasOwnProperty.call(PROP_CHECKS, section.component)
      ? PROP_CHECKS[section.component as ComponentName]
      : undefined;
    if (!check || !(section.component in ds.components)) {
      throw new Error(`알 수 없는 컴포넌트입니다: ${section.component} (섹션 ${section.id})`);
    }
    if (!check(section.props)) {
      throw new Error(`섹션 ${section.id}(${section.component})의 props 형식이 올바르지 않습니다.`);
    }
  }
  return json as unknown as SpecRecord;
}

export function parseBooks(input: unknown): Book[] {
  let json = input;
  if (isStr(json)) {
    try {
      json = JSON.parse(json);
    } catch {
      throw new Error("도서 JSON을 해석할 수 없습니다.");
    }
  }
  if (
    !Array.isArray(json) ||
    !json.every((b) => isObj(b) && isStr(b.id) && isStr(b.title) && isStr(b.author) && isStr(b.cover))
  ) {
    throw new Error("도서 목록 형식이 아닙니다.");
  }
  return json as Book[];
}

export interface Rgb {
  r: number;
  g: number;
  b: number;
}

export function hexToRgb(hex: string): Rgb {
  const m = /^#([0-9a-fA-F]{6})$/.exec(hex);
  if (!m) throw new Error(`색상 형식이 올바르지 않습니다: ${hex}`);
  const n = parseInt(m[1], 16);
  return { r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255 };
}

export function resolveColor(ds: DesignSystem, token: string): Rgb {
  const hex = ds.tokens.color[token];
  if (hex === undefined) throw new Error(`알 수 없는 색상 토큰입니다: ${token}`);
  return hexToRgb(hex);
}

export function themeToken(ds: DesignSystem, theme: Theme, role: ThemeRole): string {
  return ds.themes[theme][role];
}

export function variableName(token: string): string {
  return `color/${token.replace(/\./g, "/")}`;
}

const WEIGHT_STYLES: Record<number, string> = { 400: "Regular", 700: "Bold" };

export function weightToStyle(weight: number): string {
  const style = WEIGHT_STYLES[weight];
  if (style === undefined) throw new Error(`지원하지 않는 폰트 굵기입니다: ${weight}`);
  return style;
}

export function requiredFontStyles(ds: DesignSystem): string[] {
  return [...new Set(Object.values(ds.tokens.type).map((t) => weightToStyle(t.weight)))];
}

export interface FontFace {
  family: string;
  style: string;
}

export function pickFontFamily(available: FontFace[], ds: DesignSystem): { family: string; usedFallback: boolean } {
  const styles = requiredFontStyles(ds);
  const has = (family: string) =>
    styles.every((style) => available.some((f) => f.family === family && f.style === style));
  if (has(ds.font.family)) return { family: ds.font.family, usedFallback: false };
  return { family: ds.font.fallback, usedFallback: true };
}

export function chunk<T>(items: T[], size: number): T[][] {
  const rows: T[][] = [];
  for (let i = 0; i < items.length; i += size) rows.push(items.slice(i, i + size));
  return rows;
}
