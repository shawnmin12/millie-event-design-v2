"use strict";
(() => {
  // src/meta.ts
  function setMeta(node, key, value) {
    node.setPluginData(key, value);
  }
  function getMeta(node, key) {
    return node.getPluginData(key);
  }

  // src/core.ts
  var SUPPORTED_SCHEMA_VERSIONS = ["1.0"];
  var isObj = (v) => typeof v === "object" && v !== null && !Array.isArray(v);
  var isStr = (v) => typeof v === "string";
  var isStrOrNull = (v) => v === null || isStr(v);
  var isStrArray = (v) => Array.isArray(v) && v.every(isStr);
  var ACTIONS = ["join_event", "subscribe", "open_book_list"];
  var PROP_CHECKS = {
    EventHero: (p) => isStrOrNull(p.eyebrow) && isStr(p.title) && isStrOrNull(p.subtitle) && typeof p.show_period === "boolean",
    SectionHeader: (p) => isStr(p.title) && isStrOrNull(p.description),
    HowToSteps: (p) => Array.isArray(p.steps) && p.steps.every((s) => isObj(s) && isStr(s.title) && isStrOrNull(s.description)),
    BookGrid: (p) => isStrArray(p.book_ids) && (p.columns === 2 || p.columns === 3) && typeof p.show_author === "boolean",
    BenefitCard: (p) => isStrOrNull(p.badge) && isStr(p.headline) && isStrOrNull(p.description),
    NoticeList: (p) => isStrArray(p.items),
    PrimaryCTA: (p) => isStr(p.label) && ACTIONS.includes(p.action)
  };
  var DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
  function formatPeriod(period) {
    if (!DATE_RE.test(period.start) || !DATE_RE.test(period.end)) {
      throw new Error(`\uAE30\uAC04 \uB0A0\uC9DC \uD615\uC2DD\uC774 \uC62C\uBC14\uB974\uC9C0 \uC54A\uC2B5\uB2C8\uB2E4: ${period.start} ~ ${period.end}`);
    }
    return `${period.start.replace(/-/g, ".")} \u2013 ${period.end.replace(/-/g, ".")}`;
  }
  function parseRecord(input, ds2) {
    let json = input;
    if (isStr(json)) {
      try {
        json = JSON.parse(json);
      } catch {
        throw new Error("JSON\uC744 \uD574\uC11D\uD560 \uC218 \uC5C6\uC2B5\uB2C8\uB2E4.");
      }
    }
    if (!isObj(json) || !isStr(json.spec_id) || !isStr(json.spec_hash) || !isObj(json.spec) || !Array.isArray(json.violations)) {
      throw new Error("SpecRecord \uD615\uC2DD\uC774 \uC544\uB2D9\uB2C8\uB2E4.");
    }
    if (json.validated !== true) {
      throw new Error("\uBC31\uC5D4\uB4DC \uAC80\uC99D\uC744 \uD1B5\uACFC\uD558\uC9C0 \uC54A\uC740 Spec\uC785\uB2C8\uB2E4.");
    }
    if (json.violations.length > 0) {
      throw new Error(`\uAC80\uC99D \uC704\uBC18\uC774 ${json.violations.length}\uAC74 \uB0A8\uC544 \uC788\uB294 Spec\uC785\uB2C8\uB2E4.`);
    }
    const spec = json.spec;
    if (!isStr(spec.schema_version) || !SUPPORTED_SCHEMA_VERSIONS.includes(spec.schema_version)) {
      throw new Error(`\uC9C0\uC6D0\uD558\uC9C0 \uC54A\uB294 schema_version\uC785\uB2C8\uB2E4: ${String(spec.schema_version)}`);
    }
    if (spec.design_system_version !== ds2.version) {
      throw new Error(
        `\uB514\uC790\uC778 \uC2DC\uC2A4\uD15C \uBC84\uC804\uC774 \uB2E4\uB985\uB2C8\uB2E4: Spec ${String(spec.design_system_version)}, \uD50C\uB7EC\uADF8\uC778 ${ds2.version}`
      );
    }
    if (!isStr(spec.theme) || !(spec.theme in ds2.themes)) {
      throw new Error(`\uC54C \uC218 \uC5C6\uB294 \uD14C\uB9C8\uC785\uB2C8\uB2E4: ${String(spec.theme)}`);
    }
    if (spec.period !== null) {
      if (!isObj(spec.period) || !isStr(spec.period.start) || !isStr(spec.period.end)) {
        throw new Error("SpecRecord \uD615\uC2DD\uC774 \uC544\uB2D9\uB2C8\uB2E4.");
      }
      formatPeriod({ start: spec.period.start, end: spec.period.end });
    }
    if (!Array.isArray(spec.sections)) {
      throw new Error("SpecRecord \uD615\uC2DD\uC774 \uC544\uB2D9\uB2C8\uB2E4.");
    }
    for (const section of spec.sections) {
      if (!isObj(section) || !isStr(section.id) || !isStr(section.component) || !isObj(section.props)) {
        throw new Error("SpecRecord \uD615\uC2DD\uC774 \uC544\uB2D9\uB2C8\uB2E4.");
      }
      const check = Object.prototype.hasOwnProperty.call(PROP_CHECKS, section.component) ? PROP_CHECKS[section.component] : void 0;
      if (!check || !(section.component in ds2.components)) {
        throw new Error(`\uC54C \uC218 \uC5C6\uB294 \uCEF4\uD3EC\uB10C\uD2B8\uC785\uB2C8\uB2E4: ${section.component} (\uC139\uC158 ${section.id})`);
      }
      if (!check(section.props)) {
        throw new Error(`\uC139\uC158 ${section.id}(${section.component})\uC758 props \uD615\uC2DD\uC774 \uC62C\uBC14\uB974\uC9C0 \uC54A\uC2B5\uB2C8\uB2E4.`);
      }
    }
    return json;
  }
  function parseBooks(input) {
    let json = input;
    if (isStr(json)) {
      try {
        json = JSON.parse(json);
      } catch {
        throw new Error("\uB3C4\uC11C JSON\uC744 \uD574\uC11D\uD560 \uC218 \uC5C6\uC2B5\uB2C8\uB2E4.");
      }
    }
    if (!Array.isArray(json) || !json.every((b) => isObj(b) && isStr(b.id) && isStr(b.title) && isStr(b.author) && isStr(b.cover))) {
      throw new Error("\uB3C4\uC11C \uBAA9\uB85D \uD615\uC2DD\uC774 \uC544\uB2D9\uB2C8\uB2E4.");
    }
    return json;
  }
  function hexToRgb(hex) {
    const m = /^#([0-9a-fA-F]{6})$/.exec(hex);
    if (!m) throw new Error(`\uC0C9\uC0C1 \uD615\uC2DD\uC774 \uC62C\uBC14\uB974\uC9C0 \uC54A\uC2B5\uB2C8\uB2E4: ${hex}`);
    const n = parseInt(m[1], 16);
    return { r: (n >> 16 & 255) / 255, g: (n >> 8 & 255) / 255, b: (n & 255) / 255 };
  }
  function resolveColor(ds2, token) {
    const hex = ds2.tokens.color[token];
    if (hex === void 0) throw new Error(`\uC54C \uC218 \uC5C6\uB294 \uC0C9\uC0C1 \uD1A0\uD070\uC785\uB2C8\uB2E4: ${token}`);
    return hexToRgb(hex);
  }
  function themeToken(ds2, theme, role2) {
    return ds2.themes[theme][role2];
  }
  function variableName(token) {
    return `color/${token.replace(/\./g, "/")}`;
  }
  var WEIGHT_STYLES = { 400: "Regular", 700: "Bold" };
  function weightToStyle(weight) {
    const style = WEIGHT_STYLES[weight];
    if (style === void 0) throw new Error(`\uC9C0\uC6D0\uD558\uC9C0 \uC54A\uB294 \uD3F0\uD2B8 \uAD75\uAE30\uC785\uB2C8\uB2E4: ${weight}`);
    return style;
  }
  function requiredFontStyles(ds2) {
    return [...new Set(Object.values(ds2.tokens.type).map((t) => weightToStyle(t.weight)))];
  }
  function pickFontFamily(available, ds2) {
    const styles = requiredFontStyles(ds2);
    const has = (family) => styles.every((style) => available.some((f) => f.family === family && f.style === style));
    if (has(ds2.font.family)) return { family: ds2.font.family, usedFallback: false };
    return { family: ds2.font.fallback, usedFallback: true };
  }
  function chunk(items, size) {
    const rows = [];
    for (let i = 0; i < items.length; i += size) rows.push(items.slice(i, i + size));
    return rows;
  }

  // src/builders.ts
  var MASTER_KEYS = [
    "EventHero",
    "SectionHeader",
    "StepItem",
    "BookCard",
    "BenefitCard",
    "NoticeItem",
    "PrimaryCTA"
  ];
  var DS_PAGE_NAME = "Design System";
  function make(ctx, node) {
    ctx.created.push(node);
    return node;
  }
  function discard(nodes) {
    for (const node of [...nodes].reverse()) {
      if (!node.removed) node.remove();
    }
  }
  function space(ctx, key) {
    const v = ctx.ds.tokens.space[key];
    if (v === void 0) throw new Error(`\uC54C \uC218 \uC5C6\uB294 \uAC04\uACA9 \uD1A0\uD070\uC785\uB2C8\uB2E4: ${key}`);
    return v;
  }
  function radius(ctx, key) {
    const v = ctx.ds.tokens.radius[key];
    if (v === void 0) throw new Error(`\uC54C \uC218 \uC5C6\uB294 \uB77C\uC6B4\uB4DC \uD1A0\uD070\uC785\uB2C8\uB2E4: ${key}`);
    return v;
  }
  function tokenPaint(ctx, token) {
    var _a;
    const paint = { type: "SOLID", color: resolveColor(ctx.ds, token) };
    const variable = (_a = ctx.variables) == null ? void 0 : _a.get(token);
    return variable ? figma.variables.setBoundVariableForPaint(paint, "color", variable) : paint;
  }
  function layout(node, o) {
    var _a, _b, _c, _d, _e;
    node.layoutMode = o.dir;
    if (typeof o.width === "number") node.resize(o.width, node.height);
    const fixedWidth = typeof o.width === "number";
    if (o.dir === "VERTICAL") {
      node.primaryAxisSizingMode = "AUTO";
      node.counterAxisSizingMode = fixedWidth ? "FIXED" : "AUTO";
    } else {
      node.primaryAxisSizingMode = fixedWidth ? "FIXED" : "AUTO";
      node.counterAxisSizingMode = "AUTO";
    }
    node.itemSpacing = (_a = o.gap) != null ? _a : 0;
    node.paddingLeft = (_b = o.padX) != null ? _b : 0;
    node.paddingRight = (_c = o.padX) != null ? _c : 0;
    node.paddingTop = (_d = o.padTop) != null ? _d : 0;
    node.paddingBottom = (_e = o.padBottom) != null ? _e : 0;
    if (o.center) {
      node.primaryAxisAlignItems = "CENTER";
      node.counterAxisAlignItems = "CENTER";
    }
    node.fills = [];
  }
  function fillWidth(node) {
    node.layoutSizingHorizontal = "FILL";
  }
  function addText(ctx, parent, owner, slot) {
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
  function newComponent(ctx, key, o) {
    const c = make(ctx, figma.createComponent());
    c.name = key;
    layout(c, o);
    return c;
  }
  function newFrame(ctx, name, o) {
    const f = make(ctx, figma.createFrame());
    f.name = name;
    layout(f, o);
    return f;
  }
  var MASTER_BUILDERS = {
    EventHero(ctx) {
      const c = newComponent(ctx, "EventHero", {
        dir: "VERTICAL",
        width: ctx.ds.canvas.width,
        gap: space(ctx, "sm"),
        padX: ctx.ds.canvas.padding,
        padTop: space(ctx, "xxl"),
        padBottom: space(ctx, "xxl")
      });
      c.fills = [tokenPaint(ctx, "hero.warm")];
      addText(ctx, c, c, { name: "Eyebrow", type: "caption", color: "text.secondary", text: "EYEBROW", fill: true });
      addText(ctx, c, c, { name: "Title", type: "display", color: "text.primary", text: "\uC774\uBCA4\uD2B8 \uC81C\uBAA9", fill: true });
      addText(ctx, c, c, { name: "Subtitle", type: "body", color: "text.secondary", text: "\uC774\uBCA4\uD2B8 \uBD80\uC81C\uBAA9", fill: true });
      addText(ctx, c, c, { name: "Period", type: "caption", color: "text.secondary", text: "2025.01.01 \u2013 2025.01.31", fill: true });
      return c;
    },
    SectionHeader(ctx) {
      const c = newComponent(ctx, "SectionHeader", {
        dir: "VERTICAL",
        width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
        gap: space(ctx, "xs"),
        padTop: space(ctx, "md")
      });
      addText(ctx, c, c, { name: "Title", type: "title", color: "text.primary", text: "\uC139\uC158 \uC81C\uBAA9", fill: true });
      addText(ctx, c, c, { name: "Description", type: "body", color: "text.secondary", text: "\uC139\uC158 \uC124\uBA85", fill: true });
      return c;
    },
    StepItem(ctx) {
      const c = newComponent(ctx, "StepItem", {
        dir: "HORIZONTAL",
        width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
        gap: space(ctx, "md"),
        padTop: space(ctx, "sm"),
        padBottom: space(ctx, "sm")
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
      addText(ctx, body, c, { name: "Title", type: "title", color: "text.primary", text: "\uB2E8\uACC4 \uC81C\uBAA9", fill: true });
      addText(ctx, body, c, { name: "Description", type: "body", color: "text.secondary", text: "\uB2E8\uACC4 \uC124\uBA85", fill: true });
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
      addText(ctx, c, c, { name: "Title", type: "body", color: "text.primary", text: "\uB3C4\uC11C \uC81C\uBAA9", fill: true });
      addText(ctx, c, c, { name: "Author", type: "caption", color: "text.secondary", text: "\uC800\uC790", fill: true });
      return c;
    },
    BenefitCard(ctx) {
      const c = newComponent(ctx, "BenefitCard", {
        dir: "VERTICAL",
        width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
        gap: space(ctx, "sm"),
        padX: space(ctx, "lg"),
        padTop: space(ctx, "lg"),
        padBottom: space(ctx, "lg")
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
        padBottom: space(ctx, "xs")
      });
      box.cornerRadius = radius(ctx, "sm");
      box.fills = [tokenPaint(ctx, "accent.amber")];
      c.appendChild(box);
      addText(ctx, box, c, { name: "Badge", type: "caption", color: "text.primary", text: "BADGE" });
      addText(ctx, c, c, { name: "Headline", type: "title", color: "text.primary", text: "\uD61C\uD0DD \uD5E4\uB4DC\uB77C\uC778", fill: true });
      addText(ctx, c, c, { name: "Description", type: "body", color: "text.secondary", text: "\uD61C\uD0DD \uC124\uBA85", fill: true });
      return c;
    },
    NoticeItem(ctx) {
      const c = newComponent(ctx, "NoticeItem", {
        dir: "HORIZONTAL",
        width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2
      });
      addText(ctx, c, c, { name: "Text", type: "body", color: "text.secondary", text: "\u2022 \uC720\uC758\uC0AC\uD56D", fill: true });
      return c;
    },
    PrimaryCTA(ctx) {
      const c = newComponent(ctx, "PrimaryCTA", {
        dir: "HORIZONTAL",
        width: ctx.ds.canvas.width - ctx.ds.canvas.padding * 2,
        padX: space(ctx, "lg"),
        padTop: space(ctx, "lg"),
        padBottom: space(ctx, "lg"),
        center: true
      });
      c.cornerRadius = radius(ctx, "md");
      c.fills = [tokenPaint(ctx, "accent.amber")];
      addText(ctx, c, c, { name: "Label", type: "button", color: "text.primary", text: "\uBC84\uD2BC" });
      return c;
    }
  };
  async function loadFonts(ds2) {
    const available = (await figma.listAvailableFontsAsync()).map((f) => f.fontName);
    const picked = pickFontFamily(available, ds2);
    await Promise.all([
      ...requiredFontStyles(ds2).map((style) => figma.loadFontAsync({ family: picked.family, style })),
      // New text nodes start as Inter Regular; Figma wants the outgoing font loaded too.
      figma.loadFontAsync({ family: "Inter", style: "Regular" })
    ]);
    return picked;
  }
  async function ensureVariables(ctx) {
    var _a;
    const { ds: ds2 } = ctx;
    let collection = (await figma.variables.getLocalVariableCollectionsAsync()).find((c) => c.name === ds2.name);
    if (!collection) collection = make(ctx, figma.variables.createVariableCollection(ds2.name));
    const collectionId = collection.id;
    const existing = (await figma.variables.getLocalVariablesAsync("COLOR")).filter(
      (v) => v.variableCollectionId === collectionId
    );
    const result = /* @__PURE__ */ new Map();
    for (const token of Object.keys(ds2.tokens.color)) {
      const name = variableName(token);
      const variable = (_a = existing.find((v) => v.name === name)) != null ? _a : make(ctx, figma.variables.createVariable(name, collection, "COLOR"));
      variable.setValueForMode(collection.modes[0].modeId, resolveColor(ds2, token));
      result.set(token, variable);
    }
    return result;
  }
  async function ensureMasters(ctx) {
    let page = figma.root.children.find((p) => p.name === DS_PAGE_NAME);
    if (!page) {
      page = make(ctx, figma.createPage());
      page.name = DS_PAGE_NAME;
    }
    await page.loadAsync();
    const existing = /* @__PURE__ */ new Map();
    for (const node of page.children) {
      const key = getMeta(node, "ds_key");
      if (node.type === "COMPONENT" && key) existing.set(key, node);
    }
    const step = ctx.ds.canvas.width + 40;
    const masters = {};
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
  function instance(ctx, key) {
    return make(ctx, ctx.masters[key].createInstance());
  }
  function layer(inst, name) {
    const found = inst.findOne((n) => n.name === name);
    if (!found) throw new Error(`\uCEF4\uD3EC\uB10C\uD2B8 \uB808\uC774\uC5B4\uB97C \uCC3E\uC744 \uC218 \uC5C6\uC2B5\uB2C8\uB2E4: ${inst.name}/${name}`);
    return found;
  }
  function setSlot(inst, name, value) {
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
      }
    }
    if (target.type !== "TEXT") throw new Error(`\uD14D\uC2A4\uD2B8 \uB808\uC774\uC5B4\uAC00 \uC544\uB2D9\uB2C8\uB2E4: ${inst.name}/${name}`);
    target.characters = value;
  }
  function paintLayer(ctx, node, token) {
    if (!("fills" in node)) throw new Error(`\uCC44\uC6B0\uAE30\uB97C \uC9C0\uC6D0\uD558\uC9C0 \uC54A\uB294 \uB808\uC774\uC5B4\uC785\uB2C8\uB2E4: ${node.name}`);
    node.fills = [tokenPaint(ctx, token)];
  }
  function role(ctx, r) {
    return themeToken(ctx.ds, ctx.theme, r);
  }
  function wrapper(ctx, section, o = {}) {
    const pad = ctx.ds.canvas.padding;
    const f = newFrame(ctx, `${section.component} \xB7 ${section.id}`, {
      dir: "VERTICAL",
      width: "hug",
      padX: pad,
      padTop: space(ctx, "md"),
      padBottom: space(ctx, "md"),
      ...o
    });
    return f;
  }
  function appendFill(parent, child) {
    parent.appendChild(child);
    fillWidth(child);
  }
  var SECTION_BUILDERS = {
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
            const cover = layer(inst, "Cover");
            if (cover.type !== "RECTANGLE") throw new Error("Cover \uB808\uC774\uC5B4\uAC00 \uC0AC\uAC01\uD615\uC774 \uC544\uB2D9\uB2C8\uB2E4.");
            cover.fills = [{ type: "SOLID", color: hexToRgb(book.cover) }];
          }
        }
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
        setSlot(inst, "Text", `\u2022 ${item}`);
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
    }
  };
  function buildSection(section, ctx) {
    const build = SECTION_BUILDERS[section.component];
    const node = build(section, ctx);
    setMeta(node, "section_id", section.id);
    setMeta(node, "component", section.component);
    setMeta(node, "spec_hash", ctx.specHash);
    return node;
  }
  function buildPageFrame(specId, spec, ctx) {
    const frame = newFrame(ctx, `Event \xB7 ${specId}`, { dir: "VERTICAL", width: ctx.ds.canvas.width });
    frame.fills = [tokenPaint(ctx, "bg.page")];
    setMeta(frame, "spec_id", specId);
    setMeta(frame, "spec_hash", ctx.specHash);
    for (const section of spec.sections) {
      const node = buildSection(section, ctx);
      appendFill(frame, node);
    }
    return frame;
  }

  // ../shared/design-system.json
  var design_system_default = {
    version: "1.0",
    name: "Demo Event DS (\uAC00\uC0C1 \uB514\uC790\uC778 \uC2DC\uC2A4\uD15C)",
    canvas: { width: 375, padding: 20 },
    font: { family: "Noto Sans KR", fallback: "Inter" },
    tokens: {
      color: {
        "bg.page": "#FFFFFF",
        "bg.subtle": "#F5F3EE",
        "hero.warm": "#F8E7B9",
        "hero.calm": "#DCEAE4",
        "hero.bold": "#22283A",
        "text.primary": "#1E2026",
        "text.secondary": "#5C616C",
        "text.inverse": "#FFFFFF",
        "accent.amber": "#F2B233",
        "accent.teal": "#0E7C74",
        "accent.coral": "#C93F27",
        "border.default": "#E3E0D8"
      },
      type: {
        display: { size: 26, line: 34, weight: 700 },
        title: { size: 18, line: 26, weight: 700 },
        body: { size: 14, line: 22, weight: 400 },
        caption: { size: 12, line: 18, weight: 400 },
        button: { size: 16, line: 24, weight: 700 }
      },
      space: { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 },
      radius: { sm: 6, md: 10, lg: 16 }
    },
    themes: {
      warm: {
        hero_bg: "hero.warm",
        hero_text: "text.primary",
        hero_sub: "text.secondary",
        accent: "accent.amber",
        on_accent: "text.primary"
      },
      calm: {
        hero_bg: "hero.calm",
        hero_text: "text.primary",
        hero_sub: "text.secondary",
        accent: "accent.teal",
        on_accent: "text.inverse"
      },
      bold: {
        hero_bg: "hero.bold",
        hero_text: "text.inverse",
        hero_sub: "text.inverse",
        accent: "accent.coral",
        on_accent: "text.inverse"
      }
    },
    components: {
      EventHero: {
        code: "EventHero",
        purpose: "\uD398\uC774\uC9C0 \uCD5C\uC0C1\uB2E8 \uD0C0\uC774\uD2C0 \uC601\uC5ED. \uBC18\uB4DC\uC2DC \uCCAB \uC139\uC158, 1\uAC1C.",
        limits: { eyebrow: 16, title: 24, subtitle: 44 }
      },
      SectionHeader: {
        code: "SectionHeader",
        purpose: "\uB4A4\uB530\uB974\uB294 \uC139\uC158\uC758 \uC18C\uC81C\uBAA9\uACFC \uD55C \uC904 \uC124\uBA85.",
        limits: { title: 20, description: 60 }
      },
      HowToSteps: {
        code: "HowToSteps",
        purpose: "\uCC38\uC5EC \uBC29\uBC95\uC744 \uBC88\uD638 \uB2E8\uACC4\uB85C \uC548\uB0B4.",
        limits: { "steps.title": 18, "steps.description": 40 },
        counts: { steps: [2, 4] }
      },
      BookGrid: {
        code: "BookGrid",
        purpose: "\uB3C4\uC11C \uCE74\uB4DC \uADF8\uB9AC\uB4DC. book_ids\uB294 \uD655\uC815\uB41C \uB3C4\uC11C ID\uB9CC \uC0AC\uC6A9.",
        limits: {},
        counts: { book_ids: [1, 6] }
      },
      BenefitCard: {
        code: "BenefitCard",
        purpose: "\uD655\uC815\uB41C \uD61C\uD0DD\uC744 \uAC15\uC870\uD558\uB294 \uCE74\uB4DC. \uD655\uC815 \uD61C\uD0DD\uC774 \uC5C6\uC73C\uBA74 \uC4F0\uC9C0 \uC54A\uB294\uB2E4.",
        limits: { badge: 8, headline: 22, description: 60 }
      },
      NoticeList: {
        code: "NoticeList",
        purpose: "\uCC38\uC5EC \uC870\uAC74\xB7\uC720\uC758\uC0AC\uD56D \uBAA9\uB85D. \uD655\uC815\uB41C \uC870\uAC74 \uBB38\uAD6C\uB294 \uADF8\uB300\uB85C \uD3EC\uD568.",
        limits: { items: 60 },
        counts: { items: [1, 6] }
      },
      PrimaryCTA: {
        code: "PrimaryCTA",
        purpose: "\uC8FC\uC694 \uD589\uB3D9 \uBC84\uD2BC. \uC815\uD655\uD788 1\uAC1C.",
        limits: { label: 12 }
      }
    },
    page: { min_sections: 3, max_sections: 8 },
    actions: {
      join_event: "\uC774\uBCA4\uD2B8 \uCC38\uC5EC API \uD638\uCD9C \uD6C4 \uCC38\uC5EC \uC644\uB8CC \uC0C1\uD0DC\uB85C \uC804\uD658",
      subscribe: "\uAD6C\uB3C5 \uACB0\uC81C \uD50C\uB85C\uC6B0\uB85C \uC774\uB3D9",
      open_book_list: "\uC774\uBCA4\uD2B8 \uB3C4\uC11C \uBAA9\uB85D \uD654\uBA74\uC73C\uB85C \uC774\uB3D9"
    }
  };

  // src/run.ts
  var ds = design_system_default;
  function bookMap(input) {
    const blank = input === null || input === void 0 || typeof input === "string" && input.trim() === "";
    return new Map((blank ? [] : parseBooks(input)).map((b) => [b.id, b]));
  }
  function sectionNodeOf(node) {
    let cur = node;
    while (cur && cur.type !== "PAGE" && cur.type !== "DOCUMENT") {
      const parent = cur.parent;
      if (parent && parent.type === "FRAME" && getMeta(cur, "section_id") && getMeta(parent, "spec_id")) {
        return { section: cur, page: parent };
      }
      cur = parent;
    }
    return null;
  }
  async function prepare(record, books, created, warnings) {
    const font = await loadFonts(ds);
    if (font.usedFallback) warnings.push(`${ds.font.family} \uD3F0\uD2B8\uAC00 \uC5C6\uC5B4 ${font.family}\uB85C \uB300\uCCB4\uD588\uC2B5\uB2C8\uB2E4.`);
    const paint = { ds, fontFamily: font.family, variables: null, created };
    const mark = created.length;
    try {
      paint.variables = await ensureVariables(paint);
    } catch (e) {
      discard(created.splice(mark));
      paint.variables = null;
      warnings.push(`Variables\uB97C \uC4F8 \uC218 \uC5C6\uC5B4 \uACE0\uC815 \uC0C9\uC0C1\uC73C\uB85C \uB300\uCCB4\uD588\uC2B5\uB2C8\uB2E4: ${e.message}`);
    }
    const masters = await ensureMasters(paint);
    return {
      ...paint,
      theme: record.spec.theme,
      specHash: record.spec_hash,
      period: record.spec.period,
      masters,
      books
    };
  }
  function withWarnings(text, warnings) {
    return warnings.length ? `${text} (\uC8FC\uC758: ${warnings.join(" / ")})` : text;
  }
  async function buildAll(msg, created) {
    const record = parseRecord(msg.record, ds);
    const books = bookMap(msg.books);
    const warnings = [];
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
    const text = `${previous ? "\uAD50\uCCB4" : "\uC0DD\uC131"} \uC644\uB8CC: ${frame.name} (\uC139\uC158 ${record.spec.sections.length}\uAC1C)`;
    return { level: warnings.length ? "warn" : "ok", text: withWarnings(text, warnings) };
  }
  async function reapplySelected(msg, created) {
    const record = parseRecord(msg.record, ds);
    const books = bookMap(msg.books);
    const targets = /* @__PURE__ */ new Map();
    for (const node of figma.currentPage.selection) {
      const hit = sectionNodeOf(node);
      if (hit) targets.set(hit.section.id, hit);
    }
    if (targets.size === 0) throw new Error("\uC120\uD0DD\uB41C \uC139\uC158\uC774 \uC5C6\uC2B5\uB2C8\uB2E4. \uC0DD\uC131\uB41C \uD398\uC774\uC9C0 \uC548\uC758 \uC139\uC158\uC744 \uC120\uD0DD\uD558\uC138\uC694.");
    const plans = [...targets.values()].map(({ section, page }) => {
      const specId = getMeta(page, "spec_id");
      if (specId !== record.spec_id) {
        throw new Error(`\uC120\uD0DD\uD55C \uC139\uC158\uC740 \uB2E4\uB978 Spec(${specId})\uC758 \uAC83\uC785\uB2C8\uB2E4. \uD604\uC7AC Spec: ${record.spec_id}`);
      }
      const sectionId = getMeta(section, "section_id");
      const spec = record.spec.sections.find((s) => s.id === sectionId);
      if (!spec) throw new Error(`Spec\uC5D0 \uC139\uC158 ${sectionId}\uC774(\uAC00) \uC5C6\uC2B5\uB2C8\uB2E4.`);
      return { old: section, page, spec };
    });
    const warnings = [];
    const ctx = await prepare(record, books, created, warnings);
    const replacements = plans.map((p) => ({ ...p, fresh: buildSection(p.spec, ctx) }));
    for (const { old, page, fresh } of replacements) {
      page.insertChild(page.children.indexOf(old), fresh);
      fresh.layoutSizingHorizontal = "FILL";
      old.remove();
    }
    figma.currentPage.selection = replacements.map((r) => r.fresh);
    return { level: warnings.length ? "warn" : "ok", text: withWarnings(`\uC139\uC158 ${replacements.length}\uAC1C\uB97C \uB2E4\uC2DC \uC801\uC6A9\uD588\uC2B5\uB2C8\uB2E4.`, warnings) };
  }

  // src/code.ts
  function report(level, text) {
    figma.ui.postMessage({ type: "status", level, text });
  }
  var busy = false;
  figma.showUI(__html__, { width: 380, height: 640 });
  figma.ui.onmessage = async (msg) => {
    if (msg.type === "close") {
      figma.closePlugin();
      return;
    }
    if (busy) return;
    busy = true;
    const created = [];
    try {
      const result = msg.type === "build" ? await buildAll(msg, created) : await reapplySelected(msg, created);
      report(result.level, result.text);
    } catch (e) {
      discard(created);
      const message = e instanceof Error ? e.message : String(e);
      figma.notify(message, { error: true });
      report("error", message);
    } finally {
      busy = false;
    }
  };
})();
