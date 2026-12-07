#!/usr/bin/env python3
"""sf_agent.py — помічник агента генерації для stickman-films.

Нічого не генерує і не витрачає кредитів. Лише:
  themes                      — список тем (фільми у films/ і нові пакети в корені та _inbox/)
  queue  <film> [chNN] [--only frames|clips]
                              — черга сцен без кадру або кліпу, з промтами й референсами -> 09_prompts/queue.json
  next   <film> [frame|clip|location] [--model nanobanana|kling3|wan3]
                              — ОДНА наступна сцена строго по порядку, з референсами, знайденими на диску
                                прямо зараз (щойно збережений кадр уже враховано); «stop», якщо бракує бази
  review <film>               — неперевірені й браковані кадри + аркуші мініатюр у 02_frames/_review/
  review <film> <scene> ok|bad ["причина"]
                              — вердикт останньому кадру сцени (02_frames/review.csv). Без ok кліп не видається,
                                забракований кадр next frame видає на переробку
  place  <src> <film> <scene> <frame|alt|clip> [--model M] [--status S] [--note N]
                              — копіює файл у правильну папку з правильною назвою, без перезапису (_v2, _v3…),
                                і дописує рядок у generation_log.csv
  import <downloads_dir> <film> <scene> <frame|alt|clip> [--since UNIX_TS] [--model M]
                              — бере найновіший .png/.jpg/.webp (frame/alt) або .mp4 (clip) із «Завантажень»
                                і робить те саме, що place

Запуск з кореня stickman-films:  python tools/sf_agent.py themes
<film> — номер (002) або повна назва папки (002-ahill-proty-hektora).
"""
import csv, datetime, glob, json, os, re, shutil, sys

# Windows: вивід у UTF-8, інакше кирилиця в Claude Code/консолі стає крякозябрами
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILMS = os.path.join(ROOT, "films")
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
VID_EXT = (".mp4", ".mov", ".webm")


def film_dir(film):
    if os.path.isdir(os.path.join(FILMS, film)):
        return os.path.join(FILMS, film)
    hits = [d for d in os.listdir(FILMS) if d.startswith(film)]
    if len(hits) != 1:
        sys.exit(f"Фільм '{film}' не знайдено або неоднозначно: {hits}")
    return os.path.join(FILMS, hits[0])


def prompts_file(fd):
    files = sorted(glob.glob(os.path.join(fd, "09_prompts", "PROMPTS_*_ALL.md")))
    return files[0] if files else None


def hero_sheet(ref):
    """_library/heroes/achilles_v2.png -> _library/heroes/achilles_sheet.png (герой у кадрі = його аркуш)."""
    d, f = os.path.split(ref.strip())
    stem = os.path.splitext(f)[0]
    if stem.endswith("_sheet"):
        return ref.strip()
    stem = re.sub(r"(_v\d+|_detailed)+$", "", stem)
    return f"{d}/{stem}_sheet.png"


def plate_dir(name):
    """<назва>_group — аркуш групи воїнів (герої), решта — порожні локації."""
    return "_library/heroes" if name.endswith("_group") else "_library/locations"


def parse_locations(prompts_path):
    """LOCATIONS_NNN.md поряд із промтами: локації з їхніми сценами; file = остання версія або None."""
    num = os.path.basename(prompts_path).split("_")[1]
    path = os.path.join(os.path.dirname(prompts_path), f"LOCATIONS_{num}.md")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        parts = re.split(r"^### (\w+)$", f.read(), flags=re.M)[1:]
    out = []
    for name, body in zip(parts[::2], parts[1::2]):
        found = []
        for p in glob.glob(os.path.join(ROOT, plate_dir(name), name + "*")):
            m = re.fullmatch(re.escape(name) + r"(?:_v(\d+))?\.(?:png|jpe?g|webp)", os.path.basename(p), re.I)
            if m:
                found.append((int(m.group(1) or 1), f"{plate_dir(name)}/{os.path.basename(p)}"))
        out.append({
            "location": name,
            "scenes": re.findall(r"s\d\d-\d\d[ab]?", re.search(r"\*\*Сцени:\*\*(.*)", body).group(1)),
            "base": re.search(r"\*\*Основа:\*\*\s*`([^`]+)`", body).group(1),
            "prompt": re.search(r"```text\n(.*?)```", body, re.S).group(1).strip(),
            "file": max(found)[1] if found else None,
        })
    return out


