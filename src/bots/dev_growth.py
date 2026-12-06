"""Bot 2 — career growth for a senior frontend developer moving into backend.

09:00 — market movement + technologies worth learning + a course link
13:00 — resume advice built on the morning analysis
18:00 — a pet project that closes the gap
"""

from __future__ import annotations

import os

from .. import collectors, notify
from ..config import load_config
from ..image import make_cover
from ..state import State
from ..telegram import send_post
from ..utils import human_date_msk, log, msk_hour, today_msk
from ..write import ADDRESS_RULE, INTRO_RULES, LLM, clean_post, fit_length, parse_json

BOT = "dev_growth"
PALETTE = "dev_growth"

# Neutral fallback used when the PERSONA_DEV secret is absent. The real voice
# lives only in GitHub Secrets, not in this public repository.
PERSONA_NEUTRAL = """Пиши по-русски, дружелюбно и по делу, для senior-разработчика.
Без канцелярита и без мотивационной воды."""

_PERSONA = os.environ.get("PERSONA_DEV", "").strip() or PERSONA_NEUTRAL

ANALYST_RULES = """Ты карьерный аналитик рынка разработки в России и на удалёнке.
Читатель — senior frontend-разработчик, который постепенно уходит в бэкенд и хочет
оставаться дорогим специалистом.

ГЛАВНОЕ ПРАВИЛО — короткий путь важнее большого:
Читатель работает полный день и учится в свободное время. Ему нужен не максимальный
потолок, а быстрый рост конверсии откликов в собеседования. Считай не «насколько
технология перспективна», а «сколько недель это займёт и сколько откликов добавит».
Способ, который даёт +3 собеседования за неделю, ЛУЧШЕ способа, который даёт +5 за
месяц. Не предлагай учить язык или стек с нуля, если есть путь короче: усилить то,
что уже есть в резюме, или добавить смежный навык на пару недель.

Опирайся на резюме читателя: не советуй то, что у него уже есть, и не советуй то,
до чего ему месяц учиться ради +1 отклика.

По данным ниже определи:
1. Куда движется рынок (коротко, по фактам из цифр, без общих слов).
2. Один-два конкретных навыка, которые дадут максимальный прирост откликов за
   минимальное время именно для этого человека.

Отвечай строго JSON:
{"market_takeaway": "3-4 предложения с опорой на цифры",
 "focus": [{"name": "название навыка или технологии",
            "why": "почему именно сейчас и почему быстро окупится",
            "time": "сколько времени займёт, например «3–5 дней» или «2 недели»",
            "gain": "какой эффект ожидается, качественно: «больше откликов на backend-вакансии»",
            "search": "поисковый запрос для YouTube"}]}

Не более двух элементов в focus. Предпочитай те, что укладываются в 1–2 недели.
Если данные скудные — опирайся на общее знание рынка, но не выдумывай проценты."""

MORNING_RULES = """Это утренний пост для личного Telegram-канала senior-разработчика.
Пиши по-русски, живо, но по делу.

Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown и ```.
Длина 700–950 символов.

Структура:
1. Заголовок (<b>) про состояние рынка.
2. 2–3 предложения с цифрами: что растёт, что падает.
3. «<b>Что учить:</b>» — 1–2 навыка, и для каждого обязательно: сколько времени
   займёт и зачем это ему лично (какие отклики откроет). Короткий путь приоритетнее
   большого: если навык требует месяца, скажи это прямо.
4. Ссылки на видео-курсы (если переданы) в формате «▶ Название (длительность)».
5. Одна строка-вывод: что это даёт читателю.

Не повторяй темы из истории публикаций."""

RESUME_RULES = """Это пост с правкой резюме для senior-разработчика: senior frontend,
идёт в бэкенд, целится в высокооплачиваемые вакансии.

Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown.
Длина 600–900 символов.

Структура:
1. Заголовок (<b>) — одна конкретная правка, которая повысит отклик.
2. 1–2 предложения «что не так» и «как переписать».
3. Готовый пример формулировки (можно <i>курсивом</i>).
4. Одна строка про то, что рекрутер ищет в этом блоке.

Если резюме передано — опирайся на него. Если нет — давай совет по типовому
senior-резюме и упомяни, что для точной правки нужно прислать текст."""

