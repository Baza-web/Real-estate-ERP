three.bundle.min.js: three.js r187 (MIT) + OrbitControls and post-processing passes, minified with esbuild.
Rebuild: npm i three esbuild && npx esbuild three.entry.js --bundle --minify --format=esm --outfile=three.bundle.min.js
