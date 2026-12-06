import { discard, type Removable } from "../src/builders";
import { buildAll } from "../src/run";
import books from "./books.json";
import record from "./record.json";

export async function run(): Promise<unknown> {
  const created: Removable[] = [];
  try {
    const result = await buildAll({ type: "build", record, books }, created);
    const frame = figma.currentPage.children[figma.currentPage.children.length - 1];
    return {
      ok: true,
      status: result,
      frameId: frame.id,
      frameName: frame.name,
      frameSize: [Math.round(frame.width), Math.round(frame.height)],
      createdIds: created.map((c) => ("id" in c ? c.id : "")).filter(Boolean),
    };
  } catch (e) {
    discard(created);
    const err = e as Error;
    return { ok: false, error: err.message, stack: String(err.stack || "").slice(0, 1500) };
  }
}
