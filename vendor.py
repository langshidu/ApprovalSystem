from pathlib import Path
import shutil

dest = Path("web/vendor")
dest.mkdir(parents=True, exist_ok=True)
for package, asset, name in [
    ("vue", "dist/vue.global.prod.js", "vue.js"),
    ("element-plus", "dist/index.full.min.js", "element.js"),
    ("element-plus", "dist/index.css", "element.css"),
    ("@element-plus/icons-vue", "dist/index.iife.min.js", "icons.js"),
]:
    src = Path("node_modules") / package
    shutil.copyfile(src / asset, dest / name)
    for license_file in src.glob("LICENSE*"):
        shutil.copyfile(license_file, dest / (name + "-LICENSE.txt"))

ocr = dest / "ocr"
ocr.mkdir(exist_ok=True)
for package, assets in {
    "tesseract.js": [
        "dist/tesseract.esm.min.js",
        "dist/worker.min.js",
        "dist/worker.min.js.LICENSE.txt",
    ],
    "tesseract.js-core": [
        "tesseract-core-lstm.wasm.js",
        "tesseract-core-simd-lstm.wasm.js",
    ],
    "pdfjs-dist": ["legacy/build/pdf.min.mjs", "legacy/build/pdf.worker.min.mjs"],
    "@tesseract.js-data/chi_sim": ["4.0.0_best_int/chi_sim.traineddata.gz"],
    "@tesseract.js-data/eng": ["4.0.0_best_int/eng.traineddata.gz"],
}.items():
    src = Path("node_modules") / package
    for asset in assets:
        shutil.copyfile(src / asset, ocr / Path(asset).name)
    for license_file in src.glob("LICENSE*"):
        shutil.copyfile(license_file, ocr / (src.name + "-LICENSE.txt"))
