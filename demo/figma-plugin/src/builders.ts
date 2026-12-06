import { getMeta, setMeta } from "./meta";
import {
  chunk,
  formatPeriod,
  hexToRgb,
  pickFontFamily,
  requiredFontStyles,
  resolveColor,
  themeToken,
  variableName,
  weightToStyle,
  type Book,
  type ComponentName,
  type DesignSpec,
  type DesignSystem,
  type Period,
  type Section,
  type ThemeRole,
  type TypeToken,
  type Theme,
} from "./core";

export type MasterKey =
  | "EventHero"
  | "SectionHeader"
  | "StepItem"
  | "BookCard"
  | "BenefitCard"
  | "NoticeItem"
  | "PrimaryCTA";

export const MASTER_KEYS: readonly MasterKey[] = [
  "EventHero",
  "SectionHeader",
  "StepItem",
  "BookCard",
  "BenefitCard",
  "NoticeItem",
  "PrimaryCTA",
];

export interface Removable {
  remove(): void;
  readonly removed?: boolean;
}

export interface PaintCtx {
  ds: DesignSystem;
  fontFamily: string;
  variables: Map<string, Variable> | null;
  created: Removable[];
}

export interface BuildContext extends PaintCtx {
  theme: Theme;
  specHash: string;
  period: Period | null;
  masters: Record<MasterKey, ComponentNode>;
  books: Map<string, Book>;
}

const DS_PAGE_NAME = "Design System";

function make<T extends Removable>(ctx: PaintCtx, node: T): T {
  ctx.created.push(node);
  return node;
}

export function discard(nodes: Removable[]): void {
  for (const node of [...nodes].reverse()) {
    if (!node.removed) node.remove();
  }
}

function space(ctx: PaintCtx, key: string): number {
  const v = ctx.ds.tokens.space[key];
  if (v === undefined) throw new Error(`알 수 없는 간격 토큰입니다: ${key}`);
  return v;
}

function radius(ctx: PaintCtx, key: string): number {
  const v = ctx.ds.tokens.radius[key];
  if (v === undefined) throw new Error(`알 수 없는 라운드 토큰입니다: ${key}`);
  return v;
}

function tokenPaint(ctx: PaintCtx, token: string): SolidPaint {
  const paint: SolidPaint = { type: "SOLID", color: resolveColor(ctx.ds, token) };
  const variable = ctx.variables?.get(token);
  return variable ? figma.variables.setBoundVariableForPaint(paint, "color", variable) : paint;
}

interface LayoutOptions {
  dir: "VERTICAL" | "HORIZONTAL";
  width: number | "hug";
  gap?: number;
  padX?: number;
  padTop?: number;
  padBottom?: number;
  center?: boolean;
}

function layout(node: FrameNode | ComponentNode, o: LayoutOptions): void {
  node.layoutMode = o.dir;
  // resize() flips both sizing modes to FIXED, so it must run before they are set.
  if (typeof o.width === "number") node.resize(o.width, node.height);
  const fixedWidth = typeof o.width === "number";
  if (o.dir === "VERTICAL") {
    node.primaryAxisSizingMode = "AUTO";
    node.counterAxisSizingMode = fixedWidth ? "FIXED" : "AUTO";
  } else {
    node.primaryAxisSizingMode = fixedWidth ? "FIXED" : "AUTO";
    node.counterAxisSizingMode = "AUTO";
  }
  node.itemSpacing = o.gap ?? 0;
  node.paddingLeft = o.padX ?? 0;
  node.paddingRight = o.padX ?? 0;
  node.paddingTop = o.padTop ?? 0;
  node.paddingBottom = o.padBottom ?? 0;
  if (o.center) {
    node.primaryAxisAlignItems = "CENTER";
    node.counterAxisAlignItems = "CENTER";
  }
  node.fills = [];
}

type Sizable = FrameNode | ComponentNode | InstanceNode | TextNode | RectangleNode;

function fillWidth(node: Sizable): void {
  node.layoutSizingHorizontal = "FILL";
}

interface TextSlot {
  name: string;
  type: TypeToken;
  color: string;
  text: string;
  fill?: boolean;
}