BIZ_RULES = """Это исследовательский пост: какое приложение или сервис можно запустить
в России, потому что в мире это уже популярно, а здесь ниша пустая.

Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown и ```.
Длина 1100–1700 символов — здесь важнее польза, чем компактность.

Структура:
1. Заголовок (<b>) — ниша одной фразой.
2. Что именно работает в мире: 2–3 примера продуктов, желательно со ссылками.
3. Почему в России этого мало или нет: 2 предложения.
4. «<b>Что сделать:</b>» — MVP: что входит, на чём, за сколько недель.
5. «<b>Как зарабатывать:</b>» — модель монетизации и примерные цены в рублях.
6. «<b>Риск:</b>» — одна честная оговорка.

Опирайся на переданные материалы о том, что обсуждают в мире, и на свои знания.
Если уверенности нет — помечай оценку как оценку, не выдумывай цифры рынка.
Держись рядом со стеком читателя: веб, мобильные обёртки, no-code, простые сервисы.
Не уходи в тяжёлый ML, железо или регулируемые отрасли."""

FUN_RULES = """Это пост про пет-проект ЧИСТО ДЛЯ УДОВОЛЬСТВИЯ. Без монетизации,
без пользы для рынка и без «прокачки как специалиста». Задача — чтобы человеку
захотелось вечером сесть и сделать это ради кайфа и чтобы немного отпустило
выгорание.

Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown.
Длина 700–1000 символов.

Структура:
1. Идея (<b>) и почему это весело.
2. Что из этого он уже умеет — опирайся на его стек, максимум одна новая мелочь.
3. Первые шаги на вечер: 3 пункта.
4. Что можно докрутить потом, если зайдёт.

Тон — лёгкий, без давления и без «это прокачает твоё портфолио»."""

ADVICE_RULES = """Это пост-рекомендация: что читателю учить прямо сейчас.
Про рынок в целом не рассказывай — сразу к делу.

Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown и ```.
Длина 600–900 символов.

Структура:
1. Заголовок (<b>) — название навыка, без пафоса.
2. Почему именно он и почему сейчас: 1–2 предложения с опорой на резюме —
   чего не хватает и что это откроет.
3. «<b>Сколько времени:</b>» — честно, сколько займёт.
4. «<b>Что это даст:</b>» — какие отклики или вакансии откроет.
5. Ссылка на видео-курс, если передана.
6. Одна строка: с чего начать сегодня.

Короткий путь приоритетнее большого. Если навык требует месяца — скажи это прямо,
но не предлагай его вместо недельного варианта."""

PROJECT_RULES = """Это пост с идеей пет-проекта, который senior-разработчик может собрать
за один вечер и который реально усиливает портфолио под текущий рынок.

Откуда брать идею, в порядке приоритета:
1. То, что сейчас обсуждают на рынке и в сообществе (переданы заголовки за сутки).
2. Инструмент, который решает реальную боль разработчика: отладка, тесты, деплой,
   работа с API, автоматизация рутины.
3. Бытовой инструмент с широкой пользой: деньги, время, документы, планирование.

Страйкбол, частный дом и 3D-печать — допустимые, но редкие контексты. Не предлагай
идею про них чаще, чем раз в неделю, и только если она действительно лучше
универсального варианта.

Формат: только готовый пост, HTML-теги <b>, <i>. Без Markdown. Длина 600–900 символов.

Структура:
1. Заголовок (<b>) — название проекта.
2. Одно предложение: какую боль решает.
3. «<b>Стек:</b>» — 3–4 пункта через запятую.
4. «<b>Шаги:</b>» — 3 коротких шага, чтобы уложиться в вечер.
5. «<b>Что докажет:</b>» — какое требование рынка закрывает.

Проект должен быть полезен лично читателю или его окружению, а не «ещё один todo»."""

