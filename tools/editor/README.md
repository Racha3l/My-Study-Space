# Note editor build

This folder makes `static/vendor/tiptap/tiptap.js`, the editor used on note pages.

The app does **not** need this folder to run. The finished file is already in `static/vendor/`.
Only use it to change which editor features are included (listed in `entry.js`):

```
cd tools/editor
npm install
npm run build
```

This needs Node.js. Libraries used: TipTap (MIT licence) and esbuild (MIT licence).
