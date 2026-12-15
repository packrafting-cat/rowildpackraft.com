#!/usr/bin/env python3
"""Convierte las capturas del Wayback Machine (carpeta wayback/) en el contenido de la web estática.

Entrada:  wayback/paginas-*.json  ({"/ruta/|en": {"ts", "orig", "html"}, ...})
          wayback/uploads/...     (imágenes de wp-content/uploads)
Salida:   src/_data/paginas.json  (todas las páginas y entradas, limpias)
          src/_data/menu.json     (menú principal EN/ES)
          src/img/...             (solo las imágenes que se usan)
          src/_redirects          (URLs antiguas → nuevas)

Uso: python3 scripts/procesar-wayback.py
Requiere: pip install beautifulsoup4 lxml
"""
import glob
import json
import os
import re
import shutil
from datetime import date
from urllib.parse import urlparse, parse_qs, unquote

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WB = os.path.join(RAIZ, "wayback")
SRC = os.path.join(RAIZ, "src")
IMG = os.path.join(SRC, "img")
DOMINIO = re.compile(r"^https?://(www\.)?rowildpackraft\.com", re.I)

# Partes dinámicas que no pasan a la web estática (tienda, cuentas, archivos de WordPress)
FUERA = re.compile(
    r"^/(shop|packraft-shop|tienda|producto|product|categoria-producto|product-category|cart|carrito|checkout|"
    r"finalizar-compra|my-account|mi-cuenta|wishlist|author|category|tag|portfolio_tags|project_category|"
    r"layout_manager|znpb_template_mngr|client-galleries|documentation|booking|schedule|cgi-sys|wp-|feed|page/)"
    r"|^/20\d\d/(\d\d/)?$|^/blog/page/|/page/\d+/$|^/blog/$|^/$"
)
# Páginas que no se publican (formularios, galerías del tema) y duplicadas → a dónde redirigen
NO_PUBLICAR = {("/portfolio/", "en"), ("/portfolio/porfolio-cursos/", "en"), ("/portfolio/rentalweekend/", "en"),
               ("/portfolio/", "es"), ("/gallery/curso-packrafter-nivel-1/", "en"), ("/reservas/", "es"),
               ("/rentals/", "en")}
DUPLICADAS = {
    ("/2020/03/16/bienvenidos-a-ackrafting-spain/", "en"): ("/2020/03/20/bienvenidos-a-packrafting-spain/", "en"),
    ("/2021/05/22/packrafting-with-kids-what-you-need-to-know/", "en"): ("/2021/05/22/packrafting-with-kids/", "en"),
    ("/rutas-guiadas/bolarque/", "en"): ("/rutas-guiadas/bolarque/", "es"),
    ("/rutas-guiadas/cova-tallada/", "en"): ("/rutas-guiadas/cova-tallada/", "es"),
    ("/rutas-guiadas/ruta-de-los-acantilados/", "en"): ("/rutas-guiadas/ruta-de-los-acantilados/", "es"),
    ("/guided-tours/serra-gelada/", "es"): ("/rutas-guiadas/ruta-serra-gelada/", "es"),
}
# Se generan con plantilla propia (sin formulario): contacto
PROPIAS = {("/contact-us/", "en"): "/contact-us/", ("/contacto/", "es"): "/es/contacto/"}
TAGS_OK = {"p", "h2", "h3", "h4", "h5", "ul", "ol", "li", "a", "strong", "b", "em", "i", "br", "img",
           "blockquote", "figure", "figcaption", "table", "thead", "tbody", "tr", "th", "td", "iframe", "hr"}
QUITAR = ("script, style, noscript, form, button, input, select, textarea, svg, .related-articles, "
          ".kl-comments-wrapper, .comment-form-wrapper, .zn_sidebar, aside, .blog-sg-footer, .hg-postlove-container, "
          ".kl-blog-post-header, .social-share, .sharedaddy, .zn-separator, .joinchat, .wpml-ls, .breadcrumbs, "
          ".kl-blog-related, .kl-blog-post-img, .page-subheader, #page_header, .znpb-footer-smart-area, header, footer, "
          ".woocommerce, .products, .add_to_cart_button, .price, .kl-cta-ribbon, .fh-button-true-flat-red")


def cargar():
    datos = {}
    for f in sorted(glob.glob(os.path.join(WB, "paginas*.json"))):
        with open(f, encoding="utf-8") as fh:
            for k, v in json.load(fh).items():
                if k not in datos or v["ts"] > datos[k]["ts"]:
                    datos[k] = v
    return datos


