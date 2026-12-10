/**
 * AIRLOCK local storage (IndexedDB, this browser only).
 *
 * What is stored: the vault's identity and non-extractable Ed25519 device key, the pinned trust anchors,
 * the custodians' private keys ENCRYPTED under their passphrases, the sealed (still encrypted) package,
 * the signed capsule, revocations, the one-time release record and the signed audit chain.
 * What is never stored: the plaintext paper, the package data key, a custodian share or a passphrase.
 */

const DB_NAME = "kavach-airlock";
const DB_VERSION = 1;

export interface StoredEvent {
  seq: number;
  id: string;
  kind: string;
  at: string;
  body: string;
  signature: string;
  hash: string;
  synced: boolean;
}

let dbPromise: Promise<IDBDatabase> | null = null;

function open(): Promise<IDBDatabase> {
  if (!dbPromise) {
    dbPromise = new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains("kv")) db.createObjectStore("kv");
        if (!db.objectStoreNames.contains("events")) db.createObjectStore("events", { keyPath: "seq" });
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => {
        dbPromise = null;
        reject(req.error ?? new Error("IndexedDB is not available in this browser."));
      };
    });
  }
  return dbPromise;
}

function run<T>(store: string, mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T> | void): Promise<T> {
  return open().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const tx = db.transaction(store, mode);
        const req = fn(tx.objectStore(store));
        let result: T;
        if (req) req.onsuccess = () => (result = req.result);
        tx.oncomplete = () => resolve(result);
        tx.onerror = () => reject(tx.error);
        tx.onabort = () => reject(tx.error ?? new Error("Storage transaction aborted."));
      }),
  );
}

export const kv = {
  get: <T>(key: string) => run<T | undefined>("kv", "readonly", (s) => s.get(key) as IDBRequest<T | undefined>),
  set: (key: string, value: unknown) => run<IDBValidKey>("kv", "readwrite", (s) => s.put(value, key)),
  del: (key: string) => run<undefined>("kv", "readwrite", (s) => s.delete(key)),
};

export const events = {
  all: () => run<StoredEvent[]>("events", "readonly", (s) => s.getAll() as IDBRequest<StoredEvent[]>),
  put: (e: StoredEvent) => run<IDBValidKey>("events", "readwrite", (s) => s.put(e)),
  markSynced: (seqs: number[]) =>
    run<void>("events", "readwrite", (s) => {
      for (const seq of seqs) {
        const req = s.get(seq);
        req.onsuccess = () => {
          if (req.result) s.put({ ...(req.result as StoredEvent), synced: true });
        };
      }
    }),
};

/** Remove everything this vault stored (used only when the vault is deliberately reset). */
export async function wipeVault(): Promise<void> {
  await run<undefined>("kv", "readwrite", (s) => s.clear());
  await run<undefined>("events", "readwrite", (s) => s.clear());
}