JOKE_RULES = """Это короткая ироничная заметка про рынок разработки.
Формат: только текст, HTML <b>, <i>. 300–500 символов. Без Markdown.
Это должна быть шутка или абсурдная, но узнаваемая ситуация — не мотивация."""

NUDGE_RULES = """Это субботний пинг: напомнить читателю обновить резюме.
Формат: только текст, HTML <b>, <i>. 300–600 символов. Без Markdown.
Сделай это забавно и по-дружески: подколи, предложи одно конкретное микродействие
(«добавь строку про X», «перепиши один буллет»), дай срок 15 минут.
Никакой мотивационной воды и чувства вины."""

ANALYST_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{ANALYST_RULES}"
MORNING_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{MORNING_RULES}"
ADVICE_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{ADVICE_RULES}"
BIZ_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{BIZ_RULES}"
FUN_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{FUN_RULES}"
RESUME_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{RESUME_RULES}"
PROJECT_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{PROJECT_RULES}"
JOKE_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{JOKE_RULES}"
NUDGE_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{NUDGE_RULES}"


# ------------------------------------------------------------------ collectors
def gather(cfg: dict) -> dict:
    snapshot = collectors.habr.market_snapshot(cfg.get("queries", []))
    npm_rows = collectors.npm.growth(cfg.get("npm_packages", []))
    articles = collectors.rss.collect(cfg.get("feeds", []), per_feed=3)
    hn_items = collectors.hn.collect(cfg.get("hn_queries", []), hours=48, per_query=6)
    return {
        "snapshot": snapshot,
        "npm": npm_rows,
        "articles": articles,
        "hn": hn_items,
    }


def _market_diff(snapshot: dict, previous: dict) -> str:
    if not previous:
        return "(первый замер, сравнивать не с чем)"
    lines = []
    for query, data in snapshot.items():
        old = previous.get(query, {}).get("fresh", 0)
        new = data.get("fresh", 0)
        salary = data.get("median_salary") or 0
        salary_part = f", медиана {salary:,} ₽" if salary else ""
        if old:
            lines.append(f"{query}: {old} -> {new} свежих вакансий{salary_part}")
        else:
            lines.append(f"{query}: {new} свежих вакансий{salary_part}")
    return "\n".join(lines)


def _npm_block(rows: list[dict]) -> str:
    top = rows[:6]
    bottom = rows[-4:]

    def fmt(row):
        return (
            f"{row['package']}: {row['delta_pct']:+.1f}% к прошлой неделе "
            f"(отклонение от рынка {row['rel_pct']:+.1f} п.п., {row['current']:,} загрузок)"
        )

    return "Растут сильнее рынка:\n" + "\n".join(fmt(r) for r in top) + \
           "\nРастут слабее рынка:\n" + "\n".join(fmt(r) for r in bottom)


def _headlines(items, limit: int = 8) -> str:
    return "\n".join(f"- {item.title} ({item.url})" for item in items[:limit]) or "(нет)"