# ---------- Imágenes ----------
UPLOADS = {}
for raiz, _, ficheros in os.walk(os.path.join(WB, "uploads")):
    for f in ficheros:
        rel = os.path.relpath(os.path.join(raiz, f), os.path.join(WB, "uploads")).replace(os.sep, "/")
        UPLOADS[rel.lower()] = rel
USADAS = set()
# Variantes disponibles de cada imagen (WordPress guarda foto-1024x576.jpg, foto-300x169.jpg…)
VARIANTES = {}
for low, real in UPLOADS.items():
    base = re.sub(r"-\d+x\d+(?:_c)?(\.\w+)$", r"\1", re.sub(r"-scaled(\.\w+)$", r"\1", low))
    m = re.search(r"-(\d+)x\d+(?:_c)?\.\w+$", low)
    VARIANTES.setdefault(base, []).append((int(m.group(1)) if m else 100000, real))


_DIM = {}


def es_icono(real):
    """Iconos y miniaturas del maquetador (pines de mapa, iconos de fecha/precio…): no son fotos."""
    if re.search(r"icon|iconfinder|decoration_|cropped-|-\d{2,3}x\d{2,3}(_c)?\.\w+$", real, re.I) and not re.search(r"-\d{3,4}x\d{3,4}", real):
        if re.search(r"icon|iconfinder|decoration_|cropped-", real, re.I):
            return True
    if real not in _DIM:
        try:
            from PIL import Image
            _DIM[real] = Image.open(os.path.join(WB, "uploads", real)).size
        except Exception:
            _DIM[real] = (0, 0)
    w, h = _DIM[real]
    if real.lower().endswith(".png") and max(w, h) < 500:
        return True  # pictogramas del maquetador
    return max(w, h) < 260


def imagen_local(url):
    """Devuelve la ruta pública /img/... de una imagen de wp-content/uploads si la tenemos."""
    if not url or url.startswith("data:"):
        return None
    m = re.search(r"/wp-content/uploads/(.+?)(?:\?.*)?$", url)
    if not m:
        return None
    rel = unquote(m.group(1))
    candidatos = [rel, re.sub(r"-\d+x\d+(?:_c)?(\.\w+)$", r"\1", rel), re.sub(r"-scaled(\.\w+)$", r"\1", rel),
                  re.sub(r"\.(jpe?g|png)\.webp$", r".\1", rel)]
    for c in candidatos:
        if c.lower() in UPLOADS:
            real = UPLOADS[c.lower()]
            if es_icono(real):
                return None
            USADAS.add(real)
            return "/img/" + real
    base = re.sub(r"-\d+x\d+(?:_c)?(\.\w+)$", r"\1", re.sub(r"-scaled(\.\w+)$", r"\1", rel.lower()))
    if VARIANTES.get(base):
        ancho, real = max(VARIANTES[base])
        if ancho >= 250 and not es_icono(real):
            USADAS.add(real)
            return "/img/" + real
    return None


def mejor_src(img):
    opciones = [img.get("data-full-url"), img.get("data-src"), img.get("data-lazy-src"), img.get("src")]
    for s in (img.get("data-srcset") or img.get("srcset") or "").split(","):
        s = s.strip().split(" ")[0]
        if s:
            opciones.append(s)
    for o in opciones:
        loc = imagen_local(o)
        if loc:
            return loc
    return None


# ---------- URLs ----------
def clave(url_antigua):
    """URL antigua absoluta o relativa → (ruta, idioma) o None si es externa."""
    if not url_antigua:
        return None
    u = url_antigua.strip()
    if u.startswith("/") and not u.startswith("//"):
        u = "https://rowildpackraft.com" + u
    if not DOMINIO.match(u):
        return None
    p = urlparse(u)
    lang = (parse_qs(p.query).get("lang") or ["en"])[0]
    ruta = unquote(p.path) or "/"
    if not ruta.endswith("/") and not re.search(r"\.\w{2,4}$", ruta):
        ruta += "/"
    return ruta, ("es" if lang == "es" else "en"), p.fragment


def nueva_url(ruta, lang):
    return ("/es" if lang == "es" else "") + ruta


