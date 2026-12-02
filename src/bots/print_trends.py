"""Bot 3 — 3D printing trends and monetisation ideas.

15:00 — what is fashionable to print right now (models + links)
19:00 — what can be sold with a decent margin
"""

from __future__ import annotations

import os

from .. import collectors, notify
from ..config import load_config
from ..image import make_cover
from ..state import State
from ..telegram import send_post
from ..utils import human_date_msk, log, today_msk
from ..write import ADDRESS_RULE, INTRO_RULES, LLM, clean_post, fit_length

BOT = "print_trends"
PALETTE = "print_trends"

# Neutral fallback used when the PERSONA_PRINT secret is absent. The real voice
# lives only in GitHub Secrets, not in this public repository.
PERSONA_NEUTRAL = """Пиши по-русски, живо и по делу, для человека, который печатает на 3D-принтере.
Без канцелярита и без пафоса."""

_PERSONA = os.environ.get("PERSONA_PRINT", "").strip() or PERSONA_NEUTRAL

TREND_RULES = """Это пост для личного Telegram-канала человека, который активно печатает
на 3D-принтере, умеет моделировать и работать в Tripo. Он хочет знать, что сейчас модно
печатать и печатается массово.

Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown и ```.
Длина 700–950 символов. Максимум одно эмодзи.

Структура:
1. Заголовок (<b>) — что за тренд.
2. 2–3 модели или идеи: название, почему заходит, ссылка (если есть).
3. «<b>Печатать так:</b>» — один практический совет (слой, поддержки, материал, время).
4. Одна строка: кому это интересно.

Опирайся на переданные данные. Не выдумывай ссылки: если ссылки нет — просто название."""

MONEY_RULES = """Это пост для личного Telegram-канала человека с 3D-принтером, который хочет
зарабатывать на печати в России.

Формат: только готовый пост, HTML-теги <b>, <i>, <a href="...">. Без Markdown.
Длина 700–950 символов.

Структура:
1. Заголовок (<b>) — что продавать.
2. Почему это покупают (1–2 предложения).
3. «<b>Цена:</b>» — реалистичный диапазон в рублях за штуку и себестоимость.
4. «<b>Где продавать:</b>» — 2–3 канала (Avito, маркетплейсы, локальные чаты, тематические сообщества).
5. «<b>Риск:</b>» — одна честная оговорка (конкуренция, размер, срок печати).

Без обещаний «миллион за месяц». Только трезвая арифметика."""

IDEA_RULES = """Это пост с идеей для 3D-печати для человека, который живёт в частном доме,
играет в страйкбол и умеет моделировать в Tripo.

Формат: только готовый пост, HTML <b>, <i>. Без Markdown. 500–800 символов.
Одна конкретная идея: что печатать, зачем, как реализовать за вечер, примерная цена."""

TREND_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{TREND_RULES}"
MONEY_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{MONEY_RULES}"
IDEA_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{IDEA_RULES}"


def gather(cfg: dict) -> dict:
    models = collectors.printables.popular(
        cfg.get("topics", []), days=cfg.get("days", 120), limit=30
    )
    news = collectors.rss.collect(cfg.get("feeds", []), per_feed=3)
    return {"models": models, "news": news}


def _models_block(models: list[dict]) -> str:
    if not models:
        return "(нет данных)"
    return "\n".join(
        f"- {m['name']} | лайков {m['likes']}, скачиваний {m['downloads']}, "
        f"опубликовано {m['published']} | {m['url']}"
        for m in models
    )


def _news_block(news) -> str:
    return "\n".join(f"- {item.title} ({item.source})" for item in news[:6]) or "(нет)"


