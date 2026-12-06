const store = new Map<string, string>();

export function setMeta(node: BaseNode, key: string, value: string): void {
  store.set(`${node.id}|${key}`, value);
}

export function getMeta(node: BaseNode, key: string): string {
  return store.get(`${node.id}|${key}`) ?? "";
}