def parse_scenes(path):
    locations = parse_locations(path)
    text = open(path, encoding="utf-8").read()
    parts = re.split(r"^### (s\d\d-\d\d[ab]?) · (.*)$", text, flags=re.M)
    scenes = []
    for i in range(1, len(parts) - 2, 3):
        sid, head, body = parts[i], parts[i + 1], parts[i + 2]
        body = re.split(r"^## ", body, flags=re.M)[0]
        dur = re.search(r"кліп (\d+) с", head)
        base = re.search(r"\*\*Базовий кадр:\*\*\s*(.*)", body)
        base_ids = [b for b in re.findall(r"`[^`]*?(s\d\d-\d\d[ab]?)\.png`", base.group(1))
                    if b != sid] if base else []
        refs_block = re.search(r"\*\*Герої та референси:\*\*(.*?)(\n\*\*|\Z)", body, re.S)
        refs = re.findall(r"`([^`(]+?\.png)", refs_block.group(1)) if refs_block else []
        blocks = re.findall(r"```text\n(.*?)```", body, re.S)
        scenes.append({
            "scene": sid,
            "chapter": "ch" + sid[1:3],
            "clip_s": int(dur.group(1)) if dur else None,
            "base_frames": base_ids,
            "hero_refs": [r.strip() for r in refs],
            "hero_sheets": list(dict.fromkeys(hero_sheet(r) for r in refs)),
            "frame_prompt": blocks[0].strip() if blocks else "",
            "motion_prompt": blocks[1].strip() if len(blocks) > 1 else "",
            "location_plates": [l["file"] for l in locations if l["file"] and sid in l["scenes"]],
        })
    return scenes


def latest(fd, sub, chapter, scene, exts):
    """Остання версія файлу сцени (s01-03, s01-03_v2…); для 'a' приймає і файл без літери."""
    d = os.path.join(fd, sub, chapter)
    if not os.path.isdir(d):
        return None
    names = [scene] + ([scene[:-1]] if scene.endswith("a") else [])
    found = []
    for f in os.listdir(d):
        stem, ext = os.path.splitext(f)
        if ext.lower() not in exts:
            continue
        m = re.fullmatch(r"(s\d\d-\d\d[ab]?)(?:_v(\d+))?", stem)
        if m and m.group(1) in names:
            found.append((int(m.group(2) or 1), os.path.join(sub, chapter, f)))
    return max(found)[1] if found else None


def verdicts(fd):
    """02_frames/review.csv -> {файл кадру: ok|bad}; останній запис перемагає."""
    path = os.path.join(fd, "02_frames", "review.csv")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {r["file"]: r["verdict"] for r in csv.DictReader(f)}


def verdict(fd, frame):
    return verdicts(fd).get(frame.replace("\\", "/"))


def all_frames(fd):
    """Остання версія кадру кожної сцени, по розділах — працює і без файлу промтів."""
    for d in sorted(glob.glob(os.path.join(fd, "02_frames", "ch*"))):
        ch = os.path.basename(d)
        hits = (re.fullmatch(r"(s\d\d-\d\d[ab]?)(?:_v\d+)?\.(?:png|jpe?g|webp)", f, re.I) for f in os.listdir(d))
        for sid in sorted({m.group(1) for m in hits if m}):
            yield ch, sid, latest(fd, "02_frames", ch, sid, IMG_EXT).replace("\\", "/")


