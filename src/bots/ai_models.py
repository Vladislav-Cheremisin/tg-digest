"""Bot 1 — new AI models, plus a daily interesting fact as a fallback.

Slot logic (per the original spec):
  morning 10:00 MSK — a model report if a genuinely new model exists, else a fact
  evening 17:00 MSK — always a fact; two facts total on days without a model
  nothing at all    — "no news today" + a motivational line
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone

from .. import collectors, notify
from ..config import load_config
from ..image import make_cover
from ..model import Item
from ..state import State
from ..telegram import send_post
from ..utils import http_json, human_date_msk, log, msk_hour, now_utc, today_msk
from ..write import ADDRESS_RULE, INTRO_RULES, LLM, clean_post, fit_length, parse_json

BOT = "ai_models"
PALETTE = "ai_models"

KEYWORDS = (
    "model", "llm", "gpt", "claude", "gemini", "qwen", "llama", "mistral",
    "deepseek", "grok", "kimi", "minimax", "video", "image", "diffusion",
    "3d", "code", "release", "launch", "introducing", "open-source", "weights",
    "benchmark", "inference", "agent", "multimodal", "text-to-",
    "модель", "нейросет", "генерац",
)

CLASSIFY_SYSTEM = """Ты аналитик рынка ИИ. Твоя задача — из списка ссылок выбрать только
РЕАЛЬНЫЕ новые ИИ-модели, которые вышли или анонсированы как доступные в последние дни.

Что считается моделью:
- новая модель или новая версия (например, Qwen 3.5, Gemini 3 Flash, FLUX 2, модель для 3D),
- публикация весов новой модели на HuggingFace,
- официальный анонс лаборатории с релизом.

Что НЕ считается:
- файнтюны, LoRA, квантованные сборки (GGUF, AWQ) чужих моделей,
- обзоры, сравнения, туториалы, «как я использовал модель»,
- слухи и утечки без официального подтверждения,
- новые версии тулинга (IDE, SDK, плагины), не являющиеся моделями,
- бенчмарки и датасеты.

ПРИОРИТЕТ (важно):
Если в один день вышло несколько значимых моделей, выбирай ту, что сильнее
меняет рынок. Порядок такой:
1. Флагманы крупных лабораторий: OpenAI (GPT), Google/DeepMind (Gemini),
   Anthropic (Claude), Meta (Llama), xAI (Grok).
2. Сильные открытые лаборатории: DeepSeek, Qwen, Mistral, Moonshot (Kimi),
   Z.ai (GLM), MiniMax, Microsoft, NVIDIA.
3. Специализированные и нишевые модели: 3D, аудио, узкие домены.

Пример: вышли новая GPT и новая DeepSeek в один день — рассказывай про GPT,
DeepSeek упомяни одной строкой, если уместно. Обратный случай — только если
модель второго уровня реально сильнее по сути, а не по шуму.

score — насколько модель меняет рынок для разработчика (0-10), а не насколько
она «интересная».

Классы (kind): text, image, video, 3d, code, audio, multimodal.

Верни ВСЕ модели, которые реально вышли за этот период, а не только одну.
Сверху — самые значимые.

Отвечай строго JSON:
{"models": [{"n": 1, "name": "Точное название", "vendor": "Компания",
"kind": "text", "why": "чем выделяется, 1 предложение", "score": 8}]}

