"""Import settings for every texture in assets/: mipmaps on (without them fine detail turns into flickering dots at a
distance), GPU compression, and the right format for normal maps. Roughness textures get the variance of their normal map
added in the small mip levels, so that bumps too small to see make a surface duller instead of sparkling. Textures that were
never imported get their settings in advance, including the place where Godot will put the result: without that line a fresh
checkout next to an already filled .godot folder (test machines) says "Failed loading resource". Run after new textures were
added, then (re-)import."""
import glob, hashlib, os, re
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
VRAM, RAW, LOSSLESS = "2", "3", "0"
# Longest side that ends up in the game; the pictures themselves stay as they are. One pixel of a 1440p screen covers about 1 mm at
# 1 m distance, so more than 10 texels per cm are only worth it on things that come closer than that. (folder, pattern, side)
# The first match counts.
LIMITS = [
    ("shared", r"^(hair|hands|knife)", 1024), ("shared", r"^sword_.*(color|normal)", 2048), ("shared", r"^char_.*(color|normal)", 2048),
    ("shared", r"(falchion|gladius|katana|longsword|rapier|sword|phone|scabbard)", 1024),      # 50 to 110 texels per cm in the originals
    ("shared", r"_orm", 1024), ("shared", r"", 2048),                                           # clothes 13, skin 27 texels per cm, plus the fine layer
    ("world", r"_(height|orm)", 1024), ("world", r"(render|cassette|curtain|bitumen|roof|plaster)_normal", 1024),
    ("roof", r"facade_normal", 2048), ("roof", r"_orm", 1024), ("roof", r"(galv|paint|rusty|hang|concrete|detail|plants|solar)_normal", 1024),
]
# Colours without smooth gradients: BC1 looks the same there and needs half the space of BC7
GRAINY = re.compile(r"^(tw_(gravel|paver|deck|bitumen)|wood|stone|roof|concrete|endgrain|bark|burlap|Trousers|Shoes|Outfit_(Wool|Tabard)|char_(Cloth|Leather))_", re.I)


def limit(folder, name):
    for f, pat, side in LIMITS:
        if f == folder and re.search(pat, name): return side
    return 0


def normal_of(p):
    """the normal map that belongs to an ORM texture: wool_orm_2.jpg -> wool_normal_2.png"""
    d, f = os.path.split(p); stem = os.path.splitext(f)[0]
    for a, b in (("orm", "normal"), ("ORM", "Normal")):
        for s in (stem, re.sub(r"_\d+$", "", stem)):
            i = s.rfind(a)
            if i < 0: continue
            for e in (".png", ".jpg"):
                q = os.path.join(d, s[:i] + b + s[i + len(a):] + e)
                if os.path.exists(q): return "res://assets/" + os.path.relpath(q, ROOT).replace(os.sep, "/")
    return ""


def wanted(p):
    low = os.path.basename(p).lower(); folder = os.path.basename(os.path.dirname(p)); w = {"compress/mode": VRAM, "compress/high_quality": "false", "compress/normal_map": "2", "mipmaps/generate": "true", "detect_3d/compress_to": "0", "roughness/mode": "1", "process/size_limit": str(limit(folder, low))}
    if low.endswith(".hdr"): w.update({"mipmaps/generate": "false"}); return w                 # skies: BC6H, an eighth of the space
    if folder == "detail": w.update({"compress/high_quality": "true", "process/fix_alpha_border": "false"})      # alpha is data here
    elif low.startswith("macro"): w["compress/mode"] = LOSSLESS
    elif low.endswith(".exr") or "height" in low: w["compress/mode"] = RAW                                                           # 16 bit heights
    elif "normal" in low: w["compress/normal_map"] = "1"
    elif any(k in low for k in ("color", "basecolor", "albedo", "diffuse")): w["compress/high_quality"] = "false" if folder in ("roof", "graffiti", "decals") or GRAINY.match(low) else "true"   # BC7 takes minutes per picture here; props do with BC1
    elif "orm" in low:
        n = normal_of(p)
        if n: w.update({"roughness/mode": "3", "roughness/src_normal": f'"{n}"'})
    return w


def value(s, k):
    m = re.search(rf"^{re.escape(k)}=(.*)$", s, re.M); return m.group(1) if m else ""


def with_result(p, s):
    """the same file with the [remap] and [deps] parts that belong to its settings; the uid stays"""
    res = "res://assets/" + os.path.relpath(p, ROOT).replace(os.sep, "/"); vram = value(s, "compress/mode") == VRAM
    kind = ("bptc" if value(s, "compress/high_quality") == "true" or p.lower().endswith((".exr", ".hdr")) else "s3tc") if vram else ""
    out = f"res://.godot/imported/{os.path.basename(p)}-{hashlib.md5(res.encode()).hexdigest()}.{kind + '.' if kind else ''}ctex"; key = "path." + kind if kind else "path"
    if value(s, key) == f'"{out}"' and len(re.findall(r"^path[.\w]*=", s, re.M)) == 1: return s
    uid = value(s, "uid"); formats = '"imported_formats": ["s3tc_bptc"],\n' if vram else ""
    return f"""[remap]

importer="texture"
type="CompressedTexture2D"
{"uid=" + uid + chr(10) if uid else ""}{key}="{out}"
metadata={{
{formats}"vram_texture": {"true" if vram else "false"}
}}

[deps]

source_file="{res}"
dest_files=["{out}"]

""" + s[s.index("[params]"):]


n = 0
for p in sorted(glob.glob(os.path.join(ROOT, "**", "*"), recursive=True)):
    if os.path.splitext(p)[1].lower() not in (".png", ".jpg", ".exr", ".hdr"): continue
    i = p + ".import"
    if not os.path.exists(i): open(i, "w").write(with_result(p, "[params]\n\n" + "".join(f"{k}={v}\n" for k, v in wanted(p).items()))); n += 1; continue
    s = t = open(i).read()
    if "valid=false" in s: s = t = t.replace("valid=false\n", ""); open(i, "w").write(t)      # an import that was interrupted
    if 'importer="texture"' not in s: continue
    for k, v in wanted(p).items():
        if value(t, k) != "": t = re.sub(rf"^{re.escape(k)}=.*$", lambda m: f"{k}={v}", t, flags=re.M)
        elif v != "0": t = t.rstrip("\n") + f"\n{k}={v}\n"
    t = with_result(p, t)
    if t != s: open(i, "w").write(t); n += 1
print(f"{n} import files changed")