def contact_sheet(fd, ch, items):
    from PIL import Image, ImageDraw
    w, h, cols = 480, 270, 4
    sheet = Image.new("RGB", (w * cols, h * ((len(items) + cols - 1) // cols)), "white")
    for i, (sid, rel) in enumerate(items):
        with Image.open(os.path.join(fd, rel)) as src:
            im = src.convert("RGB").resize((w, h))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 80, 18], fill="black")
        d.text((6, 3), sid, fill="white")
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    out = os.path.join(fd, "02_frames", "_review", ch + ".jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sheet.save(out, quality=88)
    return os.path.relpath(out, ROOT).replace("\\", "/")


def cmd_review(film, scene=None, result=None, reason=""):
    fd = film_dir(film)
    if scene:
        fr = latest(fd, "02_frames", "ch" + scene[1:3], scene, IMG_EXT)
        if not fr or result not in ("ok", "bad"):
            sys.exit("review <film> <scene> ok|bad [причина] — і кадр сцени має існувати")
        path = os.path.join(fd, "02_frames", "review.csv")
        new = not os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "scene", "file", "verdict", "reason"])
            w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), scene,
                        fr.replace("\\", "/"), result, reason])
        print(f"{scene}: {result} -> {fr}")
        return
    seen, todo, bad = verdicts(fd), {}, []
    for ch, sid, rel in all_frames(fd):
        if rel not in seen:
            todo.setdefault(ch, []).append((sid, rel))
        elif seen[rel] == "bad":
            bad.append(sid)
    for ch, items in todo.items():
        print(f"{ch}: не перевірено {len(items)} -> {contact_sheet(fd, ch, items)}")
    print("Браковані (на переробку):", ", ".join(bad) or "—")
    if not todo:
        print("Неперевірених кадрів немає.")


def cmd_themes():
    print("ТЕМИ (films/):")
    for d in sorted(os.listdir(FILMS)):
        fd = os.path.join(FILMS, d)
        if not os.path.isdir(fd):
            continue
        pf = prompts_file(fd)
        if pf:
            sc = parse_scenes(pf)
            nf = sum(1 for s in sc if not latest(fd, "02_frames", s["chapter"], s["scene"], IMG_EXT))
            nc = sum(1 for s in sc if not latest(fd, "03_clips", s["chapter"], s["scene"], VID_EXT))
            state = "готово" if nf == nc == 0 else f"бракує кадрів {nf}, кліпів {nc} із {len(sc)} сцен"
            marks = verdicts(fd)
            nbad = sum(1 for _, _, rel in all_frames(fd) if marks.get(rel) == "bad")
            state += f"; забракованих кадрів {nbad}" if nbad else ""
        else:
            state = "немає 09_prompts/PROMPTS_*_ALL.md — спершу підготувати файл промтів"
        print(f"  {d}: {state}")
    new = [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "*_claude-code.md")) +
           glob.glob(os.path.join(ROOT, "_inbox", "*_claude-code.md"))]
    print("НОВІ ПАКЕТИ (ще без папки фільму):")
    for p in new or ["  —"]:
        print("  " + p)


