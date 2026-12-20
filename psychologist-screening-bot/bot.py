import os
import json
import re
import sqlite3
import csv
import io
import secrets
import urllib.request
import urllib.parse
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

TOKEN = os.environ.get("BOT_TOKEN")
if not TOKEN:
    raise SystemExit("Set BOT_TOKEN in the environment; never put the token in this file.")
API = f"https://api.telegram.org/bot{TOKEN}/"
CONTACT = "https://t.me/psychologist_romanovaI"
# The practitioner must start this bot first so Telegram permits bot-to-user messages.
# Map this ID to the practitioner's profile account.
PRACTITIONER_CHAT_ID = 219485200
STATS_DB_PATH = Path(os.environ.get("STATS_DB_PATH", "data/bot_stats.sqlite3"))
try:
    COHORT_HOURS = max(1, int(os.environ.get("COHORT_HOURS", "24")))
except ValueError:
    COHORT_HOURS = 24
COHORT_SECONDS = COHORT_HOURS * 3600
try:
    RETENTION_DAYS = max(1, int(os.environ.get("LEAD_RETENTION_DAYS", "30")))
except ValueError:
    RETENTION_DAYS = 30
RETENTION_SECONDS = RETENTION_DAYS * 24 * 3600
STATS_TZ = timezone(timedelta(hours=3), "MSK")

# Identifiable funnel records require the user's explicit consent. Test answers
# and scores are never written to the statistics database.
analytics_opt_in = set()
journeys = {}

# Each answer stores its scoring value privately; only its text is sent to the user.
BDI = [
("Я не чувствую себя расстроенным, печальным.","Я расстроен.","Я все время расстроен и не могу от этого отключиться.","Я настолько расстроен и несчастлив, что не могу это выдержать."),
("Я не тревожусь о своем будущем.","Я чувствую, что озадачен будущим.","Я чувствую, что меня ничего не ждет в будущем.","Мое будущее безнадежно, и ничто не может измениться к лучшему."),
("Я не чувствую себя неудачником.","Я чувствую, что терпел больше неудач, чем другие люди.","Когда я оглядываюсь на свою жизнь, я вижу в ней много неудач.","Я чувствую, что как личность я — полный неудачник."),
("Я получаю столько же удовлетворения от жизни, как раньше.","Я не получаю столько же удовлетворения от жизни, как раньше.","Я больше не получаю удовлетворения ни от чего.","Я полностью не удовлетворен жизнью, и мне все надоело."),
("Я не чувствую себя в чем-нибудь виноватым.","Достаточно часто я чувствую себя виноватым.","Большую часть времени я чувствую себя виноватым.","Я постоянно испытываю чувство вины."),
("Я не чувствую, что могу быть наказанным за что-либо.","Я чувствую, что могу быть наказан.","Я ожидаю, что могу быть наказан.","Я чувствую себя уже наказанным."),
("Я не разочаровался в себе.","Я разочаровался в себе.","Я себе противен.","Я себя ненавижу."),
("Я знаю, что я не хуже других.","Я критикую себя за ошибки и слабости.","Я все время обвиняю себя за свои поступки.","Я виню себя во всем плохом, что происходит."),
("Я никогда не думал покончить с собой.","Ко мне приходят мысли покончить с собой, но я не буду их осуществлять.","Я хотел бы покончить с собой.","Я бы убил себя, если бы представился случай."),
("Я плачу не больше, чем обычно.","Сейчас я плачу чаще, чем раньше.","Теперь я все время плачу.","Раньше я мог плакать, а сейчас не могу, даже если мне хочется."),
("Сейчас я раздражителен не более, чем обычно.","Я более легко раздражаюсь, чем раньше.","Теперь я постоянно чувствую, что раздражен.","Я стал равнодушен к вещам, которые меня раньше раздражали."),
("Я не утратил интереса к другим людям.","Я меньше интересуюсь другими людьми, чем раньше.","Я почти потерял интерес к другим людям.","Я полностью утратил интерес к другим людям."),
("Я откладываю принятие решения иногда, как и раньше.","Я чаще, чем раньше, откладываю принятие решения.","Мне труднее принимать решения, чем раньше.","Я больше не могу принимать решения."),
("Я не чувствую, что выгляжу хуже, чем обычно.","Меня тревожит, что я выгляжу старым и непривлекательным.","Я знаю, что в моей внешности произошли существенные изменения, делающие меня непривлекательным.","Я знаю, что выгляжу безобразно."),
("Я могу работать так же хорошо, как и раньше.","Мне необходимо сделать дополнительное усилие, чтобы начать делать что-нибудь.","Я с трудом заставляю себя делать что-либо.","Я совсем не могу выполнять никакую работу."),
("Я сплю так же хорошо, как и раньше.","Сейчас я сплю хуже, чем раньше.","Я просыпаюсь на 1–2 часа раньше, и мне трудно заснуть опять.","Я просыпаюсь на несколько часов раньше обычного и больше не могу заснуть."),
("Я устаю не больше, чем обычно.","Теперь я устаю быстрее, чем раньше.","Я устаю почти от всего, что я делаю.","Я не могу ничего делать из-за усталости."),
("Мой аппетит не хуже, чем обычно.","Мой аппетит стал хуже, чем раньше.","Мой аппетит теперь значительно хуже.","У меня вообще нет аппетита."),
("В последнее время я не похудел или потеря веса была незначительной.","За последнее время я потерял более 2 кг.","Я потерял более 5 кг.","Я потерял более 7 кг. Я намеренно стараюсь похудеть и ем меньше."),
("Я беспокоюсь о своем здоровье не больше, чем обычно.","Меня тревожат проблемы моего физического здоровья, такие, как боли, расстройство желудка, запоры и т.д.","Я очень обеспокоен своим физическим состоянием, и мне трудно думать о чем-либо другом.","Я настолько обеспокоен своим физическим состоянием, что больше ни о чем не могу думать."),
("В последнее время я не замечал изменения своего интереса к сексу.","Меня меньше занимают проблемы секса, чем раньше.","Сейчас я значительно меньше интересуюсь сексуальными проблемами, чем раньше.","Я полностью утратил сексуальный интерес."),
]
BAI_ITEMS = ["Ощущение онемения или покалывания в теле","Ощущение жары","Дрожь в ногах","Неспособность расслабиться","Страх, что произойдет самое плохое","Головокружение или ощущение легкости в голове","Ускоренное сердцебиение","Неустойчивость","Ощущение ужаса","Нервозность","Дрожь в руках","Ощущение удушья","Шаткость походки","Страх утраты контроля","Затрудненность дыхания","Страх смерти","Испуг","Желудочно-кишечные расстройства","Обмороки","Приливы крови к лицу","Усиление потоотделения (не связанное с жарой)"]
BAI_CHOICES = ("Совсем не беспокоил","Слегка. Не слишком меня беспокоил","Умеренно. Это было неприятно, но я мог(ла) это переносить","Очень сильно. Я с трудом мог(ла) это выносить")
sessions = {}

