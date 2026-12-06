import { discard, type Removable } from "./builders";
import { buildAll, reapplySelected, type RunMessage } from "./run";

type UiMessage = RunMessage | { type: "close" };

function report(level: "ok" | "warn" | "error", text: string): void {
  figma.ui.postMessage({ type: "status", level, text });
}

let busy = false;

figma.showUI(__html__, { width: 380, height: 640 });

figma.ui.onmessage = async (msg: UiMessage) => {
  if (msg.type === "close") {
    figma.closePlugin();
    return;
  }
  if (busy) return;
  busy = true;
  const created: Removable[] = [];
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