def cmd_queue(film, chapter=None, only=""):
    fd = film_dir(film)
    pf = prompts_file(fd)
    if not pf:
        sys.exit("Немає 09_prompts/PROMPTS_*_ALL.md")
    q = []
    for s in parse_scenes(pf):
        if chapter and s["chapter"] != chapter:
            continue
        fr = latest(fd, "02_frames", s["chapter"], s["scene"], IMG_EXT)
        cl = latest(fd, "03_clips", s["chapter"], s["scene"], VID_EXT)
        if only == "frames":
            if fr:
                continue
            s["need"] = "frame"
        elif only == "clips":
            if cl:
                continue
            s["need"] = "clip" if fr else "clip (спершу кадр!)"
        else:
            if fr and cl:
                continue
            s["need"] = ("frame+clip" if not fr else "clip")
        s["frame_file"] = fr
        s["base_frame_files"] = [latest(fd, "02_frames", "ch" + b[1:3], b, IMG_EXT) for b in s["base_frames"]]
        q.append(s)
    out = os.path.join(fd, "09_prompts", "queue.json")
    json.dump(q, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for s in q:
        miss = [b for b, f in zip(s["base_frames"], s["base_frame_files"]) if not f]
        warn = f"  ⚠ базового кадру ще нема: {miss}" if miss else ""
        print(f"{s['scene']}  потрібно: {s['need']:<10} кліп {s['clip_s']} с{warn}")
    print(f"Разом {len(q)} сцен -> {os.path.relpath(out, ROOT)}")


def cmd_next(film, kind="frame", model=""):
    """Наступна сцена строго по порядку. Читає диск щоразу заново, тож щойно збережений
    кадр одразу стає базовим для наступного. Ніколи не перескакує через сцену."""
    fd = film_dir(film)
    if model:
        from make_model_prompts import MODELS  # тут, бо той модуль імпортує цей
        if model not in MODELS or MODELS[model][0] != kind:
            sys.exit(f"--model {model} не підходить для '{kind}': frame -> nanobanana, clip -> kling3 | wan3")
    if os.path.exists(os.path.join(ROOT, "STOP")):
        print(json.dumps({"stop": "знайдено файл STOP у корені stickman-films — м'яка зупинка. "
                                  "Видали STOP, щоб продовжити."}, ensure_ascii=False))
        return
    if kind == "location":
        for l in parse_locations(prompts_file(fd)):
            if l["file"]:
                continue
            print(json.dumps({"kind": kind, "location": l["location"], "model": "nano_banana_pro",
                              "frame_prompt": l["prompt"], "upload_files": [upload_copy(l["base"])],
                              "save_as": f"{plate_dir(l['location'])}/{l['location']}.png"}, ensure_ascii=False, indent=1))
            return
        print(json.dumps({"done": "усі локації готові"}, ensure_ascii=False))
        return
    for s in parse_scenes(prompts_file(fd)):
        fr = latest(fd, "02_frames", s["chapter"], s["scene"], IMG_EXT)
        cl = latest(fd, "03_clips", s["chapter"], s["scene"], VID_EXT)
        if kind == "frame" and fr and verdict(fd, fr) != "bad":
            continue
        if kind == "clip" and (cl or not fr):
            if not cl and not fr:
                print(json.dumps({"stop": f"{s['scene']}: спершу потрібен кадр"}, ensure_ascii=False))
                return
            continue
        if kind == "clip" and verdict(fd, fr) != "ok":
            print(json.dumps({"stop": f"{s['scene']}: кадр не позначений ok — переглянь {fr} і виконай "
                                      f"review {film} {s['scene']} ok|bad"}, ensure_ascii=False))
            return
        bases = {b: latest(fd, "02_frames", "ch" + b[1:3], b, IMG_EXT) for b in s["base_frames"]}
        rejected = [b for b, f in bases.items() if f and verdict(fd, f) == "bad"]
        if kind == "frame" and rejected:
            print(json.dumps({"stop": f"{s['scene']}: базовий кадр {rejected} забраковано — спершу перероби його"},
                             ensure_ascii=False))
            return
        missing = [b for b, f in bases.items() if not f]
        if kind == "frame" and missing:
            print(json.dumps({"stop": f"{s['scene']}: немає базового кадру {missing} — спершу зроби його"},
                             ensure_ascii=False))
            return
        s.update({"kind": kind, "frame_file": fr,
                  "references": s["hero_sheets"] + [os.path.relpath(os.path.join(fd, f), ROOT).replace("\\", "/")
                                                  for f in bases.values()] + s["location_plates"]})
        nosheet = [r for r in s["hero_sheets"] if not os.path.exists(os.path.join(ROOT, r))]
        if kind == "frame" and nosheet:
            print(json.dumps({"stop": f"{s['scene']}: немає аркуша героя {nosheet} — спершу зроби аркуш (CLAUDE.md 3.2)"},
                             ensure_ascii=False))
            return
        if kind == "frame":
            s["upload_files"] = [upload_copy(r) for r in s["references"]]
        elif fr:
            s["upload_files"] = [upload_copy(os.path.relpath(os.path.join(fd, fr), ROOT))]
        if kind == "frame":
            s["model"] = "nano_banana_pro"
        else:
            s.update({"model": "seedance_2_0", "mode": "fast", "resolution": "720p", "generate_audio": True})
        if model:
            _, build, params = MODELS[model]
            prompt = build(s)
            if kind == "clip":
                del s["mode"], s["resolution"], s["generate_audio"]  # параметри seedance
            s.update(params)
            s["frame_prompt" if kind == "frame" else "motion_prompt"] = prompt
        print(json.dumps(s, ensure_ascii=False, indent=1))
        return
    print(json.dumps({"done": f"усі {kind} готові"}, ensure_ascii=False))


UPLOAD_DIR = os.path.join(ROOT, "_upload")
UPLOAD_MAX_MB = 2.5     # Claude in Chrome: до 10 МБ на одне завантаження разом


def upload_copy(rel):
    """Легка JPEG-копія референса для завантаження на сайт (оригінал не змінюється).
    Повертає абсолютний шлях на цьому ПК."""
    src = os.path.join(ROOT, rel)
    if os.path.getsize(src) <= UPLOAD_MAX_MB * 1048576:
        return os.path.abspath(src)
    try:
        from PIL import Image
    except ImportError:
        sys.exit("Потрібен Pillow для стиснення референсів: python -m pip install pillow")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    name = re.sub(r"[\\/]", "__", os.path.splitext(rel)[0]) + ".jpg"
    dst = os.path.join(UPLOAD_DIR, name)
    if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
        im = Image.open(src).convert("RGB")
        im.thumbnail((2048, 2048))
        im.save(dst, "JPEG", quality=90)
    return os.path.abspath(dst)


def free_name(d, scene, ext, alt=False):
    base = scene + ("_alt" if alt else "")
    p = os.path.join(d, base + ext)
    v = 2
    while os.path.exists(p):
        p = os.path.join(d, f"{base}_v{v}{ext}")
        v += 1
    return p


def log(fd, scene, kind, prompt_short, model, credits, file, status):
    path = os.path.join(fd, "generation_log.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "scene", "type", "prompt_short", "model", "credits", "file", "status"])
        w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), scene, kind, prompt_short,
                    model, credits, file, status])