score — насколько это значимо для разработчика (0-10). Если моделей нет — {"models": []}."""

# Neutral fallback used when the PERSONA_AI secret is absent. The real voice
# lives only in GitHub Secrets, not in this public repository.
PERSONA_NEUTRAL = """Пиши по-русски, живо и по делу, для senior-разработчика.
Без канцелярита, без пафоса и без восторженных заголовков."""

WRITE_RULES = """Формат ответа — только готовый пост, без вступлений, подписей и комментариев.
Разметка: только HTML-теги <b>, <i>, <a href="...">. Никакого Markdown, никаких ```,
никаких заголовков через #. Длина 700–950 символов. Максимум 1–2 эмодзи.

Как строить пост-дайджест:
1. Заголовок одной строкой (<b>) — сколько моделей вышло и про какую главная.
2. Главная модель (первая в списке) — самый подробный блок: что это, для чего,
   чем лучше предыдущей, что хорошо, что плохо. Человеческим языком.
3. Остальные модели — по 1–2 строки: название, для чего, кому пригодится, цена.
4. Цена главной модели — по-человечески: сколько за миллион токенов и на что это
   похоже в реальности. Если данных нет — так и скажи.
5. Сравнение главной модели с 2–3 конкурентами класса — по одному предложению.
6. Ссылки на источники.

Если модель одна — обычный подробный разбор, без списка.

Жёсткие правила:
- Любой термин или бенчмарк расшифровывай в двух словах по-человечески.
- Не выдумывай точные цифры. Если чисел нет — оценивай качественно
  («на уровне топовых моделей класса», «заметно дороже конкурентов»).
- Никаких простыней из цифр: сначала мысль, потом факт.
- Если в тот же день вышло несколько моделей — говори про главную,
  остальные упомяни одной строкой."""

FACT_RULES = """Формат: только готовый пост. HTML-теги <b>, <i>, <a href="...">. Без Markdown и ```.
Длина 600–900 символов. Один пост — одна мысль.