function addText(ctx: PaintCtx, parent: FrameNode | ComponentNode, owner: ComponentNode, slot: TextSlot): TextNode {
  const token = ctx.ds.tokens.type[slot.type];
  const node = make(ctx, figma.createText());
  node.name = slot.name;
  node.fontName = { family: ctx.fontFamily, style: weightToStyle(token.weight) };
  node.fontSize = token.size;
  node.lineHeight = { unit: "PIXELS", value: token.line };
  node.characters = slot.text;
  node.fills = [tokenPaint(ctx, slot.color)];
  parent.appendChild(node);
  if (slot.fill) {
    node.textAutoResize = "HEIGHT";
    fillWidth(node);
  }
  const propId = owner.addComponentProperty(slot.name, "TEXT", slot.text);
  node.componentPropertyReferences = { characters: propId };
  return node;
}

function newComponent(ctx: PaintCtx, key: MasterKey, o: LayoutOptions): ComponentNode {
  const c = make(ctx, figma.createComponent());
  c.name = key;
  layout(c, o);
  return c;
}

function newFrame(ctx: PaintCtx, name: string, o: LayoutOptions): FrameNode {
  const f = make(ctx, figma.createFrame());
  f.name = name;
  layout(f, o);
  return f;
}

const MASTER_BUILDERS: Record<MasterKey, (ctx: PaintCtx) => ComponentNode> = {
  EventHero(ctx) {
    const c = newComponent(ctx, "EventHero", {
      dir: "VERTICAL",
      width: ctx.ds.canvas.width,
      gap: space(ctx, "sm"),
      padX: ctx.ds.canvas.padding,
      padTop: space(ctx, "xxl"),
      padBottom: space(ctx, "xxl"),
    });
    c.fills = [tokenPaint(ctx, "hero.warm")];
    addText(ctx, c, c, { name: "Eyebrow", type: "caption", color: "text.secondary", text: "EYEBROW", fill: true });
    addText(ctx, c, c, { name: "Title", type: "display", color: "text.primary", text: "이벤트 제목", fill: true });
    addText(ctx, c, c, { name: "Subtitle", type: "body", color: "text.secondary", text: "이벤트 부제목", fill: true });
    addText(ctx, c, c, { name: "Period", type: "caption", color: "text.secondary", text: "2025.01.01 – 2025.01.31", fill: true });
    return c;
  },

  SectionHeader(ctx) {
    const c = newComponent(ctx, "SectionHeader", {
      dir: "VERTICAL",
      width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
      gap: space(ctx, "xs"),
      padTop: space(ctx, "md"),
    });
    addText(ctx, c, c, { name: "Title", type: "title", color: "text.primary", text: "섹션 제목", fill: true });
    addText(ctx, c, c, { name: "Description", type: "body", color: "text.secondary", text: "섹션 설명", fill: true });
    return c;
  },

  StepItem(ctx) {
    const c = newComponent(ctx, "StepItem", {
      dir: "HORIZONTAL",
      width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
      gap: space(ctx, "md"),
      padTop: space(ctx, "sm"),
      padBottom: space(ctx, "sm"),
    });
    const badge = newFrame(ctx, "Number", { dir: "HORIZONTAL", width: 28, center: true });
    badge.resize(28, 28);
    badge.primaryAxisSizingMode = "FIXED";
    badge.counterAxisSizingMode = "FIXED";
    badge.cornerRadius = 14;
    badge.fills = [tokenPaint(ctx, "accent.amber")];
    c.appendChild(badge);
    addText(ctx, badge, c, { name: "Index", type: "caption", color: "text.primary", text: "1" });
    const body = newFrame(ctx, "Body", { dir: "VERTICAL", width: "hug", gap: space(ctx, "xs") });
    c.appendChild(body);
    fillWidth(body);
    addText(ctx, body, c, { name: "Title", type: "title", color: "text.primary", text: "단계 제목", fill: true });
    addText(ctx, body, c, { name: "Description", type: "body", color: "text.secondary", text: "단계 설명", fill: true });
    return c;
  },

  BookCard(ctx) {
    const c = newComponent(ctx, "BookCard", { dir: "VERTICAL", width: 104, gap: space(ctx, "sm") });
    const cover = make(ctx, figma.createRectangle());
    cover.name = "Cover";
    cover.resize(104, 150);
    cover.cornerRadius = radius(ctx, "md");
    cover.fills = [tokenPaint(ctx, "bg.subtle")];
    c.appendChild(cover);
    fillWidth(cover);
    addText(ctx, c, c, { name: "Title", type: "body", color: "text.primary", text: "도서 제목", fill: true });
    addText(ctx, c, c, { name: "Author", type: "caption", color: "text.secondary", text: "저자", fill: true });
    return c;
  },

  BenefitCard(ctx) {
    const c = newComponent(ctx, "BenefitCard", {
      dir: "VERTICAL",
      width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
      gap: space(ctx, "sm"),
      padX: space(ctx, "lg"),
      padTop: space(ctx, "lg"),
      padBottom: space(ctx, "lg"),
    });
    c.cornerRadius = radius(ctx, "lg");
    c.fills = [tokenPaint(ctx, "bg.subtle")];
    c.strokes = [tokenPaint(ctx, "border.default")];
    c.strokeWeight = 1;
    const box = newFrame(ctx, "BadgeBox", {
      dir: "HORIZONTAL",
      width: "hug",
      padX: space(ctx, "sm"),
      padTop: space(ctx, "xs"),
      padBottom: space(ctx, "xs"),
    });
    box.cornerRadius = radius(ctx, "sm");
    box.fills = [tokenPaint(ctx, "accent.amber")];
    c.appendChild(box);
    addText(ctx, box, c, { name: "Badge", type: "caption", color: "text.primary", text: "BADGE" });
    addText(ctx, c, c, { name: "Headline", type: "title", color: "text.primary", text: "혜택 헤드라인", fill: true });
    addText(ctx, c, c, { name: "Description", type: "body", color: "text.secondary", text: "혜택 설명", fill: true });
    return c;
  },

  NoticeItem(ctx) {
    const c = newComponent(ctx, "NoticeItem", {
      dir: "HORIZONTAL",
      width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
    });
    addText(ctx, c, c, { name: "Text", type: "body", color: "text.secondary", text: "• 유의사항", fill: true });
    return c;
  },

  PrimaryCTA(ctx) {
    const c = newComponent(ctx, "PrimaryCTA", {
      dir: "HORIZONTAL",
      width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
      padX: space(ctx, "lg"),
      padTop: space(ctx, "lg"),
      padBottom: space(ctx, "lg"),
      center: true,
    });
    c.cornerRadius = radius(ctx, "md");
    c.fills = [tokenPaint(ctx, "accent.amber")];
    addText(ctx, c, c, { name: "Label", type: "button", color: "text.primary", text: "버튼" });
    return c;
  },
};

