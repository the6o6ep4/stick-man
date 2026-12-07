# Промти під моделі: Nano Banana, Kling 3.0, Wan 3.0

Готові промти для фільму: `python tools/make_model_prompts.py NNN` → `films/NNN-*/09_prompts/PROMPTS_NNN_3MODELS.md`. Агент: `python tools/sf_agent.py next NNN frame|clip --model nanobanana|kling3|wan3`.
Шаблони нижче — для нової сцени або ручної правки. `{…}` замінити. Мова промтів — англійська.

**Стиль.** `{STYLE}` — Style Anchor обраного стилю з `CLAUDE.md` (Етап B), дослівно.

**Оплата.** Основний конвеєр лишається `nano_banana_pro` + `seedance_2_0` fast за безлімітом (`CLAUDE.md` §8). Kling 3.0 і Wan 3.0 — лише з прямої згоди на показаний кошторис.

## Nano Banana (кадр)

Основна модель `nano_banana_pro` бере загальний промт із `PROMPTS_NNN_ALL.md`. Шаблон нижче — для Nano Banana без Pro (`nano_banana_2_1`). До 14 референсів.

- Починати з дієслова («Draw…»), далі повними реченнями, а не списком тегів.
- Кожному референсу дати роль за номером: аркуш героя = лише зовнішність, базовий кадр = лише локація й світло. Це захист від копій героя з аркуша.
- Писати позитивно: «each character appearing exactly once», а не довгий список «no …».
- Одна мить. Камерні рухи — тільки в промт руху; тут лише крупність і ракурс.
- Правка готового кадру: «Change only {що}. Keep everything else exactly the same.»

```text
Draw one 16:9 film still.
Image 1 is the character sheet of {Name}: copy the head, face, costume and colors exactly; it is an identity reference only, so draw {Name} once, in the pose described below.
Image 2 is an earlier frame of the same location: keep its architecture, sky, palette and lighting; take characters, poses and framing from the text below.
Scene: {хто, що робить у цю мить, де, час доби}.
Composition: {close-up | medium shot | wide}, {low angle | eye level}.
Style: {STYLE}
A single full-bleed picture of one moment, each character appearing exactly once, clean artwork free of text, captions, borders and watermarks.
```

## Kling 3.0 (рух)

`kling3_0`: 3–15 с, `mode: std|pro|4k`, `sound: on|off`, `start_image` і за потреби `end_image`.

- Кадр уже показує героїв і місце — писати лише те, що **змінюється**. Опис картинки дає майже нерухомий кліп.
- Порядок за важливістю: дія → камера → фон → стиль → що зберегти.
- Одна головна дія й один рух камери. Для статики — `Locked camera`.
- Обличчя: дрібна міміка й невеликі повороти надійніші за великі.
- Дія має встигнути завершитися за тривалість кліпу.

```text
{Одна головна дія}. {Рух фону}.
Camera: {Locked camera | slow push-in | tracking shot}. One camera move only.
Smooth 2D cartoon animation, flat painted style of the start frame, consistent line art.
Audio: {шуми й атмосфера}. No music, no dialogue, no narration.
Preserve every character's face, costume, colors and body proportions and the background exactly as in the start frame. No new characters, no text.
```

## Wan 3.0 (рух)

`wan3_0` (або `wan3_0_prime`): 2–30 с, 480p/720p/1080p, `generate_audio`, `enable_thinking` (повільніше, точніше — для складних сцен).

- Перший рядок `Generate single shot.` — інакше модель може нарізати монтаж.
- Дію прив'язувати до часу: `[0-5s] …`. Довгий кліп із кількох дій: `Shot 1 [0-3s] …`, `Shot 2 [3-6s] …` без пропусків.
- Тишу вимагати словами: `No dialogue.` і `No background music.`, інакше вони з'являються самі.
- Заборони — рядком у кінці самого промту, коротко.
- `start_image` не поєднується з `image_references`. Без стартового кадру (reference-to-video) посилатися на файли як `Image 1`, `Image 2` і писати, що саме з них брати.

```text
Generate single shot.
[0-{N}s] {Камера}. {Дія й рух фону}.
SFX: {шуми й атмосфера}.
No dialogue. No background music.
Style: smooth 2D cartoon animation that keeps the first frame's painted style, palette and line art throughout.
No 3D render, no photorealism, no face distortion, no identity drift, no extra characters, no shot cuts, no subtitles or text.
```

## Звідки правила (грудень 2026)

- Wan 3.0 — офіційний гайд: https://www.alibabacloud.com/help/en/model-studio/wan3-video-generation-prompt-guide
- Nano Banana — офіційний гайд Google: https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-nano-banana
- Kling 3.0 — **неофіційні** джерела: https://higgsfield.ai/blog/Kling-3.0-is-on-Higgsfield-User-Guide-AI-Video-Generation , https://apidot.ai/blog/kling-3-0-image-to-video-guide
- Параметри моделей — з `models_explore` Higgsfield.

Жоден із цих промтів ще не перевірено генерацією. Перед масовим запуском — проба на 3–5 найскладніших сценах.