def compose_trend(llm: LLM, state: State, data: dict) -> str:
    user = f"""Дата: {human_date_msk()}.
Популярные модели на Printables (отсортированы по лайкам среди свежих):
{_models_block(data['models'])}

Новости 3D-печати:
{_news_block(data['news'])}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(15)}

Сделай пост о том, что модно печатать."""
    raw = llm.chat(
        [{"role": "system", "content": TREND_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.95,
        max_tokens=1200,
    )
    return fit_length(clean_post(raw), 990)


def compose_money(llm: LLM, state: State, data: dict) -> str:
    user = f"""Дата: {human_date_msk()}.
Что сейчас популярно печатать:
{_models_block(data['models'][:8])}

Новости рынка:
{_news_block(data['news'])}

Что уже публиковалось (не повторяйся):
{state.recent_blocks(15)}

Сделай пост о том, что можно монетизировать."""
    raw = llm.chat(
        [{"role": "system", "content": MONEY_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.95,
        max_tokens=1200,
    )
    return fit_length(clean_post(raw), 990)


def compose_idea(llm: LLM, state: State) -> str:
    user = f"""Что уже публиковалось (не повторяй): {state.recent_blocks(10)}
Придумай идею."""
    raw = llm.chat(
        [{"role": "system", "content": IDEA_SYSTEM}, {"role": "user", "content": user}],
        temperature=1.1,
        max_tokens=900,
    )
    return fit_length(clean_post(raw), 990)


SCHEDULE = (
    "15:00 — что сейчас модно печатать, со ссылками на модели. "
    "19:00 — что из этого реально продаётся и по какой цене."
)

INTRO_SYSTEM = f"{_PERSONA}\n\n{ADDRESS_RULE}\n\n{INTRO_RULES}"


def compose_intro(llm: LLM) -> str:
    user = f"""Сегодня {human_date_msk()}.
Твоё расписание: {SCHEDULE}
Читатель живёт в частном доме, играет в страйкбол, умеет моделировать в Tripo.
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
        footer=f"print trends · {human_date_msk()}", name="print_intro",
    )
    if dry_run:
        print(text)
    else:
        token, chat_id = notify.prepare(state, dry_run)
        send_post(token, chat_id, text, [cover])
    state.add_history("intro", "знакомство", "hello", text)
    state.save()


def run(slot: str, dry_run: bool = False, collect_only: bool = False) -> str | None:
    cfg = load_config(BOT)
    state = State(BOT, dry_run)
    log.info("print_trends: slot=%s dry_run=%s", slot, dry_run)

    if slot in ("hello", "intro"):
        _run_intro(state, dry_run)
        return None

    if state.slot_done(slot):
        log.info("print_trends: slot %s already delivered today, skipping", slot)
        return None

    data = gather(cfg)
    # Раньше при пустом списке свежих моделей бот падал обратно на весь топ —
    # и повторял вчерашнюю модель. Теперь честно уходит в свою идею.
    fresh = [m for m in data["models"] if not state.is_seen(m["url"])]
    data["models"] = fresh[:12]

    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if collect_only or not api_key:
        print("MODELS:")
        for model in data["models"][:12]:
            print(f"  {model['likes']:>6} likes | {model['published']} | {model['name']} | {model['url']}")
        print("\nNEWS:")
        print(_news_block(data["news"]))
        return None

    llm = LLM(api_key)
    token, chat_id = notify.prepare(state, dry_run)

    def deliver(text: str, kind: str, title: str) -> None:
        cover = make_cover(
            _cover_title(text), kicker="3D-печать", palette=PALETTE,
            footer=f"print trends · {human_date_msk()}",
            name=f"print_{kind}_{today_msk()}_{slot}",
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

    if not data["models"]:
        # Свежих моделей не осталось — придумываем свою идею, а не повторяем.
        text = compose_idea(llm, state)
        kind = "idea"
    elif slot in ("evening", "money"):
        text = compose_money(llm, state, data)
        kind = "money"
    else:
        text = compose_trend(llm, state, data)
        kind = "trend"

    deliver(text, kind, _cover_title(text))
    state.mark_seen([m["url"] for m in data["models"]])
    state.save()
    return None


def _cover_title(text: str) -> str:
    first = (text or "").strip().split("\n", 1)[0]
    for tag in ("<b>", "</b>", "<i>", "</i>"):
        first = first.replace(tag, "")
    return first[:90] or "3D-печать"