# ---------- Limpieza ----------
def limpiar_html(nodo, mapa_urls):
    for c in nodo.find_all(string=lambda t: isinstance(t, Comment)):
        c.extract()
    for el in nodo.select(QUITAR):
        el.decompose()
    for img in nodo.find_all("img"):
        src = mejor_src(img)
        if not src:
            img.decompose()
            continue
        alt = img.get("alt", "")
        img.attrs = {"src": src, "alt": alt, "loading": "lazy"}
    # Imágenes de fondo de los bloques del maquetador → <img>
    for el in nodo.select("[data-bg], [style*='background-image']"):
        url = el.get("data-bg") or (re.search(r"url\(['\"]?([^'\")]+)", el.get("style", "")) or [None, None])[1]
        src = imagen_local(url)
        if src:
            nuevo = BeautifulSoup(f'<img src="{src}" alt="" loading="lazy">', "html.parser").img
            el.insert(0, nuevo)
    for ifr in nodo.find_all("iframe"):
        src = ifr.get("data-src") or ifr.get("src") or ""
        if not re.search(r"youtube|vimeo|google\.com/maps|wikiloc", src):
            ifr.decompose()
            continue
        yt = re.search(r"youtube(?:-nocookie)?\.com/embed/([\w-]{6,})", src)
        if yt:
            src = "https://www.youtube-nocookie.com/embed/" + yt.group(1)
        elif src.startswith("//"):
            src = "https:" + src
        ifr.attrs = {"src": src, "loading": "lazy", "allowfullscreen": "", "title": ifr.get("title") or "Vídeo"}
    for a in nodo.find_all("a"):
        href = a.get("href", "")
        k = clave(href)
        if k:
            ruta, lang, frag = k
            if "/wp-content/uploads/" in ruta:
                loc = imagen_local(ruta)
                if a.find("img"):
                    a.unwrap()
                    continue
                href = loc
            else:
                href = mapa_urls.get((ruta, lang)) or mapa_urls.get((ruta, "en")) or mapa_urls.get((ruta, "es"))
                if href and frag:
                    href += "#" + frag
            if not href:
                a.unwrap()
                continue
            a.attrs = {"href": href}
        elif href.startswith(("http", "mailto:", "tel:")):
            a.attrs = {"href": href, "target": "_blank", "rel": "noopener noreferrer"} if href.startswith("http") else {"href": href}
        else:
            a.unwrap()
    # Desenvolver todo lo que no es contenido
    for el in list(nodo.find_all(True)):
        if el.name in ("h1",):
            el.name = "h2"
        if el.name == "h6":
            el.name = "h5"
        if el.name not in TAGS_OK:
            el.unwrap()
        elif el.name not in ("a", "img", "iframe", "td", "th"):
            el.attrs = {}
    for a in nodo.find_all("a"):
        if not a.get_text(strip=True) and not a.find("img"):
            a.decompose()
    for t in nodo.find_all(string=re.compile(r"^\s*(BOOK (NOW|HERE)|RESERVA(R)? (AHORA|AQU[IÍ])|RESERVAR|No products in cart\.?)\s*$", re.I)):
        par = t.parent
        t.extract()
        if par is not None and par.name in ("h2", "h3", "h4", "h5", "a", "p", "strong") and not par.get_text(strip=True) and not par.find("img"):
            par.decompose()
    html = nodo.decode_contents() if nodo.name in ("body", "div", "section", "html") else str(nodo)
    html = re.sub(r"<(p|h\d|li|strong|em|b|i|figure|figcaption|blockquote)>\s*(&nbsp;| |<br/?>|\s)*\s*</\1>", "", html)
    html = re.sub(r"(<br/?>\s*){3,}", "<br><br>", html)
    html = re.sub(r"\n{2,}", "\n", html)
    # Texto suelto (fuera de <p>) que dejan los bloques del maquetador
    s = BeautifulSoup(html, "html.parser")
    raiz = s.find() if len(s.contents) == 1 else s
    return agrupar(s)


