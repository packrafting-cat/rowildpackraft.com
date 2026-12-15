# Rowild Packraft — web estática

Reconstrucción de la antigua **rowildpackraft.com** (WordPress + Kallyas + WooCommerce + WPML) como web
100 % estática, recuperada del Wayback Machine y publicada en **Cloudflare Pages**
(https://rowildpackraft-com.pages.dev).

- Generador: [Eleventy](https://www.11ty.dev/). Sin servidor, sin base de datos.
- Mantiene las URLs antiguas en inglés (`/guided-tours/…`, `/courses/…`, `/2020/05/15/…`).
  El castellano, que antes iba con `?lang=es`, está ahora bajo `/es/…`
  (un pequeño script en la cabecera redirige los enlaces viejos con `?lang=es`).
- Fuera: tienda, carrito, cuentas de usuario, reservas y formularios. El contacto es por email/teléfono.
- `src/_redirects` (generado desde `src/redirects.njk`) redirige las URLs que desaparecen.

## Estructura

```
wayback/                 ← material original recuperado (no se publica)
  paginas-*.json         ← HTML de cada página/entrada (EN y ES) del Wayback Machine
  uploads/               ← imágenes de wp-content/uploads que se pudieron recuperar
scripts/procesar-wayback.py ← convierte wayback/ en src/_data/*.json y src/img/
src/
  _data/paginas.json     ← todas las páginas y entradas, ya limpias (se pueden editar a mano)
  _data/menu.json        ← menú EN/ES
  _data/portada.json     ← textos e imagen de la portada
  _data/site.json        ← nombre, email, teléfonos, redes, textos de la interfaz
  pagina.njk, blog.njk, index.njk, contacto.njk …
```

## Trabajar en local

```bash
npm install
npm run dev            # http://localhost:8080
```

Si cambias el conversor: `pip install beautifulsoup4 lxml pillow` y `python3 scripts/procesar-wayback.py`
(sobrescribe `src/_data/paginas.json`, `menu.json`, `redirecciones.json` y `src/img/`).

## Publicar

Cloudflare Pages está conectado a este repositorio: cada `git push` a `main` publica la web.
Configuración: build `npm run build`, salida `_site`, Node 20 (`.nvmrc`).

## Limitaciones del archivo

- Muchas fotos de las entrevistas y de las rutas no llegaron a archivarse: esas páginas usan una imagen genérica.
- Fechas y precios de rutas y cursos son los de la web antigua (se muestra un aviso).
