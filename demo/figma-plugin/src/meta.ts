// 노드 메타데이터 접근을 한곳에 둔다. 검증용 번들은 pluginData 를 지원하지 않는 환경에서 이 모듈만 바꿔 끼운다.
export function setMeta(node: BaseNode, key: string, value: string): void {
  node.setPluginData(key, value);
}

export function getMeta(node: BaseNode, key: string): string {
  return node.getPluginData(key);
}