def agrupar(s):
    """Envuelve en <p> los fragmentos de texto/enlaces sueltos y agrupa imágenes seguidas en galerías."""
    salida, suelto, galeria = [], [], []

    def vaciar_suelto():
        txt = "".join(str(x) for x in suelto).strip()
        if txt and BeautifulSoup(txt, "html.parser").get_text(strip=True):
            salida.append(f"<p>{txt}</p>")
        suelto.clear()

    def vaciar_galeria():
        if len(galeria) >= 2:
            salida.append('<div class="galeria">' + "".join(galeria) + "</div>")
        elif galeria:
            salida.append(galeria[0])
        galeria.clear()

    def recorrer(nodos):
        for n in nodos:
            if isinstance(n, NavigableString):
                if str(n).strip():
                    vaciar_galeria()
                    suelto.append(n)
                continue
            if n.name in ("a", "strong", "em", "b", "i", "br"):
                if n.name == "a" and n.find("img") and not n.get_text(strip=True):
                    for im in n.find_all("img"):
                        vaciar_suelto()
                        galeria.append(str(im))
                    continue
                vaciar_galeria()
                suelto.append(n)
                continue
            if n.name == "img":
                vaciar_suelto()
                galeria.append(str(n))
                continue
            if n.name == "figure" and not n.get_text(strip=True):
                vaciar_suelto()
                for im in n.find_all("img"):
                    galeria.append(str(im))
                continue
            if n.name in ("ul", "ol") and n.find("img") and not n.get_text(strip=True):
                vaciar_suelto()
                for im in n.find_all("img"):
                    galeria.append(str(im))
                continue
            if n.name == "p" and n.find("img") and not n.get_text(strip=True):
                vaciar_suelto()
                for im in n.find_all("img"):
                    galeria.append(str(im))
                continue
            vaciar_suelto()
            vaciar_galeria()
            if n.name == "p" and n.find("img"):
                # párrafo con texto e imágenes: sacar imágenes fuera
                imgs = [im.extract() for im in n.find_all("img")]
                if n.get_text(strip=True):
                    salida.append(str(n))
                galeria.extend(str(i) for i in imgs)
                continue
            salida.append(str(n))

    recorrer(list(s.contents))
    vaciar_suelto()
    vaciar_galeria()
    html = "\n".join(salida)
    # Quitar títulos duplicados consecutivos y bloques vacíos
    html = re.sub(r"<(h\d)>([^<]*)</\1>\s*<\1>\2</\1>", r"<\1>\2</\1>", html)
    return html.strip()