export async function loadFonts(ds: DesignSystem): Promise<{ family: string; usedFallback: boolean }> {
  const available = (await figma.listAvailableFontsAsync()).map((f) => f.fontName);
  const picked = pickFontFamily(available, ds);
  await Promise.all([
    ...requiredFontStyles(ds).map((style) => figma.loadFontAsync({ family: picked.family, style })),
    // New text nodes start as Inter Regular; Figma wants the outgoing font loaded too.
    figma.loadFontAsync({ family: "Inter", style: "Regular" }),
  ]);
  return picked;
}

export async function ensureVariables(ctx: PaintCtx): Promise<Map<string, Variable>> {
  const { ds } = ctx;
  let collection = (await figma.variables.getLocalVariableCollectionsAsync()).find((c) => c.name === ds.name);
  if (!collection) collection = make(ctx, figma.variables.createVariableCollection(ds.name));
  const collectionId = collection.id;
  const existing = (await figma.variables.getLocalVariablesAsync("COLOR")).filter(
    (v) => v.variableCollectionId === collectionId,
  );
  const result = new Map<string, Variable>();
  for (const token of Object.keys(ds.tokens.color)) {
    const name = variableName(token);
    const variable =
      existing.find((v) => v.name === name) ?? make(ctx, figma.variables.createVariable(name, collection, "COLOR"));
    variable.setValueForMode(collection.modes[0].modeId, resolveColor(ds, token));
    result.set(token, variable);
  }
  return result;
}

