#!/usr/bin/env python3
"""Збирає з PROMPTS_NNN_ALL.md такий самий повний файл під Nano Banana, Kling 3.0 і Wan 3.0.

  python tools/make_model_prompts.py 002   ->  09_prompts/PROMPTS_002_3MODELS.md

Джерело (_ALL.md) не змінюється: правиш сцену там і запускаєш ще раз.
Агент бере ті самі промти: python tools/sf_agent.py next 002 frame|clip --model nanobanana|kling3|wan3
Правила моделей: _library/prompts/MODELS.md
"""
import os, re, sys

from sf_agent import IMG_EXT, film_dir, hero_sheet, latest, parse_scenes, prompts_file

STYLE_END = "No plain white background."
FRAME_TAIL = "One single frame"
SHOTS = ["extreme close-up", "two-shot", "close-up", "close on", "medium shot", "wide", "low angle", "from behind"]


def split_frame(p):
    """-> (стиль, опис сцени, остання камерна ремарка)."""
    style, sep, rest = p.partition(STYLE_END)
    if not sep:  # інший Style Anchor (мінімалістичний): він лишається всередині опису
        style, rest = "", p
    sents = re.split(r"(?<=\.)\s+", rest.split(FRAME_TAIL)[0].strip())
    return (style + sep).strip(), " ".join(sents[:-1]) or sents[0], sents[-1] if len(sents) > 1 else ""


def split_motion(p):
    """-> (камера, дія й фон, звуки)."""
    head, _, tail = p.partition("Sound:")
    camera, _, action = head.strip().partition(". ")
    sound = tail.split("No dialogue")[0].strip().rstrip(".")
    return camera.rstrip("."), action.strip(), sound


def nano(s):
    style, desc, cam = split_frame(s["frame_prompt"])
    refs = []
    for sheet in s["hero_sheets"]:
        stem = os.path.basename(sheet).replace("_sheet.png", "")
        who = {"achilles_gold": "Achilles in golden armor",
               "patroclus_achilles_armor": "Patroclus in Achilles' armor"}.get(stem, stem.title())
        refs.append(f"Image {len(refs) + 1} is the character sheet of {who}: copy the head, face, costume and colors "
                    f"exactly; it is an identity reference only, so draw {who} once, in the pose described below.")
    for _ in s["base_frames"]:
        refs.append(f"Image {len(refs) + 1} is an earlier frame of the same location: keep its architecture, "
                    f"sky, palette and lighting; take characters, poses and framing from the text below.")
    for plate in s["location_plates"]:
        if "_group" in plate:
            refs.append(f"Image {len(refs) + 1} is the costume sheet of a soldier group: copy their helmets, crest "
                        f"colors and armor; take their number and poses from the text below.")
        else:
            refs.append(f"Image {len(refs) + 1} is the empty location plate: keep its architecture and layout; "
                        f"take time of day, characters and framing from the text below.")
    shot = [w for w in SHOTS if w in cam.lower()]
    if "extreme close-up" in shot:
        shot.remove("close-up")
    return "\n".join(filter(None, [
        "Draw one 16:9 film still.",
        " ".join(refs),
        f"Scene: {desc}",
        f"Composition: {', '.join(shot).replace('close on', 'close-up')}." if shot else "",
        f"Style: {style}" if style else "",
        "A single full-bleed picture of one moment, each character appearing exactly once, "
        "clean artwork free of text, captions, borders and watermarks.",
    ]))


def silent(action):
    # модель озвучує репліку, якщо в промті є мовлення
    return action.replace("lips move silently as he speaks", "mouth moves without any sound")


def kling(s):
    camera, action, sound = split_motion(s["motion_prompt"])
    if "static" in camera.lower() and not re.search(r"push|drift|zoom|pull|pan\b|tilt", camera.lower()):
        camera = "Locked camera. " + camera
    return "\n".join([
        silent(action),
        f"Camera: {camera}. One camera move only.",
        "Smooth 2D cartoon animation, flat painted style of the start frame, consistent line art.",
        f"Audio: {sound}. No music, no dialogue, no narration.",
        "Preserve every character's face, costume, colors and body proportions and the background exactly as in "
        "the start frame. No new characters, no text.",
    ])


def wan(s):
    camera, action, sound = split_motion(s["motion_prompt"])
    return "\n".join([
        "Generate single shot.",
        f"[0-{s['clip_s']}s] {camera}. {silent(action)}",
        f"SFX: {sound}.",
        "No dialogue. No background music.",
        "Style: smooth 2D cartoon animation that keeps the first frame's painted style, palette and line art throughout.",
        "No 3D render, no photorealism, no face distortion, no identity drift, no extra characters, no shot cuts, "
        "no subtitles or text.",
    ])


# модель для next: (тип, функція промту, параметри)
MODELS = {
    "nanobanana": ("frame", nano, {"model": "nano_banana_2_1", "aspect_ratio": "16:9", "resolution": "2k"}),
    "kling3": ("clip", kling, {"model": "kling3_0", "mode": "std", "sound": "on"}),
    "wan3": ("clip", wan, {"model": "wan3_0", "resolution": "720p", "generate_audio": True}),
}