def cmd_place(src, film, scene, kind, model="", status="ok", note=""):
    fd = film_dir(film)
    ext = os.path.splitext(src)[1].lower()
    ch = "ch" + scene[1:3]
    if kind in ("frame", "alt"):
        if ext not in IMG_EXT:
            sys.exit(f"Для кадру потрібне зображення, а не {ext}")
        d = os.path.join(fd, "02_frames", ch, "_alt" if kind == "alt" else "")
    elif kind == "clip":
        if ext not in VID_EXT:
            sys.exit(f"Для кліпу потрібне відео, а не {ext}")
        d = os.path.join(fd, "03_clips", ch)
    else:
        sys.exit("kind: frame | alt | clip")
    os.makedirs(d, exist_ok=True)
    dst = free_name(d, scene, ext, alt=(kind == "alt"))
    shutil.copy2(src, dst)
    rel = os.path.relpath(dst, fd).replace("\\", "/")
    log(fd, scene, "clip" if kind == "clip" else "frame", note, model, 0, rel, status)
    print(rel)


def cmd_import(dl, film, scene, kind, since=0, model=""):
    exts = VID_EXT if kind == "clip" else IMG_EXT
    files = [p for p in glob.glob(os.path.join(dl, "*")) if os.path.splitext(p)[1].lower() in exts
             and os.path.getmtime(p) >= since and not p.endswith((".crdownload", ".part"))]
    if not files:
        sys.exit("У «Завантаженнях» немає нового файлу потрібного типу")
    src = max(files, key=os.path.getmtime)
    print("взято:", os.path.basename(src))
    cmd_place(src, film, scene, kind, model=model, note="browser download " + os.path.basename(src))


def opt(args, name, default=""):
    if name in args:
        i = args.index(name)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return default


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    c = a.pop(0)
    if c == "themes":
        cmd_themes()
    elif c == "queue":
        only = opt(a, "--only")
        cmd_queue(a[0], a[1] if len(a) > 1 else None, only)
    elif c == "next":
        m = opt(a, "--model")
        cmd_next(a[0], a[1] if len(a) > 1 else "frame", m)
    elif c == "review":
        cmd_review(a[0], *a[1:3], " ".join(a[3:]))
    elif c == "place":
        m, s, n = opt(a, "--model"), opt(a, "--status", "ok"), opt(a, "--note")
        cmd_place(a[0], a[1], a[2], a[3], m, s, n)
    elif c == "import":
        since, m = float(opt(a, "--since", "0")), opt(a, "--model")
        cmd_import(a[0], a[1], a[2], a[3], since, m)
    else:
        sys.exit(__doc__)
