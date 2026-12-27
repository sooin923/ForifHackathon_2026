// 고치던 내용을 잠시 뒤 한꺼번에 저장한다. 요청은 하나씩 차례로 보내서 옛 내용이 새 내용을 덮지 않는다.
export function createDraftSaver<T>(send: (id: number, draft: T) => Promise<unknown>, delay = 800) {
  let pending: { id: number; draft: T } | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let last: Promise<unknown> = Promise.resolve();
  let session = 0;

  // 남은 내용을 바로 저장하고, 앞서 보낸 요청까지 끝나기를 기다린다. 실패하면 내용은 남겨 둔다.
  function flush(): Promise<void> {
    clearTimeout(timer);
    const run = last.then(async () => {
      const item = pending;
      if (!item) return;
      const current = session;
      pending = null;
      try { await send(item.id, item.draft); }
      catch (e) { if (current === session) pending ??= item; throw e; }
    });
    last = run.catch(() => {});
    return run;
  }
  return {
    flush,
    change(id: number, draft: T) {
      pending = { id, draft };
      clearTimeout(timer);
      timer = setTimeout(() => { flush().catch(() => {}); }, delay);
    },
    discard() { session += 1; pending = null; clearTimeout(timer); },
  };
}