Содержание: неочевидный факт, приём или связка ИИ-инструментов, которая реально
экономит время. Читатель — senior frontend, уходит в бэкенд, играет в страйкбол,
живёт в частном доме; ценит конкретику и ненавидит мотивационный мусор.
Хорошо, если есть личный угол: разработка, страйкбол, дом, быт.
Можно опираться на материал из списка кандидатов — тогда дай ссылку."""

LIBS_RULES = """Это пост про одну библиотеку, которая популярна на GitHub и востребована рынком.
Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown и ```.
Длина 900–1300 символов.

Структура:
1. Заголовок с названием (<b>), без пафоса.
2. Что это и какую задачу решает — простым языком.
3. Как примерно устроена: 2–3 предложения, без дебрей.
4. «<b>Сколько учить:</b>» — реалистичный срок для senior-фронтендера.
5. «<b>Зачем тебе:</b>» — что это даёт на рынке, с опорой на данные о спросе.
6. Ссылка на GitHub.

Не выдумывай факты о библиотеке: опирайся на описание, темы и звёзды из данных.
Если чего-то не знаешь — не утверждай."""

TOOL_RULES = """Это пост про инструмент или приём, который улучшает рабочий процесс разработчика.
Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown.
Длина 700–1000 символов.

Структура:
1. Что за инструмент.
2. Какую боль решает.
3. Как начать за 15 минут.
4. Ссылка, если она есть в данных.

Без воды и без «в современном мире». Конкретика."""

_PERSONA = os.environ.get("PERSONA_AI", "").strip() or PERSONA_NEUTRAL
WRITE_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{WRITE_RULES}"
FACT_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{FACT_RULES}"
LIBS_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{LIBS_RULES}"
TOOL_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{TOOL_RULES}"

FALLBACK_LINES = [
    "Сегодня пусто. Я прошерстил всё, что обычно даёт сигнал: ни одной внятной новой "
    "модели. Значит, день без шума — самое время закрыть тот тикет, который ты "
    "откладываешь третью неделю.",
    "Новостей нет. Рынок затих, лаборатории молчат. Не ищи драму там, где её нет — "
    "сделай сегодня что-то медленно и хорошо.",
    "Проверил источники: ни новых моделей, ни стоящих материалов. Спокойный день — "
    "редкость. Потрать его на рефакторинг, а не на ленту.",
]


# --------------------------------------------------------------------- collect
def collect(cfg: dict) -> list[Item]:
    items: list[Item] = []
    items += collectors.rss.collect(cfg.get("feeds", []), per_feed=4)
    items += collectors.hn.collect(cfg.get("hn_queries", []), hours=36)
    items += collectors.huggingface.new_models(days=3)
    items += collectors.huggingface.trending(days=4)
    items += collectors.reddit.collect(cfg.get("subreddits", []), per_sub=10)
    return items


def _relevant(item: Item) -> bool:
    if item.source == "HuggingFace":
        return True
    blob = f"{item.title} {item.summary}".lower()
    return any(word in blob for word in KEYWORDS)


def _fresh(item: Item, hours: int = 48) -> bool:
    if not item.published:
        return True
    return item.published >= now_utc() - timedelta(hours=hours)


def select_candidates(items: list[Item], state: State, cap: int = 30) -> list[Item]:
    fresh = [i for i in items if _fresh(i) and _relevant(i) and not state.is_seen(i.key)]

    unique: dict[str, Item] = {}
    for item in fresh:
        unique.setdefault(item.url, item)

    ordered = sorted(
        unique.values(),
        key=lambda i: i.published or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return ordered[:cap]


# ------------------------------------------------------------------- classify
# Deterministic tie-break: a flagship lab outranks a smaller one even if the
# model's own significance score is similar.
TIER_BONUS = {
    "openai": 1.0, "google": 1.0, "deepmind": 1.0, "anthropic": 1.0,
    "meta": 1.0, "xai": 1.0,
    "deepseek": 0.5, "qwen": 0.5, "alibaba": 0.5, "mistral": 0.5,
    "moonshot": 0.5, "kimi": 0.5, "z.ai": 0.5, "zai": 0.5, "minimax": 0.5,
    "microsoft": 0.5, "nvidia": 0.5,
}


def _tier_bonus(vendor: str) -> float:
    name = (vendor or "").lower().replace(" ", "").replace("-", "")
    for key, bonus in TIER_BONUS.items():
        if key.replace("-", "") in name:
            return bonus
    return 0.0


def _rank(model: dict) -> float:
    try:
        score = float(model.get("score", 0))
    except (TypeError, ValueError):
        score = 0.0
    return score + _tier_bonus(str(model.get("vendor", "")))


def pick_models(llm: LLM, candidates: list[Item], limit: int = 3) -> list[dict]:
    """Все значимые релизы за день, от самого влиятельного к остальным.

    Мусор отсекается дважды: классификатор уже отбрасывает файнтюны и обзоры,
    а здесь остаются только «топовые и около того» — по значимости и уровню
    лаборатории.
    """
    if not candidates:
        return []
    lines = "\n".join(
        f"{n}. [{item.source}] {item.title} — {item.summary[:180]}"
        for n, item in enumerate(candidates, start=1)
    )
    answer = llm.chat(
        [
            {"role": "system", "content": CLASSIFY_SYSTEM},
            {"role": "user", "content": f"Кандидаты:\n{lines}\n\nВерни JSON."},
        ],
        temperature=0.2,
        max_tokens=1100,
        json_mode=True,
    )
    data = parse_json(answer)
    models = [m for m in data.get("models", []) if isinstance(m, dict)]
    if not models:
        log.info("ai_models: no genuine model releases")
        return []

    ranked = sorted(models, key=_rank, reverse=True)
    picked: list[dict] = []
    for model in ranked:
        try:
            score = float(model.get("score", 0))
        except (TypeError, ValueError):
            score = 0.0
        flagship = _tier_bonus(str(model.get("vendor", ""))) >= 1.0
        if score < 5 and not flagship:
            continue

        index = int(model.get("n", 0)) - 1
        if not 0 <= index < len(candidates):
            continue

        entry = dict(model)
        entry["item"] = candidates[index]
        picked.append(entry)
        if len(picked) >= limit:
            break

    log.info(
        "ai_models: %d release(s) today -> %s",
        len(picked),
        ", ".join(str(m.get("name")) for m in picked),
    )
    return picked


# -------------------------------------------------------------------- compose
def _price_line(prices, name: str) -> str:
    price = collectors.openrouter.find(prices, name)
    if not price:
        return "цена не раскрыта"
    return f"${price.prompt_per_m}/1M вход, ${price.completion_per_m}/1M выход"


def compose_model_post(llm: LLM, state: State, picked: list[dict], prices) -> str:
    lead = picked[0]
    peers = collectors.openrouter.peers(
        prices, "text" if lead.get("kind") in ("text", "code") else lead.get("kind", "text")
    )
    peers_line = "\n".join(
        f"- {p.name}: ${p.prompt_per_m}/1M вход, ${p.completion_per_m}/1M выход"
        for p in peers
    ) or "(нет данных)"

    releases = []
    for number, model in enumerate(picked, start=1):
        item: Item = model["item"]
        releases.append(
            f"{number}. {model.get('name')} от {model.get('vendor')} "
            f"(класс {model.get('kind')})\n"
            f"   чем заметна: {model.get('why')}\n"
            f"   цена: {_price_line(prices, str(model.get('name', '')))}\n"
            f"   источник: {item.url}"
        )

    user = f"""Дата: {human_date_msk()}.
Сегодня вышло моделей: {len(picked)}.

{chr(10).join(releases)}

Ценовые ориентиры в классе главной модели:
{peers_line}

Что уже публиковалось раньше (не повторяйся):
{state.recent_blocks(10)}

Сделай пост-дайджест."""

    raw = llm.chat(
        [{"role": "system", "content": WRITE_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.9,
        max_tokens=1500,
    )
    return fit_length(clean_post(raw), 1200)


def compose_fact(llm: LLM, state: State, candidates: list[Item]) -> str:
    material = "\n".join(f"- {i.title} ({i.url})" for i in candidates[:8]) or "(нет)"
    user = f"""Дата: {human_date_msk()}.
Материал, из которого можно взять идею (не обязательно):
{material}

Что ты уже публиковал (эти темы НЕ повторяй, можно только развить):
{state.recent_blocks(20)}

Напиши один пост."""

    raw = llm.chat(
        [{"role": "system", "content": FACT_SYSTEM}, {"role": "user", "content": user}],
        temperature=1.1,
        max_tokens=1100,
    )
    return fit_length(clean_post(raw), 990)


def compose_fallback(llm: LLM) -> str:
    idx = now_utc().toordinal() % len(FALLBACK_LINES)
    body = (
        "<b>Сегодня новостей нет</b>\n\n"
        f"{FALLBACK_LINES[idx]}"
    )
    return fit_length(clean_post(body), 990)


# ------------------------------------------------------------------------ run
SCHEDULE = (
    "10:00 — разбор новой модели, если она реально вышла. "
    "17:00 — интересный факт или связка инструментов. "
    "Если новостей нет — скажу прямо, без выдумок."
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
        footer=f"AI models · {human_date_msk()}", name="ai_intro",
    )
    if dry_run:
        print(text)
    else:
        token, chat_id = notify.prepare(state, dry_run)
        send_post(token, chat_id, text, [cover])
    state.add_history("intro", "знакомство", "hello", text)
    state.save()


def _npm_belongs_to(package: str, full_name: str) -> bool:
    """Проверяет, что npm-пакет — это действительно этот репозиторий.

    Без этого в подборку попадают приложения с одноимённым пакетом:
    репозиторий Twenty (CRM) и случайный npm-пакет twenty — разные вещи.
    """
    try:
        meta = http_json(
            f"https://registry.npmjs.org/{package}", retries=1, timeout=15
        )
    except Exception:  # noqa: BLE001
        return False
    repository = meta.get("repository") or {}
    url = repository.get("url") if isinstance(repository, dict) else str(repository)
    return bool(url) and full_name.lower() in str(url).lower()


def _demand(name: str, downloads: int = 0) -> str:
    """Спрос на библиотеку: npm-скачивания и упоминания в вакансиях."""
    parts = []
    if downloads:
        parts.append(f"{downloads:,} скачиваний в неделю на npm")
    vacancies = collectors.habr.vacancies(name, limit=20)
    if vacancies:
        parts.append(f"{len(vacancies)} вакансий на Хабре её упоминают")
    return "; ".join(parts) or "прямых данных о спросе нет"


def _pick_library(slot: str, state: State) -> list[dict]:
    cfg = load_config(BOT)
    domain = "frontend" if "front" in slot else "backend"
    repos: list[dict] = []
    for query in cfg.get(f"libs_{domain}", []):
        repos += collectors.github.top_repos(query, limit=12)

    unique = {repo["url"]: repo for repo in repos if repo["url"]}
    ranked = sorted(unique.values(), key=lambda repo: repo["stars"], reverse=True)

    # Отсеиваем «не библиотеки»: если пакета нет в npm или его почти не ставят,
    # это не то, что можно выучить и применить. freeCodeCamp так и отваливается.
    #
    # Верхняя граница по скачиваниям и список мейнстрима убирают «выучи React»:
    # читатель — senior, ему нужны инструменты, которых у него ещё нет.
    resume = os.environ.get("RESUME_TEXT", "").lower()
    mainstream = {
        "react", "react-dom", "vue", "next", "nuxt", "svelte", "@angular/core",
        "express", "axios", "lodash", "jquery", "redux", "typescript", "webpack",
        "vite", "prettier", "eslint", "jest", "storybook", "tailwindcss",
        "styled-components", "sass", "moment", "graphql", "apollo-server", "koa",
    }

    library_hint = re.compile(
        r"librar|framework|toolkit|sdk|component|hook|util|orm|client|server|"
        r"router|engine|cli|plugin|package",
        re.IGNORECASE,
    )

    picked: list[dict] = []
    for repo in ranked[:20]:
        if state.is_seen(repo["url"]):
            continue
        name = repo["name"].lower()
        if name in mainstream or (name and name in resume):
            continue
        if not library_hint.search(repo.get("description") or ""):
            continue
        if not _npm_belongs_to(name, repo["full_name"]):
            continue
        downloads = collectors.npm.last_week(name)
        if 20000 <= downloads <= 20_000_000:
            repo["npm_week"] = downloads
            picked.append(repo)
    return picked


def compose_library(llm: LLM, state: State, repo: dict, demand: str) -> str:
    user = f"""Библиотека: {repo['name']} ({repo['full_name']})
Ссылка: {repo['url']}
Звёзд на GitHub: {repo['stars']:,}
Язык: {repo['language']}
Последний пуш: {repo['pushed_at']}
Описание: {repo['description']}
Темы: {', '.join(repo['topics'][:10]) or '(нет)'}
Спрос: {demand}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(12)}

Сделай пост."""
    raw = llm.chat(
        [{"role": "system", "content": LIBS_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.9,
        max_tokens=1400,
    )
    return fit_length(clean_post(raw), 1300)


def compose_tool(llm: LLM, state: State, items: list[Item]) -> str:
    material = "\n".join(f"- {item.title} ({item.url})" for item in items[:8]) or "(нет)"
    user = f"""Что обсуждают за сутки:
{material}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(12)}

Сделай пост про инструмент."""
    raw = llm.chat(
        [{"role": "system", "content": TOOL_SYSTEM}, {"role": "user", "content": user}],
        temperature=1.0,
        max_tokens=1100,
    )
    return fit_length(clean_post(raw), 1000)


def _run_libs(slot: str, state: State, dry_run: bool, collect_only: bool) -> None:
    cfg = load_config(BOT)
    fresh = _pick_library(slot, state)

    if collect_only:
        for repo in fresh[:10]:
            print(f"{repo['stars']:>8} {repo['full_name']} — {repo['description'][:80]}")
        return

    llm = LLM(os.environ.get("DEEPSEEK_API_KEY", "").strip())
    token, chat_id = notify.prepare(state, dry_run)

    if fresh:
        repo = fresh[0]
        demand = _demand(repo["name"], repo.get("npm_week", 0))
        log.info("ai_models: library %s (%s stars), demand: %s",
                 repo["full_name"], repo["stars"], demand)
        text = compose_library(llm, state, repo, demand)
        title = repo["name"]
        kind = "library"
        state.mark_seen([repo["url"]])
    else:
        items = collectors.hn.collect(cfg.get("hn_queries", []), hours=48)
        text = compose_tool(llm, state, items)
        title = "инструмент"
        kind = "tool"

    cover = make_cover(
        _cover_title(text), kicker="Библиотека" if kind == "library" else "Инструмент",
        palette=PALETTE, footer=f"AI models · {human_date_msk()}",
        name=f"ai_{kind}_{today_msk()}",
    )
    if dry_run:
        print("\n" + "=" * 60)
        print(text)
        print("=" * 60)
    else:
        send_post(token, chat_id, text, [cover])
    state.add_history(kind, title, slot, text)
    state.bump(kind)
    state.mark_slot(slot)


def run(slot: str, dry_run: bool = False, collect_only: bool = False) -> str | None:
    cfg = load_config(BOT)
    state = State(BOT, dry_run)
    today = today_msk()
    log.info("ai_models: slot=%s dry_run=%s", slot, dry_run)

    if slot in ("hello", "intro"):
        _run_intro(state, dry_run)
        return None

    if state.slot_done(slot):
        log.info("ai_models: slot %s already delivered today, skipping", slot)
        return None

    if not dry_run and not collect_only and os.environ.get("FORCE_RUN") != "1":
        hour = msk_hour()
        if not 7 <= hour < 23:
            log.info("%s: ночное окно (%02d:00 МСК), пропускаем", BOT, hour)
            return None

    if slot in ("libs_frontend", "libs_backend"):
        _run_libs(slot, state, dry_run, collect_only)
        state.save()
        return None

    items = collect(cfg)
    candidates = select_candidates(items, state)
    log.info("ai_models: %d candidates after filtering", len(candidates))

    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if collect_only or not api_key:
        for item in candidates:
            print(item.as_line())
        if not api_key and not collect_only:
            log.warning("ai_models: DEEPSEEK_API_KEY is missing — candidates printed only")
        return None

    llm = LLM(api_key)
    prices = collectors.openrouter.load()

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

    model_posted = False
    picked = None

    if slot == "morning" and state.last_model_date != today:
        picked = pick_models(llm, candidates)

    if picked:
        text = compose_model_post(llm, state, picked, prices)
        lead = str(picked[0].get("name", "Новая модель"))
        title = lead if len(picked) == 1 else f"{lead} и ещё {len(picked) - 1}"
        cover = make_cover(
            title,
            kicker="Новые модели" if len(picked) > 1 else "Новая модель",
            palette=PALETTE,
            footer=f"AI models · {human_date_msk()}",
            name=f"ai_model_{today}",
        )
        deliver(text, [cover], "model", title)
        state.set_model_date()
        model_posted = True

    if not model_posted:
        text = compose_fact(llm, state, candidates)
        if text:
            cover = make_cover(
                _cover_title(text),
                kicker="Полезное",
                palette=PALETTE,
                footer=f"AI models · {human_date_msk()}",
                name=f"ai_fact_{today}_{slot}",
            )
            deliver(text, [cover], "fact", _cover_title(text))
        else:
            deliver(compose_fallback(llm), [], "fallback", "новостей нет")

    state.mark_seen([i.key for i in candidates])
    state.save()
    log.info("ai_models: done")
    return None


def _cover_title(text: str) -> str:
    """First line of the post, stripped of tags — used as the cover headline."""
    first = text.strip().split("\n", 1)[0]
    first = first.replace("<b>", "").replace("</b>", "")
    first = first.replace("<i>", "").replace("</i>", "")
    return first[:90] or "Полезное"