# -------------------------------------------------------------------- compose
def analyze(llm: LLM, data: dict, previous: dict, resume: str) -> dict:
    user = f"""Резюме читателя:
{resume[:4000] or "(не передано)"}

Данные рынка (Хабр Карьера, количество вакансий и медианная зарплата):
{_market_diff(data['snapshot'], previous)}

npm-загрузки за неделю, изменение к прошлой:
{_npm_block(data['npm'])}

Обсуждаемое за сутки:
{_headlines(data['hn'] + data['articles'])}

Верни JSON."""
    raw = llm.chat(
        [{"role": "system", "content": ANALYST_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.4,
        max_tokens=800,
        json_mode=True,
    )
    parsed = parse_json(raw)
    if not parsed.get("focus"):
        parsed["focus"] = [{
            "name": "TypeScript на бэкенде",
            "why": "самый быстрый мост из frontend в backend без нового языка",
            "time": "1–2 недели",
            "gain": "открывает backend-вакансии на текущем стеке",
            "search": "typescript backend курс",
        }]
    return parsed


def compose_morning(llm, state, analysis: dict, videos: dict) -> str:
    video_block = "\n".join(
        f"- {name}: {vid['title']} ({vid['length']}) {vid['url']}"
        for name, vid in videos.items()
    ) or "(видео не найдены)"
    user = f"""Дата: {human_date_msk()}.
Вывод по рынку: {analysis.get('market_takeaway')}
Технологии: {analysis.get('focus')}
Видео-курсы:
{video_block}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(12)}

Сделай утренний пост."""
    raw = llm.chat(
        [{"role": "system", "content": MORNING_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.9,
        max_tokens=1200,
    )
    return fit_length(clean_post(raw), 990)


def fetch_videos(analysis: dict) -> dict:
    videos = {}
    for item in analysis.get("focus", [])[:2]:
        query = item.get("search") or f"{item.get('name')} курс"
        found = collectors.youtube.search_videos(query, limit=1)
        if found:
            videos[item["name"]] = found[0]
    return videos


def compose_biz(llm, state, data: dict, resume: str) -> str:
    market = _market_diff(data["snapshot"], state.data.get("last_market", {}))
    material = _headlines(data["hn"] + data["articles"], 12)
    user = f"""Дата: {human_date_msk()}.

Что обсуждают в мире за сутки:
{material}

Что происходит на рынке вакансий (для контекста):
{market}

Резюме читателя (его стек и опыт):
{resume[:2500] or "(не передано)"}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(20)}

Сделай исследование ниши."""
    raw = llm.chat(
        [{"role": "system", "content": BIZ_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.95,
        max_tokens=2200,
    )
    return fit_length(clean_post(raw), 1800)


def compose_fun(llm, state, resume: str) -> str:
    user = f"""Дата: {human_date_msk()}.
Резюме читателя (что он уже умеет):
{resume[:2000] or "(не передано)"}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(15)}

Придумай пет-проект для удовольствия."""
    raw = llm.chat(
        [{"role": "system", "content": FUN_SYSTEM}, {"role": "user", "content": user}],
        temperature=1.15,
        max_tokens=1200,
    )
    return fit_length(clean_post(raw), 1000)


def compose_advice(llm, state, analysis: dict, videos: dict) -> str:
    video_block = "\n".join(
        f"- {name}: {vid['title']} ({vid['length']}) {vid['url']}"
        for name, vid in videos.items()
    ) or "(видео не найдены)"
    user = f"""Дата: {human_date_msk()}.
Что стоит учить: {analysis.get('focus')}
Видео-курсы:
{video_block}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(12)}

Сделай рекомендацию."""
    raw = llm.chat(
        [{"role": "system", "content": ADVICE_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.9,
        max_tokens=1100,
    )
    return fit_length(clean_post(raw), 990)


def compose_resume(llm, state, focus: list, resume: str) -> str:
    user = f"""Дата: {human_date_msk()}.
Утренние рекомендации по технологиям: {focus}
Резюме (может быть пустым):
{resume[:4000] or "(не передано)"}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(12)}

Сделай пост с правкой резюме."""
    raw = llm.chat(
        [{"role": "system", "content": RESUME_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.9,
        max_tokens=1100,
    )
    return fit_length(clean_post(raw), 990)


def compose_project(llm, state, focus: list, resume: str, headlines: str) -> str:
    user = f"""Дата: {human_date_msk()}.
Технологии, которые читатель сейчас качает: {focus}
Резюме читателя (что уже умеет — не дублируй это в проекте):
{resume[:1500] or "(не передано)"}
Что обсуждают за сутки (можно взять идею отсюда):
{headlines or "(нет)"}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(12)}

Придумай пет-проект на вечер."""
    raw = llm.chat(
        [{"role": "system", "content": PROJECT_SYSTEM}, {"role": "user", "content": user}],
        temperature=1.05,
        max_tokens=1100,
    )
    return fit_length(clean_post(raw), 990)


def compose_joke(llm, state) -> str:
    user = f"История публикаций: {state.recent_blocks(8)}\nНапиши заметку."
    raw = llm.chat(
        [{"role": "system", "content": JOKE_SYSTEM}, {"role": "user", "content": user}],
        temperature=1.15,
        max_tokens=600,
    )
    return fit_length(clean_post(raw), 990)


def compose_nudge(llm, state) -> str:
    user = f"""Сегодня суббота. Что публиковалось на неделе (для контекста):
{state.recent_blocks(6)}

Напомни обновить резюме."""
    raw = llm.chat(
        [{"role": "system", "content": NUDGE_SYSTEM}, {"role": "user", "content": user}],
        temperature=1.15,
        max_tokens=700,
    )
    return fit_length(clean_post(raw), 990)


# ------------------------------------------------------------------------ run
SCHEDULE = (
    "09:00 — что происходит на рынке и что учить. "
    "13:00 — одна конкретная правка резюме. "
    "18:00 — пет-проект на вечер. "
    "По субботам в 15:00 — пинок обновить резюме."
)

INTRO_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{INTRO_RULES}"


def compose_intro(llm: LLM) -> str:
    user = f"""Сегодня {human_date_msk()}.
Твоё расписание: {SCHEDULE}
Читатель: senior frontend, уходит в бэкенд, страйкбол, частный дом.
Напиши первое сообщение — знакомство."""
    raw = llm.chat(
        [{"role": "system", "content": INTRO_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.95,
        max_tokens=1300,
    )
    return fit_length(clean_post(raw), 990)


def _run_intro(state: State, dry_run: bool) -> None:
    llm = LLM(os.environ.get("DEEPSEEK_API_KEY", "").strip())
    text = compose_intro(llm)
    cover = make_cover(
        _cover_title(text), kicker="Знакомство", palette=PALETTE,
        footer=f"dev growth · {human_date_msk()}", name="dev_intro",
    )
    if dry_run:
        print(text)
    else:
        token, chat_id = notify.prepare(state, dry_run)
        send_post(token, chat_id, text, [cover])
    state.add_history("intro", "знакомство", "hello", text)
    state.save()


def _resumes() -> str:
    """Три резюме под разные воронки: frontend, AI, product."""
    blocks = []
    for label, env_name in (
        ("Frontend (основное)", "RESUME_FRONTEND"),
        ("AI Engineer", "RESUME_AI"),
        ("Product Engineer", "RESUME_PRODUCT"),
    ):
        body = os.environ.get(env_name, "").strip()
        if body:
            blocks.append(f"### Резюме: {label}\n{body[:3000]}")
    if not blocks:
        legacy = os.environ.get("RESUME_TEXT", "").strip()
        if legacy:
            blocks.append(f"### Резюме (единственное)\n{legacy[:3000]}")
    return "\n\n".join(blocks) or "(резюме не переданы)"


def run(slot: str, dry_run: bool = False, collect_only: bool = False) -> str | None:
    cfg = load_config(BOT)
    state = State(BOT, dry_run)
    log.info("dev_growth: slot=%s dry_run=%s", slot, dry_run)

    if slot in ("hello", "intro"):
        _run_intro(state, dry_run)
        return None

    if state.slot_done(slot):
        log.info("dev_growth: slot %s already delivered today, skipping", slot)
        return None

    if not dry_run and not collect_only and os.environ.get("FORCE_RUN") != "1":
        hour = msk_hour()
        if not 7 <= hour < 23:
            log.info("%s: ночное окно (%02d:00 МСК), пропускаем", BOT, hour)
            return None

    data = gather(cfg)

    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if collect_only or not api_key:
        print("MARKET:", data["snapshot"])
        print("\nNPM:")
        for row in data["npm"][:10]:
            print(f"  {row['package']}: {row['delta_pct']:+.1f}%")
        print("\nHEADLINES:")
        print(_headlines(data["hn"] + data["articles"], 12))
        return None

    llm = LLM(api_key)
    token, chat_id = notify.prepare(state, dry_run)

    def deliver(text: str, images, kind: str, title: str) -> None:
        if dry_run:
            print("\n" + "=" * 60)
            print(text)
            print("=" * 60)
        else:
            send_post(token, chat_id, text, images)
        state.add_history(kind, title, slot, text)
        state.bump(kind)
        state.mark_slot(slot)

    day = state.today()
    resume = _resumes()

    if slot in ("biz", "business"):
        text = compose_biz(llm, state, data, resume)
        cover = make_cover(
            _cover_title(text), kicker="Ниша", palette=PALETTE,
            footer=f"dev growth · {human_date_msk()}", name=f"dev_biz_{today_msk()}",
        )
        deliver(text, [cover], "biz", _cover_title(text))
        state.data["last_market"] = data["snapshot"]
        state.save()
        return None

    if slot in ("fun", "play"):
        text = compose_fun(llm, state, resume)
        cover = make_cover(
            _cover_title(text), kicker="По кайфу", palette=PALETTE,
            footer=f"dev growth · {human_date_msk()}", name=f"dev_fun_{today_msk()}",
        )
        deliver(text, [cover], "fun", _cover_title(text))
        state.save()
        return None

    if slot in ("advice", "learn"):
        analysis = analyze(llm, data, state.data.get("last_market", {}), resume)
        videos = fetch_videos(analysis)
        text = compose_advice(llm, state, analysis, videos)
        cover = make_cover(
            _cover_title(text), kicker="Что учить", palette=PALETTE,
            footer=f"dev growth · {human_date_msk()}", name=f"dev_advice_{today_msk()}",
        )
        deliver(text, [cover], "advice", _cover_title(text))
        day["focus"] = [item["name"] for item in analysis.get("focus", [])]
        state.data["last_market"] = data["snapshot"]
        state.save()
        return None

    if slot in ("nudge", "resume-nudge"):
        text = compose_nudge(llm, state)
        cover = make_cover(
            _cover_title(text), kicker="Суббота", palette=PALETTE,
            footer=f"dev growth · {human_date_msk()}", name=f"dev_nudge_{today_msk()}",
        )
        deliver(text, [cover], "nudge", _cover_title(text))
        state.save()
        return None

    if slot in ("morning", "market"):
        analysis = analyze(llm, data, state.data.get("last_market", {}), resume)
        videos = fetch_videos(analysis)

        text = compose_morning(llm, state, analysis, videos)
        cover = make_cover(
            _cover_title(text), kicker="Рынок", palette=PALETTE,
            footer=f"dev growth · {human_date_msk()}", name=f"dev_market_{today_msk()}",
        )
        deliver(text, [cover], "market", _cover_title(text))

        day["focus"] = [item["name"] for item in analysis.get("focus", [])]
        state.data["last_market"] = data["snapshot"]
        state.save()
        return None

    if slot in ("midday", "resume"):
        focus = day.get("focus", [])
        text = compose_resume(llm, state, focus, resume)
        cover = make_cover(
            _cover_title(text), kicker="Резюме", palette=PALETTE,
            footer=f"dev growth · {human_date_msk()}", name=f"dev_resume_{today_msk()}",
        )
        deliver(text, [cover], "resume", _cover_title(text))
        state.save()
        return None

    # evening
    focus = day.get("focus", [])
    if focus:
        text = compose_project(llm, state, focus, resume,
                               _headlines(data["hn"] + data["articles"], 6))
        kind, kicker, name = "project", "Пет-проект", f"dev_project_{today_msk()}"
    else:
        text = compose_joke(llm, state)
        kind, kicker, name = "joke", "Смешное", f"dev_joke_{today_msk()}"

    cover = make_cover(
        _cover_title(text), kicker=kicker, palette=PALETTE,
        footer=f"dev growth · {human_date_msk()}", name=name,
    )
    deliver(text, [cover], kind, _cover_title(text))
    state.save()
    return None


def _cover_title(text: str) -> str:
    first = text.strip().split("\n", 1)[0]
    for tag in ("<b>", "</b>", "<i>", "</i>"):
        first = first.replace(tag, "")
    return first[:90] or "Развитие"
