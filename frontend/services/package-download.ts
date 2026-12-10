/**
 * Centre package download and verification in the browser (Phase 7).
 *
 * The sealed package is fetched in small Range requests, so an interrupted download resumes from
 * the last byte received. Every resumed request carries If-Range with the package's ETag (its
 * SHA-256): if the package was replaced meanwhile the server sends the whole new file instead of a
 * mismatched tail, and the download starts over.
 *
 * Verification here uses Web Crypto: SHA-256 of the received bytes against the signed manifest, and
 * the Ed25519 manifest signature (where the browser supports Ed25519). The backend then repeats all
 * checks before the centre is marked READY — the browser's result alone never marks it ready.
 * The package stays sealed: no decryption key is issued to centres in this phase.
 */

import { API_BASE_URL, ApiError, UNAUTHORIZED_EVENT } from "./api";

const CHUNK = 4 * 1024;

export interface ProgressInfo {
  received: number;
  total: number | null;
}

export class PackageDownload {
  private chunks: Uint8Array<ArrayBuffer>[] = [];
  received = 0;
  total: number | null = null;
  private etag: string | null = null;

  constructor(readonly packageId: number) {}

  get complete(): boolean {
    return this.total !== null && this.received >= this.total;
  }

  private reset() {
    this.chunks = [];
    this.received = 0;
    this.total = null;
    this.etag = null;
  }

  /** Download (or resume) until complete. Throws on network errors, abort or HTTP errors. */
  async run(onProgress: (p: ProgressInfo) => void, signal?: AbortSignal): Promise<Uint8Array<ArrayBuffer>> {
    while (!this.complete) {
      const headers: Record<string, string> = { Range: `bytes=${this.received}-${this.received + CHUNK - 1}` };
      if (this.etag) headers["If-Range"] = this.etag;
      let res: Response;
      try {
        res = await fetch(`${API_BASE_URL}/api/centre/packages/${this.packageId}/file`, {
          credentials: "include",
          headers,
          signal,
          cache: "no-store",
        });
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") throw new ApiError("Download paused.", 0);
        throw new ApiError("Connection lost while downloading. Resume to continue from the last byte received.", 0);
      }
      if (!res.ok) {
        let detail = res.statusText;
        try {
          const body = await res.json();
          if (typeof body?.detail === "string") detail = body.detail;
        } catch {
          /* not JSON */
        }
        if (res.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
        throw new ApiError(detail || `Download failed (${res.status})`, res.status);
      }
      const buf = new Uint8Array(await res.arrayBuffer());
      if (res.status === 200) {
        // Whole file: the server ignored the range or the package changed (If-Range mismatch).
        this.reset();
        this.chunks = [buf];
        this.received = this.total = buf.byteLength;
        this.etag = res.headers.get("ETag");
      } else {
        const m = /bytes (\d+)-(\d+)\/(\d+)/.exec(res.headers.get("Content-Range") ?? "");
        if (!m || Number(m[1]) !== this.received) {
          this.reset(); // unexpected range — start again rather than stitch a wrong file
          continue;
        }
        this.chunks.push(buf);
        this.received += buf.byteLength;
        this.total = Number(m[3]);
        this.etag = this.etag ?? res.headers.get("ETag");
      }
      onProgress({ received: this.received, total: this.total });
    }
    return this.bytes();
  }

  bytes(): Uint8Array<ArrayBuffer> {
    const out = new Uint8Array(new ArrayBuffer(this.received));
    let offset = 0;
    for (const c of this.chunks) {
      out.set(c, offset);
      offset += c.byteLength;
    }
    return out;
  }
}

function hexToBytes(hex: string): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(new ArrayBuffer(hex.length / 2));
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}

export async function sha256Hex(data: Uint8Array<ArrayBuffer>): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Verify an Ed25519 signature over `message` with Web Crypto. "unsupported" if the browser lacks Ed25519. */
export async function verifyEd25519(publicKeyHex: string, signatureHex: string, message: string): Promise<"valid" | "invalid" | "unsupported"> {
  let key: CryptoKey;
  try {
    key = await crypto.subtle.importKey("raw", hexToBytes(publicKeyHex), { name: "Ed25519" }, false, ["verify"]);
  } catch {
    return "unsupported";
  }
  try {
    const ok = await crypto.subtle.verify({ name: "Ed25519" }, key, hexToBytes(signatureHex), new TextEncoder().encode(message));
    return ok ? "valid" : "invalid";
  } catch {
    return "invalid";
  }
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}
