"""Package src/ into dist/QuranInsert.oxt (an .oxt is a zip archive)."""
import pathlib
import zipfile

root = pathlib.Path(__file__).resolve().parent.parent
src, out = root / "src", root / "dist" / "QuranInsert.oxt"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(src.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            z.write(f, f.relative_to(src).as_posix())
print(out)
