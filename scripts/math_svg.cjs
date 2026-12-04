/* Compile a JSON array of Markdown math expressions into standalone SVGs. */
"use strict";

const fs = require("node:fs");
const { mathjax } = require("mathjax-full/js/mathjax.js");
const { TeX } = require("mathjax-full/js/input/tex.js");
const { SVG } = require("mathjax-full/js/output/svg.js");
const { liteAdaptor } = require("mathjax-full/js/adaptors/liteAdaptor.js");
const { RegisterHTMLHandler } = require("mathjax-full/js/handlers/html.js");
require("mathjax-full/js/input/tex/ams/AmsConfiguration.js");

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const tex = new TeX({
  packages: ["base", "ams"],
  maxBuffer: 12000,
  formatError: (_jax, error) => { throw error; },
});
const document = mathjax.document("", { InputJax: tex, OutputJax: new SVG({ fontCache: "none" }) });

try {
  const formulas = JSON.parse(fs.readFileSync(0, "utf8"));
  const rendered = formulas.map(({ source, display }) => {
    const container = document.convert(source, { display });
    const svg = adaptor.firstChild(container);
    return { svg: adaptor.outerHTML(svg), height: adaptor.getAttribute(svg, "height"),
      alignment: adaptor.getAttribute(svg, "style") };
  });
  process.stdout.write(JSON.stringify(rendered));
} catch (error) {
  process.stderr.write(`MathJax could not render the equation: ${error.message}\n`);
  process.exitCode = 1;
}