INTRO = """# {num} — УСІ ПРОМТИ: Banana Pro + Seedance fast, Nano Banana, Kling 3.0, Wan 3.0

Той самий порядок, що в `PROMPTS_{num}_ALL.md`. **Файл збирається скриптом — руками не правити:** правки робити в `_ALL.md` і запускати `python tools/make_model_prompts.py {num}`.

## Як генерувати вручну

1. **Кадр** — `nano_banana_pro` (основний) або Nano Banana без Pro, 16:9, 2k. Прикріпити файли з рядка «Прикріпити» **саме в такому порядку** (промт називає їх Image 1, Image 2…), вставити блок «Кадр» своєї моделі. Кадри робити по порядку файлу.
2. **Перевірити кадр:** без тексту, рамок і копій героя, кольори й гребені правильні. Брак — перегенерувати, не робити з нього кліп.
3. **Кліп** — стартовий кадр = кадр цієї сцени, тривалість із заголовка:
   - **Seedance 2.0 (основний):** mode `fast`, 720p, Audio увімкнено;
   - Kling 3.0: mode `std`, Sound увімкнено;
   - Wan 3.0: 720p, Audio увімкнено, без інших референсів.
4. **Зберегти** під назвою з рядка «Зберегти як». Якщо файл уже є — `_v2`, старий не видаляти. Або командою (вона сама назве файл і запише в журнал):
   `python tools/sf_agent.py place <файл> {num} <сцена> frame|clip --model <модель>`

## Як це робить агент

```text
python tools/sf_agent.py next {num} frame                      # nano_banana_pro (основний)
python tools/sf_agent.py next {num} clip                       # seedance_2_0 fast (основний)
python tools/sf_agent.py next {num} frame --model nanobanana
python tools/sf_agent.py next {num} clip --model kling3
python tools/sf_agent.py next {num} clip --model wan3
```

Правила перевірки й оплати — `GENERATION_MODES.md`. Kling і Wan платні: лише з прямої згоди на кошторис.
"""

def attach(files):
    return "\n".join(f"{i}. `{f}`" for i, f in enumerate(files, 1)) or "нічого — генерується без референсів"


def render(text, scenes, fd, num):
    rel = os.path.relpath(fd, os.path.dirname(os.path.dirname(fd))).replace("\\", "/")
    by_id = {s["scene"]: s for s in scenes}
    out = [INTRO.format(num=num)]
    main_part, _, thumbs = text.partition("\n## Превʼю")
    for block in re.split(r"^(?=## ch|### s\d)", main_part, flags=re.M)[1:]:
        title = block.splitlines()[0]
        if title.startswith("## "):
            out += ["---", "", title, ""]
            continue
        s = by_id[title.split()[1]]
        sid, ch = s["scene"], s["chapter"]
        keep = [l for l in block.splitlines()
                if l.startswith(("**VO:**", "**Що в кадрі:**", "**Базовий кадр:**", "**Цей кадр стане"))]
        refs = list(s["hero_sheets"])
        for b in s["base_frames"]:
            f = latest(fd, "02_frames", "ch" + b[1:3], b, IMG_EXT) or f"02_frames/ch{b[1:3]}/{b}.png"
            refs.append(f"{rel}/{f}".replace("\\", "/"))
        refs += s["location_plates"]
        out += [title, "", *[l.rstrip() + "  " for l in keep],
                f"**Зберегти як:** `{rel}/02_frames/{ch}/{sid}.png` → `{rel}/03_clips/{ch}/{sid}.mp4`", "",
                "**Прикріпити (в такому порядку):**", attach(refs), "",
                "**Кадр — nano_banana_pro, 16:9, 2k (основний):**", "```text", s["frame_prompt"], "```",
                "**Кадр — Nano Banana без Pro, 16:9, 2k (варіант):**", "```text", nano(s), "```",
                f"**Рух — seedance_2_0 fast, 720p, generate_audio: true, {s['clip_s']} с (основний):**",
                "```text", s["motion_prompt"], "```",
                f"**Рух — Kling 3.0 (`std`, звук увімкнено, {s['clip_s']} с):**", "```text", kling(s), "```",
                f"**Рух — Wan 3.0 (720p, звук увімкнено, {s['clip_s']} с):**", "```text", wan(s), "```", ""]
    found = re.findall(r"^### (P\d\d · .*?)\n```text\n(.*?)```", thumbs, re.M | re.S)
    if found:
        out += ["---", "", "## Превʼю YouTube — nano_banana_pro, 16:9, 2k", "",
                "**Прикріпити (в такому порядку):**",
                attach([hero_sheet(r) for r in re.findall(r"_library/heroes/\w+\.png", thumbs.split("###")[0])]), ""]
        for name, prompt in found:
            out += [f"### {name}", "```text", prompt.strip(), "```", ""]
    return "\n".join(out)


def main(film):
    fd = film_dir(film)
    source = prompts_file(fd)
    scenes = parse_scenes(source)
    num = os.path.basename(fd)[:3]
    for s in scenes:  # перевірка до запису: мовчки порожній промт гірший за падіння
        assert s["frame_prompt"] and s["motion_prompt"] and s["clip_s"], f"{s['scene']}: неповна сцена"
        assert all(split_motion(s["motion_prompt"])), f"{s['scene']}: motion без камери, дії або 'Sound:'"
        assert 3 <= s["clip_s"] <= 15, f"{s['scene']}: {s['clip_s']} с поза межами Kling 3.0 (3-15)"
    with open(source, encoding="utf-8") as f:
        result = render(f.read(), scenes, fd, num)
    assert result.count("**Кадр — nano_banana_pro") == len(scenes), "не всі сцени потрапили у файл"
    path = os.path.join(fd, "09_prompts", f"PROMPTS_{num}_3MODELS.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(result)
    print(f"{len(scenes)} сцен -> {path}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
