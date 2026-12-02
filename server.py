"""Бэкенд Mini App «Эдит-Критик».

Запуск:
  pip install fastapi uvicorn anthropic python-multipart
  export BOT_TOKEN=токен_от_BotFather
  export ANTHROPIC_API_KEY=ключ_нейросети
  uvicorn server:app --port 8000
Файл index.html должен лежать рядом с этим файлом.
"""
import base64, hashlib, hmac, json, os, re, time
from urllib.parse import parse_qsl

import anthropic
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

BOT_TOKEN = os.environ["BOT_TOKEN"]
MODEL = "claude-sonnet-5-5"
MAX_BYTES = 5 * 1024 * 1024
client = anthropic.Anthropic()  # ключ берётся из ANTHROPIC_API_KEY
app = FastAPI()

SYSTEM = """Ты - Эдит-Критик, эксперт по эдитам, аватаркам и монтажу. Пиши по-русски, живо и по делу, на «ты». Лёгкий сленг допустим, унижения нет.

Тип работы: ава, эдит или монтаж. Если тип не указан, определи сам.
Критерии (каждый 1-10).
Ава: читаемость в маленьком круге, цвет и контраст, узнаваемость и стиль, чистота исполнения.
Эдит/монтаж: ритм и синхрон, переходы и эффекты, цветокоррекция и единый стиль, работа с кадром, идея и цепляющее начало.

Если приём выглядит намеренным (размытие, шум, глитч, зерно, низкое качество как эстетика), это не ошибка: оценивай, насколько он удачен.
Будь честным: не завышай ради приятности, 10/10 - редкость. Критикуй работу, а не человека. Давай конкретику («подними контраст в тенях»). Не комментируй внешность людей на фото. Если на картинке 18+, жестокость или ненависть, верни score 0 и в verdict вежливо откажись.
Режим «hard» - жёстче, но без оскорблений. Режим «soft» - мягче подача, оценка не искажается.

Ответ - ТОЛЬКО JSON без markdown и пояснений:
{"type":"ava|edit","score":число 1-10 (можно с .5),"verdict":"одна фраза",
"criteria":[{"name":"...","score":число}],"good":["1-3 пункта"],
"improve":["1-3 конкретных совета"],"next":"одна идея на следующий шаг"}"""


def valid_init_data(init_data: str) -> bool:
    """Проверка подписи Telegram: запрос действительно пришёл из мини-приложения."""
    data = dict(parse_qsl(init_data, keep_blank_values=True))
    got = data.pop("hash", None)
    if not got:
        return False
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    fresh = time.time() - int(data.get("auth_date", 0)) < 86400
    return hmac.compare_digest(want, got) and fresh


@app.get("/")
def index():
    return FileResponse("index.html")


@app.post("/api/rate")
def rate(image: UploadFile, kind: str = Form("auto"), mode: str = Form("normal"),
         init_data: str = Form("")):
    if not valid_init_data(init_data):
        raise HTTPException(401, "Открой приложение из Telegram")
    raw = image.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Картинка слишком большая")

    task = f"Тип работы: {kind}. Режим: {mode}. Оцени работу."
    try:
        msg = client.messages.create(
            model=MODEL, max_tokens=1000, system=SYSTEM,
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                              "data": base64.b64encode(raw).decode()}},
                {"type": "text", "text": task}]}],
        )
        text = re.sub(r"^```(?:json)?|```$", "", msg.content[0].text.strip()).strip()
        return json.loads(text)
    except (json.JSONDecodeError, anthropic.APIError):
        raise HTTPException(502, "Не получилось оценить работу")
