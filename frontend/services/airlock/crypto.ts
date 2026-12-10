/**
 * Web Crypto building blocks for the AIRLOCK vault. Nothing here talks to the network.
 * Matches backend/services/airlock.py (capsule shares) and backend/services/distribution.py (packages).
 */

export type Bytes = Uint8Array<ArrayBuffer>;

const enc = new TextEncoder();

export function bytes(n: number): Bytes {
  return new Uint8Array(new ArrayBuffer(n));
}

export function utf8(text: string): Bytes {
  const raw = enc.encode(text);
  const out = bytes(raw.length);
  out.set(raw);
  return out;
}

export function fromHex(hex: string): Bytes {
  if (!/^(?:[0-9a-f]{2})*$/i.test(hex)) throw new Error("Invalid hex value.");
  const out = bytes(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}

export function toHex(data: ArrayBuffer | Uint8Array): string {
  const view = data instanceof Uint8Array ? data : new Uint8Array(data);
  return Array.from(view, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function copy(data: Uint8Array, start = 0, end = data.length): Bytes {
  const out = bytes(end - start);
  out.set(data.subarray(start, end));
  return out;
}

export async function sha256(data: Bytes | string): Promise<string> {
  return toHex(await crypto.subtle.digest("SHA-256", typeof data === "string" ? utf8(data) : data));
}

export async function keyId(publicHex: string): Promise<string> {
  return (await sha256(fromHex(publicHex))).slice(0, 16);
}

// ---------- Ed25519 ----------

export async function ed25519Supported(): Promise<boolean> {
  try {
    await crypto.subtle.generateKey({ name: "Ed25519" }, false, ["sign", "verify"]);
    return true;
  } catch {
    return false;
  }
}

/** The vault's device key. The private half is NON-extractable: script can use it to sign but can't read it. */
export async function newDeviceKey(): Promise<{ pair: CryptoKeyPair; publicHex: string }> {
  const pair = (await crypto.subtle.generateKey({ name: "Ed25519" }, false, ["sign", "verify"])) as CryptoKeyPair;
  const publicHex = toHex(await crypto.subtle.exportKey("raw", pair.publicKey));
  return { pair, publicHex };
}

export async function signText(privateKey: CryptoKey, text: string): Promise<string> {
  return toHex(await crypto.subtle.sign({ name: "Ed25519" }, privateKey, utf8(text)));
}

export async function verifyText(publicHex: string, text: string, signatureHex: string): Promise<boolean> {
  try {
    const key = await crypto.subtle.importKey("raw", fromHex(publicHex), { name: "Ed25519" }, false, ["verify"]);
    return await crypto.subtle.verify({ name: "Ed25519" }, key, fromHex(signatureHex), utf8(text));
  } catch {
    return false;
  }
}

// ---------- custodian keys (P-256 ECDH, wrapped under a passphrase) ----------

const PBKDF2_ITERATIONS = 310_000;

export interface WrappedCustodianKey {
  publicKey: string; // uncompressed P-256 point, hex
  keyId: string;
  salt: string;
  nonce: string;
  wrapped: string; // AES-256-GCM(PBKDF2(passphrase)) of the PKCS#8 private key, hex
  iterations: number;
}

async function passphraseKey(passphrase: string, salt: Bytes, iterations: number): Promise<CryptoKey> {
  const base = await crypto.subtle.importKey("raw", utf8(passphrase), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt, iterations }, base,
    { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

function wrapAad(centre: string, kid: string): Bytes {
  return utf8(`KAVACH-CUSTODIAN|${centre}|${kid}`);
}

export async function newCustodianKey(passphrase: string, centre: string): Promise<WrappedCustodianKey> {
  const pair = (await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, true, ["deriveBits"])) as CryptoKeyPair;
  const publicKey = toHex(await crypto.subtle.exportKey("raw", pair.publicKey));
  const kid = await keyId(publicKey);
  const pkcs8 = new Uint8Array(await crypto.subtle.exportKey("pkcs8", pair.privateKey));
  const salt = crypto.getRandomValues(bytes(16));
  const nonce = crypto.getRandomValues(bytes(12));
  const kek = await passphraseKey(passphrase, salt, PBKDF2_ITERATIONS);
  const wrapped = await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce, additionalData: wrapAad(centre, kid) },
    kek, copy(pkcs8));
  pkcs8.fill(0);
  return { publicKey, keyId: kid, salt: toHex(salt), nonce: toHex(nonce), wrapped: toHex(wrapped), iterations: PBKDF2_ITERATIONS };
}

/** Unlock a custodian's private key with their passphrase. Throws on a wrong passphrase. */
export async function unlockCustodian(k: WrappedCustodianKey, passphrase: string, centre: string): Promise<CryptoKey> {
  const kek = await passphraseKey(passphrase, fromHex(k.salt), k.iterations);
  let pkcs8: Bytes;
  try {
    pkcs8 = new Uint8Array(await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: fromHex(k.nonce), additionalData: wrapAad(centre, k.keyId) }, kek, fromHex(k.wrapped))) as Bytes;
  } catch {
    throw new Error("Wrong passphrase for this custodian.");
  }
  try {
    return await crypto.subtle.importKey("pkcs8", pkcs8, { name: "ECDH", namedCurve: "P-256" }, false, ["deriveBits"]);
  } finally {
    pkcs8.fill(0);
  }
}

export interface WrappedShare {
  slot: string;
  key_id: string;
  ephemeral_public_key: string;
  nonce: string;
  wrapped_share: string;
}

/** ECDH(custodian, ephemeral) -> HKDF-SHA256 -> AES-256-GCM: recover this custodian's half of the key. */
export async function openShare(privateKey: CryptoKey, share: WrappedShare, capsuleCode: string): Promise<Bytes> {
  const eph = await crypto.subtle.importKey("raw", fromHex(share.ephemeral_public_key), { name: "ECDH", namedCurve: "P-256" }, false, []);
  const secret = await crypto.subtle.deriveBits({ name: "ECDH", public: eph }, privateKey, 256);
  const info = utf8(`KAVACH-TAC-SHARE|${capsuleCode}|${share.slot}|${share.key_id}`);
  const hkdf = await crypto.subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]);
  const aes = await crypto.subtle.deriveKey({ name: "HKDF", hash: "SHA-256", salt: bytes(32), info }, hkdf,
    { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
  return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: fromHex(share.nonce), additionalData: info }, aes,
    fromHex(share.wrapped_share))) as Bytes;
}

/** Combine both halves and open the sealed package. The combined key is wiped straight after use. */
export async function openPackage(shareA: Bytes, shareB: Bytes, blob: Bytes, binding: string): Promise<Bytes> {
  const dek = bytes(32);
  for (let i = 0; i < 32; i++) dek[i] = shareA[i] ^ shareB[i];
  try {
    const key = await crypto.subtle.importKey("raw", dek, "AES-GCM", false, ["decrypt"]);
    return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: copy(blob, 6, 18), additionalData: utf8(binding) },
      key, copy(blob, 18))) as Bytes;
  } finally {
    dek.fill(0);
  }
}

export const PACKAGE_MAGIC = "KVPKG1";

export function hasPackageMagic(blob: Uint8Array): boolean {
  return blob.length > 18 && String.fromCharCode(...blob.subarray(0, 6)) === PACKAGE_MAGIC;
}