export async function ensureMasters(ctx: PaintCtx): Promise<Record<MasterKey, ComponentNode>> {
  let page = figma.root.children.find((p) => p.name === DS_PAGE_NAME);
  if (!page) {
    page = make(ctx, figma.createPage());
    page.name = DS_PAGE_NAME;
  }
  await page.loadAsync();
  const existing = new Map<string, ComponentNode>();
  for (const node of page.children) {
    const key = getMeta(node, "ds_key");
    if (node.type === "COMPONENT" && key) existing.set(key, node);
  }
  const step = ctx.ds.canvas.width + 40;
  const masters = {} as Record<MasterKey, ComponentNode>;
  MASTER_KEYS.forEach((key, index) => {
    let master = existing.get(key);
    if (!master) {
      master = MASTER_BUILDERS[key](ctx);
      setMeta(master, "ds_key", key);
      master.x = index * step;
      master.y = 0;
      page.appendChild(master);
    }
    masters[key] = master;
  });
  return masters;
}

function instance(ctx: BuildContext, key: MasterKey): InstanceNode {
  return make(ctx, ctx.masters[key].createInstance());
}

function layer(inst: InstanceNode, name: string): SceneNode {
  const found = inst.findOne((n) => n.name === name);
  if (!found) throw new Error(`컴포넌트 레이어를 찾을 수 없습니다: ${inst.name}/${name}`);
  return found;
}

function setSlot(inst: InstanceNode, name: string, value: string | null): void {
  const target = layer(inst, name);
  if (value === null) {
    target.visible = false;
    return;
  }
  const propKey = Object.keys(inst.componentProperties).find((k) => k.startsWith(`${name}#`));
  if (propKey) {
    try {
      inst.setProperties({ [propKey]: value });
      return;
    } catch {
      // Property write rejected for this instance; the text layer itself is still overridable.
    }
  }
  if (target.type !== "TEXT") throw new Error(`텍스트 레이어가 아닙니다: ${inst.name}/${name}`);
  target.characters = value;
}

function paintLayer(ctx: BuildContext, node: SceneNode, token: string): void {
  if (!("fills" in node)) throw new Error(`채우기를 지원하지 않는 레이어입니다: ${node.name}`);
  node.fills = [tokenPaint(ctx, token)];
}

function role(ctx: BuildContext, r: ThemeRole): string {
  return themeToken(ctx.ds, ctx.theme, r);
}

function wrapper(ctx: BuildContext, section: Section, o: Partial<LayoutOptions> = {}): FrameNode {
  const pad = ctx.ds.canvas.padding;
  const f = newFrame(ctx, `${section.component} · ${section.id}`, {
    dir: "VERTICAL",
    width: "hug",
    padX: pad,
    padTop: space(ctx, "md"),
    padBottom: space(ctx, "md"),
    ...o,
  });
  return f;
}

function appendFill(parent: FrameNode, child: Sizable): void {
  parent.appendChild(child);
  fillWidth(child);
}

type SectionBuilder<S extends Section> = (section: S, ctx: BuildContext) => FrameNode;

