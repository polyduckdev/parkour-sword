"""Import settings for the textures and sounds of the skyscraper level, written before Godot sees the files for the first time.
python3 tools/tower_imports.py, then godot --headless --import"""
import glob, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); n = 0
for p in sorted(glob.glob(ROOT + "/assets/textures/world/tw_*.png") + glob.glob(ROOT + "/assets/textures/graffiti/*.png") + glob.glob(ROOT + "/assets/textures/decals/*.png")):
    q = p + ".import"; normal = "normal" in os.path.basename(p); hq = not normal and "_orm" not in p and "decals" not in p and "graffiti" not in p
    if os.path.exists(q) and "compress/mode=2" in open(q).read(): continue
    open(q, "w").write(f'''[remap]

importer="texture"
type="CompressedTexture2D"

[deps]

source_file="res://{os.path.relpath(p, ROOT)}"

[params]

compress/mode=2
compress/high_quality={"true" if hq else "false"}
compress/lossy_quality=0.7
compress/hdr_compression=1
compress/normal_map={1 if normal else 2}
compress/channel_pack=0
mipmaps/generate=true
mipmaps/limit=-1
roughness/mode=0
process/fix_alpha_border=true
process/premult_alpha=false
process/normal_map_invert_y=false
process/size_limit=0
detect_3d/compress_to=0
'''); n += 1
print(n, "import files written")