def texto(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def titulo_limpio(t):
    t = re.sub(r"\s*[-–|]\s*ROWILD PACKRAFT.*$", "", t or "", flags=re.I).strip()
    t = re.sub(r"\s+-\s+(PACKRAFTING TRIPS|VIAJES DE PACKRAFTING|PACKRAFTING EXPERIENCE)$", "", t, flags=re.I)
    return t


def contenido_principal(s):
    """Nodo con el contenido: cuerpo de la entrada o zona del maquetador."""
    for sel in [".itemBody", ".kl-blog-post-body", ".entry-content", ".zn_pb_wrapper", "#content .row",
                "#content", ".page_wrapper"]:
        el = s.select_one(sel)
        if el and texto(el):
            return el
    return s.body


def extraer_menu(s, mapa_urls, lang="en"):
    ul = None
    marca = "RUTAS GUIADAS" if lang == "es" else "GUIDED TOURS"
    for cand in s.select("ul#menu-main-menu, ul.main-menu, #main-menu > ul, nav#main_menu ul, .main-nav > ul, ul[id^=menu-]"):
        if len(cand.find_all("li")) >= 5 and marca in cand.get_text(" ").upper():
            ul = cand
            break
    if not ul:
        return []

    def items(u):
        res = []
        for li in u.find_all("li", recursive=False):
            a = li.find("a")
            if not a:
                continue
            txt = texto(a)
            if not txt or txt.upper() in ("HOME", "INICIO") or li.get("class") and any("wpml" in c for c in li.get("class")):
                continue
            k = clave(a.get("href", ""))
            url = None
            if k:
                url = mapa_urls.get((k[0], k[1])) or mapa_urls.get((k[0], "en"))
                if k[0] == "/":
                    url = "/" if k[1] == "en" else "/es/"
                if k[0] in ("/blog/",):
                    url = "/blog/" if k[1] == "en" else "/es/blog/"
            sub = li.find("ul")
            hijos = items(sub) if sub else []
            if url or hijos:
                res.append({"texto": txt, "url": url, "hijos": hijos})
        return res

    return items(ul)


def main():
    datos = cargar()
    print("Capturas:", len(datos))
    sopas = {}
    for k, v in datos.items():
        ruta, lang_url = k.rsplit("|", 1)
        s = BeautifulSoup(v["html"], "lxml")
        hl = (s.html.get("lang") or "") if s.html else ""
        lang = "es" if hl.lower().startswith("es") else ("en" if hl else lang_url)
        sopas[(ruta, lang)] = (s, v)

    # 1) Decidir qué páginas se publican y con qué URL
    mapa_urls = {}
    for (ruta, lang), (s, v) in sopas.items():
        if FUERA.search(ruta):
            continue
        if not s.body or (ruta, lang) in NO_PUBLICAR or (ruta, lang) in DUPLICADAS:
            continue
        mapa_urls[(ruta, lang)] = nueva_url(ruta, lang)
    for (ruta, lang), url in PROPIAS.items():
        mapa_urls[(ruta, lang)] = url
    redirecciones = []
    for (ruta, lang), dest in DUPLICADAS.items():
        if dest in mapa_urls:
            mapa_urls[(ruta, lang)] = mapa_urls[dest]
            redirecciones.append((nueva_url(ruta, lang), mapa_urls[dest]))
    # El blog y la portada se generan aparte
    mapa_urls[("/blog/", "en")] = "/blog/"
    mapa_urls[("/blog/", "es")] = "/es/blog/"
    mapa_urls[("/", "en")] = "/"
    mapa_urls[("/", "es")] = "/es/"

    # Miniaturas: en listados (blog, rutas, relacionados) cada foto enlaza a su página
    miniaturas = {}
    for (_, _l), (s, v) in sopas.items():
        for img in s.find_all("img"):
            src = mejor_src(img)
            if not src or "comunitat-valenciana" in src:
                continue
            destino = None
            a = img.find_parent("a")
            if a and clave(a.get("href")):
                destino = clave(a.get("href"))
            else:
                cont = img.parent
                for _ in range(4):
                    if cont is None:
                        break
                    hrefs = {clave(x.get("href"))[:2] for x in cont.find_all("a") if clave(x.get("href"))}
                    if len(hrefs) == 1:
                        destino = next(iter(hrefs)) + ("",)
                        break
                    if len(hrefs) > 1:
                        break
                    cont = cont.parent
            if destino and "/wp-content/" not in destino[0]:
                miniaturas.setdefault((destino[0], destino[1]), src)

    paginas = []
    for (ruta, lang), (s, v) in sorted(sopas.items()):
        if (ruta, lang) not in mapa_urls or ruta in ("/", "/blog/") or (ruta, lang) in PROPIAS or (ruta, lang) in DUPLICADAS:
            continue
        clases = " ".join(s.body.get("class") or [])
        es_post = "single-post" in clases or re.match(r"^/20\d\d/\d\d/\d\d/", ruta) is not None
        og = lambda p: (s.find("meta", property=p) or {}).get("content")
        h1 = s.select_one("h1.entry-title, h1.page-title, .page-title, h1")
        titulo = titulo_limpio(texto(h1) if h1 and len(texto(h1)) < 140 else "") or titulo_limpio(og("og:title") or (s.title.string if s.title else ""))
        desc = (s.find("meta", attrs={"name": "description"}) or {}).get("content") or og("og:description") or ""
        nodo = contenido_principal(s)
        html = limpiar_html(BeautifulSoup(str(nodo), "lxml").body or nodo, mapa_urls)
        if len(BeautifulSoup(html, "html.parser").get_text(strip=True)) < 40:
            print("  vacía:", lang, ruta)
            continue
        dest = s.select_one(".kl-blog-post-img")
        dest_img = dest.find("img") if dest else None
        portada = imagen_local(og("og:image")) or miniaturas.get((ruta, lang)) or miniaturas.get((ruta, "en" if lang == "es" else "es")) or (imagen_local(dest.get("href")) if dest else None) or (mejor_src(dest_img) if dest_img else None) or (re.search(r'src="(/img/[^"]+)"', html) or [None, None])[1]
        if portada and "comunitat-valenciana" in portada:
            portada = None
        fecha = None
        m = re.match(r"^/(20\d\d)/(\d\d)/(\d\d)/", ruta)
        if m:
            fecha = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        pub = og("article:published_time")
        if pub:
            fecha = pub[:10]
        alt = None
        for l in s.find_all("link", hreflang=True):
            k = clave(l.get("href"))
            if k and k[1] != lang and (k[0], k[1]) in mapa_urls:
                alt = mapa_urls[(k[0], k[1])]
        categorias = [texto(a) for a in s.select(".kl-blog-post-category ~ a, a[rel~=tag]")][:4]
        autor = texto(s.select_one(".kl-blog-post-author-link a, a[rel=author]"))
        resumen = re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" ", strip=True))[:220]
        paginas.append({
            "url": mapa_urls[(ruta, lang)], "ruta_antigua": ruta, "lang": lang, "tipo": "post" if es_post else "page",
            "titulo": titulo, "descripcion": desc.strip()[:300], "imagen": portada, "fecha": fecha,
            "autor": autor, "categorias": [c.title() if c.isupper() else c for c in categorias],
            "resumen": resumen.rsplit(" ", 1)[0] + "…" if len(resumen) >= 220 else resumen,
            "alternate": alt, "html": html, "captura": v["ts"],
        })
        if lang == "es" and (ruta, "en") not in mapa_urls:
            redirecciones.append((ruta, mapa_urls[(ruta, lang)]))

    # Alternates recíprocos
    por_url = {p["url"]: p for p in paginas}
    for p in paginas:
        if p["alternate"] and p["alternate"] in por_url and not por_url[p["alternate"]].get("alternate"):
            por_url[p["alternate"]]["alternate"] = p["url"]
    for p in paginas:
        if p["alternate"] and p["alternate"] not in por_url:
            p["alternate"] = None

    # 2) Menú (de la captura más completa de cada idioma)
    menu = {}
    for lang in ("en", "es"):
        mejor = []
        for (ruta, l), (s, v) in sopas.items():
            m = extraer_menu(s, mapa_urls, lang)
            if sum(1 + len(x["hijos"]) for x in m) > sum(1 + len(x["hijos"]) for x in mejor):
                mejor = m
        for item in mejor:
            if item["url"] and item["hijos"]:
                ya = {h["url"] for h in item["hijos"]}
                for (r2, l2), u2 in sorted(mapa_urls.items()):
                    if l2 == lang and u2.startswith(item["url"]) and u2 != item["url"] and u2 not in ya and (r2, l2) not in DUPLICADAS and (r2, l2) in sopas:
                        s2 = sopas[(r2, l2)][0]
                        t2 = titulo_limpio(texto(s2.select_one("h1")) or "") or r2.strip("/").split("/")[-1]
                        item["hijos"].append({"texto": t2.upper(), "url": u2, "hijos": []})
                        ya.add(u2)
        menu[lang] = mejor

    # 3) Copiar imágenes usadas
    if os.path.isdir(IMG):
        shutil.rmtree(IMG)
    # Logo, icono e imágenes de portada que usan las plantillas
    for rel in ("2020/03/logo-rowild-web.png", "2020/02/cropped-ICONOWEB-192x192.png",
                "2021/01/rowild-packrafting-sea-adventure-scaled.jpg", "2021/01/regajo-rowild-packrafting-trip-scaled.jpg",
                "2020/03/packrafting-landscape.jpg"):
        if os.path.exists(os.path.join(WB, "uploads", rel)):
            USADAS.add(rel)
    from PIL import Image
    for rel in sorted(USADAS):
        dst = os.path.join(IMG, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        org = os.path.join(WB, "uploads", rel)
        try:
            im = Image.open(org)
            if im.width > 1800 and im.format == "JPEG":
                im.thumbnail((1800, 1800))
                im.save(dst, "JPEG", quality=82, optimize=True, progressive=True)
                continue
            if rel.endswith("logo-rowild-web.png"):
                im.thumbnail((600, 200))
                im.save(dst, "PNG", optimize=True)
                continue
        except Exception:
            pass
        shutil.copy2(org, dst)

    paginas.sort(key=lambda p: (p["tipo"], p["fecha"] or "", p["url"]), reverse=True)
    with open(os.path.join(SRC, "_data", "paginas.json"), "w", encoding="utf-8") as f:
        json.dump(paginas, f, ensure_ascii=False, indent=1)
    with open(os.path.join(SRC, "_data", "menu.json"), "w", encoding="utf-8") as f:
        json.dump(menu, f, ensure_ascii=False, indent=1)
    with open(os.path.join(SRC, "_data", "redirecciones.json"), "w", encoding="utf-8") as f:
        json.dump([{"de": a, "a": b} for a, b in sorted(set(redirecciones))], f, ensure_ascii=False, indent=1)
    n_post = sum(p["tipo"] == "post" for p in paginas)
    print(f"Publicadas: {len(paginas)} ({n_post} entradas del blog), imágenes: {len(USADAS)}")


if __name__ == "__main__":
    main()
