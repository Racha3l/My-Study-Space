PDF.js 6.5.438 (pdfjs-dist on npm), by Mozilla. Licence: Apache 2.0 (see LICENSE).
Used by the Training ground (static/js/training_work.js) to draw only the
pages of one question at a time. Copied here once, so it works offline:
  pdf.min.mjs          the library
  pdf.worker.min.mjs   the part that reads PDFs in the background
  standard_fonts/      fonts for PDFs that don't include their own
  cmaps/               character maps some fonts need
  wasm/                decoders for some scanned-image formats
  iccs/                colour profiles
To update: download a newer pdfjs-dist from npm and copy the same files.