export const SECTION_BUILDERS: { [C in ComponentName]: SectionBuilder<Extract<Section, { component: C }>> } = {
  EventHero(section, ctx) {
    const w = wrapper(ctx, section, { padX: 0, padTop: 0, padBottom: 0 });
    const inst = instance(ctx, "EventHero");
    appendFill(w, inst);
    const p = section.props;
    inst.fills = [tokenPaint(ctx, role(ctx, "hero_bg"))];
    setSlot(inst, "Eyebrow", p.eyebrow);
    setSlot(inst, "Title", p.title);
    setSlot(inst, "Subtitle", p.subtitle);
    setSlot(inst, "Period", p.show_period && ctx.period ? formatPeriod(ctx.period) : null);
    paintLayer(ctx, layer(inst, "Eyebrow"), role(ctx, "hero_sub"));
    paintLayer(ctx, layer(inst, "Title"), role(ctx, "hero_text"));
    paintLayer(ctx, layer(inst, "Subtitle"), role(ctx, "hero_sub"));
    paintLayer(ctx, layer(inst, "Period"), role(ctx, "hero_sub"));
    return w;
  },

  SectionHeader(section, ctx) {
    const w = wrapper(ctx, section, { padBottom: 0 });
    const inst = instance(ctx, "SectionHeader");
    appendFill(w, inst);
    setSlot(inst, "Title", section.props.title);
    setSlot(inst, "Description", section.props.description);
    return w;
  },

  HowToSteps(section, ctx) {
    const w = wrapper(ctx, section, { gap: space(ctx, "xs") });
    section.props.steps.forEach((step, i) => {
      const inst = instance(ctx, "StepItem");
      appendFill(w, inst);
      setSlot(inst, "Index", String(i + 1));
      setSlot(inst, "Title", step.title);
      setSlot(inst, "Description", step.description);
      paintLayer(ctx, layer(inst, "Number"), role(ctx, "accent"));
      paintLayer(ctx, layer(inst, "Index"), role(ctx, "on_accent"));
    });
    return w;
  },

  BookGrid(section, ctx) {
    const { columns, book_ids, show_author } = section.props;
    const w = wrapper(ctx, section, { gap: space(ctx, "md") });
    for (const ids of chunk(book_ids, columns)) {
      const row = newFrame(ctx, "Row", { dir: "HORIZONTAL", width: "hug", gap: space(ctx, "md") });
      appendFill(w, row);
      for (const id of ids) {
        const book = ctx.books.get(id);
        const inst = instance(ctx, "BookCard");
        appendFill(row, inst);
        setSlot(inst, "Title", book ? book.title : id);
        setSlot(inst, "Author", show_author && book ? book.author : null);
        if (book) {
          // Cover colors are book data, not design tokens, so they stay raw.
          const cover = layer(inst, "Cover");
          if (cover.type !== "RECTANGLE") throw new Error("Cover 레이어가 사각형이 아닙니다.");
          cover.fills = [{ type: "SOLID", color: hexToRgb(book.cover) }];
        }
      }
      // Without spacers a short last row would stretch its cards to full width.
      for (let i = ids.length; i < columns; i++) {
        const spacer = make(ctx, figma.createFrame());
        spacer.name = "Spacer";
        spacer.fills = [];
        row.appendChild(spacer);
        fillWidth(spacer);
      }
    }
    return w;
  },

  BenefitCard(section, ctx) {
    const w = wrapper(ctx, section);
    const inst = instance(ctx, "BenefitCard");
    appendFill(w, inst);
    const p = section.props;
    if (p.badge === null) {
      layer(inst, "BadgeBox").visible = false;
    } else {
      setSlot(inst, "Badge", p.badge);
      paintLayer(ctx, layer(inst, "BadgeBox"), role(ctx, "accent"));
      paintLayer(ctx, layer(inst, "Badge"), role(ctx, "on_accent"));
    }
    setSlot(inst, "Headline", p.headline);
    setSlot(inst, "Description", p.description);
    return w;
  },

  NoticeList(section, ctx) {
    const w = wrapper(ctx, section, { gap: space(ctx, "xs") });
    for (const item of section.props.items) {
      const inst = instance(ctx, "NoticeItem");
      appendFill(w, inst);
      setSlot(inst, "Text", `• ${item}`);
    }
    return w;
  },

  PrimaryCTA(section, ctx) {
    const w = wrapper(ctx, section, { padTop: space(ctx, "lg"), padBottom: space(ctx, "xl") });
    const inst = instance(ctx, "PrimaryCTA");
    appendFill(w, inst);
    inst.fills = [tokenPaint(ctx, role(ctx, "accent"))];
    setSlot(inst, "Label", section.props.label);
    paintLayer(ctx, layer(inst, "Label"), role(ctx, "on_accent"));
    return w;
  },
};

export function buildSection(section: Section, ctx: BuildContext): FrameNode {
  // The mapped type guarantees an entry per component; TS cannot correlate the union with its entry.
  const build = SECTION_BUILDERS[section.component] as SectionBuilder<Section>;
  const node = build(section, ctx);
  setMeta(node, "section_id", section.id);
  setMeta(node, "component", section.component);
  setMeta(node, "spec_hash", ctx.specHash);
  return node;
}

export function buildPageFrame(specId: string, spec: DesignSpec, ctx: BuildContext): FrameNode {
  const frame = newFrame(ctx, `Event · ${specId}`, { dir: "VERTICAL", width: ctx.ds.canvas.width });
  frame.fills = [tokenPaint(ctx, "bg.page")];
  setMeta(frame, "spec_id", specId);
  setMeta(frame, "spec_hash", ctx.specHash);
  for (const section of spec.sections) {
    const node = buildSection(section, ctx);
    appendFill(frame, node);
  }
  return frame;
}
