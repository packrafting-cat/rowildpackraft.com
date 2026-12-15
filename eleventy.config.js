export default function (eleventyConfig) {
  eleventyConfig.addPassthroughCopy({ "src/assets": "assets" });
  eleventyConfig.addPassthroughCopy({ "src/img": "img" });
  eleventyConfig.addPassthroughCopy({ "src/_headers": "_headers" });
  // Fuentes alojadas en la propia web (vienen de npm, no de Google Fonts)
  for (const f of ["barlow-condensed-latin-600", "barlow-condensed-latin-800"])
    eleventyConfig.addPassthroughCopy({ [`node_modules/@fontsource/barlow-condensed/files/${f}-normal.woff2`]: `assets/fonts/${f}-normal.woff2` });
  for (const f of ["inter-latin-400", "inter-latin-600"])
    eleventyConfig.addPassthroughCopy({ [`node_modules/@fontsource/inter/files/${f}-normal.woff2`]: `assets/fonts/${f}-normal.woff2` });

  const meses = { en: "en-GB", es: "es-ES" };
  eleventyConfig.addFilter("fecha", (s, lang = "en") =>
    s ? new Date(s + "T12:00:00").toLocaleDateString(meses[lang] || "en-GB", { day: "numeric", month: "long", year: "numeric" }) : "");
  eleventyConfig.addFilter("posts", (arr, lang) =>
    arr.filter((p) => p.tipo === "post" && p.lang === lang).sort((a, b) => (b.fecha || "").localeCompare(a.fecha || "")));
  eleventyConfig.addFilter("paginasDe", (arr, lang) => arr.filter((p) => p.tipo === "page" && p.lang === lang));
  eleventyConfig.addFilter("porUrl", (arr, url) => arr.find((p) => p.url === url));
  eleventyConfig.addFilter("seccion", (arr, lang, pre) =>
    arr.filter((p) => p.lang === lang && p.ruta_antigua.startsWith(pre) && p.ruta_antigua !== pre));
  eleventyConfig.addFilter("limit", (arr, n) => (arr || []).slice(0, n));
  eleventyConfig.addFilter("json", (v) => JSON.stringify(v));

  return {
    dir: { input: "src", output: "_site", includes: "_includes", data: "_data" },
    htmlTemplateEngine: "njk",
    markdownTemplateEngine: "njk",
  };
}
