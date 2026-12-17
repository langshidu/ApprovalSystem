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
