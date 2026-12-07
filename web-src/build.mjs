import * as esbuild from "esbuild";

await esbuild.build({
  entryPoints: ["src/editor.js"],
  bundle: true,
  format: "iife",
  globalName: "BookbuildEditor",
  outfile: "../bookbuild/web/static/editor.js",
  minify: true,
  sourcemap: false,
  target: ["safari15", "chrome100", "firefox100"],
  legalComments: "none",
});

console.log("built ../bookbuild/web/static/editor.js");