EVENT_LABELS = {
    "start": "запустили бота",
    "test_started": "начали тест",
    "test_completed": "завершили тест",
    "test_cancelled": "остановили опрос",
    "menu_opened": "открыли меню",
    "booking_intent": "нажали кнопку записи",
    "booking_confirmed": "запись подтверждена Ириной",
}

STAGE_LABELS = {
    "started": "запустил бота",
    "test_started": "начал опрос",
    "test_cancelled": "остановил опрос",
    "test_completed": "завершил опрос",
    "booking_clicked": "нажал кнопку записи",
    "booking_confirmed": "запись подтверждена",
}


def init_stats_db():
    STATS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(STATS_DB_PATH) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS daily_stats (
                day TEXT NOT NULL,
                source TEXT NOT NULL,
                event TEXT NOT NULL,
                count INTEGER NOT NULL,
                PRIMARY KEY (day, source, event)
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS tracked_people (
                telegram_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                source TEXT NOT NULL,
                stage TEXT NOT NULL,
                consented_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                test_completed_at INTEGER,
                booking_clicked_at INTEGER,
                booking_confirmed_at INTEGER
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS bot_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )"""
        )
        columns = {row[1] for row in db.execute("PRAGMA table_info(tracked_people)")}
        for column in ("test_completed_at", "booking_clicked_at", "booking_confirmed_at"):
            if column not in columns:
                db.execute(f"ALTER TABLE tracked_people ADD COLUMN {column} INTEGER")


def delete_expired_people():
    init_stats_db()
    now = int(time.time())
    with sqlite3.connect(STATS_DB_PATH) as db:
        db.execute("DELETE FROM tracked_people WHERE expires_at <= ?", (now,))


def load_person(telegram_id):
    init_stats_db()
    now = int(time.time())
    with sqlite3.connect(STATS_DB_PATH) as db:
        row = db.execute(
            """SELECT telegram_id, username, first_name, source, stage, consented_at,
                      created_at, updated_at, expires_at, test_completed_at,
                      booking_clicked_at, booking_confirmed_at
               FROM tracked_people WHERE telegram_id = ? AND expires_at > ?""",
            (telegram_id, now),
        ).fetchone()
    if not row:
        return None
    keys = ("telegram_id", "username", "first_name", "source", "stage",
            "consented_at", "created_at", "updated_at", "expires_at",
            "test_completed_at", "booking_clicked_at", "booking_confirmed_at")
    return dict(zip(keys, row))


def save_person(telegram_id, stage, source=None, user=None):
    if telegram_id not in analytics_opt_in:
        return
    journey = journeys.setdefault(telegram_id, {})
    user = user or journey.get("user", {})
    source = source or journey.get("source", "direct")
    now = int(time.time())
    if stage == "test_completed" and not journey.get("test_completed_at"):
        journey["test_completed_at"] = now
    if stage == "booking_clicked" and not journey.get("booking_clicked_at"):
        journey["booking_clicked_at"] = now
    delete_expired_people()
    with sqlite3.connect(STATS_DB_PATH) as db:
        db.execute(
            """INSERT INTO tracked_people
               (telegram_id, username, first_name, source, stage, consented_at,
                created_at, updated_at, expires_at, test_completed_at,
                booking_clicked_at, booking_confirmed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(telegram_id) DO UPDATE SET
                 username = excluded.username,
                 first_name = excluded.first_name,
                 source = excluded.source,
                 stage = excluded.stage,
                 updated_at = excluded.updated_at,
                 test_completed_at = COALESCE(tracked_people.test_completed_at, excluded.test_completed_at),
                 booking_clicked_at = COALESCE(tracked_people.booking_clicked_at, excluded.booking_clicked_at),
                 booking_confirmed_at = COALESCE(tracked_people.booking_confirmed_at, excluded.booking_confirmed_at)""",
            (
                telegram_id,
                user.get("username"),
                user.get("first_name", ""),
                source,
                stage,
                now,
                now,
                now,
                now + RETENTION_SECONDS,
                journey.get("test_completed_at"),
                journey.get("booking_clicked_at"),
                journey.get("booking_confirmed_at"),
            ),
        )
    journey.update({"source": source, "stage": stage, "user": user})


def forget_person(telegram_id):
    init_stats_db()
    with sqlite3.connect(STATS_DB_PATH) as db:
        db.execute("DELETE FROM tracked_people WHERE telegram_id = ?", (telegram_id,))
    analytics_opt_in.discard(telegram_id)
    journeys.pop(telegram_id, None)


def get_setting(key):
    init_stats_db()
    with sqlite3.connect(STATS_DB_PATH) as db:
        row = db.execute("SELECT value FROM bot_settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_setting(key, value):
    init_stats_db()
    with sqlite3.connect(STATS_DB_PATH) as db:
        if value is None:
            db.execute("DELETE FROM bot_settings WHERE key = ?", (key,))
        else:
            db.execute(
                "INSERT INTO bot_settings(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )


def ensure_tracking(telegram_id):
    now = int(time.time())
    if telegram_id in analytics_opt_in and telegram_id in journeys:
        if journeys[telegram_id].get("expires_at", now + 1) > now:
            return True
        analytics_opt_in.discard(telegram_id)
        journeys.pop(telegram_id, None)
    try:
        person = load_person(telegram_id)
    except Exception as e:
        print("Statistics read error:", type(e).__name__, flush=True)
        return False
    if not person:
        return False
    analytics_opt_in.add(telegram_id)
    journeys[telegram_id] = {
        "source": person["source"],
        "stage": person["stage"],
        "user": {
            "id": person["telegram_id"],
            "username": person["username"],
            "first_name": person["first_name"],
        },
        "expires_at": person["expires_at"],
        "test_completed_at": person["test_completed_at"],
        "booking_clicked_at": person["booking_clicked_at"],
        "booking_confirmed_at": person["booking_confirmed_at"],
    }
    return True


def record_stat(event, source):
    day = datetime.now(STATS_TZ).date().isoformat()
    init_stats_db()
    with sqlite3.connect(STATS_DB_PATH) as db:
        db.execute(
            """INSERT INTO daily_stats(day, source, event, count)
               VALUES (?, ?, ?, 1)
               ON CONFLICT(day, source, event)
               DO UPDATE SET count = count + 1""",
            (day, source, event),
        )


def track_event(chat, event, stage=None):
    try:
        if not ensure_tracking(chat):
            return
        source = journeys[chat]["source"]
        record_stat(event, source)
        save_person(chat, stage or journeys[chat]["stage"], source)
    except Exception as e:
        print("Statistics write error:", type(e).__name__, flush=True)


def touch_journey(chat, stage=None):
    try:
        if not ensure_tracking(chat):
            return
        save_person(chat, stage or journeys[chat]["stage"])
    except Exception as e:
        print("Statistics write error:", type(e).__name__, flush=True)


def start_source(text):
    parts = text.split(maxsplit=1)
    if len(parts) < 2:
        return "direct"
    source = parts[1].strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", source):
        return source.lower()
    return "other"


def daily_stats_text():
    day = datetime.now(STATS_TZ).date().isoformat()
    init_stats_db()
    delete_expired_people()
    with sqlite3.connect(STATS_DB_PATH) as db:
        rows = db.execute(
            "SELECT source, event, count FROM daily_stats WHERE day = ? ORDER BY source, event",
            (day,),
        ).fetchall()
        now = int(time.time())
        cutoff = now - COHORT_SECONDS
        people = db.execute(
            """SELECT telegram_id, username, first_name, source, stage, updated_at,
                      test_completed_at, booking_clicked_at, booking_confirmed_at
               FROM tracked_people WHERE expires_at > ?
                 AND updated_at <= ? AND booking_confirmed_at IS NULL
               ORDER BY updated_at DESC""",
            (now, cutoff),
        ).fetchall()
        booking_clicks = db.execute(
            "SELECT COUNT(*) FROM tracked_people WHERE expires_at > ? AND booking_clicked_at IS NOT NULL AND booking_confirmed_at IS NULL",
            (now,),
        ).fetchone()[0]

    lines = [
        f"Статистика за сегодня (Москва, {day}). Счётчики и список учитывают только согласившихся; ответы, баллы и вид опросника в статистике не сохраняются.",
    ]
    if rows:
        lines.append("\nСобытия за сегодня:")
        for source, event, count in rows:
            lines.append(f"• {source}: {EVENT_LABELS.get(event, event)} — {count}")
    else:
        lines.append("\nСобытий за сегодня пока нет.")

    groups = [
        ("Запустили бота, но не начали тест", "not_started"),
        ("Начали тест, но не завершили", "incomplete"),
        ("Завершили тест, запись не подтверждена", "completed_unbooked"),
    ]
    stage_labels = {
        "started": "старт",
        "test_started": "тест начат",
        "test_cancelled": "тест остановлен",
        "test_completed": "тест завершён",
    }
    for title, cohort_name in groups:
        if cohort_name == "not_started":
            cohort = [person for person in people if person[4] == "started" and person[6] is None]
        elif cohort_name == "incomplete":
            cohort = [person for person in people if person[4] in {"test_started", "test_cancelled"} and person[6] is None]
        else:
            cohort = [person for person in people if person[6] is not None]
        lines.append(f"\n{title} без активности не менее {COHORT_HOURS} ч.: {len(cohort)}")
        for telegram_id, username, first_name, source, stage, updated_at, completed_at, clicked_at, confirmed_at in cohort:
            display = f"@{username}" if username else (first_name or "без имени")
            last_seen = datetime.fromtimestamp(updated_at, STATS_TZ).strftime("%d.%m %H:%M МСК")
            details = f"{stage_labels.get(stage, stage)} | {source} | {last_seen}"
            if cohort_name == "completed_unbooked":
                details = f"запись {'нажата, но не подтверждена' if clicked_at else 'не нажата'} | {source} | {last_seen}"
            lines.append(f"• {display} | ID {telegram_id} | {details}")
    lines.append(
        f"\nНажали кнопку записи и не имеют подтверждённой записи (за срок хранения): {booking_clicks}. "
        "Нажатие на кнопку не доказывает, что человек написал или записался. Подтвердите реальную запись командой /booked <Telegram_ID>."
    )
    return "\n".join(lines)


def spreadsheet_cell(value):
    value = "" if value is None else str(value)
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def csv_bytes(headers, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([spreadsheet_cell(value) for value in row])
    return buffer.getvalue().encode("utf-8-sig")


def stats_export_files():
    day = datetime.now(STATS_TZ).date().isoformat()
    now = int(time.time())
    cutoff = now - COHORT_SECONDS
    init_stats_db()
    delete_expired_people()
    with sqlite3.connect(STATS_DB_PATH) as db:
        events = db.execute(
            "SELECT day, source, event, count FROM daily_stats WHERE day = ? ORDER BY source, event",
            (day,),
        ).fetchall()
        people = db.execute(
            """SELECT telegram_id, username, first_name, source, stage, updated_at,
                      test_completed_at, booking_clicked_at
               FROM tracked_people WHERE expires_at > ?
                 AND updated_at <= ? AND booking_confirmed_at IS NULL
               ORDER BY updated_at DESC""",
            (now, cutoff),
        ).fetchall()

    leads = []
    cohort_labels = {
        "not_started": "Запустил бота, не начал тест",
        "incomplete": "Начал тест, не завершил",
        "completed_unbooked": "Завершил тест, запись не подтверждена",
    }
    for person in people:
        telegram_id, username, first_name, source, stage, updated_at, completed_at, clicked_at = person
        if completed_at is not None:
            cohort = "completed_unbooked"
            funnel_stage = "запись нажата, но не подтверждена" if clicked_at else "кнопка записи не нажата"
        elif stage == "started":
            cohort = "not_started"
            funnel_stage = "старт"
        elif stage in {"test_started", "test_cancelled"}:
            cohort = "incomplete"
            funnel_stage = "опрос остановлен" if stage == "test_cancelled" else "опрос начат"
        else:
            continue
        last_activity = datetime.fromtimestamp(updated_at, STATS_TZ).strftime("%d.%m.%Y %H:%M МСК")
        leads.append((
            cohort_labels[cohort], telegram_id, username or "", first_name or "",
            source, funnel_stage, "да" if clicked_at else "нет", last_activity,
        ))

    event_rows = [
        (event_day, source, EVENT_LABELS.get(event, event), count)
        for event_day, source, event, count in events
    ]
    return [
        (
            f"funnel_{day}.csv",
            "Лиды с согласием на статистику; ответы, баллы и вид теста не сохраняются.",
            csv_bytes(
                ("Группа", "Telegram ID", "Username", "Имя", "Источник", "Этап", "Кнопка записи нажата", "Последняя активность"),
                leads,
            ),
        ),
        (
            f"events_{day}.csv",
            "Обезличенные агрегированные события за сегодня по источникам.",
            csv_bytes(("Дата", "Источник", "Событие", "Количество"), event_rows),
        ),
    ]


def send_long(chat, text, limit=3500):
    chunk = ""
    for line in text.splitlines():
        if chunk and len(chunk) + len(line) + 1 > limit:
            send(chat, chunk)
            chunk = ""
        chunk += ("\n" if chunk else "") + line
    if chunk:
        send(chat, chunk)


def mark_booked(telegram_id):
    person = load_person(telegram_id)
    if not person:
        return False
    now = int(time.time())
    with sqlite3.connect(STATS_DB_PATH) as db:
        db.execute(
            "UPDATE tracked_people SET stage = 'booking_confirmed', updated_at = ?, booking_confirmed_at = ? WHERE telegram_id = ?",
            (now, now, telegram_id),
        )
    record_stat("booking_confirmed", person["source"])
    return True

def call(method, data=None):
    body = urllib.parse.urlencode(data or {}).encode()
    req = urllib.request.Request(API + method, data=body)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read())

def send(chat, text, markup=None):
    d = {"chat_id": chat, "text": text}
    if markup: d["reply_markup"] = json.dumps(markup, ensure_ascii=False)
    call("sendMessage", d)


def send_document(chat, filename, content, caption=None):
    boundary = "----BotBoundary" + secrets.token_hex(16)
    parts = []
    fields = {"chat_id": str(chat)}
    if caption:
        fields["caption"] = caption
    for name, value in fields.items():
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="document"; filename="{filename}"\r\n'
            "Content-Type: text/csv; charset=utf-8\r\n\r\n"
        ).encode("utf-8")
        + content
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    body = b"".join(parts)
    req = urllib.request.Request(
        API + "sendDocument",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        result = json.loads(response.read())
    if not result.get("ok"):
        raise RuntimeError("Telegram sendDocument failed")

def keyboard(options, prefix):
    return {
        "inline_keyboard": [
            [
                {"text": str(options[i]), "callback_data": f"{prefix}:{i}"}
                for i in range(start, min(start + 2, len(options)))
            ]
            for start in range(0, len(options), 2)
        ]
    }

WELCOME = (
    "Здравствуйте! Я Ирина Романова, психолог. Здесь можно пройти опросник, "
    "узнать о диагностике или написать мне о консультации."
)
MENU_PROMPT = "Что вы хотите сделать?"


def contact_button(label, draft):
    query = urllib.parse.urlencode({"text": draft}, quote_via=urllib.parse.quote)
    return {"text": label, "url": f"{CONTACT}?{query}"}


def consultation_button():
    return contact_button(
        "Написать о консультации", "Здравствуйте, Ирина! Хочу записаться на консультацию."
    )


DIAGNOSTIC_DETAILS = {
    "patho": (
        "Патопсихологическая диагностика",
        "Патопсихологическая диагностика\n\n"
        "Помогает понять, как работают восприятие, внимание, память и мышление, "
        "а также разобраться в особенностях эмоциональной и волевой сферы. "
        "Например, что происходит, когда трудно сосредоточиться, начать дело или продолжать его, "
        "когда становится сложно. Речь не об оценке «силы воли».\n\n"
        "Как проходит: беседа и психологические задания, которые подбираются под ваш запрос. "
        "Важны не только ответы, но и то, как вы понимаете задания и в какой момент возникает трудность. "
        "Результаты помогают описать особенности работы психических процессов, но не заменяют врачебный диагноз.",
        "Здравствуйте, Ирина! Хочу узнать, можно ли у вас пройти "
        "патопсихологическую диагностику и как она проходит.",
    ),
    "stipo": (
        "Интервью STIPO-R о личности",
        "STIPO-R (структурированное интервью об организации личности)\n\n"
        "Это беседа о том, как вы воспринимаете себя и других, строите близкие отношения "
        "и справляетесь с сильными чувствами. Например, что происходит с вашим отношением "
        "к себе и близкому человеку, когда вы ссоритесь.\n\n"
        "Как проходит: специалист задаёт вопросы и просит привести примеры из вашей жизни. "
        "Здесь нет правильных ответов. Интервью может помочь понять устойчивые трудности "
        "и выбрать, на что обратить внимание в дальнейшей работе. "
        "Само по себе оно не ставит психиатрический диагноз.",
        "Здравствуйте, Ирина! Хочу узнать, можно ли у вас пройти интервью STIPO-R "
        "об организации личности и как оно проходит.",
    ),
}


def send_diagnostic_details(chat, kind):
    _, description, draft = DIAGNOSTIC_DETAILS[kind]
    send(chat, description, {"inline_keyboard":[
        [contact_button("Написать Ирине", draft)],
        [{"text":"Назад в меню","callback_data":"diagnostic:back"}],
    ]})


def send_menu(chat, prompt=MENU_PROMPT, source="direct"):
    send(chat, prompt, {"inline_keyboard":[
        [consultation_button()],
        [{"text": DIAGNOSTIC_DETAILS["patho"][0], "callback_data": "diagnostic:patho"}],
        [{"text": DIAGNOSTIC_DETAILS["stipo"][0], "callback_data": "diagnostic:stipo"}],
        [{"text":"Пройти опросник о тревоге","callback_data":"start:a"}],
        [{"text":"Пройти опросник о снижении настроения","callback_data":"start:d"}],
        [{"text":"О статистике (необязательно)","callback_data":f"analytics:info:{source}"}],
    ]})


def send_analytics_details(chat, source):
    enabled = ensure_tracking(chat)
    title = "Статистика включена." if enabled else "Статистика выключена."
    text = (
        f"{title} Пользоваться ботом можно и без неё.\n\n"
        "Если вы разрешите учёт, Ирина сможет увидеть ваш Telegram ID, имя, @username "
        "(если есть), источник перехода и этапы использования бота: запуск, начало или завершение "
        "опросника и отметку о записи, если она внесена. Вид опросника, ответы и баллы "
        "в статистику не попадают.\n\n"
        f"Личная запись хранится {RETENTION_DAYS} дней. Удалить её раньше можно командой /delete_me."
    )
    choice = (
        {"text":"Отключить и удалить мою запись","callback_data":"analytics:no"}
        if enabled else
        {"text":"Разрешить учёт статистики","callback_data":f"analytics:yes:{source}"}
    )
    send(chat, text, {"inline_keyboard":[
        [{"text":"Назад в меню","callback_data":f"analytics:back:{source}"}],
        [choice],
    ]})

def begin(chat, kind, share=False, user=None):
    track_event(chat, "test_started", "test_started")
    user = user or {}
    sessions[chat] = {
        "kind": kind,
        "run_id": secrets.token_hex(8),
        "index": 0,
        "answers": [],
        "share": share,
        "user_id": user.get("id", chat),
        "first_name": user.get("first_name", ""),
        "last_name": user.get("last_name", ""),
        "username": user.get("username", ""),
    }
    intro = ("Опросник на депрессивные симптомы. Оцените самочувствие за последнюю неделю, включая сегодня. Это скрининг, не диагноз. Ответы обрабатываются только во время прохождения и не сохраняются." if kind=="d" else "Опросник тревоги. Оцените, насколько каждый симптом беспокоил вас за последнюю неделю, включая сегодня. Это скрининг, не диагноз. Ответы обрабатываются только во время прохождения и не сохраняются.")
    send(chat, intro)
    ask(chat)

def ask(chat):
    s=sessions[chat]; i=s["index"]
    if s["kind"]=="d":
        choices = BDI[i]
        prompt = f"Вопрос {i+1} из 21. Выберите наиболее подходящее утверждение:"
    else:
        choices = BAI_CHOICES
        prompt = f"Симптом {i+1} из 21: {BAI_ITEMS[i]}\nНасколько он беспокоил вас?"
    options_text = "\n".join(f"{number}. {choice}" for number, choice in enumerate(choices))
    send(chat, f"{prompt}\n\n{options_text}", keyboard(("0", "1", "2", "3"), f"ans:{s['run_id']}:{i}"))

def anxiety_level(score):
    if score <= 21: return "незначительный уровень тревоги по ключу этой версии"
    if score <= 35: return "средняя выраженность тревоги по ключу этой версии"
    return "высокая тревога по ключу этой версии"

def result(chat):
    s = sessions.get(chat)
    if not s:
        return
    questions = BDI if s["kind"] == "d" else BAI_ITEMS
    if len(s["answers"]) != len(questions):
        return
    sessions.pop(chat)
    score = sum(s["answers"])
    kind = s["kind"]
    track_event(chat, "test_completed", "test_completed")
    needs_urgent_help = kind == "d" and s["answers"][8] > 0
    if kind=="d":
        if score<=9: level="по ключу этой версии — отсутствие депрессивных симптомов"
        elif score<=15: level="по ключу этой версии — легкий уровень"
        elif score<=19: level="по ключу этой версии — умеренный уровень"
        elif score<=29: level="по ключу этой версии — выраженный уровень"
        else: level="по ключу этой версии — высокий уровень"
        text=f"Опрос завершён. Результат: {level}. Это не диагноз; результат важно обсуждать с квалифицированным специалистом."
        if needs_urgent_help:
            text += "\n\nВы отметили мысли о самоубийстве. Пожалуйста, не оставайтесь с этим в одиночестве: свяжитесь сейчас с человеком, которому доверяете, и обратитесь за срочной помощью в вашей стране или в ближайшее отделение неотложной помощи. Если опасность непосредственная — звоните в местную экстренную службу."
    else:
        level=anxiety_level(score)
        text=f"Опрос завершён. Результат: {level}. Это не диагноз; результат важно обсуждать с квалифицированным специалистом."
    if s.get("share"):
        name = " ".join(
            part for part in (s.get("first_name"), s.get("last_name")) if part
        ) or "Имя не указано"
        username = s.get("username")
        user_id = s.get("user_id", chat)

        profile_url = (
            f"https://t.me/{username}"
            if username
            else f"tg://user?id={user_id}"
        )
        profile_label = f"@{username}" if username else "Открыть профиль в Telegram"

        notice = (
            f"Результат опроса.\n"
            f"Имя: {name}.\n"
            f"Telegram ID: {user_id}.\n"
            f"Шкала: {'депрессивные симптомы' if kind == 'd' else 'тревога'}.\n"
            f"Баллы: {score}.\n"
            f"Интерпретация: {level}.\n"
            "Пользователь согласился передать результат."
        )
        call("sendMessage", {
            "chat_id": PRACTITIONER_CHAT_ID,
            "text": notice,
            "reply_markup": json.dumps({
                "inline_keyboard": [[{
                    "text": profile_label,
                    "url": profile_url
                }]]
            }, ensure_ascii=False)
        })
    buttons = [[{"text": "Вернуться в меню", "callback_data": "menu"}]]
    if not needs_urgent_help:
        text += (
            "\n\nЕсли хотите понять, что этот результат может значить именно для вас, "
            "напишите мне. Обсудим, что совпадает с вашим опытом и с чем вам хотелось бы разобраться. "
            "Чтобы начать разговор, присылать баллы не обязательно."
        )
        buttons.insert(0, [contact_button(
            "Обсудить результат с Ириной",
            "Здравствуйте, Ирина! Хочу обсудить результат опросника из вашего бота."
        )])
    send(chat, text, {"inline_keyboard": buttons})

def handle(update):
    if "message" in update:
        m=update["message"]; chat=m["chat"]["id"]; txt=m.get("text","")
        command = txt.split(maxsplit=1)[0].split("@", 1)[0] if txt else ""
        if command == "/start":
            sessions.pop(chat, None)
            source = start_source(txt)
            if ensure_tracking(chat):
                # Preserve the original campaign source and existing consent until its expiry.
                track_event(chat, "start", journeys[chat]["stage"])
                send_menu(chat, f"С возвращением! {MENU_PROMPT}", source=source)
                return
            send_menu(chat, WELCOME, source=source)
        elif command == "/bind_stats_group":
            sender_id = m.get("from", {}).get("id")
            chat_type = m["chat"].get("type")
            if sender_id != PRACTITIONER_CHAT_ID:
                send(chat, "Привязать группу может только владелец бота.")
            elif chat_type not in {"group", "supergroup"}:
                send(chat, "Откройте нужную закрытую группу и отправьте там /bind_stats_group.")
            else:
                try:
                    member_count = call("getChatMemberCount", {"chat_id": chat}).get("result")
                except Exception as e:
                    print("Group check error:", type(e).__name__, flush=True)
                    member_count = None
                if m["chat"].get("username"):
                    send(chat, "Для отчётов используйте закрытую группу без публичного username.")
                elif member_count != 2:
                    send(chat, "Не привязал группу: сейчас в ней должно быть ровно два участника — вы и бот.")
                else:
                    set_setting("stats_group_id", chat)
                    send(chat, "Группа привязана. Команды /stats и /stats_file будут выводить отчёты сюда.")
        elif command == "/unbind_stats_group":
            sender_id = m.get("from", {}).get("id")
            bound_group_id = get_setting("stats_group_id")
            if sender_id != PRACTITIONER_CHAT_ID or chat not in {PRACTITIONER_CHAT_ID, int(bound_group_id or 0)}:
                send(chat, "Отвязать группу может только владелец бота.")
            else:
                set_setting("stats_group_id", None)
                send(chat, "Группа отвязана. Отчёты снова будут приходить в личный чат с ботом.")
        elif command in {"/stats", "/stats_file"}:
            sender_id = m.get("from", {}).get("id")
            try:
                bound_group_id = get_setting("stats_group_id")
                bound_group_id = int(bound_group_id) if bound_group_id else None
            except Exception as e:
                print("Statistics settings error:", type(e).__name__, flush=True)
                send(chat, "Не удалось прочитать настройки статистики.")
                return
            allowed_chats = {PRACTITIONER_CHAT_ID}
            if bound_group_id is not None:
                allowed_chats.add(bound_group_id)
            if sender_id != PRACTITIONER_CHAT_ID or chat not in allowed_chats:
                send(chat, "Эта команда доступна владельцу бота в личном чате или привязанной группе.")
                return
            destination = bound_group_id if bound_group_id is not None else PRACTITIONER_CHAT_ID
            if chat == bound_group_id:
                destination = chat
            try:
                if command == "/stats":
                    send_long(destination, daily_stats_text())
                else:
                    for filename, caption, content in stats_export_files():
                        send_document(destination, filename, content, caption)
                if destination != chat:
                    send(chat, "Отчёт отправлен в привязанную группу.")
            except Exception as e:
                print("Statistics read error:", type(e).__name__, flush=True)
                send(chat, "Не удалось подготовить или отправить отчёт. Проверьте доступность хранилища и группы.")
        elif command == "/booked":
            sender_id = m.get("from", {}).get("id")
            bound_group_id = get_setting("stats_group_id")
            allowed_chats = {PRACTITIONER_CHAT_ID}
            if bound_group_id:
                allowed_chats.add(int(bound_group_id))
            if sender_id != PRACTITIONER_CHAT_ID or chat not in allowed_chats:
                send(chat, "Эта команда доступна владельцу бота в личном чате или привязанной группе.")
                return
            parts = txt.split()
            if len(parts) != 2 or not parts[1].isdigit():
                send(chat, "Формат: /booked Telegram_ID. ID можно взять из /stats.")
            elif mark_booked(int(parts[1])):
                send(chat, "Запись отмечена как подтверждённая и больше не будет в списке незаписавшихся.")
            else:
                send(chat, "Активная запись с таким Telegram ID не найдена.")
        elif command == "/delete_me":
            sessions.pop(chat, None)
            forget_person(chat)
            send(chat, "Личная запись со статистическими данными удалена. Общие счётчики без привязки к пользователям остаются. Текущий опрос остановлен; ответы удалены.")
        elif command == "/cancel":
            had_session = sessions.pop(chat, None) is not None
            if had_session:
                track_event(chat, "test_cancelled", "test_cancelled")
                send(chat,"Опрос остановлен; ответы удалены. /start — начать заново.")
            else:
                send(chat,"Сейчас нет активного опроса. /start — открыть меню.")
    elif "callback_query" in update:
        q=update["callback_query"]; chat=q["message"]["chat"]["id"]; data=q["data"]
        call("answerCallbackQuery",{"callback_query_id":q["id"]})
        if data.startswith("analytics:info:"):
            send_analytics_details(chat, start_source("/start " + data.split(":", 2)[2]))
        elif data.startswith("analytics:back:"):
            send_menu(chat, source=start_source("/start " + data.split(":", 2)[2]))
        elif data.startswith("analytics:yes:"):
            if ensure_tracking(chat):
                send_menu(chat)
                return
            source = data.split(":", 2)[2]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", source):
                source = "other"
            user = q.get("from", {})
            user.setdefault("id", chat)
            analytics_opt_in.add(chat)
            journeys[chat] = {
                "source": source,
                "stage": "started",
                "user": user,
                "expires_at": int(time.time()) + RETENTION_SECONDS,
            }
            track_event(chat, "start", "started")
            send_menu(chat)
        elif data == "analytics:no":
            forget_person(chat)
            send_menu(chat, f"Продолжаем без статистики. {MENU_PROMPT}")
        elif data=="menu":
            had_session = sessions.pop(chat,None) is not None
            current_stage = "test_cancelled" if had_session else journeys.get(chat, {}).get("stage", "started")
            if had_session:
                track_event(chat, "test_cancelled", "test_cancelled")
            track_event(chat, "menu_opened", current_stage)
            send_menu(chat)
        elif data == "diagnostic:back":
            send_menu(chat)
        elif data.startswith("diagnostic:"):
            kind = data.split(":", 1)[1]
            if kind in DIAGNOSTIC_DETAILS:
                send_diagnostic_details(chat, kind)
        elif data == "booking":
            track_event(chat, "booking_intent", "booking_clicked")
            send(chat, "Запись проходит в личном чате. Нажмите кнопку, чтобы написать Ирине.", {
                "inline_keyboard":[[{"text":"Написать Ирине","url":CONTACT}]]
            })
        elif data.startswith("start:"):
            kind=data.split(":")[1]
            if kind not in ("d", "a"):
                return
            send(chat,"Выберите режим. Если согласитесь на передачу, Ирине будут отправлены ваш результат, баллы и Telegram ID для ответа. Это чувствительные данные о здоровье. Можно пройти опрос без передачи результата.", {"inline_keyboard":[[{"text":"Согласен(на), отправить Ирине","callback_data":f"consent:{kind}"}],[{"text":"Только мне, без отправки","callback_data":f"private:{kind}"}]]})
        elif data.startswith("consent:"):
            kind = data.split(":")[1]
            if kind in ("d", "a"):
                begin(chat, kind, True, q.get("from", {}))
        elif data.startswith("private:"):
            kind = data.split(":")[1]
            if kind in ("d", "a"):
                begin(chat, kind, False, q.get("from", {}))
        elif data.startswith("ans:") and chat in sessions:
            s = sessions[chat]
            # Only the current question from this questionnaire run can advance it.
            parts = data.split(":")
            if (
                len(parts) != 4
                or parts[1] != s["run_id"]
                or parts[2] != str(s["index"])
                or parts[3] not in {"0", "1", "2", "3"}
            ):
                return
            touch_journey(chat, "test_started")
            s["answers"].append(int(parts[3]))
            s["index"] += 1
            questions = BDI if s["kind"] == "d" else BAI_ITEMS
            if s["index"] == len(questions):
                result(chat)
            else:
                ask(chat)

def main():
    try:
        init_stats_db()
    except Exception as e:
        print("Statistics initialization error:", type(e).__name__, flush=True)
    me=call("getMe"); print("Polling bot:",me["result"].get("username","(unknown)"),flush=True)
    offset=0
    last_cleanup = 0
    while True:
        try:
            if time.time() - last_cleanup >= 3600:
                try:
                    delete_expired_people()
                except Exception as e:
                    print("Statistics cleanup error:", type(e).__name__, flush=True)
                last_cleanup = time.time()
            updates=call("getUpdates",{"timeout":30,"offset":offset,"allowed_updates":json.dumps(["message","callback_query"])})
            for u in updates.get("result",[]):
                offset=u["update_id"]+1
                try: handle(u)
                except Exception as e: print("Update handling error:",type(e).__name__,flush=True)
        except Exception as e:
            print("Polling error:",type(e).__name__,flush=True); time.sleep(3)

if __name__=="__main__": main()
