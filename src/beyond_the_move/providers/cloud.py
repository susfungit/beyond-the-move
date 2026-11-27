"""Cloud adapters. Each reservation survives process loss and concurrent productions."""

import base64
import json
import os
import ssl
import urllib.error
import urllib.request
import uuid
from decimal import Decimal
from pathlib import Path

from ..storage import lock, read, save, write


class Budget:
    def __init__(self, path, cap, game_id=None):
        self.path = Path(path)
        self.game_id = game_id
        self.cap = min(Decimal(str(cap)), Decimal("1.00"))

    def reserve(self, service, amount):
        with lock(self.path.with_suffix(".lock")):
            rows = read(self.path) if self.path.exists() else []
            if sum(Decimal(r["usd"]) for r in rows) + amount > self.cap:
                raise ValueError("Paid request exceeds the cumulative pilot budget")
            key = uuid.uuid4().hex
            rows.append(
                dict(
                    id=key,
                    service=service,
                    status="reserved",
                    usd=str(amount),
                    **({"game_id": self.game_id} if self.game_id else {}),
                )
            )
            save(self.path, rows)
            print(f"Reserved up to USD {amount:.5f} for {service}.", flush=True)
        return key

    def settle(self, key, amount, **usage):
        with lock(self.path.with_suffix(".lock")):
            rows = read(self.path)
            row = next(r for r in rows if r["id"] == key)
            if amount > Decimal(row["usd"]):
                raise ValueError(
                    "Provider usage exceeded its reservation; inspect the rate card"
                )
            row.update(status="metered", usd=str(amount), **usage)
            save(self.path, rows)


def post(url, payload, headers, timeout=90):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers},
    )
    context = ssl.create_default_context()
    if Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations("/etc/ssl/cert.pem")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=context) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        # Remote bodies, reason phrases and URLs may echo request credentials.
        raise RuntimeError(f"Provider HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("Provider connection failed. Check network access and retry.") from None


class Gemini:
    model = "gemini-3.1-flash-lite"

    def __init__(self, budget):
        self.budget = budget
        self.model = os.getenv("BTM_GEMINI_MODEL", self.model)
        if self.model not in ("gemini-2.5-flash", "gemini-3.1-flash-lite"):
            raise ValueError("Select a Gemini model with a configured rate card")

    def choice_bound(self, instructions, context):
        return (
            len((instructions + json.dumps(context, ensure_ascii=False)).encode())
            + 512
            + 128
        )

    def choose(self, instructions, context, timeout):
        # The provider may select only an existing legal candidate identifier.
        cap = self.choice_bound(instructions, context)
        input_rate, output_rate = (
            (Decimal("0.00000025"), Decimal("0.00000150"))
            if self.model == "gemini-3.1-flash-lite"
            else (Decimal("0.00000030"), Decimal("0.00000250"))
        )
        reservation = self.budget.reserve(
            "gemini-investigator", cap * input_rate + 128 * output_rate
        )
        response = post(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + self.model
            + ":generateContent",
            {
                "systemInstruction": {"parts": [{"text": instructions}]},
                "contents": [
                    {"parts": [{"text": json.dumps(context, ensure_ascii=False)}]}
                ],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseSchema": {
                        "type": "OBJECT",
                        "properties": {
                            "uci": {
                                "type": "STRING",
                                "enum": [c["uci"] for c in context["choices"]],
                            }
                        },
                        "required": ["uci"],
                    },
                    "maxOutputTokens": 128,
                },
            },
            {"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
            timeout=timeout,
        )
        usage = response["usageMetadata"]
        inp = usage["promptTokenCount"]
        out = usage["totalTokenCount"] - inp
        amount = inp * input_rate + out * output_rate
        self.budget.settle(reservation, amount, input_tokens=inp, output_tokens=out)
        self.choice_input_tokens = getattr(self, "choice_input_tokens", 0) + inp
        self.choice_output_tokens = getattr(self, "choice_output_tokens", 0) + out
        self.choice_usd = getattr(self, "choice_usd", 0) + float(amount)
        return json.loads(response["candidates"][0]["content"]["parts"][-1]["text"])[
            "uci"
        ]

    def generate(self, instructions, notes):
        key = os.environ["GEMINI_API_KEY"]
        content = instructions + "\n" + json.dumps(notes, ensure_ascii=False)
        out_limit = 4096
        rate_in = Decimal("0.00000030")
        rate_out = Decimal("0.00000250")
        if self.model == "gemini-3.1-flash-lite":
            rate_in = Decimal("0.00000025")
            rate_out = Decimal("0.00000150")
        thinking = (
            {"thinkingBudget": 0}
            if self.model == "gemini-2.5-flash"
            else {"thinkingLevel": "minimal"}
        )
        maximum = (len(content.encode()) + 256) * rate_in + out_limit * rate_out
        receipt = self.budget.reserve("gemini", maximum)
        reply = post(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + self.model
            + ":generateContent",
            {
                "contents": [{"parts": [{"text": content}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "maxOutputTokens": out_limit,
                    "thinkingConfig": thinking,
                    "temperature": 0.25,
                },
            },
            {"x-goog-api-key": key},
        )
        usage = reply["usageMetadata"]
        in_count = usage["promptTokenCount"]
        out_count = usage["totalTokenCount"] - in_count
        self.budget.settle(
            receipt,
            in_count * rate_in + out_count * rate_out,
            input_tokens=in_count,
            output_tokens=out_count,
        )
        return json.loads(reply["candidates"][0]["content"]["parts"][-1]["text"])


class Neural2:
    def __init__(self, budget, voice):
        if not voice.startswith("en-US-Neural2-"):
            raise ValueError("Costed adapter requires an en-US Neural2 voice")
        self.budget = budget
        self.voice = voice

    def speak(self, text, path):
        import google.auth
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import Request

        headers = {}
        url = "https://texttospeech.googleapis.com/v1/text:synthesize"
        try:
            creds, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            creds.before_request(Request(), "POST", url, headers)
        except GoogleAuthError:
            raise RuntimeError("Google Cloud authentication failed. Check Application Default Credentials.") from None
        amount = Decimal("0.000016") * len(text.encode())
        receipt = self.budget.reserve("neural2", amount)
        reply = post(
            url,
            {
                "input": {"text": text},
                "voice": {"languageCode": "en-US", "name": self.voice},
                "audioConfig": {
                    "audioEncoding": "LINEAR16",
                    "sampleRateHertz": 48000,
                    "speakingRate": 0.96,
                },
            },
            headers,
        )
        write(path, base64.b64decode(reply["audioContent"], validate=True))
        self.budget.settle(
            receipt, Decimal("0.000016") * len(text), characters=len(text)
        )
