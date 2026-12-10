// Finished analyses live in this browser (IndexedDB), because the free server keeps
// nothing: its disk is wiped when it sleeps or restarts. One record per analysis:
// the results JSON + the download files as Blobs.
import type { Results } from "./types";

const DB = "icp-finder";
const STORE = "runs";

export type SavedRun = {
  id: string;
  company: string;
  made_at: string;
  saved_at: number;
  n: number;
  competitors: string[];
  payload: Results;
  files: Record<string, Blob>;
};

export type RunSummary = Omit<SavedRun, "payload" | "files">;

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "id" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, mode);
    const req = fn(t.objectStore(STORE));
    t.oncomplete = () => {
      db.close();
      resolve(req.result);
    };
    t.onerror = () => reject(t.error);
  });
}

export const saveRun = (run: SavedRun) => tx("readwrite", (s) => s.put(run));
export const getRun = (id: string) => tx<SavedRun | undefined>("readonly", (s) => s.get(id));
export const deleteRun = (id: string) => tx("readwrite", (s) => s.delete(id));

export async function listRuns(): Promise<RunSummary[]> {
  const all = await tx<SavedRun[]>("readonly", (s) => s.getAll());
  return all
    .map((r): RunSummary => ({ id: r.id, company: r.company, made_at: r.made_at, saved_at: r.saved_at, n: r.n, competitors: r.competitors }))
    .sort((a, b) => b.saved_at - a.saved_at);
}
