import dsJson from "../../shared/design-system.json";
import {
  buildPageFrame,
  buildSection,
  discard,
  ensureMasters,
  ensureVariables,
  loadFonts,
  type BuildContext,
  type PaintCtx,
  type Removable,
} from "./builders";
import { getMeta } from "./meta";
import { parseBooks, parseRecord, type Book, type DesignSystem, type SpecRecord } from "./core";

const ds: DesignSystem = dsJson;

export interface RunMessage {
  type: "build" | "reapply";
  record: unknown;
  books: unknown;
}

function bookMap(input: unknown): Map<string, Book> {
  const blank = input === null || input === undefined || (typeof input === "string" && input.trim() === "");
  return new Map((blank ? [] : parseBooks(input)).map((b) => [b.id, b]));
}

function sectionNodeOf(node: SceneNode): { section: SceneNode; page: FrameNode } | null {
  let cur: BaseNode | null = node;
  while (cur && cur.type !== "PAGE" && cur.type !== "DOCUMENT") {
    const parent: BaseNode | null = cur.parent;
    if (parent && parent.type === "FRAME" && getMeta(cur, "section_id") && getMeta(parent, "spec_id")) {
      return { section: cur as SceneNode, page: parent };
    }
    cur = parent;
  }
  return null;
}

async function prepare(record: SpecRecord, books: Map<string, Book>, created: Removable[], warnings: string[]): Promise<BuildContext> {
  const font = await loadFonts(ds);
  if (font.usedFallback) warnings.push(`${ds.font.family} 폰트가 없어 ${font.family}로 대체했습니다.`);
  const paint: PaintCtx = { ds, fontFamily: font.family, variables: null, created };
  const mark = created.length;
  try {
    paint.variables = await ensureVariables(paint);
  } catch (e) {
    discard(created.splice(mark));
    paint.variables = null;
    warnings.push(`Variables를 쓸 수 없어 고정 색상으로 대체했습니다: ${(e as Error).message}`);
  }
  const masters = await ensureMasters(paint);
  return {
    ...paint,
    theme: record.spec.theme,
    specHash: record.spec_hash,
    period: record.spec.period,
    masters,
    books,
  };
}

function withWarnings(text: string, warnings: string[]): string {
  return warnings.length ? `${text} (주의: ${warnings.join(" / ")})` : text;
}

export async function buildAll(msg: RunMessage, created: Removable[]): Promise<{ level: "ok" | "warn"; text: string }> {
  const record = parseRecord(msg.record, ds);
  const books = bookMap(msg.books);
  const warnings: string[] = [];
  const page = figma.currentPage;
  const previous = page.children.find((n) => n.type === "FRAME" && getMeta(n, "spec_id") === record.spec_id);
  const ctx = await prepare(record, books, created, warnings);
  const frame = buildPageFrame(record.spec_id, record.spec, ctx);
  if (previous) {
    frame.x = previous.x;
    frame.y = previous.y;
    page.insertChild(page.children.indexOf(previous), frame);
    previous.remove();
  } else {
    frame.x = Math.round(figma.viewport.center.x - frame.width / 2);
    frame.y = Math.round(figma.viewport.center.y - 200);
  }
  page.selection = [frame];
  figma.viewport.scrollAndZoomIntoView([frame]);
  const text = `${previous ? "교체" : "생성"} 완료: ${frame.name} (섹션 ${record.spec.sections.length}개)`;
  return { level: warnings.length ? "warn" : "ok", text: withWarnings(text, warnings) };
}

export async function reapplySelected(msg: RunMessage, created: Removable[]): Promise<{ level: "ok" | "warn"; text: string }> {
  const record = parseRecord(msg.record, ds);
  const books = bookMap(msg.books);
  const targets = new Map<string, { section: SceneNode; page: FrameNode }>();
  for (const node of figma.currentPage.selection) {
    const hit = sectionNodeOf(node);
    if (hit) targets.set(hit.section.id, hit);
  }
  if (targets.size === 0) throw new Error("선택된 섹션이 없습니다. 생성된 페이지 안의 섹션을 선택하세요.");
  const plans = [...targets.values()].map(({ section, page }) => {
    const specId = getMeta(page, "spec_id");
    if (specId !== record.spec_id) {
      throw new Error(`선택한 섹션은 다른 Spec(${specId})의 것입니다. 현재 Spec: ${record.spec_id}`);
    }
    const sectionId = getMeta(section, "section_id");
    const spec = record.spec.sections.find((s) => s.id === sectionId);
    if (!spec) throw new Error(`Spec에 섹션 ${sectionId}이(가) 없습니다.`);
    return { old: section, page, spec };
  });
  const warnings: string[] = [];
  const ctx = await prepare(record, books, created, warnings);
  const replacements = plans.map((p) => ({ ...p, fresh: buildSection(p.spec, ctx) }));
  for (const { old, page, fresh } of replacements) {
    page.insertChild(page.children.indexOf(old as SceneNode), fresh);
    fresh.layoutSizingHorizontal = "FILL";
    old.remove();
  }
  figma.currentPage.selection = replacements.map((r) => r.fresh);
  return { level: warnings.length ? "warn" : "ok", text: withWarnings(`섹션 ${replacements.length}개를 다시 적용했습니다.`, warnings) };
}
