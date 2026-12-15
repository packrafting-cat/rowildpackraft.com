#!/usr/bin/env node
// Descarga del Wayback Machine el HTML crudo (id_) de todas las páginas de rowildpackraft.com
// y los ficheros de wp-content/uploads, para reconstruir la web estática.
//
// Salida (en la carpeta indicada, por defecto ./wayback):
//   html/<ruta>/<idioma>.html   HTML original (en = sin ?lang, es = ?lang=es)
//   uploads/<ruta>              imágenes y PDFs de wp-content/uploads
//   manifest.json               qué captura se usó para cada URL
//
// Uso: node scripts/descargar-wayback.mjs [carpeta] [--sin-uploads]

import fs from "node:fs/promises";
import path from "node:path";

const DOMINIO = "rowildpackraft.com";
const OUT = path.resolve(process.argv.slice(2).find((a) => !a.startsWith("--")) || "wayback");
const SIN_UPLOADS = process.argv.includes("--sin-uploads");
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

async function pedir(url, tipo = "text", intentos = 6) {
  for (let i = 1; i <= intentos; i++) {
    try {
      const ctrl = AbortSignal.timeout(90_000);
      const r = await fetch(url, { headers: { "User-Agent": "rowildpackraft-restore/1.0 (static archive)" }, signal: ctrl });
      if (r.status === 404 || r.status === 403) return null;
      if (r.status === 429 || r.status >= 500) throw new Error("HTTP " + r.status);
      if (!r.ok) return null;
      return tipo === "buffer" ? Buffer.from(await r.arrayBuffer()) : await r.text();
    } catch (e) {
      if (i === intentos) { console.warn("  ✗", url, e.message); return null; }
      await dormir(2000 * i * i);
    }
  }
}

async function cdx(host) {
  const q = `https://web.archive.org/cdx/search/cdx?url=${host}*&output=json&fl=timestamp,original,statuscode,mimetype,length&filter=statuscode:200`;
  for (let i = 0; i < 8; i++) {
    const t = await pedir(q);
    if (t && t.trim().startsWith("[")) return JSON.parse(t).slice(1);
    await dormir(5000 * (i + 1));
  }
  throw new Error("CDX no disponible para " + host);
}

const EXCLUIR = /wp-json|xmlrpc|\/feed|wp-login|wp-admin|my-account|mi-cuenta|\/cart|\/carrito|checkout|finalizar-compra|add-to-cart|add_to_wishlist|replytocom|cgi-sys|layout_manager|znpb_template|\.well-known|\/comments\/|oembed|\?s=|&s=|wc-ajax|\/embed\/?$/i;

function clave(original) {
  let u;
  try { u = new URL(original.replace(/^http:/, "https:")); } catch { return null; }
  let lang = u.searchParams.get("lang") || "en";
  // Solo nos interesan ?lang=es o sin parámetros
  const otros = [...u.searchParams.keys()].filter((k) => k !== "lang");
  if (otros.length) return null;
  if (!["en", "es"].includes(lang)) return null;
  let p = decodeURIComponent(u.pathname).replace(/\/+/g, "/");
  if (!p.endsWith("/") && !/\.[a-z0-9]{2,4}$/i.test(p)) p += "/";
  return { ruta: p, lang };
}

function esReto(html) {
  const cabeza = html.slice(0, 4000);
  return /One moment, please|suspendedpage|Account Suspended|wsidchk|Checking your browser/i.test(cabeza) || html.length < 3000;
}

async function main() {
  await fs.mkdir(OUT, { recursive: true });
  const filas = [...(await cdx(DOMINIO)), ...(await cdx("www." + DOMINIO))];
  console.log("Capturas en el CDX:", filas.length);

  // Agrupar HTML por ruta+idioma, de más reciente a más antigua
  const paginas = new Map();
  const uploads = new Map();
  for (const [ts, original, , mime, len] of filas) {
    if (/\/wp-content\/uploads\//.test(original)) {
      const u = new URL(original.replace(/^http:/, "https:"));
      const p = decodeURIComponent(u.pathname);
      if (!/\.(jpe?g|png|gif|webp|svg|pdf)$/i.test(p)) continue;
      if (u.search) continue;
      const prev = uploads.get(p);
      if (!prev || ts > prev.ts) uploads.set(p, { ts, original });
      continue;
    }
    if (mime !== "text/html") continue;
    if (EXCLUIR.test(original)) continue;
    const k = clave(original);
    if (!k) continue;
    const id = k.ruta + "|" + k.lang;
    if (!paginas.has(id)) paginas.set(id, { ...k, capturas: [] });
    paginas.get(id).capturas.push({ ts, original, len: +len || 0 });
  }
  console.log("Páginas distintas:", paginas.size, " Uploads:", uploads.size);

  const manifest = { generado: new Date().toISOString(), paginas: {}, uploads: {} };
  try { Object.assign(manifest, JSON.parse(await fs.readFile(path.join(OUT, "manifest.json"), "utf8"))); } catch {}

  let n = 0;
  for (const pag of paginas.values()) {
    n++;
    const id = pag.ruta + "|" + pag.lang;
    const destino = path.join(OUT, "html", pag.ruta, pag.lang + ".html");
    if (manifest.paginas[id]?.ok) { try { await fs.access(destino); continue; } catch {} }
    pag.capturas.sort((a, b) => b.ts.localeCompare(a.ts));
    let ok = null, probadas = 0;
    for (const c of pag.capturas) {
      if (probadas >= 6) break;
      probadas++;
      const html = await pedir(`https://web.archive.org/web/${c.ts}id_/${c.original}`);
      await dormir(700);
      if (!html || esReto(html)) continue;
      ok = { ts: c.ts, original: c.original };
      await fs.mkdir(path.dirname(destino), { recursive: true });
      await fs.writeFile(destino, html);
      break;
    }
    manifest.paginas[id] = ok ? { ...ok, ok: true } : { ok: false, probadas };
    console.log(`[${n}/${paginas.size}]`, ok ? "✓" : "✗", pag.lang, pag.ruta, ok ? ok.ts : "");
    if (n % 10 === 0) await fs.writeFile(path.join(OUT, "manifest.json"), JSON.stringify(manifest, null, 1));
  }
  await fs.writeFile(path.join(OUT, "manifest.json"), JSON.stringify(manifest, null, 1));

  if (!SIN_UPLOADS) {
    n = 0;
    for (const [p, c] of uploads) {
      n++;
      const destino = path.join(OUT, "uploads", p.replace(/^\/wp-content\/uploads\//, ""));
      try { await fs.access(destino); continue; } catch {}
      const buf = await pedir(`https://web.archive.org/web/${c.ts}id_/${c.original}`, "buffer");
      await dormir(400);
      if (!buf || buf.length < 200 || /^\s*</.test(buf.subarray(0, 20).toString()) && !p.endsWith(".svg")) {
        manifest.uploads[p] = { ok: false };
        continue;
      }
      await fs.mkdir(path.dirname(destino), { recursive: true });
      await fs.writeFile(destino, buf);
      manifest.uploads[p] = { ts: c.ts, ok: true };
      if (n % 25 === 0) console.log(`uploads ${n}/${uploads.size}`);
    }
    await fs.writeFile(path.join(OUT, "manifest.json"), JSON.stringify(manifest, null, 1));
  }
  const okP = Object.values(manifest.paginas).filter((x) => x.ok).length;
  const okU = Object.values(manifest.uploads).filter((x) => x.ok).length;
  console.log(`Hecho: ${okP} páginas, ${okU} uploads`);
}

main().catch((e) => { console.error(e); process.exit(1); });
